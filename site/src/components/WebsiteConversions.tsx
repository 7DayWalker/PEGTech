import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Card } from "./Card";

type FunnelData = {
  retention_days: number;
  events: Record<string, { events: number; sessions: number }>;
  funnel: {
    service_cta_sessions: number;
    converted_sessions: number;
    conversion_rate_percent: number;
  };
};

export function WebsiteConversions() {
  const [data, setData] = useState<FunnelData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api.get("/api/admin/analytics/conversions")
      .then(async (response) => {
        if (!response.ok) {
          const body = await response.json().catch(() => ({}));
          throw new Error(body.detail || `Analytics unavailable (${response.status}).`);
        }
        const result = await response.json() as FunnelData;
        if (!cancelled) setData(result);
      })
      .catch((cause) => {
        if (!cancelled) setError(cause instanceof Error ? cause.message : "Analytics unavailable.");
      });
    return () => { cancelled = true; };
  }, []);

  return (
    <Card padding="lg" className="mb-8" aria-labelledby="website-conversions-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="website-conversions-title" className="text-lg font-bold text-white">Website conversions</h2>
          <p className="mt-1 text-xs text-gray-400">
            Optional, consented first-party events · {data ? `data retained for ${data.retention_days} days` : "retention window is set by deployment"}
          </p>
        </div>
        {error && <p role="status" className="text-xs text-amber-300">{error}</p>}
      </div>

      {data ? (
        <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Metric label="Service CTA sessions" value={data.funnel.service_cta_sessions} />
          <Metric label="Converted sessions" value={data.funnel.converted_sessions} />
          <Metric label="CTA-to-submit rate" value={`${data.funnel.conversion_rate_percent}%`} />
          <Metric
            label="Contact / booking successes"
            value={data.events.contact_success.events + data.events.booking_success.events}
          />
        </div>
      ) : !error ? (
        <p className="mt-5 text-sm text-gray-400" role="status">Loading consented conversion events…</p>
      ) : null}

      <p className="mt-4 text-xs text-gray-500">
        No names, email addresses, message text, or raw visitor-session identifiers are included in this report.
      </p>
    </Card>
  );
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.03] p-3">
      <div className="text-xl font-bold text-white">{value}</div>
      <div className="mt-1 text-xs text-gray-400">{label}</div>
    </div>
  );
}
