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
    const context = await browser.newContext({ hasTouch: true });
    const page = await context.newPage();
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
    await page.fill("#identifier", username + "@example.com");
    await page.fill("#password", password);
    await button("Sign in");
    await visible("Successful");
    await visible("Welcome back");
    await visible("Recent Posters");
    assert.doesNotMatch(
      await page.locator("body").innerText(),
      /Latest generation per saved project/,
    );
    await page.getByRole("link", { name: "Business", exact: true }).click();
    await button("Add business");
    await page.getByLabel("Company name").fill("Studio");
    await page.getByLabel("Business category").selectOption("Technology");
    const sample = {
      name: "sample.png",
      mimeType: "image/png",
      buffer: Buffer.from(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
        "base64",
      ),
    };
    await page.locator("input[type=file]").setInputFiles(sample);
    await button("Save Changes");
    await visible("Company information");
    const logo = page.getByAltText("Company logo", { exact: true });
    const previous = await logo.getAttribute("src");
    const fields = {
      "Company name": "Market Studio",
      "Company description": "Creative design",
      "Contact email": "office@example.com",
      "Business address": "Studio Lane",
      "Contact phone number": "+12025550114",
    };
    for (const [field, value] of Object.entries(fields))
      await page.getByLabel(field).fill(value);
    await page.getByLabel("Business category").selectOption("Retail");
    await page.locator("input[type=file]").setInputFiles(sample);
    await button("Save Changes");
    await page.waitForFunction((old) => {
      const img = document.querySelector(".company-form img");
      return img && img.src.startsWith("http") && img.src !== old;
    }, previous);
    await page.reload();
    await visible("Company information");
    for (const [field, value] of Object.entries(fields))
      assert.equal(await page.getByLabel(field).inputValue(), value);
    assert.equal(
      await page.getByLabel("Business category").inputValue(),
      "Retail",
    );
    assert.equal(await logo.count(), 1);
    for (const text of ["Branches", "Contacts", "Brand assets"])
      assert.equal(await page.getByText(text, { exact: true }).count(), 0);
    await layouts("business");
    await page.getByRole("link", { name: "Workspace", exact: true }).click();
    await page
      .getByRole("checkbox", { name: /Include company information/ })
      .waitFor();
    assert.equal(await page.getByRole("checkbox").count(), 1);
    assert.equal(await page.getByRole("checkbox").isChecked(), false);
    assert.equal(
      await page
        .locator(".desk select,.desk input[type=text],.desk details")
        .count(),
      0,
    );
    assert.equal(
      await page
        .getByText(/Create draft|Cloudflare receives|Project title/)
        .count(),
      0,
    );
    assert.equal(await page.locator(".workspace-nav svg").count(), 0);
    assert(
      await page.evaluate(async () => {
        await document.fonts.ready;
        return (
          [...document.fonts].some(
            (f) => f.family.includes("Roboto") && f.status === "loaded",
          ) &&
          [300, 700].every((w) =>
            document.fonts.check(w + ' 16px "Roboto Variable"'),
          ) &&
          getComputedStyle(document.body).fontFamily.includes("Roboto")
        );
      }),
    );
    const idea = page.getByLabel("Poster idea");
    await page.evaluate(() => {
      window.SpeechRecognition = class {
        start() {
          setTimeout(() => {
            this.onresult({ results: [[{ transcript: "Opening day" }]] });
            this.onend();
          }, 10);
        }
      };
    });
    await button("Voice input");
    await page.waitForFunction(
      () =>
        document.querySelector(".desk textarea").value.trim() === "Opening day",
    );
    await idea.fill("");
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

    await page
      .getByLabel("Reference image", { exact: true })
      .setInputFiles(sample);
    await page.getByAltText("Reference preview").waitFor();
    await button("Remove reference");
    await page
      .getByLabel("Reference image", { exact: true })
      .setInputFiles(sample);
    await page.getByRole("checkbox").check();
    const submission = page.waitForRequest((r) =>
      r.url().endsWith("/posters/with-reference"),
    );
    await button("Generate");
    const sent = await submission;
    const draft = await (await sent.response()).json();
    assert(draft.reference_asset_id);
    const body = sent.postDataBuffer().toString();
    for (const key of [
      '"poster_format":"instagram_square"',
      '"width":1080',
      '"height":1080',
      '"include_company_info":true',
    ])
      assert(body.includes(key));
    assert(!body.includes("include_logo"));
    async function noEditor() {
      assert.equal(
        await page
          .locator(".poster textarea,.poster input, nextjs-portal")
          .count(),
        0,
      );
      assert.doesNotMatch(
        await page.locator("body").innerText(),
        /Manual poster content|Project summary|Delete draft|Save draft|Selected contacts|Voice transcript|Cloudflare|reopen|leave this page|Prompt engineering|Project title|Business logo excluded/i,
      );
    }
    await page
      .getByRole("alert")
      .filter({ hasText: "PosterAI is busy" })
      .waitFor();
    await noEditor();
    await layouts("failed");
    await page
      .context()
      .grantPermissions(["clipboard-read", "clipboard-write"]);
    await button("Copy idea");
    await visible("Idea copied");
    assert.equal(
      await page.evaluate(() => navigator.clipboard.readText()),
      "Announce opening",
    );
    let release;
    const gate = new Promise((resolve) => {
      release = resolve;
    });
    await page.route(
      "**/image-status",
      async (route) => {
        await gate;
        await route.continue();
      },
      { times: 1 },
    );
    await button("Retry generation");
    await visible("Creating your poster");
    await noEditor();
    for (const width of [1440, 1280, 768, 390, 360])
      await capture("generation-" + width, width);
    release();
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
        if (name === "about") {
          const rows = await page
            .locator(".about .tools a")
            .evaluateAll((links) => links.map((a) => a.offsetTop));
          assert.equal(
            new Set(rows).size,
            width === 360 ? 3 : width === 390 ? 2 : 1,
          );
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
    await noEditor();
    const saved = await (
      await page.request.get("http://localhost:8015/api/posters/" + draft.id)
    ).json();
    assert.equal(saved.reference_asset_id, draft.reference_asset_id);
    assert.equal(saved.user_instructions, "Announce opening");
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
    assert.equal(payload.include_company_info, false);
    assert.deepEqual(
      [payload.poster_format, payload.width, payload.height],
      ["instagram_portrait", 1080, 1350],
    );
    await preview.waitFor();
    await page.goto("http://localhost:3015/dashboard");
    await visible("Successful");
    await visible("Welcome back");
    await visible("Recent Posters");
    assert.doesNotMatch(
      await page.locator("body").innerText(),
      /Latest generation per saved project/,
    );
    await page
      .locator(".gallery img")
      .evaluateAll((imgs) => Promise.all(imgs.map((img) => img.decode())));
    const galleryDownload = page.waitForEvent("download");
    await page.locator(".gallery button").first().click();
    assert.match(
      (await galleryDownload).suggestedFilename(),
      /poster-\d+\.png/,
    );
    assert.deepEqual(await page.locator(".metrics strong").allTextContents(), [
      "2",
      "2",
      "0",
      "1",
    ]);
    assert.equal(await page.locator(".gallery img").count(), 2);
    assert.equal(await page.locator("#recent-projects,#businesses").count(), 0);
    await layouts("dashboard");
    // Exercise status variants that the current database cannot persist separately.
    await page.route(
      "**/api/posters/overview?*",
      async (route) => {
        const response = await route.fetch();
        const data = await response.json();
        data.gallery[0].outcome = "queued";
        data.gallery[1].outcome = "running";
        await route.fulfill({ response, json: { ...data, success: 0 } });
      },
      { times: 1 },
    );
    await page.reload();
    await visible("Queued");
    await visible("Generating");
    assert.equal(await page.locator(".gallery img,.gallery button").count(), 0);
    await page.route(
      "**/api/businesses?*",
      async (route) => {
        const response = await route.fetch();
        const [first] = await response.json();
        await route.fulfill({
          response,
          json: [
            { ...first, is_default: false },
            { ...first, id: first.id + 1, is_default: false },
          ],
        });
      },
      { times: 1 },
    );
    await page.getByRole("link", { name: "Workspace", exact: true }).click();
    await visible("Set a default business first");
    assert.equal(
      await page.getByRole("button", { name: "Generate" }).count(),
      0,
    );

    await page.getByRole("link", { name: "About", exact: true }).click();
    await page.getByRole("heading", { name: "Meet PosterAI" }).waitFor();
    await visible("Meet the Creator");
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

    const routes = [
      ["Workspace", "/posters/new", "What poster should we create?"],
      ["Dashboard", "/dashboard", "Welcome back"],
      ["Business", "/business", "Business management"],
      ["Settings", "/account", "Settings"],
      ["About", "/about", "Meet PosterAI"],
    ];
    for (const width of [1280, 390]) {
      await page.setViewportSize({ width, height: 850 });
      const anchor = page.locator(
        width < 960 ? ".menu-toggle" : ".workspace-nav",
      );
      const initial = await anchor.boundingBox();
      for (const reducedMotion of ["no-preference", "reduce"]) {
        await page.emulateMedia({ reducedMotion });
        for (const [name, path, heading] of routes) {
          if (width < 960) await button("Navigation");
          await page
            .locator(".workspace-nav")
            .getByRole("link", { name, exact: true })
            .click();
          await page.waitForURL("**" + path);
          await page
            .getByRole("heading", { name: heading, exact: true })
            .waitFor();
          const motion = await page
            .locator(".workspace > .body")
            .evaluate((el) => {
              const style = getComputedStyle(el);
              return [
                style.animationName,
                style.animationDuration,
                getComputedStyle(document.querySelector(".workspace-header"))
                  .animationName,
              ];
            });
          assert.deepEqual(
            motion,
            reducedMotion === "reduce"
              ? ["none", "0s", "none"]
              : ["route-entry", "0.23s", "none"],
          );
          await page.locator(".workspace-account summary").waitFor();
          assert.deepEqual(await anchor.boundingBox(), initial);
        }
        await page.goBack();
        await page.waitForURL("**/account");
        await visible("Profile");
        await page.goForward();
        await page.waitForURL("**/about");
        await visible("Meet the Creator");
      }
    }
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await page.setViewportSize({ width: 1280, height: 920 });
    await page.getByRole("link", { name: "Settings", exact: true }).click();
    await visible(username + "@example.com");
    assert.equal(await page.locator("dd").first().innerText(), username);
    const photoInput = page.locator(".photo-tools input");
    await page.setViewportSize({ width: 360, height: 850 });
    for (const action of ["Upload photo", "Replace photo"]) {
      await visible(action);
      await photoInput.setInputFiles(sample);
      await page.getByAltText("Photo preview").waitFor();
      await button("Confirm upload");
      await visible("Replace photo");
      await page.locator(".workspace-account img").waitFor();
    }
    await layouts("settings");
    await button("Remove photo");
    await visible("Upload photo");
    await page.locator(".workspace-account img").waitFor({ state: "detached" });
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
    // A's business and poster history must disappear in every open tab.
    const base = "http://localhost:3015";
    const business = await context.newPage();
    const history = await context.newPage();
    await business.goto(base + "/business");
    await business
      .getByText("Market Studio", { exact: true })
      .first()
      .waitFor();
    await history.goto(base + "/dashboard#gallery");
    await history.getByText("Poster history", { exact: true }).waitFor();
    assert.equal(await history.locator(".gallery img").count(), 2);
    await page.evaluate(() => {
      sessionStorage.setItem("verify-email", "old@example.com");
      sessionStorage.setItem("businessNotice", "old notice");
      sessionStorage.setItem("test-preference", "keep");
    });
    async function logout() {
      page.once("dialog", (d) => d.accept());
      await page.locator(".account-menu summary").click();
      await button("Sign out");
      await page.waitForURL("**/login");
      assert.equal(
        (await page.request.get("http://localhost:8015/api/auth/me")).status(),
        401,
      );
    }
    async function login(email, pass) {
      await page.fill("#identifier", email);
      await page.fill("#password", pass);
      await button("Sign in");
      await visible("Successful");
      assert.equal(
        (
          await (
            await page.request.get("http://localhost:8015/api/auth/me")
          ).json()
        ).email,
        email,
      );
    }
    await logout();
    for (const tab of [business, history]) {
      await tab.waitForURL("**/login");
      assert.doesNotMatch(
        await tab.locator("body").innerText(),
        /Market Studio|Announce opening/,
      );
    }
    assert.deepEqual(
      await page.evaluate(() =>
        ["verify-email", "businessNotice", "test-preference"].map((k) =>
          sessionStorage.getItem(k),
        ),
      ),
      [null, null, "keep"],
    );
    const second = "other" + randomBytes(6).toString("hex");
    const email = second + "@example.com";
    await page.goto(base + "/register", { waitUntil: "networkidle" });
    for (const [name, value] of Object.entries({
      username: second,
      email,
      password,
      confirm_password: password,
    }))
      await page.fill("#" + name, value);
    await button("Create account");
    await page.waitForURL("**/verify-email");
    assert.equal(await page.inputValue("#email"), email);
    await page.fill("#otp", (await inbox.next()).value);
    await button("Verify email");
    await page.waitForURL("**/login");
    await login(email, password);
    await visible("No posters yet");
    assert.deepEqual(await page.locator(".metrics strong").allTextContents(), [
      "0",
      "0",
      "0",
      "0",
    ]);
    await page.goto(base + "/business");
    await visible("Add your first business");
    await button("Add business");
    await page.getByLabel("Company name").fill("Second Studio");
    await page.getByLabel("Business category").selectOption("Retail");
    await button("Save Changes");
    await visible("Company information");
    await page.goto(base + "/business");
    await visible("Second Studio");
    await page.reload();
    await visible("Second Studio");
    assert.equal(
      await page.getByText("Market Studio", { exact: true }).count(),
      0,
    );
    await page.goto(base + "/dashboard#gallery");
    await visible("Poster history");
    await visible("No posters yet");
    await page.reload();
    await visible("No posters yet");
    assert.deepEqual(await page.locator(".metrics strong").allTextContents(), [
      "0",
      "0",
      "0",
      "1",
    ]);
    assert.equal(await page.locator(".gallery img").count(), 0);
    await logout();
    await login(username + "@example.com", newPass);
    assert.deepEqual(await page.locator(".metrics strong").allTextContents(), [
      "2",
      "2",
      "0",
      "1",
    ]);
    assert.equal(await page.locator(".gallery img").count(), 2);
    await page.goto(base + "/business");
    await visible("Market Studio");
    assert.equal(
      await page.getByText("Second Studio", { exact: true }).count(),
      0,
    );
    // A second login without logout replaces the already-open account too.
    await history.goto(base + "/dashboard#gallery");
    await history.getByText("Poster history", { exact: true }).waitFor();
    await page.goto(base + "/login", { waitUntil: "networkidle" });
    await login(email, password);
    await history.getByText("No posters yet").waitFor();
    assert.equal(await history.locator(".gallery img").count(), 0);
    await logout();
    await history.waitForURL("**/login");
    console.log("Account switching and cross-tab isolation passed");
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
