/** Admin portal — staff dashboard with stats and quick actions. */
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { api } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import { useToast } from "../lib/Toast";
import { Card } from "../components/Card";
import { Container } from "../components/Section";
import { Badge } from "../components/Badge";
import { GlowBackground } from "../components/GlowBackground";
import { WebsiteConversions } from "../components/WebsiteConversions";
import { Users, Folder, Mail, BarChart3, AlertTriangle, RefreshCw, Sparkles, Flame, Eye, MessageCircle, Siren, TrendingUp, Bot, Send } from "lucide-react";

const DASHBOARD_QUERY_EXAMPLES = [
  "How many hot leads are uncontacted right now?",
  "What bookings do we have this week?",
  "Summarize what's flagged in escalations.",
  "Which clients are at risk (red/amber health)?",
];

type DashboardQATurn = { question: string; answer: string; provider: string | null };

const BRIEFING_ICONS: Record<string, any> = {
  stale_hot_lead: Flame,
  import_flag: Eye,
  unread_message: MessageCircle,
  pending_escalation: Siren,
};

const BRIEFING_COLORS: Record<string, string> = {
  stale_hot_lead: "text-red-400",
  import_flag: "text-yellow-400",
  unread_message: "text-blue-400",
  pending_escalation: "text-orange-400",
};

/** Same HOT/WARM/COLD thresholds as the Leads page's AI priority badge,
 * so the color language is consistent wherever an ai_score shows up. */
function aiScoreClasses(score: number): string {
  if (score >= 75) return "bg-red-500/10 text-red-400 border-red-500/20";
  if (score >= 45) return "bg-amber-500/10 text-amber-400 border-amber-500/20";
  return "bg-white/5 text-gray-400 border-white/10";
}

