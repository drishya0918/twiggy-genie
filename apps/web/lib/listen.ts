import { dictation, type Recognition } from "./voice";

/** Nobody has spoken for this long: they've walked away, so don't leave the mic open. */
export const QUIET_LIMIT_MS = 60_000;
/** Ending again this soon after starting means it can't work, not that they paused. */
const TOO_SOON_MS = 400;
const MAX_FALSE_STARTS = 3;

export type Listening = { stop(): void; abort(): void };
type Options = {
  Mic: new () => Recognition;
  language: string;
  draft: string;
  /** Android repeats earlier words in continuous mode, so there we restart instead. */
  continuous: boolean;
  onText: (text: string) => void;
  /** The browser is really listening now. Until then it may be fetching a speech model. */
  onReady: () => void;
  onDone: (result: { heard: boolean; error?: string }) => void;
  now?: () => number;
};

/**
 * Listens until the person stops it. Browsers end a session at every pause, so a pause to
 * think starts a new one that carries on from the words so far.
 */
export function listen(options: Options): Listening {
  const { Mic, language, continuous, onText, onReady, onDone, now = Date.now } = options;
  let text = options.draft;
  let heard = false;
  let over = false;
  let stopping = false;
  let lastWords = now();
  let falseStarts = 0;
  let mic: Recognition;

  function finish(error?: string) {
    if (over) return;
    over = true;
    onDone({ heard, error });
  }

  function begin() {
    const before = text;
    const startedAt = now();
    mic = new Mic();
    mic.lang = language;
    mic.interimResults = true;
    mic.continuous = continuous;
    mic.onaudiostart = () => !over && onReady();
    mic.onresult = ({ results }) => {
      if (over) return;
      const next = dictation(before, results);
      if (next === text) return;
      text = next;
      heard = true;
      lastWords = now();
      onText(text);
    };
    mic.onerror = ({ error }) => {
      // Silence is not a mistake, and "aborted" is us. Anything else won't fix itself.
      if (error !== "no-speech" && error !== "aborted") finish(error);
    };
    mic.onend = () => {
      if (over) return;
      if (stopping) return finish();
      if (now() - lastWords >= QUIET_LIMIT_MS) return finish(heard ? undefined : "no-speech");
      falseStarts = now() - startedAt < TOO_SOON_MS ? falseStarts + 1 : 0;
      if (falseStarts >= MAX_FALSE_STARTS) return finish("unavailable");
      begin();
    };
    mic.start();
  }

  begin();
  return {
    stop() {
      stopping = true;
      mic.stop();
    },
    abort() {
      over = true;
      mic.abort();
    },
  };
}
