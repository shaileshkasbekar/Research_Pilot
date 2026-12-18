import { expect, test } from "@playwright/test";
import { PASSWORD, signUp, uniqueEmail } from "./helpers";

const API = "http://127.0.0.1:8001";

async function lastEmailLink(request, email) {
  const response = await request.get(`${API}/api/test/last-email`, { params: { to: email } });
  expect(response.ok()).toBeTruthy();
  const url = new URL((await response.json()).link);
  return url.pathname + url.search; // same path on the test web server
}

test("reset a forgotten password with the emailed link", async ({ page, request }) => {
  const email = await signUp(page, uniqueEmail("reset"));
  await page.getByRole("button", { name: /Log out/ }).click();

  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot password?" }).click();
  // The page is loaded on demand: wait until it is really shown before typing (slow CI machines).
  await expect(page.getByRole("button", { name: /Send reset link/ })).toBeVisible();
  await page.getByLabel("Email address").fill(email);
  await page.getByRole("button", { name: /Send reset link/ }).click();
  await expect(page.getByText(/If an account exists/)).toBeVisible();

  await page.goto(await lastEmailLink(request, email));
  await page.getByLabel("New password", { exact: true }).fill("a-brand-new-pass");
  await page.getByLabel("Repeat the new password").fill("a-brand-new-pass");
  await page.getByRole("button", { name: /Save new password/ }).click();
  await expect(page.getByText(/Your password was changed/)).toBeVisible();

  await page.getByRole("link", { name: /Log in/ }).click();
  await expect(page.getByRole("button", { name: "Log in" })).toBeVisible();
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText(/Incorrect email or password/)).toBeVisible(); // old password no longer works
  await page.getByLabel("Password", { exact: true }).fill("a-brand-new-pass");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
});

test("verify the email address", async ({ page, request }) => {
  const email = await signUp(page, uniqueEmail("verify"));
  await page.goto("/settings");
  await expect(page.getByText("Email address not verified yet")).toBeVisible();

  await page.goto(await lastEmailLink(request, email));
  await expect(page.getByText(/Your email address is verified/)).toBeVisible();
  await page.goto("/settings");
  await expect(page.getByText("Email address verified")).toBeVisible();
});
