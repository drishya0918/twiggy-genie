"use client";

import { useEffect } from "react";
import { Composer } from "@/components/composer";
import { Nav } from "@/components/nav";
import { Thread } from "@/components/thread";
import { takeAsk } from "@/lib/dishes";
import { useRequireSession } from "@/lib/session";
import { useGenie } from "@/lib/use-genie";

const IDEAS = [
  "Something spicy under ₹300",
  "A light lunch",
  "Dinner for three under ₹900",
  "Kuch meetha chahiye",
];

export function Room() {
  const ready = useRequireSession();
  const { state, send, reset } = useGenie(ready);

  // Someone who typed a craving on the front page shouldn't have to type it again.
  useEffect(() => {
    const ask = ready && takeAsk();
    if (ask) void send(ask);
  }, [ready, send]);
  return (
    <div className="flex h-dvh flex-col">
      <Nav />
      <main className="mx-auto flex min-h-0 w-full max-w-3xl grow flex-col px-5 sm:px-10">
        <div className="min-h-0 grow overflow-y-auto pb-8 pt-4">
          {state.turns.length ? (
            <Thread turns={state.turns} onSend={send} />
          ) : (
            <Welcome onSend={send} />
          )}
        </div>
        <div className="shrink-0 pb-5">
          <Composer busy={state.busy} onSend={send} />
          <p className="mt-3 flex flex-wrap justify-between gap-x-6 px-2 text-sm text-haze">
            Nothing is ordered until you say yes.
            {state.turns.length > 0 && (
              <button
                type="button"
                className="underline underline-offset-4 hover:text-cloud"
                disabled={state.busy}
                onClick={reset}
              >
                Start over
              </button>
            )}
          </p>
        </div>
      </main>
    </div>
  );
}

function Welcome({ onSend }: { onSend: (text: string) => void }) {
  return (
    <div className="flex h-full flex-col justify-center gap-8">
      <h1 className="max-w-[12ch] text-5xl sm:text-6xl">What are you craving?</h1>
      <div className="flex max-w-xl flex-wrap gap-2.5">
        {IDEAS.map((idea) => (
          <button
            key={idea}
            type="button"
            className="btn btn-quiet min-h-11 px-5"
            onClick={() => onSend(idea)}
          >
            {idea}
          </button>
        ))}
      </div>
    </div>
  );
}
