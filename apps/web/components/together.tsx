"use client";

import { Check, Copy, Share2, Users, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { ApiError } from "@/lib/api";
import {
  allergenList,
  endGroup,
  type Group,
  myGroup,
  type Plan,
  planGroup,
  removeMember,
  startGroup,
} from "@/lib/group";
import { DIETS } from "@/lib/profile";
import { Notice } from "./notice";
import { Plate } from "./plate";

const dietLabel = (id: string) => DIETS.find((d) => d.id === id)?.label ?? id;

/** Order with friends: share a link, watch the table fill, get one dish each. */
export function Together({
  ready,
  orderId,
  onChosen,
}: {
  ready: boolean;
  orderId?: string;
  onChosen: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [group, setGroup] = useState<Group | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ApiError | null>(null);

  const refresh = useCallback(() => myGroup().then(setGroup), []);

  // Placing the order ends the group, so look again when there's a new one.
  useEffect(() => {
    if (ready) refresh().catch(() => undefined);
  }, [ready, orderId, refresh]);

  // Friends join from their own phones, so keep looking while the panel is open.
  useEffect(() => {
    if (!open || !group) return;
    const timer = setInterval(() => refresh().catch(() => undefined), 4000);
    return () => clearInterval(timer);
  }, [open, group, refresh]);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setProblem(null);
    try {
      await work();
    } catch (e) {
      setProblem(e as ApiError);
    } finally {
      setBusy(false);
    }
  }

  function show() {
    setPlan(null);
    setProblem(null);
    setOpen(true);
    dialog.current?.showModal();
    refresh().catch(() => undefined);
  }

  const people = group?.members.length ?? 0;
  return (
    <>
      <button
        type="button"
        className="flex min-h-11 items-center gap-2 underline underline-offset-4 hover:text-cloud"
        onClick={show}
      >
        <Users aria-hidden className="size-4" />
        {people > 0 ? `Your table of ${people + 1}` : "Order with friends"}
      </button>
      <dialog
        ref={dialog}
        aria-labelledby="together-title"
        onClose={() => setOpen(false)}
        className="m-auto w-[min(34rem,calc(100vw-2rem))] overflow-visible rounded-[2rem] border border-line bg-room p-0 text-cloud shadow-[0_40px_90px_-20px_#000] backdrop:bg-night/80"
      >
        <div className="max-h-[85dvh] overflow-y-auto p-6 sm:p-9">
          <div className="flex items-start justify-between gap-6">
            <h2 id="together-title" className="text-4xl">
              {plan ? plan.restaurant : "Order together"}
            </h2>
            <button
              type="button"
              aria-label="Close"
              className="btn btn-quiet size-11 min-h-0 shrink-0 p-0"
              onClick={() => dialog.current?.close()}
            >
              <X aria-hidden className="size-5" />
            </button>
          </div>

          {plan ? (
            <Chosen
              plan={plan}
              onTotal={() => {
                dialog.current?.close();
                onChosen();
              }}
            />
          ) : group ? (
            <Table
              group={group}
              busy={busy}
              onRemove={(id) => run(() => removeMember(id).then(refresh))}
              onEnd={() => run(() => endGroup().then(() => setGroup(null)))}
              onChoose={() => run(() => planGroup().then(setPlan))}
            />
          ) : (
            <>
              <p className="mt-4 text-haze">
                Send one link. Everyone says what they eat, no account needed, and Genie finds one
                restaurant with a safe dish for each of you.
              </p>
              <button
                type="button"
                className="btn btn-red mt-8 w-full"
                disabled={busy}
                onClick={() => run(() => startGroup().then(setGroup))}
              >
                Get a link
              </button>
            </>
          )}
          {problem && (
            <div className="mt-5">
              <Notice title={problem.message} detail={problem.hint} />
            </div>
          )}
        </div>
      </dialog>
    </>
  );
}

function Table({
  group,
  busy,
  onRemove,
  onEnd,
  onChoose,
}: {
  group: Group;
  busy: boolean;
  onRemove: (id: string) => void;
  onEnd: () => void;
  onChoose: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const link = `${window.location.origin}/join/${group.code}`;

  async function share() {
    if (navigator.share) {
      await navigator.share({ title: "Let's order together", url: link }).catch(() => undefined);
      return;
    }
    await navigator.clipboard.writeText(link).then(
      () => setCopied(true),
      () => setCopied(false),
    );
  }
  const Icon = copied ? Check : "share" in navigator ? Share2 : Copy;

  return (
    <>
      <div className="mt-6 flex gap-2">
        <input
          readOnly
          aria-label="Link for your friends"
          className="field text-sm"
          value={link}
          onFocus={(e) => e.target.select()}
        />
        <button type="button" className="btn btn-white shrink-0 px-5" onClick={share}>
          <Icon aria-hidden className="size-4" />
          {copied ? "Copied" : "Share"}
        </button>
      </div>

      <ul className="mt-7 divide-y divide-line" aria-live="polite">
        <li className="flex items-center gap-4 py-3">
          <Seat name="You" />
          <span className="font-medium">You</span>
        </li>
        {group.members.map((m) => (
          <li key={m.id} className="rise flex items-center gap-4 py-3">
            <Seat name={m.name} />
            <span className="min-w-0 grow">
              <span className="block truncate font-medium">{m.name}</span>
              <span className="block text-sm text-haze">
                {dietLabel(m.diet)}
                {m.allergens.length > 0 && `, allergic to ${allergenList(m.allergens)}`}
              </span>
            </span>
            <button
              type="button"
              aria-label={`Remove ${m.name}`}
              className="btn btn-quiet size-11 min-h-0 shrink-0 p-0"
              disabled={busy}
              onClick={() => onRemove(m.id)}
            >
              <X aria-hidden className="size-4" />
            </button>
          </li>
        ))}
      </ul>

      <p className="mt-4 text-sm text-haze">
        {group.members.length === 0
          ? "Friends appear here as they join."
          : group.avoiding.length > 0
            ? `Nobody's dish will contain ${allergenList(group.avoiding)}.`
            : "No allergies at this table."}
      </p>
      <button
        type="button"
        className="btn btn-red mt-6 w-full"
        disabled={busy || group.members.length === 0}
        onClick={onChoose}
      >
        {busy ? "Finding a place for everyone…" : "Choose for everyone"}
      </button>
      <button
        type="button"
        className="mx-auto mt-4 block min-h-11 text-sm text-haze underline underline-offset-4 hover:text-cloud"
        disabled={busy}
        onClick={onEnd}
      >
        End the group order
      </button>
    </>
  );
}

function Seat({ name }: { name: string }) {
  return (
    <span
      aria-hidden
      className="grid size-11 shrink-0 place-items-center rounded-full bg-raised font-display text-lg"
    >
      {name.trim().charAt(0).toUpperCase()}
    </span>
  );
}

function Chosen({ plan, onTotal }: { plan: Plan; onTotal: () => void }) {
  return (
    <>
      <ul className="mt-7 grid grid-cols-2 gap-x-4 gap-y-7 sm:grid-cols-3">
        {plan.picks.map((pick, i) => (
          <li
            key={`${pick.member}-${i}`}
            className="rise flex flex-col items-center text-center"
            style={{ animationDelay: `${i * 70}ms`, animationFillMode: "backwards" }}
          >
            <Plate name={pick.dish} size={104} />
            <span className="mt-3 font-medium">{pick.member}</span>
            <span className="text-sm text-haze">{pick.dish}</span>
          </li>
        ))}
      </ul>
      <button type="button" className="btn btn-red mt-9 w-full" onClick={onTotal}>
        See the total
      </button>
      <p className="mt-3 text-center text-sm text-haze">Nothing is ordered until you say yes.</p>
    </>
  );
}
