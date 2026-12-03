/** Staff inbox for website enquiries and career applications. */
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTitle } from "../../lib/useTitle";
import { useAuth } from "../../lib/AuthContext";
import { api } from "../../lib/api";
import { type BusinessTimeSettings, labelForTimeZone } from "../../lib/businessTime";
import { useToast } from "../../lib/Toast";
import { Card } from "../../components/Card";
import { Container } from "../../components/Section";
import { Button } from "../../components/Button";
import { GlowBackground } from "../../components/GlowBackground";
import { ArrowLeft, BriefcaseBusiness, Inbox, RefreshCw } from "lucide-react";

type Enquiry = {
  id: number;
  name: string;
  email: string;
  phone: string | null;
  company: string | null;
  service: string | null;
  message: string;
  status: "new" | "contacted" | "resolved";
  assignee_id: number | null;
  first_response_at: string | null;
  first_response_by_id: number | null;
  created_at: string;
};

type Application = {
  id: number;
  role_id: number;
  name: string;
  email: string;
  phone: string;
  experience: string;
  status: "new" | "interviewing" | "hired" | "rejected";
  reviewer_id: number | null;
  first_response_at: string | null;
  first_response_by_id: number | null;
  flags: string;
  created_at: string;
};

type Role = { id: number; role: string };
type Staff = { id: number; name: string | null; email: string };
type Tab = "enquiries" | "applications";

function parseBackendTimestamp(value: string) {
  // API timestamps are UTC-naive; add Z so browsers in other zones do not
  // silently reinterpret them as local wall-clock times.
  return new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : `${value}Z`);
}

function formatTimestamp(value: string, businessTime: BusinessTimeSettings | null) {
  const date = parseBackendTimestamp(value);
  if (Number.isNaN(date.getTime())) return value;
  const options: Intl.DateTimeFormatOptions = {
    dateStyle: "medium",
    timeStyle: "short",
  };
  if (businessTime) options.timeZone = businessTime.timezone;
  const label = businessTime?.timezone_label || "local time";
  return `${date.toLocaleString("en-NG", options)} · ${label}`;
}

function submittedAt(value: string, businessTime: BusinessTimeSettings | null) {
  return formatTimestamp(value, businessTime);
}

function responseDuration(startValue: string, endValue: string) {
  const start = parseBackendTimestamp(startValue);
  const end = parseBackendTimestamp(endValue);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return "time unavailable";
  const totalMinutes = Math.max(0, Math.floor((end.getTime() - start.getTime()) / 60_000));
  if (totalMinutes < 1) return "under 1 min";
  if (totalMinutes < 60) return `${totalMinutes} min`;
  const totalHours = Math.floor(totalMinutes / 60);
  if (totalHours < 24) {
    const minutes = totalMinutes % 60;
    return minutes ? `${totalHours} hr ${minutes} min` : `${totalHours} hr`;
  }
  const days = Math.floor(totalHours / 24);
  const hours = totalHours % 24;
  return hours ? `${days} d ${hours} hr` : `${days} d`;
}

function staffDisplayName(members: Staff[], id: number | null) {
  if (id === null) return "";
  const member = members.find((staffMember) => staffMember.id === id);
  return member ? member.name || member.email : `staff member #${id}`;
}

