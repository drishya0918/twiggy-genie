import { expect, test } from "vitest";
import { allergenList, list } from "./group";

test("lists read like a person wrote them", () => {
  expect(list([])).toBe("");
  expect(list(["Asha"])).toBe("Asha");
  expect(list(["Asha", "Ravi"])).toBe("Asha and Ravi");
  expect(allergenList(["peanut", "tree_nut", "egg"])).toBe("peanut, tree nuts and egg");
});
