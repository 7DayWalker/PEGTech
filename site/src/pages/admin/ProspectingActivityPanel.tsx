import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Archive, Check, Clipboard, Clock3, Loader2, MessageSquareText, Plus, StickyNote, X } from "lucide-react";
import { Badge } from "../../components/Badge";
import { Card } from "../../components/Card";
import { api } from "../../lib/api";
import { useToast } from "../../lib/Toast";

type EntityType = "company" | "person";
type ActivityType = "task" | "draft" | "contact_attempt" | "note";
type Activity = {
  id: number;
  entity_type: EntityType;
  entity_id: number;
  activity_type: ActivityType;
  channel?: string | null;
  subject: string;
  body_text?: string | null;
  outcome?: string | null;
  status: string;
  due_at?: string | null;
  completed_at?: string | null;
  created_at?: string | null;
};

type Props = {
  entityType: EntityType;
  entityId: number;
  entityLabel: string;
  optedOut?: boolean;
  canGenerateDraft?: boolean;
  onUpdated?: () => void;
  onClose?: () => void;
};

const inputClass = "w-full rounded-xl border border-white/10 bg-slate-950/60 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-blue-400 focus:outline-none";
const buttonClass = "inline-flex items-center justify-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-40";

async function readResponse<T>(res: Response, fallback: string): Promise<T> {
  let data: any = {};
  try { data = await res.json(); } catch { /* keep a useful fallback */ }
  if (!res.ok) throw new Error(typeof data?.detail === "string" ? data.detail : data?.detail ? JSON.stringify(data.detail) : fallback);
  return data as T;
}

