"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { GenieTurn } from "./genie";
import { listen, type Listening } from "./listen";
import { listensOnDevice, micError, spokenText, type VoiceWindow } from "./voice";
import { pickVoice, SAMPLE, spokenLanguage, voicesFor } from "./voices";

const KEY = "twiggy.spokenReplies";
const HEARD = "twiggy.voiceWorked";
const CHOSEN = "twiggy.voice."; // one choice per language
const NONE: SpeechSynthesisVoice[] = [];
const subscribe = () => () => {};

let known = NONE;
/** The same array until the list really changes, which is what React needs. */
function currentVoices() {
  const now = window.speechSynthesis?.getVoices() ?? NONE;
  if (now.length !== known.length || now.some((v, i) => v.voiceURI !== known[i]?.voiceURI))
    known = now;
  return known;
}
/** Browsers load their voices late, and tell us when they have them. */
function onVoices(notify: () => void) {
  const synth = window.speechSynthesis;
  synth?.addEventListener?.("voiceschanged", notify);
  return () => synth?.removeEventListener?.("voiceschanged", notify);
}

function choice(language: string) {
  try {
    return (typeof window !== "undefined" && localStorage.getItem(CHOSEN + language)) || undefined;
  } catch {
    return undefined;
  }
}

function stored(key: string) {
  try {
    return typeof window !== "undefined" && localStorage.getItem(key) === "true";
  } catch {
    return false;
  }
}

function say(
  synth: SpeechSynthesis,
  text: string,
  chosenLanguage: string,
  voices: SpeechSynthesisVoice[],
  choices: Record<string, string | undefined>,
) {
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = spokenLanguage(text, chosenLanguage);
  const voice = pickVoice(voices, utterance.lang, choices[utterance.lang]);
  if (voice) utterance.voice = voice;
  synth.speak(utterance);
}

export function useVoice(busy: boolean, reply: GenieTurn | undefined, setText: (s: string) => void) {
  const mounted = useSyncExternalStore(subscribe, () => true, () => false);
  const browser = mounted ? (window as VoiceWindow) : undefined;
  const Mic = browser?.SpeechRecognition ?? browser?.webkitSpeechRecognition;
  const synth = typeof SpeechSynthesisUtterance === "function" && browser?.speechSynthesis;
  const [spoken, setSpoken] = useState(() => stored(KEY));
  const [worked, setWorked] = useState(() => stored(HEARD));
  const [language, setLanguage] = useState("en-IN");
  const allVoices = useSyncExternalStore(onVoices, currentVoices, () => NONE);
  const [choices, setChoices] = useState<Record<string, string | undefined>>(() => ({
    "en-IN": choice("en-IN"),
    "hi-IN": choice("hi-IN"),
  }));
  const [listening, setListening] = useState<"off" | "starting" | "on">("off");
  const [problem, setProblem] = useState("");
  const active = useRef<Listening | null>(null);
  const seen = useRef<GenieTurn | undefined>(undefined);

  function abort() {
    const mic = active.current;
    active.current = null;
    mic?.abort();
    setListening("off");
    setProblem("");
  }

  useEffect(() => {
    function leave() {
      abort();
      if (synth) synth.cancel();
    }
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      leave();
    };
  }, [synth]);

  useEffect(() => {
    if (busy) {
      if (synth) synth.cancel();
      if (active.current) abort();
      return;
    }
    if (!reply || seen.current === reply) return;
    seen.current = reply;
    if (!synth || !spoken || active.current) return;
    const text = spokenText(reply.text);
    if (!text) return;
    say(synth, text, language, allVoices, choices);
  }, [busy, reply, synth, spoken, language, allVoices, choices]);

  function chooseVoice(voiceURI: string) {
    const next = { ...choices, [language]: voiceURI };
    setChoices(next);
    try {
      localStorage.setItem(CHOSEN + language, voiceURI);
    } catch {
      // The choice still holds for this visit.
    }
    if (!synth) return;
    synth.cancel();
    say(synth, SAMPLE[language] ?? SAMPLE["en-IN"]!, language, allVoices, next);
  }

  function toggleReplies() {
    if (spoken && synth) synth.cancel();
    setSpoken(!spoken);
    try {
      localStorage.setItem(KEY, String(!spoken));
    } catch {
      // The switch still works for this visit.
    }
  }

  function toggleMic(draft: string) {
    if (!Mic || busy) return;
    if (active.current) {
      active.current.stop();
      return;
    }
    if (synth) synth.cancel();
    setProblem("");
    setListening("starting");
    try {
      const mine = listen({
        Mic,
        language,
        draft,
        continuous: !/Android/.test(navigator.userAgent),
        onText: setText,
        onReady: () => setListening("on"),
        onDone: ({ heard, error }) => {
          active.current = null;
          setListening("off");
          if (error) setProblem(micError(error, language));
          if (heard && !worked) {
            setWorked(true);
            try {
              localStorage.setItem(HEARD, "true");
            } catch {
              // The note goes away for this visit only.
            }
          }
        },
      });
      active.current = mine;
    } catch (error) {
      abort();
      setProblem(micError(error instanceof Error ? error.name : ""));
    }
  }

  return {
    canListen: !!Mic,
    canSpeak: !!synth,
    voicesLoaded: allVoices.length > 0,
    voices: voicesFor(allVoices, language),
    voice: pickVoice(allVoices, language, choices[language]),
    chooseVoice,
    mayDownload: !!Mic && !worked && listensOnDevice(navigator.userAgent),
    language,
    setLanguage,
    listening,
    spoken,
    problem,
    abort,
    toggleMic,
    toggleReplies,
  };
}
