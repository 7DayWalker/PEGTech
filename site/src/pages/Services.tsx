/** Services page — overview with links to individual service pages. */
import { Link } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { trackConversionEvent } from "../lib/conversionAnalytics";
import { Card } from "../components/Card";
import { Container, SectionHeader } from "../components/Section";
import { Badge } from "../components/Badge";
import { GlowBackground } from "../components/GlowBackground";
import { ServicePhoto } from "../components/ServicePhoto";
import type { ServiceId } from "../lib/serviceVisuals";
import {
  ArrowRight,
  Globe,
  Smartphone,
  Cpu,
  Megaphone,
  Clapperboard,
  Palette,
  Settings,
  Headset,
  Mail,
  Phone,
  Target,
  FileText,
  CalendarCheck,
  PenTool,
  TrendingDown,
  Search,
  PencilRuler,
  Code2,
  Rocket,
  LifeBuoy,
} from "lucide-react";

const SERVICES: Array<{ id: ServiceId; name: string; desc: string; icon: string; features: string[] }> = [
  {
    id: "web",
    name: "Web Development",
    desc: "Custom websites and web applications scoped around your requirements, from landing pages to full web platforms.",
    icon: "Globe",
    features: ["Responsive design", "SEO-friendly architecture", "Fast loading speeds", "CMS integration"],
  },
  {
    id: "app",
    name: "Mobile Apps",
    desc: "iOS and Android apps designed around your customer-facing or internal workflows.",
    icon: "Smartphone",
    features: ["Cross-platform", "Push notifications", "Offline mode", "App store deployment"],
  },
  {
    id: "ai",
    name: "AI Solutions",
    desc: "AI agents, automation, and machine learning tailored to your business — from customer service to lead scoring.",
    icon: "Cpu",
    features: ["AI chatbots", "Lead scoring", "Call summarization", "Content generation"],
  },
  {
    id: "marketing",
    name: "Digital Marketing",
    desc: "SEO, content strategy, and campaign support, with goals and measurement agreed for each engagement.",
    icon: "Megaphone",
    features: ["SEO audits", "Content strategy", "Paid campaigns", "Analytics & reporting"],
  },
  {
    id: "video",
    name: "AI Video Production",
    desc: "AI-assisted promotional video ads, product stories, and social-ready short-form content, with creative direction and review scoped around your brief and authorized brand assets.",
    icon: "Clapperboard",
    features: ["Promotional video concepts", "Product and service storytelling", "Social-ready short-form edits", "Creative review and refinement"],
  },
  {
    id: "design",
    name: "Brand & Design",
    desc: "Visual identity and UI/UX design aligned with your audience, product, and brand direction.",
    icon: "Palette",
    features: ["Logo design", "Brand guidelines", "UI/UX design", "Design systems"],
  },
  {
    id: "consulting",
    name: "Tech Consulting",
    desc: "Technology strategy, architecture review, and fractional CTO support for growing businesses.",
    icon: "Settings",
    features: ["Tech audits", "Architecture review", "CTO support", "Digital strategy"],
  },
];

const ICON_MAP: Record<string, React.ElementType> = {
  Globe: Globe as React.ElementType,
  Smartphone: Smartphone as React.ElementType,
  Cpu: Cpu as React.ElementType,
  Megaphone: Megaphone as React.ElementType,
  Clapperboard: Clapperboard as React.ElementType,
  Palette: Palette as React.ElementType,
  Settings: Settings as React.ElementType,
};

const AI_CAPABILITIES = [
  { name: "AI Customer Service", desc: "Web or messaging assistants can answer common questions and route enquiries; channel availability depends on integrations.", icon: Headset },
  { name: "Email Drafting", desc: "Draft replies and outreach in your brand voice for your team to review and approve.", icon: Mail },
  { name: "Call Summarization", desc: "Transcription and call summaries can be added where your platform, permissions, and consent allow.", icon: Phone },
  { name: "Lead Scoring", desc: "Custom scoring can help prioritize enquiries using the data and criteria your team approves.", icon: Target },
  { name: "Proposal Generation", desc: "Proposal workflows can be built around approved templates and discovery details.", icon: FileText },
  { name: "Meeting Assistant", desc: "Meeting notes and follow-up drafts can be generated when recording and transcription are enabled appropriately.", icon: CalendarCheck },
  { name: "Content Generator", desc: "Create first drafts for blogs, social posts, or ads in a chosen brand voice, then review before publishing.", icon: PenTool },
  { name: "Revenue-Leak Estimate", desc: "A transparent, directional estimate based on your lead volume, response time, pipeline, and average deal size.", icon: TrendingDown, link: "/audit", linkLabel: "Get your estimate" },
];

