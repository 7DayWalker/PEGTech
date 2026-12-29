/** PEGTech privacy notice, including the Google Calendar meeting-invite integration. */
import { Link } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { clearAnalyticsConsent } from "../lib/conversionAnalytics";
import { Container, Section } from "../components/Section";
import { GlowBackground } from "../components/GlowBackground";

export function Privacy() {
  useTitle("Privacy Policy — PEGTech");

  return (
    <Section py={24} className="relative overflow-hidden">
      <GlowBackground />
      <Container className="relative max-w-3xl">
        <h1 className="text-3xl sm:text-4xl font-bold text-white mb-2">Privacy Policy</h1>
        <p className="text-sm text-slate-500 mb-10">Last updated: 26 October 2026</p>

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
              <li>Details submitted in enquiry, booking, and job application forms, including a requested date and time or relevant experience.</li>
              <li>Information entered in the Revenue-Leak Estimate tool, including selected ranges and any optional email address submitted with a report.</li>
              <li>Messages you send us by email or WhatsApp, so we can respond and maintain a record of our conversations.</li>
              <li>Basic technical information may be recorded in routine security and operations logs. Optional conversion analytics are described below and are off unless you opt in.</li>
              <li>When staff request a calendar event, the attendee email, meeting title and description, date, time, time zone, duration, event-creation outcome, and Google event or Meet links associated with the invite.</li>
            </ul>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">Cookies and browser storage</h2>
            <p>
              When you sign in to a staff or client account, PEGTech uses an HttpOnly session cookie to authenticate
              account requests. The cookie is Secure on HTTPS connections; its default lifetime is 12 hours and may
              be changed by the deployment configuration. Browser storage also remembers your display theme, your
              analytics choice, and whether the chat greeting was dismissed in the current tab. A random per-tab
              analytics identifier is created only if you opt in; see the analytics section below. Clearing site
              data removes these browser preferences and identifiers, but does not delete records already submitted
              to PEGTech.
            </p>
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

          <section id="analytics">
            <h2 className="text-xl font-semibold text-white mb-2">Optional website analytics</h2>
            <p>
              Conversion analytics are off unless you choose “Accept analytics” in the optional notice. If you
              accept, the conversion-event record stores a limited event type (such as a service call-to-action
              click, a booking or contact page view, or a successful submission), its route, a random identifier
              for the current browser tab, and the event time. The identifier is hashed before storage. The
              analytics payload does not include your name, email address, phone number, form contents, referrer,
              or advertising identifier, and PEGTech does not use a third-party analytics provider for these events.
            </p>
            <p>
              Events older than 30 days are removed in a daily cleanup by default; the deployment setting may
              change this window from 1 to 365 days. You can decline analytics or change your choice below. Your
              choice is stored in your
              browser until you clear site data.
            </p>
            <button
              type="button"
              className="text-brand-400 underline"
              onClick={() => {
                clearAnalyticsConsent();
                window.location.reload();
              }}
            >
              Change analytics preference
            </button>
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
              The setup guide instructs the account owner to authorize the narrow Google
              Calendar scope{" "}
              <code>https://www.googleapis.com/auth/calendar.events.owned</code>. Google
              describes this permission as allowing an app to see, create, change, and
              delete events on calendars the account owns. PEGTech currently calls the
              Calendar Events API to create an event on the primary calendar only; the
              integration does not read, update, or delete existing events. Actual access
              is determined by the scopes granted to the stored refresh token. A token
              authorized earlier with a broader scope keeps that access until it is
              revoked and replaced; see the setup guide before connecting an account.
            </p>
            <p>
              When staff send an invite, the event details provided to Google can include
              the meeting title and description, date and time, time zone, attendee name
              and email address, and a request for a Google Meet link. Google Calendar
              processes the event and is asked to send an attendee update because PEGTech
              sets <code>sendUpdates=all</code>. A successful API response confirms event
              creation, not inbox delivery. Google’s processing is also subject to
              Google’s own terms and privacy policy.
            </p>
            <p>
              PEGTech keeps an invite audit record associated with the lead, which may
              include the attendee email, event details, time zone and duration,
              event-creation status, Google event ID and links, Meet link, and an error
              message if an attempt fails. We use this information to manage the meeting
              and verify whether an event was actually created. Google Calendar data is not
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
              services. Google receives event information needed to create a Calendar event
              and process the attendee-notification request. Meta processes WhatsApp messages.
              When enabled, Resend processes recipient addresses and message content needed
              to deliver email notifications. Our hosting and infrastructure providers
              process information to run PEGTech’s website and internal systems. We do not
              sell personal information.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-semibold text-white mb-2">How long we keep information</h2>
            <p>
              We retain enquiry, lead, client, application, and meeting-invitation records for
              as long as needed to provide our services and meet legal or accounting
              obligations. We then delete or anonymize information when it is no longer
              needed, subject to applicable retention requirements.
            </p>
            <p>
              Optional conversion events are removed after 30 days by default; a deployment
              setting can change this to between 1 and 365 days. Email-notification records
              store a recipient address and limited delivery metadata, not a second copy of
              the submitted form. Terminal delivery records are pruned after 90 days by
              default (configurable from 1 to 365 days). Pending or in-progress records are
              retained while work is unresolved. Records blocked by missing email-provider
              configuration can be retried if it is later added and are subject to the same
              retention cleanup.
            </p>
          </section>

          <section id="opt-out">
            <h2 className="text-xl font-semibold text-white mb-2">Marketing communications &amp; opt-out</h2>
            <p>
              From time to time, PEGTech may send business-to-business outreach about web,
              mobile, AI, or digital marketing services, or follow-ups related to an enquiry.
              Depending on where your business operates, we rely on the applicable lawful
              basis: US CAN-SPAM (opt-out model for commercial email), UK PECR &amp; UK GDPR
              (corporate subscribers only — sole traders and partnerships require prior
              consent), Canada&apos;s CASL (conspicuously published business emails relevant
              to your business role), and Nigeria&apos;s NDPA 2023 (consent or documented
              legitimate interest). Cold or template messages over WhatsApp Business are
              sent only where opt-in permission has been recorded.
            </p>
            <p>
              You can opt out at any time at no cost by clicking the{" "}
              <strong>Unsubscribe</strong> link in any outreach email, using your mail
              client&apos;s one-click unsubscribe button, replying <strong>STOP</strong> or{" "}
              <strong>Unsubscribe</strong> to any email or WhatsApp message, or contacting
              us through our{" "}
              <Link to="/contact" className="text-brand-400 underline">Contact page</Link>.
              Opt-out requests are honoured immediately in our system and always within{" "}
              <strong>10 business days</strong> at most. We keep your contact on a
              suppression flag solely so we do not message you again.
            </p>
            <p>
              Physical mailing address: No. 5 Trans Woji Rd, St. Catherine Hospital Street,
              Slaughter Road, Port Harcourt 500221, Rivers, Nigeria.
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
