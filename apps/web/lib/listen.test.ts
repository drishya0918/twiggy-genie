import { beforeEach, expect, test, vi } from "vitest";
import { listen, QUIET_LIMIT_MS } from "./listen";
import type { Recognition } from "./voice";

let mics: FakeMic[] = [];
let clock = 0;

class FakeMic implements Recognition {
  lang = "";
  interimResults = false;
  continuous = false;
  onresult: Recognition["onresult"] = () => {};
  onerror: Recognition["onerror"] = () => {};
  onend = () => {};
  onaudiostart = () => {};
  stop = vi.fn(() => this.onend());
  abort = vi.fn(() => this.onend());
  constructor() {
    mics.push(this);
  }
  start() {}
  say(...words: string[]) {
    this.onresult({ results: words.map((transcript) => [{ transcript }]) });
  }
  endAfter(ms: number) {
    clock += ms;
    this.onend();
  }
}

function open(draft = "") {
  const spy = { onText: vi.fn(), onReady: vi.fn(), onDone: vi.fn() };
  const mic = listen({
    Mic: FakeMic,
    language: "hi-IN",
    draft,
    continuous: true,
    now: () => clock,
    ...spy,
  });
  return { ...spy, mic };
}

beforeEach(() => {
  mics = [];
  clock = 0;
});

test("a pause doesn't stop it, and the words carry on where they were", () => {
  const { onText, onDone } = open("Please");
  mics[0]!.say("two");
  mics[0]!.endAfter(5000);
  expect(onDone).not.toHaveBeenCalled();
  mics[1]!.say("masala", "dosa");
  expect(onText).toHaveBeenLastCalledWith("Please two masala dosa");
  expect(mics[1]!.lang).toBe("hi-IN");
});

test("silence while thinking is not an error", () => {
  const { onDone } = open();
  mics[0]!.onerror({ error: "no-speech" });
  mics[0]!.endAfter(8000);
  expect(onDone).not.toHaveBeenCalled();
  expect(mics).toHaveLength(2);
});

test("it stops when asked, and only once", () => {
  const { mic, onDone } = open();
  mics[0]!.say("idli");
  mic.stop();
  expect(onDone).toHaveBeenCalledExactlyOnceWith({ heard: true, error: undefined });
  expect(mics).toHaveLength(1);
});

test("sending the message ends it without a word more", () => {
  const { mic, onText, onDone } = open();
  mic.abort();
  mics[0]!.say("late words");
  expect(onText).not.toHaveBeenCalled();
  expect(onDone).not.toHaveBeenCalled();
  expect(mics).toHaveLength(1);
});

test("a forgotten microphone closes itself", () => {
  const { onDone } = open();
  mics[0]!.endAfter(QUIET_LIMIT_MS);
  expect(onDone).toHaveBeenCalledExactlyOnceWith({ heard: false, error: "no-speech" });
});

test("a real problem is reported once, and a broken engine isn't restarted forever", () => {
  const refused = open();
  mics[0]!.onerror({ error: "service-not-allowed" });
  mics[0]!.endAfter(10);
  expect(refused.onDone).toHaveBeenCalledExactlyOnceWith({
    heard: false,
    error: "service-not-allowed",
  });
  mics = [];
  const broken = open();
  for (let i = 0; i < 5; i++) mics.at(-1)!.endAfter(10);
  expect(mics).toHaveLength(3);
  expect(broken.onDone).toHaveBeenCalledTimes(1);
});
