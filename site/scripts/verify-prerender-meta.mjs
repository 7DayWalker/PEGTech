import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const siteDir = path.resolve(scriptDir, "..");
const distDir = path.join(siteDir, "dist");
const routes = JSON.parse(await readFile(path.join(siteDir, "src/lib/seoRoutes.json"), "utf8"));
const origin = "https://pegtech.co";

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function getMeta(html, attribute, key) {
  const safeKey = key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const pattern = new RegExp(`<meta\\b(?=[^>]*\\b${attribute}="${safeKey}")[^>]*\\bcontent="([^"]*)"[^>]*>`, "i");
  return html.match(pattern)?.[1] ?? null;
}

function assertEqual(route, label, actual, expected) {
  if (actual !== expected) {
    throw new Error(`${route}: expected ${label}=${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  }
}

let checked = 0;
for (const [route, meta] of Object.entries(routes)) {
  const file = route === "/"
    ? path.join(distDir, "index.html")
    : path.join(distDir, route.slice(1), "index.html");
  const html = await readFile(file, "utf8");
  const canonicalUrl = new URL(route, origin).toString();
  const title = html.match(/<title>([\s\S]*?)<\/title>/i)?.[1] ?? null;
  const canonical = html.match(/<link\b(?=[^>]*\brel="canonical")[^>]*\bhref="([^"]*)"[^>]*>/i)?.[1] ?? null;

  assertEqual(route, "title", title, escapeHtml(meta.title));
  assertEqual(route, "description", getMeta(html, "name", "description"), escapeHtml(meta.description));
  assertEqual(route, "robots", getMeta(html, "name", "robots"), meta.noIndex ? "noindex, nofollow" : "index, follow");
  assertEqual(route, "canonical", canonical, canonicalUrl);
  assertEqual(route, "og:title", getMeta(html, "property", "og:title"), escapeHtml(meta.title));
  assertEqual(route, "og:description", getMeta(html, "property", "og:description"), escapeHtml(meta.description));
  assertEqual(route, "og:url", getMeta(html, "property", "og:url"), escapeHtml(canonicalUrl));
  assertEqual(route, "og:image", getMeta(html, "property", "og:image"), `${origin}/og-image.jpg`);
  assertEqual(route, "twitter:card", getMeta(html, "name", "twitter:card"), "summary_large_image");
  assertEqual(route, "twitter:title", getMeta(html, "name", "twitter:title"), escapeHtml(meta.title));
  assertEqual(route, "twitter:description", getMeta(html, "name", "twitter:description"), escapeHtml(meta.description));
  assertEqual(route, "twitter:image", getMeta(html, "name", "twitter:image"), `${origin}/og-image.jpg`);
  checked += 1;
}

console.log(`Verified route metadata for ${checked} prerendered paths.`);
