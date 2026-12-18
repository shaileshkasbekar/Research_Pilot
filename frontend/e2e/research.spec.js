import { expect, test } from "@playwright/test";
import { runResearch, signUp } from "./helpers";

const DOC_TEXT =
  "Field notes on rooftop solar installations. Our team installed 140 systems in 2024. " +
  "Average installation time dropped from five days to three days after switching suppliers. " +
  "Customers most often asked about battery storage and grid export tariffs. ".repeat(3);

test("sign up, research with papers and a document, read and question the report", async ({ page }) => {
  await signUp(page);
  const id = await runResearch(page, "How fast is solar energy growing worldwide?", {
    academic: true,
    files: [{ name: "field-notes.txt", mimeType: "text/plain", buffer: Buffer.from(DOC_TEXT) }],
  });

  // Sources include the uploaded document (not a link) and an academic paper.
  await page.getByRole("link", { name: /Evidence/ }).first().click();
  await expect(page.getByText("field-notes.txt").first()).toBeVisible();
  await expect(page.getByText("arxiv.org").first()).toBeVisible();

  // The report, then a question about it.
  await page.goto(`/research/${id}/report`);
  await expect(page.getByRole("heading", { name: "Solar Energy Growth" })).toBeVisible();
  await page.getByLabel("Your question").fill("How fast did solar capacity grow in 2023?");
  await page.getByRole("button", { name: "Ask" }).click();
  await expect(page.getByText(/confidence/)).toBeVisible();
  await expect(page.getByText(/Solar capacity grew 20 percent in 2023/)).toBeVisible();
});

test("share a read-only link and open it without logging in", async ({ page, browser }) => {
  await signUp(page);
  const id = await runResearch(page, "What are the main barriers to solar adoption?");
  await page.goto(`/research/${id}/report`);
  await page.getByRole("button", { name: "Share" }).click();
  await page.getByRole("button", { name: "Create public link" }).click();
  const link = await page.getByLabel("Public link").inputValue();
  expect(link).toMatch(/\/shared\/[\w-]{20,}$/);

  const visitor = await browser.newContext(); // no login, no stored token
  const publicPage = await visitor.newPage();
  await publicPage.goto(link);
  await expect(publicPage.getByRole("heading", { name: "Solar Energy Growth" })).toBeVisible();
  await expect(publicPage.getByText("read-only")).toBeVisible();
  await expect(publicPage.getByLabel("Your question")).toHaveCount(0);
  await expect(publicPage.getByRole("link", { name: /Download PDF/ })).toBeVisible();

  await page.getByRole("button", { name: "Turn off link" }).click();
  await publicPage.reload();
  await expect(publicPage.getByText(/does not exist or the link was turned off/)).toBeVisible();
  await visitor.close();
});

test("schedule a weekly refresh from the workspace", async ({ page }) => {
  await signUp(page);
  await runResearch(page, "How are battery storage costs changing?");
  await page.getByRole("radio", { name: "Weekly" }).click();
  await expect(page.getByRole("radio", { name: "Weekly" })).toHaveAttribute("aria-checked", "true");
  await expect(page.getByText(/Next refresh:/)).toBeVisible();
});
