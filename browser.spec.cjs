const { test, expect } = require("@playwright/test");
test("compare and reject changed workload", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Concurrency sweep")).toBeVisible();
  await page.getByRole("button", { name: "4×" }).click();
  await page.getByRole("button", { name: "Throughput" }).click();
  if (process.env.CAPTURE)
    await page.screenshot({ path: "preview.png", fullPage: true });
  const upload = page.getByLabel("Candidate file");
  await upload.setInputFiles("example.json");
  await expect(page.getByText("Candidate total")).toBeVisible();
  let b = require("./example.json");
  b.config.limit += 1;
  await upload.setInputFiles({
    name: "wrong.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(b)),
  });
  await expect(page.getByRole("alert")).toContainText("Different limit");
});
