// Hold every generation locally. Never forward a poster request to the server.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
async function test() {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
  });
  try {
    const page = await browser.newPage({
      serviceWorkers: "block",
      viewport: { width: 1280, height: 840 },
    });
    page.setDefaultTimeout(10000);
    const errors = [],
      requests = [];
    page.on("pageerror", (e) => errors.push(e.name));
    await page.route("**/api/**", (route) => {
      if (!route.request().url().endsWith("/api/generate"))
        return route.abort();
      requests.push(route);
    });
    await page.clock.install();
    await page.goto(process.env.TEST_SITE || "http://127.0.0.1:3015");
    const png = Buffer.from(
      await page.evaluate(() => {
        const canvas = document.createElement("canvas");
        canvas.width = 40;
        canvas.height = 50;
        return canvas.toDataURL().split(",")[1];
      }),
      "base64",
    );
    const btn = (name) =>
      page.getByRole("button", { name, exact: true }).click();
    const status = page.locator(".generating");
    const field = page.getByLabel("Poster idea");
    const ready = page.getByAltText("Generated poster");
    const fit = async () =>
      assert(
        await page.evaluate(
          () =>
            document.documentElement.scrollWidth <= innerWidth &&
            document.querySelector(".generation-time").getBoundingClientRect()
              .bottom <= innerHeight,
        ),
      );
    const animate = () =>
      status.evaluate((el) =>
        el.getAnimations({ subtree: true }).map((a) => a.animationName),
      );
    const next = async () => {
      const request = page.waitForRequest("**/api/generate");
      await btn("Generate");
      await request;
      await status.waitFor();
      assert.equal(await status.locator("button").count(), 0);
      await page.waitForTimeout(400);
    };
    await field.fill("Sunrise cafe");
    await next();
    assert.equal(requests[0].request().postDataJSON().reference, undefined);
    assert((await animate()).includes("flow"));
    assert((await animate()).includes("shimmer"));
    await fit();
    if (process.env.CAPTURE)
      await page.screenshot({ path: "/tmp/posterai-desktop.png" });
    const box = await page.locator(".generation-meter").boundingBox();
    await page.clock.fastForward(50000);
    await page.getByText(/Still waiting for your poster/).waitFor();
    assert.deepEqual(
      await page.locator(".generation-meter").boundingBox(),
      box,
    );
    await page.getByRole("link", { name: "Dashboard", exact: true }).click();
    await status.waitFor({ state: "detached" });
    await page.getByRole("link", { name: "Workspace", exact: true }).click();
    await status.waitFor();
    assert.equal(requests.length, 1);
    await requests[0].fulfill({
      status: 429,
      json: { error: { message: "Please wait a minute." } },
    });
    await page.getByText("Please wait a minute.").waitFor();
    assert.equal(await field.inputValue(), "Sunrise cafe");
    assert.equal(await status.count(), 0);
    await next();
    await requests[1].fulfill({ contentType: "image/png", body: png });
    await ready.waitFor();
    assert.equal(await status.count(), 0);
    const first = await ready.getAttribute("src");
    await page.getByText("Your poster is temporary").waitFor();
    await btn("Back to brief");
    await page.getByLabel("Reference image", { exact: true }).setInputFiles({
      name: "sample.png",
      mimeType: "image/png",
      buffer: png,
    });
    await page.setViewportSize({ width: 768, height: 1024 });
    await next();
    await fit();
    assert(requests[2].request().postDataJSON().reference);
    await page.getByText(/Creating a design with your reference/).waitFor();
    await page.setViewportSize({ width: 375, height: 812 });
    await fit();
    if (process.env.CAPTURE)
      await page.screenshot({ path: "/tmp/posterai-mobile.png" });
    await page.emulateMedia({ reducedMotion: "reduce" });
    assert.deepEqual(await animate(), []);
    await requests[2].fulfill({
      status: 502,
      json: { error: { message: "Generation failed." } },
    });
    await page.getByText("Generation failed.", { exact: true }).waitFor();
    assert.equal(await status.count(), 0);
    await btn("View recent poster");
    assert.equal(await ready.getAttribute("src"), first);
    await btn("Back to brief");
    const navigate = async (name) => {
      await btn("Navigation");
      await page.getByRole("link", { name, exact: true }).click();
    };
    await navigate("Dashboard");
    await page.getByRole("heading", { name: "Recent Poster" }).waitFor();
    assert.equal(await ready.getAttribute("src"), first);
    assert(await ready.evaluate((img) => img.complete && img.naturalWidth > 0));
    await navigate("Workspace");
    await next();
    const replacement = Buffer.from(
      await page.evaluate(() => {
        const canvas = document.createElement("canvas");
        canvas.width = 320;
        canvas.height = 400;
        return canvas.toDataURL().split(",")[1];
      }),
      "base64",
    );
    await requests[3].fulfill({ contentType: "image/png", body: replacement });
    await ready.waitFor();
    const latest = await ready.getAttribute("src");
    assert.notEqual(first, latest);
    assert(
      await page
        .getByRole("link", { name: "Download PNG" })
        .evaluate((el) => el.getBoundingClientRect().bottom <= innerHeight),
    );
    await page.waitForFunction(async (src) => {
      try {
        await fetch(src);
        return false;
      } catch {
        return true;
      }
    }, first);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "/tmp/recent-workspace.png",
        animations: "disabled",
        fullPage: true,
      });
    assert.equal(await status.count(), 0);
    assert.equal(requests.length, 4);
    await navigate("Dashboard");
    await page.getByRole("heading", { name: "Recent Poster" }).waitFor();
    assert.equal(await ready.getAttribute("src"), latest);
    assert.equal(await ready.evaluate((img) => img.naturalWidth), 320);
    assert.equal(
      await page
        .getByRole("link", { name: "Download PNG" })
        .getAttribute("href"),
      latest,
    );
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    if (process.env.CAPTURE)
      await page.screenshot({ path: "/tmp/recent-mobile.png" });
    await page.reload();
    await page.getByText(/Your dashboard is empty/).waitFor();
    assert.equal(await ready.count(), 0);
    assert.deepEqual(errors, []);
    console.log(
      "PASS: animation without Stop, elapsed time, layout, navigation, failure recovery, poster replacement, reference, tablet, mobile, reduced motion, refresh",
    );
  } finally {
    await browser.close();
  }
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
