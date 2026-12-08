import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { ArrowUpRight, CheckCircle2, ExternalLink, Loader2, Search, ShieldAlert, Sparkles } from "lucide-react";
import { Badge } from "../../components/Badge";
import { Card } from "../../components/Card";
import { api } from "../../lib/api";
import { useToast } from "../../lib/Toast";

const inputClass = "w-full rounded-xl border border-white/10 bg-slate-950/60 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-blue-400 focus:outline-none";
const buttonClass = "inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-40";

type SegmentOption = {
  id: number;
  name: string;
  slug: string;
  description?: string | null;
  offer?: string | null;
  criteria: string[];
  priority_rank: number;
  status: "active" | "paused" | "archived";
};
type SourceOption = { id: number; label: string; origin_url: string; hostname: string; status: string; use_permitted: boolean };
type ResearchMode = "prospects" | "company" | "competitors";
type Result = {
  result_index: number;
  title: string;
  url: string;
  domain: string;
  snippet: string;
  published_date?: string | null;
  last_updated?: string | null;
  fit_score?: number | null;
  fit_reason?: string | null;
};
type SearchResponse = {
  research_mode: ResearchMode;
  segment_id?: number | null;
  company_name?: string | null;
  provider: string;
  queries: string[];
  query_planned_by_ai: boolean;
  results_scored_by_ai: boolean;
  results: Result[];
  results_saved: boolean;
  notice: string;
};
type SearchStatus = {
  web_search_enabled: boolean;
  web_search_configured: boolean;
  web_search_ready: boolean;
  web_search_provider: string;
  web_search_supported_providers: string[];
  web_search_disabled_reason?: string | null;
  ai_research_ready: boolean;
};
type Draft = { companyName: string; evidence: string; reviewed: boolean };

async function readResponse<T>(res: Response, fallback: string): Promise<T> {
  let data: any = {};
  try { data = await res.json(); } catch { /* keep a useful fallback */ }
  if (!res.ok) throw new Error(typeof data?.detail === "string" ? data.detail : data?.detail ? JSON.stringify(data.detail) : fallback);
  return data as T;
}

function originFor(url: string): string {
  return new URL(url).origin;
}

function initialDraft(result: Result): Draft {
  return { companyName: result.title.slice(0, 255), evidence: "", reviewed: false };
}

