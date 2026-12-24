"use client";

import { useEffect, useState } from "react";
import { CartPanel } from "@/components/cart-panel";
import { ConfirmCard } from "@/components/confirm-card";
import { Composer } from "@/components/composer";
import { Nav } from "@/components/nav";
import { Notice } from "@/components/notice";
import { OrderCard } from "@/components/order-card";
import { Thread } from "@/components/thread";
import type { ApiError } from "@/lib/api";
import { takeAsk } from "@/lib/dishes";
import { useRequireSession } from "@/lib/session";
import { useGenie } from "@/lib/use-genie";
import { finishedReply } from "@/lib/voice";

const IDEAS = [
  "Something spicy under ₹300",
  "A light lunch",
  "Dinner for three under ₹900",
  "Kuch meetha chahiye",
];

export function Room() {
  const ready = useRequireSession();
  const { state, dispatch, send, setQuantity, reset } = useGenie(ready);
  const [problem, setProblem] = useState<ApiError | null>(null);

  // Someone who typed a craving on the front page shouldn't have to type it again.
  useEffect(() => {
    const ask = ready && takeAsk();
    if (ask) void send(ask);
  }, [ready, send]);
  const review = () => send("Check my cart.", { review: true });
  // A cart being built comes first; otherwise the order on its way.
  const orderCard = !state.cart && state.order && (
    <OrderCard order={state.order} onOrder={(order) => dispatch({ type: "order", order })} />
  );
  const side =
    orderCard ||
    (state.cart && (
      <>
        <CartPanel
          cart={state.cart}
          disabled={state.busy}
          onQuantity={(dish, quantity) => {
            setProblem(null);
            setQuantity(dish, quantity).catch(setProblem);
          }}
        >
          {state.preview ? (
            <ConfirmCard
              key={state.preview.confirmation_id}
              preview={state.preview}
              stepUp={state.awaiting === "step_up"}
              disabled={state.busy}
              onYes={() => send("Yes, place it.", { confirm: state.preview?.confirmation_id })}
              onNo={() => send("No, not now.")}
              onReview={review}
            />
          ) : (
            <button
              type="button"
              className="btn btn-red mt-6 w-full"
              disabled={state.busy || state.cart.blocked_items.length > 0}
              onClick={review}
            >
              Review order
            </button>
          )}
        </CartPanel>
        {problem && (
          <div className="mt-4">
            <Notice title={problem.message} detail={problem.hint} />
          </div>
        )}
      </>
    ));

  return (
    <div className="flex h-dvh flex-col">
      <Nav />
      <main className="mx-auto grid min-h-0 w-full max-w-[90rem] grow lg:grid-cols-[1fr_auto]">
        <div className="mx-auto flex min-h-0 w-full max-w-3xl flex-col px-5 sm:px-10">
          <div className="min-h-0 grow overflow-y-auto pb-8 pt-4">
            {state.turns.length ? (
              <Thread turns={state.turns} onSend={send} />
            ) : (
              <Welcome onSend={send} />
            )}
            {side && <div className="mx-auto mt-8 flow-root max-w-md lg:hidden">{side}</div>}
          </div>
          <div className="shrink-0 pb-5">
            <Composer busy={state.busy} reply={finishedReply(state.turns)} onSend={send} />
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
        </div>
        {side && (
          <aside className="hidden min-h-0 w-[26rem] overflow-y-auto pb-8 pr-10 pt-2 lg:block">
            {side}
          </aside>
        )}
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
