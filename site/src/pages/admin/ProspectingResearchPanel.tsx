import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { CheckCircle2, ExternalLink, Loader2, Search, ShieldAlert, Sparkles } from "lucide-react";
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
  priority_rank: number;
  status: "active" | "paused" | "archived";
};
type SourceOption = {
  id: number;
  label: string;
  origin_url: string;
  hostname: string;
  source_type: "public_business_directory" | "official_business_website";
  status: string;
  use_permitted: boolean;
};
type DiscoveryResult = {
  result_index: number;
  title: string;
  url: string;
  domain: string;
  snippet: string;
  source_type: string;
  source_label: string;
  fit_score?: number | null;
  fit_reason?: string | null;
  suggested_for_inspection: boolean;
  queued_for_inspection: boolean;
};
type DiscoveryRun = {
  id: number;
  source_id: number;
  source_label?: string | null;
  page_urls: string[];
  pages_requested: number;
  pages_fetched: number;
  companies_staged: number;
  prospects_staged: number;
  suppressed_skipped: number;
  status: string;
  error?: string | null;
};
type DiscoveryResponse = {
  business_type: string;
  market: string;
  country_code: string;
  service_need?: string | null;
  provider: string;
  queries: string[];
  results_scored_by_ai: boolean;
  results: DiscoveryResult[];
  approved_catalog_result_count: number;
  unapproved_source_result_count: number;
  unsafe_or_blocked_url_count: number;
  candidate_page_count: number;
  queued_page_count: number;
  skipped_busy_source_count: number;
  skipped_source_cooldown_count: number;
  runs: DiscoveryRun[];
  notice: string;
};
type SearchStatus = {
  web_search_enabled: boolean;
  web_search_configured: boolean;
  web_search_ready: boolean;
  web_search_provider: string;
  web_search_supported_providers: string[];
  web_search_disabled_reason?: string | null;
  crawl_enabled: boolean;
  crawl_disabled_reason?: string | null;
  approved_source_count: number;
};

async function readResponse<T>(res: Response, fallback: string): Promise<T> {
  let data: any = {};
  try { data = await res.json(); } catch { /* preserve a clear fallback */ }
  if (!res.ok) throw new Error(typeof data?.detail === "string" ? data.detail : data?.detail ? JSON.stringify(data.detail) : fallback);
  return data as T;
}

