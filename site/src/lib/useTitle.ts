/** Sets route-specific browser title and search/social metadata for the SPA. */
import { useEffect } from "react";
import seoRoutes from "./seoRoutes.json";

const DEFAULT_DESCRIPTION = "PEGTech builds web applications, mobile apps, AI solutions, AI-assisted promotional videos, and digital experiences for growing businesses.";
const NO_INDEX_PREFIXES = ["/admin"];

function ensureMeta(selector: string, attribute: "name" | "property", key: string, content: string) {
  let element = document.head.querySelector<HTMLMetaElement>(selector);
  if (!element) {
    element = document.createElement("meta");
    element.setAttribute(attribute, key);
    document.head.appendChild(element);
  }
  element.content = content;
}

export function useTitle(title: string, description?: string) {
  useEffect(() => {
    const path = window.location.pathname;
    const routeMeta = (seoRoutes as Record<string, { description?: string; noIndex?: boolean }>)[path];
    const pageDescription = description || routeMeta?.description || DEFAULT_DESCRIPTION;
    const noIndex = !!routeMeta?.noIndex || NO_INDEX_PREFIXES.some((prefix) => path === prefix || path.startsWith(`${prefix}/`));
    const canonicalUrl = new URL(path, window.location.origin).toString();

    document.title = title;
    ensureMeta('meta[name="description"]', "name", "description", pageDescription);
    ensureMeta('meta[name="robots"]', "name", "robots", noIndex ? "noindex, nofollow" : "index, follow");
    ensureMeta('meta[property="og:type"]', "property", "og:type", "website");
    ensureMeta('meta[property="og:title"]', "property", "og:title", title);
    ensureMeta('meta[property="og:description"]', "property", "og:description", pageDescription);
    ensureMeta('meta[property="og:url"]', "property", "og:url", canonicalUrl);
    ensureMeta('meta[name="twitter:card"]', "name", "twitter:card", "summary_large_image");
    ensureMeta('meta[name="twitter:title"]', "name", "twitter:title", title);
    ensureMeta('meta[name="twitter:description"]', "name", "twitter:description", pageDescription);

    let canonical = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
    if (!canonical) {
      canonical = document.createElement("link");
      canonical.rel = "canonical";
      document.head.appendChild(canonical);
    }
    canonical.href = canonicalUrl;
  }, [title, description]);
}
