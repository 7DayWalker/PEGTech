/** About page — company story, mission, values. */
import { Link } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { Card } from "../components/Card";
import { Section, Container, SectionHeader } from "../components/Section";
import { Badge } from "../components/Badge";
import { GlowBackground } from "../components/GlowBackground";
import { ArrowRight, Users, ShieldCheck, Clock, Globe } from "lucide-react";

export function About() {
  useTitle("About — PEGTech");

  const values = [
    {
      title: "Remote collaboration",
      desc: "Projects can be scoped for teams across time zones, with working arrangements agreed up front.",
      icon: Globe,
    },
    {
      title: "WhatsApp workflows",
      desc: "We can plan WhatsApp-based customer flows around your provider setup and approved use case.",
      icon: Clock,
    },
    {
      title: "Practical AI",
      desc: "We consider automation and AI when they fit the problem, data, and operating needs.",
      icon: ShieldCheck,
    },
    {
      title: "Security-minded planning",
      desc: "We discuss data handling, access, and applicable privacy requirements during project planning.",
      icon: ShieldCheck,
    },
  ];

  return (
    <div className="relative overflow-hidden py-24">
        <GlowBackground variant="hero" />
        <Container className="relative">
          {/* Hero */}
          <section className="text-center mb-24">
            <Badge variant="accent" className="mb-4 inline-block reveal-up" style={{ animationDelay: "0.1s" }}>About Us</Badge>
            <h1 className="text-balance reveal-up" style={{ animationDelay: "0.2s" }}>
              <span className="text-gradient">Who We Are</span>
            </h1>
            <p className="mt-6 text-lg text-gray-400 max-w-2xl mx-auto leading-relaxed reveal-up" style={{ animationDelay: "0.3s" }}>
              PEGTech is a digital agency helping businesses build web
              applications, mobile apps, AI solutions, and digital marketing campaigns
              scoped around each business's goals.
            </p>
          </section>

          {/* Mission */}
          <Section className="py-16">
            <Container>
              <div className="grid md:grid-cols-2 gap-12 items-center">
                <div>
                  <h2 className="text-3xl font-bold text-white mb-6">
                    Helping businesses build for their markets
                  </h2>
                  <p className="text-gray-400 mb-6 leading-relaxed">
                    We believe that great digital products shouldn't be reserved for big
                    corporations with massive budgets. Whether you're growing a retail
                    business, consultancy, or startup, we build tools that help you grow.
                  </p>
                  <p className="text-gray-400 mb-8 leading-relaxed">
                    We aim to align technical decisions and design choices with the
                    business goals agreed for each project.
                  </p>
                  <Link
                    to="/contact"
                    className="btn-primary"
                  >
                    Start a Conversation <ArrowRight size={16} />
                  </Link>
                </div>
                <Card padding="lg">
                  <div className="flex items-center gap-3 mb-6">
                    <Users size={24} className="text-gemini-blue" />
                    <h3 className="text-xl font-bold text-white">Our Mission</h3>
                  </div>
                  <p className="text-gray-400 leading-relaxed">
                    To partner with growth-minded businesses and build practical
                    digital solutions for their needs.
                  </p>
                </Card>
              </div>
            </Container>
          </Section>

          {/* Values */}
          <Section inverse py={32}>
            <Container>
              <SectionHeader>
                <Badge variant="accent" className="mb-4 inline-block">Our Values</Badge>
                <h2 className="text-balance">What guides us</h2>
              </SectionHeader>

              <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-6">
                {values.map((v) => (
                  <Card key={v.title} padding="lg" className="text-center">
                    <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-gemini-blue/20 via-gemini-purple/20 to-gemini-pink/20 flex items-center justify-center text-gemini-purple mx-auto mb-5">
                      <v.icon size={24} />
                    </div>
                    <h3 className="text-lg font-bold text-white mb-3">{v.title}</h3>
                    <p className="text-sm text-gray-400">{v.desc}</p>
                  </Card>
                ))}
              </div>
            </Container>
          </Section>

          {/* CTA */}
          <section className="py-24">
            <Container>
              <Card className="glass-card border-white/15 p-12 text-center shadow-2xl shadow-gemini-purple/10">
                <h2 className="text-3xl font-bold text-white mb-4">
                  Let's build something great together
                </h2>
                <p className="text-gray-400 mb-8 max-w-lg mx-auto">
                  Tell us about your project and what you'd like to build.
                </p>
                <Link
                  to="/contact"
                  className="btn-primary text-base px-8 py-4 w-full sm:w-auto"
                >
                  Get in Touch
                </Link>
              </Card>
            </Container>
          </section>
        </Container>
      </div>
  );
}
