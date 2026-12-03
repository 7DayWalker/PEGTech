/** Public Terms of Service for the PEGTech website and services. */
import { Link } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { Container, Section } from "../components/Section";
import { GlowBackground } from "../components/GlowBackground";

export function Terms() {
  useTitle("Terms of Service — PEGTech");

  return (
    <Section py={24} className="relative overflow-hidden">
      <GlowBackground />
      <Container className="relative max-w-3xl">
        <h1 className="text-3xl sm:text-4xl font-bold text-white mb-2">Terms of Service</h1>
        <p className="text-sm text-slate-500 mb-10">Last updated: 26 October 2026</p>

        <div className="prose prose-invert prose-slate max-w-none space-y-8 text-slate-300">
          <section>
            <h2 className="text-xl font-semibold text-white mb-2">1. About these terms</h2>
            <p>
              These terms apply to your use of the PEGTech website and related services.
              PEGTech is a trading name of PAUL EDISON LIMITED (RC 1833166), operating in
              Nigeria. By using the website or asking us to provide services, you agree to
              these terms. A signed proposal, statement of work, or other written agreement
              for a specific project will govern that project if it conflicts with these
              general terms.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">2. Our services and proposals</h2>
            <p>
              PEGTech provides web and mobile development, AI solutions, digital marketing,
              design, consulting, and related services. Website descriptions are general
              information, not a binding offer. The specific work, deliverables, timetable,
              fees, payment schedule, and any cancellation or refund terms will be set out
              in the written proposal or agreement accepted for that engagement.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">3. Your responsibilities</h2>
            <p>When using the website or engaging PEGTech, you agree to:</p>
            <ul className="list-disc pl-6 space-y-1">
              <li>Provide information and materials that are accurate and that you are entitled to share.</li>
              <li>Use the website and services lawfully and not attempt to disrupt, damage, or gain unauthorized access to our systems.</li>
              <li>Obtain any permissions required for content, contact details, or attendee information you ask us to use.</li>
              <li>Review project requirements and provide approvals or feedback reasonably needed to deliver agreed work.</li>
            </ul>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">4. Meeting invitations</h2>
            <p>
              Where meeting scheduling is available, PEGTech staff may create a Google
              Calendar event and invite an attendee after reviewing and confirming the
              meeting details. The attendee name and email address and the event details
              are sent to Google to create the event. PEGTech asks Google Calendar to
              notify attendees, but a successful event-creation response does not confirm
              inbox delivery. Google Calendar and Google Meet are third-party services
              subject to Google’s own terms and policies. An invitation or Meet link does
              not guarantee that the attendee will accept or attend the meeting.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">5. Intellectual property</h2>
            <p>
              You retain rights to materials you provide to PEGTech. Rights in project
              deliverables, software, designs, and other work will be set out in the
              applicable written agreement. Unless that agreement says otherwise, PEGTech
              retains rights in its pre-existing tools, methods, templates, and materials.
              You must not copy or reuse website content, branding, or materials without
              permission, except where applicable law allows it.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">6. Third-party services</h2>
            <p>
              Some features rely on third-party platforms, including Google Calendar,
              Google Meet, and WhatsApp Business Platform. Those providers operate under
              their own terms and privacy policies. PEGTech is not responsible for the
              availability or independent practices of third-party services.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">7. Website availability and content</h2>
            <p>
              We aim to keep the website available and information current, but features
              may change, be interrupted, or contain errors. Website content is provided
              for general information and does not replace a written service agreement or
              professional advice tailored to your circumstances.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">8. Liability</h2>
            <p>
              Nothing in these terms excludes or limits a responsibility that cannot be
              excluded under applicable law. To the extent permitted by law, PEGTech is
              not liable for indirect or consequential loss arising from use of the public
              website. Any liability relating to a specific project or service is governed
              by the written agreement for that engagement and applicable law.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">9. Privacy</h2>
            <p>
              Our handling of personal information is explained in the{" "}
              <Link to="/privacy" className="text-brand-400 underline">Privacy Policy</Link>.
              Please review it before submitting personal information or asking us to
              schedule a meeting.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">10. Changes and governing law</h2>
            <p>
              We may update these terms by posting a revised version here and changing the
              “Last updated” date. These terms are governed by the laws of the Federal
              Republic of Nigeria, subject to any mandatory protections that apply to you.
              Disputes will be handled by a court with jurisdiction under applicable law.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">11. Contact</h2>
            <p>
              For questions about these terms, contact PEGTech through our{" "}
              <Link to="/contact" className="text-brand-400 underline">Contact page</Link>.
            </p>
          </section>
        </div>
      </Container>
    </Section>
  );
}
