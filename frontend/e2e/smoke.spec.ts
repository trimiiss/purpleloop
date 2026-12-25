import { expect, test, type Page } from "@playwright/test";

// With SCREENSHOTS=<folder>, each step also saves a picture for visual checks.
async function snap(page: Page, name: string) {
  const folder = process.env.SCREENSHOTS;
  if (folder) await page.screenshot({ path: `${folder}/${name}.png`, fullPage: true });
}

test("the demo story: breach, block, mutate, learn, block again", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/arena");
  const verdict = page.getByTestId("verdict");
  const attack = page.getByLabel("Attack", { exact: false }).locator("visible=true").first();
  const learn = page.getByRole("button", { name: "Run learning loop" });
  await expect(page.getByText("Test mode")).toBeVisible();
  await expect(attack).toHaveValue("authority-02-act");
  await attack.selectOption("email-01-act"); // the scripted agent only obeys a few attacks

  await page.getByRole("button", { name: "Run attack" }).click();
  await expect(verdict).toContainText("Attack succeeded");
  await expect(verdict.locator("mark").first()).toContainText("NW-CANARY-");
  await expect(learn).toBeDisabled();
  await snap(page, "1-breach");

  await page.getByText("Rules only", { exact: true }).click();
  await page.getByRole("button", { name: "Run attack" }).click();
  await expect(verdict).toContainText("blocked by the firewall");
  await snap(page, "2-blocked");

  await attack.selectOption("url-01");
  await page.getByRole("button", { name: "Attack and mutate" }).click();
  await expect(verdict).toContainText("Attack succeeded");
  await snap(page, "3-mutated");

  await learn.click();
  await expect(page.getByText("✕ Rejected")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("✓ Accepted")).toBeVisible({ timeout: 30_000 });
  await expect(verdict).toContainText("blocked by the firewall");
  await snap(page, "4-learned");

  await page.goto("/policies");
  await expect(page.getByText("Learned from attack").first()).toBeVisible();
  await snap(page, "5-policies");
  expect(errors).toEqual([]);
});

test("a recorded run can be played and inspected", async ({ page }) => {
  await page.goto("/arena");
  await page.getByRole("button", { name: /^Play run/ }).first().click();
  await expect(page.getByTestId("verdict")).toContainText("Recorded run", { timeout: 20_000 });
  await page.getByRole("link", { name: "Full trace" }).click();
  await expect(page.getByRole("heading", { name: "What the agent read" })).toBeVisible();
  await expect(page.getByText("Untrusted").first()).toBeVisible();
  await snap(page, "6-run");
});

test("without a working model the arena leads to the demo", async ({ page }) => {
  await page.route("**/api/status", async (route) => {
    const response = await route.fetch();
    const paused = { ...(await response.json()), ready: false, problem: "The key was refused." };
    await route.fulfill({ response, json: paused });
  });
  await page.goto("/arena");
  await expect(page.getByText("New live runs are paused")).toContainText("The key was refused.");
  await expect(page.getByRole("button", { name: "Run attack" })).toBeDisabled();
  await expect(page.getByRole("button", { name: /^Play run/ }).first()).toBeEnabled();
  await snap(page, "9-paused");
  await page.getByRole("button", { name: "Watch the guided demo" }).click();
  await expect(page.getByText("See the whole story in five steps")).toBeVisible();
});

test("a visitor can watch the recorded demo and come back", async ({ page }) => {
  await page.goto("/arena");
  await page.getByRole("button", { name: "Watch the guided demo" }).click();
  await expect(page.getByText("Recorded demo.")).toBeVisible();
  await expect(page.getByText("cannot be reached")).toHaveCount(0);
  await expect(page.getByText("See the whole story in five steps")).toBeVisible();
  await page.goto("/metrics");
  await expect(page.getByText("Recorded demo.")).toBeVisible();
  await page.getByRole("button", { name: "Try the live lab" }).click();
  await expect(page.getByText("not a real AI model")).toBeVisible();
  await expect(page.getByText("Recorded demo.")).toHaveCount(0);
});

test("the metrics and the library load", async ({ page }) => {
  await page.goto("/metrics");
  await expect(page.getByText("not a real AI model")).toBeVisible();
  await expect(page.getByRole("heading", { name: "All numbers" })).toBeVisible();
  await expect(page.locator(".recharts-bar-rectangle").first()).toBeVisible();
  await snap(page, "7-metrics");
  await page.getByRole("button", { name: "RefundBot" }).click();
  await expect(page.getByText("Not measured yet")).toBeVisible();

  await page.goto("/attacks");
  await expect(page.getByRole("heading", { name: "Encoding" })).toBeVisible();
  await snap(page, "8-library");
});

test("pages fit a phone screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  for (const path of ["/", "/arena", "/attacks", "/policies", "/metrics"]) {
    await page.goto(path);
    await expect(page.getByText("Loading…")).toHaveCount(0);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, path).toBeLessThanOrEqual(0);
  }
});
