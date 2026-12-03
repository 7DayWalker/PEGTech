/** Transparent Revenue-Leak Estimate calculator page. */
import { useState } from "react";
import { Link } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { api } from "../lib/api";
import { useToast } from "../lib/Toast";
import { Button } from "../components/Button";
import { Input, Select } from "../components/Input";
import { Card } from "../components/Card";
import { Container, SectionHeader } from "../components/Section";
import { Badge } from "../components/Badge";
import { GlowBackground } from "../components/GlowBackground";
import { ArrowRight, TrendingUp, DollarSign } from "lucide-react";

const LEAD_BANDS = ["Under 50", "50 – 150", "150 – 400", "400+"];
const RESPONSE_TIMES = ["Under 5 mins", "Under 1 hour", "Same day", "Next day +"];
const PIPELINES = ["CRM / system", "Spreadsheet", "Inbox / DMs only", "Nothing structured"];
const DEAL_BANDS = ["Under $250", "$250 – $1,500", "$1,500 – $6,000", "$6,000+"];

function formatUsd(value: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(value);
}

export function Audit() {
  useTitle("Revenue-Leak Estimate — PEGTech");
  const { show } = useToast();
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [form, setForm] = useState({
    industry: "Marketing Agency",
    leads: LEAD_BANDS[1],
    response: RESPONSE_TIMES[2],
    pipeline: PIPELINES[1],
    deal: DEAL_BANDS[2],
    email: "",
  });

  function update<K extends keyof typeof form>(key: K, value: string) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function runAudit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await api.post("/api/public/audit", form);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        show(data.detail || "We couldn't calculate the estimate. Please check your answers and try again.", "error");
        return;
      }
      setResult(data);
    } catch {
      show("Estimate calculation failed. Please try again.", "error");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="relative overflow-hidden py-16">
        <GlowBackground />
        <Container className="relative">
          {result ? (
            <section className="max-w-3xl mx-auto">
              <div className="text-center mb-12">
                <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-green-500/10 text-green-400 border border-green-500/20 mb-4">
                  <TrendingUp size={16} /> Estimate Complete
                </div>
                <h1 className="text-3xl font-bold text-white mb-4">
                  Your Revenue-Leak Estimate
                </h1>
                <p className="text-gray-400">
                  This directional estimate uses the ranges you selected; it is not a forecast or a measurement of your actual business data. Industry is collected for context and does not change the calculation.
                </p>
              </div>

              <div className="grid md:grid-cols-3 gap-6 mb-8">
                {[result.annual_leak_usd, result.monthly_leak_usd, result.risk_pct].map(
                  (val: any, i: number) => {
                    const labels = ["Estimated Annual Leakage", "Estimated Monthly Leakage", "Modeled Leakage Index"];
                    const formats = [formatUsd(result.annual_leak_usd), formatUsd(result.monthly_leak_usd), String(val)];
                    return (
                      <Card key={i} padding="lg" className="text-center">
                        <div className="text-2xl font-bold text-accent mb-1">
                          {formats[i]}
                        </div>
                        <div className="text-sm text-gray-400">{labels[i]}</div>
                      </Card>
                    );
                  }
                )}
              </div>

              <div className="space-y-6">
                <div className="Card p-6 rounded-2xl border border-border bg-dark-800/50">
                  <div className="flex items-start gap-3">
                    <DollarSign size={24} className="text-gemini-blue mt-0.5" />
                    <div>
                      <h3 className="font-bold text-white">How this estimate is modeled</h3>
                      <p className="text-sm text-gray-400">
                        The calculator maps your selections to fixed representative inputs: 30, 100, 265, or 520 leads per month and $150, $850, $3,600, or $11,000 per deal. The open-ended upper-tier values are assumptions, not midpoints. It applies a fixed 12% base leakage assumption adjusted by response-time and pipeline multipliers, then annualizes the result. The modeled leakage index is a relative score—not a probability or measured risk. Dollar figures are in USD. Industry is collected for context but does not affect the formula; no CRM, advertising account, or actual financial data is connected.
                      </p>
                    </div>
                  </div>
                </div>
              </div>

              <div className="mt-12 text-center">
                <Link
                  to="/book"
                  className="btn-primary text-base px-8 py-4"
                >
                  Request a Consultation <ArrowRight size={16} />
                </Link>
              </div>
            </section>
          ) : (
            <section className="max-w-2xl mx-auto">
              <SectionHeader>
                <Badge variant="accent" className="mb-4 inline-block">Free Revenue-Leak Estimate</Badge>
                <h1 className="text-balance"><span className="text-gradient">Revenue-Leak Estimate</span></h1>
                <p className="mt-4 text-lg text-gray-400">
                  Answer five questions for a rough, transparent estimate based on lead volume,
                  response time, pipeline setup, and average deal size. Results are in USD.
                </p>
              </SectionHeader>

              <Card padding="lg" className="mt-10">
                <form onSubmit={(e) => runAudit(e)} className="space-y-6">
                  <div className="space-y-6">
                    <div className="space-y-2">
                      <Input
                        label="Your industry"
                        placeholder="e.g. Marketing Agency"
                        value={form.industry}
                        onChange={(e) => update("industry", e.target.value)}
                        required
                      />
                    </div>
                    <div className="space-y-2">
                      <Select
                        label="Monthly leads"
                        value={form.leads}
                        onChange={(e) => update("leads", e.target.value)}
                      >
                        {LEAD_BANDS.map((b) => (
                          <option key={b} value={b}>{b}</option>
                        ))}
                      </Select>
                    </div>
                    <div className="space-y-2">
                      <Select
                        label="Average response time to leads"
                        value={form.response}
                        onChange={(e) => update("response", e.target.value)}
                      >
                        {RESPONSE_TIMES.map((b) => (
                          <option key={b} value={b}>{b}</option>
                        ))}
                      </Select>
                    </div>
                    <div className="space-y-2">
                      <Select
                        label="Lead pipeline / CRM"
                        value={form.pipeline}
                        onChange={(e) => update("pipeline", e.target.value)}
                      >
                        {PIPELINES.map((b) => (
                          <option key={b} value={b}>{b}</option>
                        ))}
                      </Select>
                    </div>
                    <div className="space-y-2">
                      <Select
                        label="Average deal size"
                        value={form.deal}
                        onChange={(e) => update("deal", e.target.value)}
                      >
                        {DEAL_BANDS.map((b) => (
                          <option key={b} value={b}>{b}</option>
                        ))}
                      </Select>
                    </div>
                    <div className="space-y-2">
                      <Input
                        label="Your email (optional, for report)"
                        type="email"
                        placeholder="you@company.com"
                        value={form.email}
                        onChange={(e) => update("email", e.target.value)}
                      />
                    </div>
                    <Button
                      type="submit"
                      variant="primary"
                      size="lg"
                      disabled={loading}
                      className="w-full py-4"
                    >
                      {loading ? "Calculating…" : "Calculate estimate"}
                    </Button>
                  </div>
                </form>
              </Card>
            </section>
          )}
        </Container>
    </div>
  );
}
