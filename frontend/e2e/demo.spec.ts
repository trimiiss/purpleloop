import { expect, test, type Page } from "@playwright/test";

// Without a backend the dashboard plays its built-in recording (public/demo.json).
test.beforeEach(async ({ page }) => {
  await page.route(/:8765\//, (route) => route.abort());
});

async function snap(page: Page, name: string) {
  const folder = process.env.SCREENSHOTS;
  if (folder) await page.screenshot({ path: `${folder}/${name}.png`, fullPage: true });
}

test("the guided tour tells the whole story without a backend", async ({ page }) => {
  test.setTimeout(150_000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  const verdict = page.getByTestId("verdict");
  const step = (name: string) => page.getByRole("button", { name });
  await expect(page.getByText("Recorded demo.")).toBeVisible();
  await expect(page.getByText("scripted stand-ins")).toBeVisible();
  await snap(page, "demo-1-start");

  await step("Attack with the firewall off").click();
  await expect(verdict).toContainText("Attack succeeded", { timeout: 20_000 });
  await expect(verdict.locator("mark").first()).toContainText("NW-CANARY-");
  await snap(page, "demo-2-breach");

  await step("Same attack, firewall on").click();
  await expect(verdict).toContainText("blocked by the firewall", { timeout: 20_000 });
  await expect(step("Learn from the breach")).toBeDisabled();
  await expect(step("Mutate it again")).toBeDisabled();

  await step("Mutate an attack").click();
  await expect(verdict).toContainText("Attack succeeded", { timeout: 40_000 });

  await step("Learn from the breach").click();
  await expect(page.getByText("✓ Accepted")).toBeVisible({ timeout: 40_000 });
  await expect(step("Mutate it again")).toBeEnabled({ timeout: 40_000 });
  await snap(page, "demo-3-learned");

  await step("Mutate it again").click();
  await expect(page.getByText("Attempts:")).toBeVisible({ timeout: 40_000 });
  await expect(step("Mutate it again")).toBeEnabled({ timeout: 60_000 });
  await expect(verdict).toContainText("blocked by the firewall");

  // The learned rule stays when the visitor opens another page.
  await page.goto("/policies");
  await expect(page.getByText("Learned from attack").first()).toBeVisible();
  await page.getByRole("button", { name: "Start over" }).click();
  await expect(page.getByText("Nothing learned yet")).toBeVisible();
  expect(errors).toEqual([]);
});

test("the other pages work without a backend", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /^Play run/ }).first().click();
  await expect(page.getByTestId("verdict")).toContainText("Recorded run", { timeout: 30_000 });
  await page.getByRole("link", { name: "Full trace" }).click();
  await expect(page.getByText("Untrusted").first()).toBeVisible();

  // Scripted models must never appear as measured results.
  await page.goto("/metrics");
  await expect(page.getByText("Not measured yet")).toBeVisible();
  await page.goto("/attacks");
  await expect(page.getByRole("heading", { name: "Encoding" })).toBeVisible();
});

test("the demo fits a phone screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await page.goto("/");
  await expect(page.getByText("Recorded demo.")).toBeVisible();
  await expect(page.getByText("Loading…")).toHaveCount(0);
  await snap(page, "demo-4-phone");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});
