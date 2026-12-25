import { expect, test } from "vitest";
import { slots, whenLabel } from "./schedule";

const NOW = new Date("2026-12-25T10:07:00+05:30");

test("days are counted in India, wherever the browser is", () => {
  expect(whenLabel("2026-12-25T20:00:00+05:30", NOW)).toBe("8:00 pm today");
  expect(whenLabel("2026-12-26T00:15:00+05:30", NOW)).toBe("12:15 am tomorrow");
  expect(whenLabel("2026-12-28T13:30:00+05:30", NOW)).toBe("1:30 pm on Monday");
});

test("slots are half hours, far enough ahead, and stop after tomorrow", () => {
  const all = slots(NOW).map((s) => whenLabel(s, NOW));
  expect(all[0]).toBe("10:30 am today");
  expect(all.at(-1)).toBe("11:30 pm tomorrow");
  expect(slots(new Date("2026-12-25T10:12:00+05:30"))[0]).toBe(
    new Date("2026-12-25T11:00:00+05:30").toISOString(),
  );
});
