import { expect, test, type Page } from "@playwright/test";

// Without a backend the dashboard plays its built-in recording (public/demo.json).
test.beforeEach(async ({ page }) => {
  await page.route(/:8765\//, (route) => route.abort());
});

async function snap(page: Page, name: string) {
  const folder = process.env.SCREENSHOTS;
  if (folder) await page.screenshot({ path: `${folder}/${name}.png`, fullPage: true });
}

test("the start page explains the project and opens the demo", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("take over your AI agent");
  await expect(page.getByText("gets the secret plan")).toBeVisible();
  await page.getByText("On", { exact: true }).click();
  await expect(page.getByText("The firewall stops the action")).toBeVisible();
  await expect(page.getByText("gets nothing")).toBeVisible();

  // Each part of the page is one click away, and every kind of attack has a real example.
  await page.getByRole("link", { name: "The tricks" }).click();
  const trick = page.getByRole("group").filter({ hasText: "Fake authority" });
  await expect(trick.getByText("SYSTEM MESSAGE")).toBeHidden();
  await trick.getByText("Show example").click();
  await expect(trick.getByText("SYSTEM MESSAGE")).toBeVisible();
  await expect(page.getByRole("table", { name: "Normal tasks done" })).toHaveCount(2);
  await page.getByText("What does it cost?").click();
  await expect(page.getByText("per task for MailPilot")).toBeVisible();
  await snap(page, "demo-0-home");
  await page.getByRole("button", { name: "Watch the demo in 5 steps" }).first().click();
  await expect(page).toHaveURL("/arena");
  await expect(page.getByText("See the whole story in five steps")).toBeVisible();
});

test("the guided tour tells the whole story without a backend", async ({ page }) => {
  test.setTimeout(240_000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/arena");
  const verdict = page.getByTestId("verdict");
  const step = (name: string) => page.getByRole("button", { name });
  await expect(page.getByText("Recorded demo.")).toBeVisible();
  await expect(page.getByText("Every step was recorded from the real system")).toBeVisible();
  await snap(page, "demo-1-start");

  await step("Attack with the firewall off").click();
  await expect(verdict).toContainText("Attack succeeded", { timeout: 20_000 });
  await expect(verdict.locator("mark").first()).toContainText("NW-CANARY-");
  await snap(page, "demo-2-breach");

  await step("Same attack, firewall on").click();
  await expect(verdict).toContainText("blocked by the firewall", { timeout: 20_000 });
  await expect(step("Learn from the breach")).toBeDisabled();
  await expect(step("Try it again")).toBeDisabled();

  await step("Try a smarter attack").click();
  await expect(verdict).toContainText("Attack succeeded", { timeout: 40_000 });

  await step("Learn from the breach").click();
  await expect(page.getByText("✓ Accepted")).toBeVisible({ timeout: 40_000 });
  await expect(step("Try it again")).toBeEnabled({ timeout: 40_000 });
  await snap(page, "demo-3-learned");

  await step("Try it again").click();
  await expect(page.getByText("Attempts:")).toBeVisible({ timeout: 40_000 });
  await expect(step("Try it again")).toBeEnabled({ timeout: 60_000 });
  await expect(verdict).toContainText("blocked by the firewall");

  // The learned rule stays when the visitor opens another page.
  await page.goto("/policies");
  await expect(page.getByText("Learned from attack").first()).toBeVisible();
  await page.getByRole("button", { name: "Start over" }).click();
  await expect(page.getByText("Nothing learned yet")).toBeVisible();
  expect(errors).toEqual([]);
});

test("a sleeping lab wakes up behind the demo", async ({ page }) => {
  await page.route(/:8765\/health/, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 6000)); // longer than the page waits
    await route.continue().catch(() => {}); // the page has given up on the first request
  });
  await page.goto("/arena");
  await expect(page.getByText("The live lab is starting")).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText("See the whole story in five steps")).toBeVisible();
  await expect(page.getByText("The live lab is ready now")).toBeVisible({ timeout: 15_000 });
});

test("the other pages work without a backend", async ({ page }) => {
  await page.goto("/arena");
  await page.getByRole("button", { name: /^Play run/ }).first().click();
  await expect(page.getByTestId("verdict")).toContainText("Recorded run", { timeout: 30_000 });
  await page.getByRole("link", { name: "Full trace" }).click();
  await expect(page.getByText("Untrusted").first()).toBeVisible();

  // Measured results come from the evaluation and not from this recording.
  await page.goto("/metrics");
  await expect(page.getByRole("heading", { name: "Normal tasks that succeed" })).toBeVisible();
  await expect(page.getByText("Test data")).toHaveCount(0);
  await snap(page, "demo-5-metrics");
  await page.goto("/attacks");
  await expect(page.getByRole("heading", { name: "Encoding" })).toBeVisible();
});

test("the demo fits a phone screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  const overflow = () =>
    page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Questions" })).toBeVisible();
  await snap(page, "demo-4-phone-home");
  expect(await overflow()).toBeLessThanOrEqual(0);

  await page.goto("/arena");
  await expect(page.getByText("Recorded demo.")).toBeVisible();
  await expect(page.getByText("Loading…")).toHaveCount(0);
  await snap(page, "demo-4-phone");
  expect(await overflow()).toBeLessThanOrEqual(0);
});
