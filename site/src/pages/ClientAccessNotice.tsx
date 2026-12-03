/** Temporary, explicit hand-off for client accounts until the portal UI is available. */
import { useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { useAuth } from "../lib/AuthContext";
import { Card } from "../components/Card";
import { Button } from "../components/Button";
import { Container } from "../components/Section";
import { GlowBackground } from "../components/GlowBackground";

export function ClientAccessNotice() {
  useTitle("Client Access — PEGTech");
  const { user, initializing, logout } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (!initializing && (!user || user.typ !== "client")) {
      navigate("/signin", { replace: true });
    }
  }, [initializing, user, navigate]);

  if (initializing || !user || user.typ !== "client") {
    return <div className="min-h-[50vh]" role="status">Checking your session…</div>;
  }

  return (
    <div className="relative min-h-[70vh] overflow-hidden py-20 px-4">
      <GlowBackground />
      <Container className="relative max-w-2xl">
        <Card padding="lg" className="text-center">
          <p className="text-sm font-semibold uppercase tracking-widest text-gemini-blue">Signed in as {user.name}</p>
          <h1 className="mt-3 text-3xl font-bold text-white">Client workspace access</h1>
          <p className="mt-4 leading-relaxed text-gray-400">
            You are signed in, but the self-service client workspace is not available yet.
            For project updates or documents, use the Contact page while the self-service workspace is unavailable.
          </p>
          <div className="mt-7 flex flex-col justify-center gap-3 sm:flex-row">
            <Link to="/contact" className="btn-primary px-5 py-3">Contact PEGTech</Link>
            <Button variant="outline" onClick={() => { logout(); navigate("/", { replace: true }); }}>
              Sign out
            </Button>
          </div>
        </Card>
      </Container>
    </div>
  );
}
