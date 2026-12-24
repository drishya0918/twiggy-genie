import { afterEach, expect, test, vi } from "vitest";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

test.each(["production", "development"] as const)("web headers in %s", async (mode) => {
  vi.stubEnv("NODE_ENV", mode);
  vi.stubEnv("NEXT_PUBLIC_API_URL", "https://api.example.org:8443/v1/");
  const { default: config } = await import("../next.config");
  const rule = (await config.headers!())[0]!;
  expect(rule.source).toBe("/:path*");
  const headers = Object.fromEntries(rule.headers.map(({ key, value }) => [key, value]));
  expect(headers["Permissions-Policy"]).toBe("camera=(), geolocation=(), microphone=(self)");
  const dev = mode === "development";
  expect(headers["Strict-Transport-Security"]).toBe(dev ? undefined : "max-age=31536000");
  const directives = headers["Content-Security-Policy"]!.split("; ");
  expect(directives).toContain(`connect-src 'self' https://api.example.org:8443${dev ? " ws:" : ""}`);
  expect(directives).toContain(`script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`);
});
