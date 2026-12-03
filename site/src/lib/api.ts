/**
 * API client for PEGTech frontend.
 *
 * Production uses the HttpOnly session cookie; JavaScript does not receive or
 * persist a bearer token. Non-production previews may return a short-lived
 * token held in memory only, because their proxy can strip cookies. In that
 * case it is sent only in the custom preview header, never in a URL or storage.
 */
export const API_BASE = ((import.meta as any).env.VITE_API_URL || "").replace(/\/+$/, "")

// Remove the JavaScript-readable token persisted by older client builds; the
// current production session is restored only from the HttpOnly cookie.
if (typeof window !== "undefined") {
  try {
    window.localStorage.removeItem("pegtech_token")
  } catch {
    // Browser storage can be unavailable in sandboxed or privacy-restricted contexts.
  }
}

let memoryToken: string | null = null

export function setAuthToken(token: string) {
  memoryToken = token
}

export function clearAuthToken() {
  memoryToken = null
}

function getAuthToken(): string | null {
  return memoryToken
}

/** Uploads a file as multipart/form-data (e.g. a WhatsApp media attachment).
 * Deliberately bypasses `request()`'s JSON Content-Type default — the
 * browser must set its own multipart boundary header for FormData bodies. */
export async function uploadFile(path: string, file: File, fields?: Record<string, string>): Promise<Response> {
  const token = getAuthToken()
  const form = new FormData()
  form.append("file", file)
  if (fields) {
    for (const [k, v] of Object.entries(fields)) form.append(k, v)
  }
  const headers: Record<string, string> = token ? { "X-Pegtech-Auth": token } : {}
  const res = await fetch(`${API_BASE}${path}`, { method: "POST", body: form, headers, credentials: "include" })
  if (res.status === 401) {
    clearAuthToken()
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
  }
  return res
}

/** Fired whenever a request comes back 401 — AuthContext listens for this
 * and clears its user state, which in turn drives any gated page to
 * (client-side) navigate away. Deliberately NOT a hard window.location
 * redirect: that nukes the whole SPA on every expired/invalid token, which
 * is jarring and throws away unrelated page state for no reason. */
export const UNAUTHORIZED_EVENT = "pegtech:unauthorized"

async function request(
  input: RequestInfo | URL,
  init?: RequestInit,
): Promise<Response> {
  const token = getAuthToken()
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(token ? { "X-Pegtech-Auth": token } : {}),
    ...(init?.headers as Record<string, string> || {}),
  }

  const res = await fetch(`${API_BASE}${input}`, {
    ...init,
    headers,
    credentials: "include", // also send HttpOnly cookie when available
  })

  if (res.status === 401) {
    clearAuthToken()
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
  }

  return res
}

export const api = {
  get: (path: string, init?: RequestInit) =>
    request(path, { ...init, method: "GET" }),
  post: (path: string, body?: unknown, init?: RequestInit) =>
    request(path, {
      ...init,
      method: "POST",
      body: body ? JSON.stringify(body) : undefined,
    }),
  put: (path: string, body?: unknown, init?: RequestInit) =>
    request(path, {
      ...init,
      method: "PUT",
      body: body ? JSON.stringify(body) : undefined,
    }),
  delete: (path: string, init?: RequestInit) =>
    request(path, { ...init, method: "DELETE" }),
}
