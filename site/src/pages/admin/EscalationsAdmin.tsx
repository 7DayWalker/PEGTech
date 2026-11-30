/** Staff dashboard — escalations queue.
 *
 * Previously this list only ever existed as a cramped "Pending
 * Escalations" panel wedged at the bottom of the main Admin Portal
 * (queued items only, no way to see what had already been resolved).
 * This is the full equivalent of the other admin list pages (Clients,
 * Projects, Leads, Audit Reports) — a dedicated place to triage every
 * escalation, queued or resolved, backed by the same
 * GET/PUT /api/admin/escalations endpoints the dashboard used.
 */
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useTitle } from "../../lib/useTitle";
import { api } from "../../lib/api";
import { useToast } from "../../lib/Toast";
import { Card } from "../../components/Card";
import { Container } from "../../components/Section";
import { Badge } from "../../components/Badge";
import { GlowBackground } from "../../components/GlowBackground";
import { Modal } from "../../components/Modal";
import { Textarea } from "../../components/Input";
import { Button } from "../../components/Button";
import { ArrowLeft, ExternalLink, Sparkles, CheckCircle2 } from "lucide-react";

type Escalation = {
  id: number;
  source: string;
  sentiment?: string | null;
  reason: string;
  summary: string;
  ai_summary?: string | null;
  transcript?: string | null;
  status: string;
  contact_email?: string | null;
  contact_phone?: string | null;
  client_id?: number | null;
  lead_id?: number | null;
  created_at: string;
  resolved_at?: string | null;
  resolve_note?: string | null;
};

type StatusFilter = "queued" | "resolved" | "all";

