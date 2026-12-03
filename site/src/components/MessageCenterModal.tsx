/**
 * Shared compose + history modal for emailing/WhatsApp-ing a lead or client.
 * Backed by /api/admin/{leads|clients}/{id}/email|whatsapp + /messages.
 *
 * Laid out like a real chat app: a scrollable history panel on top (oldest
 * at the top, newest at the bottom, auto-scrolled into view), with the
 * compose box pinned at the bottom of the modal.
 */
import { useEffect, useRef, useState } from "react";
import { Mail, MessageCircle, Send, AlertTriangle, CheckCircle2, CheckCheck, Inbox, Smile, Paperclip, X, FileText, Sparkles, CalendarPlus, Video, ExternalLink } from "lucide-react";
import { Modal } from "./Modal";
import { Input, Select, Textarea } from "./Input";
import { Button } from "./Button";
import { Badge } from "./Badge";
import { EmojiPicker } from "./EmojiPicker";
import { MediaBubble } from "./MediaBubble";
import { api, uploadFile } from "../lib/api";
import { useToast } from "../lib/Toast";
import { usePolling } from "../lib/usePolling";

type MessageLog = {
  id: number;
  channel: "email" | "whatsapp";
  subject?: string | null;
  body: string;
  trigger: string;
  status: "sent" | "delivered" | "read" | "received" | "failed" | "skipped_not_configured" | "skipped_outside_window" | "skipped_no_opt_in";
  direction?: "outbound" | "inbound";
  media_id?: number | null;
  media_type?: string | null;
  reaction_emoji?: string | null;
  error_code?: number | null;
  error?: string | null;
  created_at: string;
};

type Props = {
  isOpen: boolean;
  onClose: () => void;
  entityType: "leads" | "clients";
  entityId: number;
  entityName: string;
  hasEmail: boolean;
  hasPhone: boolean;
  /** Leads only — the lead's email on file, used to default the "Schedule
   * meeting" panel's attendee field (Phase 6). Staff can still type a
   * different address there, e.g. if the prospect asked to use another. */
  entityEmail?: string | null;
  /** Leads only — set server-side for Meta error 131026, meaning this
   * recipient cannot currently receive WhatsApp messages. Kept distinct
   * from marketing suppression codes such as 131049. */
  whatsappUnreachable?: boolean;
  /** Called after a message successfully sends — e.g. a lead may have just
   * auto-advanced stage (New -> Contacted), so the caller should refetch. */
  onSent?: () => void;
};

const statusBadge: Record<MessageLog["status"], { variant: "success" | "warning" | "default"; label: string }> = {
  sent: { variant: "success", label: "Sent" },
  delivered: { variant: "success", label: "Delivered" },
  read: { variant: "success", label: "Read" },
  received: { variant: "default", label: "Received" },
  failed: { variant: "warning", label: "Failed" },
  skipped_not_configured: { variant: "default", label: "Not configured" },
  skipped_outside_window: { variant: "warning", label: "Needs template" },
  skipped_no_opt_in: { variant: "warning", label: "Needs opt-in" },
};

const statusIcon: Record<MessageLog["status"], React.ElementType | null> = {
  sent: CheckCircle2,
  delivered: CheckCircle2,
  read: CheckCheck,
  received: null,
  failed: AlertTriangle,
  skipped_not_configured: null,
  skipped_outside_window: AlertTriangle,
  skipped_no_opt_in: AlertTriangle,
};

function metaErrorHint(code?: number | null): string | null {
  if (code === 131049) {
    return "Meta withheld this marketing template. This does not mean the number is invalid. Wait at least 24 hours before any permitted retry; delivery is not guaranteed.";
  }
  if (code === 131050) {
    return "The recipient has opted out of marketing messages from PEGTech. The recorded opt-in was cleared; do not retry marketing messages.";
  }
  if (code === 131026) {
    return "Meta could not deliver to this WhatsApp recipient. Verify the number/account; this is the code used for the unreachable-number flag.";
  }
  return null;
}

type WhatsAppWindow = {
  within_window: boolean;
  last_inbound_at: string | null;
  cold_template_configured: boolean;
  whatsapp_opt_in: boolean;
};

// Phase 6 — real Google Calendar invite sending.
type MeetingDetection = {
  agreed: boolean;
  natural_language_datetime: string | null;
  iso_date_guess: string | null;
  iso_time_guess: string | null;
  confidence: "high" | "medium" | "low";
  reasoning: string;
};