const PROCESS = [
  { step: "01", name: "Discover", desc: "Discuss your current setup, goals, and budget on a discovery call.", icon: Search },
  { step: "02", name: "Design", desc: "Review wireframes and visual direction before development begins.", icon: PencilRuler },
  { step: "03", name: "Build", desc: "Iterative development with review points planned for your project.", icon: Code2 },
  { step: "04", name: "Launch", desc: "Testing, deployment, and a planned handoff for launch.", icon: Rocket },
  { step: "05", name: "Support", desc: "Ongoing maintenance and monitoring can be scoped to your project's needs.", icon: LifeBuoy },
];

export function Services() {
  useTitle("Services — PEGTech");

  return (
    <div className="relative overflow-hidden">
      {/* Hero */}
      <section className="relative pt-16 pb-20 lg:pt-20 lg:pb-24 overflow-hidden">
        <GlowBackground variant="hero" />
        <Container className="relative">
          <SectionHeader>
            <Badge variant="accent" className="mb-6 inline-block reveal-up uppercase tracking-widest" style={{ animationDelay: "0.1s" }}>
              Our Services
            </Badge>
            <h1 className="text-balance reveal-up" style={{ animationDelay: "0.2s" }}>
              Full-stack <span className="text-gradient">digital services</span>
              <br />
              for growing businesses
            </h1>
            <p className="mt-6 text-lg text-gray-400 max-w-2xl mx-auto leading-relaxed reveal-up" style={{ animationDelay: "0.3s" }}>
              Web, mobile, AI, video production, marketing, design, and consulting for growing businesses.
              Explore the services below or request a consultation to discuss your goals.
              Features shown are examples, not automatic inclusions; scope and availability are agreed for each engagement.
            </p>
          </SectionHeader>
        </Container>
      </section>

      {/* Service cards */}
      <section className="pb-24">
        <Container>
          <div className="grid md:grid-cols-3 gap-6">
            {SERVICES.map((s, i) => {
              const Icon = ICON_MAP[s.icon];
              return (
                <Card
                  key={s.id}
                  id={s.id}
                  hover
                  padding="lg"
                  className="group relative reveal-up"
                  style={{ animationDelay: `${0.1 + i * 0.08}s` }}
                >
                  <ServicePhoto serviceId={s.id} icon={Icon} className="h-36 md:h-40" />
                  <h3 className="text-xl font-bold text-white mb-3 group-hover:text-gemini-blue transition-colors">
                    {s.name}
                  </h3>
                  <p className="text-sm text-gray-400 mb-6">{s.desc}</p>
                  <div className="space-y-3 mb-6">
                    {s.features.map((f) => (
                      <div key={f} className="flex items-center gap-2 text-sm text-gray-400">
                        <span className="w-1.5 h-1.5 rounded-full bg-gemini-blue"></span>
                        {f}
                      </div>
                    ))}
                  </div>
                  <div className="border-t border-white/10 pt-4 flex items-center justify-between">
                    <span className="text-xs font-bold text-gemini-blue uppercase tracking-wider">
                      Scope-based pricing
                    </span>
                    <Link
                      to="/book"
                      onClick={() => trackConversionEvent("service_cta_click")}
                      className="inline-flex items-center gap-1 text-gray-400 text-sm font-medium hover:text-white transition-colors"
                    >
                      Get started <ArrowRight size={16} />
                    </Link>
                  </div>
                </Card>
              );
            })}
          </div>
        </Container>
      </section>

      {/* AI Capabilities */}
      <section className="py-24 border-y border-white/10 bg-dark-900/40 relative">
        <Container className="relative">
          <SectionHeader>
            <Badge className="mb-4 inline-block">AI, When Useful</Badge>
            <h2 className="text-balance">Practical AI, where it fits</h2>
            <p className="mt-4 text-lg text-gray-400 max-w-2xl mx-auto">
              We assess where AI could help your workflow. Features, integrations, data access,
              and delivery timelines are agreed for each project; AI is not automatically included.
            </p>
          </SectionHeader>

          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {AI_CAPABILITIES.map((cap, i) => (
              <Card
                key={cap.name}
                padding="lg"
                className="reveal-up"
                style={{ animationDelay: `${0.1 + i * 0.06}s` }}
              >
                <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-gemini-blue/20 via-gemini-purple/20 to-gemini-pink/20 flex items-center justify-center text-gemini-purple mb-4">
                  <cap.icon size={20} />
                </div>
                <h3 className="text-base font-bold text-white mb-2">{cap.name}</h3>
                <p className="text-sm text-gray-400">{cap.desc}</p>
                {cap.link && (
                  <Link
                    to={cap.link}
                    className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-gemini-purple hover:text-gemini-pink transition-colors"
                  >
                    {cap.linkLabel} <ArrowRight size={14} />
                  </Link>
                )}
              </Card>
            ))}
          </div>
        </Container>
      </section>

      {/* Process */}
      <section className="py-24">
        <Container>
          <SectionHeader>
            <Badge className="mb-4 inline-block">How We Work</Badge>
            <h2 className="text-balance">From first call to launch day</h2>
            <p className="mt-4 text-lg text-gray-400 max-w-2xl mx-auto">
              A five-step process with project checkpoints to keep the scope and next steps visible.
            </p>
          </SectionHeader>

          <div className="grid md:grid-cols-5 gap-6">
            {PROCESS.map((p, i) => (
              <div
                key={p.name}
                className="relative reveal-up"
                style={{ animationDelay: `${0.1 + i * 0.1}s` }}
              >
                <Card padding="lg" className="h-full">
                  <span className="text-xs font-bold text-gemini-blue tracking-widest">{p.step}</span>
                  <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-gemini-blue/20 via-gemini-purple/20 to-gemini-pink/20 flex items-center justify-center text-gemini-purple my-4">
                    <p.icon size={22} />
                  </div>
                  <h3 className="text-base font-bold text-white mb-2">{p.name}</h3>
                  <p className="text-sm text-gray-400">{p.desc}</p>
                </Card>
                {i < PROCESS.length - 1 && (
                  <div className="hidden md:block absolute top-1/2 -right-3 w-6 h-px bg-white/10" />
                )}
              </div>
            ))}
          </div>
        </Container>
      </section>

      {/* FAQ teaser */}
      <section className="pb-24">
        <Container>
          <Card className="glass-card border-white/15 p-10 md:p-12 flex flex-col md:flex-row items-center justify-between gap-6">
            <div>
              <h3 className="text-xl font-bold text-white mb-2">Still have questions?</h3>
              <p className="text-gray-400">
                Pricing, timelines, and how our AI tooling works — answered in our FAQ.
              </p>
            </div>
            <Link to="/faq" className="btn-outline text-base px-8 py-4 whitespace-nowrap">
              Visit FAQ <ArrowRight size={18} />
            </Link>
          </Card>
        </Container>
      </section>

      {/* CTA */}
      <section className="pb-24">
        <Container>
          <Card className="glass-card border-white/15 p-12 text-center shadow-2xl shadow-gemini-purple/10">
            <h2 className="text-3xl font-bold text-white mb-4">
              Ready to start your project?
            </h2>
            <p className="text-gray-400 mb-8 max-w-lg mx-auto">
              Tell us about your business and we'll recommend the right solution for
              your goals and budget.
            </p>
            <div className="flex flex-col sm:flex-row gap-4 justify-center">
              <Link
                to="/book"
                onClick={() => trackConversionEvent("service_cta_click")}
                className="btn-primary text-base px-8 py-4 w-full sm:w-auto"
              >
                Request a Consultation
              </Link>
              <Link
                to="/contact"
                onClick={() => trackConversionEvent("service_cta_click")}
                className="btn-outline text-base px-8 py-4 w-full sm:w-auto"
              >
                Send a Message
              </Link>
            </div>
          </Card>
        </Container>
      </section>
    </div>
  );
}
