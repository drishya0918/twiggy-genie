"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Notice } from "@/components/notice";
import { OrderCard } from "@/components/order-card";
import { Plate } from "@/components/plate";
import { type ApiError, api } from "@/lib/api";
import { type Order, rupees } from "@/lib/genie";
import { useRequireSession } from "@/lib/session";
import { isActive, useOrderStream } from "@/lib/use-order";

const day = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "long",
  hour: "numeric",
  minute: "2-digit",
  timeZone: "Asia/Kolkata",
});

export function OrderList() {
  const ready = useRequireSession();
  const [orders, setOrders] = useState<Order[]>();
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (ready) api<Order[]>("/api/orders").then(setOrders).catch(setError);
  }, [ready]);

  // Someone may get here while Genie is still placing the order, so keep looking until
  // there is one to follow. After that its own stream takes over.
  const waiting = ready && !error && !isActive(orders?.[0] ?? null);
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible")
        api<Order[]>("/api/orders").then(setOrders).catch(() => undefined);
    }, 3000);
    return () => clearInterval(timer);
  }, [waiting]);

  const update = useCallback(
    (next: Order) => setOrders((all) => all?.map((o) => (o.order_id === next.order_id ? next : o))),
    [],
  );
  const live = orders?.[0] ?? null;
  useOrderStream(live?.order_id ?? null, isActive(live), update);

  if (error)
    return (
      <div className="mt-8 max-w-xl">
        <Notice title={error.message} detail={error.hint} />
      </div>
    );
  if (!orders)
    return (
      <div
        aria-busy="true"
        aria-label="Loading your orders"
        className="mt-10 h-72 max-w-md animate-pulse rounded-[2rem] bg-card"
      />
    );
  if (!live)
    return (
      <div className="mt-6 max-w-xl">
        <p className="text-lg text-haze">
          Nothing yet. Tell Genie what you&apos;re craving and your first plate will show up here.
        </p>
        <Link href="/chat" className="btn btn-red mt-7">
          Ask Genie
        </Link>
      </div>
    );
  const past = orders.slice(1);
  return (
    <div className="mt-8 grid gap-x-20 gap-y-14 lg:grid-cols-[24rem_1fr]">
      <OrderCard order={live} onOrder={update} />
      {past.length > 0 && (
        <section aria-labelledby="past" className="lg:pt-10">
          <h2 id="past" className="text-3xl">
            Before that
          </h2>
          <ul className="mt-4 divide-y divide-line">
            {past.map((order) => (
              <li key={order.order_id} className="flex items-center gap-5 py-4">
                <Plate name={order.items[0]?.name ?? ""} size={72} className="shrink-0" />
                <div className="min-w-0 grow">
                  <p>{order.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}</p>
                  <p className="text-[0.95rem] text-haze">
                    {order.restaurant_name},{" "}
                    {order.status === "SCHEDULED" ? "goes out" : ""}{" "}
                    {day.format(new Date(order.placed_at))}
                    {order.status === "CANCELLED" && ", cancelled"}
                  </p>
                </div>
                <span className="tabular-nums">{rupees(order.total_paise)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
