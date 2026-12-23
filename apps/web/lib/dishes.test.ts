import { existsSync, readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { dishPhoto } from "./dishes";

test("every dish in the dataset has a credited photo", () => {
  const dishes = JSON.parse(readFileSync("../../data/twiggy_genie_v1/dishes.json", "utf8"));
  const credits = JSON.parse(readFileSync("lib/photo-credits.json", "utf8"));
  const credited = new Set(credits.map((c: { file: string }) => `/${c.file}`));
  const photos = new Set<string>(dishes.map((d: { name: string }) => dishPhoto(d.name)));
  expect(photos.size).toBe(46);
  for (const photo of photos) {
    expect(existsSync(`public${photo}`), photo).toBe(true);
    expect(credited.has(photo), photo).toBe(true);
  }
});
