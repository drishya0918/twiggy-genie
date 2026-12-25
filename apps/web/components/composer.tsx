"use client";

import { ArrowUp, Mic, Square, Volume2, VolumeX } from "lucide-react";
import { type KeyboardEvent, useState } from "react";
import type { GenieTurn } from "@/lib/genie";
import { useVoice } from "@/lib/use-voice";
import { LANGUAGES } from "@/lib/voice";
import { voiceLabel } from "@/lib/voices";
import { Notice } from "./notice";

type Props = {
  busy: boolean;
  reply?: GenieTurn;
  onSend: (text: string) => void;
};

export function Composer({ busy, reply, onSend }: Props) {
  const [text, setText] = useState("");
  const voice = useVoice(busy, reply, setText);
  const Speaker = voice.spoken ? Volume2 : VolumeX;
  const listening = voice.listening !== "off";
  const Microphone = listening ? Square : Mic;
  const ready = text.trim().length > 0 && !busy;

  function submit() {
    if (!ready) return;
    voice.abort();
    onSend(text.trim());
    setText("");
  }
  function onKeyDown(event: KeyboardEvent) {
    // isComposing: Enter also accepts a suggestion when typing Hindi.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
      className="space-y-2"
    >
      {voice.problem && <Notice title={voice.problem} />}
      {(voice.canListen || voice.canSpeak) && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {voice.canListen && (
            <>
              <button
                type="button"
                aria-label="Voice input"
                aria-pressed={listening}
                disabled={busy}
                onClick={() => voice.toggleMic(text)}
                className="btn btn-quiet min-h-11 min-w-11 px-3"
              >
                <Microphone aria-hidden className="size-5" />
                {voice.listening === "starting" && "Getting ready…"}
                {voice.listening === "on" && "Listening. Tap to stop"}
              </button>
              <select
                aria-label="Voice language"
                value={voice.language}
                disabled={listening}
                onChange={(e) => voice.setLanguage(e.target.value)}
                className="min-h-11 rounded-full bg-raised px-3"
              >
                <option value="en-IN">English</option>
                <option value="hi-IN">हिन्दी</option>
              </select>
            </>
          )}
          {voice.canSpeak && (
            <button
              type="button"
              aria-pressed={voice.spoken}
              onClick={voice.toggleReplies}
              className="btn btn-quiet ml-auto min-h-11 px-3"
            >
              <Speaker aria-hidden className="size-5" />
              Spoken replies
            </button>
          )}
          {voice.spoken && voice.voice && (
            <label className="flex w-full items-center justify-end gap-3 text-haze">
              Genie&apos;s voice
              <select
                className="min-h-11 min-w-0 max-w-64 rounded-full bg-raised px-3 text-cloud"
                value={voice.voice.voiceURI}
                onChange={(e) => voice.chooseVoice(e.target.value)}
              >
                {voice.voices.map((v) => (
                  <option key={v.voiceURI} value={v.voiceURI}>
                    {voiceLabel(v)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {voice.spoken && voice.voicesLoaded && !voice.voice && (
            <p className="basis-full px-2 text-right text-haze">
              This browser has no {LANGUAGES[voice.language]} voice installed.
            </p>
          )}
          {voice.mayDownload && (
            <p className="basis-full px-2 text-haze">
              Firefox turns speech into words on your own device. The first time, it may ask to
              download a speech model.
            </p>
          )}
        </div>
      )}
      <div className="flex items-end gap-2 rounded-[1.9rem] border border-line bg-card p-2 pl-6 transition-colors focus-within:border-haze">
        <textarea
          aria-label="Message Genie"
          rows={1}
          maxLength={1000}
          placeholder="Tell Genie what you're craving"
          value={text}
          onChange={(e) => {
            voice.abort();
            setText(e.target.value);
          }}
          onKeyDown={onKeyDown}
          className="field-sizing-content max-h-40 min-h-11 w-full resize-none bg-transparent py-2.5 outline-none placeholder:text-[#a09da1]"
        />
        <button
          type="submit"
          aria-label="Send"
          disabled={!ready}
          className="btn btn-red size-11 min-h-0 shrink-0 p-0"
        >
          <ArrowUp aria-hidden className="size-5" />
        </button>
      </div>
    </form>
  );
}
