import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ApiError, api, readSession, writeSession } from "./api";

const store = new Map<string, string>();
let queue: Promise<unknown> = Promise.resolve();

beforeEach(() => {
  store.clear();
  queue = Promise.resolve();
  vi.stubGlobal("window", new EventTarget());
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => store.set(k, v),
    removeItem: (k: string) => store.delete(k),
  });
  vi.stubGlobal("navigator", {
    locks: { request: (_: string, run: () => Promise<unknown>) => (queue = queue.then(run)) },
  });
});
afterEach(() => vi.unstubAllGlobals());

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });

test("requests that expire together share one refresh", async () => {
  writeSession({ access: "old", refresh: "r1" });
  let refreshes = 0;
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    if (url.endsWith("/refresh")) {
      refreshes += 1;
      return json(200, { access_token: "new", refresh_token: "r2" });
    }
    const token = new Headers(init.headers).get("Authorization");
    return token === "Bearer new" ? json(200, { ok: true }) : json(401, {});
  });
  await Promise.all([api("/a"), api("/b"), api("/c")]);
  expect(refreshes).toBe(1);
  expect(readSession()).toEqual({ access: "new", refresh: "r2" });
});

test("a refused refresh signs out, and errors keep their recovery hint", async () => {
  writeSession({ access: "old", refresh: "used" });
  vi.stubGlobal("fetch", async () =>
    json(401, { error: { code: "REFRESH_REUSED", message: "Signed out.", hint: "Log in again." } }),
  );
  const error = await api("/a").catch((e: ApiError) => e);
  expect(error).toMatchObject({ code: "REFRESH_REUSED", hint: "Log in again." });
  expect(readSession()).toBeNull();
});
