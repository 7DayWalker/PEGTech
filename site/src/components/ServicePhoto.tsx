import type { ElementType } from "react";
import pegtechIconMark from "../assets/brand/pegtech-icon-mark.png";
import chatgptMark from "../assets/services/provider-logos/chatgpt-openai-mark.svg";
import claudeMark from "../assets/services/provider-logos/claude.svg";
import geminiMark from "../assets/services/provider-logos/gemini.svg";
import { SERVICE_VISUALS, type ServiceId } from "../lib/serviceVisuals";

type ServicePhotoProps = {
  serviceId: ServiceId;
  icon: ElementType;
  className?: string;
};

const AI_TOOL_MARKS = [
  { name: "Claude", src: claudeMark },
  { name: "Gemini", src: geminiMark },
  { name: "ChatGPT", src: chatgptMark },
] as const;

/** Shared photo header used by the Home and Services service cards. */
export function ServicePhoto({ serviceId, icon: Icon, className = "" }: ServicePhotoProps) {
  const visual = SERVICE_VISUALS[serviceId];

  return (
    <div className={`relative -mx-8 -mt-8 mb-6 overflow-hidden rounded-t-3xl border-b border-white/10 ${className}`}>
      <img
        src={visual.src}
        alt={visual.alt}
        loading="lazy"
        decoding="async"
        style={{ objectPosition: visual.objectPosition ?? "center" }}
        className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-[1.04]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-black/10"
      />
      {serviceId === "design" ? (
        <div
          role="img"
          aria-label="PEGTech brand sample with its official logo and signature colors"
          className="absolute bottom-3 left-4 flex items-center gap-2 rounded-xl border border-white/20 bg-black/70 px-2.5 py-2 shadow-lg backdrop-blur-md"
        >
          <img src={pegtechIconMark} alt="" className="h-7 w-7 object-contain" />
          <div className="pr-1">
            <p className="text-[11px] font-bold tracking-wide text-white">PEGTech</p>
            <div className="mt-1 flex gap-1.5" aria-hidden="true">
              <span className="h-1.5 w-6 rounded-full bg-[#0B4FD8]" />
              <span className="h-1.5 w-6 rounded-full bg-[#BF0707]" />
            </div>
          </div>
        </div>
      ) : serviceId === "ai" ? (
        <div
          role="group"
          aria-label="AI tool references: Claude, Gemini, and ChatGPT"
          className="absolute bottom-3 left-4 flex items-center gap-2 rounded-xl border border-white/20 bg-black/75 px-2.5 py-2 shadow-lg backdrop-blur-md"
        >
          {AI_TOOL_MARKS.map((tool) => (
            <span key={tool.name} className="flex items-center gap-1.5">
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white p-0.5">
                <img src={tool.src} alt="" aria-hidden="true" className="h-3.5 w-3.5 object-contain" />
              </span>
              <span className="text-[10px] font-semibold leading-none text-white">{tool.name}</span>
            </span>
          ))}
        </div>
      ) : (
        <span
          aria-hidden="true"
          className="absolute bottom-3 left-4 flex h-10 w-10 items-center justify-center rounded-xl border border-white/20 bg-black/55 text-gemini-blue shadow-lg backdrop-blur-md"
        >
          <Icon size={19} />
        </span>
      )}
    </div>
  );
}
