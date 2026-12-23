"use client";

import { ArrowUp } from "lucide-react";
import { type KeyboardEvent, useState } from "react";

export function Composer({ busy, onSend }: { busy: boolean; onSend: (text: string) => void }) {
  const [text, setText] = useState("");
  const ready = text.trim().length > 0 && !busy;

  function submit() {
    if (!ready) return;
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
      className="flex items-end gap-2 rounded-[1.9rem] border border-line bg-card p-2 pl-6 transition-colors focus-within:border-haze"
    >
      <textarea
        aria-label="Message Genie"
        rows={1}
        maxLength={1000}
        placeholder="Tell Genie what you're craving"
        value={text}
        onChange={(e) => setText(e.target.value)}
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
    </form>
  );
}
