import { readFileSync } from "node:fs";

import { expect, type Page, test } from "@playwright/test";

// The demo account is defined once, in the seed script.
const seed = readFileSync("../backend/app/demo/seed.py", "utf8");
const constant = (name: string) => seed.match(new RegExp(`^${name} = "([^"]+)"`, "m"))![1];

const errors: string[] = [];
const watch = (page: Page) => page.on("pageerror", (error) => errors.push(error.message));

test.describe.configure({ mode: "serial" });

let page: Page;

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage();
  watch(page);
});

test.afterAll(async () => {
  await page.close();
});

test.afterEach(() => {
  expect(errors, "uncaught errors in the page").toEqual([]);
});

test("the landing page draws its 3D scene", async () => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("See what your change touches");
  await expect(page.locator("section canvas").first()).toBeVisible();
});

test("signed-out visitors are sent to sign in", async () => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login$/);
});

test("a wrong password is refused, the right one opens the dashboard", async () => {
  await page.getByLabel("Email").fill(constant("DEMO_EMAIL"));
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Wrong email or password.")).toBeVisible();

  await page.getByLabel("Password").fill(constant("DEMO_PASSWORD"));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Engineering overview" })).toBeVisible();
});

test("a report shows score, evidence and the impact graph in 3D and 2D", async () => {
  await page.getByRole("link", { name: /Allow service accounts/ }).click();
  await expect(page.getByRole("img", { name: /Risk score 4\d of 100, Moderate/ })).toBeVisible();
  await expect(page.getByText("5 of 7 changed executable lines are covered.").first()).toBeVisible();

  const space = page.getByRole("img", { name: /three dimensions/ });
  await expect(space.locator("canvas")).toBeVisible();
  await expect(space.getByText("auth/tokens.py")).toBeVisible();

  await page.getByRole("button", { name: "2D" }).click();
  await expect(page.getByRole("img", { name: /by import distance$/ }).locator("text", { hasText: "app/auth/tokens.py" })).toBeVisible();
});

test("a failing related test marks the change not ready", async () => {
  await page.goto("/dashboard");
  await page.getByRole("link", { name: /Round amounts half-up/ }).click();
  await expect(page.getByText("Blocking: Test test_format_amount failed")).toBeVisible();
});

test("outcomes can be recorded and a comment previewed without posting", async () => {
  await page.getByRole("button", { name: "No problems" }).click();
  await expect(page.getByRole("button", { name: "No problems" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByText("## ChangeGuard assessment")).toBeVisible();
  await expect(page.getByRole("button", { name: "Post to pull request" })).toHaveCount(0);
});

test("settings, then signing out ends the session", async () => {
  await page.getByRole("link", { name: "Settings" }).click();
  await expect(page.getByRole("heading", { name: "GitHub" })).toBeVisible();
  await expect(page.getByText("Audit history")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login$/);
});
