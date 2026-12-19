/** PEGTech-owned internal public-page prospecting; no vendor search or outreach integration. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  Ban,
  CheckCircle2,
  Download,
  ExternalLink,
  Globe,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Upload,
  Users,
} from "lucide-react";
import { useTitle } from "../../lib/useTitle";
import { api, uploadFile } from "../../lib/api";
import { useAuth } from "../../lib/AuthContext";
import { useToast } from "../../lib/Toast";
import { Card } from "../../components/Card";
import { Container } from "../../components/Section";
import { Badge } from "../../components/Badge";
import { GlowBackground } from "../../components/GlowBackground";
import { ProspectingCampaignWorkspace } from "./ProspectingCampaignWorkspace";
import { ProspectingActivityPanel } from "./ProspectingActivityPanel";

type SourceStatus = "pending" | "approved" | "paused" | "rejected" | "auto_discovered";
type SourceType = "public_business_directory" | "official_business_website";
type SourcePolicy = {
  id: number | null;
  source_type: SourceType;
  label?: string;
  status: SourceStatus;
  use_permitted: boolean;
  terms_url?: string | null;
  privacy_policy_url?: string | null;
  permission_basis_evidence?: string | null;
  terms_review_evidence?: string | null;
  policy_review_evidence?: string | null;
  approval_note?: string | null;
  approved_at?: string | null;
};
type Source = {
  id: number;
  label: string;
  origin_url: string;
  hostname: string;
  source_type: SourceType;
  catalog_policy_id?: number | null;
  terms_url?: string | null;
  privacy_policy_url?: string | null;
  permission_basis_evidence?: string | null;
  terms_review_evidence?: string | null;
  policy_review_evidence?: string | null;
  use_permitted: boolean;
  status: SourceStatus;
  approval_note?: string | null;
  decision_note?: string | null;
  last_decided_by_id?: number | null;
  last_decided_at?: string | null;
  review_history: Array<{
    id: number;
    decision: string;
    decision_note: string;
    permission_basis_evidence?: string | null;
    terms_review_evidence?: string | null;
    policy_review_evidence?: string | null;
    reviewed_by_id?: number | null;
    reviewed_at?: string | null;
  }>;
  approved_at?: string | null;
  robots_status?: string | null;
  robots_checked_at?: string | null;
  robots_crawl_delay_seconds?: number | null;
};
type Prospect = {
  id: number;
  company_id?: number | null;
  discovery_run_id?: number | null;
  full_name?: string | null;
  job_title?: string | null;
  email?: string | null;
  email_source_url?: string | null;
  phone?: string | null;
  phone_source_url?: string | null;
  source_type?: SourceType | null;
  auto_staged?: boolean;
  follow_up_status?: string;
  follow_up_label?: string;
  company_name?: string | null;
  company_domain?: string | null;
  company_city?: string | null;
  company_country_code?: string | null;
  company_review_status?: "pending" | "approved" | "rejected" | null;
  company_fit_status?: "pending" | "fit" | "not_fit" | null;
  company_recommended_offer?: "web_development" | "mobile_apps" | "digital_marketing" | "ai_solutions" | "ai_video_production" | null;
  profile_url?: string | null;
  source_urls: string[];
  source_evidence?: string | null;
  review_status: "pending" | "approved" | "rejected";
  review_note?: string | null;
  reviewed_at?: string | null;
  fit_status: "pending" | "fit" | "not_fit";
  fit_score?: number | null;
  fit_notes?: string | null;
  opted_out: boolean;
  created_at?: string | null;
};
type SegmentOption = { id: number; name: string; slug: string; priority_rank: number; status: "active" | "paused" | "archived" };
type Run = {
  id: number;
  segment_id?: number | null;
  source_id: number;
  source_label?: string | null;
  page_urls: string[];
  pages_requested: number;
  pages_fetched: number;
  prospects_staged: number;
  companies_staged?: number;
  suppressed_skipped: number;
  duplicates_skipped?: number;
  status: string;
  robots_status?: string | null;
  error?: string | null;
  created_at?: string | null;
};
type Suppression = {
  id: number;
  email?: string | null;
  company_domain?: string | null;
  phone?: string | null;
  reason: string;
  evidence: string;
  created_at?: string | null;
};
type ImportPreviewRow = {
  row: number;
  record_type?: "company" | "person" | null;
  status: "ready" | "duplicate" | "error";
  messages: string[];
};
type ImportPreview = {
  total_rows: number;
  companies_to_import: number;
  people_to_import: number;
  duplicates_to_skip: number;
  error_count: number;
  rows: ImportPreviewRow[];
  preview_token?: string | null;
  expires_at?: number | null;
};
type ImportResult = {
  total_rows: number;
  companies_imported: number;
  people_imported: number;
  duplicates_skipped: number;
};
type AppStatus = {
  crawl_enabled: boolean;
  web_search_enabled: boolean;
  web_search_configured: boolean;
  web_search_ready: boolean;
  web_search_provider: string;
  web_search_supported_providers: string[];
  web_search_disabled_reason?: string | null;
  ai_research_ready: boolean;
  provider: string;
  source_count: number;
  approved_source_count: number;
  auto_discovered_source_count: number;
  pending_source_count: number;
  prospect_count: number;
  pending_review_count: number;
  company_count: number;
  company_pending_review_count: number;
  segment_count: number;
  suppression_count: number;
  max_pages_per_run: number;
  max_html_bytes: number;
  record_retention_days: number;
  retention_enabled: boolean;
  suppression_retention_days: number;
  suppression_retention_configured: boolean;
  suppression_retention_indefinite: boolean;
  crawl_disabled_reason?: string | null;
  automated_outreach: boolean;
};
type ProspectDraft = {
  full_name: string;
  job_title: string;
  email: string;
  email_source_url: string;
  email_publication_confirmed: boolean;
  phone: string;
  phone_source_url: string;
  phone_publication_confirmed: boolean;
  source_urls: string;
  source_evidence: string;
  company_name: string;
  company_domain: string;
  profile_url: string;
  review_status: Prospect["review_status"];
  review_note: string;
  fit_status: Prospect["fit_status"];
  fit_score: string;
  fit_notes: string;
  opted_out: boolean;
};

function errorDetail(data: any, fallback: string): string {
  if (typeof data?.detail === "string") return data.detail;
  if (data?.detail) return JSON.stringify(data.detail);
  return fallback;
}

async function readResponse<T>(res: Response, fallback: string): Promise<T> {
  let data: any = {};
  try {
    data = await res.json();
  } catch {
    // Keep the user-facing error useful even when a proxy returns non-JSON.
  }
  if (!res.ok) throw new Error(errorDetail(data, fallback));
  return data as T;
}

function sourceStatusClass(status: SourceStatus) {
  if (status === "approved") return "success" as const;
  if (status === "auto_discovered") return "accent" as const;
  if (status === "pending") return "warning" as const;
  return "default" as const;
}

function dateLabel(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function draftFromProspect(item: Prospect): ProspectDraft {
  return {
    full_name: item.full_name || "",
    job_title: item.job_title || "",
    email: item.email || "",
    email_source_url: item.email_source_url || "",
    email_publication_confirmed: Boolean(item.email && item.email_source_url),
    phone: item.phone || "",
    phone_source_url: item.phone_source_url || "",
    phone_publication_confirmed: Boolean(item.phone && item.phone_source_url),
    source_urls: (item.source_urls || []).join("\n"),
    source_evidence: item.source_evidence || "",
    company_name: item.company_name || "",
    company_domain: item.company_domain || "",
    profile_url: item.profile_url || "",
    review_status: item.review_status,
    review_note: item.review_note || "",
    fit_status: item.fit_status,
    fit_score: item.fit_score == null ? "" : String(item.fit_score),
    fit_notes: item.fit_notes || "",
    opted_out: item.opted_out,
  };
}

const inputClass = "w-full rounded-xl border border-white/10 bg-slate-950/60 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-blue-400 focus:outline-none";
const labelClass = "mb-1 block text-xs font-medium text-slate-300";
const buttonClass = "inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-40";

export function ProspectingAdmin() {
  useTitle("Internal Prospecting — PEGTech Admin");
  const navigate = useNavigate();
  const { user, initializing } = useAuth();
  const { show } = useToast();
  const isOwner = user?.typ === "staff" && user.role === "owner";

  const [status, setStatus] = useState<AppStatus | null>(null);
  const [sources, setSources] = useState<Source[]>([]);
  const [sourcePolicies, setSourcePolicies] = useState<SourcePolicy[]>([]);
  const [segmentOptions, setSegmentOptions] = useState<SegmentOption[]>([]);
  const [runSegmentId, setRunSegmentId] = useState("");
  const [runs, setRuns] = useState<Run[]>([]);
  const [prospects, setProspects] = useState<Prospect[]>([]);
  const [suppressions, setSuppressions] = useState<Suppression[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvPreview, setCsvPreview] = useState<ImportPreview | null>(null);
  const [csvInputVersion, setCsvInputVersion] = useState(0);

  const [sourceLabel, setSourceLabel] = useState("");
  const [sourceOrigin, setSourceOrigin] = useState("");
  const [sourceType, setSourceType] = useState<SourceType>("public_business_directory");
  const [policyType, setPolicyType] = useState<SourceType>("public_business_directory");
  const [classTermsUrl, setClassTermsUrl] = useState("");
  const [classPrivacyUrl, setClassPrivacyUrl] = useState("");
  const [classPermissionEvidence, setClassPermissionEvidence] = useState("");
  const [classTermsEvidence, setClassTermsEvidence] = useState("");
  const [classPolicyEvidence, setClassPolicyEvidence] = useState("");
  const [classApprovalNote, setClassApprovalNote] = useState("");
  const [confirmClassPermission, setConfirmClassPermission] = useState(false);
  const [confirmClassTerms, setConfirmClassTerms] = useState(false);
  const [confirmClassPolicy, setConfirmClassPolicy] = useState(false);
  const [termsUrl, setTermsUrl] = useState("");
  const [privacyUrl, setPrivacyUrl] = useState("");
  const [reviewSourceId, setReviewSourceId] = useState("");
  const [permissionEvidence, setPermissionEvidence] = useState("");
  const [termsEvidence, setTermsEvidence] = useState("");
  const [policyEvidence, setPolicyEvidence] = useState("");
  const [approvalNote, setApprovalNote] = useState("");
  const [sourceDecisionNote, setSourceDecisionNote] = useState("");
  const [confirmPermission, setConfirmPermission] = useState(false);
  const [confirmTerms, setConfirmTerms] = useState(false);
  const [confirmPolicy, setConfirmPolicy] = useState(false);

  const [crawlSourceId, setCrawlSourceId] = useState("");
  const [pageUrls, setPageUrls] = useState("");
  const [confirmSourceReview, setConfirmSourceReview] = useState(false);

  const [prospectQuery, setProspectQuery] = useState("");
  const [prospectFilter, setProspectFilter] = useState("all");
  const [editingProspectId, setEditingProspectId] = useState<number | null>(null);
  const [prospectDraft, setProspectDraft] = useState<ProspectDraft | null>(null);
  const [activityProspectId, setActivityProspectId] = useState<number | null>(null);

  const [suppressionEmail, setSuppressionEmail] = useState("");
  const [suppressionDomain, setSuppressionDomain] = useState("");
  const [suppressionPhone, setSuppressionPhone] = useState("");
  const [suppressionReason, setSuppressionReason] = useState("");
  const [suppressionEvidence, setSuppressionEvidence] = useState("");

  const approvedSources = useMemo(() => sources.filter((source) => source.status === "approved" && source.use_permitted), [sources]);
  const selectedReviewSource = sources.find((source) => String(source.id) === reviewSourceId);
  const selectedClassPolicy = sourcePolicies.find((policy) => policy.source_type === policyType);
  const filteredProspects = useMemo(() => {
    const query = prospectQuery.trim().toLowerCase();
    return prospects.filter((item) => {
      if (prospectFilter !== "all" && item.review_status !== prospectFilter) return false;
      if (!query) return true;
      return [item.full_name, item.email, item.company_name, item.job_title]
        .some((value) => value?.toLowerCase().includes(query));
    });
  }, [prospects, prospectQuery, prospectFilter]);
  const selectedActivityProspect = prospects.find((item) => item.id === activityProspectId) || null;

  const hasLoadedOnce = useRef(false);
  const load = useCallback(async () => {
    if (initializing || !user || user.typ !== "staff") return;
    if (!hasLoadedOnce.current) setLoading(true);
    try {
      const [statusRes, sourcesRes, policiesRes, runsRes, prospectsRes, suppressionsRes, segmentsRes] = await Promise.all([
        api.get("/api/admin/prospecting/status"),
        api.get("/api/admin/prospecting/sources"),
        api.get("/api/admin/prospecting/source-policies"),
        api.get("/api/admin/prospecting/runs?limit=30"),
        api.get("/api/admin/prospecting/people?limit=100"),
        api.get("/api/admin/prospecting/suppressions?limit=100"),
        api.get("/api/admin/prospecting/segments"),
      ]);
      const [nextStatus, nextSources, nextPolicies, nextRuns, nextProspects, nextSuppressions, nextSegments] = await Promise.all([
        readResponse<AppStatus>(statusRes, "Could not load status."),
        readResponse<Source[]>(sourcesRes, "Could not load sources."),
        readResponse<SourcePolicy[]>(policiesRes, "Could not load source-class policies."),
        readResponse<Run[]>(runsRes, "Could not load discovery runs."),
        readResponse<{ items: Prospect[]; total: number }>(prospectsRes, "Could not load people."),
        readResponse<{ items: Suppression[]; total: number }>(suppressionsRes, "Could not load suppressions."),
        readResponse<SegmentOption[]>(segmentsRes, "Could not load campaign segments."),
      ]);
      setStatus(nextStatus);
      setSources(nextSources);
      setSourcePolicies(nextPolicies);
      setSegmentOptions(nextSegments);
      setRunSegmentId((current) => nextSegments.some((item) => item.status === "active" && String(item.id) === current) ? current : String(nextSegments.filter((item) => item.status === "active").sort((a, b) => a.priority_rank - b.priority_rank)[0]?.id || ""));
      setRuns(nextRuns);
      setProspects(nextProspects.items);
      setSuppressions(nextSuppressions.items);
      const nextApprovedSources = nextSources.filter((source) => source.status === "approved" && source.use_permitted);
      if (!nextApprovedSources.some((source) => String(source.id) === crawlSourceId)) {
        setCrawlSourceId(nextApprovedSources[0] ? String(nextApprovedSources[0].id) : "");
      }
      const nextReviewableSources = nextSources.filter((source) => source.status === "pending" || source.status === "paused");
      if (!nextReviewableSources.some((source) => String(source.id) === reviewSourceId)) {
        setReviewSourceId(nextReviewableSources[0] ? String(nextReviewableSources[0].id) : "");
      }
    } catch (error) {
      show(error instanceof Error ? error.message : "Could not load the internal prospecting workspace.", "error");
    } finally {
      setLoading(false);
      hasLoadedOnce.current = true;
    }
  }, [initializing, user, show, crawlSourceId, reviewSourceId]);

  useEffect(() => {
    if (!initializing && (!user || user.typ !== "staff")) navigate("/signin");
  }, [initializing, user, navigate]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!runs.some((run) => run.status === "queued" || run.status === "running")) return;
    const timer = window.setInterval(() => { void load(); }, 3000);
    return () => window.clearInterval(timer);
  }, [runs, load]);

  const perform = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
      await load();
    } catch (error) {
      show(error instanceof Error ? error.message : "The action could not be completed.", "error");
    } finally {
      setBusy(false);
    }
  };

  const downloadImportTemplate = async () => {
    setBusy(true);
    try {
      const res = await api.get("/api/admin/prospecting/imports/template");
      if (!res.ok) await readResponse<unknown>(res, "Could not download the prospecting CSV template.");
      const url = URL.createObjectURL(await res.blob());
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "prospecting-import-template.csv";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      show(error instanceof Error ? error.message : "Could not download the CSV template.", "error");
    } finally {
      setBusy(false);
    }
  };

  const previewCsvImport = async () => {
    if (!csvFile) {
      show("Choose a CSV file to preview.", "error");
      return;
    }
    setBusy(true);
    try {
      const res = await uploadFile("/api/admin/prospecting/imports/preview", csvFile);
      const preview = await readResponse<ImportPreview>(res, "Could not validate this CSV file.");
      setCsvPreview(preview);
      if (preview.error_count > 0) {
        show(`Preview found ${preview.error_count} issue(s). Nothing was imported.`, "error");
      } else {
        show("CSV preview is ready. No records have been imported yet.", "success");
      }
    } catch (error) {
      setCsvPreview(null);
      show(error instanceof Error ? error.message : "Could not validate this CSV file.", "error");
    } finally {
      setBusy(false);
    }
  };

  const commitCsvImport = async () => {
    if (!csvFile || !csvPreview?.preview_token || csvPreview.error_count > 0) return;
    const confirmed = window.confirm(
      `Import ${csvPreview.companies_to_import} company row(s) and ${csvPreview.people_to_import} person row(s)? All records will remain pending human review. No messages will be sent.`,
    );
    if (!confirmed) return;
    setBusy(true);
    try {
      const res = await uploadFile("/api/admin/prospecting/imports/commit", csvFile, {
        preview_token: csvPreview.preview_token,
      });
      const result = await readResponse<ImportResult>(res, "Could not import this CSV file.");
      setCsvFile(null);
      setCsvPreview(null);
      setCsvInputVersion((version) => version + 1);
      await load();
      show(`Imported ${result.companies_imported} company record(s) and ${result.people_imported} person record(s); skipped ${result.duplicates_skipped} duplicate(s).`, "success");
    } catch (error) {
      show(error instanceof Error ? error.message : "Could not import this CSV file.", "error");
    } finally {
      setBusy(false);
    }
  };

  const createSource = async (event: FormEvent) => {
    event.preventDefault();
    await perform(async () => {
      const res = await api.post("/api/admin/prospecting/sources", {
        label: sourceLabel,
        origin_url: sourceOrigin,
        source_type: sourceType,
        terms_url: termsUrl || null,
        privacy_policy_url: privacyUrl || null,
      });
      const created = await readResponse<Source>(res, "Could not register this source.");
      setSourceLabel("");
      setSourceOrigin("");
      setTermsUrl("");
      setPrivacyUrl("");
      setReviewSourceId(String(created.id));
      show("Source registered as pending. No page was fetched.", "success");
    });
  };

  const approveSource = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedReviewSource) return;
    if (!confirmPermission || !confirmTerms || !confirmPolicy) {
      show("Confirm that intended use is permitted and that both terms and privacy/policy were reviewed.", "error");
      return;
    }
    await perform(async () => {
      const res = await api.post(`/api/admin/prospecting/sources/${selectedReviewSource.id}/approve`, {
        public_source_use_permitted: true,
        terms_reviewed: true,
        privacy_policy_reviewed: true,
        permission_basis_evidence: permissionEvidence,
        terms_review_evidence: termsEvidence,
        policy_review_evidence: policyEvidence,
        approval_note: approvalNote,
      });
      await readResponse<Source>(res, "Could not approve this source.");
      setConfirmPermission(false);
      setConfirmTerms(false);
      setConfirmPolicy(false);
      setPermissionEvidence("");
      setTermsEvidence("");
      setPolicyEvidence("");
      setApprovalNote("");
      show("Source approved for limited internal page review.", "success");
    });
  };

  const approveSourcePolicy = async (event: FormEvent) => {
    event.preventDefault();
    if (!confirmClassPermission || !confirmClassTerms || !confirmClassPolicy) {
      show("Confirm the source-class permission, terms, and privacy/policy review.", "error");
      return;
    }
    await perform(async () => {
      const res = await api.post(`/api/admin/prospecting/source-policies/${policyType}/approve`, {
        public_source_use_permitted: true,
        terms_reviewed: true,
        privacy_policy_reviewed: true,
        terms_url: classTermsUrl || null,
        privacy_policy_url: classPrivacyUrl || null,
        permission_basis_evidence: classPermissionEvidence,
        terms_review_evidence: classTermsEvidence,
        policy_review_evidence: classPolicyEvidence,
        approval_note: classApprovalNote,
      });
      await readResponse<SourcePolicy>(res, "Could not approve this source class.");
      setConfirmClassPermission(false);
      setConfirmClassTerms(false);
      setConfirmClassPolicy(false);
      setClassPermissionEvidence("");
      setClassTermsEvidence("");
      setClassPolicyEvidence("");
      setClassApprovalNote("");
      show("Source class approved. Exact source hosts still need catalog registration and host-level review.", "success");
    });
  };

  const pauseSourcePolicy = async (policy: SourcePolicy) => {
    await perform(async () => {
      const res = await api.post(`/api/admin/prospecting/source-policies/${policy.source_type}/pause`, {
        note: classApprovalNote.trim() || "Paused for a fresh source-class terms/privacy review.",
      });
      await readResponse<SourcePolicy>(res, "Could not pause this source class.");
      setClassApprovalNote("");
      show("Source class paused. Runs using its linked catalog hosts will be blocked before fetching.", "success");
    });
  };

  const pauseSource = async (source: Source) => {
    await perform(async () => {
      const res = await api.post(`/api/admin/prospecting/sources/${source.id}/pause`, {
        note: sourceDecisionNote.trim() || "Paused by owner for a fresh source-policy review.",
      });
      await readResponse<Source>(res, "Could not pause this source.");
      setSourceDecisionNote("");
      show("Source paused. Further page fetching is blocked.", "success");
    });
  };

  const rejectSource = async (source: Source) => {
    await perform(async () => {
      const res = await api.post(`/api/admin/prospecting/sources/${source.id}/reject`, {
        note: sourceDecisionNote.trim() || "Not approved for PEGTech's intended source use.",
      });
      await readResponse<Source>(res, "Could not reject this source.");
      setSourceDecisionNote("");
      show("Source rejected. Its review record remains in the audit list.", "success");
    });
  };

  const discover = async (event: FormEvent) => {
    event.preventDefault();
    const source = approvedSources.find((item) => String(item.id) === crawlSourceId);
    if (!source) {
      show("Choose an owner-approved source first.", "error");
      return;
    }
    if (!confirmSourceReview) {
      show("Confirm that you selected only pages covered by the approved source review.", "error");
      return;
    }
    const urls = pageUrls.split(/\r?\n/).map((url) => url.trim()).filter(Boolean);
    await perform(async () => {
      const res = await api.post(`/api/admin/prospecting/sources/${source.id}/discover`, { page_urls: urls, segment_id: runSegmentId ? Number(runSegmentId) : null });
      const run = await readResponse<Run>(res, "Could not inspect these pages.");
      setPageUrls("");
      setConfirmSourceReview(false);
      show(`Run ${run.id} queued for background review. No contact is being contacted.`, "info");
    });
  };

  const openReview = (item: Prospect) => {
    setEditingProspectId(item.id);
    setProspectDraft(draftFromProspect(item));
  };

  const saveProspectReview = async (event: FormEvent) => {
    event.preventDefault();
    if (!editingProspectId || !prospectDraft) return;
    const score = prospectDraft.fit_score.trim() ? Number(prospectDraft.fit_score) : null;
    if (score !== null && (!Number.isInteger(score) || score < 0 || score > 100)) {
      show("Fit score must be a whole number from 0 to 100.", "error");
      return;
    }
    if (prospectDraft.email.trim() && (!prospectDraft.email_publication_confirmed || !prospectDraft.email_source_url.trim())) {
      show("Verify the exact source page that explicitly publishes this email; do not infer or enrich addresses.", "error");
      return;
    }
    if (prospectDraft.phone.trim() && (!prospectDraft.phone_publication_confirmed || !prospectDraft.phone_source_url.trim())) {
      show("Verify the exact source page that explicitly publishes this business/work phone; do not infer or enrich it.", "error");
      return;
    }
    const evidenceUrls = prospectDraft.source_urls.split(/\r?\n/).map((url) => url.trim()).filter(Boolean);
    if (!evidenceUrls.length) {
      show("Keep at least one public source link on the person record.", "error");
      return;
    }
    if (prospectDraft.email.trim() && !evidenceUrls.includes(prospectDraft.email_source_url.trim())) {
      show("The exact email-source URL must also be included among this person's source links.", "error");
      return;
    }
    if (prospectDraft.phone.trim() && !evidenceUrls.includes(prospectDraft.phone_source_url.trim())) {
      show("The exact phone-source URL must also be included among this person's source links.", "error");
      return;
    }
    await perform(async () => {
      const res = await api.put(`/api/admin/prospecting/people/${editingProspectId}/review`, {
        full_name: prospectDraft.full_name.trim() || null,
        job_title: prospectDraft.job_title.trim() || null,
        email: prospectDraft.email.trim() || null,
        email_source_url: prospectDraft.email.trim() ? prospectDraft.email_source_url.trim() : null,
        email_publication_confirmed: Boolean(prospectDraft.email.trim() && prospectDraft.email_publication_confirmed),
        phone: prospectDraft.phone.trim() || null,
        phone_source_url: prospectDraft.phone.trim() ? prospectDraft.phone_source_url.trim() : null,
        phone_publication_confirmed: Boolean(prospectDraft.phone.trim() && prospectDraft.phone_publication_confirmed),
        source_urls: evidenceUrls,
        source_evidence: prospectDraft.source_evidence.trim() || null,
        company_id: prospects.find((item) => item.id === editingProspectId)?.company_id ?? null,
        company_name: prospectDraft.company_name.trim() || null,
        company_domain: prospectDraft.company_domain.trim() || null,
        profile_url: prospectDraft.profile_url.trim() || null,
        review_status: prospectDraft.review_status,
        review_note: prospectDraft.review_note.trim() || null,
        fit_status: prospectDraft.fit_status,
        fit_score: score,
        fit_notes: prospectDraft.fit_notes.trim() || null,
        opted_out: prospectDraft.opted_out,
      });
      await readResponse<Prospect>(res, "Could not save this prospect review.");
      setEditingProspectId(null);
      setProspectDraft(null);
      show("Prospect review saved in PEGTech's internal records.", "success");
    });
  };

  const createSuppression = async (event: FormEvent) => {
    event.preventDefault();
    const email = suppressionEmail.trim();
    const domain = suppressionDomain.trim();
    const phone = suppressionPhone.trim();
    if ([email, domain, phone].filter(Boolean).length !== 1) {
      show("Enter exactly one email address, company domain, or phone number.", "error");
      return;
    }
    await perform(async () => {
      const res = await api.post("/api/admin/prospecting/suppressions", {
        email: email || null,
        company_domain: domain || null,
        phone: phone || null,
        reason: suppressionReason,
        evidence: suppressionEvidence,
      });
      const row = await readResponse<Suppression & { already_present?: boolean }>(res, "Could not record this suppression.");
      setSuppressionEmail("");
      setSuppressionDomain("");
      setSuppressionPhone("");
      setSuppressionReason("");
      setSuppressionEvidence("");
      show(row.already_present ? "This identifier was already suppressed." : "Suppression recorded locally and applied to matching prospects.", "success");
    });
  };

  if (initializing || loading) {
    return (
      <div className="min-h-[70vh] flex items-center justify-center">
        <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-blue-500" />
      </div>
    );
  }

  return (
    <div className="relative min-h-screen overflow-hidden py-8 px-4">
      <GlowBackground />
      <Container className="relative space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <Link to="/admin" className="inline-flex items-center gap-2 text-sm text-slate-400 hover:text-white mb-4">
              <ArrowLeft size={15} /> Admin portal
            </Link>
            <div><Badge variant="accent" className="mb-3">PEGTech internal use only</Badge></div>
            <h1 className="text-3xl font-bold text-white">AI Lead Research</h1>
            <p className="mt-2 max-w-3xl text-sm text-slate-400">
              Search any business category by location; an ICP is optional. Flexible mode inspects safe public search-result pages without pre-approving each host; approved-only mode remains optional. Results are staged for human evidence review before any manual follow-up; nothing is sent or scheduled.
            </p>
          </div>
          <button onClick={() => void load()} disabled={busy} className={`${buttonClass} border border-white/10 bg-white/5 text-slate-200 hover:bg-white/10`}>
            <RefreshCw size={15} /> Refresh
          </button>
        </div>

        <Card className="border-amber-400/20 bg-amber-500/[0.06]" padding="md">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 shrink-0 text-amber-300" size={19} />
            <div className="text-sm text-slate-200">
              <p className="font-semibold text-amber-100">{approvedSources.length ? `${approvedSources.length} host(s) are available for approved-only mode.` : "Flexible prospecting does not require you to pre-approve each host."}</p>
              <p className="mt-1 text-slate-300">Choose Flexible mode for public search-result hosts or Approved-only mode for the exact-host catalog. Page fetching remains bounded, HTTPS-only, network-safe and robots-aware; hosts used in flexible mode are labeled as auto-discovered, not owner-approved.</p>
              <p className="mt-2 text-xs text-amber-100">Named business/work contacts are staged only when explicitly present on a cited allowed page. Search/AI relevance is not verification. Staff must review the business and contact evidence before reaching out; outreach, sending, and scheduling remain manual.</p>
              <p className="mt-2 text-xs text-slate-400">Search-provider keys stay server-side. Follow each provider's terms, privacy/data-flow requirements, rate limits and pricing; additional vendors need their own adapter.</p>
            </div>
          </div>
        </Card>

        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-8">
          <Metric label="AI web search" value={status?.web_search_ready ? "Ready" : status?.web_search_enabled ? "Setup required" : "Off by default"} icon={<Search size={16} />} good={Boolean(status?.web_search_ready)} />
          <Metric label="Page fetcher" value={status?.crawl_enabled ? "Enabled" : "Off by default"} icon={<Globe size={16} />} good={Boolean(status?.crawl_enabled)} />
          <Metric label="Approved · auto-discovered hosts" value={`${status?.approved_source_count ?? 0} · ${status?.auto_discovered_source_count ?? 0}`} icon={<ShieldCheck size={16} />} good={Boolean((status?.approved_source_count ?? 0) + (status?.auto_discovered_source_count ?? 0))} />
          <Metric label="Companies awaiting review" value={String(status?.company_pending_review_count ?? 0)} icon={<Users size={16} />} />
          <Metric label="People awaiting review" value={String(status?.pending_review_count ?? 0)} icon={<Users size={16} />} />
          <Metric label="Local suppressions" value={String(status?.suppression_count ?? 0)} icon={<Ban size={16} />} />
          <Metric label="Record retention" value={status?.retention_enabled ? `${status.record_retention_days} days` : "Not configured"} icon={<ShieldCheck size={16} />} good={Boolean(status?.retention_enabled)} />
          <Metric label="Suppression retention" value={!status?.suppression_retention_configured ? "Not configured" : status.suppression_retention_indefinite ? "Indefinite" : `${status.suppression_retention_days} days`} icon={<ShieldCheck size={16} />} good={Boolean(status?.suppression_retention_configured)} />
        </div>

        {status && !status.crawl_enabled && (
          <div className="rounded-2xl border border-amber-400/20 bg-amber-500/[0.05] px-4 py-3 text-sm text-amber-100">
            <strong>Page fetching is disabled.</strong> {status.crawl_disabled_reason}
          </div>
        )}

        <ProspectingCampaignWorkspace sources={sources} onUpdated={() => void load()} />

        <details className="rounded-2xl border border-white/10 bg-slate-950/20 p-4">
          <summary className="cursor-pointer list-inside text-sm font-semibold text-slate-300">Advanced source, CSV import & manual page-fetch controls</summary>
          <p className="mt-2 text-xs text-slate-500">Most staff can use AI company search above. Open these controls for CSV migration, owner source approval, or the separate explicit-page fetcher.</p>
          <div className="mt-4 space-y-6">
        <Card>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-lg font-bold text-white">Bulk import from CSV</h2>
              <p className="mt-1 max-w-3xl text-sm text-slate-400">Preview first, then import source-cited records as pending. Hosts do not need prior registration; unsafe URLs and explicitly paused or rejected hosts remain blocked. The CSV is not saved as an uploaded file, and this workflow never sends messages.</p>
            </div>
            <button type="button" onClick={() => void downloadImportTemplate()} disabled={busy} className={`${buttonClass} border border-white/10 bg-white/5 text-slate-200 hover:bg-white/10`}>
              <Download size={15} /> Download template
            </button>
          </div>
          <p className="mt-4 rounded-xl border border-blue-400/15 bg-blue-500/[0.035] p-3 text-xs text-slate-300">Citations must be public HTTPS pages with evidence notes. They are not fetched during import and do not need to be added to the optional approved-host catalog first.</p>
          <p className="mt-3 text-xs leading-5 text-slate-400">
            Required columns: <code>record_type</code>, <code>source_url</code>, <code>source_evidence</code>. Company rows require <code>company_name</code>; person rows require <code>person_name</code> and must match a company row in this file or an existing company record. A person's company-name text alone will not create a company. Any email requires <code>email_source_url</code> to equal that row's source URL and <code>email_publication_confirmed=true</code> only when the page explicitly publishes the address. Maximum 250 rows / 1 MB.
          </p>
          <div className="mt-4 flex flex-wrap items-end gap-3">
            <Field label="CSV file">
              <input
                key={csvInputVersion}
                type="file"
                accept=".csv,text/csv"
                disabled={busy}
                onChange={(event) => {
                  setCsvFile(event.target.files?.[0] || null);
                  setCsvPreview(null);
                }}
                className={`${inputClass} file:mr-3 file:rounded-lg file:border-0 file:bg-white/10 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-slate-200`}
              />
            </Field>
            <button type="button" onClick={() => void previewCsvImport()} disabled={busy || !csvFile} className={`${buttonClass} bg-blue-600 text-white hover:bg-blue-500`}>
              <Search size={15} /> Preview CSV
            </button>
            <button type="button" onClick={() => void commitCsvImport()} disabled={busy || !csvFile || !csvPreview?.preview_token || csvPreview.error_count > 0} className={`${buttonClass} bg-emerald-600 text-white hover:bg-emerald-500`}>
              <Upload size={15} /> Import validated rows
            </button>
          </div>
          {csvFile && <p className="mt-2 text-xs text-slate-500">Selected: {csvFile.name} · {(csvFile.size / 1024).toFixed(1)} KB</p>}
          {csvPreview && (
            <div className="mt-4 rounded-xl border border-white/10 bg-slate-950/40 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={csvPreview.error_count ? "warning" : "success"}>{csvPreview.error_count ? `${csvPreview.error_count} issue(s)` : "Ready for confirmation"}</Badge>
                <span className="text-xs text-slate-400">{csvPreview.total_rows} rows · {csvPreview.companies_to_import} new companies · {csvPreview.people_to_import} new people · {csvPreview.duplicates_to_skip} duplicate(s) to skip</span>
              </div>
              {csvPreview.expires_at && <p className="mt-2 text-xs text-slate-500">Preview expires {new Date(csvPreview.expires_at * 1000).toLocaleTimeString()}; re-preview if it expires or the file changes.</p>}
              {csvPreview.rows.length > 0 && (
                <ul className="mt-3 max-h-64 space-y-2 overflow-y-auto">
                  {csvPreview.rows.map((row) => (
                    <li key={row.row} className="flex flex-wrap items-start gap-2 rounded-lg border border-white/5 px-3 py-2 text-xs">
                      <Badge variant={row.status === "ready" ? "success" : row.status === "error" ? "warning" : "default"}>{row.status}</Badge>
                      <span className="font-medium text-slate-200">Row {row.row}{row.record_type ? ` · ${row.record_type}` : ""}</span>
                      <span className="min-w-[160px] flex-1 text-slate-400">{row.messages.length ? row.messages.join(" ") : "Validated; will remain pending human review."}</span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="mt-3 text-[11px] text-slate-500">The preview is bound to this exact file and your staff session. Citation safety, explicit source blocks and suppression checks run again at commit time.</p>
            </div>
          )}
        </Card>

        <Card className="border-indigo-400/20 bg-indigo-500/[0.035]">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold text-white">Optional approved-source catalog</h2>
              <p className="mt-1 max-w-3xl text-sm text-slate-400">Use this catalog when you want strict approved-only searches or explicit manual page fetches. It is not required for Flexible business discovery; auto-discovered hosts are labeled separately and remain available for review.</p>
            </div>
            <div className="flex flex-wrap gap-2">
              {sourcePolicies.map((policy) => <Badge key={policy.source_type} variant={sourceStatusClass(policy.status)}>{policy.source_type === "public_business_directory" ? "Directories" : "Official business sites"}: {policy.status}</Badge>)}
            </div>
          </div>
          {!isOwner && <p className="mt-3 rounded-xl bg-white/5 p-3 text-xs text-slate-300">Owner access is required to approve or pause a source class.</p>}
          {isOwner && (
            <form onSubmit={(event) => void approveSourcePolicy(event)} className="mt-4 grid gap-3 lg:grid-cols-2">
              <Field label="Source class">
                <select value={policyType} onChange={(event) => setPolicyType(event.target.value as SourceType)} className={inputClass}>
                  <option value="public_business_directory">Public business directory</option>
                  <option value="official_business_website">Official business website</option>
                </select>
              </Field>
              <div className="flex items-end gap-2">
                <Badge variant={sourceStatusClass(selectedClassPolicy?.status || "pending")}>{selectedClassPolicy?.status || "pending"}</Badge>
                {selectedClassPolicy?.approved_at && <span className="text-xs text-slate-500">Reviewed {dateLabel(selectedClassPolicy.approved_at)}</span>}
              </div>
              <Field label="Class terms URL (if available)"><input value={classTermsUrl} onChange={(event) => setClassTermsUrl(event.target.value)} className={inputClass} placeholder="https://…/terms" /></Field>
              <Field label="Class privacy policy URL (if available)"><input value={classPrivacyUrl} onChange={(event) => setClassPrivacyUrl(event.target.value)} className={inputClass} placeholder="https://…/privacy" /></Field>
              <Field label="Evidence intended class use is permitted"><textarea required minLength={10} maxLength={4000} rows={2} value={classPermissionEvidence} onChange={(event) => setClassPermissionEvidence(event.target.value)} className={inputClass} placeholder="Record permission basis, source class scope, and any limits." /></Field>
              <Field label="Source-class terms review"><textarea required minLength={10} maxLength={4000} rows={2} value={classTermsEvidence} onChange={(event) => setClassTermsEvidence(event.target.value)} className={inputClass} placeholder="Document reviewed terms, version/date, and allowed use." /></Field>
              <Field label="Privacy / provider data-flow review"><textarea required minLength={10} maxLength={4000} rows={2} value={classPolicyEvidence} onChange={(event) => setClassPolicyEvidence(event.target.value)} className={inputClass} placeholder="Record DPO/privacy review, search-provider data flow, and applicable safeguards." /></Field>
              <Field label="Owner approval note"><input required minLength={5} maxLength={1000} value={classApprovalNote} onChange={(event) => setClassApprovalNote(event.target.value)} className={inputClass} placeholder="Scope and limits for approved source class" /></Field>
              <div className="space-y-2 text-xs text-slate-300 lg:col-span-2">
                <Confirm checked={confirmClassPermission} onChange={setConfirmClassPermission}>I confirmed that this source class may be used for the recorded limited business research.</Confirm>
                <Confirm checked={confirmClassTerms} onChange={setConfirmClassTerms}>I reviewed applicable source/provider terms and documented the permitted scope.</Confirm>
                <Confirm checked={confirmClassPolicy} onChange={setConfirmClassPolicy}>I reviewed privacy, DPO, provider data-flow, and policy requirements for this class.</Confirm>
              </div>
              <div className="flex flex-wrap gap-2 lg:col-span-2">
                <button disabled={busy || selectedClassPolicy?.status === "approved" || !confirmClassPermission || !confirmClassTerms || !confirmClassPolicy} className={`${buttonClass} bg-indigo-600 text-white hover:bg-indigo-500`}><CheckCircle2 size={15} /> Approve source class</button>
                {selectedClassPolicy?.status === "approved" && <button type="button" disabled={busy} onClick={() => void pauseSourcePolicy(selectedClassPolicy)} className={`${buttonClass} border border-amber-300/20 bg-amber-500/10 text-amber-100 hover:bg-amber-500/20`}>Pause class</button>}
              </div>
              {selectedClassPolicy?.status === "approved" && <p className="text-xs text-amber-100 lg:col-span-2">A fresh approval requires pausing this class first. Pausing blocks future use of linked hosts.</p>}
            </form>
          )}
        </Card>

        <div className="grid gap-6 xl:grid-cols-2">
          <Card>
            <h2 className="text-lg font-bold text-white">1. Propose a source</h2>
            <p className="mt-1 mb-4 text-sm text-slate-400">Register a specific website or directory. This creates a pending record only; it makes no network request.</p>
            <form onSubmit={(event) => void createSource(event)} className="space-y-3">
              <Field label="Source label"><input required maxLength={160} value={sourceLabel} onChange={(event) => setSourceLabel(event.target.value)} className={inputClass} placeholder="Business directory or company website" /></Field>
              <Field label="Source type"><select value={sourceType} onChange={(event) => setSourceType(event.target.value as SourceType)} className={inputClass}><option value="public_business_directory">Public business directory</option><option value="official_business_website">Official business website</option></select></Field>
              <Field label="Website origin (HTTPS only)"><input required value={sourceOrigin} onChange={(event) => setSourceOrigin(event.target.value)} className={inputClass} placeholder="https://directory.example" /></Field>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Terms URL (if available)"><input value={termsUrl} onChange={(event) => setTermsUrl(event.target.value)} className={inputClass} placeholder="https://…/terms" /></Field>
                <Field label="Privacy policy URL (if available)"><input value={privacyUrl} onChange={(event) => setPrivacyUrl(event.target.value)} className={inputClass} placeholder="https://…/privacy" /></Field>
              </div>
              <button disabled={busy} className={`${buttonClass} bg-blue-600 text-white hover:bg-blue-500`}><Plus size={15} /> Register pending source</button>
            </form>
          </Card>

          <Card>
            <h2 className="text-lg font-bold text-white">2. Owner source review</h2>
            <p className="mt-1 mb-4 text-sm text-slate-400">Only an owner can approve a source. Record concrete evidence; robots.txt is a crawl preference, not permission.</p>
            {!isOwner && <p className="mb-3 rounded-xl bg-white/5 p-3 text-xs text-slate-300">Owner access is required to approve, pause or reject a source.</p>}
            {sources.filter((source) => source.status === "pending" || source.status === "paused").length === 0 ? (
              <p className="rounded-xl border border-dashed border-white/10 p-4 text-sm text-slate-500">No pending source proposals. Add sources one at a time after identifying them.</p>
            ) : (
              <>
                <Field label="Pending / paused source">
                  <select value={reviewSourceId} onChange={(event) => setReviewSourceId(event.target.value)} className={inputClass}>
                    {sources.filter((source) => source.status === "pending" || source.status === "paused").map((source) => <option key={source.id} value={source.id}>{source.label} — {source.hostname} ({source.status})</option>)}
                  </select>
                </Field>
                {selectedReviewSource && <SourceLinks source={selectedReviewSource} />}
                {isOwner && selectedReviewSource && (
                  <form onSubmit={(event) => void approveSource(event)} className="mt-4 space-y-3">
                    <Field label="Evidence that intended use is permitted"><textarea required minLength={10} maxLength={4000} rows={2} value={permissionEvidence} onChange={(event) => setPermissionEvidence(event.target.value)} className={inputClass} placeholder="Cite the relevant term/clause or written permission and explain the limited use." /></Field>
                    <Field label="Terms review notes"><textarea required minLength={10} maxLength={4000} rows={2} value={termsEvidence} onChange={(event) => setTermsEvidence(event.target.value)} className={inputClass} placeholder="Document what was reviewed, date/version and applicable restrictions." /></Field>
                    <Field label="Privacy / policy review notes"><textarea required minLength={10} maxLength={4000} rows={2} value={policyEvidence} onChange={(event) => setPolicyEvidence(event.target.value)} className={inputClass} placeholder="Document applicable privacy/data-use policy review and any limits." /></Field>
                    <Field label="Owner approval note"><input required minLength={5} maxLength={1000} value={approvalNote} onChange={(event) => setApprovalNote(event.target.value)} className={inputClass} placeholder="Limited internal page review only" /></Field>
                    <div className="space-y-2 text-xs text-slate-300">
                      <Confirm checked={confirmPermission} onChange={setConfirmPermission}>I verified the intended PEGTech use is permitted by the source or by written permission.</Confirm>
                      <Confirm checked={confirmTerms} onChange={setConfirmTerms}>I reviewed the current terms and recorded relevant limits.</Confirm>
                      <Confirm checked={confirmPolicy} onChange={setConfirmPolicy}>I reviewed the privacy/policy requirements and recorded the applicable handling limits.</Confirm>
                    </div>
                    <div className="flex flex-wrap gap-2 pt-1">
                      <button disabled={busy || !confirmPermission || !confirmTerms || !confirmPolicy} className={`${buttonClass} bg-emerald-600 text-white hover:bg-emerald-500`}><CheckCircle2 size={15} /> Approve source</button>
                      <button type="button" disabled={busy} onClick={() => void rejectSource(selectedReviewSource)} className={`${buttonClass} border border-red-400/20 bg-red-500/10 text-red-200 hover:bg-red-500/20`}>Reject</button>
                    </div>
                  </form>
                )}
              </>
            )}
          </Card>
        </div>

        <Card>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold text-white">Tracked public hosts</h2>
              <p className="mt-1 text-sm text-slate-400">Approved records power strict mode; auto-discovered or pending records can be used in Flexible mode unless explicitly paused or rejected.</p>
            </div>
            <Badge variant="default">{sources.length} source{sources.length === 1 ? "" : "s"}</Badge>
          </div>
          {sources.length === 0 ? <Empty>No hosts have been discovered by Flexible search or added to the optional catalog yet.</Empty> : (
            <div className="mt-4 space-y-3">
              {sources.map((source) => (
                <div key={source.id} className="rounded-2xl border border-white/10 bg-slate-950/30 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="font-semibold text-white">{source.label}</h3>
                        <Badge variant={sourceStatusClass(source.status)}>{source.status}</Badge>
                        <Badge variant="default">{source.source_type === "official_business_website" ? "Official business website" : "Public business directory"}</Badge>
                      </div>
                      <a className="mt-1 inline-flex items-center gap-1 text-sm text-blue-300 hover:text-blue-200" href={source.origin_url} target="_blank" rel="noreferrer">{source.origin_url}<ExternalLink size={12} /></a>
                      <p className="mt-2 text-xs text-slate-400">Robots: {source.robots_status || "not checked"}{source.robots_checked_at ? ` · ${dateLabel(source.robots_checked_at)}` : ""}{source.robots_crawl_delay_seconds ? ` · delay ${source.robots_crawl_delay_seconds}s` : ""}</p>
                      {source.approval_note && <p className="mt-1 text-xs text-slate-400">Latest approval note: {source.approval_note}</p>}
                      {source.decision_note && <p className="mt-1 text-xs text-slate-400">Latest status decision: {source.decision_note} · {dateLabel(source.last_decided_at)}</p>}
                    </div>
                    {isOwner && source.status === "approved" && (
                      <button disabled={busy} onClick={() => void pauseSource(source)} className={`${buttonClass} border border-amber-300/20 bg-amber-500/10 text-amber-100 hover:bg-amber-500/20`}>Pause source</button>
                    )}
                  </div>
                  <SourceLinks source={source} />
                  {source.review_history?.length > 0 && (
                    <details className="mt-3 text-xs text-slate-400">
                      <summary className="cursor-pointer text-blue-300">Source decision history ({source.review_history.length})</summary>
                      <div className="mt-2 space-y-2">
                        {source.review_history.map((review) => <div key={review.id} className="rounded-lg border border-white/10 p-2">
                          <p className="font-medium text-slate-200">{review.decision} · {dateLabel(review.reviewed_at)} · owner #{review.reviewed_by_id ?? "—"}</p>
                          <p className="mt-1">{review.decision_note}</p>
                          {review.permission_basis_evidence && <p className="mt-1">Permission: {review.permission_basis_evidence}</p>}
                          {review.terms_review_evidence && <p className="mt-1">Terms: {review.terms_review_evidence}</p>}
                          {review.policy_review_evidence && <p className="mt-1">Privacy/policy: {review.policy_review_evidence}</p>}
                        </div>)}
                      </div>
                    </details>
                  )}
                  {source.status === "approved" && <p className="mt-2 text-xs text-emerald-200">Approved for the recorded limited use on {dateLabel(source.approved_at)}.</p>}
                </div>
              ))}
            </div>
          )}
          {isOwner && sources.some((source) => source.status === "approved") && (
            <div className="mt-4 flex flex-wrap items-end gap-3 border-t border-white/10 pt-4">
              <div className="min-w-[240px] flex-1"><Field label="Owner pause note (optional)"><input value={sourceDecisionNote} onChange={(event) => setSourceDecisionNote(event.target.value)} className={inputClass} placeholder="Pause for a fresh terms/policy review" /></Field></div>
              <span className="text-xs text-slate-500">The pause control preserves existing approval evidence but prevents new runs.</span>
            </div>
          )}
        </Card>

        <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
          <Card>
            <h2 className="text-lg font-bold text-white">3. Inspect explicitly selected pages</h2>
            <p className="mt-1 mb-4 text-sm text-slate-400">This legacy fetcher is separate from AI web search and only reads exact HTTPS URLs submitted by staff; it has no directory API, recursive link following, email enrichment or guessed contact data. At most {status?.max_pages_per_run ?? 5} pages per run; only HTML up to {Math.round((status?.max_html_bytes ?? 1_000_000) / 1000)} KB per page.</p>
            <form onSubmit={(event) => void discover(event)} className="space-y-3">
              <Field label="Owner-approved source">
                <select value={crawlSourceId} onChange={(event) => setCrawlSourceId(event.target.value)} className={inputClass} disabled={!approvedSources.length}>
                  {approvedSources.length === 0 ? <option value="">No approved source</option> : approvedSources.map((source) => <option key={source.id} value={source.id}>{source.label} — {source.hostname}</option>)}
                </select>
              </Field>
              <Field label="Campaign segment / ICP (for the discovery run)">
                <select value={runSegmentId} onChange={(event) => setRunSegmentId(event.target.value)} className={inputClass}>
                  <option value="">Unassigned</option>
                  {segmentOptions.filter((segment) => segment.status === "active").map((segment) => <option key={segment.id} value={segment.id}>{segment.name} · Priority {segment.priority_rank}</option>)}
                </select>
              </Field>
              <Field label="Exact HTTPS page URLs — one per line">
                <textarea rows={4} value={pageUrls} onChange={(event) => setPageUrls(event.target.value)} className={inputClass} placeholder="https://approved-domain.example/directory/business/contact" />
              </Field>
              <Confirm checked={confirmSourceReview} onChange={setConfirmSourceReview}>I selected only pages covered by the owner's recorded source approval and terms review.</Confirm>
              <div className="flex flex-wrap items-center gap-3">
                <button disabled={busy || !status?.crawl_enabled || !approvedSources.length || !pageUrls.trim() || !confirmSourceReview} className={`${buttonClass} bg-blue-600 text-white hover:bg-blue-500`}><Search size={15} /> Inspect selected pages</button>
                <span className="text-xs text-slate-500">Checks robots.txt first. Redirects, other hosts and private IPs are blocked.</span>
              </div>
            </form>
          </Card>
          <Card>
            <h2 className="text-lg font-bold text-white">Discovery run history</h2>
            <p className="mt-1 mb-4 text-sm text-slate-400">Accepted runs are queued and fetched by a background worker, not in the request path. Runs retain URLs, response status, page title and a content hash; raw page HTML is not stored.</p>
            {runs.length === 0 ? <Empty>No discovery runs yet.</Empty> : (
              <div className="space-y-3">
                {runs.slice(0, 8).map((run) => (
                  <div key={run.id} className="rounded-xl border border-white/10 bg-slate-950/30 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium text-white">{run.source_label || `Source ${run.source_id}`}</span>
                      <Badge variant={run.status === "complete" ? "success" : run.status === "queued" || run.status === "running" || run.status.includes("blocked") ? "warning" : "default"}>{run.status}</Badge>
                    </div>
                    <p className="mt-1 text-xs text-slate-400">{dateLabel(run.created_at)} · {run.segment_id ? (segmentOptions.find((segment) => segment.id === run.segment_id)?.name || "Segment assigned") : "Unassigned"} · {run.pages_fetched}/{run.pages_requested} pages · {run.companies_staged ?? 0} new businesses · {run.prospects_staged} named contacts · {run.duplicates_skipped || 0} CRM duplicates skipped · {run.suppressed_skipped} suppressed</p>
                    {run.error && <p className="mt-1 text-xs text-amber-200">{run.error}</p>}
                    <ul className="mt-2 space-y-1 break-all text-xs text-slate-500">{run.page_urls.map((url) => <li key={url}>{url}</li>)}</ul>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
          </div>
        </details>

        <Card>
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <h2 className="text-lg font-bold text-white">Decision-maker review</h2>
              <p className="mt-1 text-sm text-slate-400">People are separate from company records. A business/work email or phone stays only when its exact cited public page explicitly publishes it. Ready-for-manual-follow-up is not verification.</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <div className="relative"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" /><input value={prospectQuery} onChange={(event) => setProspectQuery(event.target.value)} className={`${inputClass} min-w-[210px] pl-9`} placeholder="Search people or companies" /></div>
              <select value={prospectFilter} onChange={(event) => setProspectFilter(event.target.value)} className={`${inputClass} w-auto`}>
                <option value="all">All review states</option><option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option>
              </select>
            </div>
          </div>
          {filteredProspects.length === 0 ? <Empty>No matching decision-makers in the current first 100 records.</Empty> : (
            <div className="mt-4 overflow-x-auto rounded-xl border border-white/10">
              <table className="min-w-[980px] w-full border-collapse text-left text-sm">
                <thead className="bg-white/[0.04] text-xs uppercase tracking-wide text-slate-400">
                  <tr><th className="px-3 py-3">Name</th><th className="px-3 py-3">Job title</th><th className="px-3 py-3">Company / domain</th><th className="px-3 py-3">Geography</th><th className="px-3 py-3">Review</th><th className="px-3 py-3">Source evidence</th><th className="px-3 py-3">Action</th></tr>
                </thead>
                {filteredProspects.map((item) => (
                  <tbody key={item.id} className="border-t border-white/10">
                    <tr className="align-top text-slate-300">
                      <td className="px-3 py-3"><p className="font-medium text-white">{item.full_name || "Name not published"}</p>{item.email && <a href={`mailto:${item.email}`} className="mt-1 block break-all text-xs text-blue-300">{item.email}</a>}{item.phone && <a href={`tel:${item.phone}`} className="mt-1 block break-all text-xs text-blue-300">{item.phone}</a>}{item.auto_staged && <p className="mt-1 text-[10px] text-slate-500">{item.source_type === "official_business_website" ? "Official business website" : "Public business directory"}</p>}</td>
                      <td className="px-3 py-3">{item.job_title || "—"}</td>
                      <td className="px-3 py-3"><p>{item.company_name || "Company not linked"}</p><p className="mt-1 text-xs text-slate-500">{item.company_domain || "Domain not listed"}</p></td>
                      <td className="px-3 py-3">{[item.company_city, item.company_country_code].filter(Boolean).join(", ") || "—"}</td>
                      <td className="px-3 py-3"><Badge variant={item.review_status === "approved" ? "success" : item.review_status === "pending" ? "warning" : "default"}>{item.review_status}</Badge>{item.auto_staged && item.follow_up_status === "ready_for_manual_follow_up" && <div className="mt-1"><Badge variant="accent">Ready for manual follow-up</Badge><p className="mt-1 max-w-[180px] text-[10px] text-slate-500">Not human-verified; check citation before contact.</p></div>}{item.opted_out && <div className="mt-1"><Badge variant="warning">opted out</Badge></div>}<p className="mt-1 text-[11px] text-slate-500">Fit: {item.fit_status}{item.fit_score != null ? ` · ${item.fit_score}/100 suggestion` : ""}</p></td>
                      <td className="px-3 py-3"><div className="space-y-1">{(item.source_urls || []).slice(0, 3).map((url) => <a key={url} href={url} target="_blank" rel="noreferrer" className="block max-w-[180px] truncate text-xs text-blue-300">Open source ↗</a>)}{item.email_source_url && <p className="text-[10px] text-slate-500">Email citation present</p>}{item.phone_source_url && <p className="text-[10px] text-slate-500">Work-phone citation present</p>}</div></td>
                      <td className="px-3 py-3"><div className="flex gap-2"><button onClick={() => setActivityProspectId(activityProspectId === item.id ? null : item.id)} className={`${buttonClass} border border-white/10 bg-white/5 px-3 py-1.5 text-xs text-slate-200 hover:bg-white/10`}>Follow-up</button><button onClick={() => openReview(item)} className={`${buttonClass} border border-white/10 bg-white/5 px-3 py-1.5 text-xs text-slate-200 hover:bg-white/10`}>Review</button></div></td>
                    </tr>
                    {editingProspectId === item.id && prospectDraft && (
                      <tr><td colSpan={7} className="px-3 pb-4">
                        <form onSubmit={(event) => void saveProspectReview(event)} className="grid gap-3 border-t border-white/10 pt-4 sm:grid-cols-2 xl:grid-cols-3">
                          <Field label="Full name"><input value={prospectDraft.full_name} onChange={(event) => setProspectDraft({ ...prospectDraft, full_name: event.target.value })} className={inputClass} /></Field>
                          <Field label="Job title"><input value={prospectDraft.job_title} onChange={(event) => setProspectDraft({ ...prospectDraft, job_title: event.target.value })} className={inputClass} /></Field>
                          <Field label="Published business email only"><input type="email" value={prospectDraft.email} onChange={(event) => setProspectDraft({ ...prospectDraft, email: event.target.value })} className={inputClass} /></Field>
                          <Field label="Exact email publication URL"><input type="url" value={prospectDraft.email_source_url} onChange={(event) => setProspectDraft({ ...prospectDraft, email_source_url: event.target.value })} className={inputClass} placeholder="Must be included in source links" /></Field>
                          <Field label="Published work phone only"><input type="tel" maxLength={40} value={prospectDraft.phone} onChange={(event) => setProspectDraft({ ...prospectDraft, phone: event.target.value })} className={inputClass} /></Field>
                          <Field label="Exact work-phone publication URL"><input type="url" value={prospectDraft.phone_source_url} onChange={(event) => setProspectDraft({ ...prospectDraft, phone_source_url: event.target.value })} className={inputClass} placeholder="Must be included in source links" /></Field>
                          <Field label="Company name"><input readOnly={Boolean(item.company_id)} value={prospectDraft.company_name} onChange={(event) => setProspectDraft({ ...prospectDraft, company_name: event.target.value })} className={`${inputClass} ${item.company_id ? "opacity-70" : ""}`} /></Field>
                          <Field label="Company domain"><input readOnly={Boolean(item.company_id)} value={prospectDraft.company_domain} onChange={(event) => setProspectDraft({ ...prospectDraft, company_domain: event.target.value })} className={`${inputClass} ${item.company_id ? "opacity-70" : ""}`} placeholder="example.com" /></Field>
                          <Field label="Profile URL (HTTPS)"><input value={prospectDraft.profile_url} onChange={(event) => setProspectDraft({ ...prospectDraft, profile_url: event.target.value })} className={inputClass} placeholder="https://…" /></Field>
                          <Field label="Person review"><select value={prospectDraft.review_status} onChange={(event) => setProspectDraft({ ...prospectDraft, review_status: event.target.value as ProspectDraft["review_status"] })} className={inputClass}><option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option></select></Field>
                          <Field label="Fit review"><select value={prospectDraft.fit_status} onChange={(event) => setProspectDraft({ ...prospectDraft, fit_status: event.target.value as ProspectDraft["fit_status"] })} className={inputClass}><option value="pending">Pending</option><option value="fit">Fit</option><option value="not_fit">Not fit</option></select></Field>
                          <Field label="Fit score (0–100)"><input inputMode="numeric" value={prospectDraft.fit_score} onChange={(event) => setProspectDraft({ ...prospectDraft, fit_score: event.target.value })} className={inputClass} /></Field>
                          <Field label="Review note"><input required={prospectDraft.review_status !== "pending" || prospectDraft.opted_out} value={prospectDraft.review_note} onChange={(event) => setProspectDraft({ ...prospectDraft, review_note: event.target.value })} className={inputClass} placeholder="Human verification rationale" /></Field>
                          <div className="sm:col-span-2 xl:col-span-3"><Field label="Source URLs · one per line"><textarea required rows={2} value={prospectDraft.source_urls} onChange={(event) => setProspectDraft({ ...prospectDraft, source_urls: event.target.value })} className={`${inputClass} font-mono text-xs`} /></Field></div>
                          <div className="sm:col-span-2 xl:col-span-3"><Field label="Source evidence summary"><textarea rows={2} value={prospectDraft.source_evidence} onChange={(event) => setProspectDraft({ ...prospectDraft, source_evidence: event.target.value })} className={inputClass} /></Field></div>
                          <div className="sm:col-span-2 xl:col-span-3"><Field label="Fit rationale"><textarea rows={2} value={prospectDraft.fit_notes} onChange={(event) => setProspectDraft({ ...prospectDraft, fit_notes: event.target.value })} className={inputClass} /></Field></div>
                          {prospectDraft.email && <div className="sm:col-span-2 xl:col-span-3"><Confirm checked={prospectDraft.email_publication_confirmed} onChange={(checked) => setProspectDraft({ ...prospectDraft, email_publication_confirmed: checked })}>I verified that the cited reviewed source page explicitly publishes this business/work email. No inferred or enriched email.</Confirm></div>}
                          {prospectDraft.phone && <div className="sm:col-span-2 xl:col-span-3"><Confirm checked={prospectDraft.phone_publication_confirmed} onChange={(checked) => setProspectDraft({ ...prospectDraft, phone_publication_confirmed: checked })}>I verified that the cited reviewed source page explicitly publishes this business/work phone. No inferred or enriched number.</Confirm></div>}
                          <div className="sm:col-span-2 xl:col-span-3"><Confirm checked={prospectDraft.opted_out} disabled={item.opted_out} onChange={(checked) => setProspectDraft({ ...prospectDraft, opted_out: checked })}>Mark this person as opted out. Recorded business/work contact details are added to the local suppression ledger.</Confirm></div>
                          <div className="sm:col-span-2 xl:col-span-3 flex gap-2"><button disabled={busy} className={`${buttonClass} bg-emerald-600 text-white hover:bg-emerald-500`}><CheckCircle2 size={15} /> Save review</button><button type="button" onClick={() => { setEditingProspectId(null); setProspectDraft(null); }} className={`${buttonClass} border border-white/10 text-slate-300`}>Cancel</button></div>
                        </form>
                      </td></tr>
                    )}
                  </tbody>
                ))}
              </table>
            </div>
          )}
        </Card>

        {selectedActivityProspect && <ProspectingActivityPanel entityType="person" entityId={selectedActivityProspect.id} entityLabel={[selectedActivityProspect.full_name, selectedActivityProspect.company_name].filter(Boolean).join(" · ") || `Person #${selectedActivityProspect.id}`} optedOut={selectedActivityProspect.opted_out} canGenerateDraft={selectedActivityProspect.review_status === "approved" && selectedActivityProspect.fit_status === "fit" && selectedActivityProspect.company_review_status === "approved" && selectedActivityProspect.company_fit_status === "fit" && Boolean(selectedActivityProspect.company_recommended_offer && selectedActivityProspect.email && selectedActivityProspect.email_source_url)} onUpdated={() => void load()} onClose={() => setActivityProspectId(null)} />}

        <div className="grid gap-6 xl:grid-cols-2">
          <Card>
            <h2 className="text-lg font-bold text-white">5. Local do-not-contact ledger</h2>
            <p className="mt-1 mb-4 text-sm text-slate-400">Suppressions are kept only in PEGTech's database and applied before future staging. Nothing is synced to a provider.</p>
            <form onSubmit={(event) => void createSuppression(event)} className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="Email (or leave blank)"><input type="email" value={suppressionEmail} onChange={(event) => setSuppressionEmail(event.target.value)} className={inputClass} placeholder="person@company.com" /></Field>
                <Field label="Company domain (or leave blank)"><input value={suppressionDomain} onChange={(event) => setSuppressionDomain(event.target.value)} className={inputClass} placeholder="company.com" /></Field>
                <Field label="Phone number (or leave blank)"><input type="tel" maxLength={40} value={suppressionPhone} onChange={(event) => setSuppressionPhone(event.target.value)} className={inputClass} placeholder="Published work number" /></Field>
              </div>
              <Field label="Reason"><input required maxLength={120} value={suppressionReason} onChange={(event) => setSuppressionReason(event.target.value)} className={inputClass} placeholder="Contact opted out" /></Field>
              <Field label="Evidence"><textarea required minLength={3} maxLength={2000} rows={2} value={suppressionEvidence} onChange={(event) => setSuppressionEvidence(event.target.value)} className={inputClass} placeholder="Record the request or source of the suppression." /></Field>
              <button disabled={busy} className={`${buttonClass} border border-red-400/20 bg-red-500/10 text-red-100 hover:bg-red-500/20`}><Ban size={15} /> Record suppression</button>
            </form>
          </Card>
          <Card>
            <h2 className="text-lg font-bold text-white">Suppression records</h2>
            {suppressions.length === 0 ? <Empty>No suppression records yet.</Empty> : (
              <div className="mt-4 max-h-[420px] space-y-2 overflow-auto">
                {suppressions.map((row) => (
                  <div key={row.id} className="rounded-xl border border-white/10 bg-slate-950/30 p-3">
                    <div className="flex items-center justify-between gap-2"><span className="break-all text-sm font-medium text-white">{row.email || row.company_domain || row.phone}</span><Badge variant="warning">suppressed</Badge></div>
                    <p className="mt-1 text-xs text-slate-400">{row.reason} · {dateLabel(row.created_at)}</p>
                    <p className="mt-1 text-xs text-slate-500">{row.evidence}</p>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        <div className="pb-8 text-center text-xs text-slate-500">
          Staff workspace only · Company-level web search is opt-in · No profile scraping or contact enrichment · No automated email, campaign, WhatsApp or Calendar action.
        </div>
      </Container>
    </div>
  );
}

function Metric({ label, value, icon, good = false }: { label: string; value: string; icon: ReactNode; good?: boolean }) {
  return (
    <Card padding="sm">
      <div className="flex items-center justify-between gap-2 text-slate-400">{icon}<span className="text-xs">{label}</span></div>
      <p className={`mt-3 text-lg font-semibold ${good ? "text-emerald-200" : "text-white"}`}>{value}</p>
    </Card>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="block"><span className={labelClass}>{label}</span>{children}</label>;
}

function Confirm({ checked, onChange, children, disabled = false }: { checked: boolean; onChange: (checked: boolean) => void; children: ReactNode; disabled?: boolean }) {
  return (
    <label className={`flex items-start gap-2 ${disabled ? "cursor-not-allowed opacity-60" : "cursor-pointer"}`}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(event) => onChange(event.target.checked)} className="mt-0.5 accent-blue-500" />
      <span>{children}</span>
    </label>
  );
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="mt-4 rounded-xl border border-dashed border-white/10 p-4 text-sm text-slate-500">{children}</p>;
}

function SourceLinks({ source }: { source: Source }) {
  return (
    <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs">
      {source.terms_url ? <a href={source.terms_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-blue-300">Terms<ExternalLink size={11} /></a> : <span className="text-slate-500">No terms URL recorded</span>}
      {source.privacy_policy_url ? <a href={source.privacy_policy_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-blue-300">Privacy policy<ExternalLink size={11} /></a> : <span className="text-slate-500">No privacy-policy URL recorded</span>}
      {(source.permission_basis_evidence || source.terms_review_evidence || source.policy_review_evidence) && (
        <details className="basis-full pt-2 text-slate-400">
          <summary className="cursor-pointer text-blue-300">View recorded permission and policy evidence</summary>
          <div className="mt-2 space-y-2 whitespace-pre-wrap">
            {source.permission_basis_evidence && <p><strong className="text-slate-300">Permission basis:</strong> {source.permission_basis_evidence}</p>}
            {source.terms_review_evidence && <p><strong className="text-slate-300">Terms review:</strong> {source.terms_review_evidence}</p>}
            {source.policy_review_evidence && <p><strong className="text-slate-300">Privacy/policy review:</strong> {source.policy_review_evidence}</p>}
          </div>
        </details>
      )}
    </div>
  );
}
