import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { CheckCircle2, ExternalLink, Loader2, Search, ShieldAlert, Sparkles } from "lucide-react";
import { Badge } from "../../components/Badge";
import { Card } from "../../components/Card";
import { api } from "../../lib/api";
import { useToast } from "../../lib/Toast";

const inputClass = "w-full rounded-xl border border-white/10 bg-slate-950/60 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-blue-400 focus:outline-none";
const buttonClass = "inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-40";

const TARGET_MARKETS = [
  { id: "port-harcourt", label: "Port Harcourt, Nigeria", market: "Port Harcourt", countryCode: "NG" },
  { id: "lagos", label: "Lagos, Nigeria", market: "Lagos", countryCode: "NG" },
  { id: "abuja", label: "Abuja, Nigeria", market: "Abuja", countryCode: "NG" },
  { id: "us", label: "United States · country-wide", market: "United States", countryCode: "US" },
  { id: "uk", label: "United Kingdom · country-wide", market: "United Kingdom", countryCode: "GB" },
] as const;
const BUSINESS_CATEGORIES = ["Professional services", "Healthcare clinics", "Education providers", "Hospitality", "Restaurants", "Retail and e-commerce", "Real estate", "Logistics", "Home services", "Beauty and wellness", "Manufacturing", "Financial services"];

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
type SourceMode = "flexible" | "approved_only";
type DiscoveryResult = {
  result_index: number;
  title: string;
  url: string;
  domain: string;
  snippet: string;
  source_type: string;
  source_label: string;
  source_status: string;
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
  duplicates_skipped?: number;
  status: string;
  error?: string | null;
};
type DiscoveryResponse = {
  business_type: string;
  market: string;
  country_code: string;
  service_need?: string | null;
  provider: string;
  source_mode: SourceMode;
  queries: string[];
  results_scored_by_ai: boolean;
  results: DiscoveryResult[];
  approved_catalog_result_count: number;
  eligible_result_count: number;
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
  return value === "official_business_website" ? "Likely business website" : "Likely public business directory";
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
  const [marketId, setMarketId] = useState<(typeof TARGET_MARKETS)[number]["id"] | "custom">("lagos");
  const [customMarket, setCustomMarket] = useState("");
  const [customCountryCode, setCustomCountryCode] = useState("NG");
  const selectedMarket = TARGET_MARKETS.find((item) => item.id === marketId) || TARGET_MARKETS[1];
  const market = marketId === "custom" ? customMarket.trim() : selectedMarket.market;
  const countryCode = marketId === "custom" ? customCountryCode.trim().toUpperCase() : selectedMarket.countryCode;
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

  const [sourceMode, setSourceMode] = useState<SourceMode>("flexible");
  const canSearch = Boolean(
    status?.web_search_ready && status.crawl_enabled &&
    (sourceMode === "flexible" || approvedSources.length > 0) &&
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
        source_mode: sourceMode,
      });
      const data = await readResponse<DiscoveryResponse>(res, "Could not search for businesses.");
      setResponse(data);
      onUpdated?.();
      if (!data.queued_page_count) {
        if (!data.eligible_result_count) {
          show(sourceMode === "approved_only" ? "No results matched the approved-source catalog." : "No safe public search results were available to inspect.", "info");
        } else {
          show("No page was queued. Check relevance suggestions, per-host request limits, and crawler status.", "info");
        }
      } else {
        show(`${data.queued_page_count} page(s) queued in ${sourceMode === "flexible" ? "flexible" : "approved-only"} mode.`, "success");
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
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-emerald-300">PEGTech business research</p>
          <h2 className="mt-1 text-xl font-bold text-white">Find businesses, verify fit, prepare drafts</h2>
          <p className="mt-1 max-w-3xl text-sm text-slate-400">Search business websites and public business listings in PEGTech's five target markets—not job boards or personal profiles. The workflow deduplicates against the CRM, records page-cited signals for web development, mobile apps, digital marketing, AI Solutions, or AI video production, and keeps every record pending human review.</p>
        </div>
        <Badge variant={status?.web_search_ready && status.crawl_enabled ? "success" : "warning"}>
          {status?.web_search_ready && status.crawl_enabled ? `Search ready · ${status.web_search_provider}` : "Search / inspection needs setup"}
        </Badge>
      </div>

      {(!status?.web_search_ready || !status?.crawl_enabled || (sourceMode === "approved_only" && approvedSources.length === 0)) && (
        <div className="mt-4 flex items-start gap-2 rounded-xl border border-amber-400/20 bg-amber-500/[0.06] p-3 text-xs text-amber-100">
          <ShieldAlert size={15} className="mt-0.5 shrink-0" />
          <div>
            {!status?.web_search_ready && <p><strong>Web search needs setup.</strong> {status?.web_search_disabled_reason || "Configure a supported search provider and server-side key."} API keys stay in server-side secrets, never browser code or chat.</p>}
            {!status?.crawl_enabled && <p className="mt-1"><strong>Page inspection is off.</strong> {status?.crawl_disabled_reason || "Enable the bounded, robots-aware crawler to inspect results."}</p>}
            {sourceMode === "approved_only" && approvedSources.length === 0 && <p className="mt-1"><strong>No exact-host sources are approved.</strong> Switch to Flexible mode or add an approved source.</p>}
          </div>
        </div>
      )}

      <form onSubmit={(event) => void searchAndStage(event)} className="mt-5 grid gap-3 lg:grid-cols-6">
        <label className="block lg:col-span-2">
          <span className="mb-1 block text-xs font-medium text-slate-300">Business category / industry</span>
          <input list="pegtech-business-categories" required minLength={2} maxLength={120} value={businessType} onChange={(event) => setBusinessType(event.target.value)} className={inputClass} placeholder="Clinics, logistics, restaurants, SaaS…" />
          <datalist id="pegtech-business-categories">{BUSINESS_CATEGORIES.map((item) => <option value={item} key={item} />)}</datalist>
        </label>
        <label className="block lg:col-span-2">
          <span className="mb-1 block text-xs font-medium text-slate-300">Target market</span>
          <select value={marketId} onChange={(event) => setMarketId(event.target.value as typeof marketId)} className={inputClass}>
            {TARGET_MARKETS.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
            <option value="custom">Custom market / country</option>
          </select>
        </label>
        {marketId === "custom" && <>
          <label className="block lg:col-span-2">
            <span className="mb-1 block text-xs font-medium text-slate-300">Location / market</span>
            <input required minLength={2} maxLength={120} value={customMarket} onChange={(event) => setCustomMarket(event.target.value)} className={inputClass} placeholder="Keep using your existing city or region input" />
          </label>
          <label className="block lg:col-span-2">
            <span className="mb-1 block text-xs font-medium text-slate-300">Country · ISO-2</span>
            <input required minLength={2} maxLength={2} value={customCountryCode} onChange={(event) => setCustomCountryCode(event.target.value.toUpperCase())} className={inputClass} placeholder="NG" autoCapitalize="characters" />
          </label>
        </>}
        <label className="block lg:col-span-2">
          <span className="mb-1 block text-xs font-medium text-slate-300">Optional business signal to look for</span>
          <input maxLength={200} value={serviceNeed} onChange={(event) => setServiceNeed(event.target.value)} className={inputClass} placeholder="Online bookings, repeat enquiries, app workflows…" />
        </label>
        <label className="block lg:col-span-2">
          <span className="mb-1 block text-xs font-medium text-slate-300">Optional campaign / ICP</span>
          <select value={segmentId} onChange={(event) => setSegmentId(event.target.value)} className={inputClass}>
            <option value="">No ICP — search by business category</option>
            {activeSegments.map((segment) => <option key={segment.id} value={segment.id}>{segment.name} · Priority {segment.priority_rank}</option>)}
          </select>
        </label>
        <label className="block lg:col-span-2">
          <span className="mb-1 block text-xs font-medium text-slate-300">Source mode</span>
          <select value={sourceMode} onChange={(event) => setSourceMode(event.target.value as SourceMode)} className={inputClass}>
            <option value="flexible">Flexible · safe public search results</option>
            <option value="approved_only">Approved sources only</option>
          </select>
        </label>
        <div className="flex items-end lg:col-span-2">
          <button disabled={loading || !canSearch} className={`${buttonClass} w-full bg-emerald-600 text-white hover:bg-emerald-500`}>
            {loading ? <Loader2 size={15} className="animate-spin" /> : <Search size={15} />}
            {loading ? "Searching…" : "Find & stage"}
          </button>
        </div>
      </form>

      <p className="mt-3 text-xs leading-5 text-slate-500">A staff-triggered, business-only search queues bounded HTTPS inspection, structured extraction, CRM and prospect deduplication, suppression checks, and pending records. Offer matches are evidence-backed hypotheses with citations—not proof of buying intent. Flexible mode still checks robots.txt, public IPs, size and host limits; approved-only mode restricts inspection to approved hosts. Nothing runs unattended. Staff must verify the evidence, fit, recipient, and applicable outreach rules. This dashboard only saves drafts: it never sends or schedules email, calls, messages, or meetings.</p>

      {response && (
        <section className="mt-5 border-t border-white/10 pt-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="default">{response.business_type} · {response.market}, {response.country_code}</Badge>
            <Badge variant="default">{response.eligible_result_count} eligible result(s)</Badge>
            <Badge variant="accent">{response.source_mode === "flexible" ? "Flexible mode" : "Approved-only mode"}</Badge>
            <Badge variant={response.queued_page_count ? "success" : "warning"}>{response.queued_page_count} page(s) queued</Badge>
            {response.results_scored_by_ai && <Badge variant="accent"><Sparkles size={11} className="mr-1 inline" />AI suggestions only</Badge>}
          </div>
          <p className="mt-2 text-xs text-slate-500">Search terms: {response.queries.join(" · ")}</p>
          {(response.unapproved_source_result_count > 0 || response.unsafe_or_blocked_url_count > 0 || response.skipped_busy_source_count > 0 || response.skipped_source_cooldown_count > 0) && (
            <p className="mt-2 text-xs text-amber-100">{response.source_mode === "approved_only" ? `Not queued from unapproved hosts: ${response.unapproved_source_result_count}. ` : `Flexible-mode results from non-approved hosts: ${response.unapproved_source_result_count}. `}Blocked URLs: {response.unsafe_or_blocked_url_count}; busy sources: {response.skipped_busy_source_count}; source cooldowns: {response.skipped_source_cooldown_count}.</p>
          )}

          {response.runs.length > 0 && (
            <div className="mt-3 grid gap-2 md:grid-cols-2">
              {response.runs.map((run) => <div key={run.id} className="rounded-xl border border-white/10 bg-slate-950/40 p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2"><strong className="text-slate-200">Run #{run.id} · {run.source_label || "Source host"}</strong><Badge variant={run.status === "queued" || run.status === "running" ? "accent" : "default"}>{run.status}</Badge></div>
                <p className="mt-1 text-slate-400">{run.pages_requested} page(s) requested · {run.companies_staged} new business(es) staged · {run.prospects_staged} named contact(s) staged · {run.duplicates_skipped || 0} CRM duplicate(s) skipped</p>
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
                        <Badge variant={result.source_status === "approved" ? "success" : "warning"}>{result.source_status === "approved" ? "Approved host" : result.source_status === "auto_discovered" ? "Auto-discovered host" : "Pending host · flexible mode"}</Badge>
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
            <p className="mt-3 rounded-xl border border-dashed border-white/10 p-4 text-sm text-slate-500">No eligible safe public results matched this search.</p>
          )}
          <p className="mt-3 text-xs leading-5 text-slate-400">{response.notice}</p>
          <p className="mt-2 flex items-center gap-2 text-[11px] text-slate-500"><ShieldAlert size={12} /> Ready for manual follow-up means staged only. It does not mean a staff member verified the source or contact details.</p>
        </section>
      )}
    </Card>
  );
}
