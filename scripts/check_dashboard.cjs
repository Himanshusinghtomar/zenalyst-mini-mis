/* Optional browser check; requires Playwright, not a production dependency. */
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

(async () => {
  const project = path.resolve(__dirname, "..");
  const output = path.resolve(process.argv[2] || path.join(project, "outputs/core"));
  const expected = JSON.parse(fs.readFileSync(path.join(output, "mis_summary.json"), "utf8"));
  const browser = await chromium.launch({
    ...(process.env.CHROME_EXECUTABLE ? { executablePath: process.env.CHROME_EXECUTABLE } : {}),
    headless: true,
    args: ["--no-sandbox"],
  });
  const evidence = [];
  const screenshots = path.join(project, "outputs/browser-check");
  fs.mkdirSync(screenshots, { recursive: true });
  try {
    for (const [mode, width, height] of [["desktop", 1440, 1100], ["mobile", 390, 844]]) {
      const context = await browser.newContext({ viewport: { width, height }, offline: true });
      const page = await context.newPage();
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.goto(pathToFileURL(path.join(output, "dashboard.html")).href);
      const formatter = new Intl.NumberFormat("en-IN", {
        style: "currency", currency: "INR", maximumFractionDigits: 2,
      });
      for (const month of Object.keys(expected)) {
        await page.selectOption("#month", month);
        const displayed = await page.locator(".metrics .value").allTextContents();
        const fields = ["revenue", "expenses", "net_cash_flow", "closing_bank_balance",
          "receivables_outstanding", "payables_outstanding", "unreconciled_amount",
          "unreconciled_count"];
        const wanted = fields.map((field) => field === "unreconciled_count"
          ? String(expected[month][field]) : formatter.format(expected[month][field]));
        if (JSON.stringify(displayed) !== JSON.stringify(wanted)) {
          throw new Error(`${mode}: dashboard/export mismatch for ${month}`);
        }
      }
      await page.selectOption("#month", "2026-07");
      if (await page.locator("#exceptions tr").count() !== 5) {
        throw new Error("Expected the five July exceptions");
      }
      await page.fill("#exception-search", "PMT-1841");
      if (await page.locator("#exceptions tr").count() !== 1) {
        throw new Error("Exception search did not narrow to the duplicate");
      }
      await page.fill("#exception-search", "");
      const geometry = await page.evaluate(() => ({
        viewport: innerWidth,
        pageWidth: document.documentElement.scrollWidth,
      }));
      if (geometry.pageWidth > width || errors.length) {
        throw new Error(`${mode}: overflow or JavaScript errors: ${errors.join(", ")}`);
      }
      await page.screenshot({ path: path.join(screenshots, `${mode}.png`) });
      evidence.push({ mode, ...geometry, monthsChecked: Object.keys(expected),
        allMetricCardsEqualExports: true, exceptionSearchWorks: true, errors });
      await context.close();
    }
  } finally {
    await browser.close();
  }
  fs.writeFileSync(path.join(project, "docs/evidence/browser-check.json"),
    JSON.stringify(evidence, null, 2) + "\n");
  console.log(JSON.stringify(evidence));
})().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