function sourceTypeLabel(value: string): string {
  return value === "official_business_website" ? "Official business website" : "Public business directory";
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
  const [businessType, setBusinessType] = useState("");
  const [market, setMarket] = useState("Lagos");
  const [countryCode, setCountryCode] = useState("NG");
  const [serviceNeed, setServiceNeed] = useState("");
  const [segmentId, setSegmentId] = useState("");
  const [response, setResponse] = useState<DiscoveryResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void api.get("/api/admin/prospecting/status")
      .then((res) => readResponse<SearchStatus>(res, "Could not load prospecting status."))
      .then((data) => { if (!cancelled) setStatus(data); })
      .catch((error) => { if (!cancelled) show(error instanceof Error ? error.message : "Could not load prospecting status.", "error"); });
    return () => { cancelled = true; };
  }, [show]);

  const canSearch = Boolean(
    status?.web_search_ready && status.crawl_enabled && approvedSources.length > 0 &&
    businessType.trim().length >= 2 && market.trim().length >= 2 && /^[A-Za-z]{2}$/.test(countryCode.trim()),
  );

  const searchAndStage = async (event: FormEvent) => {
    event.preventDefault();
    if (!businessType.trim() || !market.trim() || !/^[A-Za-z]{2}$/.test(countryCode.trim())) {
      show("Enter a business category, market/location, and two-letter country code.", "error");
      return;
    }
    setLoading(true);
    setResponse(null);
    try {
      const res = await api.post("/api/admin/prospecting/businesses/discover", {
        business_type: businessType.trim(),
        market: market.trim(),
        country_code: countryCode.trim().toUpperCase(),
        service_need: serviceNeed.trim() || null,
        segment_id: segmentId ? Number(segmentId) : null,
        max_results: 8,
      });
      const data = await readResponse<DiscoveryResponse>(res, "Could not search for businesses.");
      setResponse(data);
      onUpdated?.();
      if (!data.queued_page_count) {
        if (!data.approved_catalog_result_count) {
          show("Search returned no citations from the owner-approved source catalog. No page was inspected.", "info");
        } else {
          show("No page was queued. Check relevance suggestions, source run limits, and crawl status.", "info");
        }
      } else {
        show(`${data.queued_page_count} approved-source page(s) queued for bounded inspection.`, "success");
      }
    } catch (error) {
      show(error instanceof Error ? error.message : "Business discovery failed.", "error");
      try {
        const res = await api.get("/api/admin/prospecting/status");
        setStatus(await readResponse<SearchStatus>(res, "Could not refresh status."));
      } catch { /* preserve the original search error */ }
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card className="border-emerald-400/20 bg-emerald-500/[0.035]">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-emerald-300">PEGTech lead workflow</p>
          <h2 className="mt-1 text-xl font-bold text-white">Find businesses & stage useful contacts</h2>
          <p className="mt-1 max-w-3xl text-sm text-slate-400">Search any business category by location. An ICP is optional. PEGTech checks only exact-host sources in the owner/DPO-approved catalog, then extracts explicitly published business inboxes, phones, and named work contacts when present.</p>
        </div>
        <Badge variant={status?.web_search_ready && status.crawl_enabled ? "success" : "warning"}>
          {status?.web_search_ready && status.crawl_enabled ? `Search ready · ${status.web_search_provider}` : "Search / inspection needs setup"}
        </Badge>
      </div>

      {(!status?.web_search_ready || !status?.crawl_enabled || approvedSources.length === 0) && (
        <div className="mt-4 flex items-start gap-2 rounded-xl border border-amber-400/20 bg-amber-500/[0.06] p-3 text-xs text-amber-100">
          <ShieldAlert size={15} className="mt-0.5 shrink-0" />
          <div>
            {!status?.web_search_ready && <p><strong>Web search is fail-closed.</strong> {status?.web_search_disabled_reason || "A supported server-side provider and its approved terms/data-flow review are required."} API keys stay in server-side secrets, never browser code or chat.</p>}
            {!status?.crawl_enabled && <p className="mt-1"><strong>Page inspection is off.</strong> {status?.crawl_disabled_reason || "The bounded, robots-aware crawler must be enabled before results can be staged."}</p>}
            {approvedSources.length === 0 && <p className="mt-1"><strong>No exact-host sources are approved.</strong> Register directory providers or official business websites in the owner/DPO source catalog first. Public visibility alone is not permission.</p>}
          </div>
        </div>
      )}

      <form onSubmit={(event) => void searchAndStage(event)} className="mt-5 grid gap-3 lg:grid-cols-6">
        <label className="block lg:col-span-2">
          <span className="mb-1 block text-xs font-medium text-slate-300">Business category</span>
          <input required minLength={2} maxLength={120} value={businessType} onChange={(event) => setBusinessType(event.target.value)} className={inputClass} placeholder="Barbers, cleaning, roofing, HVAC, interior decor…" />
        </label>
        <label className="block lg:col-span-2">
          <span className="mb-1 block text-xs font-medium text-slate-300">Location / market</span>
          <input required minLength={2} maxLength={120} value={market} onChange={(event) => setMarket(event.target.value)} className={inputClass} placeholder="Lagos, Ikeja, Abuja, London…" />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-slate-300">Country · ISO-2</span>
          <input required minLength={2} maxLength={2} value={countryCode} onChange={(event) => setCountryCode(event.target.value.toUpperCase())} className={inputClass} placeholder="NG" autoCapitalize="characters" />
        </label>
        <label className="block lg:col-span-3">
          <span className="mb-1 block text-xs font-medium text-slate-300">Optional service need or search focus</span>
          <input maxLength={200} value={serviceNeed} onChange={(event) => setServiceNeed(event.target.value)} className={inputClass} placeholder="For example: online bookings, website redesign, app or digital marketing" />
        </label>
        <label className="block lg:col-span-2">
          <span className="mb-1 block text-xs font-medium text-slate-300">Optional campaign / ICP</span>
          <select value={segmentId} onChange={(event) => setSegmentId(event.target.value)} className={inputClass}>
            <option value="">No ICP — search by category</option>
            {activeSegments.map((segment) => <option key={segment.id} value={segment.id}>{segment.name} · Priority {segment.priority_rank}</option>)}
          </select>
        </label>
        <div className="flex items-end lg:col-span-1">
          <button disabled={loading || !canSearch} className={`${buttonClass} w-full bg-emerald-600 text-white hover:bg-emerald-500`}>
            {loading ? <Loader2 size={15} className="animate-spin" /> : <Search size={15} />}
            {loading ? "Searching…" : "Find & stage"}
          </button>
        </div>
      </form>

      <p className="mt-3 text-xs leading-5 text-slate-500">Discovery, permitted page inspection, structured extraction, deduplication, suppression checks and staging run after this staff-triggered search. No unattended schedule is enabled. Records are not human-verified; staff must open the cited source and check the business/contact evidence before any manual follow-up. No email, phone call, message, or meeting is sent or scheduled.</p>

      {response && (
        <section className="mt-5 border-t border-white/10 pt-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="default">{response.business_type} · {response.market}, {response.country_code}</Badge>
            <Badge variant="default">{response.approved_catalog_result_count} catalog citation(s)</Badge>
            <Badge variant={response.queued_page_count ? "success" : "warning"}>{response.queued_page_count} page(s) queued</Badge>
            {response.results_scored_by_ai && <Badge variant="accent"><Sparkles size={11} className="mr-1 inline" />AI suggestions only</Badge>}
          </div>
          <p className="mt-2 text-xs text-slate-500">Search terms: {response.queries.join(" · ")}</p>
          {(response.unapproved_source_result_count > 0 || response.unsafe_or_blocked_url_count > 0 || response.skipped_busy_source_count > 0 || response.skipped_source_cooldown_count > 0) && (
            <p className="mt-2 text-xs text-amber-100">Not queued: {response.unapproved_source_result_count} citation(s) from unapproved hosts; {response.unsafe_or_blocked_url_count} blocked URLs; {response.skipped_busy_source_count} busy source(s); {response.skipped_source_cooldown_count} source cooldown(s).</p>
          )}

          {response.runs.length > 0 && (
            <div className="mt-3 grid gap-2 md:grid-cols-2">
              {response.runs.map((run) => <div key={run.id} className="rounded-xl border border-white/10 bg-slate-950/40 p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2"><strong className="text-slate-200">Run #{run.id} · {run.source_label || "Approved source"}</strong><Badge variant={run.status === "queued" || run.status === "running" ? "accent" : "default"}>{run.status}</Badge></div>
                <p className="mt-1 text-slate-400">{run.pages_requested} page(s) requested · {run.companies_staged} new business(es) staged · {run.prospects_staged} named contact(s) staged</p>
              </div>)}
            </div>
          )}

          {response.results.length > 0 ? (
            <div className="mt-4 space-y-3">
              {response.results.map((result) => (
                <article key={result.url} className="rounded-2xl border border-white/10 bg-slate-950/30 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="default">{sourceTypeLabel(result.source_type)}</Badge>
                        {result.fit_score != null && <Badge variant="accent">AI score suggestion {result.fit_score}/100</Badge>}
                        <span className="text-xs text-slate-500">{result.source_label} · {result.domain}</span>
                      </div>
                      <a href={result.url} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex items-start gap-2 text-base font-semibold text-blue-300 hover:text-blue-200">{result.title}<ExternalLink size={14} className="mt-1 shrink-0" /></a>
                      {result.snippet && <p className="mt-2 text-sm leading-6 text-slate-300">{result.snippet}</p>}
                      {result.fit_reason && <p className="mt-2 text-xs text-emerald-100"><strong>Unverified relevance suggestion:</strong> {result.fit_reason}</p>}
                    </div>
                    <Badge variant={result.queued_for_inspection ? "success" : result.suggested_for_inspection ? "warning" : "default"}>
                      {result.queued_for_inspection ? <><CheckCircle2 size={12} className="mr-1 inline" />Queued</> : result.suggested_for_inspection ? "Not queued" : "Not selected"}
                    </Badge>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <p className="mt-3 rounded-xl border border-dashed border-white/10 p-4 text-sm text-slate-500">No citations on an approved exact-host source matched this search.</p>
          )}
          <p className="mt-3 text-xs leading-5 text-slate-400">{response.notice}</p>
          <p className="mt-2 flex items-center gap-2 text-[11px] text-slate-500"><ShieldAlert size={12} /> Ready for manual follow-up means staged only. It does not mean a staff member verified the source or contact details.</p>
        </section>
      )}
    </Card>
  );
}
