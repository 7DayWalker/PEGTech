import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const siteDir = path.resolve(scriptDir, "..");
const distDir = path.join(siteDir, "dist");
const routes = JSON.parse(await readFile(path.join(siteDir, "src/lib/seoRoutes.json"), "utf8"));
const baseHtml = await readFile(path.join(distDir, "index.html"), "utf8");
const origin = "https://pegtech.co";

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function setMeta(html, attribute, key, content) {
  const safeKey = key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const tagPattern = new RegExp(`<meta\\b(?=[^>]*\\b${attribute}="${safeKey}")[^>]*>`, "i");
  const current = html.match(tagPattern)?.[0];
  if (current) {
    const next = /\bcontent="[^"]*"/i.test(current)
      ? current.replace(/\bcontent="[^"]*"/i, `content="${escapeHtml(content)}"`)
      : current.replace(/\s*\/?\s*>$/, ` content="${escapeHtml(content)}" />`);
    return html.replace(current, next);
  }
  return html.replace("</head>", `  <meta ${attribute}="${escapeHtml(key)}" content="${escapeHtml(content)}" />\n  </head>`);
}

function setCanonical(html, href) {
  const tagPattern = /<link\b(?=[^>]*\brel="canonical")[^>]*>/i;
  const current = html.match(tagPattern)?.[0];
  const next = current
    ? current.replace(/\bhref="[^"]*"/i, `href="${escapeHtml(href)}"`)
    : `<link rel="canonical" href="${escapeHtml(href)}" />`;
  return current ? html.replace(current, next) : html.replace("</head>", `  ${next}\n  </head>`);
}

let written = 0;
for (const [route, meta] of Object.entries(routes)) {
  if (route === "/") continue;
  const canonicalUrl = new URL(route, origin).toString();
  let html = baseHtml.replace(/<title>[\s\S]*?<\/title>/i, `<title>${escapeHtml(meta.title)}</title>`);
  html = setMeta(html, "name", "description", meta.description);
  html = setMeta(html, "name", "robots", meta.noIndex ? "noindex, nofollow" : "index, follow");
  html = setMeta(html, "property", "og:type", "website");
  html = setMeta(html, "property", "og:site_name", "PEGTech");
  html = setMeta(html, "property", "og:title", meta.title);
  html = setMeta(html, "property", "og:description", meta.description);
  html = setMeta(html, "property", "og:url", canonicalUrl);
  html = setMeta(html, "property", "og:image", `${origin}/og-image.jpg`);
  html = setMeta(html, "name", "twitter:card", "summary_large_image");
  html = setMeta(html, "name", "twitter:title", meta.title);
  html = setMeta(html, "name", "twitter:description", meta.description);
  html = setMeta(html, "name", "twitter:image", `${origin}/og-image.jpg`);
  html = setCanonical(html, canonicalUrl);

  const output = path.join(distDir, route.slice(1), "index.html");
  await mkdir(path.dirname(output), { recursive: true });
  await writeFile(output, html, "utf8");
  written += 1;
}

console.log(`Generated route-specific SEO metadata for ${written} route paths.`);
