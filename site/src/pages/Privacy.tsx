/** PEGTech privacy notice, including the Google Calendar meeting-invite integration. */
import { Link } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { Container, Section } from "../components/Section";
import { GlowBackground } from "../components/GlowBackground";

export function Privacy() {
  useTitle("Privacy Policy — PEGTech");

  return (
    <Section py={24} className="relative overflow-hidden">
      <GlowBackground />
      <Container className="relative max-w-3xl">
        <h1 className="text-3xl sm:text-4xl font-bold text-white mb-2">Privacy Policy</h1>
        <p className="text-sm text-slate-500 mb-10">Last updated: 1 December 2026</p>

        <div className="prose prose-invert prose-slate max-w-none space-y-8 text-slate-300">
          <section>
            <h2 className="text-xl font-semibold text-white mb-2">Who we are</h2>
            <p>
              PEGTech is a trading name of PAUL EDISON LIMITED (RC 1833166), a company
              operating in Nigeria. This policy explains what information we collect when
              you interact with our website, contact forms, email, WhatsApp Business
              channel, and related PEGTech services, and how we use it.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">Information we collect</h2>
            <ul className="list-disc pl-6 space-y-1">
              <li>Contact details you provide directly, such as your name, email address, phone number, company or business name, and project details.</li>
              <li>Messages you send us by email or WhatsApp, so we can respond and maintain a record of our conversations.</li>
              <li>Basic technical information, such as browser type and pages visited, collected to operate and improve the website.</li>
              <li>When a meeting is scheduled, the attendee email, meeting title and description, date, time, time zone, duration, delivery outcome, and Google event or Meet links associated with the invite.</li>
            </ul>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">How we use your information</h2>
            <ul className="list-disc pl-6 space-y-1">
              <li>To respond to enquiries, quote and deliver projects, and manage our working relationship with you.</li>
              <li>To communicate about a project or engagement you have asked us about, including by email or WhatsApp.</li>
              <li>To arrange meetings, send invitations, maintain an operational record of invite attempts, and improve our services and website.</li>
            </ul>
            <p className="mt-2">We do not sell personal information.</p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">Google Calendar and meeting invitations</h2>
            <p>
              PEGTech can connect a Google Calendar account to create meeting events for
              leads. A PEGTech staff member must review the proposed details and click
              “Send Invite” before an event is created. The meeting-time detector may use
              the conversation history in PEGTech to suggest a time; it does not read
              Google Calendar events.
            </p>
            <p>
              The integration requests the Google Calendar scope{" "}
              <code>calendar.events.owned</code>. Google describes this permission as
              allowing an app to see, create, change, and delete events on calendars the
              account owns. The current PEGTech integration uses the Calendar Events API
              to create an event only; it does not read, update, or delete existing
              Calendar events.
            </p>
            <p>
              When staff send an invite, the event details provided to Google can include
              the meeting title and description, date and time, time zone, attendee name
              and email address, and a request for a Google Meet link. Google Calendar
              processes the event and sends the attendee the invitation email. Google’s
              processing is also subject to Google’s own terms and privacy policy.
            </p>
            <p>
              PEGTech keeps an invite audit record associated with the lead, which may
              include the attendee email, event details, time zone and duration, send
              status, Google event ID and links, Meet link, and an error message if an
              attempt fails. We use this information to manage the meeting and verify
              whether an invitation was actually created. Google Calendar data is not
              sold, used for advertising, or used to train general-purpose AI models.
            </p>
            <p>
              The connected Google account’s OAuth refresh token and client credentials
              are held as server-side deployment environment variables. Short-lived
              access tokens are requested when needed to call Google. The account owner
              can revoke PEGTech’s access from their{" "}
              <a
                href="https://myaccount.google.com/permissions"
                className="text-brand-400 underline"
                target="_blank"
                rel="noreferrer"
              >
                Google Account permissions
              </a>.
              Revoking access prevents future Calendar invites until the account is
              connected again.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">WhatsApp Business Platform</h2>
            <p>
              We use the WhatsApp Business Platform (provided by Meta) to send and receive
              messages with clients and leads who choose to contact us via WhatsApp. Message
              content, delivery status, and your WhatsApp phone number are processed by Meta
              to deliver the service and are stored in our systems so our team can see and
              respond to conversation history. You can opt out of WhatsApp communication
              from us at any time by telling us in a message.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">How information is shared</h2>
            <p>
              We share information with service providers only as needed to operate our
              services. Google receives the event information required to create and send a
              Calendar invitation. Meta processes WhatsApp messages. Our hosting and
              infrastructure providers process information to run PEGTech’s website and
              internal systems. We do not sell personal information.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">How long we keep information</h2>
            <p>
              We retain enquiry, lead, client, and meeting-invitation records for as long as
              needed to provide our services and meet legal or accounting obligations. We
              then delete or anonymize information when it is no longer needed, subject to
              applicable retention requirements.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">Your choices and rights</h2>
            <p>
              You can ask us to provide, correct, or delete personal information we hold
              about you by contacting us through our{" "}
              <Link to="/contact" className="text-brand-400 underline">Contact page</Link>.
              See our{" "}
              <Link to="/data-deletion" className="text-brand-400 underline">Data Deletion</Link>{" "}
              page for deletion requests. A Google account owner can also revoke Calendar
              access using the Google Account permissions link above.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">Contact us</h2>
            <p>
              For questions about this policy or a privacy request, contact us through the{" "}
              <Link to="/contact" className="text-brand-400 underline">PEGTech Contact page</Link>.
            </p>
          </section>

          <p className="text-sm text-slate-400">
            Also see our <Link to="/terms" className="text-brand-400 underline">Terms of Service</Link>.
          </p>
        </div>
      </Container>
    </Section>
  );
}
