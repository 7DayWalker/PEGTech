/** Portfolio card shared by the homepage and the full work page. */
import { ArrowRight, ArrowUpRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Card } from "./Card";
import { Badge } from "./Badge";
import type { Project } from "../lib/projects";

type ProjectCardProps = {
  project: Project;
};

export function ProjectCard({ project }: ProjectCardProps) {
  return (
    <Card
      hover
      padding="none"
      className="group flex h-full flex-col overflow-hidden"
    >
      <div className="relative aspect-[8/5] overflow-hidden bg-dark-800">
        <img
          src={project.image}
          alt={project.imageAlt}
          loading="lazy"
          className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.035]"
        />
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/25 via-transparent to-black/5" />
        {project.status && (
          <span className="absolute right-4 top-4 inline-flex items-center gap-2 rounded-full border border-amber-200/25 bg-black/65 px-3 py-1.5 text-xs font-semibold text-amber-100 shadow-lg backdrop-blur-md">
            <span className="h-1.5 w-1.5 rounded-full bg-amber-300" />
            {project.status}
          </span>
        )}
      </div>

      <div className="flex flex-1 flex-col p-6">
        <div className="mb-3">
          <Badge className="max-w-full whitespace-normal text-left leading-snug">
            {project.category}
          </Badge>
        </div>
        <h3 className="mb-2 text-xl font-bold text-white transition-colors group-hover:text-gemini-blue">
          {project.title}
        </h3>
        <p className="mb-6 flex-1 text-sm leading-relaxed text-gray-400">
          {project.description}
        </p>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-white/10 pt-4">
          {project.links.length > 0 ? (
            project.links.map((projectLink) => (
              <a
                key={projectLink.href}
                href={projectLink.href}
                target="_blank"
                rel="noreferrer"
                aria-label={`${projectLink.label} — ${project.title} (opens in a new tab)`}
                className="inline-flex items-center gap-1.5 text-sm font-semibold text-gemini-blue transition-colors hover:text-white"
              >
                {projectLink.label}
                <ArrowUpRight size={15} aria-hidden="true" />
              </a>
            ))
          ) : (
            <Link
              to="/contact"
              className="inline-flex items-center gap-1.5 text-sm font-semibold text-gemini-blue transition-colors hover:text-white"
            >
              Ask about this project
              <ArrowRight size={15} aria-hidden="true" />
            </Link>
          )}
        </div>
      </div>
    </Card>
  );
}
