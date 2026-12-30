const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

let accessToken: string | null = null;
let csrfToken: string | null = null;

export function setSessionTokens(access: string, csrf: string): void {
  accessToken = access;
  csrfToken = csrf;
}

export function clearSessionTokens(): void {
  accessToken = null;
  csrfToken = null;
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") return csrfToken;
  const match = document.cookie.match(/(?:^|; )matchlab_csrf=([^;]*)/);
  return match && match[1] ? decodeURIComponent(match[1]) : csrfToken;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  retry = true
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }
  const csrf = readCsrfCookie();
  if (csrf && options.method && !["GET", "HEAD", "OPTIONS"].includes(options.method)) {
    headers.set("X-CSRF-Token", csrf);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });

  if (response.status === 401 && retry && path !== "/auth/refresh") {
    const refreshResp = await fetch(`${API_BASE}/auth/refresh`, {
      method: "POST",
      headers: csrf ? { "X-CSRF-Token": csrf } : {},
      credentials: "include",
    });
    if (refreshResp.ok) {
      const data = (await refreshResp.json()) as {
        access_token: string;
        csrf_token: string;
      };
      setSessionTokens(data.access_token, data.csrf_token);
      return apiRequest<T>(path, options, false);
    }
  }

  if (!response.ok) {
    const errBody = (await response.json().catch(() => ({}))) as { detail?: string };
    throw new Error(errBody.detail ?? `Request failed with status ${response.status}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}
