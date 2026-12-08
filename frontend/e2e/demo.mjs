// Demo rehearsal (work plan story W5): walks the path in docs/DEMO_SCRIPT.md in a
// fresh browser, takes one screenshot per step, and checks that no page ever
// shows a raw error, stack trace or code-ish value.
//
// Run from frontend/, with `npm run dev` on :5173 and the API on :8000 started
// either in stand-in mode (free; RESUME_MAXXER_LLM=standin) or with a real key:
//   npm run demo:check
// Screenshots go to e2e/demo-shots/. A fresh browser profile is used, so your own
// history is never touched.
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const HERE = path.dirname(new URL(import.meta.url).pathname).replace(/^\/([A-Z]:)/, "$1");
const SHOTS = path.join(HERE, "demo-shots");
const DEMO_RESUME = path.join(HERE, "..", "..", "demo", "jordan_lee_resume.txt");
const APP = process.env.E2E_APP || "http://localhost:5173"; // E2E_APP points it at another dev server
const API = "http://localhost:8000";
fs.mkdirSync(SHOTS, { recursive: true });

// Text that should never reach a student's screen.
const RAW_ERROR = /Traceback|Exception|\bat [\w.]+ \(|\[object Object\]|\bundefined\b|\bNaN\b|status_code|"detail"|Internal Server Error|Failed to fetch|\bLLM\b/;

const status = await fetch(`${API}/api/status`).then((r) => r.json()).catch(() => null);
if (!status) {
  console.log("The API isn't running on :8000. Start it first (see docs/DEMO_SCRIPT.md).");
  process.exit(1);
}
const mode = status.llmProvider === "standin" ? "stand-in" : status.llmConfigured ? "real key" : "no key";
console.log(`Rehearsing the demo in ${mode} mode (${status.model}).\n`);
if (mode === "no key") console.log("Note: with no key and no stand-in, grading and rewrites are skipped. Use stand-in mode or a key.\n");

const results = [];
let step = 0;
async function demoStep(name, fn) {
  step += 1;
  const label = `${String(step).padStart(2, "0")} ${name}`;
  try {
    await fn();
    const text = await page.locator("body").innerText();
    const raw = text.match(RAW_ERROR);
    if (raw) throw new Error(`raw error text on the page: "${raw[0]}"`);
    await page.screenshot({ path: path.join(SHOTS, `${String(step).padStart(2, "0")}.png`), fullPage: true });
    results.push(["PASS", label]);
    console.log(`PASS  ${label}`);
  } catch (error) {
    results.push(["FAIL", label]);
    console.log(`FAIL  ${label}  ->  ${String(error.message || error).split("\n")[0]}`);
    await page.screenshot({ path: path.join(SHOTS, `${String(step).padStart(2, "0")}-failed.png`), fullPage: true }).catch(() => {});
  }
}
const expect = (cond, msg) => { if (!cond) throw new Error(msg); };

const browser = await chromium.launch(process.env.E2E_BROWSER_CHANNEL ? { channel: process.env.E2E_BROWSER_CHANNEL } : {});
const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, acceptDownloads: true });
const page = await context.newPage();
const pageErrors = [];
page.on("pageerror", (e) => pageErrors.push(e.message));

await demoStep("Welcome page, then Get started", async () => {
  await page.goto(APP, { waitUntil: "networkidle" });
  if (mode === "stand-in") await page.getByText(/Stand-in mode/).first().waitFor();
  await page.getByRole("link", { name: "Get started" }).click();
  await page.waitForURL(/\/upload$/);
});

await demoStep("Privacy notice shows, Got it closes it", async () => {
  await page.getByText("Where your resume goes", { exact: true }).waitFor();
  await page.getByRole("button", { name: "Got it" }).click();
});

await demoStep("Saved jobs: add the example job descriptions and use the demo one", async () => {
  await page.getByRole("link", { name: "Saved jobs" }).click();
  await page.getByRole("button", { name: "Add example job descriptions" }).click();
  await page.getByText("Added 3 example job descriptions.").waitFor();
  const first = page.locator(".prompt-item").first();
  expect((await first.locator("h3").innerText()).startsWith("Data analyst intern (demo)"), "demo posting isn't first");
  await first.getByRole("button", { name: "Use" }).click();
  await page.waitForURL(/\/upload$/);
  expect((await page.locator("textarea").first().inputValue()).startsWith("Data analyst intern."), "job description not filled");
});

await demoStep("Drop in the resume and show the preview", async () => {
  await page.locator('input[type="file"]').setInputFiles(DEMO_RESUME);
  await page.locator(".preview-text").getByText("Jordan Lee").waitFor({ timeout: 5000 });
  expect(await page.getByRole("button", { name: "Evaluate resume" }).isEnabled(), "Evaluate should be enabled");
});

await demoStep("Evaluate: the progress bar shows each step", async () => {
  await page.getByRole("button", { name: "Evaluate resume" }).click();
  await page.waitForURL(/\/loading$/);
  await page.getByRole("progressbar", { name: "Evaluation progress" }).waitFor();
  await page.waitForURL(/\/results\//, { timeout: 180000 });
  await page.getByRole("heading", { name: /Evaluation results/ }).waitFor();
});

await demoStep("Results: a real alignment grade with keywords and a summary", async () => {
  const value = await page.locator(".score-card").first().locator(".score-value").innerText();
  if (mode === "no key") return;
  expect(/^\d{1,3}\/100$/.test(value.trim()), `alignment is "${value}", not a 0-100 grade`);
  await page.getByText("Shown in your resume").waitFor();
});

await demoStep("Review your bullets: an edit with a new number gets a fact flag", async () => {
  const row = page.locator(".bullet-row").first();
  await row.scrollIntoViewIfNeeded();
  await row.getByRole("button", { name: "Edit" }).click();
  await row.locator("textarea").fill("Organized 1,200 circulation records for the University Library");
  await row.getByRole("button", { name: "Save" }).click();
  await row.getByText(/"1,200" isn't in what you wrote/).waitFor();
  // Put the original wording back so the downloaded resume stays honest.
  await row.getByRole("button", { name: mode === "no key" ? "Use original" : "Use rewrite" }).click();
});

await demoStep("Download PDF", async () => {
  const [download] = await Promise.all([
    page.waitForEvent("download", { timeout: 20000 }),
    page.getByRole("button", { name: "Download PDF" }).click(),
  ]);
  const saved = path.join(SHOTS, "demo-resume.pdf");
  await download.saveAs(saved);
  expect(fs.readFileSync(saved).subarray(0, 4).toString() === "%PDF", "not a PDF");
});

await demoStep("History lists the evaluation", async () => {
  await page.getByRole("link", { name: "History" }).click();
  await page.getByRole("link", { name: "jordan_lee_resume.txt" }).first().waitFor();
});

await browser.close();
const failed = results.filter((r) => r[0] === "FAIL").length;
if (pageErrors.length) console.log("\nPage errors:", pageErrors);
console.log(`\n${results.length - failed}/${results.length} demo steps passed. Screenshots: ${SHOTS}`);
process.exit(failed || pageErrors.length ? 1 : 0);
