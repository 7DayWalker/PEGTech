/** Work page — real project portfolio with verified links and supplied visuals. */
import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { Card } from "../components/Card";
import { Container, SectionHeader } from "../components/Section";
import { Badge } from "../components/Badge";
import { GlowBackground } from "../components/GlowBackground";
import { ProjectCard } from "../components/ProjectCard";
import { PROJECTS } from "../lib/projects";

export function Work() {
  useTitle("Our Work — PEGTech");

  return (
    <div className="relative overflow-hidden py-24">
      <GlowBackground />
      <Container className="relative">
        <SectionHeader>
          <Badge variant="accent" className="mb-4 inline-block reveal-up" style={{ animationDelay: "0.1s" }}>
            Selected Projects
          </Badge>
          <h1 className="text-balance reveal-up" style={{ animationDelay: "0.2s" }}>
            <span className="text-gradient">Our Work</span>
          </h1>
          <p className="mt-4 text-lg text-gray-400 reveal-up" style={{ animationDelay: "0.3s" }}>
            Eight projects across digital experiences, brand design, and AI — with links to live work where available.
          </p>
        </SectionHeader>

        <div className="grid items-stretch gap-6 md:grid-cols-2 xl:grid-cols-3">
          {PROJECTS.map((project, index) => (
            <div
              key={project.id}
              className="reveal-up h-full"
              style={{ animationDelay: `${0.1 + index * 0.07}s` }}
            >
              <ProjectCard project={project} />
            </div>
          ))}
        </div>

        <Card className="glass-card mt-20 flex flex-col items-center gap-6 p-8 text-center md:flex-row md:justify-between md:p-10 md:text-left">
          <div>
            <h2 className="mb-2 text-2xl font-bold text-white">Have a project in mind?</h2>
            <p className="max-w-2xl text-gray-400">
              Tell us what you are building, and we can talk through a practical next step.
            </p>
          </div>
          <Link to="/contact" className="btn-primary shrink-0">
            Start a conversation <ArrowRight size={16} />
          </Link>
        </Card>
      </Container>
    </div>
  );
}
