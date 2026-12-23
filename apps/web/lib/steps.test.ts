import { expect, test } from "vitest";
import type { Step } from "./genie";
import { describe, details } from "./steps";

const step = (patch: Partial<Step>): Step => ({
  id: 1,
  tool: "search_restaurants",
  args: {},
  ...patch,
});

test("steps read as plain sentences while running, done and refused", () => {
  expect(describe(step({}))).toBe("Searching restaurants");
  expect(describe(step({ ok: true, result: { total_matches: 1 } }))).toBe(
    "Found 1 place safe for you",
  );
  expect(describe(step({ ok: false, message: "Blocked by your diet." }))).toBe(
    "Blocked by your diet.",
  );
});

test("details show what was asked, not internal settings", () => {
  const args = { max_price_inr: 300, limit: 20, query: "", cuisine: "Chinese" };
  expect(details(step({ args }))).toEqual([
    ["max price", "₹300"],
    ["cuisine", "Chinese"],
  ]);
});
