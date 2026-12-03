import { useState } from "react";
import { Link } from "react-router-dom";
import {
  readAnalyticsConsent,
  saveAnalyticsConsent,
  trackConversionPageView,
  type AnalyticsConsent,
} from "../lib/conversionAnalytics";

export function AnalyticsConsentBanner() {
  const [choice, setChoice] = useState<AnalyticsConsent | null>(readAnalyticsConsent());
  if (choice) return null;

  function choose(consent: AnalyticsConsent) {
    saveAnalyticsConsent(consent);
    setChoice(consent);
    if (consent === "granted") trackConversionPageView();
  }

  return (
    <aside
      className="fixed bottom-24 left-4 z-[80] w-[min(42rem,calc(100vw-2rem))] rounded-2xl border border-white/15 bg-slate-950/95 p-4 shadow-2xl backdrop-blur md:bottom-4"
      role="region"
      aria-labelledby="analytics-consent-title"
    >
      <h2 id="analytics-consent-title" className="text-sm font-semibold text-white">
        Optional website analytics
      </h2>
      <p className="mt-1 text-xs leading-relaxed text-slate-300">
        If you agree, PEGTech records service, booking, and contact conversion events using a random per-tab ID.
        We do not send names, email addresses, message content, referrers, or advertising identifiers. Events
        expire after 30 days by default (a deployment setting can change this). See the{" "}
        <Link to="/privacy" className="text-blue-300 underline underline-offset-2">Privacy Policy</Link>.
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" className="btn-primary px-3 py-2 text-xs" onClick={() => choose("granted")}>
          Accept analytics
        </button>
        <button
          type="button"
          className="btn-outline px-3 py-2 text-xs"
          onClick={() => choose("denied")}
        >
          Decline
        </button>
      </div>
    </aside>
  );
}
