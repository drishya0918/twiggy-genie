/** Genie's event stream, and the conversation it builds. Pure, so it can be tested. */

export type Violation = { code: string; rule: string; message: string };
export type CartLine = {
  dish_id: string;
  name: string;
  quantity: number;
  unit_price_inr: number;
  line_total_paise: number;
  veg_type: "veg" | "egg" | "nonveg";
  allergens: string[];
  verdict: { allowed: boolean; violations: Violation[] };
};
export type Pricing = {
  items_subtotal_paise: number;
  lines: { code: string; label: string; amount_paise: number }[];
  total_paise: number;
};
export type Cart = {
  restaurant: { id: string; name: string } | null;
  items: CartLine[];
  item_count: number;
  pricing: Pricing;
  budget_inr: number | null;
  over_budget: boolean;
  blocked_items: string[];
};
export type Share = { name: string; dish: string | null; total_paise: number };
export type Preview = {
  confirmation_id: string;
  expires_at: string;
  restaurant_name: string;
  items: CartLine[];
  pricing: Pricing;
  deliver_to: { line: string; city: string };
  eta: { p50_minutes: number; p90_minutes: number };
  step_up_required: boolean;
  step_up_reasons: { code: string; message: string }[];
  shares?: Share[];
  /** When Genie was asked to send it later. */
  place_at?: string | null;
};
export type OrderStatus =
  | "SCHEDULED"
  | "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";
export type Order = {
  order_id: string;
  status: OrderStatus;
  restaurant_name: string;
  items: { dish_id: string; name: string; quantity: number }[];
  total_paise: number;
  placed_at: string;
  minutes_remaining_p50: number;
  minutes_remaining_p90: number;
  can_cancel: boolean;
  scheduled_for?: string | null;
  timeline: { status: OrderStatus; at: string; note?: string | null }[];
  shares?: Share[];
};
export type Option = {
  dish_id: string;
  name: string;
  restaurant_name: string;
  quantity: number;
  estimated_total_paise: number;
  eta_p50_minutes: number;
  rating: number;
};
export type Step = {
  id: number;
  tool: string;
  args: Record<string, unknown>;
  ok?: boolean;
  duration_ms?: number;
  result?: Record<string, unknown>;
  message?: string;
};
export type GenieEvent = { type: string; data: Record<string, unknown> };

export type GenieTurn = {
  role: "genie";
  text: string;
  done: boolean;
  steps: Step[];
  question?: { reason: string; text: string; options: string[] };
  options?: { title: string; options: Option[] };
  blocked?: { dish_id: string; name: string; violations: Violation[] }[];
  failed?: boolean;
  stats?: { latency_ms: number; cost_micro_usd: number };
};
/** News about an order that arrives on its own, between turns. */
export type NoteTurn = { role: "note"; text: string; status: OrderStatus };
export type Turn = { role: "user"; text: string } | GenieTurn | NoteTurn;

export type Conversation = {
  turns: Turn[];
  busy: boolean;
  cart: Cart | null;
  preview: Preview | null;
  /** "step_up" once the first yes was given and the amount has to be confirmed again. */
  awaiting: "first" | "step_up" | null;
  order: Order | null;
};

export const EMPTY: Conversation = {
  turns: [],
  busy: false,
  cart: null,
  preview: null,
  awaiting: null,
  order: null,
};

export type Action =
  | { type: "ask"; text: string }
  | { type: "event"; event: GenieEvent }
  | { type: "failed"; text: string }
  | { type: "history"; turns: Turn[] }
  | { type: "cart"; cart: Cart }
  | { type: "order"; order: Order | null }
  | { type: "reset" };

/** Updates Genie's latest reply. A note may have arrived after it, so it isn't always last. */
function patchLast(state: Conversation, patch: (turn: GenieTurn) => Partial<GenieTurn>) {
  const at = state.turns.findLastIndex((t) => t.role === "genie");
  const turn = state.turns[at];
  if (turn?.role !== "genie") return state;
  return { ...state, turns: state.turns.with(at, { ...turn, ...patch(turn) }) };
}

