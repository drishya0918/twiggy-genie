"use client";

import { useEffect, useRef } from "react";
import Markdown from "react-markdown";
import type { GenieTurn, NoteTurn, Turn } from "@/lib/genie";
import { Blocked, Options } from "./findings";
import { StatusIcon } from "./status-icon";
import { Trace } from "./trace";

export function Thread({ turns, onSend }: { turns: Turn[]; onSend: (text: string) => void }) {
  const end = useRef<HTMLDivElement>(null);
  const last = turns.at(-1);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [turns]);
  return (
    <div role="log" aria-label="Conversation with Genie" className="space-y-7">
      {turns.map((turn, i) =>
        turn.role === "user" ? (
          <p
            key={i}
            className="rise ml-auto w-fit max-w-[85%] whitespace-pre-wrap break-words rounded-3xl rounded-br-md bg-cloud px-5 py-3 text-night"
          >
            {turn.text}
          </p>
        ) : turn.role === "note" ? (
          <Note key={i} turn={turn} />
        ) : (
          <Reply key={i} turn={turn} latest={turn === last} onSend={onSend} />
        ),
      )}
      <div ref={end} />
    </div>
  );
}

function Reply({
  turn,
  latest,
  onSend,
}: {
  turn: GenieTurn;
  latest: boolean;
  onSend: (text: string) => void;
}) {
  return (
    <div className="max-w-[62ch] space-y-4">
      <Trace steps={turn.steps} done={turn.done} />
      {turn.text ? (
        <div className="space-y-3 text-[1.1rem] leading-relaxed [&_strong]:font-semibold">
          <Markdown
            allowedElements={["p", "strong", "em", "ul", "ol", "li", "br"]}
            unwrapDisallowed
          >
            {turn.text}
          </Markdown>
        </div>
      ) : (
        !turn.done && <Thinking />
      )}
      {turn.blocked && <Blocked dishes={turn.blocked} />}
      {turn.options && turn.done && (
        <Options {...turn.options} disabled={!latest} onPick={onSend} />
      )}
      {turn.question && latest && turn.done && (
        <div className="flex flex-wrap gap-2.5">
          {turn.question.options.map((option) => (
            <button
              key={option}
              type="button"
              className="btn btn-quiet rise min-h-11 whitespace-normal px-5 text-left"
              onClick={() => onSend(option)}
            >
              {option}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Note({ turn }: { turn: NoteTurn }) {
  return (
    <p className="rise flex w-fit items-center gap-3 rounded-full bg-card py-2 pl-2 pr-5 text-[0.95rem]">
      <StatusIcon status={turn.status} />
      {turn.text}
    </p>
  );
}

function Thinking() {
  return (
    <p role="status" className="flex h-8 items-center gap-1.5">
      <span className="sr-only">Genie is thinking</span>
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="size-2 animate-bounce rounded-full bg-haze"
          style={{ animationDelay: `${i * 130}ms` }}
        />
      ))}
    </p>
  );
}
