// The browser always intercepts generation. Only the offline Python fixture handles it.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const base = process.env.TEST_SITE || "http://127.0.0.1:3015";
async function test() {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
  });
  try {
    const context = await browser.newContext({ serviceWorkers: "block" });
    const page = await context.newPage();
    page.setDefaultTimeout(12000);
    const errors = [],
      sent = [];
    page.on("pageerror", (e) => errors.push(e.name));
    await context.route("**/api/**", async (route) => {
      const req = route.request();
      if (!req.url().endsWith("/api/generate")) return route.abort();
      sent.push(req.postDataJSON());
      const res = await context.request.post(
        "http://127.0.0.1:8015/api/generate",
        { headers: { Origin: base, "X-PosterAI": "1" }, data: sent.at(-1) },
      );
      assert.equal(res.status(), 200);
      await route.fulfill({ response: res });
    });
    const link = (name) =>
      page.getByRole("link", { name, exact: true }).click();
    const button = (name) =>
      page.getByRole("button", { name, exact: true }).click();
    const field = (name) => page.getByLabel(name, { exact: true });
    const fit = async () =>
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        page.url(),
      );
    await page.goto(base);
    await field("Poster idea").fill("Coffee morning");
    await link("Business");
    for (const name of ["Cafe", "Bakery"]) {
      await field("Business name").fill(name);
      if (name === "Cafe")
        await page
          .getByRole("combobox", { name: "Category" })
          .selectOption("Cafe");
      await button("Add business");
      await page.getByRole("heading", { name, exact: true }).waitFor();
    }
    await page
      .getByRole("button", { name: "Edit", exact: true })
      .first()
      .click();
    await field("Business name").fill("Garden Cafe");
    const category = page.getByRole("combobox", { name: "Category" });
    assert.equal(await category.inputValue(), "Cafe");
    await category.selectOption("Restaurant");
    await button("Apply changes");
    await link("Workspace");
    const select = page.getByRole("combobox", { name: "Business (optional)" });
    assert.equal(await select.inputValue(), "0");
    assert.equal(await field("Poster idea").inputValue(), "Coffee morning");
    await select.selectOption("1");
    await button("Generate");
    const preview = page.getByAltText("Generated poster");
    await preview.waitFor();
    assert.deepEqual(sent[0].business, { name: "Bakery" });
    assert(
      await page
        .getByRole("link", { name: "Download PNG" })
        .evaluate((el) => el.getBoundingClientRect().bottom <= innerHeight),
    );
    const download = page.waitForEvent("download");
    await link("Download PNG");
    const file = await download;
    const png = await fs.readFile(await file.path());
    assert.equal(file.suggestedFilename(), "poster.png");
    assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
    assert.equal(png.readUInt32BE(16), 1080);
    assert.equal(png.readUInt32BE(20), 1350);
    const first = await preview.getAttribute("src");
    await link("Dashboard");
    await page.getByRole("heading", { name: "Recent Poster" }).waitFor();
    assert.equal(await preview.getAttribute("src"), first);
    const dashboardDownload = page.waitForEvent("download");
    await link("Download PNG");
    const downloaded = await dashboardDownload;
    assert.deepEqual(await fs.readFile(await downloaded.path()), png);
    await link("Workspace");
    await page.getByRole("heading", { name: "Your poster is ready" }).waitFor();
    assert.equal(await preview.getAttribute("src"), first);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "/tmp/recent-desktop.png",
        animations: "disabled",
      });
    await link("Business");
    await page
      .getByRole("heading", { name: "Business", exact: true })
      .waitFor();
    await link("Workspace");
    assert.equal(await preview.getAttribute("src"), first);
    await button("Back to brief");
    await select.selectOption("0");
    await field("Reference image").setInputFiles({
      name: "ref.png",
      mimeType: "image/png",
      buffer: png,
    });
    await button("Generate");
    await preview.waitFor();
    assert.equal(sent[1].business.name, "Garden Cafe");
    assert.equal(sent[1].business.category, "Restaurant");
    assert(sent[1].reference.startsWith("data:image/png;base64,"));
    assert.equal(sent.length, 2);
    await link("Dashboard");
    await page.getByRole("heading", { name: "Recent Poster" }).waitFor();
    assert.notEqual(await preview.getAttribute("src"), first);
    await link("About");
    await page.getByText("Meet the Creator").waitFor();
    await link("Workspace");
    await preview.waitFor();
    const second = await browser.newPage();
    await second.goto(base);
    assert.equal(await second.locator("select option").count(), 1);
    await second.close();
    await page.reload();
    await select.waitFor();
    assert.equal(await page.locator("select option").count(), 1);
    assert.equal(await field("Poster idea").inputValue(), "");
    await page.setViewportSize({ width: 375, height: 812 });
    await fit();
    for (const name of ["Business", "Dashboard", "About", "Workspace"]) {
      await button("Navigation");
      await link(name);
      await page
        .locator('nav a[aria-current="page"]')
        .filter({ hasText: name })
        .waitFor({ state: "attached" });
      await fit();
    }
    for (const path of [
      "/login",
      "/register",
      "/settings",
      "/account",
      "/posters/910",
    ]) {
      assert.equal((await page.request.get(base + path)).status(), 404);
    }
    await field("Poster idea").fill("Temporary test");
    await button("Generate");
    await preview.waitFor();
    await page.close();
    const reopened = await context.newPage();
    await reopened.goto(base + "/dashboard");
    await reopened.getByText(/Your dashboard is empty/).waitFor();
    assert.equal(await reopened.getByAltText("Generated poster").count(), 0);
    await reopened.close();
    assert.deepEqual(errors, []);
    console.log(
      "PASS: navigation, businesses, selection, 3 mocked generations, matching Dashboard and Workspace downloads, tab closure, independent tabs, refresh, mobile, removed routes",
    );
  } finally {
    await browser.close();
  }
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
