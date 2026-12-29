/** Home page — marketing landing page with hero, services, work, and consultation CTA. */
import { Link } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { Card } from "../components/Card";
import { Section, Container, SectionHeader } from "../components/Section";
import { Badge } from "../components/Badge";
import { GlowBackground } from "../components/GlowBackground";
import { HeroVideoBackground } from "../components/HeroVideoBackground";
import { ServicePhoto } from "../components/ServicePhoto";
import type { ServiceId } from "../lib/serviceVisuals";
import { BrowserFrame } from "../components/BrowserFrame";
import { ProjectCard } from "../components/ProjectCard";
import { HOME_PROJECTS } from "../lib/projects";
import dashboardIllustration from "../assets/pegtech-dashboard-illustration.svg";
import {
  Globe,
  Smartphone,
  Cpu,
  Megaphone,
  Clapperboard,
  Palette,
  Settings,
  ArrowRight,
  Sparkles,
  BarChart3,
  ShieldCheck,
  Clock,
} from "lucide-react";

const HOME_SERVICES: Array<{ id: ServiceId; name: string; desc: string; icon: React.ElementType }> = [
  { id: "web", name: "Web Development", desc: "Websites and web applications scoped around product and business requirements.", icon: Globe },
  { id: "app", name: "Mobile Apps", desc: "Mobile apps scoped around customer-facing or internal workflows.", icon: Smartphone },
  { id: "ai", name: "AI Solutions", desc: "AI features and automations considered for your workflows, data, and project scope.", icon: Cpu },
  { id: "marketing", name: "Digital Marketing", desc: "SEO, content strategy, and campaign support with goals agreed for each engagement.", icon: Megaphone },
  { id: "video", name: "AI Video Production", desc: "AI-assisted promotional videos and product stories, with the brief, authorized assets, deliverables, and review scoped per project.", icon: Clapperboard },
  { id: "design", name: "Brand & Design", desc: "Visual identity and UI/UX design aligned with your product and brand direction.", icon: Palette },
  { id: "consulting", name: "Tech Consulting", desc: "Technology strategy and architecture review scoped to your organization's needs.", icon: Settings },
];

const FEATURES = [
  {
    title: "AI Customer Service",
    desc: "AI-assisted chat can answer common questions, qualify enquiries, and help visitors request a call. Channel availability depends on the integrations in place.",
    icon: Sparkles,
  },
  {
    title: "Revenue-Leak Estimate",
    desc: "A quick, directional estimate of potential revenue loss from slow responses and an unstructured lead pipeline.",
    icon: BarChart3,
    link: "/audit",
    linkLabel: "Get your free estimate",
  },
  {
    title: "WhatsApp workflows",
    desc: "Plan customer conversations around WhatsApp and other channels that fit your audience and provider setup.",
    icon: Clock,
  },
  {
    title: "Privacy-Aware Delivery",
    desc: "Discuss data handling, access controls, and applicable privacy requirements before implementation.",
    icon: ShieldCheck,
  },
];

