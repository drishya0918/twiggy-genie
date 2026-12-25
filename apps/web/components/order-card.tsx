"use client";

import { useState } from "react";
import { ApiError, api } from "@/lib/api";
import { type Order, type OrderStatus, rupees } from "@/lib/genie";
import { whenLabel } from "@/lib/schedule";
import { isActive } from "@/lib/use-order";
import { Notice } from "./notice";
import { Plate } from "./plate";
import { Split } from "./split";
import { StatusIcon } from "./status-icon";

const JOURNEY: OrderStatus[] = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
/** Stage names that are true before the stage is reached, too. */
const STAGE: Record<OrderStatus, string> = {
  SCHEDULED: "Scheduled",
  PLACED: "Placed",
  ACCEPTED: "Accepted",
  PREPARING: "Cooking",
  OUT_FOR_DELIVERY: "On the way",
  DELIVERED: "At your door",
  CANCELLED: "Cancelled",
};
const time = new Intl.DateTimeFormat("en-IN", {
  hour: "numeric",
  minute: "2-digit",
  timeZone: "Asia/Kolkata",
});

function arrival(order: Order): string {
  if (order.status === "DELIVERED") return "Delivered";
  if (order.status === "CANCELLED") return "Cancelled";
  if (order.status === "SCHEDULED" && order.scheduled_for)
    return whenLabel(order.scheduled_for, new Date());
  const { minutes_remaining_p50: soon, minutes_remaining_p90: late } = order;
  if (late <= 1) return "Any minute now";
  return soon < 1 ? `Within ${late} minutes` : `${soon} to ${late} minutes`;
}

/** Where the order is, when it should arrive, and a way out while there still is one. */
export function OrderCard({ order, onOrder }: { order: Order; onOrder: (order: Order) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const reached = new Map(order.timeline.map((e) => [e.status, e.at]));
  const cancelled = order.status === "CANCELLED";
  const journey: OrderStatus[] = order.scheduled_for ? ["SCHEDULED", ...JOURNEY] : JOURNEY;
  const steps = cancelled ? order.timeline.map((e) => e.status) : journey;
  const reason = cancelled && order.timeline.at(-1)?.note;

  async function cancel() {
    setBusy(true);
    setError(null);
    try {
      onOrder(await api<Order>(`/api/orders/${order.order_id}/cancel`, { method: "POST" }));
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-label={`Order from ${order.restaurant_name}`}
      className="rise mt-24 flow-root rounded-[2rem] bg-gradient-to-b from-raised to-room px-6 pb-6 shadow-[0_30px_60px_-30px_#000]"
    >
      <div className="-mt-24 mb-5 flex justify-center">
        {order.items.slice(0, 3).map((item, i) => (
          <Plate
            key={item.dish_id}
            name={item.name}
            size={order.items.length > 1 ? 144 : 196}
            className={i ? "-ml-14" : ""}
          />
        ))}
      </div>
      <h2 className="text-center text-3xl" aria-live="polite">
        {arrival(order)}
      </h2>
      <p className="mt-1 text-center text-haze">
        {isActive(order) ? "from" : ""} {order.restaurant_name}
      </p>
      {reason && reason !== "Cancelled by user" && (
        <div className="mt-4">
          <Notice title={reason} detail="Nothing was ordered." />
        </div>
      )}
      <ol className="mt-7">
        {steps.map((status, i) => {
          const at = reached.get(status);
          const next = steps[i + 1];
          return (
            <li
              key={status}
              aria-current={status === order.status ? "step" : undefined}
              className="relative flex min-h-14 gap-4"
            >
              {next && (
                <span
                  aria-hidden
                  className="absolute bottom-0 left-[1.05rem] top-9 w-1 overflow-hidden bg-raised"
                >
                  <span
                    className={`block size-full origin-top transition-transform duration-700 ease-settle ${cancelled ? "bg-turmeric" : "bg-leaf"} ${reached.has(next) ? "" : "scale-y-0"}`}
                  />
                </span>
              )}
              <StatusIcon status={status} reached={at !== undefined} />
              <span className={`flex grow justify-between gap-3 pt-1.5 ${at ? "" : "text-haze"}`}>
                <span className={status === order.status ? "font-semibold" : ""}>
                  {STAGE[status]}
                </span>
                {at && (
                  <time dateTime={at} className="shrink-0 text-sm leading-7 tabular-nums text-haze">
                    {time.format(new Date(at))}
                  </time>
                )}
              </span>
            </li>
          );
        })}
      </ol>
      <ul className="mt-2 border-t border-line pt-4 text-[0.95rem] text-haze">
        {order.items.map((item) => (
          <li key={item.dish_id}>
            {item.quantity} × {item.name}
          </li>
        ))}
        <li className="mt-1 text-cloud">{rupees(order.total_paise)}</li>
      </ul>
      <Split shares={order.shares ?? []} />
      {error && (
        <div className="mt-4">
          <Notice title={error.message} detail={error.hint} />
        </div>
      )}
      {order.can_cancel && (
        <button
          type="button"
          className="btn btn-quiet mt-5 w-full"
          disabled={busy}
          onClick={cancel}
        >
          {busy ? "Cancelling…" : "Cancel order"}
        </button>
      )}
    </section>
  );
}