export function IntakeAdmin() {
  useTitle("Intake Inbox — PEGTech Admin");
  const { show } = useToast();
  const { user, initializing } = useAuth();
  const navigate = useNavigate();
  const [tab, setTab] = useState<Tab>("enquiries");
  const [enquiries, setEnquiries] = useState<Enquiry[]>([]);
  const [applications, setApplications] = useState<Application[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [staff, setStaff] = useState<Staff[]>([]);
  const [businessTime, setBusinessTime] = useState<BusinessTimeSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saving, setSaving] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [enquiriesRes, applicationsRes, rolesRes, staffRes] = await Promise.all([
        api.get("/api/enquiries"),
        api.get("/api/careers/applications"),
        api.get("/api/careers/roles"),
        api.get("/api/admin/staff"),
      ]);
      const failed = [enquiriesRes, applicationsRes, rolesRes, staffRes].find((res) => !res.ok);
      if (failed) {
        const data = await failed.json().catch(() => ({}));
        throw new Error(data.detail || `Couldn't load intake records (${failed.status}).`);
      }
      const [enquiriesData, applicationsData, rolesData, staffData] = await Promise.all([
        enquiriesRes.json(), applicationsRes.json(), rolesRes.json(), staffRes.json(),
      ]);
      setEnquiries(enquiriesData);
      setApplications(applicationsData);
      setRoles(rolesData);
      setStaff(staffData);
    } catch (error) {
      const message = error instanceof Error ? error.message : "Couldn't load intake records.";
      setLoadError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (initializing) return;
    if (!user || user.typ !== "staff") {
      navigate("/signin", { replace: true });
      return;
    }
    void load();
  }, [load, initializing, user, navigate]);

  useEffect(() => {
    let cancelled = false;
    api.get("/api/public/bookings/settings")
      .then(async (res) => {
        const data = await res.json().catch(() => null);
        if (!res.ok || !data || typeof data.timezone !== "string") return;
        const settings: BusinessTimeSettings = {
          timezone: data.timezone,
          timezone_label: typeof data.timezone_label === "string"
            ? data.timezone_label
            : labelForTimeZone(data.timezone),
          today: typeof data.today === "string" ? data.today : "",
        };
        if (!cancelled) setBusinessTime(settings);
      })
      .catch(() => {
        // Display times in the administrator's local timezone if settings cannot be loaded.
      });
    return () => { cancelled = true; };
  }, []);

  const roleNames = useMemo(() => new Map(roles.map((role) => [role.id, role.role])), [roles]);
  const newEnquiries = enquiries.filter((item) => item.status === "new").length;
  const unassignedEnquiries = enquiries.filter((item) => !item.assignee_id).length;
  const unassignedApplications = applications.filter((item) => !item.reviewer_id).length;

  async function updateStatus(kind: Tab, id: number, status: string) {
    const key = `${kind}:${id}`;
    setSaving(key);
    try {
      const path = kind === "enquiries" ? `/api/enquiries/${id}` : `/api/careers/applications/${id}`;
      const res = await api.put(path, { status });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        show(data.detail || "Couldn't update this record.", "error");
        return;
      }
      show("Status updated.", "success");
      await load();
    } catch {
      show("Network error — status was not updated.", "error");
    } finally {
      setSaving(null);
    }
  }

  async function updateAssignment(kind: Tab, id: number, status: string, staffId: string) {
    const key = `${kind}:${id}`;
    setSaving(key);
    try {
      const path = kind === "enquiries" ? `/api/enquiries/${id}` : `/api/careers/applications/${id}`;
      const assignedId = staffId ? Number(staffId) : null;
      const payload = kind === "enquiries"
        ? { status, assignee_id: assignedId }
        : { status, reviewer_id: assignedId };
      const res = await api.put(path, payload);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        show(data.detail || "Couldn't update the assignment.", "error");
        return;
      }
      show(assignedId === null ? "Record unassigned." : "Record assigned.", "success");
      await load();
    } catch {
      show("Network error — assignment was not updated.", "error");
    } finally {
      setSaving(null);
    }
  }

  async function recordFirstResponse(kind: Tab, id: number) {
    const key = `${kind}:${id}`;
    setSaving(key);
    try {
      const path = kind === "enquiries"
        ? `/api/enquiries/${id}/first-response`
        : `/api/careers/applications/${id}/first-response`;
      const res = await api.post(path);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        show(data.detail || "Couldn't record the first-response time.", "error");
        return;
      }
      show("First-response time recorded.", "success");
      await load();
    } catch {
      show("Network error — first-response time was not recorded.", "error");
    } finally {
      setSaving(null);
    }
  }

  if (initializing || !user || user.typ !== "staff") {
    return <div className="min-h-[60vh]" role="status">Checking staff access…</div>;
  }

  return (
    <div className="relative min-h-screen overflow-hidden py-8 px-4">
      <GlowBackground />
      <Container className="relative">
        <div className="mb-6 flex items-center gap-3">
          <Link to="/admin" aria-label="Back to admin dashboard" className="text-gray-400 hover:text-white">
            <ArrowLeft size={20} />
          </Link>
          <div className="flex-1">
            <h1 className="text-2xl font-bold text-white"><span className="text-gradient">Intake Inbox</span></h1>
            <p className="text-sm text-gray-400">Enquiries and job applications. Record first response after contacting the person outside this inbox.</p>
          </div>
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw size={15} className={loading ? "animate-spin" : ""} /> Refresh
          </Button>
        </div>

        <div className="mb-6 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => setTab("enquiries")}
            aria-pressed={tab === "enquiries"}
            className={`rounded-xl border px-4 py-2 text-sm font-semibold transition-colors ${tab === "enquiries" ? "border-blue-400/50 bg-blue-500/10 text-blue-200" : "border-white/10 text-gray-400 hover:text-white"}`}
          >
            <Inbox size={15} className="mr-2 inline" /> Enquiries <span className="ml-1 text-xs">({enquiries.length}{newEnquiries ? ` · ${newEnquiries} new` : ""}{unassignedEnquiries ? ` · ${unassignedEnquiries} unassigned` : ""})</span>
          </button>
          <button
            type="button"
            onClick={() => setTab("applications")}
            aria-pressed={tab === "applications"}
            className={`rounded-xl border px-4 py-2 text-sm font-semibold transition-colors ${tab === "applications" ? "border-blue-400/50 bg-blue-500/10 text-blue-200" : "border-white/10 text-gray-400 hover:text-white"}`}
          >
            <BriefcaseBusiness size={15} className="mr-2 inline" /> Applications <span className="ml-1 text-xs">({applications.length}{unassignedApplications ? ` · ${unassignedApplications} unassigned` : ""})</span>
          </button>
        </div>

        {loadError && (
          <Card padding="md" className="mb-5 border-red-500/30" role="alert">
            <p className="mb-3 text-red-300">{loadError}</p>
            <Button variant="outline" size="sm" onClick={() => void load()}>Try again</Button>
          </Card>
        )}

        {loading && <Card padding="lg" className="text-center text-gray-400" role="status">Loading intake records…</Card>}

        {!loading && !loadError && tab === "enquiries" && enquiries.length === 0 && (
          <Card padding="lg" className="text-center text-gray-400">No website enquiries yet.</Card>
        )}
        {!loading && !loadError && tab === "enquiries" && enquiries.length > 0 && (
          <div className="space-y-4">
            {enquiries.map((item) => (
              <Card key={item.id} padding="md">
                <div className="flex flex-col gap-4 md:flex-row md:items-start">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <h2 className="font-semibold text-white">{item.name}</h2>
                      <span className="text-xs text-gray-500">{submittedAt(item.created_at, businessTime)}</span>
                    </div>
                    <p className="mt-1 text-sm text-gray-300">
                      <a className="text-blue-300 hover:underline" href={`mailto:${item.email}`}>{item.email}</a>
                      {item.phone && <span> · {item.phone}</span>}
                    </p>
                    <p className="mt-1 text-xs text-gray-500">
                      {[item.company, item.service].filter(Boolean).join(" · ") || "No company or service specified"}
                    </p>
                    <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-gray-300">{item.message}</p>
                    <div className="mt-3 flex flex-col items-start gap-2">
                      <p className="text-xs text-gray-400">
                        {item.first_response_at
                          ? `First response ${responseDuration(item.created_at, item.first_response_at)} after submission · ${formatTimestamp(item.first_response_at, businessTime)}${item.first_response_by_id !== null ? ` · recorded by ${staffDisplayName(staff, item.first_response_by_id)}` : ""}`
                          : `Awaiting first response · ${responseDuration(item.created_at, new Date().toISOString())}`}
                      </p>
                      {!item.first_response_at && (
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={saving === `enquiries:${item.id}`}
                          onClick={() => void recordFirstResponse("enquiries", item.id)}
                          title="Use after first contact has been made outside this inbox."
                        >
                          Record first response
                        </Button>
                      )}
                    </div>
                  </div>
                  <div className="shrink-0 grid w-full gap-3 md:w-48">
                    <label className="text-xs text-gray-400">
                      Status
                      <select
                        className="input-base mt-1 block w-full"
                        value={item.status}
                        disabled={saving === `enquiries:${item.id}`}
                        onChange={(event) => void updateStatus("enquiries", item.id, event.target.value)}
                      >
                        <option value="new">New</option>
                        <option value="contacted">Contacted</option>
                        <option value="resolved">Resolved</option>
                      </select>
                    </label>
                    <label className="text-xs text-gray-400">
                      Assigned to
                      <select
                        className="input-base mt-1 block w-full"
                        value={item.assignee_id ?? ""}
                        disabled={saving === `enquiries:${item.id}`}
                        onChange={(event) => void updateAssignment("enquiries", item.id, item.status, event.target.value)}
                      >
                        <option value="">Unassigned</option>
                        {staff.map((member) => (
                          <option key={member.id} value={member.id}>{member.name || member.email}</option>
                        ))}
                      </select>
                    </label>
                  </div>
                </div>
              </Card>
            ))}
          </div>
        )}

        {!loading && !loadError && tab === "applications" && applications.length === 0 && (
          <Card padding="lg" className="text-center text-gray-400">No career applications yet.</Card>
        )}
        {!loading && !loadError && tab === "applications" && applications.length > 0 && (
          <div className="space-y-4">
            {applications.map((item) => {
              let flags: string[] = [];
              try { flags = JSON.parse(item.flags || "[]"); } catch { /* ignore malformed legacy flags */ }
              return (
                <Card key={item.id} padding="md">
                  <div className="flex flex-col gap-4 md:flex-row md:items-start">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        <h2 className="font-semibold text-white">{item.name}</h2>
                        <span className="text-xs text-gray-500">{submittedAt(item.created_at, businessTime)}</span>
                      </div>
                      <p className="mt-1 text-sm text-gray-300">
                        <a className="text-blue-300 hover:underline" href={`mailto:${item.email}`}>{item.email}</a> · {item.phone}
                      </p>
                      <p className="mt-1 text-xs text-gray-400">Role: {roleNames.get(item.role_id) || `Role #${item.role_id}`}</p>
                      <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-gray-300">{item.experience}</p>
                      {flags.length > 0 && <p className="mt-3 text-xs text-amber-300">Internal review flags: {flags.join(", ")}</p>}
                      <div className="mt-3 flex flex-col items-start gap-2">
                        <p className="text-xs text-gray-400">
                          {item.first_response_at
                            ? `First response ${responseDuration(item.created_at, item.first_response_at)} after submission · ${formatTimestamp(item.first_response_at, businessTime)}${item.first_response_by_id !== null ? ` · recorded by ${staffDisplayName(staff, item.first_response_by_id)}` : ""}`
                            : `Awaiting first response · ${responseDuration(item.created_at, new Date().toISOString())}`}
                        </p>
                        {!item.first_response_at && (
                          <Button
                            variant="outline"
                            size="sm"
                            disabled={saving === `applications:${item.id}`}
                            onClick={() => void recordFirstResponse("applications", item.id)}
                            title="Use after first contact has been made outside this inbox."
                          >
                            Record first response
                          </Button>
                        )}
                      </div>
                    </div>
                    <div className="shrink-0 grid w-full gap-3 md:w-48">
                      <label className="text-xs text-gray-400">
                        Status
                        <select
                          className="input-base mt-1 block w-full"
                          value={item.status}
                          disabled={saving === `applications:${item.id}`}
                          onChange={(event) => void updateStatus("applications", item.id, event.target.value)}
                        >
                          <option value="new">New application</option>
                          <option value="interviewing">Interviewing</option>
                          <option value="hired">Hired</option>
                          <option value="rejected">Rejected</option>
                        </select>
                      </label>
                      <label className="text-xs text-gray-400">
                        Assigned to
                        <select
                          className="input-base mt-1 block w-full"
                          value={item.reviewer_id ?? ""}
                          disabled={saving === `applications:${item.id}`}
                          onChange={(event) => void updateAssignment("applications", item.id, item.status, event.target.value)}
                        >
                          <option value="">Unassigned</option>
                          {staff.map((member) => (
                            <option key={member.id} value={member.id}>{member.name || member.email}</option>
                          ))}
                        </select>
                      </label>
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </Container>
    </div>
  );
}
