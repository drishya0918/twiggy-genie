/** Times for "order for later". Every restaurant is in India, so everything is shown in IST. */

const ZONE = "Asia/Kolkata";
const IST_OFFSET_MINUTES = 330;
const clock = new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit", timeZone: ZONE });
const weekday = new Intl.DateTimeFormat("en-IN", { weekday: "long", timeZone: ZONE });

const dayNumber = (at: Date) => Math.floor((at.getTime() / 60_000 + IST_OFFSET_MINUTES) / 1440);

/** "8:00 pm today", "1:30 pm tomorrow", "9:00 am on Sunday" */
export function whenLabel(iso: string, now: Date): string {
  const at = new Date(iso);
  const days = dayNumber(at) - dayNumber(now);
  const day = days === 0 ? "today" : days === 1 ? "tomorrow" : `on ${weekday.format(at)}`;
  return `${clock.format(at).replace(/\s/g, " ")} ${day}`;
}

/** Half-hour slots from about half an hour ahead, through the end of tomorrow. */
export function slots(now: Date): string[] {
  const HALF_HOUR = 30 * 60_000;
  const first = Math.ceil((now.getTime() + 20 * 60_000) / HALF_HOUR) * HALF_HOUR;
  const out: string[] = [];
  for (let at = first; dayNumber(new Date(at)) - dayNumber(now) <= 1; at += HALF_HOUR) {
    out.push(new Date(at).toISOString());
  }
  return out;
}