export function ProspectingResearchPanel({
  segments,
  sources,
  onUpdated,
}: {
  segments: SegmentOption[];
  sources: SourceOption[];
  onUpdated?: () => void;
}) {
  const { show } = useToast();
  const activeSegments = useMemo(() => segments.filter((item) => item.status === "active"), [segments]);
  const approvedSources = useMemo(() => sources.filter((item) => item.status === "approved" && item.use_permitted), [sources]);
  const [status, setStatus] = useState<SearchStatus | null>(null);
  const [researchMode, setResearchMode] = useState<ResearchMode>("prospects");
  const [segmentId, setSegmentId] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [market, setMarket] = useState("Lagos, Nigeria");
  const [countryCode, setCountryCode] = useState("NG");
  const [focus, setFocus] = useState("");
  const [response, setResponse] = useState<SearchResponse | null>(null);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [proposedDomains, setProposedDomains] = useState<Record<string, boolean>>({});
  const [stagedUrls, setStagedUrls] = useState<Record<string, boolean>>({});
  const [loading, setLoading] = useState(false);
  const [savingUrl, setSavingUrl] = useState<string | null>(null);

  useEffect(() => {
    if (activeSegments.length && !activeSegments.some((item) => String(item.id) === segmentId)) {
      setSegmentId(String(activeSegments.find((item) => item.priority_rank === 1)?.id || activeSegments[0].id));
    }
  }, [activeSegments, segmentId]);

  useEffect(() => {
    let cancelled = false;
    void api.get("/api/admin/prospecting/status").then((res) => readResponse<SearchStatus & Record<string, any>>(res, "Could not load search status."))
      .then((data) => { if (!cancelled) setStatus(data); })
      .catch((error) => { if (!cancelled) show(error instanceof Error ? error.message : "Could not load web-search status.", "error"); });
    return () => { cancelled = true; };
  }, [show]);

  const selectResearchMode = (next: ResearchMode) => {
    setResearchMode(next);
    setResponse(null);
    setDrafts({});
    setProposedDomains({});
    setStagedUrls({});
  };

  const search = async (event: FormEvent) => {
    event.preventDefault();
    if (researchMode === "prospects" && !segmentId) { show("Choose an active ICP before searching for prospects.", "error"); return; }
    if (researchMode !== "prospects" && !companyName.trim()) { show("Enter a company or competitor name to research.", "error"); return; }
    setLoading(true);
    setResponse(null);
    setDrafts({});
    setProposedDomains({});
    setStagedUrls({});
    try {
      const res = await api.post("/api/admin/prospecting/research/search", {
        research_mode: researchMode,
        segment_id: researchMode === "prospects" ? Number(segmentId) : null,
        company_name: researchMode === "prospects" ? null : companyName.trim(),
        market: market.trim(),
        country_code: countryCode,
        focus: focus.trim() || null,
        max_results: 8,
      });
      const data = await readResponse<SearchResponse>(res, "Could not search for companies.");
      setResponse(data);
      setDrafts(Object.fromEntries(data.results.map((result) => [result.url, initialDraft(result)])));
      if (!data.results.length) show("Search completed, but no eligible company pages were returned. Try a clearer market or focus.", "info");
    } catch (error) {
      show(error instanceof Error ? error.message : "Company web search failed.", "error");
      try {
        const statusRes = await api.get("/api/admin/prospecting/status");
        setStatus(await readResponse<SearchStatus>(statusRes, "Could not refresh web-search status."));
      } catch { /* keep the original search error */ }
    } finally {
      setLoading(false);
    }
  };

  const editDraft = (url: string, patch: Partial<Draft>) => {
    setDrafts((current) => ({ ...current, [url]: { ...(current[url] || { companyName: "", evidence: "", reviewed: false }), ...patch } }));
  };

  const proposeSource = async (result: Result) => {
    setSavingUrl(result.url);
    try {
      await readResponse<SourceOption>(await api.post("/api/admin/prospecting/sources", {
        label: result.domain,
        origin_url: originFor(result.url),
        terms_url: null,
        privacy_policy_url: null,
      }), "Could not propose this website for owner review.");
      setProposedDomains((current) => ({ ...current, [result.domain]: true }));
      onUpdated?.();
      show("Website proposed. An owner must review its permission, terms and privacy before any candidate from this host can be staged.", "success");
    } catch (error) {
      show(error instanceof Error ? error.message : "Could not propose this website.", "error");
    } finally {
      setSavingUrl(null);
    }
  };

  const stageCompany = async (result: Result) => {
    const draft = drafts[result.url] || initialDraft(result);
    const approved = approvedSources.find((source) => source.hostname.toLowerCase() === result.domain.toLowerCase());
    if (!approved) { show("This exact host is not owner-approved. Propose it for source review first.", "error"); return; }
    if (!draft.reviewed) { show("Open and review the cited page before staging this company.", "error"); return; }
    if (draft.companyName.trim().length < 2 || draft.evidence.trim().length < 10) { show("Enter a verified company name and a short evidence summary from the page.", "error"); return; }
    setSavingUrl(result.url);
    try {
      await readResponse<any>(await api.post("/api/admin/prospecting/companies", {
        company_name: draft.companyName.trim(),
        segment_id: Number(segmentId),
        website_url: null,
        company_domain: null,
        industry: null,
        description: null,
        city: null,
        region: null,
        country_code: null,
        source_urls: [result.url],
        source_evidence: draft.evidence.trim(),
        fit_score: result.fit_score ?? null,
        fit_notes: result.fit_reason ? `AI triage — unverified: ${result.fit_reason}` : null,
      }), "Could not stage this company for review.");
      setStagedUrls((current) => ({ ...current, [result.url]: true }));
      onUpdated?.();
      show("Company staged in PEGTech for human source and fit review. No person or email was added.", "success");
    } catch (error) {
      show(error instanceof Error ? error.message : "Could not stage this company.", "error");
    } finally {
      setSavingUrl(null);
    }
  };

  const orderedResults = useMemo(() => {
    if (!response) return [];
    return [...response.results].sort((a, b) => (b.fit_score ?? -1) - (a.fit_score ?? -1) || a.result_index - b.result_index);
  }, [response]);

  return (
    <Card className="border-emerald-400/20 bg-emerald-500/[0.035]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-emerald-300">PEGTech lead workflow · public-web research</p>
          <h2 className="mt-1 text-xl font-bold text-white">Research companies & discover prospects</h2>
          <p className="mt-1 max-w-3xl text-sm text-slate-400">Explore a company or competitor, then use an ICP to find potential customer businesses. AI query planning and fit triage are suggestions; this workflow does not search personal profiles, crawl pages, or find contact details.</p>
        </div>
        <Badge variant={status?.web_search_ready ? "success" : "warning"}>{status?.web_search_ready ? `Web search ready · ${status.web_search_provider}` : "Search off / not configured"}</Badge>
      </div>

      <div className="mt-4 grid gap-2 lg:grid-cols-5" aria-label="Lead research steps">
        {[
          ["1", "Set campaign / ICP", "active"],
          ["2", "Research companies & competitors", "active"],
          ["3", "Find and qualify target companies", "active"],
          ["4", "Verify decision-makers", "later"],
          ["5", "Draft & log manual follow-up", "later"],
        ].map(([number, label, state]) => <div key={number} className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs ${state === "active" ? "border-emerald-400/20 bg-emerald-500/[0.06] text-emerald-100" : "border-white/10 bg-slate-950/20 text-slate-500"}`}><span className="flex h-5 w-5 items-center justify-center rounded-full border border-current font-semibold">{number}</span>{label}</div>)}
      </div>

      {!status?.web_search_ready && (
        <div className="mt-4 flex items-start gap-2 rounded-xl border border-amber-400/20 bg-amber-500/[0.06] p-3 text-xs text-amber-100">
          <ShieldAlert size={15} className="mt-0.5 shrink-0" />
          <div><strong>Search is fail-closed.</strong> {status?.web_search_disabled_reason || "The server has not reported web-search readiness yet."} Supported providers: {status?.web_search_supported_providers?.join(", ") || "perplexity, tavily"}. Set <code>PEGTECH_PROSPECTING_SEARCH_PROVIDER</code> to match your API key provider, and keep the key in the server-side <code>PEGTECH_PROSPECTING_SEARCH_API_KEY</code> secret—never in browser code.</div>
        </div>
      )}

      <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Research mode">
        {([ ["prospects", "Find prospect companies"], ["company", "Research a company"], ["competitors", "Explore competitors"] ] as const).map(([mode, label]) => <button key={mode} type="button" onClick={() => selectResearchMode(mode)} aria-pressed={researchMode === mode} className={`${buttonClass} border ${researchMode === mode ? "border-emerald-300/40 bg-emerald-500/15 text-emerald-100" : "border-white/10 bg-white/5 text-slate-300"}`}>{label}</button>)}
      </div>

      <form onSubmit={(event) => void search(event)} className="mt-4 grid gap-3 lg:grid-cols-4">
        {researchMode === "prospects" ? (
          <label className="block lg:col-span-2"><span className="mb-1 block text-xs font-medium text-slate-300">Campaign / ICP</span><select required value={segmentId} onChange={(event) => setSegmentId(event.target.value)} className={inputClass}><option value="">Select an active ICP</option>{activeSegments.map((segment) => <option key={segment.id} value={segment.id}>{segment.name} · Priority {segment.priority_rank}</option>)}</select></label>
        ) : (
          <label className="block lg:col-span-2"><span className="mb-1 block text-xs font-medium text-slate-300">{researchMode === "company" ? "Company to research" : "Competitor / reference company"}</span><input required maxLength={200} value={companyName} onChange={(event) => setCompanyName(event.target.value)} className={inputClass} placeholder="Company name only" /></label>
        )}
        <label className="block"><span className="mb-1 block text-xs font-medium text-slate-300">Market / area</span><input required maxLength={120} value={market} onChange={(event) => setMarket(event.target.value)} className={inputClass} placeholder="Lagos, Nigeria" /></label>
        <label className="block"><span className="mb-1 block text-xs font-medium text-slate-300">Country</span><select value={countryCode} onChange={(event) => setCountryCode(event.target.value)} className={inputClass}><option value="NG">Nigeria</option><option value="US">United States</option><option value="CA">Canada</option><option value="GB">United Kingdom</option><option value="GH">Ghana</option><option value="KE">Kenya</option><option value="ZA">South Africa</option></select></label>
        <label className="block lg:col-span-3"><span className="mb-1 block text-xs font-medium text-slate-300">{researchMode === "prospects" ? "Optional company focus" : "Optional research angle"}</span><input maxLength={200} value={focus} onChange={(event) => setFocus(event.target.value)} className={inputClass} placeholder={researchMode === "prospects" ? "For example: private secondary schools with a public website" : "For example: services, locations, pricing or market positioning"} /></label>
        <div className="flex items-end"><button disabled={loading || !status?.web_search_ready || (researchMode === "prospects" && !activeSegments.length) || (researchMode !== "prospects" && !companyName.trim()) || !market.trim()} className={`${buttonClass} w-full bg-emerald-600 text-white hover:bg-emerald-500`}><Search size={15} /> {loading ? "Searching…" : researchMode === "prospects" ? "Find prospect companies" : researchMode === "company" ? "Research company" : "Explore competitors"}</button></div>
      </form>

      <p className="mt-3 text-xs leading-5 text-slate-500">Search requests use business-level company terms and exclude social/profile domains. Results stay in this browser view only. Prospect candidates can enter PEGTech only after a staff member verifies the cited page and the exact host is owner-approved. Company/competitor research is read-only; source approval is not consent to market to a person.</p>

      {response && (
        <section className="mt-5 border-t border-white/10 pt-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div><div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold text-white">{response.research_mode === "prospects" ? "Prospect company candidates" : response.research_mode === "company" ? `Company research · ${response.company_name}` : `Competitor research · ${response.company_name}`}</h3><Badge variant="default">{response.results.length} result page(s)</Badge>{response.query_planned_by_ai && <Badge variant="accent"><Sparkles size={11} className="mr-1 inline" />AI query plan</Badge>}{response.results_scored_by_ai && <Badge variant="accent">AI fit triage</Badge>}</div><p className="mt-1 text-xs text-slate-500">Search terms: {response.queries.join(" · ")}</p></div>
            <button disabled={loading} onClick={() => { setResponse(null); setDrafts({}); }} className={`${buttonClass} border border-white/10 text-slate-300`}>Clear results</button>
          </div>
          {orderedResults.length === 0 ? <p className="mt-3 rounded-xl border border-dashed border-white/10 p-4 text-sm text-slate-500">No eligible company pages matched this query.</p> : (
            <div className="mt-3 space-y-3">
              {orderedResults.map((result) => {
                const source = sources.find((item) => item.hostname.toLowerCase() === result.domain.toLowerCase());
                const approved = source?.status === "approved" && source.use_permitted;
                const pending = source?.status === "pending" || proposedDomains[result.domain];
                const draft = drafts[result.url] || initialDraft(result);
                const saving = savingUrl === result.url;
                const staged = stagedUrls[result.url];
                return (
                  <article key={result.url} className="rounded-2xl border border-white/10 bg-slate-950/30 p-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">{result.fit_score != null && <Badge variant={result.fit_score >= 75 ? "success" : result.fit_score >= 45 ? "accent" : "default"}>AI fit {result.fit_score}/100</Badge>}<span className="text-xs text-slate-500">{result.domain}{result.published_date ? ` · ${result.published_date}` : ""}</span></div>
                        <a href={result.url} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex items-start gap-2 text-base font-semibold text-blue-300 hover:text-blue-200">{result.title}<ExternalLink size={14} className="mt-1 shrink-0" /></a>
                        {result.snippet && <p className="mt-2 text-sm leading-6 text-slate-300">{result.snippet}</p>}
                        {result.fit_reason && <p className="mt-2 text-xs text-emerald-100"><strong>AI triage (unverified):</strong> {result.fit_reason}</p>}
                        {result.last_updated && <p className="mt-1 text-[11px] text-slate-500">Page last updated: {result.last_updated || "unknown"}</p>}
                      </div>
                      {staged && <Badge variant="success"><CheckCircle2 size={12} className="mr-1 inline" />Staged</Badge>}
                    </div>

                    {response.research_mode === "prospects" && !staged && (
                      <div className="mt-4 grid gap-3 border-t border-white/10 pt-4 lg:grid-cols-2">
                        <label className="block"><span className="mb-1 block text-xs font-medium text-slate-300">Company name · verify and edit</span><input maxLength={255} value={draft.companyName} onChange={(event) => editDraft(result.url, { companyName: event.target.value })} className={inputClass} /></label>
                        <label className="block"><span className="mb-1 block text-xs font-medium text-slate-300">Evidence summary from the cited page</span><textarea rows={2} maxLength={4000} value={draft.evidence} onChange={(event) => editDraft(result.url, { evidence: event.target.value })} className={inputClass} placeholder="Summarize the business facts you personally verified on this page." /></label>
                        <label className="flex items-start gap-2 text-xs text-slate-300 lg:col-span-2"><input type="checkbox" checked={draft.reviewed} onChange={(event) => editDraft(result.url, { reviewed: event.target.checked })} className="mt-0.5 accent-emerald-500" /><span>I opened and reviewed this page. The company name and evidence above reflect what it explicitly says.</span></label>
                        <div className="flex flex-wrap items-center gap-2 lg:col-span-2">
                          {approved ? (
                            <button disabled={saving || !draft.reviewed || draft.evidence.trim().length < 10 || draft.companyName.trim().length < 2} onClick={() => void stageCompany(result)} className={`${buttonClass} bg-blue-600 text-white hover:bg-blue-500`}><ArrowUpRight size={14} /> Add to company review queue</button>
                          ) : pending ? (
                            <span className="rounded-lg border border-amber-400/20 bg-amber-500/[0.05] px-3 py-2 text-xs text-amber-100">Source is pending owner review. Refresh this page after the owner approves it.</span>
                          ) : (
                            <button disabled={saving} onClick={() => void proposeSource(result)} className={`${buttonClass} border border-amber-300/20 bg-amber-500/10 text-amber-100 hover:bg-amber-500/20`}><ShieldAlert size={14} /> Propose this host for owner review</button>
                          )}
                          {!approved && source?.status === "paused" && <span className="text-xs text-slate-500">Source is paused; ask the owner to re-review it.</span>}
                          {!approved && source?.status === "rejected" && <span className="text-xs text-slate-500">This host was rejected and cannot be used.</span>}
                          {saving && <Loader2 className="animate-spin text-slate-400" size={15} />}
                        </div>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}
          <p className="mt-3 text-xs leading-5 text-slate-400">{response.notice}</p>
          {response.research_mode === "prospects" && <p className="mt-2 flex items-center gap-2 text-[11px] text-slate-500"><ShieldAlert size={12} /> Search ranking and AI fit scores are suggestions, not verification. Every staged company remains pending human review.</p>}
        </section>
      )}
    </Card>
  );
}
