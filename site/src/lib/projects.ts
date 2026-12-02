import agroDevelopersImage from "../assets/projects/agro-developers.webp";
import avmStudioImage from "../assets/projects/avm-studio.webp";
import cxProsImage from "../assets/projects/cx-pros.webp";
import goldKillerImage from "../assets/projects/gold-killer.svg";
import kingstarworldImage from "../assets/projects/kingstarworld.webp";
import papilloFoodsImage from "../assets/projects/papillo-foods.webp";
import royalviewGlobalImage from "../assets/projects/royalview-global.webp";
import swiftFxImage from "../assets/projects/swift-fx.webp";

export type ProjectLink = {
  label: string;
  href: string;
};

export type Project = {
  id: string;
  title: string;
  category: string;
  description: string;
  image: string;
  imageAlt: string;
  links: ProjectLink[];
  status?: string;
};

export const PROJECTS: Project[] = [
  {
    id: "swift-fx",
    title: "Swift FX",
    category: "Fintech · Website & mobile app",
    description:
      "A forex experience spanning a public website and mobile app, with signals, AI market analysis, and trading education.",
    image: swiftFxImage,
    imageAlt: "Swift FX app landing page with mobile app previews and feature highlights.",
    links: [
      { label: "Website", href: "https://swiftfx.online/" },
      { label: "App", href: "https://swiftfx.online/app/" },
      {
        label: "App Store",
        href: "https://apps.apple.com/us/app/swift-fx-signals/id6759536578",
      },
    ],
  },
  {
    id: "the-cx-pros",
    title: "The CX Pros",
    category: "Website · Customer & revenue operations",
    description:
      "A website for managed customer and revenue operations, covering campaigns, revenue audits, and AI-supported workflows.",
    image: cxProsImage,
    imageAlt: "The CX Pros website, with its customer and revenue operations message and team imagery.",
    links: [{ label: "Website", href: "https://thecxpros.co/" }],
  },
  {
    id: "kingstarworld",
    title: "Kingstarworld",
    category: "Website · Music & creative services",
    description:
      "A website for a music organization and studio, featuring production, promotion, live programming, and training.",
    image: kingstarworldImage,
    imageAlt: "Kingstarworld website featuring its music production studio and creative programming.",
    links: [{ label: "Website", href: "https://kingstarworld.com/" }],
  },
  {
    id: "papillo-foods",
    title: "Papillo Foods",
    category: "Brand identity · Packaging · Web design",
    description:
      "Brand and web design for PAPILLŌ Fortified Pap, with the packaging system shown across 1 kg, 3 kg, and 5 kg formats.",
    image: papilloFoodsImage,
    imageAlt: "Presentation mockup of Papillo Fortified Pap packaging in 1 kg, 3 kg, and 5 kg sizes, using the supplied labels.",
    links: [],
    status: "Online store in progress",
  },
  {
    id: "agro-developers",
    title: "Agro Developers",
    category: "Website · Agriculture",
    description:
      "A website for an agricultural development company focused on structured farming projects, land development, and investment opportunities.",
    image: agroDevelopersImage,
    imageAlt: "Agro Developers website showing an agricultural market scene and the company's farming focus.",
    links: [{ label: "Website", href: "https://agrodevelopers.ng/" }],
  },
  {
    id: "royalview-global",
    title: "Royalview Global",
    category: "Website · Architecture & interiors",
    description:
      "A visual portfolio for residential and commercial interiors, centered on architecture, light, materials, and featured spaces.",
    image: royalviewGlobalImage,
    imageAlt: "Royalview Global interior design website, showing a warm residential living space.",
    links: [{ label: "Project gallery", href: "https://royalviewglobal.ng/projects/" }],
  },
  {
    id: "avm-studio",
    title: "AVM Studio",
    category: "Agentic AI · Media tools",
    description:
      "An AI agent for video, audio, and other media tasks, presented through an interface for creative workflows.",
    image: avmStudioImage,
    imageAlt: "AVM Studio media interface showing creative tools for video, audio, images, and related workflows.",
    links: [],
  },
  {
    id: "gold-killer",
    title: "Gold Killer Project",
    category: "Agentic AI · Trading",
    description: "An agentic AI trading bot project.",
    image: goldKillerImage,
    imageAlt: "Original gold-on-black illustrative artwork for the Gold Killer agentic AI trading bot project; not a product screenshot.",
    links: [],
  },
];

export const HOME_PROJECTS = ["swift-fx", "royalview-global", "kingstarworld"].flatMap((id) => {
  const project = PROJECTS.find((item) => item.id === id);
  return project ? [project] : [];
});