function dateLabel(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function titleFor(type: ActivityType) {
  if (type === "contact_attempt") return "Log a manual contact attempt";
  if (type === "draft") return "Save a message draft";
  if (type === "task") return "Create a follow-up task";
  return "Add an internal note";
}

export function ProspectingActivityPanel({ entityType, entityId, entityLabel, optedOut = false, canGenerateDraft = false, onUpdated, onClose }: Props) {
  const { show } = useToast();
  const [items, setItems] = useState<Activity[]>([]);
  const [suppressed, setSuppressed] = useState(optedOut);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState<ActivityType | null>(null);
  const [channel, setChannel] = useState("email");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [outcome, setOutcome] = useState("attempted");
  const [dueAt, setDueAt] = useState("");
  const blocked = optedOut || suppressed;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get(`/api/admin/prospecting/activities?entity_type=${entityType}&entity_id=${entityId}&limit=50`);
      const data = await readResponse<{ items: Activity[]; suppressed?: boolean }>(res, "Could not load this lead's follow-up history.");
      setItems(data.items || []);
      setSuppressed(Boolean(optedOut || data.suppressed));
    } catch (error) {
      show(error instanceof Error ? error.message : "Could not load follow-up history.", "error");
    } finally {
      setLoading(false);
    }
  }, [entityType, entityId, optedOut, show]);

  useEffect(() => { void load(); }, [load]);

  const resetComposer = () => {
    setMode(null);
    setChannel("email");
    setSubject("");
    setBody("");
    setOutcome("attempted");
    setDueAt("");
  };

  const createActivity = async (event: FormEvent) => {
    event.preventDefault();
    if (!mode) return;
    const savedType = mode;
    const savedOutcome = outcome;
    setBusy(true);
    try {
      await readResponse<Activity>(await api.post("/api/admin/prospecting/activities", {
        entity_type: entityType,
        entity_id: entityId,
        activity_type: mode,
        channel: mode === "draft" || mode === "contact_attempt" || (mode === "task" && channel) ? channel : null,
        subject: subject.trim(),
        body_text: body.trim() || null,
        outcome: mode === "contact_attempt" ? outcome : null,
        due_at: mode === "task" && dueAt ? new Date(dueAt).toISOString() : null,
      }), "Could not save this follow-up item.");
      resetComposer();
      await load();
      onUpdated?.();
      show(savedType === "contact_attempt" && savedOutcome === "opted_out"
        ? "Opt-out recorded. PEGTech added a local suppression and blocked future contact actions."
        : savedType === "contact_attempt"
          ? "Manual contact outcome logged. PEGTech did not send the message."
          : "Follow-up item saved.", "success");
    } catch (error) {
      show(error instanceof Error ? error.message : "Could not save this follow-up item.", "error");
    } finally {
      setBusy(false);
    }
  };

  const generateDraft = async () => {
    setBusy(true);
    try {
      await readResponse<Activity>(await api.post("/api/admin/prospecting/drafts/generate", {
        entity_type: entityType,
        entity_id: entityId,
        channel: "email",
      }), "Could not generate a cold-email draft.");
      await load();
      onUpdated?.();
      show("Cold-email draft saved for staff review. Nothing was sent or scheduled.", "success");
    } catch (error) {
      show(error instanceof Error ? error.message : "Could not generate a cold-email draft.", "error");
    } finally {
      setBusy(false);
    }
  };

  const updateStatus = async (item: Activity, status: string) => {
    setBusy(true);
    try {
      await readResponse<Activity>(await api.put(`/api/admin/prospecting/activities/${item.id}`, { status }), "Could not update this follow-up item.");
      await load();
      show(status === "done" ? "Follow-up task completed." : status === "cancelled" ? "Follow-up task cancelled." : "Draft archived.", "success");
    } catch (error) {
      show(error instanceof Error ? error.message : "Could not update this follow-up item.", "error");
    } finally {
      setBusy(false);
    }
  };

  const copyDraft = async (item: Activity) => {
    const text = [item.subject, item.body_text].filter(Boolean).join("\n\n");
    try {
      await navigator.clipboard.writeText(text);
      show("Draft copied. Review it and send manually outside PEGTech.", "success");
    } catch {
      show("Clipboard access is unavailable. Select and copy the draft text manually.", "error");
    }
  };

  const begin = (next: ActivityType) => {
    resetComposer();
    setMode(next);
    if (next === "task") setSubject("Follow up");
    if (next === "draft") setSubject("Draft message");
    if (next === "contact_attempt") setSubject("Manual contact attempt");
    if (next === "note") setSubject("Internal note");
  };

  return (
    <Card className="border-blue-400/20 bg-blue-500/[0.035]">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.15em] text-blue-300">Manual follow-up · no sending</p>
          <h3 className="mt-1 text-lg font-bold text-white">Tasks & contact history</h3>
          <p className="mt-1 text-sm text-slate-400">{entityLabel} · drafts can only be copied; staff contact people outside PEGTech and log what happened.</p>
        </div>
        {onClose && <button onClick={onClose} className={`${buttonClass} border border-white/10 text-slate-300`}><X size={14} /> Close</button>}
      </div>

      {blocked && <p className="mt-3 rounded-xl border border-amber-400/20 bg-amber-500/[0.06] p-3 text-xs text-amber-100">This record is opted out or suppressed. New tasks, drafts and contact attempts are disabled; you may add an internal note.</p>}

      {!canGenerateDraft && !blocked && <p className="mt-3 rounded-xl border border-white/10 bg-white/[0.025] p-3 text-xs text-slate-400">Cold-email drafts unlock after staff approves the cited business/contact evidence, marks the record fit, selects a PEGTech offer, and verifies a publicly listed work email.</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        <button disabled={busy || blocked || !canGenerateDraft} onClick={() => void generateDraft()} className={`${buttonClass} bg-emerald-600 text-white hover:bg-emerald-500`}><MessageSquareText size={14} /> Generate cold email</button>
        <button disabled={busy || blocked} onClick={() => begin("task")} className={`${buttonClass} bg-blue-600 text-white hover:bg-blue-500`}><Plus size={14} /> New task</button>
        <button disabled={busy || blocked || !canGenerateDraft} onClick={() => begin("draft")} className={`${buttonClass} border border-white/10 bg-white/5 text-slate-200 hover:bg-white/10`}><MessageSquareText size={14} /> Write draft</button>
        <button disabled={busy || blocked} onClick={() => begin("contact_attempt")} className={`${buttonClass} border border-white/10 bg-white/5 text-slate-200 hover:bg-white/10`}><Clock3 size={14} /> Log contact</button>
        <button disabled={busy} onClick={() => begin("note")} className={`${buttonClass} border border-white/10 bg-white/5 text-slate-200 hover:bg-white/10`}><StickyNote size={14} /> Add note</button>
      </div>

      {mode && (
        <form onSubmit={(event) => void createActivity(event)} className="mt-4 grid gap-3 rounded-xl border border-white/10 bg-slate-950/40 p-4 md:grid-cols-2">
          <div className="md:col-span-2 flex items-center justify-between gap-2">
            <h4 className="font-semibold text-white">{titleFor(mode)}</h4>
            <button type="button" onClick={resetComposer} className="text-xs text-slate-400 hover:text-white">Cancel</button>
          </div>
          <label className="block"><span className="mb-1 block text-xs text-slate-300">Title</span><input required maxLength={255} value={subject} onChange={(event) => setSubject(event.target.value)} className={inputClass} /></label>
          {(mode === "draft" || mode === "contact_attempt" || mode === "task") && (
            <label className="block"><span className="mb-1 block text-xs text-slate-300">{mode === "task" ? "Planned channel (optional)" : "Channel"}</span><select required={mode !== "task"} value={channel} onChange={(event) => setChannel(event.target.value)} className={inputClass}><option value="email">Email</option><option value="phone">Phone</option><option value="whatsapp">WhatsApp</option><option value="linkedin">LinkedIn (manual)</option><option value="other">Other</option></select></label>
          )}
          {mode === "task" && <label className="block"><span className="mb-1 block text-xs text-slate-300">Due date (optional)</span><input type="datetime-local" value={dueAt} onChange={(event) => setDueAt(event.target.value)} className={inputClass} /></label>}
          {mode === "contact_attempt" && <label className="block"><span className="mb-1 block text-xs text-slate-300">Outcome</span><select value={outcome} onChange={(event) => setOutcome(event.target.value)} className={inputClass}><option value="attempted">Attempted</option><option value="connected">Connected</option><option value="no_answer">No answer</option><option value="replied">Replied</option><option value="meeting_requested">Meeting requested</option><option value="declined">Declined</option><option value="opted_out">Opted out</option></select></label>}
          {mode === "contact_attempt" && outcome === "opted_out" && <p className="rounded-lg border border-amber-400/20 bg-amber-500/[0.06] p-3 text-xs text-amber-100 md:col-span-2">Saving this outcome will mark the record opted out, add available identifiers to PEGTech's local suppression ledger, and disable future contact actions.</p>}
          <label className="block md:col-span-2"><span className="mb-1 block text-xs text-slate-300">{mode === "draft" ? "Message text" : mode === "contact_attempt" ? "Notes about the manual attempt / outcome" : mode === "task" ? "Task notes (optional)" : "Note"}</span><textarea required={mode === "draft" || mode === "note"} maxLength={4000} rows={mode === "draft" ? 6 : 3} value={body} onChange={(event) => setBody(event.target.value)} className={inputClass} /></label>
          <div className="md:col-span-2 flex flex-wrap items-center gap-2"><button disabled={busy} className={`${buttonClass} bg-emerald-600 text-white hover:bg-emerald-500`}>{busy ? <Loader2 className="animate-spin" size={14} /> : <Check size={14} />} Save</button>{mode === "draft" && <span className="text-xs text-slate-500">Save only. This does not send, schedule or open an email/WhatsApp action.</span>}</div>
        </form>
      )}

      <div className="mt-4 space-y-2">
        {loading ? <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="animate-spin" size={14} /> Loading history…</p> : items.length === 0 ? <p className="rounded-xl border border-dashed border-white/10 p-4 text-sm text-slate-500">No tasks, drafts or contact history yet.</p> : items.map((item) => (
          <article key={item.id} className="rounded-xl border border-white/10 bg-slate-950/30 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2"><strong className="text-sm text-white">{item.subject}</strong><Badge variant={item.activity_type === "contact_attempt" ? "accent" : item.activity_type === "task" && item.status === "open" ? "warning" : "default"}>{item.activity_type.replaceAll("_", " ")}</Badge>{item.channel && <span className="text-xs text-slate-400">{item.channel}</span>}{item.outcome && <span className="text-xs text-slate-400">· {item.outcome.replaceAll("_", " ")}</span>}</div>
              <span className="text-[11px] text-slate-500">{dateLabel(item.created_at)}</span>
            </div>
            {item.body_text && <p className="mt-2 whitespace-pre-wrap break-words text-sm text-slate-300">{item.body_text}</p>}
            {item.due_at && <p className="mt-2 text-xs text-slate-500">Due {dateLabel(item.due_at)}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              {item.activity_type === "draft" && item.status === "draft" && <><button disabled={busy} onClick={() => void copyDraft(item)} className={`${buttonClass} border border-white/10 text-slate-200`}><Clipboard size={13} /> Copy draft</button><button disabled={busy} onClick={() => void updateStatus(item, "archived")} className={`${buttonClass} border border-white/10 text-slate-400`}><Archive size={13} /> Archive</button></>}
              {item.activity_type === "task" && item.status === "open" && <><button disabled={busy || blocked} onClick={() => void updateStatus(item, "done")} className={`${buttonClass} bg-emerald-600/20 text-emerald-200`}><Check size={13} /> Complete</button><button disabled={busy} onClick={() => void updateStatus(item, "cancelled")} className={`${buttonClass} border border-white/10 text-slate-400`}><X size={13} /> Cancel task</button></>}
              {item.activity_type === "task" && item.status !== "open" && <span className="text-xs text-slate-500">Task {item.status}</span>}
              {item.activity_type === "draft" && item.status === "archived" && <span className="text-xs text-slate-500">Draft archived</span>}
              {(item.activity_type === "contact_attempt" || item.activity_type === "note") && <span className="text-xs text-slate-500">Logged · append-only history</span>}
            </div>
          </article>
        ))}
      </div>
    </Card>
  );
}
