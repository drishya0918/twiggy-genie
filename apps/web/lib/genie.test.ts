import { expect, test } from "vitest";
import {
  type Conversation,
  EMPTY,
  type GenieEvent,
  type Order,
  readEvents,
  reduce,
  rupees,
} from "./genie";

const play = (state: Conversation, ...events: [string, object][]) =>
  events.reduce(
    (s, [type, data]) =>
      reduce(s, { type: "event", event: { type, data: data as GenieEvent["data"] } }),
    state,
  );

test("events survive any network split, including inside ₹", async () => {
  const text =
    'event: token\ndata: {"text": "It is ₹291. "}\n\n: keep-alive\n\nevent: turn_finished\ndata: {"tool_calls": 3}\n\n';
  const bytes = new TextEncoder().encode(text);
  for (const size of [1, 3, 7, 1000]) {
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        for (let i = 0; i < bytes.length; i += size) c.enqueue(bytes.slice(i, i + size));
        c.close();
      },
    });
    const seen = await Array.fromAsync(readEvents(body));
    expect(seen).toEqual([
      { type: "token", data: { text: "It is ₹291. " } },
      { type: "turn_finished", data: { tool_calls: 3 } },
    ]);
  }
});

test("a turn builds up text and steps, then settles", () => {
  const asked = reduce(EMPTY, { type: "ask", text: "biryani" });
  expect(asked.busy).toBe(true);
  const done = play(
    asked,
    ["tool_started", { id: 1, tool: "search_restaurants", args: {} }],
    ["tool_finished", { id: 1, ok: true, duration_ms: 80 }],
    ["token", { text: "Here " }],
    ["token", { text: "you go." }],
    ["turn_finished", { awaiting: null }],
  );
  expect(done.busy).toBe(false);
  expect(done.turns.at(-1)).toMatchObject({
    text: "Here you go.",
    done: true,
    steps: [{ id: 1, ok: true }],
  });
});

test("a preview never outlives a change to the cart", () => {
  const cart = { items: [{ dish_id: "D1" }] };
  const ready = play(
    reduce(EMPTY, { type: "ask", text: "x" }),
    ["cart", cart],
    ["preview", { confirmation_id: "cf_1" }],
  );
  expect(ready.preview?.confirmation_id).toBe("cf_1");
  expect(play(ready, ["cart", cart]).preview).toBeNull();
  expect(play(ready, ["order", { order_id: "o" }]).preview).toBeNull();
  expect(play(ready, ["turn_finished", { awaiting: null }]).preview).toBeNull();
  expect(play(ready, ["turn_finished", { awaiting: "step_up" }]).awaiting).toBe("step_up");
});

test("order news joins the conversation once per change, even in the middle of a reply", () => {
  const order = (status: string) => ({ order_id: "o1", status, timeline: [] as unknown }) as Order;
  let state = reduce(EMPTY, { type: "order", order: order("PLACED") });
  expect(state.turns).toEqual([]); // already on screen when it was placed
  state = reduce(state, { type: "ask", text: "add a lassi" });
  state = reduce(state, { type: "order", order: order("ACCEPTED") });
  state = reduce(state, { type: "order", order: order("ACCEPTED") });
  state = play(state, ["token", { text: "Sure." }]);
  expect(state.turns.map((t) => [t.role, t.text])).toEqual([
    ["user", "add a lassi"],
    ["genie", "Sure."],
    ["note", "The restaurant said yes"],
  ]);
});

test("a scheduled order that had to be cancelled says why, once", () => {
  const order = (status: string, note?: string) =>
    ({ order_id: "o1", status, timeline: [{ status, at: "", note }] }) as Order;
  const waiting = reduce(EMPTY, { type: "order", order: order("SCHEDULED") });
  const last = (next: Order) => reduce(waiting, { type: "order", order: next }).turns.at(-1)?.text;
  expect(last(order("CANCELLED", "Dosa Co 25 is closed."))).toBe(
    "Order cancelled. Dosa Co 25 is closed.",
  );
  expect(last(order("CANCELLED", "Cancelled by user"))).toBe("Order cancelled");
  expect(last(order("PLACED"))).toContain("went to the restaurant");
});

test("rupees use Indian grouping and drop empty paise", () => {
  expect(rupees(12_345_600)).toBe("₹1,23,456");
  expect(rupees(29_049)).toBe("₹290.49");
});
