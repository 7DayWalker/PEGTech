/** FAQ page — common questions answered. */
import { Link } from "react-router-dom";
import { useTitle } from "../lib/useTitle";
import { Card } from "../components/Card";
import { Container, SectionHeader } from "../components/Section";
import { Badge } from "../components/Badge";
import { GlowBackground } from "../components/GlowBackground";
import { ChevronDown, ArrowRight } from "lucide-react";
import { useState } from "react";

const FAQS = [
  {
    q: "What services does PEGTech offer?",
    a: "PEGTech works on web applications, mobile apps, AI solutions, AI-assisted video production, digital marketing, brand and design, and technology consulting. The specific scope is agreed for each engagement.",
  },
  {
    q: "How long does a typical project take?",
    a: "Timelines depend on scope, complexity, and project requirements. We outline a proposed schedule in the project proposal after discussing the work.",
  },
  {
    q: "Do you work with startups?",
    a: "We can discuss projects with startups, from early product planning through implementation. Scope and fit depend on your goals and requirements.",
  },
  {
    q: "What is your pricing model?",
    a: "Fees depend on the agreed scope. The written proposal or agreement sets out fees, payment milestones, and any ongoing support for that engagement.",
  },
  {
    q: "Can you work with international clients?",
    a: "We can discuss remote delivery with teams across time zones. Communication channels and working arrangements depend on the project and your preferences.",
  },
  {
    q: "Can you build WhatsApp-based customer workflows?",
    a: "We can scope WhatsApp as part of a digital project. Available features and messaging eligibility depend on your provider account, approved setup, and use case.",
  },
  {
    q: "Can you help with email marketing and opt-out flows?",
    a: "We can discuss campaign setup and unsubscribe flows. Requirements depend on your audience, provider, and jurisdiction, so we do not make blanket legal-compliance guarantees; seek qualified legal advice for your obligations.",
  },
  {
    q: "Do you offer ongoing support after launch?",
    a: "Ongoing maintenance or support can be discussed and included in a written agreement where it fits the project.",
  },
];

export function FAQ() {
  useTitle("FAQ — PEGTech");
  const [openIds, setOpenIds] = useState<Set<string>>(new Set());

  const toggle = (id: string) => {
    setOpenIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  return (
    <div className="relative overflow-hidden py-24">
        <GlowBackground />
        <Container className="relative">
          <SectionHeader>
            <Badge variant="accent" className="mb-4 inline-block">Frequently Asked Questions</Badge>
            <h1 className="text-balance"><span className="text-gradient">FAQ</span></h1>
            <p className="mt-4 text-lg text-gray-400 max-w-2xl">
              Everything you need to know about working with PEGTech.
            </p>
          </SectionHeader>

          <div className="mt-16 max-w-3xl mx-auto space-y-4">
            {FAQS.map((faq, index) => {
              const isOpen = openIds.has(faq.q);
              const answerId = `faq-answer-${index}`;
              return (
                <Card key={faq.q} hover padding="none" className="group overflow-hidden">
                  <h3>
                    <button
                      type="button"
                      aria-expanded={isOpen}
                      aria-controls={answerId}
                      onClick={() => toggle(faq.q)}
                      className="flex w-full items-center justify-between gap-4 p-6 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gemini-purple/70"
                    >
                      <span className="text-lg font-bold text-white group-hover:text-gemini-blue transition-colors">
                        {faq.q}
                      </span>
                      <ChevronDown
                        size={20}
                        aria-hidden="true"
                        className={`shrink-0 transition-transform duration-200 ${isOpen ? "rotate-180" : ""} text-gray-400 group-hover:text-gemini-blue`}
                      />
                    </button>
                  </h3>
                  <div id={answerId} hidden={!isOpen} className="mx-6 mb-6 border-t border-white/10 pt-4">
                    <p className="text-gray-400 text-sm leading-relaxed">{faq.a}</p>
                  </div>
                </Card>
              );
            })}
          </div>

          <div className="mt-20 text-center">
            <Badge variant="accent" className="mb-4 inline-block">Still have questions?</Badge>
            <h2 className="text-2xl font-bold text-white mb-6">
              Let's talk directly
            </h2>
            <div className="flex flex-col sm:flex-row gap-4 justify-center">
              <Link
                to="/book"
                className="btn-primary text-base px-8 py-4 w-full sm:w-auto"
              >
                Request a Call
              </Link>
              <a
                href="mailto:hello@pegtech.co"
                className="btn-outline text-base px-8 py-4 w-full sm:w-auto"
              >
                Email Us <ArrowRight size={16} />
              </a>
            </div>
          </div>
        </Container>
      </div>
  );
}
