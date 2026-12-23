import { Ban } from "lucide-react";
import { type GenieTurn, type Option, rupees } from "@/lib/genie";
import { Plate } from "./plate";

/** Which dish was refused, and the rule that refused it. Straight from the server. */
export function Blocked({ dishes }: { dishes: NonNullable<GenieTurn["blocked"]> }) {
  // Sizes of one dish share a reason: say it once.
  const seen = new Map(dishes.map((d) => [d.name.split(" (")[0], d]));
  return (
    <ul className="rise space-y-3">
      {[...seen].map(([name, dish]) => (
        <li key={dish.dish_id} className="flex items-center gap-4 rounded-3xl bg-card p-3 pr-5">
          <span className="relative shrink-0">
            <Plate name={dish.name} size={68} className="opacity-45 grayscale" />
            <Ban
              aria-hidden
              className="absolute inset-0 m-auto size-9 text-turmeric"
              strokeWidth={2.5}
            />
          </span>
          <span className="leading-snug">
            {name} isn&apos;t for you
            {dish.violations.map((v) => (
              <span key={v.code} className="block text-[0.95rem] text-haze">
                {v.message}
              </span>
            ))}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** Safe dishes to choose from. Tapping one asks Genie for it; nothing is ordered. */
export function Options({
  title,
  options,
  disabled,
  onPick,
}: {
  title: string;
  options: Option[];
  disabled: boolean;
  onPick: (text: string) => void;
}) {
  return (
    <section aria-label={title} className="rise">
      <p className="mb-2 text-[0.95rem] text-haze">{title}</p>
      <ul className="-mx-5 flex snap-x gap-4 overflow-x-auto px-5 pb-3 pt-14 sm:mx-0 sm:grid sm:grid-cols-3 sm:overflow-visible sm:px-0">
        {options.map((o) => (
          <li key={o.dish_id} className="w-52 shrink-0 snap-start sm:w-auto">
            <button
              type="button"
              disabled={disabled}
              onClick={() =>
                onPick(
                  `${o.quantity > 1 ? `${o.quantity} ` : ""}${o.name} from ${o.restaurant_name}`,
                )
              }
              className="flex h-full w-full flex-col rounded-3xl bg-gradient-to-b from-raised to-room px-4 pb-4 text-left leading-snug transition-transform duration-300 ease-settle enabled:hover:-translate-y-1 disabled:opacity-60"
            >
              <Plate name={o.name} size={108} className="-mt-13 mb-3 self-center" />
              {o.name}
              <span className="text-sm text-haze">{o.restaurant_name}</span>
              <span className="mt-auto flex items-baseline justify-between pt-3">
                <span className="text-rose">{rupees(o.estimated_total_paise)}</span>
                <span className="text-sm text-haze">{o.eta_p50_minutes} min</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      <p className="text-sm text-haze">Prices are estimates with every fee included.</p>
    </section>
  );
}
