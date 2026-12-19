import { expect } from "@playwright/test";

export const PASSWORD = "e2e-password-1";

export function uniqueEmail(prefix = "user") {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1e6)}@example.com`;
}

/** Create an account through the sign-up form, then log in; ends on the dashboard. */
export async function signUp(page, email = uniqueEmail()) {
  await page.goto("/register");
  await page.getByLabel("Full name").fill("E2E Tester");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByText("Account created.")).toBeVisible();
  await expect(page.getByLabel("Email address")).toHaveValue(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
  return email;
}

/** Start a research run from the New research page and wait for its report. */
export async function runResearch(page, topic, { academic = false, files = [] } = {}) {
  await page.goto("/research/new");
  await page.getByLabel("What do you want to research?").fill(topic);
  if (files.length) {
    await page.getByTestId("document-input").setInputFiles(files);
    for (const f of files) await expect(page.getByText(f.name, { exact: true })).toBeVisible();
  }
  if (academic) await page.getByText("Include academic papers").click();
  await page.getByRole("button", { name: "Start research" }).click();
  await expect(page).toHaveURL(/\/research\/\d+$/);
  await expect(page.getByText(/Report ready/)).toBeVisible({ timeout: 45_000 });
  return Number(page.url().match(/research\/(\d+)/)[1]);
}
