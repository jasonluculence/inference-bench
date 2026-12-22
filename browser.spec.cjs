const { test, expect } = require("@playwright/test");
test("measure, persist, compare and reject mismatched inputs", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByText("Measure streaming performance")).toBeVisible();
  await page.getByText("Configure workload").click();
  await page.getByLabel("Model ID").fill("protocol-test");
  await page
    .getByLabel("Prompt", { exact: true })
    .fill("Test streaming protocol");
  await page.getByLabel("Requests per level").fill("2");
  await expect(page.getByText(/7 calls including warmups/)).toBeVisible();
  await page.getByLabel("Active request cap").fill("1");
  await page.getByText("Run benchmark").click();
  await expect(page.getByText("Concurrency sweep")).toBeVisible({
    timeout: 15000,
  });
  await page.reload();
  await page.getByText("Open run").click();
  await expect(page.getByText("Concurrency sweep")).toBeVisible();
  await page.getByRole("button", { name: "2×", exact: true }).click();
  await page.getByRole("button", { name: "Throughput", exact: true }).click();
  for (const kind of ["baseline", "analysis"]) {
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export " + kind }).click();
    const file = await download;
    expect(file.suggestedFilename()).toBe(kind + ".json");
    const payload = JSON.parse(
      await require("node:fs/promises").readFile(await file.path(), "utf8"),
    );
    expect(Object.keys(payload).length).toBeGreaterThan(0);
    if (kind === "baseline") expect(payload.config).toBeDefined();
  }
  if (process.env.CAPTURE) {
    await page.screenshot({ path: "preview.png", fullPage: true });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator("h1")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.getByText("Compare to baseline").click();
  await expect(page.getByText("Candidate total")).toBeVisible();
  const baseline = page.getByLabel("Baseline file");
  await baseline.setInputFiles("example.json");
  await expect(page.getByText(/Harness demo only/)).toBeVisible();
  const b = require("./example.json");
  b.config.limit++;
  await page
    .getByLabel("Candidate file")
    .setInputFiles({
      name: "wrong.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(b)),
    });
  await expect(page.getByRole("alert")).toContainText("Different limit");
});
test("choose a measured level using a completion budget", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Baseline file").setInputFiles("results/trial-1.json");
  await page
    .getByRole("button", { name: /Best throughput within budget · 2×/ })
    .click();
  await expect(page.getByText("Request samples · 2×")).toBeVisible();
  await page.getByLabel("First content budget").fill("100");
  await expect(page.getByText(/No tested level/)).toBeVisible();
  await page.getByLabel("First content budget").fill("");
  await page.getByLabel("Completion budget").fill("950");
  await expect(
    page.getByText(/Best throughput within budget · 1×/),
  ).toBeVisible();
  await page.getByLabel("Completion budget").fill("500");
  await expect(page.getByText(/No tested level/)).toBeVisible();
});