export function Home() {
  useTitle("PEGTech — Web, Mobile, AI Video & Digital Services", "Web applications, mobile apps, AI solutions, AI-assisted video production, and digital services for growing businesses.");

  return (
    <div className="relative overflow-hidden">
        {/* Hero */}
        <section className="home-hero relative pt-16 pb-24 lg:pt-20 lg:pb-32 overflow-hidden">
          <HeroVideoBackground />
          <GlowBackground variant="hero" />
          <Container className="relative">
            <SectionHeader>
              <Badge variant="default" className="mb-6 inline-block reveal-up uppercase tracking-widest" style={{ animationDelay: "0.1s" }}>
                Nigeria-based digital services team
              </Badge>
              <h1 className="text-balance reveal-up" style={{ animationDelay: "0.2s" }}>
                <span className="text-gradient">Build smarter.</span>
                <br />
                Grow faster.
              </h1>
              <p className="mt-6 text-lg text-gray-400 max-w-2xl mx-auto leading-relaxed reveal-up" style={{ animationDelay: "0.3s" }}>
                Web applications, mobile apps, AI solutions, digital marketing, and AI-assisted video production —
                scoped for growing businesses from planning through delivery.
              </p>
            </SectionHeader>

            <div className="mt-10 flex flex-col sm:flex-row gap-4 justify-center reveal-up" style={{ animationDelay: "0.4s" }}>
              <Link
                to="/services"
                className="btn-primary text-base px-8 py-4 w-full sm:w-auto"
              >
                View Our Services <ArrowRight size={18} />
              </Link>
              <Link
                to="/book"
                className="btn-outline text-base px-8 py-4 w-full sm:w-auto"
              >
                Request a Consultation
              </Link>
            </div>

            {/* Product screenshot in browser frame */}
            <div className="mt-20 max-w-4xl mx-auto reveal-up" style={{ animationDelay: "0.5s" }}>
              <BrowserFrame
                src={dashboardIllustration}
                alt="Illustrative PEGTech dashboard mockup with sample enquiries, bookings, and application records"
                url="app.pegtech.co · illustrative mockup"
              />
              <p className="mt-3 text-center text-xs text-slate-500">
                Illustrative interface only; records and counts are fictional sample data, not live client information.
              </p>
            </div>

          </Container>
        </section>

        {/* Services Preview */}
        <section className="py-24 border-y border-white/10">
          <Container>
            <SectionHeader>
              <Badge className="mb-4 inline-block">Our Expertise</Badge>
              <h2 className="text-balance">Digital services to support your growth</h2>
              <p className="mt-4 text-lg text-gray-400">
                Web, mobile, AI, video, marketing, design, and consulting services scoped to
                the needs of each business and engagement.
              </p>
            </SectionHeader>

            <div className="mt-16 grid md:grid-cols-3 gap-6">
              {HOME_SERVICES.map((s, i) => (
                <Card
                  key={s.id}
                  hover
                  padding="lg"
                  className="group reveal-up"
                  style={{ animationDelay: `${0.5 + i * 0.1}s` }}
                >
                  <ServicePhoto serviceId={s.id} icon={s.icon} className="h-36 md:h-40" />
                  <h3 className="text-xl font-bold text-white mb-3">{s.name}</h3>
                  <p className="text-sm text-gray-400 mb-6">{s.desc}</p>
                  <Link
                    to="/services"
                    className="text-gemini-blue text-sm font-medium hover:underline flex items-center gap-1 group-hover:text-gemini-pink transition-colors"
                  >
                    Learn more <ArrowRight size={16} />
                  </Link>
                </Card>
              ))}
            </div>
          </Container>
        </section>

        {/* Features */}
        <Section inverse py={32}>
          <Container>
            <SectionHeader className="text-left">
              <Badge className="mb-4 inline-block">Practical AI</Badge>
              <h2 className="text-balance mb-4">We use AI when it solves the right problem.</h2>
              <p className="text-lg text-gray-400">
                We explore automation and AI where they fit your goals, data, and workflow—
                without forcing them into every project.
              </p>
            </SectionHeader>

            <div className="grid md:grid-cols-4 gap-6">
              {FEATURES.map((f, i) => (
                <Card key={f.title} padding="lg" className="reveal-up" style={{ animationDelay: `${0.2 + i * 0.1}s` }}>
                  <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-gemini-blue/20 via-gemini-purple/20 to-gemini-pink/20 flex items-center justify-center text-gemini-purple mb-5">
                    <f.icon size={24} />
                  </div>
                  <h3 className="text-lg font-bold text-white mb-3">{f.title}</h3>
                  <p className="text-sm text-gray-400">{f.desc}</p>
                  {f.link && (
                    <Link
                      to={f.link}
                      className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-gemini-purple hover:text-gemini-pink transition-colors"
                    >
                      {f.linkLabel} <ArrowRight size={14} />
                    </Link>
                  )}
                </Card>
              ))}
            </div>
          </Container>
        </Section>

        {/* Selected projects preview */}
        <section className="py-24">
          <Container>
            <SectionHeader>
              <Badge className="mb-4 inline-block">Selected Projects</Badge>
              <h2 className="text-balance">Work we're proud of</h2>
              <p className="mt-4 text-lg text-gray-400">
                A selection of digital experiences and creative work for our clients.
              </p>
            </SectionHeader>

            <div className="mt-16 grid gap-6 md:grid-cols-2 xl:grid-cols-3">
              {HOME_PROJECTS.map((project, index) => (
                <div key={project.id} className="reveal-up" style={{ animationDelay: `${0.3 + index * 0.1}s` }}>
                  <ProjectCard project={project} />
                </div>
              ))}
            </div>

            <div className="mt-12 text-center">
              <Link to="/work" className="btn-outline">
                Browse all projects <ArrowRight size={16} />
              </Link>
            </div>
          </Container>
        </section>

        {/* CTA */}
        <section className="py-24">
          <Container>
            <Card className="glass-card border-white/15 p-12 md:p-20 text-center shadow-2xl shadow-gemini-purple/10">
              <h2 className="text-3xl md:text-4xl font-bold text-white mb-4">
                Ready to grow your business?
              </h2>
              <p className="text-gray-400 mb-8 max-w-xl mx-auto">
                Request a discovery call to discuss your current setup, goals, and possible
                next steps. A call request is not confirmed until PEGTech responds.
              </p>
              <Link
                to="/book"
                className="btn-primary text-base px-8 py-4 w-full sm:w-auto"
              >
                Request a Discovery Call
              </Link>
            </Card>
          </Container>
        </section>
    </div>
  );
}
