"use client";

import { CalendarClock, Clock, MapPin, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { type Preview, rupees } from "@/lib/genie";
import { slots, whenLabel } from "@/lib/schedule";
import { Split } from "./split";

const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

function useSecondsLeft(until: string) {
  const left = () => Math.max(0, Math.round((Date.parse(until) - Date.now()) / 1000));
  const [seconds, setSeconds] = useState(left);
  useEffect(() => {
    const timer = setInterval(() => setSeconds(left()), 1000);
    return () => clearInterval(timer);
  });
  return seconds;
}

/**
 * The yes. It is tied to one preview: the button sends that preview's own id, and the
 * server refuses it if the cart, total or address has changed, or after five minutes.
 */
export function ConfirmCard({
  preview,
  stepUp,
  disabled,
  onYes,
  onNo,
  onReview,
}: {
  preview: Preview;
  stepUp: boolean;
  disabled: boolean;
  /** The time picked on the card, or "now". */
  onYes: (placeAt: string) => void;
  onNo: () => void;
  onReview: () => void;
}) {
  const seconds = useSecondsLeft(preview.expires_at);
  const total = preview.pricing.total_paise;
  const [now] = useState(() => new Date());
  const [placeAt, setPlaceAt] = useState(preview.place_at ?? "now");
  const later = placeAt === "now" ? null : whenLabel(placeAt, now);
  const times = slots(now);
  if (placeAt !== "now" && !times.includes(placeAt)) times.unshift(placeAt);
  const { p50_minutes, p90_minutes } = preview.eta;
  if (seconds === 0) {
    return (
      <div className="mt-6">
        <p className="mb-4 text-haze">This price was held for five minutes and has expired.</p>
        <button type="button" className="btn btn-red w-full" disabled={disabled} onClick={onReview}>
          Check the price again
        </button>
      </div>
    );
  }
  return (
    <section aria-label="Confirm your order" className="mt-6">
      <dl className="space-y-2 text-[0.95rem]">
        <div className="flex gap-3">
          <dt>
            <Clock aria-label="Arrives in" className="mt-0.5 size-4 text-haze" />
          </dt>
          <dd>
            {p50_minutes} to {p90_minutes} minutes{later && " after it goes out"}
          </dd>
        </div>
        <div className="flex gap-3">
          <dt>
            <MapPin aria-label="Delivered to" className="mt-0.5 size-4 text-haze" />
          </dt>
          <dd className="min-w-0 break-words">
            {preview.deliver_to.line}
            {!preview.deliver_to.line.includes(preview.deliver_to.city) &&
              `, ${preview.deliver_to.city}`}
          </dd>
        </div>
      </dl>
      <Split shares={preview.shares ?? []} />
      <label className="mt-5 flex items-center gap-3 border-t border-line pt-4 text-[0.95rem]">
        <CalendarClock aria-hidden className="size-4 shrink-0 text-haze" />
        <span className="shrink-0">Send it</span>
        <select
          className="min-h-11 min-w-0 grow rounded-full bg-night px-4"
          value={placeAt}
          disabled={disabled || stepUp}
          onChange={(e) => setPlaceAt(e.target.value)}
        >
          <option value="now">Now</option>
          {times.map((at) => (
            <option key={at} value={at}>
              {whenLabel(at, now)}
            </option>
          ))}
        </select>
      </label>
      {later && (
        <p className="mt-2 text-sm text-haze">
          Price, opening hours and allergies are checked again then. If anything changed, it&apos;s
          cancelled and you&apos;re told why.
        </p>
      )}
      {preview.step_up_required && (
        <div className="mt-4 flex gap-3 rounded-2xl bg-turmeric/12 px-4 py-3 text-[0.95rem]">
          <ShieldAlert aria-hidden className="mt-0.5 size-5 shrink-0 text-turmeric" />
          <p>
            {preview.step_up_reasons.some((r) => r.code === "OVER_BUDGET")
              ? "This is over your usual budget"
              : "This is a big order"}
            , so Genie asks twice.
          </p>
        </div>
      )}
      <button
        type="button"
        className="btn btn-red mt-5 min-h-14 w-full text-lg"
        disabled={disabled}
        onClick={() => onYes(placeAt)}
      >
        {stepUp
          ? `Yes, ${rupees(total)} is right`
          : later
            ? `Yes, schedule for ${rupees(total)}`
            : `Yes, order for ${rupees(total)}`}
      </button>
      <div className="mt-2 flex items-center justify-between text-sm text-haze">
        <span className="tabular-nums">Price held for {clock(seconds)}</span>
        <button
          type="button"
          className="min-h-11 px-2 underline underline-offset-4 hover:text-cloud"
          disabled={disabled}
          onClick={onNo}
        >
          Not now
        </button>
      </div>
    </section>
  );
}
