/** Data Deletion Instructions page — required for Meta App publishing. */
import { useTitle } from "../lib/useTitle";
import { Container, Section } from "../components/Section";
import { GlowBackground } from "../components/GlowBackground";

export function DataDeletion() {
  useTitle("Data Deletion — PEGTech");

  return (
    <Section py={24} className="relative overflow-hidden">
      <GlowBackground />
      <Container className="relative max-w-3xl">
        <h1 className="text-3xl sm:text-4xl font-bold text-white mb-2">Data Deletion Instructions</h1>
        <p className="text-sm text-slate-500 mb-10">Last updated: 26 October 2026</p>

        <div className="prose prose-invert prose-slate max-w-none space-y-8 text-slate-300">
          <section>
            <p>
              If you would like us to review personal information linked to you for deletion —
              including contact details, enquiries, booking requests, job applications, Revenue-Leak
              Estimate reports (including any optional email), Google Calendar invite records, lead
              or client records, and messages handled through our website, email, or WhatsApp
              Business communication — you can submit a request at any time.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">How to request deletion</h2>
            <ol className="list-decimal pl-6 space-y-2">
              <li>
                Send us a message via our{" "}
                <a href="/contact" className="text-brand-400 underline">Contact page</a>, or
                reply to any email or WhatsApp conversation you've had with us, stating that
                you'd like your data deleted.
              </li>
              <li>Include the email address or phone number associated with your enquiry, so we can locate your records.</li>
              <li>
                After verifying your request and locating the relevant records, we will review
                it under applicable data-protection requirements and explain the next steps.
                Some information may need to be retained for legal, accounting, security, or
                ongoing-service reasons. We do not promise a fixed deletion timeframe here.
              </li>
            </ol>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">What gets deleted</h2>
            <p>
              We will identify personal information associated with your enquiry, booking,
              application, or client relationship and assess what can be deleted. Information
              that must be retained for a legal, accounting, security, or active-service reason
              may be kept for that purpose. Copies held by independent providers or protected
              backups may follow their own retention periods; we will explain any limits we
              identify when handling your request.
            </p>
          </section>
        </div>
      </Container>
    </Section>
  );
}
