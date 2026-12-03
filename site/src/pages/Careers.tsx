/** Careers page — current openings are sourced from the API. */
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useTitle } from "../lib/useTitle";
import { useToast } from "../lib/Toast";
import { Button } from "../components/Button";
import { Input, Textarea } from "../components/Input";
import { Card, CardHeader, CardContent } from "../components/Card";
import { Container, SectionHeader } from "../components/Section";
import { Badge } from "../components/Badge";
import { GlowBackground } from "../components/GlowBackground";
import { Mail, ArrowRight } from "lucide-react";

type CareerRole = {
  id: number;
  role: string;
  meta: string | null;
  blurb: string | null;
};

const emptyForm = { role_id: "", name: "", email: "", phone: "", experience: "" };

export function Careers() {
  useTitle("Careers — PEGTech");
  const { show } = useToast();
  const [roles, setRoles] = useState<CareerRole[]>([]);
  const [rolesLoading, setRolesLoading] = useState(true);
  const [rolesError, setRolesError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [form, setForm] = useState(emptyForm);

  async function loadRoles() {
    setRolesLoading(true);
    setRolesError(null);
    try {
      const res = await api.get("/api/public/careers/roles");
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(typeof data?.detail === "string" ? data.detail : "Could not load current openings.");
      }
      if (!Array.isArray(data)) throw new Error("The openings response was invalid.");
      setRoles(data);
    } catch (error) {
      setRolesError(error instanceof Error ? error.message : "Could not load current openings.");
    } finally {
      setRolesLoading(false);
    }
  }

  useEffect(() => {
    void loadRoles();
  }, []);

  function update<K extends keyof typeof form>(key: K, value: string) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await api.post("/api/public/careers/apply", {
        role_id: Number(form.role_id),
        name: form.name,
        email: form.email,
        phone: form.phone,
        experience: form.experience,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        show(data.detail || "Application failed. Please review your details and try again.", "error");
        return;
      }
      // Internal screening flags are for staff review, not an applicant-facing error.
      show("Application received. Thank you for your interest in PEGTech.", "success");
      setForm(emptyForm);
    } catch {
      show("We couldn't reach the application service. Please try again.", "error");
    } finally {
      setLoading(false);
    }
  }

  const selectedRole = roles.find((role) => role.id === Number(form.role_id));

  return (
    <div className="relative overflow-hidden py-16">
      <GlowBackground />
      <Container className="relative">
        <section className="max-w-4xl mx-auto">
          <div className="text-center mb-16">
            <Badge variant="accent" className="mb-4 inline-block">Join Our Team</Badge>
            <h1 className="text-3xl font-bold text-white mb-4">
              Careers at <span className="text-gradient">PEGTech</span>
            </h1>
            <p className="text-gray-400">
              We're building the future of client services. Help us shape it.
            </p>
          </div>

          {rolesLoading && (
            <Card padding="lg" className="text-center text-gray-400" role="status">
              Loading current openings…
            </Card>
          )}

          {rolesError && (
            <Card padding="lg" className="text-center" role="alert">
              <p className="text-gray-300 mb-4">{rolesError}</p>
              <Button variant="outline" onClick={() => void loadRoles()}>Try again</Button>
            </Card>
          )}

          {!rolesLoading && !rolesError && roles.length === 0 && (
            <Card padding="lg" className="text-center text-gray-300">
              There are no open roles right now. Please check back later.
            </Card>
          )}

          {!rolesLoading && !rolesError && roles.length > 0 && (
            <div className="grid md:grid-cols-2 gap-6">
              {roles.map((role) => (
                <Card key={role.id} hover padding="lg" className="group">
                  <CardHeader className="mb-4">
                    <div className="flex items-start gap-3">
                      <Mail size={20} className="text-gemini-blue mt-0.5" />
                      <div>
                        <h2 className="text-xl font-bold text-white">{role.role}</h2>
                        {role.meta && (
                          <span className="text-xs font-bold text-gemini-blue uppercase tracking-wider">
                            {role.meta}
                          </span>
                        )}
                      </div>
                    </div>
                    {role.blurb && <p className="text-sm text-gray-400 mt-4">{role.blurb}</p>}
                  </CardHeader>
                  <CardContent className="mt-6">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => update("role_id", String(role.id))}
                      className="w-full"
                    >
                      Apply for this role <ArrowRight size={16} />
                    </Button>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}

          {selectedRole && (
            <Card padding="lg" className="mt-10">
              <SectionHeader className="text-left mb-8">
                <h2 className="text-2xl font-bold text-white mb-2">Apply: {selectedRole.role}</h2>
              </SectionHeader>
              <form onSubmit={handleSubmit} className="space-y-5">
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
                <Input
                  label="Phone"
                  type="tel"
                  autoComplete="tel"
                  value={form.phone}
                  onChange={(e) => update("phone", e.target.value)}
                  required
                />
                <Textarea
                  label="Relevant experience"
                  rows={4}
                  value={form.experience}
                  onChange={(e) => update("experience", e.target.value)}
                  required
                />
                <Button type="submit" variant="primary" size="lg" disabled={loading} className="w-full">
                  {loading ? "Submitting…" : "Submit Application"}
                </Button>
              </form>
            </Card>
          )}
        </section>
      </Container>
    </div>
  );
}
