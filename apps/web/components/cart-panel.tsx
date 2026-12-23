"use client";

import { ChevronDown, Minus, Plus, TriangleAlert, X } from "lucide-react";
import { type Cart, type CartLine, rupees } from "@/lib/genie";
import { Plate } from "./plate";

/** The live cart. Changes made here or by Genie both land in it. */
export function CartPanel({
  cart,
  disabled,
  onQuantity,
  children,
}: {
  cart: Cart;
  disabled: boolean;
  onQuantity: (dishId: string, quantity: number) => void;
  children?: React.ReactNode;
}) {
  const plates = cart.items.slice(0, 3);
  return (
    <section
      aria-label="Your cart"
      className="rise mt-24 flow-root rounded-[2rem] bg-gradient-to-b from-raised to-room px-6 pb-6 shadow-[0_30px_60px_-30px_#000]"
    >
      <div className="-mt-24 mb-5 flex justify-center">
        {plates.map((item, i) => (
          <Plate
            key={item.dish_id}
            name={item.name}
            size={plates.length > 1 ? 144 : 196}
            className={i ? "-ml-14" : ""}
          />
        ))}
      </div>
      <h2 className="text-center text-2xl">{cart.restaurant?.name}</h2>
      <ul className="mt-5 space-y-5">
        {cart.items.map((item) => (
          <Line key={item.dish_id} item={item} disabled={disabled} onQuantity={onQuantity} />
        ))}
      </ul>
      <details className="group mt-6 border-t border-line pt-4">
        <summary className="flex cursor-pointer list-none items-center justify-between [&::-webkit-details-marker]:hidden">
          <span className="flex items-center gap-1.5 text-haze">
            Total with every fee
            <ChevronDown
              aria-hidden
              className="size-4 transition-transform group-open:rotate-180"
            />
          </span>
          <span className="text-2xl font-semibold tabular-nums">
            {rupees(cart.pricing.total_paise)}
          </span>
        </summary>
        <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1.5 text-[0.95rem] text-haze">
          {cart.pricing.lines.map((line) => (
            <div key={line.code} className="contents">
              <dt>{line.label}</dt>
              <dd className="text-right tabular-nums">{rupees(line.amount_paise)}</dd>
            </div>
          ))}
        </dl>
      </details>
      {children}
    </section>
  );
}

const DIET_MARK = {
  veg: { label: "Vegetarian", color: "border-leaf", dot: "rounded-full bg-leaf" },
  egg: { label: "Contains egg", color: "border-turmeric", dot: "rounded-full bg-turmeric" },
  nonveg: {
    label: "Contains meat or fish",
    color: "border-rose",
    dot: "bg-rose [clip-path:polygon(50%_0,100%_100%,0_100%)]",
  },
};

function Line({
  item,
  disabled,
  onQuantity,
}: {
  item: CartLine;
  disabled: boolean;
  onQuantity: (dishId: string, quantity: number) => void;
}) {
  const mark = DIET_MARK[item.veg_type];
  const Less = item.quantity === 1 ? X : Minus;
  const button =
    "grid size-10 place-items-center rounded-full transition-colors hover:bg-line disabled:opacity-40";
  return (
    <li>
      <div className="flex items-start gap-3">
        <span
          role="img"
          aria-label={mark.label}
          title={mark.label}
          className={`mt-1 grid size-4 shrink-0 place-items-center rounded-[3px] border-2 ${mark.color}`}
        >
          <span className={`size-1.5 ${mark.dot}`} />
        </span>
        <span className="min-w-0 grow leading-snug">
          {item.name}
          <span className="block text-[0.95rem] tabular-nums text-haze">
            {rupees(item.line_total_paise)}
          </span>
        </span>
        <span className="flex shrink-0 items-center rounded-full bg-night">
          <button
            type="button"
            className={button}
            disabled={disabled}
            aria-label={item.quantity === 1 ? `Remove ${item.name}` : `One less ${item.name}`}
            onClick={() => onQuantity(item.dish_id, item.quantity - 1)}
          >
            <Less aria-hidden className="size-4" />
          </button>
          <span className="w-5 text-center tabular-nums" aria-label={`Quantity ${item.quantity}`}>
            {item.quantity}
          </span>
          <button
            type="button"
            className={button}
            disabled={disabled || item.quantity >= 20}
            aria-label={`One more ${item.name}`}
            onClick={() => onQuantity(item.dish_id, item.quantity + 1)}
          >
            <Plus aria-hidden className="size-4" />
          </button>
        </span>
      </div>
      {!item.verdict.allowed && (
        <p className="mt-2 flex gap-2 text-[0.95rem] text-turmeric">
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
          {item.verdict.violations[0]?.message}
        </p>
      )}
    </li>
  );
}
