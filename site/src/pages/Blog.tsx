/** Blog landing page — avoids showing dated placeholder posts or inactive subscribe controls. */
import { Link } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { Card } from "../components/Card";
import { Container, SectionHeader } from "../components/Section";
import { Badge } from "../components/Badge";
import { GlowBackground } from "../components/GlowBackground";
import { ArrowRight, BookOpen } from "lucide-react";

export function Blog() {
  useTitle("Insights — PEGTech");

  return (
    <div className="relative overflow-hidden py-24">
      <GlowBackground />
      <Container className="relative">
        <SectionHeader>
          <Badge variant="accent" className="mb-4 inline-block">Insights</Badge>
          <h1 className="text-balance"><span className="text-gradient">Ideas for growing online</span></h1>
          <p className="mt-4 text-lg text-gray-400 max-w-2xl">
            New articles are planned. For now, explore our work or contact the team.
          </p>
        </SectionHeader>

        <Card padding="lg" className="mx-auto mt-14 max-w-2xl text-center">
          <BookOpen size={30} className="mx-auto text-gemini-blue" aria-hidden="true" />
          <h2 className="mt-4 text-xl font-bold text-white">No published articles yet</h2>
          <p className="mt-2 text-gray-400">
            We don't have published articles yet. In the meantime, explore our work or tell us what you are building.
          </p>
          <div className="mt-6 flex flex-col justify-center gap-3 sm:flex-row">
            <Link to="/work" className="btn-outline px-5 py-3">Explore our work <ArrowRight size={16} /></Link>
            <Link to="/contact" className="btn-primary px-5 py-3">Talk to PEGTech</Link>
          </div>
        </Card>
      </Container>
    </div>
  );
}
