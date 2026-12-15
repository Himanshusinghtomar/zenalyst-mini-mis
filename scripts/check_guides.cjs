/* Authoring-time HTML guide check; no external resources or provider requests. */
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

(async () => {
  const root = path.resolve(__dirname, "..");
  const browser = await chromium.launch({
    ...(process.env.CHROME_EXECUTABLE ? { executablePath: process.env.CHROME_EXECUTABLE } : {}),
    headless: true, args: ["--no-sandbox"],
  });
  const results = [];
  fs.mkdirSync(path.join(root, "outputs/guide-check"), { recursive: true });
  try {
    for (const [mode, width, height] of [["desktop", 1440, 1100], ["mobile", 390, 844]]) {
      const context = await browser.newContext({ viewport: { width, height }, offline: true });
      const page = await context.newPage();
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.goto(pathToFileURL(path.join(root, "docs/how-to-run.html")).href);
      const geometry = await page.evaluate(() => ({
        viewport: innerWidth, pageWidth: document.documentElement.scrollWidth,
        sections: document.querySelectorAll("main section").length,
      }));
      if (geometry.pageWidth > width || errors.length || geometry.sections !== 12) {
        throw new Error(`${mode}: invalid guide layout or script errors`);
      }
      await page.screenshot({ path: path.join(root, `outputs/guide-check/how-to-${mode}.png`) });
      if (mode === "desktop") {
        await page.locator("#ai").scrollIntoViewIfNeeded();
        await page.screenshot({ path: path.join(root, "outputs/guide-check/provider-settings.png") });
      }
      results.push({ mode, ...geometry, offline: true, errors });
      await context.close();
    }
  } finally {
    await browser.close();
  }
  fs.writeFileSync(path.join(root, "docs/evidence/guide-check.json"), JSON.stringify(results, null, 2) + "\n");
  console.log(JSON.stringify(results));
})().catch((error) => { console.error(error.message); process.exitCode = 1; });
