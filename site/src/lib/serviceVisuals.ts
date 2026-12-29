import webDevelopment from "../assets/services/web-development.jpg";
import mobileApps from "../assets/services/mobile-apps.jpg";
import aiAutomation from "../assets/services/ai-automation.jpg";
import digitalMarketing from "../assets/services/digital-marketing.jpg";
import aiVideoProduction from "../assets/services/ai-video-production.jpg";
import brandDesign from "../assets/services/brand-design.jpg";
import techConsulting from "../assets/services/tech-consulting.jpg";

export type ServiceId = "web" | "app" | "ai" | "marketing" | "video" | "design" | "consulting";

type ServiceVisual = {
  src: string;
  alt: string;
  objectPosition?: string;
};

export const SERVICE_VISUALS: Record<ServiceId, ServiceVisual> = {
  web: {
    src: webDevelopment,
    alt: "Developer's hands typing code on a laptop.",
  },
  app: {
    src: mobileApps,
    alt: "A person holding a smartphone with a colorful app library on screen.",
  },
  ai: {
    src: aiAutomation,
    alt: "A person using a laptop with the ChatGPT interface open on screen.",
    objectPosition: "50% 40%",
  },
  marketing: {
    src: digitalMarketing,
    alt: "Illustrative Meta Ads Manager campaigns dashboard in a blue product setting.",
    objectPosition: "20% 50%",
  },
  video: {
    src: aiVideoProduction,
    alt: "Cinematic commercial scene with an unbranded coffee product being filmed in a compact studio.",
  },
  design: {
    src: brandDesign,
    alt: "Red and blue color swatches arranged on a designer's dark workspace.",
  },
  consulting: {
    src: techConsulting,
    alt: "A team discussing strategy around a meeting table.",
  },
};
