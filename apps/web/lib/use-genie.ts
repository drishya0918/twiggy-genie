"use client";

import { useCallback, useEffect, useReducer, useRef } from "react";
import { ApiError, api, authorized, toError } from "./api";
import { isActive, useOrderStream } from "./use-order";
import { type Cart, EMPTY, type Order, readEvents, reduce, type Turn } from "./genie";

type Message = { role: "user" | "assistant"; content: string };

export function useGenie(ready: boolean) {
  const [state, dispatch] = useReducer(reduce, EMPTY);
  const running = useRef(false);

  const loadCart = useCallback(async () => {
    dispatch({ type: "cart", cart: await api<Cart>("/api/cart") });
  }, []);

  useEffect(() => {
    if (!ready) return;
    loadCart().catch(() => undefined);
    // Pick up an order that is still on its way, after a reload or on another device.
    api<Order[]>("/api/orders")
      .then(([latest]) => {
        if (latest && isActive(latest)) dispatch({ type: "order", order: latest });
      })
      .catch(() => undefined);
    api<{ messages: Message[] }>("/api/genie/conversation")
      .then(({ messages }) => {
        const turns = messages.map((m): Turn =>
          m.role === "user"
            ? { role: "user", text: m.content }
            : { role: "genie", text: m.content, done: true, steps: [] },
        );
        dispatch({ type: "history", turns });
      })
      .catch(() => undefined);
  }, [ready, loadCart]);

  const onOrder = useCallback((order: Order) => dispatch({ type: "order", order }), []);
  useOrderStream(state.order?.order_id ?? null, isActive(state.order), onOrder);

  /** One turn. `extra` carries the button presses that are more than words. */
  const send = useCallback(
    async (text: string, extra: { confirm?: string; place_at?: string; review?: boolean } = {}) => {
      if (running.current) return;
      running.current = true;
      dispatch({ type: "ask", text });
      try {
        const response = await authorized("/api/genie/chat", {
          method: "POST",
          body: JSON.stringify({ message: text, ...extra }),
        });
        if (!response.ok || !response.body) throw await toError(response);
        let finished = false;
        for await (const event of readEvents(response.body)) {
          dispatch({ type: "event", event });
          finished ||= event.type === "turn_finished";
        }
        if (!finished) {
          dispatch({
            type: "failed",
            text: "The connection dropped. Check your cart, then try again.",
          });
          await loadCart().catch(() => undefined);
        }
      } catch (e) {
        const problem = e instanceof ApiError ? `${e.message} ${e.hint}` : "Something went wrong.";
        dispatch({ type: "failed", text: problem.trim() });
      } finally {
        running.current = false;
      }
    },
    [loadCart],
  );

  const setQuantity = useCallback(async (dishId: string, quantity: number) => {
    const cart = await api<Cart>(`/api/cart/items/${dishId}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    });
    dispatch({ type: "cart", cart });
  }, []);

  const reset = useCallback(async () => {
    await api("/api/genie/conversation", { method: "DELETE" }).catch(() => undefined);
    dispatch({ type: "reset" });
  }, []);

  return { state, dispatch, send, setQuantity, reset };
}