export const NEWS: Record<OrderStatus, string> = {
  SCHEDULED: "Scheduled",
  PLACED: "It's time. Your order went to the restaurant",
  ACCEPTED: "The restaurant said yes",
  PREPARING: "Your food is being cooked",
  OUT_FOR_DELIVERY: "It's on the way",
  DELIVERED: "Delivered. Enjoy!",
  CANCELLED: "Order cancelled",
};

export function reduce(state: Conversation, action: Action): Conversation {
  switch (action.type) {
    case "ask": {
      const reply: GenieTurn = { role: "genie", text: "", done: false, steps: [] };
      const turns: Turn[] = [...state.turns, { role: "user", text: action.text }, reply];
      return { ...state, busy: true, turns };
    }
    case "failed":
      return {
        ...patchLast(state, () => ({ text: action.text, done: true, failed: true })),
        busy: false,
      };
    case "history":
      return state.turns.length ? state : { ...state, turns: action.turns };
    case "cart": {
      const cart = action.cart.items.length ? action.cart : null;
      return { ...state, cart, preview: null, awaiting: null };
    }
    case "order": {
      const { order } = action;
      const moved = order && state.order?.order_id === order.order_id;
      if (!moved || state.order?.status === order.status) return { ...state, order };
      // The server says why when it had to cancel a scheduled order.
      const said = order.timeline.at(-1)?.note;
      const reason = said === "Cancelled by user" ? null : said;
      const text = reason ? `${NEWS[order.status]}. ${reason}` : NEWS[order.status];
      const note: NoteTurn = { role: "note", status: order.status, text };
      return { ...state, order, turns: [...state.turns, note] };
    }
    case "reset":
      return { ...EMPTY, cart: state.cart, order: state.order };
    case "event":
      return onEvent(state, action.event);
  }
}

function onEvent(state: Conversation, { type, data }: GenieEvent): Conversation {
  switch (type) {
    case "token":
      return patchLast(state, (t) => ({ text: t.text + String(data.text) }));
    case "tool_started":
      return patchLast(state, (t) => ({ steps: [...t.steps, data as unknown as Step] }));
    case "tool_finished":
      return patchLast(state, (t) => ({
        steps: t.steps.map((s) => (s.id === data.id ? { ...s, ...data } : s)),
      }));
    case "question":
      return patchLast(state, () => ({ question: data as unknown as GenieTurn["question"] }));
    case "options":
      return patchLast(state, () => ({ options: data as unknown as GenieTurn["options"] }));
    case "blocked":
      return patchLast(state, () => ({ blocked: data.dishes as GenieTurn["blocked"] }));
    case "error":
      return patchLast(state, (t) => ({
        failed: true,
        text: t.text || String(data.message ?? ""),
      }));
    case "cart": {
      // Any change to the cart makes the preview on screen stale.
      const cart = data as unknown as Cart;
      return { ...state, cart: cart.items.length ? cart : null, preview: null, awaiting: null };
    }
    case "preview":
      return { ...state, preview: data as unknown as Preview, awaiting: "first" };
    case "order":
      return { ...state, order: data as unknown as Order, preview: null, awaiting: null };
    case "turn_finished": {
      const awaiting = data.awaiting as Conversation["awaiting"];
      const stats = data as unknown as GenieTurn["stats"];
      const next = patchLast(state, () => ({ done: true, stats }));
      return { ...next, busy: false, awaiting, preview: awaiting ? state.preview : null };
    }
    default:
      return state;
  }
}

/** Splits a byte stream into events, however the network cuts it. */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<GenieEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return;
      buffer += decoder.decode(value, { stream: true });
      let end: number;
      while ((end = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, end).split("\n");
        buffer = buffer.slice(end + 2);
        const type = block.find((l) => l.startsWith("event: "))?.slice(7);
        const data = block.find((l) => l.startsWith("data: "))?.slice(6);
        if (type && data) yield { type, data: JSON.parse(data) };
      }
    }
  } finally {
    reader.cancel().catch(() => undefined);
  }
}

export const rupees = (paise: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: paise % 100 ? 2 : 0,
  }).format(paise / 100);
