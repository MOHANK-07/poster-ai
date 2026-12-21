// From backend with the virtualenv active, run node ../frontend/tests/workflow.cjs.
// Start the test frontend on localhost:3015 with NEXT_PUBLIC_API_URL=http://localhost:8015.
const { chromium } = require("playwright");
const { spawn } = require("node:child_process");
const { createInterface } = require("node:readline");
const { randomBytes } = require("node:crypto");
const assert = require("node:assert/strict");

async function test() {
  const api = spawn("python", ["-m", "tests.browser_workflow"], {
    env: {
      ...process.env,
      FRONTEND_URL: "http://localhost:3015",
      COOKIE_SECURE: "false",
    },
    stdio: ["ignore", "ignore", "inherit", "pipe"],
  });
  const inbox = createInterface({ input: api.stdio[3] })[
    Symbol.asyncIterator
  ]();
  let browser;
  try {
    browser = await chromium.launch({
      executablePath: process.env.CHROMIUM_PATH,
    });
    const page = await browser.newPage({ hasTouch: true });
    page.setDefaultTimeout(20000);
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.name));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push("console error");
    });
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(new URL(r.url()).pathname);
    });
    async function capture(name, width) {
      await page.setViewportSize({ width, height: width < 500 ? 850 : 920 });
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        "overflow " + name,
      );
      if (process.env.POSTER_SCREENSHOTS)
        await page.screenshot({
          path: process.env.POSTER_SCREENSHOTS + "/" + name + ".png",
          fullPage: true,
          animations: "disabled",
        });
    }
    page.on("response", (r) => {
      if (r.url().includes("/api/") && r.status() >= 400)
        console.log(new URL(r.url()).pathname, r.status());
    });
    page.on("requestfailed", (r) => {
      if (r.url().includes("/api/"))
        console.log(new URL(r.url()).pathname, r.failure()?.errorText);
    });
    for (let i = 0; i < 40; i++) {
      if (
        await fetch("http://127.0.0.1:8015/api/health")
          .then((r) => r.ok)
          .catch(() => false)
      )
        break;
      await new Promise((r) => setTimeout(r, 250));
    }
    await page.route("**/api/**", (route) =>
      new URL(route.request().url()).origin === "http://localhost:8015"
        ? route.continue()
        : route.abort(),
    );
    const button = (name) =>
      page.getByRole("button", { name, exact: true }).click();
    const visible = (text) =>
      page.getByText(text, { exact: true }).first().waitFor();
    const username = "tester" + randomBytes(6).toString("hex"),
      password = "Aa1" + randomBytes(12).toString("hex");
    await page.goto("http://localhost:3015/register", {
      waitUntil: "networkidle",
    });
    for (const [k, v] of Object.entries({
      username,
      email: username + "@example.com",
      password,
      confirm_password: password,
    }))
      await page.fill("#" + k, v);
    await button("Create account");
    await page.waitForURL("**/verify-email");
    await page.fill("#otp", (await inbox.next()).value);
    await button("Verify email");
    await page.waitForURL("**/login");
    await page.fill("#identifier", username);
    await page.fill("#password", password);
    await button("Sign in");
    await visible("Recent projects");
    await page.getByRole("link", { name: "Business", exact: true }).click();
    await button("Add business");
    await page.getByLabel("Business name *").fill("Studio");
    await page.getByLabel("Category").fill("Technology");
    const sample = {
      name: "sample.png",
      mimeType: "image/png",
      buffer: Buffer.from(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
        "base64",
      ),
    };
    await page.locator("input[type=file]").setInputFiles(sample);
    await button("Save business");
    await page.getByRole("heading", { name: "Brand assets" }).waitFor();
    await page.getByRole("heading", { name: "Logo", exact: true }).waitFor();
    await button("Edit business");
    await page.getByLabel("Description").fill("Creative design");
    await button("Save business");
    await visible("Creative design");
    await page.getByRole("link", { name: "Workspace", exact: true }).click();
    await visible("Include business information");
    const idea = page.getByLabel("Poster idea");
    const ratio = page.getByRole("button", { name: /^Ratio / });
    const strip = page.locator(".ratio-strip");
    for (const width of [1440, 1280, 768, 390, 360]) {
      await page
        .getByRole("heading", { name: "What poster should we create?" })
        .click();
      await capture("workspace-" + width, width);
      const before = await page.locator(".composer").boundingBox();
      await idea.click();
      assert.deepEqual(await page.locator(".composer").boundingBox(), before);
      await page.keyboard.press("Tab");
      assert(
        await page
          .getByRole("button", { name: "Add reference image" })
          .evaluate((el) => el === document.activeElement),
      );
      await page.keyboard.press("Shift+Tab");
      assert(
        await idea.evaluate((el) => {
          const style = getComputedStyle(el),
            outer = getComputedStyle(el.parentElement);
          return (
            el === document.activeElement &&
            style.borderWidth === "0px" &&
            style.outlineStyle === "none" &&
            style.boxShadow === "none" &&
            outer.borderWidth === "1px" &&
            outer.borderColor === "rgb(198, 160, 255)"
          );
        }),
      );
      assert.deepEqual(await page.locator(".composer").boundingBox(), before);
      assert(
        await page
          .locator(".bar")
          .evaluate(
            (el) => el.scrollWidth <= el.clientWidth && el.offsetHeight === 44,
          ),
      );
      await ratio.click();
      await capture("ratios-" + width, width);
      const box = await page.locator("#ratio-options").boundingBox();
      assert(
        box.x >= 0 &&
          box.x + box.width <= width &&
          box.y >= 0 &&
          box.y + box.height <= 850,
      );
      await page.keyboard.press("Escape");
    }
    await button("Navigation");
    await page.getByRole("link", { name: "About", exact: true }).waitFor();
    await button("Navigation");
    await ratio.tap();
    const box = await strip.boundingBox();
    await page.mouse.move(box.x + 180, box.y + 40);
    await page.mouse.down();
    await page.mouse.move(box.x + 15, box.y + 40, { steps: 12 });
    await page.mouse.up();
    assert(await strip.evaluate((el) => el.scrollLeft > 80));
    assert.equal(await ratio.getAttribute("aria-label"), "Ratio 4:5");
    await page.keyboard.press("Escape");
    await ratio.click();
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("Enter");
    assert.equal(await ratio.getAttribute("aria-label"), "Ratio 9:16");
    await idea.fill("Line\n".repeat(28));
    assert(
      await idea.evaluate(
        (el) => el.scrollHeight > el.clientHeight && el.clientHeight > 200,
      ),
    );
    await idea.fill("Announce");
    await page.evaluate(() => {
      window.SpeechRecognition = class {
        start() {}
        stop() {
          this.onresult({ results: [[{ transcript: "opening" }]] });
          this.onend();
        }
      };
    });
    await button("Voice input");
    await visible("Listening…");
    await button("Stop listening");
    assert.equal(await idea.inputValue(), "Announce opening");
    for (const [label, value] of [
      ["Square", "1:1"],
      ["Portrait", "4:5"],
      ["Story", "9:16"],
      ["Landscape", "16:9"],
      ["Print", "A4"],
      ["Custom", "Custom"],
      ["Square", "1:1"],
    ]) {
      await ratio.click();
      await strip
        .getByRole("button", { name: value + " " + label, exact: true })
        .tap();
      assert.equal(await ratio.getAttribute("aria-label"), "Ratio " + value);
      if (value === "Custom") await page.getByLabel("Width (px)").fill("1260");
    }
    assert.equal(await idea.inputValue(), "Announce opening");
    await page.getByLabel("Business profile").selectOption({ label: "Studio" });
    await page
      .getByLabel("Reference image", { exact: true })
      .setInputFiles(sample);
    await page.getByAltText("Reference preview").waitFor();
    await button("Remove reference");
    await page
      .getByLabel("Reference image", { exact: true })
      .setInputFiles(sample);
    await visible("Include business information");
    await page.getByText("Include business information").click();
    await page.getByLabel(/Company name/).uncheck();
    await page.getByLabel(/Business description/).check();
    await page.getByLabel(/Company logo/).check();
    const submission = page.waitForRequest((r) =>
      r.url().endsWith("/posters/with-reference"),
    );
    await button("Create draft");
    const body = (await submission).postDataBuffer().toString();
    for (const key of [
      '"poster_format":"instagram_square"',
      '"width":1080',
      '"height":1080',
      '"include_logo":true',
      '"include_business_name":false',
      '"include_description":true',
    ])
      assert(body.includes(key));
    const headline = page.getByLabel("Headline", { exact: true });
    await headline.fill("My manual draft");
    await button("Save draft");
    await visible("Draft saved.");
    await button("Generate");
    await page
      .getByRole("alert")
      .filter({ hasText: "rate limiting artwork" })
      .waitFor();
    assert.equal(await headline.inputValue(), "My manual draft");
    await button("Retry generation");
    await visible("PosterPilot");
    await capture("generation", 1280);
    await capture("generation-mobile", 375);
    await page.setViewportSize({ width: 360, height: 800 });
    const preview = page.getByAltText("Generated poster preview");
    await preview.waitFor({ timeout: 20000 });
    assert.equal(
      await preview.evaluate(async (img) => {
        await img.decode();
        return img.naturalWidth;
      }),
      1080,
    );
    async function layouts(name) {
      for (const width of [1440, 1280, 768, 390, 360]) {
        await capture(name + "-" + width, width);
        const header = page.locator(".workspace-header");
        assert(await header.isVisible());
        assert.equal(
          await header.evaluate((el) => getComputedStyle(el).position),
          "sticky",
        );
        if (width < 960) {
          await button("Navigation");
        }
        assert.equal(
          await page.locator(".workspace-nav a").first().innerText(),
          "Workspace",
        );
        assert.equal(
          await page.locator(".workspace-nav a").first().locator("svg").count(),
          0,
        );
        assert(
          await page
            .locator('.workspace-nav [aria-current="page"]')
            .isVisible(),
        );
        if (width < 960) {
          await button("Navigation");
        }
        if (name === "result") {
          assert(
            await preview.evaluate(
              (img) =>
                img.clientWidth <= innerWidth &&
                img.clientHeight <= innerHeight &&
                Math.abs(
                  img.clientWidth / img.clientHeight -
                    img.naturalWidth / img.naturalHeight,
                ) < 0.01,
            ),
          );
          assert(
            await page
              .getByRole("button", { name: "Download PNG" })
              .isVisible(),
          );
        }
      }
      await page.setViewportSize({ width: 1280, height: 920 });
    }
    await layouts("result");
    await page.reload();
    await preview.waitFor();
    await preview.evaluate((img) => img.decode());
    const resultUrl = page.url();
    const id = resultUrl.split("/").pop();
    const imageUrl = await preview.getAttribute("src");
    const response = await page.request.get(imageUrl + "?download=true");
    assert.equal(response.status(), 200);
    assert.equal(response.headers()["content-type"], "image/png");
    assert.equal(
      response.headers()["content-disposition"],
      'attachment; filename="poster-' + id + '.png"',
    );
    const download = page.waitForEvent("download");
    await page.getByText("Download PNG").click();
    const file = await download;
    assert.equal(file.suggestedFilename(), "poster-" + id + ".png");
    assert.equal(await file.failure(), null);
    const png = await require("node:fs/promises").readFile(await file.path());
    assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
    assert.equal(png.readUInt32BE(16), 1080);
    assert.equal(png.readUInt32BE(20), 1080);
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      true,
    );
    assert(png.equals(await response.body()));
    assert.equal(page.url(), resultUrl);
    assert.equal(await headline.count(), 0);
    for (const name of [
      "Manual poster content",
      "Project summary",
      "Save draft",
      "Delete draft",
    ])
      assert.equal(await page.getByText(name, { exact: true }).count(), 0);
    const popup = page.waitForEvent("popup");
    await page.getByText("View Full Size").click();
    const full = await popup;
    await full.locator("img").evaluate((img) => img.decode());
    assert.equal(full.url(), imageUrl);
    await full.close();
    await page.getByText("Poster History", { exact: true }).click();
    await visible("Poster history");
    await page
      .locator(".gallery")
      .getByText("View", { exact: true })
      .first()
      .click();
    await preview.waitFor();
    await page.getByText("Create Another Poster").click();
    await page.getByLabel("Poster idea").fill("Announce opening");
    const create = page.waitForRequest(
      (r) => r.method() === "POST" && r.url().endsWith("/api/posters"),
    );
    await button("Generate");
    const payload = (await create).postDataJSON();
    assert.deepEqual(
      [payload.poster_format, payload.width, payload.height],
      ["instagram_portrait", 1080, 1350],
    );
    await preview.waitFor();
    await page.goto("http://localhost:3015/dashboard");
    await visible("Successful");
    await button("View all");
    await visible("Poster history");
    assert.equal(await page.locator(".gallery img").count(), 2);
    await capture("gallery-mobile", 360);
    await capture("dashboard", 1366);
    await page.getByRole("link", { name: "About", exact: true }).click();
    await page.getByRole("heading", { name: "Meet PosterAI" }).waitFor();
    await visible("About the Creator");
    for (const [name, url] of Object.entries({
      LinkedIn: "https://www.linkedin.com/in/mohan-k-b41145414/",
      GitHub: "https://github.com/MOHANK-07",
      Email: "mailto:mohank.exec@gmail.com",
    })) {
      const link = page.getByRole("link", { name, exact: true });
      assert.equal(await link.getAttribute("href"), url);
      if (name !== "Email")
        assert.equal(await link.getAttribute("target"), "_blank");
    }
    await layouts("about");
    await page.getByRole("link", { name: "Settings", exact: true }).click();
    await visible(username + "@example.com");
    assert.equal(await page.locator("dd").first().innerText(), username);
    await layouts("settings");
    await page.getByText("Change Password", { exact: true }).click();
    await page.waitForURL("**/account/change-password");
    await visible("Save Changes");
    await layouts("password");
    const newPass = "Aa1" + randomBytes(12).toString("hex");
    for (const [name, value] of Object.entries({
      current_password: password,
      password: newPass,
      confirm_password: newPass,
    }))
      await page.locator('input[name="' + name + '"]').fill(value);
    await button("Save Changes");
    await visible("Password updated. Other sessions have been signed out.");
    page.once("dialog", (d) => d.accept());
    await page.locator(".account-menu summary").click();
    await button("Sign out");
    await page.waitForURL("**/login");
    assert.deepEqual(errors, []);
    console.log("Workflow browser test passed");
  } finally {
    api.kill("SIGTERM");
    await browser?.close();
  }
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