export function EscalationsAdmin() {
  useTitle("Escalations — PEGTech Admin");
  const { show } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const [escalations, setEscalations] = useState<Escalation[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<StatusFilter>("queued");
  const [viewing, setViewing] = useState<Escalation | null>(null);
  const [resolveNote, setResolveNote] = useState("");
  const [resolvingId, setResolvingId] = useState<number | null>(null);

  function load() {
    setLoading(true);
    api.get("/api/admin/escalations").then(async (res) => {
      setEscalations(res.ok ? await res.json() : []);
      setLoading(false);
    }).catch(() => setLoading(false));
  }

  useEffect(load, []);

  // Deep-link support: ?escalation=<id> — lets the Dashboard's Daily
  // Briefing (and the dashboard stat card) open the exact flagged item
  // directly instead of dumping staff here to go hunt for it.
  useEffect(() => {
    const id = searchParams.get("escalation");
    if (!id || escalations.length === 0) return;
    const esc = escalations.find((e) => e.id === Number(id));
    if (esc) {
      setResolveNote("");
      setViewing(esc);
    } else {
      show("That escalation couldn't be found.", "error");
    }
    const next = new URLSearchParams(searchParams);
    next.delete("escalation");
    setSearchParams(next, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [escalations]);

  const queued = useMemo(() => escalations.filter((e) => e.status === "queued"), [escalations]);
  const resolved = useMemo(() => escalations.filter((e) => e.status === "resolved"), [escalations]);
  const visible = useMemo(() => {
    if (filter === "queued") return queued;
    if (filter === "resolved") return resolved;
    return escalations;
  }, [filter, queued, resolved, escalations]);

  async function resolveEscalation(id: number, note?: string) {
    setResolvingId(id);
    try {
      const res = await api.put(`/api/admin/escalations/${id}`, { resolve_note: note || "Resolved from dashboard." });
      if (res.ok) {
        const updated = await res.json();
        setEscalations((prev) => prev.map((e) => (e.id === id ? updated : e)));
        setViewing((prev) => (prev && prev.id === id ? null : prev));
        show("Escalation resolved.", "success");
      } else {
        show("Couldn't resolve escalation.", "error");
      }
    } finally {
      setResolvingId(null);
    }
  }

  function openEscalation(esc: Escalation) {
    setResolveNote("");
    setViewing(esc);
  }

  const TABS: { id: StatusFilter; label: string; count: number }[] = [
    { id: "queued", label: "Queued", count: queued.length },
    { id: "resolved", label: "Resolved", count: resolved.length },
    { id: "all", label: "All", count: escalations.length },
  ];

  return (
    <div className="relative overflow-hidden py-8 px-4 min-h-screen">
      <GlowBackground />
      <Container className="relative">
        <div className="flex items-center gap-3 mb-6">
          <Link to="/admin" className="text-gray-400 hover:text-white transition-colors">
            <ArrowLeft size={20} />
          </Link>
          <div className="flex-1">
            <h1 className="text-2xl font-bold text-white">
              <span className="text-gradient">Escalations</span>
            </h1>
            <p className="text-gray-400 text-sm">
              {queued.length} waiting for attention · {resolved.length} resolved
            </p>
          </div>
        </div>

        <div className="grid sm:grid-cols-3 gap-4 mb-6">
          <Card padding="md">
            <p className="text-xs text-gray-400 mb-1">Queued</p>
            <p className="text-2xl font-bold text-white">{queued.length}</p>
          </Card>
          <Card padding="md">
            <p className="text-xs text-gray-400 mb-1">Resolved</p>
            <p className="text-2xl font-bold text-white">{resolved.length}</p>
          </Card>
          <Card padding="md">
            <p className="text-xs text-gray-400 mb-1">Total</p>
            <p className="text-2xl font-bold text-white">{escalations.length}</p>
          </Card>
        </div>

        <div className="flex gap-2 mb-4">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setFilter(tab.id)}
              className={`text-sm px-3.5 py-1.5 rounded-lg border transition-colors ${
                filter === tab.id
                  ? "border-gemini-purple/40 bg-gemini-purple/10 text-white"
                  : "border-white/10 text-gray-400 hover:bg-white/5 hover:text-gray-200"
              }`}
            >
              {tab.label} <span className="text-xs opacity-70">({tab.count})</span>
            </button>
          ))}
        </div>

        {!loading && visible.length === 0 && (
          <Card padding="lg" className="text-center text-gray-400">
            {filter === "queued"
              ? "Nothing waiting for attention right now."
              : filter === "resolved"
                ? "Nothing's been resolved yet."
                : "No escalations have come in yet."}
          </Card>
        )}

        {!loading && visible.length > 0 && (
          <div className="space-y-2">
            {visible.map((esc) => (
              <Card
                key={esc.id}
                padding="md"
                className="cursor-pointer hover:bg-white/5 transition-colors"
                onClick={() => openEscalation(esc)}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap mb-1">
                      {esc.status === "resolved" ? (
                        <Badge className="border border-green-500/20 bg-green-500/10 text-green-400">
                          <CheckCircle2 size={11} className="inline mr-1 -mt-0.5" /> Resolved
                        </Badge>
                      ) : (
                        <Badge variant="warning">{esc.sentiment || "flagged"}</Badge>
                      )}
                      <span className="text-xs uppercase tracking-wide text-gray-500">{esc.source}</span>
                      <span className="text-xs text-gray-600">
                        {new Date(esc.created_at).toLocaleString()}
                      </span>
                    </div>
                    <p className="text-sm text-gray-200 truncate">{esc.ai_summary || esc.summary}</p>
                    {(esc.contact_email || esc.contact_phone) && (
                      <p className="text-xs text-green-400 mt-1">
                        {[esc.contact_email, esc.contact_phone].filter(Boolean).join(" · ")}
                      </p>
                    )}
                  </div>
                  {esc.status === "queued" && (
                    <button
                      onClick={(e) => { e.stopPropagation(); resolveEscalation(esc.id); }}
                      disabled={resolvingId === esc.id}
                      className="shrink-0 text-xs px-3 py-1.5 rounded-lg border border-white/10 text-gray-300 hover:bg-white/10 disabled:opacity-50 transition-colors"
                    >
                      {resolvingId === esc.id ? "Resolving…" : "Resolve"}
                    </button>
                  )}
                </div>
              </Card>
            ))}
          </div>
        )}
      </Container>

      <Modal isOpen={!!viewing} onClose={() => setViewing(null)} title="Escalation" size="lg">
        {viewing && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <Badge variant="warning">{viewing.sentiment || "flagged"}</Badge>
              <span className="text-gray-500">
                {viewing.source} · {new Date(viewing.created_at).toLocaleString()}
              </span>
              {viewing.client_id && (
                <Link
                  to={`/admin/clients?client=${viewing.client_id}&action=edit`}
                  className="ml-auto inline-flex items-center gap-1 text-gemini-blue hover:underline"
                >
                  View client <ExternalLink size={12} />
                </Link>
              )}
              {viewing.lead_id && (
                <Link
                  to={`/admin/leads?lead=${viewing.lead_id}&action=edit`}
                  className="ml-auto inline-flex items-center gap-1 text-gemini-blue hover:underline"
                >
                  View lead <ExternalLink size={12} />
                </Link>
              )}
              {!viewing.client_id && !viewing.lead_id && (
                <span className="ml-auto text-gray-500 italic">Anonymous website visitor — no linked record</span>
              )}
            </div>

            <div>
              <p className="text-xs uppercase tracking-wide text-gray-500 mb-1">Reason</p>
              <p className="text-sm text-gray-200">{viewing.reason}</p>
            </div>

            {/* A CSR-widget escalation has no Lead/Client record to call —
                this contact info (parsed from the chat transcript itself)
                is the only way a human can actually follow up directly,
                which is the whole mechanism behind the widget's "a
                teammate follows up within 2 minutes" promise. */}
            {(viewing.contact_email || viewing.contact_phone) ? (
              <div className="rounded-lg border border-green-500/20 bg-green-500/5 p-3">
                <p className="text-xs uppercase tracking-wide text-green-400 mb-1">Visitor contact — follow up directly</p>
                <p className="text-sm text-gray-200">
                  {[viewing.contact_email, viewing.contact_phone].filter(Boolean).join("  ·  ")}
                </p>
              </div>
            ) : (
              viewing.source === "csr_widget" && (
                <div className="rounded-lg border border-orange-500/20 bg-orange-500/5 p-3">
                  <p className="text-xs uppercase tracking-wide text-orange-400">
                    No contact info shared yet — only reachable if they're still in the chat window.
                  </p>
                </div>
              )
            )}

            <div>
              <p className="text-xs uppercase tracking-wide text-gray-500 mb-1 flex items-center gap-1">
                <Sparkles size={12} className="text-gemini-purple" /> AI summary
              </p>
              <p className="text-sm text-gray-200">{viewing.ai_summary || viewing.summary}</p>
            </div>

            {viewing.transcript && (
              <div>
                <p className="text-xs uppercase tracking-wide text-gray-500 mb-1">Transcript</p>
                <pre className="text-sm text-gray-300 whitespace-pre-wrap bg-black/30 rounded-lg p-3 max-h-60 overflow-y-auto font-sans">
                  {viewing.transcript}
                </pre>
              </div>
            )}

            {viewing.status === "resolved" ? (
              <div className="rounded-lg border border-green-500/20 bg-green-500/5 p-3">
                <p className="text-xs uppercase tracking-wide text-green-400 mb-1 flex items-center gap-1">
                  <CheckCircle2 size={12} /> Resolved {viewing.resolved_at && new Date(viewing.resolved_at).toLocaleString()}
                </p>
                {viewing.resolve_note && <p className="text-sm text-gray-200">{viewing.resolve_note}</p>}
              </div>
            ) : (
              <div>
                <p className="text-xs uppercase tracking-wide text-gray-500 mb-1">Resolution note (optional)</p>
                <Textarea
                  value={resolveNote}
                  onChange={(e) => setResolveNote(e.target.value)}
                  placeholder="What did you do about this?"
                  rows={2}
                />
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="ghost" onClick={() => setViewing(null)}>
                Close
              </Button>
              {viewing.status !== "resolved" && (
                <Button
                  type="button"
                  onClick={() => resolveEscalation(viewing.id, resolveNote)}
                  disabled={resolvingId === viewing.id}
                >
                  {resolvingId === viewing.id ? "Resolving…" : "Mark resolved"}
                </Button>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
