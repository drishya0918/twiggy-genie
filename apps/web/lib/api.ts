/** Talks to the Twiggy API. Keeps the session, and refreshes it at most once at a time. */

export const API = (
  process.env.NEXT_PUBLIC_API_URL ??
  "https://twiggy-api.xw4ssb6jt2abw.ap-south-1.cs.amazonlightsail.com"
).replace(/\/$/, "");

const KEY = "twiggy.session";

export type Session = { access: string; refresh?: string; demo?: boolean };

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly hint = "",
  ) {
    super(message);
  }
}

export function readSession(): Session | null {
  if (typeof window === "undefined") return null;
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "null") as Session | null;
  } catch {
    return null;
  }
}

export function writeSession(session: Session | null) {
  if (session) localStorage.setItem(KEY, JSON.stringify(session));
  else localStorage.removeItem(KEY);
  window.dispatchEvent(new Event("twiggy-session"));
}

type Tokens = { access_token: string; refresh_token: string };
const toSession = (t: Tokens): Session => ({ access: t.access_token, refresh: t.refresh_token });

export async function toError(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => null);
  const error = body?.error;
  if (error) return new ApiError(response.status, error.code, error.message, error.hint);
  const detail = Array.isArray(body?.detail) ? String(body.detail[0]?.msg ?? "") : "";
  return new ApiError(
    response.status,
    "REQUEST_FAILED",
    detail.replace(/^Value error, /, "") || "That didn't work. Please try again.",
  );
}

/**
 * A refresh token works once, and using it twice signs the person out everywhere. The lock
 * is shared between tabs, and whoever waited uses the tokens the first tab stored.
 */
async function refresh(stale: Session): Promise<Session | null> {
  const run = async () => {
    const current = readSession();
    if (!current?.refresh || current.access !== stale.access) return current;
    const response = await fetch(`${API}/api/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: current.refresh }),
    });
    const next = response.ok ? toSession(await response.json()) : null;
    if (next || response.status === 401) writeSession(next);
    return next;
  };
  return navigator.locks ? navigator.locks.request("twiggy-refresh", run) : run();
}

export async function authorized(path: string, init: RequestInit = {}): Promise<Response> {
  const send = (session: Session | null) => {
    const headers = new Headers(init.headers);
    if (init.body) headers.set("Content-Type", "application/json");
    if (session) headers.set("Authorization", `Bearer ${session.access}`);
    return fetch(`${API}${path}`, { ...init, headers });
  };
  const session = readSession();
  let response: Response;
  try {
    response = await send(session);
    if (response.status === 401 && session) {
      const next = session.refresh ? await refresh(session) : null;
      if (next) response = await send(next);
      else writeSession(null);
    }
  } catch (cause) {
    if (init.signal?.aborted) throw cause;
    throw new ApiError(0, "OFFLINE", "Can't reach Twiggy.", "Check your connection and try again.");
  }
  return response;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await authorized(path, init);
  if (!response.ok) throw await toError(response);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export async function signUp(email: string, password: string, name: string) {
  const tokens = await api<Tokens>(
    "/api/auth/signup",
    post({ email, password, display_name: name || null }),
  );
  writeSession(toSession(tokens));
}

export async function logIn(email: string, password: string) {
  writeSession(toSession(await api<Tokens>("/api/auth/login", post({ email, password }))));
}

export async function tryDemo(profile: {
  diet: string;
  allergens: string[];
  city: string;
  budget: number;
}) {
  const { token } = await api<{ token: string }>("/api/eval/token", post(profile));
  writeSession({ access: token, demo: true });
}

export function signOut() {
  const session = readSession();
  if (session?.refresh) {
    void fetch(`${API}/api/auth/logout`, {
      ...post({ refresh_token: session.refresh }),
      headers: { "Content-Type": "application/json" },
      keepalive: true,
    }).catch(() => undefined);
  }
  writeSession(null);
}
