"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { GenieTurn } from "./genie";
import { listen, type Listening } from "./listen";
import { listensOnDevice, micError, spokenText, type VoiceWindow } from "./voice";

const KEY = "twiggy.spokenReplies";
const HEARD = "twiggy.voiceWorked";
const subscribe = () => () => {};

function stored(key: string) {
  try {
    return typeof window !== "undefined" && localStorage.getItem(key) === "true";
  } catch {
    return false;
  }
}

export function useVoice(busy: boolean, reply: GenieTurn | undefined, setText: (s: string) => void) {
  const mounted = useSyncExternalStore(subscribe, () => true, () => false);
  const browser = mounted ? (window as VoiceWindow) : undefined;
  const Mic = browser?.SpeechRecognition ?? browser?.webkitSpeechRecognition;
  const synth = typeof SpeechSynthesisUtterance === "function" && browser?.speechSynthesis;
  const [spoken, setSpoken] = useState(() => stored(KEY));
  const [worked, setWorked] = useState(() => stored(HEARD));
  const [language, setLanguage] = useState("en-IN");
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
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = language;
    synth.speak(utterance);
  }, [busy, reply, synth, spoken, language]);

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
