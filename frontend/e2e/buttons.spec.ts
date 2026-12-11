import { readFileSync } from "node:fs";

import { expect, type Locator, type Page, test } from "@playwright/test";

// Presses every control in the app. Uses real GitHub data for pallets/flask and
// psf/requests, so it needs a network and is skipped unless BUTTONS=1.
test.skip(!process.env.BUTTONS, "set BUTTONS=1 to run the full click-through");
test.describe.configure({ mode: "serial" });

const seed = readFileSync("../backend/app/demo/seed.py", "utf8");
const constant = (name: string) => seed.match(new RegExp(`^${name} = "([^"]+)"`, "m"))![1];
const stamp = process.env.STAMP ?? Date.now(); // STAMP reuses a previous run's accounts
const password = "click-through-test-only";
const owner = `owner-${stamp}@example.test`;
const helper = `helper-${stamp}@example.test`;

const errors: string[] = [];
let page: Page;

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage();
  page.on("pageerror", (error) => errors.push(error.message));
});
test.afterAll(async () => page.close());
test.afterEach(() => expect(errors, "uncaught errors in the page").toEqual([]));

const click = (name: string | RegExp, scope: Page | Locator = page) =>
  scope.getByRole("button", { name, exact: typeof name === "string" }).click();
const link = (name: string | RegExp) =>
  page.getByRole("link", { name, exact: typeof name === "string" }).first().click();
const heading = (name: string | RegExp) =>
  expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
const card = (title: string) =>
  page.locator("section").filter({ has: page.getByRole("heading", { name: title, exact: true }) });

async function signIn(email: string, secret: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(secret);
  await click("Sign in");
  await heading("Engineering overview");
}

test("home page links", async () => {
  await page.goto("/");
  await link("Sign in");
  await expect(page).toHaveURL(/\/login$/);
  await page.goBack();
  await link("Create an account");
  await expect(page).toHaveURL(/\/register$/);
  await page.goBack();
  await link("Open the dashboard");
  await expect(page).toHaveURL(/\/login$/);
});

test("sign-in and register pages: logo and switch links", async () => {
  await link("Create an account");
  await heading("Create an account");
  await link("Sign in");
  await heading("Sign in");
  await page.locator('a[href="/"]').click();
  await expect(page).toHaveURL(/:3000\/$/);
});

test("register two accounts, refuse a duplicate", async () => {
  for (const email of [helper, owner]) {
    await page.context().clearCookies();
    await page.goto("/register");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel(/^Password/).fill(password);
    await page.getByLabel("Organization name").fill(email.split("@")[0]);
    await click("Create account");
    await heading("Engineering overview");
  }
  await page.context().clearCookies();
  await page.goto("/register");
  await page.getByLabel("Email").fill(owner);
  await page.getByLabel(/^Password/).fill(password);
  await page.getByLabel("Organization name").fill("again");
  await click("Create account");
  await expect(page.getByText(/already/i).last()).toBeVisible();
});

test("empty workspace: the connect link, header links and logo", async () => {
  await signIn(owner, password);
  await link("Connect a repository");
  await heading("Repositories");
  await link("Analytics");
  await heading("Analytics");
  await link("Settings");
  await heading("Settings");
  await link("Overview");
  await heading("Engineering overview");
  await link("Settings");
  await page.locator('header a[href="/dashboard"]').first().click();
  await heading("Engineering overview");
});

test("connect repositories: success, wrong name, duplicate, card link", async () => {
  await link("Repositories");
  const name = page.getByLabel("Owner and name");
  await name.fill("not a name");
  await click("Connect");
  await expect(card("Connect a GitHub repository").getByRole("alert")).toBeVisible();
  for (const repository of ["psf/requests", "pallets/flask"]) {
    await name.fill(repository);
    await click("Connect");
    await expect(page.getByRole("link", { name: new RegExp(repository) })).toBeVisible({ timeout: 30_000 });
  }
  await name.fill("pallets/flask");
  await click("Connect");
  await expect(page.getByText(/already connected/)).toBeVisible();
  await link(/psf\/requests/);
  await heading("psf/requests");
});

test("fetch open pull requests", async () => {
  await click("Fetch open PRs");
  await expect(page.getByRole("button", { name: "Analyze", exact: true }).nth(1)).toBeVisible({ timeout: 30_000 });
});

test("upload evidence: a bad report is refused, a good one accepted", async () => {
  const upload = card("Upload CI evidence");
  const send = async (kind: string, content: string) => {
    await upload.getByLabel("Kind").selectOption(kind);
    await upload.getByLabel("Commit SHA").fill("a".repeat(40));
    await upload.getByLabel("Report file").setInputFiles({ name: "report.xml", mimeType: "text/xml", buffer: Buffer.from(content) });
    await click("Upload", upload);
  };
  await send("coverage", "this is not a report");
  await expect(upload.getByRole("alert")).toBeVisible();
  await send("junit", '<testsuite><testcase classname="t" name="ok"/></testsuite>');
  await expect(upload.getByLabel("Commit SHA")).toHaveValue("");
  await expect(upload.getByRole("alert")).toHaveCount(0);
});

test("record an incident and save critical paths", async () => {
  const incidents = card("Incidents");
  await incidents.getByLabel("What happened").fill(`Click test ${stamp}`);
  await incidents.getByLabel("Date").fill("2026-12-01");
  await incidents.getByLabel(/^Files/).fill("src/requests/auth.py");
  await click("Record", incidents);
  await expect(incidents.getByText(`Click test ${stamp}`)).toBeVisible();
  const paths = page.getByLabel(/most critical/);
  await paths.fill("src/requests/auth.py");
  await click("Save");
  await page.reload();
  await expect(paths).toHaveValue("src/requests/auth.py");
});

