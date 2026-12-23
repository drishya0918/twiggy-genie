"use client";

import { useEffect } from "react";
import { authorized } from "./api";
import { type Order, readEvents } from "./genie";

export const isActive = (order: Order | null) =>
  order !== null && order.status !== "DELIVERED" && order.status !== "CANCELLED";

/** Follows one order until it ends. Reconnects after a dropped connection. */
export function useOrderStream(
  orderId: string | null,
  active: boolean,
  onOrder: (order: Order) => void,
) {
  useEffect(() => {
    if (!orderId || !active) return;
    const stop = new AbortController();
    const follow = async () => {
      while (!stop.signal.aborted) {
        try {
          const response = await authorized(`/api/orders/${orderId}/stream`, {
            signal: stop.signal,
          });
          if (response.status === 404 || response.status === 401) return;
          if (response.ok && response.body) {
            for await (const event of readEvents(response.body)) {
              const order = event.data as unknown as Order;
              onOrder(order);
              if (!isActive(order)) return;
            }
          }
        } catch {
          // Offline or a deploy: try again below.
        }
        await new Promise((resolve) => setTimeout(resolve, 3000));
      }
    };
    void follow();
    return () => stop.abort();
  }, [orderId, active, onOrder]);
}
