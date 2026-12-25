import type { Turn } from "./genie";

type Results = ArrayLike<ArrayLike<{ transcript: string }>>;

export type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: (event: { results: Results }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
  onaudiostart: () => void;
  start(): void;
  stop(): void;
  abort(): void;
};

export type VoiceWindow = Window & {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
};

// Each result list includes earlier words and revisions to the interim guess.
export function dictation(draft: string, results: Results) {
  const words = Array.from(results, (result) => result[0]?.transcript.trim())
    .filter(Boolean)
    .join(" ");
  return words ? [draft.trimEnd(), words].filter(Boolean).join(" ").slice(0, 1000) : draft;
}

/** Firefox recognises speech only on the device, so it needs a model first and may ask to
 * download one. That request comes from Firefox: we never ask for a download. */
export const listensOnDevice = (userAgent: string) => /\bFirefox\/\d/.test(userAgent);

export const LANGUAGES: Record<string, string> = { "en-IN": "English", "hi-IN": "Hindi" };

export function micError(code: string, language = "en-IN") {
  switch (code) {
    case "not-allowed":
    case "NotAllowedError":
      return "Allow microphone access in your browser to use voice input.";
    // Not about the microphone: the browser has no speech recognition for this language.
    case "service-not-allowed":
    case "language-not-supported":
      return `Your browser needs its speech model for ${LANGUAGES[language] ?? "this language"} first. Allow the download if it asks, or type instead.`;
    case "no-speech":
      return "I didn’t hear anything, so I turned the microphone off.";
    case "network":
      return "Voice input lost connection. Check your network and try again.";
    default:
      return "Voice input is unavailable. You can still type your message.";
  }
}

export function finishedReply(turns: Turn[]) {
  const reply = turns.findLast((turn) => turn.role === "genie");
  // Only a live turn_finished carries stats. History is also marked done.
  return reply?.done && reply.stats && !reply.failed ? reply : undefined;
}

export function spokenText(text: string) {
  return text
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/^\s*(?:#{1,6}|>|[-+*]|\d+\.)\s+/gm, "")
    .replace(/[*_`~]/g, "")
    .replace(/₹\s*(\d+(?:,\d+)*(?:\.\d+)?)/g, "$1 rupees")
    .replace(/₹/g, " rupees ")
    .replace(/\s+/g, " ")
    .trim();
}
