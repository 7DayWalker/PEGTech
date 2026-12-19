/** Campaign/ICP, company and decision-maker workspace for PEGTech staff. */
import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Badge } from "../../components/Badge";
import { Card } from "../../components/Card";
import { api } from "../../lib/api";
import { useToast } from "../../lib/Toast";
import { ProspectingActivityPanel } from "./ProspectingActivityPanel";
import { ProspectingResearchPanel } from "./ProspectingResearchPanel";

const inputClass = "w-full rounded-xl border border-white/10 bg-slate-950/60 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-blue-400 focus:outline-none";
const buttonClass = "inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-40";
const labelClass = "mb-1 block text-xs font-medium text-slate-300";

type SourceOption = { id: number; label: string; origin_url: string; hostname: string; source_type: "public_business_directory" | "official_business_website"; status: string; use_permitted: boolean };
type Segment = {
  id: number;
  slug: string;
  name: string;
  description?: string | null;
  offer?: string | null;
  pain_point?: string | null;
  criteria: string[];
  reference_examples: string[];
  target_markets: Record<string, any>;
  priority_rank: number;
  status: "active" | "paused" | "archived";
};
type Company = {
  id: number;
  segment_id?: number | null;
  segment_name?: string | null;
  company_name: string;
  website_url?: string | null;
  company_domain?: string | null;
  industry?: string | null;
  business_email?: string | null;
  business_email_source_url?: string | null;
  business_phone?: string | null;
  business_phone_source_url?: string | null;
  source_type?: string | null;
  auto_staged?: boolean;
  follow_up_status?: string;
  follow_up_label?: string;
  description?: string | null;
  city?: string | null;
  region?: string | null;
  country_code?: string | null;
  source_urls: string[];
  source_evidence?: string | null;
  review_status: "pending" | "approved" | "rejected";
  review_note?: string | null;
  fit_status: "pending" | "fit" | "not_fit";
  fit_score?: number | null;
  fit_notes?: string | null;
  recommended_offer?: "web_development" | "mobile_apps" | "digital_marketing" | "ai_solutions" | "ai_video_production" | null;
  research_confidence?: "low" | "medium" | "high" | null;
  research_evidence?: Array<{ offer?: string; signal?: string; quote?: string; source_url?: string; evidence_type?: string }>;
  opted_out: boolean;
  people_count: number;
  created_at?: string | null;
};
type SegmentDraft = {
  description: string;
  offer: string;
  pain_point: string;
  criteria: string;
  examples: string;
  target_markets: string;
  priority_rank: string;
  status: Segment["status"];
};
type CompanyDraft = {
  company_name: string;
  segment_id: string;
  website_url: string;
  company_domain: string;
  industry: string;
  description: string;
  city: string;
  region: string;
  country_code: string;
  source_urls: string;
  business_email: string;
  business_email_source_url: string;
  business_email_publication_confirmed: boolean;
  business_phone: string;
  business_phone_source_url: string;
  business_phone_publication_confirmed: boolean;
  source_evidence: string;
  review_status: Company["review_status"];
  review_note: string;
  fit_status: Company["fit_status"];
  fit_score: string;
  fit_notes: string;
  recommended_offer: string;
  opted_out: boolean;
};
type PersonDraft = {
  company_id: string;
  full_name: string;
  job_title: string;
  email: string;
  profile_url: string;
  source_urls: string;
  email_source_url: string;
  phone: string;
  phone_source_url: string;
  source_evidence: string;
  email_publication_confirmed: boolean;
  phone_publication_confirmed: boolean;
};

async function readResponse<T>(res: Response, fallback: string): Promise<T> {
  let data: any = {};
  try { data = await res.json(); } catch { /* Keep a useful fallback for non-JSON proxy responses. */ }
  if (!res.ok) throw new Error(typeof data?.detail === "string" ? data.detail : data?.detail ? JSON.stringify(data.detail) : fallback);
  return data as T;
}

function lines(value: string): string[] {
  return value.split(/\r?\n/).map((part) => part.trim()).filter(Boolean);
}

function dateLabel(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString();
}

function sourceVariant(status: string) {
  return status === "approved" ? "success" as const : status === "pending" ? "warning" as const : "default" as const;
}

function reviewVariant(status: string) {
  return status === "approved" ? "success" as const : status === "pending" ? "warning" as const : "default" as const;
}

function marketLabels(markets: Record<string, any>): string[] {
  const pilot = Array.isArray(markets?.pilot) ? markets.pilot : [];
  const future = Array.isArray(markets?.future) ? markets.future : [];
  const pilotLabels = pilot.flatMap((market: any) => Array.isArray(market?.cities) ? market.cities : [market?.country_name || market?.country_code].filter(Boolean));
  const futureLabels = future.map((market: any) => market?.regions?.[0] || market?.country_name || market?.country_code).filter(Boolean);
  return [...pilotLabels, ...futureLabels];
}

function segmentDraftFrom(item: Segment): SegmentDraft {
  return {
    description: item.description || "",
    offer: item.offer || "",
    pain_point: item.pain_point || "",
    criteria: (item.criteria || []).join("\n"),
    examples: (item.reference_examples || []).join("\n"),
    target_markets: JSON.stringify(item.target_markets || {}, null, 2),
    priority_rank: String(item.priority_rank),
    status: item.status,
  };
}

function companyDraftFrom(item: Company): CompanyDraft {
  return {
    company_name: item.company_name || "",
    segment_id: item.segment_id ? String(item.segment_id) : "",
    website_url: item.website_url || "",
    company_domain: item.company_domain || "",
    industry: item.industry || "",
    description: item.description || "",
    city: item.city || "",
    region: item.region || "",
    country_code: item.country_code || "NG",
    source_urls: (item.source_urls || []).join("\n"),
    business_email: item.business_email || "",
    business_email_source_url: item.business_email_source_url || "",
    business_email_publication_confirmed: false,
    business_phone: item.business_phone || "",
    business_phone_source_url: item.business_phone_source_url || "",
    business_phone_publication_confirmed: false,
    source_evidence: item.source_evidence || "",
    review_status: item.review_status,
    review_note: item.review_note || "",
    fit_status: item.fit_status,
    fit_score: item.fit_score == null ? "" : String(item.fit_score),
    fit_notes: item.fit_notes || "",
    recommended_offer: item.recommended_offer || "",
    opted_out: item.opted_out,
  };
}

