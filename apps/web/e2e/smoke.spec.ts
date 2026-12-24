import { expect, type Locator, type Page, test } from "@playwright/test";

const vegetarian = "Vegetarian, no peanuts";

async function sit(page: Page, seat: string) {
  await page.goto("/start");
  await page.getByRole("button", { name: seat }).click();
  await expect(page).toHaveURL(/\/chat$/);
  await expect(page.getByRole("textbox", { name: "Message Genie" })).toBeEditable();
}

test("front page fits the screen without console errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Crave it\./ })).toBeVisible();
  const overflow = await page.evaluate(async () => {
    await document.fonts.ready;
    const root = document.documentElement;
    return root.scrollWidth - root.clientWidth;
  });
  expect(overflow).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("sign in at the vegetarian demo table", async ({ page }) => {
  await sit(page, vegetarian);
  await expect(page.getByRole("heading", { name: "What are you craving?" })).toBeVisible();
});

async function turn(page: Page, button: Locator) {
  const [response] = await Promise.all([
    page.waitForResponse(
      (r) => r.request().method() === "POST" && r.url().endsWith("/api/genie/chat"),
    ),
    button.click(),
  ]);
  if (response.ok()) return;

  const body = await response.json().catch(() => null);
  if (body?.error?.code === "GENIE_RESTING") {
    const reason = "GENIE_RESTING — chat check skipped. Genie is unavailable or over budget.";
    console.warn(`::warning::${reason}`);
    test.skip(true, reason);
  }
  throw new Error(`Genie chat failed (HTTP ${response.status()})`);
}

async function ask(page: Page, message: string) {
  await page.getByRole("textbox", { name: "Message Genie" }).fill(message);
  await turn(page, page.getByRole("button", { name: "Send", exact: true }));
}

// Two paid conversations per run. Confirmation continues the first conversation.
test.describe("Genie", { tag: "@chat" }, () => {
  test.describe.configure({ retries: 0 });

  test("paneer is ordered only after a priced yes", async ({ page, context }) => {
    await sit(page, vegetarian);
    await ask(page, "paneer butter masala please");
    const cart = page.getByRole("region", { name: "Your cart" }).filter({ visible: true });
    const yes = cart.getByRole("button", { name: /^Yes, order for ₹[1-9]/ });
    await expect(yes).toBeEnabled({ timeout: 45_000 });
    await expect(cart).toContainText(/paneer butter masala/i);

    // The cart can hide an order. Check the same session's history in another tab.
    const history = await context.newPage();
    await history.goto("/orders");
    await expect(history.getByText(/^Nothing yet\./)).toBeVisible();
    await history.close();

    await turn(page, yes);
    const order = page.getByRole("region", { name: /^Order from / }).filter({ visible: true });
    const placed = order.getByRole("listitem").filter({ hasText: /^Placed/ }).locator("time");
    await expect(placed).toBeVisible({ timeout: 45_000 });
    await expect(order).toContainText(/paneer butter masala/i);
    const timestamp = await placed.evaluate((time: HTMLTimeElement) => time.dateTime);
    await page.goto("/orders");
    await expect(order).toContainText(/paneer butter masala/i);
    await expect(placed).toHaveAttribute("datetime", timestamp);
  });

  test("prawn curry is refused with safe alternatives", async ({ page }) => {
    await sit(page, "Eats everything but shellfish");
    await ask(page, "I want prawn curry");
    const log = page.getByRole("log", { name: "Conversation with Genie" });
    const refusal = log.getByRole("listitem").filter({ hasText: /prawn curry.*isn't for you/i });
    await expect(refusal.first()).toContainText(/shellfish/i, { timeout: 45_000 });
    const options = log.getByRole("region", { name: "Safe options for you" });
    await expect(options.getByRole("button", { name: /₹/ }).first()).toBeVisible();
  });
});