export function AdminPortal() {
  useTitle("Admin Portal — PEGTech");
  const navigate = useNavigate();
  const { user, initializing } = useAuth();
  const [stats, setStats] = useState<any>(null);
  const [statsError, setStatsError] = useState<string | null>(null);
  const [statsLoading, setStatsLoading] = useState(true);
  const [briefing, setBriefing] = useState<any>(null);
  const [briefingLoading, setBriefingLoading] = useState(true);
  const [topLeads, setTopLeads] = useState<any[]>([]);
  const [topLeadsLoading, setTopLeadsLoading] = useState(true);
  const [dashQuestion, setDashQuestion] = useState("");
  const [dashHistory, setDashHistory] = useState<DashboardQATurn[]>([]);
  const [dashLoading, setDashLoading] = useState(false);
  const { show } = useToast();

  // Auth gating lives here, driven by the shared session state — NOT by
  // whether a single data call happens to succeed. That separation is the
  // whole fix: a flaky/erroring /api/admin/stats call used to look
  // identical to "you're not logged in" and would bounce straight back to
  // sign-in even with a perfectly valid session.
  useEffect(() => {
    if (!initializing && (!user || user.typ !== "staff")) {
      navigate("/signin");
    }
  }, [initializing, user, navigate]);

  function loadStats() {
    setStatsLoading(true);
    setStatsError(null);
    api.get("/api/admin/stats").then(async (res) => {
      if (res.ok) {
        setStats(await res.json());
      } else {
        let detail = "";
        try {
          detail = JSON.stringify(await res.json());
        } catch {
          detail = await res.text().catch(() => "");
        }
        setStatsError(`Couldn't load dashboard stats (${res.status}). ${detail}`);
      }
      setStatsLoading(false);
    }).catch((err) => {
      setStatsError(`Couldn't load dashboard stats: ${err}`);
      setStatsLoading(false);
    });
  }

  function loadBriefing() {
    setBriefingLoading(true);
    api.get("/api/admin/briefing").then(async (res) => {
      if (res.ok) {
        setBriefing(await res.json());
      }
      setBriefingLoading(false);
    }).catch(() => setBriefingLoading(false));
  }

  function loadTopLeads() {
    setTopLeadsLoading(true);
    api.get("/api/admin/leads/top-priority?limit=5").then(async (res) => {
      if (res.ok) {
        setTopLeads(await res.json());
      }
      setTopLeadsLoading(false);
    }).catch(() => setTopLeadsLoading(false));
  }

  async function askDashboard(text?: string) {
    const question = (text ?? dashQuestion).trim();
    if (!question || dashLoading) return;
    setDashQuestion("");
    setDashLoading(true);
    try {
      const res = await api.post("/api/admin/dashboard/query", { question });
      const data = await res.json().catch(() => ({}));
      if (res.status === 429) {
        show(data.detail || "Too many questions in a row — wait a moment.", "error");
        return;
      }
      if (!res.ok) {
        show(data.detail || "Couldn't get an answer. Please try again.", "error");
        return;
      }
      setDashHistory((prev) => [...prev, { question, answer: data.answer, provider: data.provider }]);
    } catch {
      show("Couldn't reach the dashboard assistant. Please try again.", "error");
    } finally {
      setDashLoading(false);
    }
  }

  useEffect(() => {
    if (user && user.typ === "staff") {
      loadStats();
      loadBriefing();
      loadTopLeads();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user]);

  if (initializing || !user || user.typ !== "staff") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-dark-900">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500"></div>
      </div>
    );
  }

  if (statsError && !stats) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-dark-900 px-4">
        <Card padding="lg" className="max-w-md text-center">
          <AlertTriangle size={28} className="mx-auto mb-3 text-orange-400" />
          <p className="text-white font-semibold mb-1">Dashboard data unavailable</p>
          <p className="text-sm text-gray-400 mb-4">{statsError}</p>
          <button onClick={loadStats} className="btn-primary text-sm px-4 py-2 inline-flex items-center gap-2 mx-auto">
            <RefreshCw size={15} />
            Retry
          </button>
        </Card>
      </div>
    );
  }

  if (statsLoading || !stats) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-dark-900">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500"></div>
      </div>
    );
  }

  return (
    <div className="relative overflow-hidden py-8 px-4">
        <GlowBackground />
        <Container className="relative">
          <div className="flex justify-between items-start mb-8">
            <div>
              <Badge variant="accent" className="mb-3 inline-block">Staff Dashboard</Badge>
              <h1 className="text-2xl font-bold text-white mb-1">
                <span className="text-gradient">Admin Portal</span>
              </h1>
              <p className="text-gray-400">Manage your agency operations</p>
            </div>
            <div className="flex items-center gap-2">
              <Link to="/admin/intake" className="btn-outline text-xs px-3 py-1.5">
                <Mail size={14} /> Intake Inbox
              </Link>
              <Link to="/admin/prospecting" className="btn-outline text-xs px-3 py-1.5">
                <Sparkles size={14} /> Prospecting
              </Link>
              <Link to="/admin/clients" className="btn-primary text-xs px-3 py-1.5">
                + New Client
              </Link>
            </div>
          </div>

          {/* Stats cards — each one is now a direct link into the section
              it summarizes (previously a dead-end "Quick Actions" card
              lower down the page duplicated three of these four
              destinations; removed that section and folded Audit Reports,
              its one unique destination, in here instead). */}
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-8">
            {[
              {
                label: "Clients",
                value: stats.total_clients,
                icon: Users,
                color: "text-gemini-blue",
                to: "/admin/clients",
              },
              {
                label: "Projects",
                value: stats.total_projects,
                icon: Folder,
                color: "text-green-400",
                to: "/admin/projects",
              },
              {
                label: "Leads",
                value: stats.total_leads,
                icon: Mail,
                color: "text-purple-400",
                to: "/admin/leads",
              },
              {
                label: "Audit Reports",
                value: stats.total_audits,
                icon: BarChart3,
                color: "text-gemini-blue",
                to: "/admin/audits",
              },
              {
                label: "Escalations",
                value: stats.pending_escalations,
                icon: AlertTriangle,
                color: "text-orange-400",
                to: "/admin/escalations",
              },
            ].map((stat) => (
              <Link key={stat.label} to={stat.to}>
                <Card
                  padding="md"
                  className="group hover:bg-white/5 hover:border-white/20 transition-colors h-full"
                >
                  <div className="flex justify-between items-start mb-2">
                    <div className={`w-10 h-10 rounded-xl bg-dark-700 flex items-center justify-center ${stat.color}`}>
                      <stat.icon size={20} />
                    </div>
                    <span className="text-xs text-gray-400">{stat.label}</span>
                  </div>
                  <div className="text-2xl font-bold text-white">
                    {stat.value}
                  </div>
                </Card>
              </Link>
            ))}
          </div>

          <WebsiteConversions />

          {/* Daily Briefing — "what needs attention today". Moved ahead of
              the Ask-your-dashboard/Top-Priority-Leads row below: it's the
              most time-sensitive content on the page (and only renders at
              all when there's something to flag), so it shouldn't split
              the two-column row underneath it. */}
          {!briefingLoading && briefing && briefing.items?.length > 0 && (
            <Card padding="lg" className="mb-8">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-bold text-white flex items-center gap-2">
                  <Sparkles size={18} className="text-gemini-purple" />
                  Daily Briefing
                </h3>
                <span className="text-xs text-gray-500">
                  {briefing.items.length} item{briefing.items.length === 1 ? "" : "s"} need attention
                </span>
              </div>
              {briefing.ai_summary && (
                <p className="text-sm text-gray-300 mb-4 pb-4 border-b border-white/10">
                  {briefing.ai_summary}
                </p>
              )}
              <div className="space-y-2">
                {briefing.items.slice(0, 8).map((item: any, idx: number) => {
                  const Icon = BRIEFING_ICONS[item.type] || AlertTriangle;
                  const color = BRIEFING_COLORS[item.type] || "text-gray-400";
                  const inner = (
                    <>
                      <div className={`w-7 h-7 rounded-lg bg-dark-700 flex items-center justify-center shrink-0 ${color}`}>
                        <Icon size={14} />
                      </div>
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-gray-200 truncate">{item.title}</p>
                        {item.detail && <p className="text-xs text-gray-500 truncate">{item.detail}</p>}
                      </div>
                    </>
                  );
                  const rowClass = "flex items-start gap-3 p-2.5 rounded-lg hover:bg-white/5 transition-colors w-full text-left";

                  // An escalation deep-links to its own detail (transcript
                  // + AI summary + resolve) on the dedicated Escalations
                  // page — there's often no Lead/Client record to deep-link
                  // to at all (an anonymous website visitor isn't either),
                  // so that page is the only place that ever shows the
                  // actual flagged content.
                  if (item.type === "pending_escalation") {
                    return (
                      <Link key={idx} to={`/admin/escalations?escalation=${item.escalation_id}`} className={rowClass}>
                        {inner}
                      </Link>
                    );
                  }

                  // Everything else deep-links to the specific record —
                  // previously these all pointed at the generic Leads/
                  // Clients list, leaving staff to go hunt for the one
                  // that was actually flagged.
                  const action = item.type === "unread_message" ? "message" : "edit";
                  const to = item.lead_id
                    ? `/admin/leads?lead=${item.lead_id}&action=${action}`
                    : item.client_id
                      ? `/admin/clients?client=${item.client_id}&action=${action}`
                      : "/admin/leads";
                  return (
                    <Link key={idx} to={to} className={rowClass}>
                      {inner}
                    </Link>
                  );
                })}
              </div>
            </Card>
          )}

          {/* "Ask your dashboard" + "Top Priority Leads" side by side, so
              staff reach Quick Actions without scrolling past two
              full-width cards. The Q&A card takes the full row on its own
              (lg:col-span-2) whenever there are no top leads to show yet
              — still loading, or every lead's already past New/Qualified
              — so it never sits awkwardly half-width next to empty space. */}
          <div className="grid lg:grid-cols-2 gap-4 mb-8">
            <Card padding="lg" className={!topLeadsLoading && topLeads.length > 0 ? "" : "lg:col-span-2"}>
              <div className="flex items-center gap-2 mb-1">
                <div className="w-8 h-8 rounded-lg bg-gemini-gradient flex items-center justify-center shrink-0">
                  <Bot size={16} className="text-white" />
                </div>
                <h3 className="text-lg font-bold text-white">Ask your dashboard</h3>
              </div>
              <p className="text-xs text-gray-500 mb-4 ml-10">
                Answers are grounded only in your real leads, clients, escalations, and bookings data — it'll say so if something isn't in there, rather than guess.
              </p>

              {dashHistory.length > 0 && (
                <div className="space-y-3 mb-4 max-h-80 overflow-y-auto pr-1">
                  {dashHistory.map((turn, i) => (
                    <div key={i} className="space-y-1.5">
                      <p className="text-sm text-gray-200 font-medium ml-10">{turn.question}</p>
                      <div className="flex items-start gap-2 ml-10">
                        <div className="w-5 h-5 rounded-md bg-dark-700 flex items-center justify-center shrink-0 mt-0.5">
                          <Sparkles size={10} className="text-gemini-purple" />
                        </div>
                        <p className="text-sm text-gray-300 bg-white/[0.03] border border-white/10 rounded-xl rounded-tl-sm px-3 py-2 flex-1">
                          {turn.answer}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {dashLoading && (
                <div className="flex items-center gap-1.5 ml-10 mb-4">
                  {[0, 1, 2].map((i) => (
                    <span
                      key={i}
                      className="w-1.5 h-1.5 rounded-full bg-gray-500 animate-bounce"
                      style={{ animationDelay: `${i * 0.15}s` }}
                    />
                  ))}
                </div>
              )}

              {dashHistory.length === 0 && !dashLoading && (
                <div className="flex flex-wrap gap-2 mb-4 ml-10">
                  {DASHBOARD_QUERY_EXAMPLES.map((q) => (
                    <button
                      key={q}
                      onClick={() => askDashboard(q)}
                      className="text-xs px-3 py-1.5 rounded-lg border border-white/10 bg-white/[0.03] text-gray-400 hover:bg-white/[0.08] hover:text-gray-200 transition-colors"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              )}

              <div className="flex gap-2 ml-10">
                <input
                  value={dashQuestion}
                  onChange={(e) => setDashQuestion(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && askDashboard()}
                  placeholder="Ask about your leads, clients, escalations, bookings…"
                  disabled={dashLoading}
                  className="flex-1 rounded-xl border border-white/10 bg-white/[0.04] px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-gemini-purple/50 focus:border-transparent disabled:opacity-60"
                />
                <button
                  onClick={() => askDashboard()}
                  disabled={dashLoading || !dashQuestion.trim()}
                  className="flex items-center justify-center w-10 h-10 shrink-0 rounded-xl bg-gemini-gradient text-white disabled:opacity-40 hover:opacity-90 active:scale-95 transition-all"
                  aria-label="Ask"
                >
                  <Send size={16} />
                </button>
              </div>
            </Card>

            {/* Top priority leads — highest AI-scored leads not yet won/lost */}
            {!topLeadsLoading && topLeads.length > 0 && (
              <Card padding="lg">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-lg font-bold text-white flex items-center gap-2">
                    <TrendingUp size={18} className="text-gemini-purple" />
                    Top Priority Leads
                  </h3>
                  <Link to="/admin/leads" className="text-xs text-gray-500 hover:text-gray-300 transition-colors">
                    View all leads →
                  </Link>
                </div>
                <div className="space-y-2">
                  {topLeads.map((lead: any) => (
                    <Link
                      key={lead.id}
                      to={`/admin/leads?lead=${lead.id}&action=edit`}
                      className="flex items-center gap-3 p-2.5 rounded-lg hover:bg-white/5 transition-colors"
                    >
                      <span
                        className={`inline-flex items-center justify-center w-9 h-9 rounded-lg text-sm font-bold border shrink-0 ${aiScoreClasses(lead.ai_score)}`}
                        title={lead.ai_score_reason || undefined}
                      >
                        {lead.ai_score}
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-medium text-gray-200 truncate">
                          {lead.business_name || lead.name}
                        </p>
                        {lead.ai_score_reason && (
                          <p className="text-xs text-gray-500 truncate">{lead.ai_score_reason}</p>
                        )}
                      </div>
                    </Link>
                  ))}
                </div>
              </Card>
            )}
          </div>

        </Container>
    </div>
  );
}