type MeetingInviteResult = {
  id: number;
  status: "stub" | "sent" | "failed";
  stub: boolean;
  attendee_email: string;
  start_at: string;
  timezone: string;
  google_event_link: string | null;
  meet_link: string | null;
  error: string | null;
};

const COMMON_TIMEZONES = [
  "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles",
  "Europe/London", "Africa/Lagos", "UTC",
];

const MAX_ATTACHMENT_BYTES = 16 * 1024 * 1024; // keep in sync with api/app/routers/messaging.py

export function MessageCenterModal({ isOpen, onClose, entityType, entityId, entityName, hasEmail, hasPhone, entityEmail, whatsappUnreachable, onSent }: Props) {
  const { show } = useToast();
  const [tab, setTab] = useState<"email" | "whatsapp">(hasEmail ? "email" : "whatsapp");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [sending, setSending] = useState(false);
  const [history, setHistory] = useState<MessageLog[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [showEmoji, setShowEmoji] = useState(false);
  const [attachment, setAttachment] = useState<File | null>(null);
  const [drafting, setDrafting] = useState(false);
  // True when the last AI draft's own text claimed an action was already
  // completed (e.g. "I've sent the calendar invite"). The AI draft text
  // itself can never perform or guarantee that — a real invite only ever
  // goes out through the "Schedule meeting" flow below, which requires a
  // staff member to review and confirm the date/time first. The AI prompt
  // already says not to make this kind of claim, but that's not a
  // guarantee, and a false "already done" claim reaching a real lead is a
  // trust-damaging mistake worth a loud warning over.
  const [draftFalseCompletionClaim, setDraftFalseCompletionClaim] = useState(false);
  const [waWindow, setWaWindow] = useState<WhatsAppWindow | null>(null);

  // Phase 6 — "Schedule meeting" panel: AI-suggested or staff-entered
  // date/time, confirmed by a human before anything is actually sent.
  const [showMeetingPanel, setShowMeetingPanel] = useState(false);
  const [detectingMeeting, setDetectingMeeting] = useState(false);
  const [meetingDetection, setMeetingDetection] = useState<MeetingDetection | null>(null);
  const [meetingDate, setMeetingDate] = useState("");
  const [meetingTime, setMeetingTime] = useState("");
  const [meetingTimezone, setMeetingTimezone] = useState(
    Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"
  );
  const [meetingDuration, setMeetingDuration] = useState(15);
  const [meetingEmail, setMeetingEmail] = useState("");
  const [meetingAddMeetLink, setMeetingAddMeetLink] = useState(true);
  const [sendingInvite, setSendingInvite] = useState(false);
  const [lastInviteResult, setLastInviteResult] = useState<MeetingInviteResult | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const historyEndRef = useRef<HTMLDivElement>(null);
  const historyContainerRef = useRef<HTMLDivElement>(null);
  // Tracks whether the staff member is currently scrolled near the bottom
  // of the thread — background polling only auto-scrolls them to a new
  // message if they were already there, so it never yanks them away from
  // something they're reading further up in the history.
  const isNearBottomRef = useRef(true);
  const historyRef = useRef<MessageLog[]>([]);
  historyRef.current = history;

  function handleHistoryScroll() {
    const el = historyContainerRef.current;
    if (!el) return;
    isNearBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  }

  function loadHistory(isInitial = false) {
    if (isInitial) setLoadingHistory(true);
    const wasNearBottom = isNearBottomRef.current;
    api
      .get(`/api/admin/${entityType}/${entityId}/messages`)
      .then((r) => (r.ok ? r.json() : []))
      .then((data: MessageLog[]) => {
        const prev = historyRef.current;
        // Server returns newest-first; a genuinely new message (not just a
        // status update like sent -> delivered -> read) changes which
        // message is at the front of that list.
        const hasNewMessage = data[0]?.id !== prev[0]?.id;
        setHistory(data);
        if (hasNewMessage && (isInitial || wasNearBottom)) {
          // Wait a tick for the new rows to actually render before scrolling.
          setTimeout(() => historyEndRef.current?.scrollIntoView({ behavior: isInitial ? "auto" : "smooth" }), 50);
        }
      })
      .finally(() => {
        if (isInitial) setLoadingHistory(false);
      });
  }

  useEffect(() => {
    if (isOpen) {
      isNearBottomRef.current = true;
      loadHistory(true);
      setSubject("");
      setBody("");
      setAttachment(null);
      setShowEmoji(false);
      setDraftFalseCompletionClaim(false);
      setTab(hasEmail ? "email" : "whatsapp");
      setShowMeetingPanel(false);
      setMeetingDetection(null);
      setLastInviteResult(null);
      setMeetingEmail(entityEmail || "");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, entityId]);

  // Quietly re-check for new messages/reactions every few seconds while the
  // chat is open, instead of requiring a page reload. Pauses automatically
  // when the browser tab isn't visible.
  usePolling(() => loadHistory(false), 4000, isOpen);

  // Leads-only: Meta only allows free-text WhatsApp within 24h of the lead
  // messaging in first — check that *before* staff compose, not just after
  // a send gets rejected/skipped. Clients aren't checked (see backend note
  // in notifications.py — inbound messages aren't attributed to clients).
  useEffect(() => {
    if (isOpen && entityType === "leads" && tab === "whatsapp" && hasPhone) {
      api
        .get(`/api/admin/leads/${entityId}/whatsapp-window`)
        .then((r) => (r.ok ? r.json() : null))
        .then((data: WhatsAppWindow | null) => setWaWindow(data))
        .catch(() => setWaWindow(null));
    } else {
      setWaWindow(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, entityType, entityId, tab, hasPhone]);

  function handlePickFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // allow picking the same file again later
    if (!file) return;
    if (file.size > MAX_ATTACHMENT_BYTES) {
      show(`File too large — max ${MAX_ATTACHMENT_BYTES / (1024 * 1024)}MB.`, "error");
      return;
    }
    setAttachment(file);
  }

  function insertEmoji(emoji: string) {
    setBody((prev) => prev + emoji);
    setShowEmoji(false);
  }

  async function handleAiDraft() {
    setDrafting(true);
    setDraftFalseCompletionClaim(false);
    try {
      const res = await api.post(`/api/admin/leads/${entityId}/draft-outreach`, { channel: tab });
      const data = await res.json().catch(() => null);
      if (res.ok && data?.body) {
        setBody(data.body);
        if (tab === "email" && data.subject) setSubject(data.subject);
        if (data.possible_false_completion_claim) {
          setDraftFalseCompletionClaim(true);
          show("AI draft ready — it claims an action was already done, please check before sending.", "error");
        } else {
          show("AI draft ready — review before sending.", "success");
        }
      } else {
        show(data?.detail || "Couldn't generate a draft.", "error");
      }
    } catch {
      show("Network error — couldn't generate a draft.", "error");
    } finally {
      setDrafting(false);
    }
  }

  // Phase 6 — opens the scheduling panel and runs an AI pass over the
  // conversation looking for an already-agreed time to prefill. Staff
  // always review/edit the date and time before anything is sent — this
  // never sends on its own.
  async function handleOpenMeetingPanel() {
    setShowMeetingPanel(true);
    setLastInviteResult(null);
    setDetectingMeeting(true);
    try {
      const res = await api.get(`/api/admin/leads/${entityId}/meeting/detect`);
      const data: MeetingDetection | null = res.ok ? await res.json() : null;
      setMeetingDetection(data);
      if (data?.agreed) {
        if (data.iso_date_guess) setMeetingDate(data.iso_date_guess);
        if (data.iso_time_guess) setMeetingTime(data.iso_time_guess);
      }
    } catch {
      setMeetingDetection(null);
    } finally {
      setDetectingMeeting(false);
    }
  }

  async function handleSendInvite() {
    if (!meetingDate || !meetingTime || !meetingEmail) return;
    setSendingInvite(true);
    setLastInviteResult(null);
    try {
      const res = await api.post(`/api/admin/leads/${entityId}/meeting/invite`, {
        date: meetingDate,
        time: meetingTime,
        timezone: meetingTimezone,
        duration_minutes: meetingDuration,
        attendee_email: meetingEmail,
        add_meet_link: meetingAddMeetLink,
      });
      const data = await res.json().catch(() => null);
      if (res.ok && data) {
        setLastInviteResult(data);
        if (data.stub) {
          show("Google Calendar isn't connected yet — nothing was actually sent (see details below).", "info");
        } else if (data.status === "sent") {
          show("Calendar event created. Google was asked to notify the attendee; inbox delivery is not confirmed.", "success");
        } else {
          show(data.error || "Couldn't send the invite.", "error");
        }
      } else {
        show(data?.detail || "Couldn't send the invite.", "error");
      }
    } catch {
      show("Network error — couldn't send the invite.", "error");
    } finally {
      setSendingInvite(false);
    }
  }

  async function handleSend() {
    if (!body.trim() && !attachment) return;
    setSending(true);
    try {
      let res: Response;
      if (tab === "whatsapp" && attachment) {
        res = await uploadFile(`/api/admin/${entityType}/${entityId}/whatsapp-media`, attachment, { caption: body });
      } else {
        const path = tab === "email" ? "email" : "whatsapp";
        const payload = tab === "email" ? { subject, body } : { message: body };
        res = await api.post(`/api/admin/${entityType}/${entityId}/${path}`, payload);
      }
      const data = await res.json().catch(() => null);
      if (res.ok && data?.status === "sent") {
        show(`${tab === "email" ? "Email" : "WhatsApp message"} sent.`, "success");
        setSubject("");
        setBody("");
        setAttachment(null);
        setDraftFalseCompletionClaim(false);
        onSent?.();
      } else if (res.ok && data?.status === "skipped_not_configured") {
        show(`${tab === "email" ? "Resend" : "WhatsApp"} isn't configured yet — logged but not delivered.`, "info");
      } else if (res.ok && data?.status === "skipped_outside_window") {
        show(data?.error || "Outside WhatsApp's 24h window and no template is set up — logged but not delivered.", "error");
      } else if (res.ok && data?.status === "skipped_no_opt_in") {
        show(data?.error || "No documented WhatsApp opt-in is recorded — nothing was sent.", "error");
      } else if (res.ok) {
        show(data?.error || "Send failed — see history above.", "error");
        // A failed WhatsApp send may have just flipped this lead's
        // whatsapp_unreachable flag server-side — refresh so the "switch
        // to email" banner above shows up immediately instead of only
        // after the modal's reopened.
        onSent?.();
      } else {
        show(data?.detail || "Couldn't send message.", "error");
      }
      isNearBottomRef.current = true; // we just sent a message — definitely scroll to it
      loadHistory(true);
    } catch {
      show("Network error — couldn't send message.", "error");
    } finally {
      setSending(false);
    }
  }

  return (
    <Modal isOpen={isOpen} onClose={onClose} title={`Message ${entityName}`} size="xl" chatLayout>
      <div className="flex flex-col h-full min-h-0">
        {/* Tabs — fixed at top */}
        <div className="flex gap-2 flex-shrink-0 mb-3">
          <button
            onClick={() => setTab("email")}
            disabled={!hasEmail}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-full text-sm font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${
              tab === "email" ? "bg-gemini-gradient text-white" : "bg-white/5 text-slate-300 hover:bg-white/10"
            }`}
          >
            <Mail size={14} /> Email
          </button>
          <button
            onClick={() => setTab("whatsapp")}
            disabled={!hasPhone}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-full text-sm font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${
              tab === "whatsapp" ? "bg-gemini-gradient text-white" : "bg-white/5 text-slate-300 hover:bg-white/10"
            }`}
          >
            <MessageCircle size={14} /> WhatsApp
          </button>
        </div>

        {!hasEmail && tab === "email" && <p className="text-xs text-amber-400 flex-shrink-0 mb-2">No email address on file.</p>}
        {!hasPhone && tab === "whatsapp" && <p className="text-xs text-amber-400 flex-shrink-0 mb-2">No phone number on file.</p>}
        {hasPhone && tab === "whatsapp" && entityType === "leads" && whatsappUnreachable && (
          <div className="flex items-center justify-between gap-3 flex-shrink-0 mb-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2">
            <p className="text-xs text-red-300">
              Meta returned error 131026: this recipient cannot currently receive the message (for example, the number may not be registered on WhatsApp or the account may need updating). Verify through another channel; retrying alone won't fix it.
            </p>
            {hasEmail && (
              <button
                onClick={() => setTab("email")}
                className="shrink-0 text-xs px-3 py-1.5 rounded-lg border border-red-500/30 text-red-200 hover:bg-red-500/10 transition-colors whitespace-nowrap"
              >
                Switch to email
              </button>
            )}
          </div>
        )}
        {hasPhone && tab === "whatsapp" && entityType === "leads" && waWindow && !waWindow.within_window && !waWindow.whatsapp_opt_in && (
          <p className="text-xs flex-shrink-0 mb-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-amber-300">
            No inbound chat is open and no documented WhatsApp opt-in is recorded. Cold/template sends will be blocked. Record explicit consent and its source in the lead form first; a public number or wa.me check only confirms reachability, not opt-in.
          </p>
        )}
        {hasPhone && tab === "whatsapp" && entityType === "leads" && waWindow && !waWindow.within_window && waWindow.whatsapp_opt_in && (
          <p className="text-xs flex-shrink-0 mb-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-amber-300">
            {attachment
              ? "The current Cloud API integration cannot send media attachments outside the 24-hour service window. Ask the lead to message the API line first; a text template does not carry this attachment."
              : waWindow.cold_template_configured
                ? "No inbound message in the last 24h — with documented opt-in, your text will use the approved marketing template. Meta may still suppress delivery (for example, error 131049)."
                : "No inbound message in the last 24h, and no approved cold-outreach template is configured. WhatsApp will not send free text outside the service window."}
          </p>
        )}

        {/* History — scrollable, oldest at top, newest at bottom, like a real chat */}
        <div
          ref={historyContainerRef}
          onScroll={handleHistoryScroll}
          className="flex-1 min-h-0 overflow-y-auto rounded-2xl border border-white/10 bg-black/20 p-4 mb-3"
        >
          {loadingHistory ? (
            <p className="text-sm text-gray-500">Loading…</p>
          ) : history.length === 0 ? (
            <div className="h-full flex items-center justify-center">
              <p className="text-sm text-gray-500">No messages yet — say hello below 👋</p>
            </div>
          ) : (
            <div className="space-y-3">
              {[...history].reverse().map((m) => {
                const inbound = m.direction === "inbound";
                const StatusIcon = statusIcon[m.status];
                return (
                  <div
                    key={m.id}
                    className={`flex ${inbound ? "justify-start" : "justify-end"} ${m.reaction_emoji ? "mb-2" : ""}`}
                  >
                    <div
                      className={`relative max-w-[75%] rounded-2xl px-3.5 py-2.5 ${
                        inbound
                          ? "bg-white/[0.06] border border-gemini-blue/20 rounded-bl-sm"
                          : "bg-gemini-gradient/20 border border-white/10 rounded-br-sm"
                      }`}
                    >
                      {m.reaction_emoji && (
                        <span
                          className={`absolute -bottom-2.5 ${inbound ? "left-2" : "right-2"} flex items-center justify-center w-6 h-6 rounded-full bg-[#15151c] border border-white/15 text-sm leading-none shadow-md`}
                          title="Reaction"
                        >
                          {m.reaction_emoji}
                        </span>
                      )}
                      <div className="flex items-center gap-1.5 mb-1">
                        {inbound ? (
                          <Inbox size={11} className="text-gemini-blue" />
                        ) : m.channel === "email" ? (
                          <Mail size={11} className="text-gray-400" />
                        ) : (
                          <MessageCircle size={11} className="text-gray-400" />
                        )}
                        <span className="text-[10px] text-gray-400">
                          {inbound ? "Received" : m.channel === "email" ? m.subject || "(no subject)" : "WhatsApp"}
                        </span>
                        {m.trigger === "stage_change" && (
                          <Badge variant="default" className="text-[9px] px-1.5 py-0">Auto</Badge>
                        )}
                      </div>
                      <p className="text-sm text-gray-200 whitespace-pre-wrap break-words">{m.body.replace(/<[^>]+>/g, "")}</p>
                      {m.media_id != null && <MediaBubble mediaId={m.media_id} mediaType={m.media_type} />}
                      <div className="flex items-center gap-1.5 mt-1.5">
                        <span className="text-[10px] text-gray-500">{new Date(m.created_at).toLocaleString()}</span>
                        {!inbound && (
                          <Badge variant={statusBadge[m.status].variant} className="text-[9px] px-1.5 py-0 ml-auto">
                            {StatusIcon && <StatusIcon size={9} className="mr-0.5" />}
                            {statusBadge[m.status].label}
                          </Badge>
                        )}
                      </div>
                      {(m.error_code != null || m.error) && (
                        <div className="mt-1 space-y-0.5">
                          {m.error_code != null && (
                            <p className="text-[10px] font-semibold text-amber-300">Meta error {m.error_code}</p>
                          )}
                          {m.error && <p className="text-[10px] text-amber-500">{m.error}</p>}
                          {m.channel === "whatsapp" && metaErrorHint(m.error_code) && (
                            <p className="text-[10px] text-slate-400">{metaErrorHint(m.error_code)}</p>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
              <div ref={historyEndRef} />
            </div>
          )}
        </div>

        {/* Compose box — pinned at the bottom */}
        <div className="flex-shrink-0 space-y-2">
          {entityType === "leads" && (
            <div className="flex items-center gap-4 flex-wrap">
              {(tab === "email" ? hasEmail : hasPhone) && (
                <button
                  type="button"
                  onClick={handleAiDraft}
                  disabled={drafting}
                  className="flex items-center gap-1.5 text-xs text-gemini-purple hover:text-white transition-colors disabled:opacity-50"
                >
                  <Sparkles size={13} className={drafting ? "animate-pulse" : ""} />
                  {drafting ? "Drafting…" : "Draft with AI"}
                </button>
              )}
              <button
                type="button"
                onClick={() => (showMeetingPanel ? setShowMeetingPanel(false) : handleOpenMeetingPanel())}
                className="flex items-center gap-1.5 text-xs text-gemini-blue hover:text-white transition-colors"
              >
                <CalendarPlus size={13} />
                {showMeetingPanel ? "Hide scheduling" : "Schedule meeting"}
              </button>
            </div>
          )}
          {draftFalseCompletionClaim && (
            <p className="text-xs flex-shrink-0 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-red-300">
              This draft says an action (like sending an invite or document) was already done — the system can't
              actually do that, so check it's not a false claim before sending.
            </p>
          )}
          {showMeetingPanel && (
            <div className="flex-shrink-0 rounded-2xl border border-white/10 bg-white/[0.03] p-3 space-y-3">
              {detectingMeeting ? (
                <p className="text-xs text-gray-400">Checking the conversation for an agreed time…</p>
              ) : meetingDetection?.agreed ? (
                <p className="text-xs rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-emerald-300">
                  Looks like you agreed on <strong>{meetingDetection.natural_language_datetime}</strong>{" "}
                  ({meetingDetection.confidence} confidence) — fields below are prefilled, double-check before sending.
                </p>
              ) : meetingDetection ? (
                <p className="text-xs text-gray-400">
                  No clear agreed time found in the conversation yet — enter one manually below.
                </p>
              ) : null}

              <div className="grid grid-cols-2 gap-2">
                <Input type="date" label="Date" value={meetingDate} onChange={(e) => setMeetingDate(e.target.value)} />
                <Input type="time" label="Time" value={meetingTime} onChange={(e) => setMeetingTime(e.target.value)} />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <Select label="Timezone" value={meetingTimezone} onChange={(e) => setMeetingTimezone(e.target.value)}>
                  {COMMON_TIMEZONES.map((tz) => (
                    <option key={tz} value={tz}>{tz}</option>
                  ))}
                </Select>
                <Select label="Duration" value={meetingDuration} onChange={(e) => setMeetingDuration(Number(e.target.value))}>
                  <option value={15}>15 minutes</option>
                  <option value={30}>30 minutes</option>
                  <option value={60}>60 minutes</option>
                </Select>
              </div>
              <Input
                label="Attendee email"
                type="email"
                value={meetingEmail}
                onChange={(e) => setMeetingEmail(e.target.value)}
                placeholder="prospect@example.com"
              />
              <label className="flex items-center gap-2 text-xs text-gray-300">
                <input
                  type="checkbox"
                  checked={meetingAddMeetLink}
                  onChange={(e) => setMeetingAddMeetLink(e.target.checked)}
                  className="rounded border-white/20 bg-white/5"
                />
                <Video size={13} className="text-gray-400" /> Include a Google Meet link
              </label>

              <Button
                onClick={handleSendInvite}
                disabled={sendingInvite || !meetingDate || !meetingTime || !meetingEmail}
                size="sm"
                className="w-full justify-center"
              >
                <CalendarPlus size={14} />
                {sendingInvite ? "Sending…" : "Send Invite"}
              </Button>

              {lastInviteResult && (
                lastInviteResult.stub ? (
                  <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-300 space-y-1">
                    <p className="font-medium flex items-center gap-1.5"><AlertTriangle size={12} /> Not actually sent — Google Calendar isn't connected yet</p>
                    <p>
                      This would have created an event for <strong>{lastInviteResult.attendee_email}</strong> on{" "}
                      {new Date(lastInviteResult.start_at).toLocaleString()} ({lastInviteResult.timezone}) once Google OAuth is set up.
                      No invite was emailed and nothing was added to any calendar.
                    </p>
                  </div>
                ) : lastInviteResult.status === "sent" ? (
                  <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300 space-y-1.5">
                    <p className="font-medium flex items-center gap-1.5"><CheckCircle2 size={12} /> Calendar event created for {lastInviteResult.attendee_email}</p>
                    <p>Google was asked to send an attendee update; inbox delivery is not confirmed.</p>
                    <div className="flex items-center gap-3">
                      {lastInviteResult.google_event_link && (
                        <a href={lastInviteResult.google_event_link} target="_blank" rel="noreferrer" className="flex items-center gap-1 underline hover:text-white">
                          <ExternalLink size={11} /> View event
                        </a>
                      )}
                      {lastInviteResult.meet_link && (
                        <a href={lastInviteResult.meet_link} target="_blank" rel="noreferrer" className="flex items-center gap-1 underline hover:text-white">
                          <Video size={11} /> Join via Meet
                        </a>
                      )}
                    </div>
                  </div>
                ) : (
                  <p className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                    Failed to send: {lastInviteResult.error || "Unknown error."}
                  </p>
                )
              )}
            </div>
          )}
          {tab === "email" && (
            <Input label="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Subject line" />
          )}
          {tab === "whatsapp" && attachment && (
            <div className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-xs text-gray-300">
              {attachment.type.startsWith("image/") ? (
                <img src={URL.createObjectURL(attachment)} alt="" className="h-10 w-10 rounded object-cover" />
              ) : (
                <FileText size={18} className="text-gray-400 flex-shrink-0" />
              )}
              <span className="truncate flex-1">{attachment.name}</span>
              <span className="text-gray-500 flex-shrink-0">{(attachment.size / 1024).toFixed(0)}KB</span>
              <button onClick={() => setAttachment(null)} className="text-gray-400 hover:text-white flex-shrink-0">
                <X size={14} />
              </button>
            </div>
          )}
          <div className="flex items-end gap-2">
            {tab === "whatsapp" && (
              <div className="relative flex items-center gap-0.5 flex-shrink-0 pb-1">
                <button
                  type="button"
                  onClick={() => setShowEmoji((v) => !v)}
                  className="p-2 rounded-lg text-gray-400 hover:text-white hover:bg-white/10 transition-colors"
                  title="Insert emoji"
                >
                  <Smile size={18} />
                </button>
                {showEmoji && <EmojiPicker onSelect={insertEmoji} onClose={() => setShowEmoji(false)} />}
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="p-2 rounded-lg text-gray-400 hover:text-white hover:bg-white/10 transition-colors"
                  title="Attach image or document"
                >
                  <Paperclip size={18} />
                </button>
                <input ref={fileInputRef} type="file" className="hidden" onChange={handlePickFile} accept="image/*,video/*,audio/*,.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt" />
              </div>
            )}
            <div className="flex-1">
              <Textarea
                rows={2}
                value={body}
                onChange={(e) => {
                  setBody(e.target.value);
                  setDraftFalseCompletionClaim(false); // staff is editing — re-evaluate once they draft/send again
                }}
                placeholder={tab === "email" ? "<p>Hi there...</p>" : attachment ? "Add a caption (optional)..." : "Type a message..."}
              />
            </div>
            <Button
              onClick={handleSend}
              disabled={sending || (!body.trim() && !attachment) || (tab === "email" ? !hasEmail : !hasPhone)}
              size="sm"
              className="flex-shrink-0 mb-0.5"
            >
              <Send size={14} />
              {sending ? "Sending…" : "Send"}
            </Button>
          </div>
          {tab === "whatsapp" && (
            <p className="text-[11px] text-gray-500">
              WhatsApp only delivers free-form content within 24h of the contact messaging in first — otherwise Meta requires a pre-approved template.
            </p>
          )}
        </div>
      </div>
    </Modal>
  );
}
