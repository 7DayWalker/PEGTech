/** Optional, first-party conversion events. Nothing is sent before consent. */
import { API_BASE } from "./api";

export type ConversionEventName =
  | "service_cta_click"
  | "contact_page_view"
  | "booking_page_view"
  | "contact_success"
  | "booking_success";

export type AnalyticsConsent = "granted" | "denied";

const CONSENT_KEY = "pegtech-analytics-consent";
const SESSION_KEY = "pegtech-analytics-session";

const EVENT_PATHS: Record<ConversionEventName, string> = {
  service_cta_click: "/services",
  contact_page_view: "/contact",
  booking_page_view: "/book",
  contact_success: "/contact",
  booking_success: "/book",
};

export function readAnalyticsConsent(): AnalyticsConsent | null {
  try {
    const value = window.localStorage.getItem(CONSENT_KEY);
    return value === "granted" || value === "denied" ? value : null;
  } catch {
    return null;
  }
}

export function saveAnalyticsConsent(consent: AnalyticsConsent): void {
  try {
    window.localStorage.setItem(CONSENT_KEY, consent);
    if (consent === "denied") {
      window.sessionStorage.removeItem(SESSION_KEY);
    }
  } catch {
    // Tracking remains disabled if browser storage is unavailable.
  }
}

export function clearAnalyticsConsent(): void {
  try {
    window.localStorage.removeItem(CONSENT_KEY);
    window.sessionStorage.removeItem(SESSION_KEY);
  } catch {
    // Tracking remains disabled if browser storage is unavailable.
  }
}

function getSessionId(): string | null {
  try {
    const existing = window.sessionStorage.getItem(SESSION_KEY);
    if (existing) return existing;
    if (!window.crypto?.randomUUID) return null;
    const created = window.crypto.randomUUID();
    window.sessionStorage.setItem(SESSION_KEY, created);
    return created;
  } catch {
    return null;
  }
}

export function trackConversionEvent(eventName: ConversionEventName): void {
  if (typeof window === "undefined" || readAnalyticsConsent() !== "granted") return;
  const path = window.location.pathname;
  if (EVENT_PATHS[eventName] !== path) return;
  const sessionId = getSessionId();
  if (!sessionId) return;

  void fetch(`${API_BASE}/api/public/analytics/events`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "omit",
    referrerPolicy: "no-referrer",
    keepalive: true,
    body: JSON.stringify({ event_name: eventName, session_id: sessionId, path }),
  }).catch(() => {
    // Analytics must never interfere with a visitor's booking or enquiry.
  });
}

export function trackConversionPageView(path = window.location.pathname): void {
  if (path === "/contact") trackConversionEvent("contact_page_view");
  if (path === "/book") trackConversionEvent("booking_page_view");
}