test("analyze by number, then use the report's links and buttons", async () => {
  test.setTimeout(240_000);
  await link("Repositories");
  await link(/pallets\/flask/);
  await heading("pallets/flask");
  await page.getByLabel("Pull request number").fill("5928");
  await click("Analyze");
  await expect(page).toHaveURL(/\/analyses\/\d+$/);
  await expect(page.getByRole("heading", { name: "Risk score" })).toBeVisible({ timeout: 120_000 });

  await page.locator('a[href^="#evidence-"]').first().click();
  await expect(page).toHaveURL(/#evidence-E\d+$/);
  await link(/pallets\/flask #5928/);
  await heading("pallets/flask");
  await page.locator('a[href^="/analyses/"]').first().click();
  await expect(page.getByRole("heading", { name: "Risk score" })).toBeVisible();
});

test("3D graph: zoom, reset, select a file, switch views", async () => {
  const space = page.getByRole("img", { name: /three dimensions/ });
  await space.scrollIntoViewIfNeeded();
  await expect(space.locator("canvas")).toBeVisible();
  await click("Zoom in");
  await click("Zoom out");
  await click("Reset view");

  const label = space.locator("span:visible").filter({ hasText: ".py" }).first();
  await page.waitForTimeout(500);
  const box = (await label.boundingBox())!;
  await page.mouse.click(box.x + box.width / 2, box.y - 10);
  await expect(page.locator('p[aria-live="polite"]')).toContainText(/changed|away|imports/i);

  await click("2D");
  await expect(page.getByRole("img", { name: /by import distance$/ })).toBeVisible();
  await click("3D");
  await expect(space.locator("canvas")).toBeVisible();
});

test("outcome buttons, comment preview, and posting asks first", async () => {
  for (const name of ["Caused a regression", "No problems", "Unknown"]) {
    await click(name);
    await expect(page.getByRole("button", { name, exact: true })).toHaveAttribute("aria-pressed", "true");
  }
  await click("Preview");
  await expect(page.getByText("## ChangeGuard assessment")).toBeVisible();
  let asked = "";
  page.once("dialog", (dialog) => {
    asked = dialog.message();
    void dialog.dismiss(); // never post anything to a real project
  });
  await click("Post to pull request");
  expect(asked).toContain("Publish this comment");
});

test("ask the local model", async () => {
  const button = page.getByRole("button", { name: "Ask the local model" });
  test.skip((await button.count()) === 0, "no model configured");
  test.setTimeout(240_000);
  const answered = page.waitForResponse((r) => r.url().endsWith("/explain"), { timeout: 200_000 });
  await button.click();
  expect((await answered).status()).toBe(200);
  await expect(page.getByText(/Written by ollama/)).toBeVisible();
});

test("re-analyze from the report and from the list", async () => {
  test.setTimeout(240_000);
  const first = page.url();
  await click("Re-analyze");
  await expect(page).not.toHaveURL(first);
  await expect(page.getByRole("heading", { name: "Risk score" })).toBeVisible({ timeout: 150_000 });
  await link(/pallets\/flask #5928/);
  const second = page.url();
  await click("Re-analyze");
  await expect(page).not.toHaveURL(second);
  await expect(page.getByRole("heading", { name: "Risk score" })).toBeVisible({ timeout: 150_000 });
});

test("dashboard card opens a report", async () => {
  await link("Overview");
  await page.locator('main a[href^="/analyses/"]').first().click();
  await expect(page.getByRole("heading", { name: "Risk score" })).toBeVisible();
});

test("members: add, change role, cancel a removal, remove", async () => {
  await link("Settings");
  const members = card(`Members of owner-${stamp}`);
  const row = members.getByRole("listitem").filter({ hasText: helper });
  for (const role of ["viewer", "admin"]) {
    await members.getByLabel("Email of a registered user").fill(helper);
    await members.getByLabel("Role").selectOption(role);
    await click("Add or change", members);
    await expect(row).toContainText(role);
  }
  page.once("dialog", (dialog) => void dialog.dismiss());
  await click("Remove", row);
  await expect(row).toBeVisible();
});

test("second user: organization switcher", async () => {
  await click("Sign out");
  await expect(page).toHaveURL(/\/login$/);
  await signIn(helper, password);
  const switcher = page.getByRole("combobox", { name: "Organization" });
  await switcher.selectOption({ label: `owner-${stamp}` });
  await link("Settings");
  await switcher.selectOption({ label: `owner-${stamp}` });
  await expect(card(`Members of owner-${stamp}`)).toBeVisible();
  await click("Sign out");
});

test("remove the member and sign out", async () => {
  await signIn(owner, password);
  await link("Settings");
  const members = card(`Members of owner-${stamp}`);
  const row = members.getByRole("listitem").filter({ hasText: helper });
  await members.getByLabel("Email of a registered user").fill(helper);
  await click("Add or change", members);
  await expect(row).toBeVisible();
  page.once("dialog", (dialog) => void dialog.accept());
  await click("Remove", row);
  await expect(row).toHaveCount(0);
  await click("Sign out");
  await expect(page).toHaveURL(/\/login$/);
});

test("demo repository: its card, report link and forms are there", async () => {
  await signIn(constant("DEMO_EMAIL"), constant("DEMO_PASSWORD"));
  await link("Repositories");
  await link(/demo\/shop/);
  await heading("demo/shop");
  await link("Add coupon to order creation");
  await expect(page.getByRole("heading", { name: "Risk score" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Re-analyze" })).toHaveCount(0);
  await click("Sign out");
});
