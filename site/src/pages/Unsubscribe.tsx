/** Lead email unsubscribe confirmation page (POST-only so scanners don't auto-opt-out). */
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CheckCircle2, AlertCircle, MailX } from "lucide-react";
import { useTitle } from "../lib/useTitle";
import { api } from "../lib/api";
import { Container, Section } from "../components/Section";
import { GlowBackground } from "../components/GlowBackground";
import { Card } from "../components/Card";
import { Button } from "../components/Button";

type Status = "idle" | "submitting" | "done" | "error";

export function Unsubscribe() {
  useTitle("Unsubscribe — PEGTech");
  const [searchParams] = useSearchParams();
  const token = (searchParams.get("token") || "").trim();
  const [status, setStatus] = useState<Status>("idle");
  const [errorMsg, setErrorMsg] = useState("");

  async function handleConfirm() {
    if (!token) {
      setErrorMsg("This unsubscribe link is missing a valid token.");
      setStatus("error");
      return;
    }
    setStatus("submitting");
    setErrorMsg("");
    try {
      const res = await api.post(`/api/public/unsubscribe/${encodeURIComponent(token)}`);
      if (res.ok) {
        setStatus("done");
        return;
      }
      let detail = "We could not process this unsubscribe link. It may be invalid or expired.";
      try {
        const data = await res.json();
        if (typeof data?.detail === "string" && data.detail.trim()) {
          detail = data.detail;
        }
      } catch {
        // Ignore non-JSON error bodies and keep the fallback message.
      }
      setErrorMsg(detail);
      setStatus("error");
    } catch {
      setErrorMsg("Network error — please try again in a moment.");
      setStatus("error");
    }
  }

  return (
    <Section py={24} className="relative overflow-hidden">
      <GlowBackground />
      <Container className="relative max-w-xl">
        <Card className="p-8 glass-card border-white/15">
          {status === "done" ? (
            <div className="space-y-4">
              <div className="inline-flex items-center justify-center w-12 h-12 rounded-full bg-emerald-500/15 text-emerald-400">
                <CheckCircle2 size={24} aria-hidden="true" />
              </div>
              <h1 className="text-2xl font-bold text-white">You&apos;re unsubscribed</h1>
              <p className="text-slate-300 leading-relaxed">
                We&apos;ve updated your preference right away. You will no longer receive
                outreach or marketing messages from PEGTech to this contact record.
              </p>
              <p className="text-sm text-slate-400">
                If you replied to an existing client project thread, transactional messages
                for active work may still be sent separately. You can review our{" "}
                <Link to="/privacy#opt-out" className="text-brand-400 underline">
                  opt-out policy
                </Link>{" "}
                at any time.
              </p>
              <div className="pt-2">
                <Link to="/">
                  <Button variant="secondary" size="sm">Back to PEGTech</Button>
                </Link>
              </div>
            </div>
          ) : !token || status === "error" ? (
            <div className="space-y-4">
              <div className="inline-flex items-center justify-center w-12 h-12 rounded-full bg-red-500/15 text-red-400">
                <AlertCircle size={24} aria-hidden="true" />
              </div>
              <h1 className="text-2xl font-bold text-white">Unsubscribe link unavailable</h1>
              <p className="text-slate-300 leading-relaxed">
                {errorMsg || "This unsubscribe link is invalid or incomplete."}
              </p>
              <p className="text-sm text-slate-400">
                You can also opt out immediately by replying <strong>STOP</strong> or{" "}
                <strong>Unsubscribe</strong> to any email or WhatsApp message from us, or
                reaching out via our{" "}
                <Link to="/contact" className="text-brand-400 underline">
                  Contact page
                </Link>
                . Read our{" "}
                <Link to="/privacy#opt-out" className="text-brand-400 underline">
                  opt-out policy
                </Link>
                .
              </p>
            </div>
          ) : (
            <div className="space-y-5">
              <div className="inline-flex items-center justify-center w-12 h-12 rounded-full bg-white/10 text-slate-200">
                <MailX size={24} aria-hidden="true" />
              </div>
              <div>
                <h1 className="text-2xl font-bold text-white mb-2">
                  Unsubscribe from PEGTech outreach
                </h1>
                <p className="text-slate-300 leading-relaxed">
                  Click the button below to confirm you&apos;d like to stop receiving
                  outreach and marketing messages from PEGTech. Your preference takes
                  effect immediately.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  type="button"
                  onClick={handleConfirm}
                  disabled={status === "submitting"}
                >
                  {status === "submitting" ? "Updating preference..." : "Confirm unsubscribe"}
                </Button>
                <Link to="/privacy#opt-out" className="text-sm text-slate-400 hover:text-white underline">
                  Opt-out policy
                </Link>
              </div>
            </div>
          )}
        </Card>
      </Container>
    </Section>
  );
}