export function ProspectingCampaignWorkspace({ sources, onUpdated }: { sources: SourceOption[]; onUpdated?: () => void }) {
  const { show } = useToast();
  const [segments, setSegments] = useState<Segment[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState("");
  const [reviewFilter, setReviewFilter] = useState("all");
  const [editingSegmentId, setEditingSegmentId] = useState<number | null>(null);
  const [segmentDraft, setSegmentDraft] = useState<SegmentDraft | null>(null);
  const [editingCompanyId, setEditingCompanyId] = useState<number | null>(null);
  const [companyDraft, setCompanyDraft] = useState<CompanyDraft | null>(null);
  const [activityCompanyId, setActivityCompanyId] = useState<number | null>(null);
  const [companyForm, setCompanyForm] = useState({
    company_name: "", segment_id: "", website_url: "", industry: "", description: "", city: "Lagos", region: "", country_code: "NG", source_url: "", source_evidence: "", business_email: "", business_email_publication_confirmed: false, business_phone: "", business_phone_publication_confirmed: false,
  });
  const [personForm, setPersonForm] = useState<PersonDraft>({
    company_id: "", full_name: "", job_title: "", email: "", phone: "", profile_url: "", source_urls: "", email_source_url: "", phone_source_url: "", source_evidence: "", email_publication_confirmed: false, phone_publication_confirmed: false,
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [segmentsRes, companiesRes] = await Promise.all([
        api.get("/api/admin/prospecting/segments"),
        api.get("/api/admin/prospecting/companies?limit=100"),
      ]);
      const [nextSegments, nextCompanies] = await Promise.all([
        readResponse<Segment[]>(segmentsRes, "Could not load campaign segments."),
        readResponse<{ items: Company[]; total: number }>(companiesRes, "Could not load company records."),
      ]);
      setSegments(nextSegments);
      setCompanies(nextCompanies.items);
      setCompanyForm((current) => ({ ...current, segment_id: nextSegments.some((item) => String(item.id) === current.segment_id) ? current.segment_id : "" }));
      const selectableCompanies = nextCompanies.items.filter((item) => !item.opted_out);
      setPersonForm((current) => ({
        ...current,
        company_id: selectableCompanies.some((item) => String(item.id) === current.company_id)
          ? current.company_id
          : String(selectableCompanies[0]?.id || ""),
      }));
    } catch (error) {
      show(error instanceof Error ? error.message : "Could not load the company and campaign workspace.", "error");
    } finally {
      setLoading(false);
    }
  }, [show]);

  useEffect(() => { void load(); }, [load]);
  const perform = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
      await load();
      onUpdated?.();
    } catch (error) {
      show(error instanceof Error ? error.message : "The update could not be completed.", "error");
    } finally {
      setBusy(false);
    }
  };

  const saveSegment = async (event: FormEvent) => {
    event.preventDefault();
    if (!editingSegmentId || !segmentDraft) return;
    let targetMarkets: Record<string, any>;
    try {
      targetMarkets = JSON.parse(segmentDraft.target_markets || "{}");
      if (!targetMarkets || Array.isArray(targetMarkets) || typeof targetMarkets !== "object") throw new Error("Target markets must be a JSON object.");
    } catch {
      show("Target markets must be valid JSON in an object, for example { \"pilot\": [], \"future\": [] }.", "error");
      return;
    }
    const priority = Number(segmentDraft.priority_rank);
    if (!Number.isInteger(priority) || priority < 1 || priority > 99) {
      show("Priority must be a whole number between 1 and 99.", "error");
      return;
    }
    await perform(async () => {
      const res = await api.put(`/api/admin/prospecting/segments/${editingSegmentId}`, {
        description: segmentDraft.description.trim() || null,
        offer: segmentDraft.offer.trim() || null,
        pain_point: segmentDraft.pain_point.trim() || null,
        criteria: lines(segmentDraft.criteria),
        reference_examples: lines(segmentDraft.examples),
        target_markets: targetMarkets,
        priority_rank: priority,
        status: segmentDraft.status,
      });
      await readResponse<Segment>(res, "Could not save this ICP.");
      setEditingSegmentId(null);
      setSegmentDraft(null);
      show("Campaign segment / ICP saved.", "success");
    });
  };

  const createCompany = async (event: FormEvent) => {
    event.preventDefault();
    const businessEmail = companyForm.business_email.trim();
    const businessPhone = companyForm.business_phone.trim();
    const sourceUrl = companyForm.source_url.trim();
    if (businessEmail && !companyForm.business_email_publication_confirmed) { show("Confirm that the exact cited page explicitly publishes this business email.", "error"); return; }
    if (businessPhone && !companyForm.business_phone_publication_confirmed) { show("Confirm that the exact cited page explicitly publishes this business phone.", "error"); return; }
    await perform(async () => {
      const res = await api.post("/api/admin/prospecting/companies", {
        company_name: companyForm.company_name,
        segment_id: companyForm.segment_id ? Number(companyForm.segment_id) : null,
        website_url: companyForm.website_url.trim() || null,
        industry: companyForm.industry.trim() || null,
        description: companyForm.description.trim() || null,
        city: companyForm.city.trim() || null,
        region: companyForm.region.trim() || null,
        country_code: companyForm.country_code.trim().toUpperCase() || null,
        business_email: businessEmail || null,
        business_email_source_url: businessEmail ? sourceUrl : null,
        business_email_publication_confirmed: Boolean(businessEmail && companyForm.business_email_publication_confirmed),
        business_phone: businessPhone || null,
        business_phone_source_url: businessPhone ? sourceUrl : null,
        business_phone_publication_confirmed: Boolean(businessPhone && companyForm.business_phone_publication_confirmed),
        source_urls: [sourceUrl],
        source_evidence: companyForm.source_evidence.trim(),
      });
      await readResponse<Company>(res, "Could not create this company record.");
      setCompanyForm((current) => ({ ...current, company_name: "", website_url: "", industry: "", description: "", source_url: "", source_evidence: "", business_email: "", business_email_publication_confirmed: false, business_phone: "", business_phone_publication_confirmed: false }));
      show("Company record staged for human review. No email or phone was inferred or enriched.", "success");
    });
  };

  const saveCompanyReview = async (event: FormEvent) => {
    event.preventDefault();
    if (!editingCompanyId || !companyDraft) return;
    const score = companyDraft.fit_score.trim() ? Number(companyDraft.fit_score) : null;
    if (score !== null && (!Number.isInteger(score) || score < 0 || score > 100)) { show("Fit score must be a whole number from 0 to 100.", "error"); return; }
    const sourceUrls = lines(companyDraft.source_urls);
    const currentCompany = companies.find((item) => item.id === editingCompanyId);
    const currentSourceUrls = currentCompany?.source_urls || [];
    const sourceUrlsChanged = JSON.stringify(sourceUrls) !== JSON.stringify(currentSourceUrls);
    const businessEmail = companyDraft.business_email.trim();
    const businessEmailSource = companyDraft.business_email_source_url.trim();
    const businessEmailChanged = businessEmail !== (currentCompany?.business_email || "").trim();
    const businessEmailSourceChanged = businessEmailSource !== (currentCompany?.business_email_source_url || "").trim();
    const businessPhone = companyDraft.business_phone.trim();
    const businessPhoneSource = companyDraft.business_phone_source_url.trim();
    const businessPhoneChanged = businessPhone !== (currentCompany?.business_phone || "").trim();
    const businessPhoneSourceChanged = businessPhoneSource !== (currentCompany?.business_phone_source_url || "").trim();
    if (sourceUrlsChanged && !sourceUrls.length) { show("Keep at least one source link on the company record.", "error"); return; }
    if (businessEmail && (businessEmailChanged || businessEmailSourceChanged) && (!companyDraft.business_email_publication_confirmed || !businessEmailSource)) { show("Verify the exact source page that explicitly publishes this business email.", "error"); return; }
    if (businessEmail && businessEmailSource && !sourceUrls.includes(businessEmailSource)) { show("The exact business-email source page must also appear in the company source links.", "error"); return; }
    if (businessPhone && (businessPhoneChanged || businessPhoneSourceChanged) && (!companyDraft.business_phone_publication_confirmed || !businessPhoneSource)) { show("Verify the exact source page that explicitly publishes this business phone.", "error"); return; }
    if (businessPhone && businessPhoneSource && !sourceUrls.includes(businessPhoneSource)) { show("The exact business-phone source page must also appear in the company source links.", "error"); return; }
    await perform(async () => {
      const res = await api.put(`/api/admin/prospecting/companies/${editingCompanyId}/review`, {
        company_name: companyDraft.company_name.trim(),
        segment_id: companyDraft.segment_id ? Number(companyDraft.segment_id) : null,
        website_url: companyDraft.website_url.trim() || null,
        company_domain: companyDraft.company_domain.trim() || null,
        industry: companyDraft.industry.trim() || null,
        description: companyDraft.description.trim() || null,
        city: companyDraft.city.trim() || null,
        region: companyDraft.region.trim() || null,
        country_code: companyDraft.country_code.trim().toUpperCase() || null,
        business_email: businessEmail || null,
        business_email_source_url: businessEmail ? businessEmailSource : null,
        business_email_publication_confirmed: Boolean(businessEmail && companyDraft.business_email_publication_confirmed),
        business_phone: businessPhone || null,
        business_phone_source_url: businessPhone ? businessPhoneSource : null,
        business_phone_publication_confirmed: Boolean(businessPhone && companyDraft.business_phone_publication_confirmed),
        ...(sourceUrlsChanged ? { source_urls: sourceUrls } : {}),
        source_evidence: companyDraft.source_evidence.trim() || null,
        review_status: companyDraft.review_status,
        review_note: companyDraft.review_note.trim() || null,
        fit_status: companyDraft.fit_status,
        fit_score: score,
        fit_notes: companyDraft.fit_notes.trim() || null,
        recommended_offer: companyDraft.recommended_offer || null,
        opted_out: companyDraft.opted_out,
      });
      await readResponse<Company>(res, "Could not save this company review.");
      setEditingCompanyId(null);
      setCompanyDraft(null);
      show("Company review saved in PEGTech's internal records.", "success");
    });
  };

  const createPerson = async (event: FormEvent) => {
    event.preventDefault();
    const sourceUrls = lines(personForm.source_urls);
    const email = personForm.email.trim();
    const phone = personForm.phone.trim();
    if (!sourceUrls.length) { show("Add at least one source page that supports this person's record.", "error"); return; }
    if (email && (!personForm.email_publication_confirmed || !personForm.email_source_url.trim())) {
      show("Confirm that the source explicitly publishes this business/work email and provide its exact page link. Do not infer or enrich email addresses.", "error");
      return;
    }
    if (phone && (!personForm.phone_publication_confirmed || !personForm.phone_source_url.trim())) {
      show("Confirm that the source explicitly publishes this business/work phone and provide its exact page link.", "error");
      return;
    }
    if (email && !sourceUrls.includes(personForm.email_source_url.trim())) { show("The exact email source page must also appear in source links.", "error"); return; }
    if (phone && !sourceUrls.includes(personForm.phone_source_url.trim())) { show("The exact phone source page must also appear in source links.", "error"); return; }
    await perform(async () => {
      const res = await api.post("/api/admin/prospecting/people", {
        company_id: Number(personForm.company_id),
        full_name: personForm.full_name.trim(),
        job_title: personForm.job_title.trim() || null,
        email: email || null,
        email_source_url: email ? personForm.email_source_url.trim() : null,
        email_publication_confirmed: Boolean(email && personForm.email_publication_confirmed),
        phone: phone || null,
        phone_source_url: phone ? personForm.phone_source_url.trim() : null,
        phone_publication_confirmed: Boolean(phone && personForm.phone_publication_confirmed),
        profile_url: personForm.profile_url.trim() || null,
        source_urls: sourceUrls,
        source_evidence: personForm.source_evidence.trim(),
      });
      await readResponse<any>(res, "Could not create this decision-maker record.");
      setPersonForm((current) => ({ ...current, full_name: "", job_title: "", email: "", phone: "", profile_url: "", source_urls: "", email_source_url: "", phone_source_url: "", source_evidence: "", email_publication_confirmed: false, phone_publication_confirmed: false }));
      show("Decision-maker record staged for human review.", "success");
    });
  };

  const filteredCompanies = companies.filter((company) => {
    if (reviewFilter !== "all" && company.review_status !== reviewFilter) return false;
    const needle = query.trim().toLowerCase();
    return !needle || [company.company_name, company.company_domain, company.industry, company.city, company.segment_name]
      .some((value) => value?.toLowerCase().includes(needle));
  });

  const refreshWorkspace = useCallback(() => {
    void load();
    onUpdated?.();
  }, [load, onUpdated]);

  return (
    <div className="space-y-6">
      <ProspectingResearchPanel segments={segments} sources={sources} onUpdated={refreshWorkspace} />

      <Card className="border-blue-400/15 bg-blue-500/[0.035]">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-blue-300">Planning layer · not a send action</p>
            <h2 className="mt-1 text-xl font-bold text-white">Campaign segments & ICPs</h2>
            <p className="mt-1 max-w-3xl text-sm text-slate-400">Campaign segments are optional organizing aids—not search requirements. Search above supports any business category and location. Pain points and examples are working hypotheses, not verified prospect data.</p>
          </div>
          {loading && <span className="text-xs text-slate-500">Refreshing…</span>}
        </div>
        <div className="mt-4 grid gap-3 xl:grid-cols-2">
          {segments.map((segment) => (
            <article key={segment.id} className="rounded-2xl border border-white/10 bg-slate-950/35 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-semibold text-white">{segment.name}</h3>
                  <Badge variant={segment.priority_rank === 1 ? "accent" : "default"}>Priority {segment.priority_rank}</Badge>
                  <Badge variant={sourceVariant(segment.status)}>{segment.status}</Badge>
                </div>
                <button disabled={busy} onClick={() => { setEditingSegmentId(segment.id); setSegmentDraft(segmentDraftFrom(segment)); }} className={`${buttonClass} border border-white/10 bg-white/5 px-3 py-1.5 text-xs text-slate-200 hover:bg-white/10`}>Edit ICP</button>
              </div>
              <p className="mt-2 text-sm text-slate-300">{segment.description || "Description not set."}</p>
              <p className="mt-2 text-sm text-slate-400"><strong className="text-slate-300">Potential PEGTech fit:</strong> {segment.offer || "Not defined."}</p>
              <p className="mt-2 text-sm text-slate-400"><strong className="text-slate-300">Pain hypothesis:</strong> {segment.pain_point || "Not defined; validate with PEGTech before qualification."}</p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <div><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Criteria</p><ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-300">{segment.criteria?.map((item, index) => <li key={`${segment.id}-c-${index}`}>{item}</li>)}</ul></div>
                <div><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Illustrative company archetypes</p><ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-300">{segment.reference_examples?.map((item, index) => <li key={`${segment.id}-e-${index}`}>{item}</li>)}</ul></div>
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">{marketLabels(segment.target_markets).map((market) => <span key={`${segment.id}-${market}`} className="rounded-full border border-white/10 px-2 py-1 text-[10px] text-slate-400">{market}</span>)}</div>
              {editingSegmentId === segment.id && segmentDraft && (
                <form onSubmit={(event) => void saveSegment(event)} className="mt-4 grid gap-3 border-t border-white/10 pt-4 sm:grid-cols-2">
                  <Field label="Segment description"><textarea rows={3} value={segmentDraft.description} onChange={(event) => setSegmentDraft({ ...segmentDraft, description: event.target.value })} className={inputClass} /></Field>
                  <Field label="Potential PEGTech offer / relevance"><textarea rows={3} value={segmentDraft.offer} onChange={(event) => setSegmentDraft({ ...segmentDraft, offer: event.target.value })} className={inputClass} /></Field>
                  <div className="sm:col-span-2"><Field label="Pain hypothesis (validate before qualification)"><textarea rows={3} value={segmentDraft.pain_point} onChange={(event) => setSegmentDraft({ ...segmentDraft, pain_point: event.target.value })} className={inputClass} /></Field></div>
                  <Field label="Qualification criteria · one per line"><textarea rows={5} value={segmentDraft.criteria} onChange={(event) => setSegmentDraft({ ...segmentDraft, criteria: event.target.value })} className={inputClass} /></Field>
                  <Field label="Illustrative archetypes · one per line"><textarea rows={5} value={segmentDraft.examples} onChange={(event) => setSegmentDraft({ ...segmentDraft, examples: event.target.value })} className={inputClass} /></Field>
                  <Field label="Target markets JSON"><textarea rows={6} value={segmentDraft.target_markets} onChange={(event) => setSegmentDraft({ ...segmentDraft, target_markets: event.target.value })} className={`${inputClass} font-mono text-xs`} /></Field>
                  <div className="grid grid-cols-2 gap-3">
                    <Field label="Priority rank"><input type="number" min={1} max={99} value={segmentDraft.priority_rank} onChange={(event) => setSegmentDraft({ ...segmentDraft, priority_rank: event.target.value })} className={inputClass} /></Field>
                    <Field label="Segment status"><select value={segmentDraft.status} onChange={(event) => setSegmentDraft({ ...segmentDraft, status: event.target.value as Segment["status"] })} className={inputClass}><option value="active">Active</option><option value="paused">Paused</option><option value="archived">Archived</option></select></Field>
                  </div>
                  <div className="sm:col-span-2 flex gap-2"><button disabled={busy} className={`${buttonClass} bg-emerald-600 text-white hover:bg-emerald-500`}>Save ICP</button><button type="button" onClick={() => { setEditingSegmentId(null); setSegmentDraft(null); }} className={`${buttonClass} border border-white/10 text-slate-300`}>Cancel</button></div>
                </form>
              )}
            </article>
          ))}
        </div>
        {!loading && !segments.length && <Empty>No campaign segments were returned. Apply the prospecting-segments migration first.</Empty>}
      </Card>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <h2 className="text-lg font-bold text-white">Company records</h2>
          <p className="mt-1 mb-4 text-sm text-slate-400">Companies are stored separately from named people. Every record carries one or more source citations and a review trail; no page content is copied wholesale.</p>
          <form onSubmit={(event) => void createCompany(event)} className="space-y-3">
            <Field label="Company name"><input required minLength={2} maxLength={255} disabled={busy} value={companyForm.company_name} onChange={(event) => setCompanyForm({ ...companyForm, company_name: event.target.value })} className={inputClass} /></Field>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Campaign segment / ICP"><select disabled={busy} value={companyForm.segment_id} onChange={(event) => setCompanyForm({ ...companyForm, segment_id: event.target.value })} className={inputClass}><option value="">Unassigned</option>{segments.filter((item) => item.status === "active").map((item) => <option key={item.id} value={item.id}>{item.name} · P{item.priority_rank}</option>)}</select></Field>
              <Field label="Industry (source-supported)"><input maxLength={160} disabled={busy} value={companyForm.industry} onChange={(event) => setCompanyForm({ ...companyForm, industry: event.target.value })} className={inputClass} /></Field>
            </div>
            <Field label="Company website (only if listed in the cited source)"><input type="url" disabled={busy} value={companyForm.website_url} onChange={(event) => setCompanyForm({ ...companyForm, website_url: event.target.value })} className={inputClass} placeholder="https://…" /></Field>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="City"><input list="prospecting-city-options" disabled={busy} value={companyForm.city} onChange={(event) => setCompanyForm({ ...companyForm, city: event.target.value })} className={inputClass} /><datalist id="prospecting-city-options"><option value="Lagos" /><option value="Abuja" /><option value="Port Harcourt" /></datalist></Field>
              <Field label="Region / state"><input disabled={busy} value={companyForm.region} onChange={(event) => setCompanyForm({ ...companyForm, region: event.target.value })} className={inputClass} /></Field>
              <Field label="Country code"><select disabled={busy} value={companyForm.country_code} onChange={(event) => setCompanyForm({ ...companyForm, country_code: event.target.value })} className={inputClass}><option value="NG">NG · Nigeria</option><option value="US">US · United States</option><option value="CA">CA · Canada</option><option value="GB">GB · United Kingdom</option></select></Field>
            </div>
            <Field label="Company description / evidence summary"><textarea rows={2} disabled={busy} value={companyForm.description} onChange={(event) => setCompanyForm({ ...companyForm, description: event.target.value })} className={inputClass} placeholder="Only facts present in the cited source." /></Field>
            <Field label="Published business email (optional)"><input type="email" disabled={busy} value={companyForm.business_email} onChange={(event) => setCompanyForm({ ...companyForm, business_email: event.target.value, business_email_publication_confirmed: event.target.value.trim() === companyForm.business_email.trim() ? companyForm.business_email_publication_confirmed : false })} className={inputClass} placeholder="Only if the cited source explicitly lists it" /></Field>
            {companyForm.business_email && <Confirm checked={companyForm.business_email_publication_confirmed} disabled={busy} onChange={(checked) => setCompanyForm({ ...companyForm, business_email_publication_confirmed: checked })}>I verified the exact source page below explicitly publishes this business email.</Confirm>}
            <Field label="Published business phone (optional)"><input type="tel" maxLength={40} disabled={busy} value={companyForm.business_phone} onChange={(event) => setCompanyForm({ ...companyForm, business_phone: event.target.value, business_phone_publication_confirmed: event.target.value.trim() === companyForm.business_phone.trim() ? companyForm.business_phone_publication_confirmed : false })} className={inputClass} placeholder="Only if the cited source explicitly lists it" /></Field>
            {companyForm.business_phone && <Confirm checked={companyForm.business_phone_publication_confirmed} disabled={busy} onChange={(checked) => setCompanyForm({ ...companyForm, business_phone_publication_confirmed: checked })}>I verified the exact source page below explicitly publishes this business phone.</Confirm>}
            <Field label="Public source page URL"><input required type="url" disabled={busy} value={companyForm.source_url} onChange={(event) => setCompanyForm({ ...companyForm, source_url: event.target.value, business_email_publication_confirmed: event.target.value === companyForm.source_url ? companyForm.business_email_publication_confirmed : false, business_phone_publication_confirmed: event.target.value === companyForm.source_url ? companyForm.business_phone_publication_confirmed : false })} className={inputClass} placeholder="https://example.com/company-page" /></Field>
            <Field label="What the source explicitly states (brief evidence note)"><textarea required minLength={10} maxLength={4000} rows={2} disabled={busy} value={companyForm.source_evidence} onChange={(event) => setCompanyForm({ ...companyForm, source_evidence: event.target.value })} className={inputClass} /></Field>
            <button disabled={busy} className={`${buttonClass} bg-blue-600 text-white hover:bg-blue-500`}>Stage company for review</button>
          </form>
        </Card>

        <Card>
          <h2 className="text-lg font-bold text-white">Decision-maker records</h2>
          <p className="mt-1 mb-4 text-sm text-slate-400">A person is linked to a company and reviewed separately. Email is optional; enter it only when the reviewed source explicitly publishes it.</p>
          {!companies.length && <p className="mb-3 rounded-xl border border-white/10 bg-white/[0.03] p-3 text-xs text-slate-400">Create a company record before adding a decision-maker.</p>}
          <form onSubmit={(event) => void createPerson(event)} className="space-y-3">
            <Field label="Company"><select required disabled={busy || !companies.length} value={personForm.company_id} onChange={(event) => setPersonForm({ ...personForm, company_id: event.target.value })} className={inputClass}><option value="">Select a company</option>{companies.filter((item) => !item.opted_out).map((item) => <option key={item.id} value={item.id}>{item.company_name}{item.city ? ` · ${item.city}` : ""}</option>)}</select></Field>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Full name"><input required minLength={2} maxLength={200} disabled={busy} value={personForm.full_name} onChange={(event) => setPersonForm({ ...personForm, full_name: event.target.value })} className={inputClass} /></Field>
              <Field label="Job title"><input maxLength={255} disabled={busy} value={personForm.job_title} onChange={(event) => setPersonForm({ ...personForm, job_title: event.target.value })} className={inputClass} /></Field>
            </div>
            <Field label="Published email (leave blank if the source does not show it)"><input type="email" disabled={busy} value={personForm.email} onChange={(event) => setPersonForm({ ...personForm, email: event.target.value, email_publication_confirmed: event.target.value ? personForm.email_publication_confirmed : false })} className={inputClass} placeholder="No enrichment or inferred addresses" /></Field>
            {personForm.email && <>
              <Field label="Exact page URL displaying this email"><input required type="url" disabled={busy} value={personForm.email_source_url} onChange={(event) => setPersonForm({ ...personForm, email_source_url: event.target.value })} className={inputClass} placeholder="Must also be included in source links below" /></Field>
              <Confirm checked={personForm.email_publication_confirmed} disabled={busy} onChange={(checked) => setPersonForm({ ...personForm, email_publication_confirmed: checked })}>I verified that this exact source page explicitly publishes the business/work email.</Confirm>
            </>}
            <Field label="Published business/work phone (optional)"><input type="tel" maxLength={40} disabled={busy} value={personForm.phone} onChange={(event) => setPersonForm({ ...personForm, phone: event.target.value, phone_publication_confirmed: event.target.value ? personForm.phone_publication_confirmed : false })} className={inputClass} placeholder="Only if explicitly listed on a public business page" /></Field>
            {personForm.phone && <>
              <Field label="Exact page URL displaying this work phone"><input required type="url" disabled={busy} value={personForm.phone_source_url} onChange={(event) => setPersonForm({ ...personForm, phone_source_url: event.target.value })} className={inputClass} placeholder="Must also be included in source links below" /></Field>
              <Confirm checked={personForm.phone_publication_confirmed} disabled={busy} onChange={(checked) => setPersonForm({ ...personForm, phone_publication_confirmed: checked })}>I verified that this exact source page explicitly publishes the business/work phone.</Confirm>
            </>}
            <Field label="Profile link (optional, HTTPS)"><input type="url" disabled={busy} value={personForm.profile_url} onChange={(event) => setPersonForm({ ...personForm, profile_url: event.target.value })} className={inputClass} /></Field>
            <Field label="Person source page URL(s) · one per line"><textarea required rows={2} disabled={busy} value={personForm.source_urls} onChange={(event) => setPersonForm({ ...personForm, source_urls: event.target.value })} className={inputClass} placeholder="https://example.com/person-or-company-page" /></Field>
            <Field label="Evidence summary (no pasted page dump)"><textarea required minLength={10} maxLength={4000} rows={2} disabled={busy} value={personForm.source_evidence} onChange={(event) => setPersonForm({ ...personForm, source_evidence: event.target.value })} className={inputClass} /></Field>
            <button disabled={busy || !companies.length} className={`${buttonClass} bg-blue-600 text-white hover:bg-blue-500`}>Stage decision-maker for review</button>
          </form>
        </Card>
      </div>

      <Card>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div><h2 className="text-lg font-bold text-white">Company review queue</h2><p className="mt-1 text-sm text-slate-400">{companies.length} companies loaded · {companies.reduce((sum, company) => sum + company.people_count, 0)} linked decision-maker records in this set.</p></div>
          <div className="flex flex-wrap gap-2">
            <input value={query} onChange={(event) => setQuery(event.target.value)} className={`${inputClass} min-w-[200px]`} placeholder="Find company, city, segment…" />
            <select value={reviewFilter} onChange={(event) => setReviewFilter(event.target.value)} className={`${inputClass} w-auto`}><option value="all">All review states</option><option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option></select>
          </div>
        </div>
        {filteredCompanies.length === 0 ? <Empty>{loading ? "Loading company records…" : "No matching company records. Add a record with a cited public page, or run discovery above."}</Empty> : (
          <div className="mt-4 space-y-3">
            {filteredCompanies.map((company) => (
              <article key={company.id} className="rounded-2xl border border-white/10 bg-slate-950/30 p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold text-white">{company.company_name}</h3><Badge variant={reviewVariant(company.review_status)}>{company.review_status}</Badge>{company.source_type && <Badge variant="default">{company.source_type === "official_business_website" ? "Likely business website" : "Likely public business directory"}</Badge>}{company.auto_staged && company.follow_up_status === "ready_for_manual_follow_up" && <Badge variant="accent">Ready for manual follow-up</Badge>}{company.fit_status !== "pending" && <Badge variant={company.fit_status === "fit" ? "success" : "default"}>fit: {company.fit_status}</Badge>}{company.opted_out && <Badge variant="warning">suppressed</Badge>}</div>
                    {company.auto_staged && <p className="mt-1 text-[11px] text-amber-100">Staged automatically; not human-verified. Check the cited business/contact evidence before any manual follow-up.</p>}
                    <p className="mt-1 text-sm text-slate-300">{[company.industry, company.company_domain].filter(Boolean).join(" · ") || "Industry/domain not listed"}</p>
                    <p className="mt-1 text-xs text-slate-400">{[company.city, company.region, company.country_code].filter(Boolean).join(", ") || "Geography not listed"} · {company.segment_name || "No segment"} · {company.people_count} decision-maker(s)</p>
                    {company.business_email && <p className="mt-2 text-xs text-slate-300">Published business inbox: <a href={`mailto:${company.business_email}`} className="text-blue-300">{company.business_email}</a>{company.business_email_source_url && <> · <a href={company.business_email_source_url} target="_blank" rel="noreferrer" className="text-blue-300">cited page ↗</a></>}</p>}
                    {company.business_phone && <p className="mt-1 text-xs text-slate-300">Published business phone: <a href={`tel:${company.business_phone}`} className="text-blue-300">{company.business_phone}</a>{company.business_phone_source_url && <> · <a href={company.business_phone_source_url} target="_blank" rel="noreferrer" className="text-blue-300">cited page ↗</a></>}</p>}
                    {company.description && <p className="mt-2 max-w-4xl text-xs text-slate-400">{company.description}</p>}
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
                      {company.website_url && <a href={company.website_url} target="_blank" rel="noreferrer" className="text-blue-300">Company website ↗</a>}
                      {(company.source_urls || []).map((url) => <a key={url} href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-blue-300">Source evidence ↗</a>)}
                      <span>Added {dateLabel(company.created_at)}</span>
                    </div>
                    {company.source_evidence && <p className="mt-2 text-xs text-slate-500">Evidence: {company.source_evidence}</p>}
                    {(company.recommended_offer || company.research_confidence) && <div className="mt-2 rounded-xl border border-emerald-400/15 bg-emerald-500/[0.04] p-3">
                      <div className="flex flex-wrap items-center gap-2"><strong className="text-xs text-emerald-100">{company.recommended_offer ? `Possible PEGTech fit: ${({ web_development: "Web Development", mobile_apps: "Mobile Apps", digital_marketing: "Digital Marketing", ai_solutions: "AI Solutions", ai_video_production: "AI Video Production" } as const)[company.recommended_offer]}` : "No specific PEGTech offer match · fit unknown"}</strong>{company.research_confidence && <Badge variant={company.research_confidence === "high" ? "success" : company.research_confidence === "medium" ? "accent" : "warning"}>{company.research_confidence} evidence</Badge>}</div>
                      {company.fit_notes && <p className="mt-1 text-xs leading-5 text-slate-300">{company.fit_notes}</p>}
                      {(company.research_evidence || []).map((item, index) => <p key={`${company.id}-research-${index}`} className="mt-2 text-xs leading-5 text-slate-400">{item.quote ? <>“{item.quote}”</> : item.signal}{item.quote && item.signal ? ` · ${item.signal}` : ""}{item.source_url && <> · <a href={item.source_url} target="_blank" rel="noreferrer" className="text-blue-300">cited source ↗</a></>}</p>)}
                      <p className="mt-2 text-[10px] text-slate-500">Research is a hypothesis, not proof of buying intent. Verify the cited source and choose or edit the offer before qualification; keep the fit unknown if evidence is too weak.</p>
                    </div>}
                    {company.review_note && <p className="mt-1 text-xs text-slate-500">Review note: {company.review_note}</p>}
                  </div>
                  <div className="flex gap-2">
                    <button disabled={busy} onClick={() => setActivityCompanyId(activityCompanyId === company.id ? null : company.id)} className={`${buttonClass} border border-white/10 bg-white/5 px-3 text-slate-200 hover:bg-white/10`}>Follow-up</button>
                    <button disabled={busy} onClick={() => { setEditingCompanyId(company.id); setCompanyDraft(companyDraftFrom(company)); }} className={`${buttonClass} border border-white/10 bg-white/5 px-3 text-slate-200 hover:bg-white/10`}>Review company</button>
                  </div>
                </div>
                {activityCompanyId === company.id && <div className="mt-4"><ProspectingActivityPanel entityType="company" entityId={company.id} entityLabel={company.company_name} optedOut={company.opted_out} canGenerateDraft={company.review_status === "approved" && company.fit_status === "fit" && Boolean(company.recommended_offer && company.business_email && company.business_email_source_url)} onUpdated={refreshWorkspace} onClose={() => setActivityCompanyId(null)} /></div>}
                {editingCompanyId === company.id && companyDraft && (
                  <form onSubmit={(event) => void saveCompanyReview(event)} className="mt-4 grid gap-3 border-t border-white/10 pt-4 sm:grid-cols-2">
                    <Field label="Company name"><input required value={companyDraft.company_name} onChange={(event) => setCompanyDraft({ ...companyDraft, company_name: event.target.value })} className={inputClass} /></Field>
                    <Field label="Segment"><select value={companyDraft.segment_id} onChange={(event) => setCompanyDraft({ ...companyDraft, segment_id: event.target.value })} className={inputClass}><option value="">Unassigned</option>{segments.filter((item) => item.status === "active").map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></Field>
                    <Field label="Company domain"><input value={companyDraft.company_domain} onChange={(event) => setCompanyDraft({ ...companyDraft, company_domain: event.target.value })} className={inputClass} placeholder="example.com" /></Field>
                    <Field label="Website URL"><input type="url" value={companyDraft.website_url} onChange={(event) => setCompanyDraft({ ...companyDraft, website_url: event.target.value })} className={inputClass} /></Field>
                    <Field label="Industry"><input value={companyDraft.industry} onChange={(event) => setCompanyDraft({ ...companyDraft, industry: event.target.value })} className={inputClass} /></Field>
                    <div className="grid grid-cols-3 gap-2"><Field label="City"><input value={companyDraft.city} onChange={(event) => setCompanyDraft({ ...companyDraft, city: event.target.value })} className={inputClass} /></Field><Field label="Region/state"><input value={companyDraft.region} onChange={(event) => setCompanyDraft({ ...companyDraft, region: event.target.value })} className={inputClass} /></Field><Field label="Country"><select value={companyDraft.country_code} onChange={(event) => setCompanyDraft({ ...companyDraft, country_code: event.target.value })} className={inputClass}><option value="NG">NG</option><option value="US">US</option><option value="CA">CA</option><option value="GB">GB</option></select></Field></div>
                    <div className="sm:col-span-2"><Field label="Description / source-supported summary"><textarea rows={2} value={companyDraft.description} onChange={(event) => setCompanyDraft({ ...companyDraft, description: event.target.value })} className={inputClass} /></Field></div>
                    <div className="sm:col-span-2"><Field label="Company source page URL(s) · one per line"><textarea required rows={2} value={companyDraft.source_urls} onChange={(event) => setCompanyDraft({ ...companyDraft, source_urls: event.target.value })} className={inputClass} /></Field></div>
                    <Field label="Published business email"><input type="email" value={companyDraft.business_email} onChange={(event) => setCompanyDraft({ ...companyDraft, business_email: event.target.value, business_email_publication_confirmed: false })} className={inputClass} /></Field>
                    {companyDraft.business_email && <Field label="Exact business-email publication URL"><input type="url" value={companyDraft.business_email_source_url} onChange={(event) => setCompanyDraft({ ...companyDraft, business_email_source_url: event.target.value, business_email_publication_confirmed: false })} className={inputClass} /></Field>}
                    {companyDraft.business_email && <div className="sm:col-span-2"><Confirm checked={companyDraft.business_email_publication_confirmed} onChange={(checked) => setCompanyDraft({ ...companyDraft, business_email_publication_confirmed: checked })}>I verified the exact cited source page explicitly publishes this business email.</Confirm></div>}
                    <Field label="Published business phone"><input type="tel" maxLength={40} value={companyDraft.business_phone} onChange={(event) => setCompanyDraft({ ...companyDraft, business_phone: event.target.value, business_phone_publication_confirmed: false })} className={inputClass} /></Field>
                    {companyDraft.business_phone && <Field label="Exact business-phone publication URL"><input type="url" value={companyDraft.business_phone_source_url} onChange={(event) => setCompanyDraft({ ...companyDraft, business_phone_source_url: event.target.value, business_phone_publication_confirmed: false })} className={inputClass} /></Field>}
                    {companyDraft.business_phone && <div className="sm:col-span-2"><Confirm checked={companyDraft.business_phone_publication_confirmed} onChange={(checked) => setCompanyDraft({ ...companyDraft, business_phone_publication_confirmed: checked })}>I verified the exact cited source page explicitly publishes this business phone.</Confirm></div>}
                    <div className="sm:col-span-2"><Field label="Source evidence summary"><textarea required minLength={10} value={companyDraft.source_evidence} onChange={(event) => setCompanyDraft({ ...companyDraft, source_evidence: event.target.value })} className={inputClass} /></Field></div>
                    <Field label="Company review"><select value={companyDraft.review_status} onChange={(event) => setCompanyDraft({ ...companyDraft, review_status: event.target.value as Company["review_status"] })} className={inputClass}><option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option></select></Field>
                    <Field label="Fit review"><select value={companyDraft.fit_status} onChange={(event) => setCompanyDraft({ ...companyDraft, fit_status: event.target.value as Company["fit_status"] })} className={inputClass}><option value="pending">Pending</option><option value="fit">Fit</option><option value="not_fit">Not fit</option></select></Field>
                    <Field label="Fit score (0–100)"><input inputMode="numeric" value={companyDraft.fit_score} onChange={(event) => setCompanyDraft({ ...companyDraft, fit_score: event.target.value })} className={inputClass} /></Field>
                    <Field label="Best-fitting PEGTech offer"><select value={companyDraft.recommended_offer} onChange={(event) => setCompanyDraft({ ...companyDraft, recommended_offer: event.target.value })} className={inputClass}><option value="">Not determined</option><option value="web_development">Web Development</option><option value="mobile_apps">Mobile Apps</option><option value="digital_marketing">Digital Marketing</option><option value="ai_solutions">AI Solutions</option><option value="ai_video_production">AI Video Production</option></select></Field>
                    <Field label="Review note"><input required={companyDraft.review_status !== "pending" || companyDraft.opted_out} value={companyDraft.review_note} onChange={(event) => setCompanyDraft({ ...companyDraft, review_note: event.target.value })} className={inputClass} /></Field>
                    <div className="sm:col-span-2"><Field label="Fit rationale"><textarea rows={2} value={companyDraft.fit_notes} onChange={(event) => setCompanyDraft({ ...companyDraft, fit_notes: event.target.value })} className={inputClass} /></Field></div>
                    <div className="sm:col-span-2"><Confirm checked={companyDraft.opted_out} disabled={company.opted_out} onChange={(checked) => setCompanyDraft({ ...companyDraft, opted_out: checked })}>Mark company as opted out. Its published business contacts, linked people, and their known work channels will be suppressed locally; this cannot be reversed here.</Confirm></div>
                    <div className="sm:col-span-2 flex gap-2"><button disabled={busy} className={`${buttonClass} bg-emerald-600 text-white hover:bg-emerald-500`}>Save company review</button><button type="button" onClick={() => { setEditingCompanyId(null); setCompanyDraft(null); }} className={`${buttonClass} border border-white/10 text-slate-300`}>Cancel</button></div>
                  </form>
                )}
              </article>
            ))}
          </div>
        )}
        <p className="mt-3 text-[11px] text-slate-500">The list shows the first 100 company records. This screen does not fetch pages; source URLs are stored as citations for staff review.</p>
      </Card>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block"><span className={labelClass}>{label}</span>{children}</label>;
}

function Confirm({ checked, onChange, children, disabled = false }: { checked: boolean; onChange: (checked: boolean) => void; children: React.ReactNode; disabled?: boolean }) {
  return <label className={`flex items-start gap-2 text-xs text-slate-300 ${disabled ? "cursor-not-allowed opacity-60" : "cursor-pointer"}`}><input type="checkbox" checked={checked} disabled={disabled} onChange={(event) => onChange(event.target.checked)} className="mt-0.5 accent-blue-500" /><span>{children}</span></label>;
}


function Empty({ children }: { children: React.ReactNode }) {
  return <p className="mt-4 rounded-xl border border-dashed border-white/10 p-4 text-sm text-slate-500">{children}</p>;
}
