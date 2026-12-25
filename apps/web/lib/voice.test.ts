import { expect, test } from "vitest";
import { EMPTY, reduce, type Turn } from "./genie";
import { dictation, finishedReply, listensOnDevice, micError, spokenText } from "./voice";

test("interim revisions use the original draft and the first alternative", () => {
  const draft = "Please add ";
  expect(dictation(draft, [[{ transcript: "won" }]])).toBe("Please add won");
  expect(
    dictation(draft, [[{ transcript: "one" }, { transcript: "won" }], [{ transcript: " dosa" }]]),
  ).toBe("Please add one dosa");
  expect(dictation(draft, [])).toBe(draft);
  expect(dictation("", [[{ transcript: "हाँ" }]])).toBe("हाँ");
  expect(dictation("", [[{ transcript: "x".repeat(1001) }]])).toHaveLength(1000);
});

test("only completed live replies qualify, even when an order update arrives", () => {
  const history: Turn[] = [{ role: "genie", text: "Old", done: true, steps: [] }];
  expect(finishedReply(history)).toBeUndefined();
  const ask = reduce(EMPTY, { type: "ask", text: "Lunch" });
  const partial = reduce(ask, { type: "event", event: { type: "token", data: { text: "Hi" } } });
  expect(finishedReply(partial.turns)).toBeUndefined();
  expect(finishedReply(reduce(partial, { type: "failed", text: "Oops" }).turns)).toBeUndefined();
  const done = reduce(partial, { type: "event", event: { type: "turn_finished", data: {} } });
  const reply = finishedReply(done.turns);
  expect(reply?.text).toBe("Hi");
  expect(finishedReply([...done.turns, { role: "note", text: "Done", status: "DELIVERED" }])).toBe(
    reply,
  );
  expect(finishedReply(reduce(done, { type: "ask", text: "More" }).turns)).toBeUndefined();
});

test("speech keeps link labels and reads prices without markdown", () => {
  expect(spokenText("## Lunch\n- **[Dosa](https://example.org)** ₹ 1,200.50, _tea_ ₹30.")).toBe(
    "Lunch Dosa 1,200.50 rupees, tea 30 rupees.",
  );
  expect(spokenText("₹")).toBe("rupees");
});

test("only Firefox gets the note about a speech model", () => {
  const firefox = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:161.0) Gecko/20100101 Firefox/161.0";
  const chrome = "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/156.0.0.0 Safari/537.36";
  expect([firefox, chrome].map(listensOnDevice)).toEqual([true, false]);
  expect(micError("language-not-supported")).toContain("speech model");
});

test("microphone notices distinguish permissions, silence and connectivity", () => {
  expect(micError("not-allowed")).toContain("Allow microphone");
  expect(micError("service-not-allowed", "hi-IN")).toContain("speech model for Hindi");
  expect(micError("no-speech")).toContain("hear");
  expect(micError("network")).toContain("network");
});
