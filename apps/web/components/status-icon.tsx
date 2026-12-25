import { CalendarClock, Check, ChefHat, CookingPot, House, Bike, X, type LucideIcon } from "lucide-react";
import type { OrderStatus } from "@/lib/genie";

const ICONS: Record<OrderStatus, LucideIcon> = {
  SCHEDULED: CalendarClock,
  PLACED: Check,
  ACCEPTED: ChefHat,
  PREPARING: CookingPot,
  OUT_FOR_DELIVERY: Bike,
  DELIVERED: House,
  CANCELLED: X,
};

export function StatusIcon({ status, reached = true }: { status: OrderStatus; reached?: boolean }) {
  const Icon = ICONS[status];
  const tone = !reached
    ? "bg-raised text-haze"
    : status === "CANCELLED"
      ? "bg-turmeric text-night"
      : "bg-leaf text-night";
  return (
    <span className={`grid size-9 shrink-0 place-items-center rounded-full ${tone}`}>
      <Icon aria-hidden className="size-[1.1rem]" />
    </span>
  );
}
