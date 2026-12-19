/** Booking page — schedule a consultation with truthful, timezone-aware availability. */
import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { api } from "../lib/api";
import { trackConversionEvent } from "../lib/conversionAnalytics";
import { useToast } from "../lib/Toast";
import { Button } from "../components/Button";
import { Input, Select } from "../components/Input";
import { Card, CardHeader, CardTitle, CardDescription } from "../components/Card";
import { Container } from "../components/Section";
import { Badge } from "../components/Badge";
import { GlowBackground } from "../components/GlowBackground";
import {
  DEFAULT_BUSINESS_TIME_ZONE,
  type BusinessTimeSettings,
  labelForTimeZone,
} from "../lib/businessTime";
import { Calendar, CheckCircle2 } from "lucide-react";

const SERVICES = [
  "Web Development",
  "Mobile Apps",
  "AI Solutions",
  "Digital Marketing",
  "AI Video Production",
  "Brand & Design",
  "Tech Consulting",
];

type BookingRequestResult = {
  ref: string;
  timezone_hint: string;
  timezone_label: string;
  request_receipt_email_accepted: boolean;
  email: string;
  day: string;
  slot: string;
};

function formatRequestedDate(day: string) {
  return new Intl.DateTimeFormat("en-NG", {
    weekday: "long",
    year: "numeric",
    month: "long",
    day: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${day}T12:00:00Z`));
}

export function Book() {
  useTitle("Request a Call — PEGTech");
  const { show } = useToast();
  const [form, setForm] = useState({
    name: "",
    email: "",
    phone: "",
    service: "",
    day: "",
    slot: "",
    timezone_hint: DEFAULT_BUSINESS_TIME_ZONE,
  });
  const [submitting, setSubmitting] = useState(false);
  const [businessTime, setBusinessTime] = useState<BusinessTimeSettings | null>(null);
  const [settingsLoading, setSettingsLoading] = useState(true);
  const [settingsError, setSettingsError] = useState<string | null>(null);
  const [settingsRetry, setSettingsRetry] = useState(0);
  const [openSlots, setOpenSlots] = useState<string[]>([]);
  const [availabilityLoading, setAvailabilityLoading] = useState(false);
  const [availabilityError, setAvailabilityError] = useState<string | null>(null);
  const [availabilityRetry, setAvailabilityRetry] = useState(0);
  const [bookingResult, setBookingResult] = useState<BookingRequestResult | null>(null);

  function update<K extends keyof typeof form>(key: K, value: string) {
    setForm((prev) => ({ ...prev, [key]: value, ...(key === "day" ? { slot: "" } : {}) }));
  }

  useEffect(() => {
    let cancelled = false;
    setSettingsLoading(true);
    setSettingsError(null);
    api.get("/api/public/bookings/settings")
      .then(async (res) => {
        const data = await res.json().catch(() => null);
        if (!res.ok || !data || typeof data.timezone !== "string" || typeof data.today !== "string") {
          throw new Error(data?.detail || "Couldn't load the booking timezone.");
        }
        const settings: BusinessTimeSettings = {
          timezone: data.timezone,
          timezone_label: typeof data.timezone_label === "string"
            ? data.timezone_label
            : labelForTimeZone(data.timezone),
          today: data.today,
        };
        if (!cancelled) {
          setBusinessTime(settings);
          setForm((prev) => ({ ...prev, timezone_hint: settings.timezone }));
        }
      })
      .catch((error) => {
        if (!cancelled) {
          setBusinessTime(null);
          setSettingsError(error instanceof Error ? error.message : "Couldn't load the booking timezone.");
        }
      })
      .finally(() => {
        if (!cancelled) setSettingsLoading(false);
      });
    return () => { cancelled = true; };
  }, [settingsRetry]);

  useEffect(() => {
    if (!form.day || !businessTime) {
      setOpenSlots([]);
      setAvailabilityError(null);
      setAvailabilityLoading(false);
      return;
    }

    let cancelled = false;
    setOpenSlots([]);
    setAvailabilityError(null);
    setAvailabilityLoading(true);
    api
      .get(`/api/public/bookings/availability?day=${encodeURIComponent(form.day)}`)
      .then(async (res) => {
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || "Couldn't check availability.");
        if (!Array.isArray(data?.[form.day])) throw new Error("Availability response was invalid.");
        if (!cancelled) setOpenSlots(data[form.day]);
      })
      .catch((error) => {
        if (!cancelled) {
          setAvailabilityError(error instanceof Error ? error.message : "Couldn't check availability.");
        }
      })
      .finally(() => {
        if (!cancelled) setAvailabilityLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [form.day, availabilityRetry, businessTime]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!businessTime || settingsError) {
      show("Booking settings are unavailable. Please retry before requesting a time.", "error");
      return;
    }
    if (availabilityLoading || availabilityError || !openSlots.includes(form.slot)) {
      show("Please choose a time from the currently available list.", "error");
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.post("/api/public/bookings", form);
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        trackConversionEvent("booking_success");
        setBookingResult({
          ref: data.ref,
          timezone_hint: data.timezone_hint || businessTime.timezone,
          timezone_label: businessTime.timezone_label,
          request_receipt_email_accepted: data.request_receipt_email_accepted === true,
          email: form.email,
          day: form.day,
          slot: form.slot,
        });
      } else if (res.status === 409) {
        update("slot", "");
        setAvailabilityRetry((count) => count + 1);
        show(data.detail || "That slot was just taken. Availability is being refreshed.", "error");
      } else {
        show(data.detail || "Failed to book. Please try again.", "error");
      }
    } catch {
      show("Failed to book. Please try again.", "error");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="relative overflow-hidden py-16">
      <GlowBackground />
      <Container className="relative">
        {bookingResult ? (
          <section className="max-w-2xl mx-auto" aria-labelledby="booking-request-title" role="status" aria-live="polite">
            <Card padding="lg" className="text-center">
              <CheckCircle2 size={42} className="mx-auto text-emerald-400" aria-hidden="true" />
              <Badge variant="accent" className="mt-4 inline-block">Request received</Badge>
              <h1 id="booking-request-title" className="mt-3 text-3xl font-bold text-white">Your time request is recorded</h1>
              <p className="mt-4 text-gray-300">
                Requested for {formatRequestedDate(bookingResult.day)} at {bookingResult.slot} ({bookingResult.timezone_label}).
              </p>
              <p className="mt-2 text-sm text-gray-400">Reference: {bookingResult.ref}</p>
              <p className="mt-5 rounded-xl border border-amber-400/20 bg-amber-400/5 p-4 text-sm text-amber-100">
                This is a request, not a confirmed appointment. Please contact PEGTech to confirm the time before relying on it.
              </p>
              <p className="mt-4 text-sm text-gray-400">
                {bookingResult.request_receipt_email_accepted
                  ? `The email service accepted a request receipt for ${bookingResult.email}; inbox delivery is not confirmed.`
                  : "The email service did not confirm accepting a request receipt. Keep the reference if you contact us."}
              </p>
              <div className="mt-7 flex flex-col justify-center gap-3 sm:flex-row">
                <Link to="/contact" className="btn-primary px-5 py-3">Contact PEGTech to confirm</Link>
                <Link to="/" className="btn-outline px-5 py-3">Back to home</Link>
              </div>
            </Card>
          </section>
        ) : (
        <section className="max-w-xl mx-auto">
          <div className="text-center mb-12">
            <Badge variant="accent" className="mb-4 inline-block">Request a Consultation</Badge>
            <h1 className="text-3xl font-bold text-white mb-4">Request a Discovery Call</h1>
            <p className="text-gray-400">
              Choose a preferred time for a discovery call. Selecting a slot sends a request, not a confirmed appointment.
            </p>
            <p className="text-sm text-gray-500 mt-3">
              {businessTime
                ? `All times are shown in ${businessTime.timezone_label}.`
                : settingsLoading
                  ? "Loading the business timezone…"
                  : "Booking timezone unavailable."}
            </p>
          </div>

          <Card padding="lg" className="max-w-md mx-auto">
            <CardHeader className="mb-6">
              <div className="flex items-center gap-2 mb-2">
                <Calendar size={20} className="text-gemini-blue" />
                <CardTitle>Booking Form</CardTitle>
              </div>
              <CardDescription>Tell us about your project so we can review your request.</CardDescription>
            </CardHeader>

            {settingsError && (
              <div className="mb-5 flex items-center justify-between gap-3 text-sm text-red-400" role="alert">
                <span>{settingsError}</span>
                <button
                  type="button"
                  className="shrink-0 underline hover:text-red-300"
                  onClick={() => setSettingsRetry((count) => count + 1)}
                >
                  Retry
                </button>
              </div>
            )}
            {settingsLoading && !settingsError && (
              <p className="mb-5 text-sm text-gray-400" role="status">Loading booking settings…</p>
            )}

            <form onSubmit={handleSubmit} className="space-y-5">
              <div className="grid md:grid-cols-2 gap-5">
                <Input
                  label="Full name"
                  autoComplete="name"
                  value={form.name}
                  onChange={(e) => update("name", e.target.value)}
                  required
                />
                <Input
                  label="Email"
                  type="email"
                  autoComplete="email"
                  value={form.email}
                  onChange={(e) => update("email", e.target.value)}
                  required
                />
              </div>
              <Input
                label="Phone"
                type="tel"
                autoComplete="tel"
                value={form.phone}
                onChange={(e) => update("phone", e.target.value)}
                required
              />
              <Select label="Service of interest" value={form.service} onChange={(e) => update("service", e.target.value)}>
                <option value="">Select a service</option>
                {SERVICES.map((service) => <option key={service} value={service}>{service}</option>)}
              </Select>
              <div className="grid md:grid-cols-2 gap-5">
                <Input
                  label="Preferred date"
                  type="date"
                  min={businessTime?.today}
                  value={form.day}
                  onChange={(e) => update("day", e.target.value)}
                  disabled={!businessTime || settingsLoading || !!settingsError}
                  required
                />
                <Select
                  label="Preferred time"
                  value={form.slot}
                  onChange={(e) => update("slot", e.target.value)}
                  disabled={!form.day || availabilityLoading || !!availabilityError || openSlots.length === 0}
                  required
                >
                  <option value="">
                    {!form.day
                      ? "Pick a date first"
                      : availabilityLoading
                        ? "Checking availability…"
                        : availabilityError
                          ? "Availability unavailable"
                          : openSlots.length === 0
                            ? "No open times"
                            : "Select a time"}
                  </option>
                  {openSlots.map((slot) => <option key={slot} value={slot}>{slot}</option>)}
                </Select>
              </div>
              {availabilityError && (
                <div className="flex items-center justify-between gap-3 text-sm text-red-400" role="alert">
                  <span>{availabilityError}</span>
                  <button
                    type="button"
                    className="shrink-0 underline hover:text-red-300"
                    onClick={() => setAvailabilityRetry((count) => count + 1)}
                  >
                    Retry
                  </button>
                </div>
              )}
              {!availabilityLoading && !availabilityError && form.day && openSlots.length === 0 && (
                <p className="text-sm text-gray-400" role="status">No open times are available on that date. Please choose another day.</p>
              )}
              <Button
                type="submit"
                variant="primary"
                size="lg"
                disabled={submitting || settingsLoading || !businessTime || !!settingsError || availabilityLoading || !!availabilityError || !form.slot || !openSlots.includes(form.slot)}
                className="w-full py-3"
              >
                {submitting ? "Submitting request…" : "Request This Time"}
              </Button>
            </form>
          </Card>
        </section>
        )}
      </Container>
    </div>
  );
}
