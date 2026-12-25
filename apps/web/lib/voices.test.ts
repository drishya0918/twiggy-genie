import { expect, test } from "vitest";
import { pickVoice, spokenLanguage, voiceLabel, voicesFor, type VoiceInfo } from "./voices";

const voice = (name: string, lang: string): VoiceInfo => ({
  name,
  lang,
  voiceURI: `uri:${name}`,
  localService: true,
});
const DAVID = voice("Microsoft David - English (United States)", "en-US");
const DAVID_OLD = voice("Microsoft David Desktop - English (United States)", "en-US");
const HEERA = voice("Microsoft Heera - English (India)", "en-IN");
const NEERJA = voice("Microsoft Neerja Online (Natural) - English (India)", "en-IN");
const HINDI = voice("Google हिन्दी", "hi-IN");
const ALL = [DAVID_OLD, DAVID, HINDI, HEERA, NEERJA];

test("the most natural Indian voice comes first, and other languages are left out", () => {
  expect(voicesFor(ALL, "en-IN")).toEqual([NEERJA, HEERA, DAVID, DAVID_OLD]);
  expect(voicesFor(ALL, "hi-IN")).toEqual([HINDI]);
});

test("a choice is kept while the device has it, and only for its own language", () => {
  expect(pickVoice(ALL, "en-IN", DAVID.voiceURI)).toBe(DAVID);
  expect(pickVoice([DAVID], "en-IN", NEERJA.voiceURI)).toBe(DAVID);
  expect(pickVoice(ALL, "hi-IN", DAVID.voiceURI)).toBe(HINDI);
  expect(pickVoice([DAVID], "hi-IN", undefined)).toBeUndefined();
});

test("Hindi script is read in Hindi even when English is chosen", () => {
  expect(spokenLanguage("आपका ऑर्डर तैयार है", "en-IN")).toBe("hi-IN");
  expect(spokenLanguage("Aapka order taiyaar hai", "en-IN")).toBe("en-IN");
});

test("labels are short", () => {
  expect([DAVID, NEERJA, HINDI].map(voiceLabel)).toEqual([
    "David, US",
    "Neerja natural, IN",
    "हिन्दी, IN",
  ]);
});
