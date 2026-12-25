import { rupees, type Step } from "./genie";

const count = (n: unknown, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** What a tool call did, in the user's words. Falls back to the tool's own name. */
export function describe(step: Step): string {
  const r = step.result ?? {};
  if (step.ok === undefined) {
    const doing: Record<string, string> = {
      search_restaurants: "Searching restaurants",
      get_menu: "Reading the menu",
      add_to_cart: "Updating your cart",
      view_cart: "Checking your cart",
      preview_order: "Working out the total",
      place_order: "Placing your order",
      schedule_order: "Scheduling your order",
      track_order: "Finding your order",
      cancel_order: "Cancelling your order",
    };
    return doing[step.tool] ?? step.tool;
  }
  if (!step.ok) return step.message || `${step.tool} was refused`;
  switch (step.tool) {
    case "search_restaurants":
      return `Found ${count(r.total_matches, "place")} safe for you`;
    case "get_menu":
      return `Read ${r.restaurant}'s menu: ${count(r.dishes, "dish", "dishes")}, ${r.blocked} not for you`;
    case "add_to_cart":
      return `Cart now has ${count(r.items, "item")}`;
    case "view_cart":
      return `Checked your cart: ${count(r.items, "item")}`;
    case "preview_order":
      return `Priced it with every fee: ${r.total}`;
    case "place_order":
      return "Placed your order";
    case "schedule_order":
      return "Scheduled your order";
    case "track_order":
      return "Checked where your order is";
    case "cancel_order":
      return "Cancelled your order";
    default:
      return step.tool;
  }
}

/** Arguments as short label and value pairs, leaving out the ones that only set defaults. */
export function details(step: Step): [string, string][] {
  const skip = new Set(["limit", "dishes_per_restaurant", "open_now", "clear_first"]);
  return Object.entries(step.args)
    .filter(([key, value]) => !skip.has(key) && value !== "" && value !== null)
    .map(([key, value]) => [
      key.replaceAll("_", " ").replace(" inr", ""),
      key.endsWith("_inr") ? rupees(Number(value) * 100) : String(value),
    ]);
}
