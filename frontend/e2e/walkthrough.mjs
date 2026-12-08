// End-to-end walkthrough (work plan story B8): drives the React app in headless
// Chromium against the live API and checks every page and edge case.
//
// One-time setup:   npx playwright install chromium
// Run (from frontend/, with the API on :8000 and `npm run dev` on :5173):
//   npm run e2e
// Screenshots go to e2e/shots/. Uses a fresh browser profile, so it never touches your own history.
//
// Without an API key it expects alignment -1 and unrewritten bullets. With a key
// (E2E_EXPECT_KEY=1) it expects a 0-100 grade and rewritten bullets instead.
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const HERE = path.dirname(new URL(import.meta.url).pathname).replace(/^\/([A-Z]:)/, "$1");
const SHOTS = path.join(HERE, "shots");
const FIXTURES = path.join(HERE, "fixtures");
const WITH_KEY = process.env.E2E_EXPECT_KEY === "1";
fs.mkdirSync(SHOTS, { recursive: true });
const APP = process.env.E2E_APP || "http://localhost:5173"; // E2E_APP points it at another dev server
const JD = "Data analyst intern. Write SQL queries, build Tableau dashboards, clean spreadsheets, and present findings to business partners.";
const file = (name) => path.join(FIXTURES, name);

const results = [];
const consoleErrors = [];
async function check(name, fn) {
  try {
    await fn();
    results.push(["PASS", name]);
    console.log(`PASS  ${name}`); // printed as it goes, so a slow or hung run still shows where it is
  } catch (error) {
    const detail = String(error.message || error).split("\n")[0];
    results.push(["FAIL", name, detail]);
    console.log(`FAIL  ${name}  ->  ${detail}`);
  }
}
const expect = (cond, msg) => { if (!cond) throw new Error(msg); };

// E2E_BROWSER_CHANNEL=msedge (or chrome) uses an installed browser instead of
// Playwright's own Chromium, for machines where that download won't launch.
const browser = await chromium.launch(process.env.E2E_BROWSER_CHANNEL ? { channel: process.env.E2E_BROWSER_CHANNEL } : {});
const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, acceptDownloads: true });
const page = await context.newPage();
page.on("pageerror", (e) => consoleErrors.push(`pageerror: ${e.message}`));
page.on("console", (m) => m.type() === "error" && consoleErrors.push(`console: ${m.text()}`));
page.on("requestfailed", (r) => consoleErrors.push(`requestfailed: ${r.method()} ${r.url()} ${r.failure()?.errorText}`));
let evaluateRequests = 0;
page.on("request", (r) => r.method() === "POST" && r.url().endsWith("/api/evaluate") && evaluateRequests++);
page.on("dialog", (d) => d.accept()); // confirm() for deletes/scrap
// Keep file-chooser interception on from the start: turning it on inside
// Promise.all([waitForEvent("filechooser"), press]) can lose the race with the keypress.
page.on("filechooser", () => {});

const go = (p) => page.goto(APP + p, { waitUntil: "networkidle" });
const evaluateBtn = () => page.getByRole("button", { name: "Evaluate resume" });
const jdBox = () => page.locator("textarea").first();
async function pick(name) { await page.locator('input[type="file"]').setInputFiles(file(name)); }
const focused = () => page.evaluate(() => {
  const el = document.activeElement;
  return { tag: el?.tagName, text: (el?.textContent || "").trim(), cls: el?.className || "", inDialog: Boolean(el?.closest('[role="dialog"]')), inMain: Boolean(el?.closest("main")) };
});
async function tabUntil(test, max = 15) {
  for (let i = 0; i < max; i++) {
    if (test(await focused())) return true;
    await page.keyboard.press("Tab");
  }
  return test(await focused());
}
async function waitResults() { await page.waitForURL(/\/results\//, { timeout: 180000 }); await page.getByRole("heading", { name: /Evaluation results/ }).waitFor(); }

// --- 1. Welcome ----------------------------------------------------------
await check(WITH_KEY ? "Welcome page loads with no warning banner" : "Welcome page loads and shows the no-key banner", async () => {
  await go("/");
  await page.getByRole("heading", { level: 1 }).waitFor();
  const banner = await page.getByText("No Anthropic API key is set on the server").isVisible();
  expect(WITH_KEY ? !banner : banner, WITH_KEY ? "server says no key is set" : "no-key banner missing");
  expect(await page.getByRole("link", { name: "Saved jobs" }).isVisible(), "nav should say Saved jobs (W1)");
  await page.screenshot({ path: path.join(SHOTS, "01-welcome.png"), fullPage: true });
});
await check("Get started goes to Upload", async () => {
  await page.getByRole("link", { name: "Get started" }).click();
  await page.waitForURL(/\/upload$/);
});

// --- 2. Upload validation -----------------------------------------------
await check("Evaluate is disabled with no file and no job description", async () => {
  expect(await evaluateBtn().isDisabled(), "button should be disabled");
});
await check("W6: a privacy notice must be acknowledged before the first evaluation", async () => {
  expect(await page.getByText("Where your resume goes", { exact: true }).isVisible(), "privacy notice missing");
  expect(await page.locator("#evaluate-help").getByText(/note about where your resume goes/).isVisible(), "Evaluate help should mention the notice");
  await page.getByRole("button", { name: "Got it" }).click();
  expect(!(await page.getByText("Where your resume goes", { exact: true }).isVisible()), "notice should close");
});
await check("W7: Skip to content is the first Tab stop and moves focus into the page", async () => {
  await go("/upload");
  await page.keyboard.press("Tab");
  expect((await focused()).text === "Skip to content", "first Tab stop isn't the skip link");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  expect((await focused()).inMain, "focus didn't move past the nav into the page");
});
await check("W7: the resume and job description can be filled with the keyboard alone", async () => {
  expect(await tabUntil((f) => f.cls.includes("dropzone")), "Tab never reached the drop zone");
  const [chooser] = await Promise.all([page.waitForEvent("filechooser"), page.keyboard.press("Enter")]);
  await chooser.setFiles(file("resume.txt"));
  await page.locator(".preview-text").getByText("Student Assistant").waitFor({ timeout: 5000 });
  expect(await tabUntil((f) => f.tag === "TEXTAREA"), "Tab never reached the job description");
  await page.keyboard.type("Intern wanted.");
  expect(await page.locator("#evaluate-help").getByText(/more characters/).isVisible(), "missing-step hint not shown");
});
await check("Short job description keeps Evaluate disabled and shows the minimum", async () => {
  await pick("resume.txt");
  await jdBox().fill("Intern wanted.");
  await jdBox().blur();
  expect(await evaluateBtn().isDisabled(), "button should be disabled for a short JD");
  expect(await page.locator("#job-help").getByText(/more characters/).isVisible(), "help text missing");
});
await check(".txt preview shows the file text", async () => {
  await page.locator(".preview-text").getByText("Student Assistant").waitFor({ timeout: 5000 });
});
await check("Unsupported .png goes to the Incompatible page with the reason", async () => {
  await pick("photo.png");
  await page.getByText("No preview for this file type").waitFor();
  await jdBox().fill(JD);
  await evaluateBtn().click();
  await page.waitForURL(/\/incompatible$/);
  expect(await page.getByText('".png" files are not supported').isVisible(), "reason missing");
  await page.screenshot({ path: path.join(SHOTS, "02-incompatible.png") });
});
await check("Upload a different file returns to Upload and keeps the job description", async () => {
  await page.getByRole("button", { name: "Upload a different file" }).click();
  await page.waitForURL(/\/upload$/);
  expect((await jdBox().inputValue()) === JD, "job description was lost");
});
await check("Corrupt PDF is rejected by the backend (422) and lands on Incompatible", async () => {
  await pick("corrupt.pdf");
  await evaluateBtn().click();
  await page.waitForURL(/\/incompatible$/, { timeout: 30000 });
  expect(await page.getByText(/Could not read that file|No text found/).isVisible(), "backend reason missing");
  await page.getByRole("button", { name: "Upload a different file" }).click();
});

// --- 3. Real evaluation with .docx, saved as primary ----------------------
let firstId = "";
await check(".docx preview shows text extracted in the browser", async () => {
  await pick("resume.docx");
  await page.locator(".preview-text").getByText("Student Assistant").waitFor({ timeout: 10000 });
  await page.screenshot({ path: path.join(SHOTS, "03-upload-preview.png"), fullPage: true });
});
await check("Expand opens the preview window and Escape closes it", async () => {
  await page.getByRole("button", { name: "Expand" }).click();
  await page.getByRole("dialog").waitFor();
  await page.keyboard.press("Escape");
  await page.getByRole("dialog").waitFor({ state: "detached" });
});
await check("W7: the preview window keeps Tab inside it and gives focus back to Expand", async () => {
  await page.getByRole("button", { name: "Expand" }).focus();
  await page.keyboard.press("Enter");
  await page.getByRole("dialog").waitFor();
  for (const key of ["Tab", "Tab", "Shift+Tab", "Tab"]) {
    await page.keyboard.press(key);
    expect((await focused()).inDialog, `focus left the dialog after ${key}`);
  }
  await page.keyboard.press("Escape");
  await page.getByRole("dialog").waitFor({ state: "detached" });
  expect((await focused()).text === "Expand", "focus didn't return to Expand");
});
await check("Upload page says up front how long it takes", async () => {
  await page.getByLabel(/Save this as my primary resume/).check();
  await jdBox().fill(JD);
  const expected = WITH_KEY ? "Takes about 30 to 60 seconds." : "Takes a few seconds.";
  await page.locator("#evaluate-help").getByText(expected).waitFor({ timeout: 5000 });
});
let streamBody = "";
await check("Evaluating a .docx with 'save as primary' shows a progress bar and reaches Results", async () => {
  // Hold the request back for a moment so the Loading page can be seen mid-way.
  // (route.continue, not route.fetch: re-sending corrupts the binary upload.)
  await page.route("**/api/evaluate", async (route) => {
    await new Promise((r) => setTimeout(r, 1500));
    await route.continue();
  });
  const responsePromise = page.waitForResponse((r) => r.url().endsWith("/api/evaluate"), { timeout: 180000 });
  await evaluateBtn().click();
  await page.waitForURL(/\/loading$/);
  await page.getByRole("progressbar", { name: "Evaluation progress" }).waitFor();
  await page.getByText(WITH_KEY ? /usually takes 30 to 60 seconds/ : /takes a few seconds/).waitFor({ timeout: 5000 });
  await page.screenshot({ path: path.join(SHOTS, "03b-loading.png") });
  const response = await responsePromise;
  await waitResults();
  streamBody = await response.text();
  await page.unroute("**/api/evaluate");
  firstId = page.url().split("/results/")[1];
});
await check("Progress comes from the API: streamed steps end at 100% before the result", async () => {
  const events = streamBody.split("\n").filter((line) => line.trim()).map((line) => JSON.parse(line));
  const progress = events.filter((e) => e.type === "progress");
  expect(progress.length >= 5, `expected at least 5 progress events, got ${progress.length}`);
  expect(progress.some((e) => e.label.startsWith("Rewriting ")), "no per-entry rewrite step");
  expect(progress.at(-1).done === progress.at(-1).total, "last progress event isn't 100%");
  expect(events.at(-1).type === "result", "stream didn't end with the result");
});
if (WITH_KEY) {
  await check("Results: alignment is a real 0-100 grade with keywords and a summary", async () => {
    const card = page.locator(".score-card").first();
    const text = await card.innerText();
    const match = text.match(/(\d{1,3})\/100/);
    expect(match && Number(match[1]) <= 100, `no 0-100 grade on the card: ${text}`);
    expect(await page.getByRole("heading", { name: "Job keywords" }).isVisible(), "keywords card missing");
    expect((await card.locator(".score-summary").innerText()).length > 20, "summary missing");
  });
  await check("Results: bullets were rewritten and advice came back", async () => {
    expect(await page.locator(".bullet-row").count() > 0, "no bullets");
    expect(await page.getByText("Unchanged").count() < (await page.locator(".bullet-row").count()), "nothing was rewritten");
    expect(await page.locator(".markdown").isVisible(), "no writing advice");
    expect(await page.locator("h1 .badge", { hasText: "Primary" }).isVisible(), "primary badge missing");
    await page.screenshot({ path: path.join(SHOTS, "04-results.png"), fullPage: true });
  });
} else {
  await check("Results: alignment shows Unable to score / -1 without a key", async () => {
    expect(await page.getByText("Unable to score").isVisible(), "unscorable text missing");
    expect(await page.getByText("Not graded (score: -1)").isVisible(), "-1 caption missing");
    expect(await page.getByText(/No Anthropic API key is set, so alignment could not be graded/).first().isVisible(), "reason missing");
  });
  await check("M5: missing keywords still show, from wording overlap, when the model can't grade", async () => {
    expect(await page.getByRole("heading", { name: "Job keywords" }).isVisible(), "keywords card missing");
    expect(await page.getByText(/comparing words in the posting/).isVisible(), "fallback note missing");
    expect(await page.locator(".chip", { hasText: /tableau|dashboards/i }).count() > 0 || await page.getByText(/dashboards/).count() > 0, "no fallback keywords");
  });
  await check("Results: original bullets, warnings, Primary badge", async () => {
    expect(await page.getByText("organized circulation records").first().isVisible(), "bullet missing");
    expect(await page.getByText(/bullets were not rewritten/).isVisible(), "no-key warning missing");
    expect(await page.locator("h1 .badge", { hasText: "Primary" }).isVisible(), "primary badge missing");
    await page.screenshot({ path: path.join(SHOTS, "04-results.png"), fullPage: true });
  });
  await check("Results: unchanged bullets are labelled Unchanged, clarity says Same", async () => {
    expect(await page.getByText("Unchanged").first().isVisible(), "Unchanged label missing");
    expect(await page.getByText("Same as your original bullets").isVisible(), "clarity caption wrong");
  });
}
await check("Advice renders markdown (numbered list, bold, quote) without raw symbols", async () => {
  const url = page.url();
  await page.evaluate((id) => {
    const list = JSON.parse(localStorage.getItem("resume-maxxer.history"));
    const s = list.find((x) => x.id === id);
    s.evaluation.advice = [
      "## Top changes",
      "1. **Lead with action verbs.** Change:",
      "> organized circulation records",
      "2. Add a number, such as *how many* records.",
      "- Use `SQL` where it's true.",
    ].join("\n");
    localStorage.setItem("resume-maxxer.history", JSON.stringify(list));
  }, url.split("/results/")[1]);
  await page.reload({ waitUntil: "networkidle" });
  expect(await page.locator(".markdown ol li strong", { hasText: "Lead with action verbs." }).isVisible(), "bold in list missing");
  expect(await page.locator(".markdown ol li blockquote").isVisible(), "quote should sit inside its list item");
  expect(await page.locator(".markdown ol").count() === 1, "numbered list was split");
  expect((await page.locator(".markdown ol > li").count()) === 2, "expected items 1 and 2 in one list");
  expect(await page.locator(".markdown h3", { hasText: "Top changes" }).isVisible(), "heading missing");
  const text = await page.locator(".markdown").innerText();
  expect(!/\*\*|##|^>/m.test(text), "raw markdown symbols shown: " + text);
  await page.screenshot({ path: path.join(SHOTS, "04b-advice.png"), fullPage: true });
});
await check("Download PDF is the main button and produces a PDF", async () => {
  const [download] = await Promise.all([
    page.waitForEvent("download", { timeout: 15000 }),
    page.getByRole("button", { name: "Download PDF" }).click(),
  ]);
  const saved = path.join(SHOTS, "downloaded.pdf");
  await download.saveAs(saved);
  expect(download.suggestedFilename() === "resume.pdf", `file name ${download.suggestedFilename()}`);
  expect(fs.readFileSync(saved).subarray(0, 4).toString() === "%PDF", "not a PDF");
});
await check("The format menu offers Word and plain text, and closes on Escape", async () => {
  const toggle = page.getByRole("button", { name: "More download formats" });
  await toggle.click();
  expect((await toggle.getAttribute("aria-expanded")) === "true", "menu didn't open");
  await page.getByRole("menuitem", { name: "Plain text (.txt)" }).waitFor();
  await page.screenshot({ path: path.join(SHOTS, "04c-download-menu.png") });
  await page.keyboard.press("Escape");
  await page.getByRole("menu").waitFor({ state: "detached" });
  await toggle.click();
  const [download] = await Promise.all([
    page.waitForEvent("download", { timeout: 15000 }),
    page.getByRole("menuitem", { name: "Word (.docx)" }).click(),
  ]);
  const saved = path.join(SHOTS, "downloaded.docx");
  await download.saveAs(saved);
  expect(fs.readFileSync(saved).subarray(0, 2).toString() === "PK", "not a .docx (zip) file");
});
await check("W7: the format menu works from the keyboard and closes when Tab leaves it", async () => {
  const toggle = page.getByRole("button", { name: "More download formats" });
  await toggle.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("menu").waitFor();
  expect((await focused()).text === "Word (.docx)", "first item not focused when the menu opens");
  await page.keyboard.press("ArrowDown");
  expect((await focused()).text === "Plain text (.txt)", "ArrowDown didn't move to the next format");
  await page.keyboard.press("Tab");
  await page.getByRole("menu").waitFor({ state: "detached", timeout: 2000 });
});
await check("T7: choosing the Modern look sends it with the download and is remembered", async () => {
  const toggle = page.getByRole("button", { name: "More download formats" });
  await toggle.click();
  const modern = page.getByRole("menuitemradio", { name: /Modern/ });
  expect((await page.getByRole("menuitemradio", { name: /Classic/ }).getAttribute("aria-checked")) === "true", "Classic should be the default");
  await modern.click();
  expect((await modern.getAttribute("aria-checked")) === "true", "Modern not checked after choosing it");
  await page.keyboard.press("Escape");
  const [request, download] = await Promise.all([
    page.waitForRequest((r) => r.url().endsWith("/api/export/pdf")),
    page.waitForEvent("download", { timeout: 15000 }),
    page.getByRole("button", { name: "Download PDF" }).click(),
  ]);
  expect(JSON.parse(request.postData()).template === "modern", "template not sent");
  expect(download.suggestedFilename() === "resume.pdf", "wrong file name");
  expect(await page.evaluate(() => localStorage.getItem("resume-maxxer.template")) === "modern", "choice not remembered");
  await toggle.click();
  await page.getByRole("menuitemradio", { name: /Classic/ }).click(); // back to the default for the checks below
  await page.keyboard.press("Escape");
});

// --- W2 / W3: review each bullet ----------------------------------------
const EDITED = "Organized 1,200 circulation records for the University Library";
const firstRow = () => page.locator(".bullet-row").first();
if (!WITH_KEY) {
  await check("W2: Regenerate is disabled without a key and says why", async () => {
    const button = firstRow().getByRole("button", { name: "Regenerate" });
    expect(await button.isDisabled(), "Regenerate should be disabled");
    expect((await button.getAttribute("title")).includes("API key"), "no reason given");
  });
}
await check("W3: each bullet lists the clarity checks it fails in plain words", async () => {
  await firstRow().locator(".issues summary").click();
  expect(await firstRow().getByText(/Add a number if you have a real one/).isVisible(), "plain-language help missing");
});
await check("W2: editing a bullet re-checks it and flags a new number in plain words", async () => {
  await firstRow().getByRole("button", { name: "Edit" }).click();
  await firstRow().locator("textarea").fill(EDITED);
  await firstRow().getByRole("button", { name: "Save" }).click();
  await firstRow().getByText("Using your edit").waitFor();
  expect(await firstRow().getByText(EDITED).isVisible(), "edited text not shown");
  expect(await firstRow().getByText(/"1,200" isn't in what you wrote/).isVisible(), "plain-language fact warning missing");
  expect(await page.getByText(/\(with your changes\)/).isVisible(), "clarity should note your changes");
  expect(await page.getByText(/1 of \d+ changed · 1 still needs a fact check/).isVisible(), "review summary wrong");
});
await check("W7: Escape cancels a bullet edit and focus returns to Edit", async () => {
  await firstRow().getByRole("button", { name: "Edit" }).click();
  await firstRow().locator("textarea").fill("Something I don't want to keep");
  await page.keyboard.press("Escape");
  await firstRow().locator("textarea").waitFor({ state: "detached" });
  expect(await firstRow().getByText(EDITED).isVisible(), "Escape should keep the saved edit");
  expect((await focused()).text === "Edit", "focus didn't return to Edit");
});
await check("W2: the choice is saved in history and survives a reload", async () => {
  await page.reload({ waitUntil: "networkidle" });
  await firstRow().getByText("Using your edit").waitFor();
});
await check("W2: the .docx download uses the edited bullet", async () => {
  const [request] = await Promise.all([
    page.waitForRequest((r) => r.url().endsWith("/api/export/pdf")),
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download PDF" }).click(),
  ]);
  const sent = JSON.parse(request.postData()).resume;
  const bullets = [...sent.experience, ...sent.projects].flatMap((e) => e.bullets);
  expect(bullets.includes(EDITED), "edited bullet not in the download");
  expect(!bullets.includes("organized circulation records"), "original bullet still in the download");
});
await check("W2: the plain-text download contains the edited bullet", async () => {
  await page.getByRole("button", { name: "More download formats" }).click();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("menuitem", { name: "Plain text (.txt)" }).click(),
  ]);
  const saved = path.join(SHOTS, "downloaded.txt");
  await download.saveAs(saved);
  const text = fs.readFileSync(saved, "utf8");
  expect(text.includes(`- ${EDITED}`), "edited bullet not in the .txt");
  expect(text.includes("EXPERIENCE"), "section headings missing");
});
await check("W2: Use original, then Use rewrite, switch back", async () => {
  await firstRow().getByRole("button", { name: "Use original" }).click();
  await firstRow().getByText("Using your original").waitFor();
  await firstRow().getByRole("button", { name: "Use rewrite" }).click();
  await firstRow().getByText("Using the rewrite").waitFor();
  expect(await page.getByText(/0 of \d+ changed/).isVisible(), "summary should show no changes");
});

await check("Reuse job description fills the Upload form", async () => {
  await page.getByRole("button", { name: "Reuse job description" }).click();
  await page.waitForURL(/\/upload$/);
  expect((await jdBox().inputValue()) === JD, "JD not filled");
});

// --- W4: the Upload form survives a reload -------------------------------
await check("W1: Evaluate says what's missing instead of just greying out", async () => {
  await page.getByLabel(/Upload a file/).check();
  expect(await page.getByText("To continue, add your resume.").isVisible(), "missing-step hint not shown");
});
await check("W4: job description, file name and 'save as primary' survive a reload", async () => {
  await pick("resume.txt");
  await page.getByLabel(/Save this as my primary resume/).check();
  await page.reload({ waitUntil: "networkidle" });
  expect((await jdBox().inputValue()) === JD, "job description lost on reload");
  expect(await page.locator(".dropzone").getByText("Choose resume.txt again").isVisible(), "file reminder missing");
  expect(await page.getByText("To continue, choose resume.txt again.").isVisible(), "hint should name the file");
  await pick("resume.txt");
  expect(await page.getByLabel(/Save this as my primary resume/).isChecked(), "'save as primary' lost on reload");
  await page.getByLabel(/Save this as my primary resume/).uncheck();
});
await check("W1: a server that can't be reached gets a plain message, not 'Failed to fetch'", async () => {
  await page.route("**/api/evaluate", (route) => route.abort("connectionrefused"));
  await evaluateBtn().click();
  await page.getByText(/Couldn't reach the Resume Maxxer server/).waitFor();
  expect(await page.getByText(/Failed to fetch/).count() === 0, "raw browser error shown");
  await page.unroute("**/api/evaluate");
  await page.getByRole("button", { name: "Back to upload" }).click();
  await page.waitForURL(/\/upload$/);
});

// --- 4. Primary resume re-check -------------------------------------------
await check("'Use my primary resume' evaluates without a file", async () => {
  await page.getByLabel(/Use my primary resume/).check();
  expect(await page.locator(".dropzone").count() === 0, "dropzone should hide");
  await evaluateBtn().click();
  await waitResults();
  expect(await page.getByText(/^resume\.docx ·/).isVisible(), "file name should be the primary's");
  expect(await page.locator("h1 .badge").count() === 0, "re-check should not be primary");
});

// --- 5. History ---------------------------------------------------------
await check("History lists both submissions with the primary card", async () => {
  await go("/history");
  await page.getByText("2 of 30 saved on this device only.").waitFor();
  expect(await page.locator(".primary-card").isVisible(), "primary card missing");
  if (!WITH_KEY) expect(await page.getByText("Not graded (-1)").first().isVisible(), "history should say Not graded (W1)");
  await page.screenshot({ path: path.join(SHOTS, "05-history.png"), fullPage: true });
});
await check("History survives a page reload", async () => {
  await page.reload({ waitUntil: "networkidle" });
  await page.getByText("2 of 30 saved").waitFor();
});
await check("30 limit: oldest draft removed, primary kept", async () => {
  // Seed 29 old drafts behind the existing 2 (31 total would exceed; seed to exactly 30 first).
  await page.evaluate(() => {
    const list = JSON.parse(localStorage.getItem("resume-maxxer.history"));
    const template = list.find((s) => !s.isPrimary);
    for (let i = 0; i < 28; i++) {
      list.push({ ...template, id: `seed-${i}`, isPrimary: false, fileName: `old-${i}.txt`, createdAt: new Date(2026, 0, 1, 0, i).toISOString() });
    }
    localStorage.setItem("resume-maxxer.history", JSON.stringify(list));
  });
  await page.reload({ waitUntil: "networkidle" });
  await page.getByText(/30 of 30 saved/).waitFor();
  expect(await page.getByText("You're at the limit").isVisible(), "limit notice missing");
  await go("/upload");
  await pick("resume.txt");
  await jdBox().fill(JD);
  await evaluateBtn().click();
  await waitResults();
  const after = await page.evaluate(() => JSON.parse(localStorage.getItem("resume-maxxer.history")));
  expect(after.length === 30, `expected 30, got ${after.length}`);
  expect(after.some((s) => s.isPrimary), "primary was removed");
  expect(!after.some((s) => s.id === "seed-27"), "oldest draft was not removed");
});
await check("Scrap older drafts keeps the newest 3 plus the primary", async () => {
  await go("/history");
  await page.locator(".scrap select").selectOption("3");
  await page.getByRole("button", { name: "Scrap older drafts" }).click();
  await page.getByText(/Deleted 26 older drafts/).waitFor();
  await page.getByText(/4 of 30 saved/).waitFor();
});
await check("Make primary and unset primary", async () => {
  await page.getByRole("button", { name: "Make primary" }).first().click();
  await page.getByText(/is now your primary resume/).waitFor();
  await page.getByRole("button", { name: "Unset primary" }).click();
  await page.getByText("Primary resume unset.").waitFor();
  expect(await page.locator(".primary-card").count() === 0, "primary card should be gone");
});
await check("Delete one submission", async () => {
  await page.getByRole("button", { name: "Delete" }).first().click();
  await page.getByText(/3 of 30 saved/).waitFor();
});

// --- 6. Saved prompts ---------------------------------------------------
await check("Prompts page lists the used job description with its use count", async () => {
  await go("/prompts");
  await page.getByText(/Used [3-9] times/).first().waitFor();
  await page.screenshot({ path: path.join(SHOTS, "06-prompts.png"), fullPage: true });
});
await check("Edit a prompt's title", async () => {
  await page.getByRole("button", { name: "Edit" }).first().click();
  await page.getByLabel("Title").fill("Data analyst intern (Acme)");
  await page.getByRole("button", { name: "Save changes" }).click();
  await page.getByRole("heading", { name: /Data analyst intern \(Acme\)/ }).waitFor();
});
await check("New job description: Save disabled under 100 characters, works above", async () => {
  await page.getByRole("button", { name: "New job description" }).click();
  await page.getByLabel("Job description", { exact: true }).fill("Too short");
  expect(await page.getByRole("button", { name: "Save", exact: true }).isDisabled(), "save should be disabled");
  await page.getByLabel("Job description", { exact: true }).fill("Frontend intern. Build React components, write unit tests, and review pull requests weekly with the web team.");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await page.getByText("Saved.").waitFor();
});
await check("Search filters saved prompts", async () => {
  await page.getByLabel("Search saved job descriptions").fill("frontend");
  expect(await page.locator(".prompt-item").count() === 1, "search should leave one");
  await page.getByLabel("Search saved job descriptions").fill("");
});
await check("Use fills the Upload form", async () => {
  await page.locator(".prompt-item", { hasText: "Frontend intern" }).getByRole("button", { name: "Use" }).click();
  await page.waitForURL(/\/upload$/);
  expect((await jdBox().inputValue()).startsWith("Frontend intern"), "JD not filled");
});
await check("W7: after a page change, focus is on the new page's heading", async () => {
  expect((await focused()).tag === "H1" && (await focused()).text === "Upload your resume", "focus isn't on the Upload heading");
  await page.getByRole("link", { name: "History" }).click();
  await page.getByRole("heading", { name: "Submission history" }).waitFor();
  await page.waitForFunction(() => document.activeElement?.tagName === "H1", null, { timeout: 3000 });
});

// --- W8: create a resume from scratch ------------------------------------
await check("W8: Create is in the nav and Build resume says what's missing", async () => {
  await page.getByRole("link", { name: "Create", exact: true }).click();
  await page.waitForURL(/\/create$/);
  expect(await page.getByRole("button", { name: "Build resume" }).isDisabled(), "Build should be disabled on an empty form");
  expect(await page.locator("#build-help").getByText(/enter your full name and describe at least one/).isVisible(), "missing-step hint not shown");
});
await check("W8: the questionnaire builds a resume to review", async () => {
  await page.getByLabel("Full name (required)").fill("Sam Rivera");
  await page.getByLabel("Email").fill("sam.rivera@example.edu");
  await page.getByLabel("School").fill("North Valley University");
  await page.getByLabel("Degree and major").fill("B.S. Biology");
  await page.getByLabel("Role").fill("Lab Assistant");
  await page.getByLabel("Organization").fill("Biology Department");
  await page.getByLabel(/What did you do/).fill("cleaned and sorted glassware\nlogged 40 samples a week");
  await page.getByRole("button", { name: "Add project" }).click();
  await page.locator("#projects-0-title").fill("Pond Water Study");
  await page.locator("#projects-0-facts").fill("measured pH at three ponds");
  await page.getByLabel("Skills, separated by commas").fill("Excel, pipetting");
  await page.getByRole("button", { name: "Build resume" }).click();
  await page.getByRole("heading", { name: "Your new resume" }).waitFor({ timeout: 120000 });
  expect(await page.getByRole("heading", { name: /Lab Assistant/ }).isVisible(), "experience missing from the review");
  expect(await page.getByRole("heading", { name: /Pond Water Study/ }).isVisible(), "project missing from the review");
  if (!WITH_KEY) {
    expect(await page.locator(".drafted-bullet").getByText("logged 40 samples a week", { exact: true }).isVisible(), "without a key the facts should be the bullets");
    expect(await page.getByText(/No Anthropic API key is set, so your bullets are your facts/).isVisible(), "no-key warning missing");
  }
});
await check("W8: editing a drafted bullet re-checks it and flags a new number", async () => {
  const first = page.locator(".drafted-bullet").first();
  await first.getByRole("button", { name: "Edit" }).click();
  await first.locator("textarea").fill("Cleaned and sorted glassware for 12 lab sections");
  await first.getByRole("button", { name: "Save" }).click();
  await page.getByText("Cleaned and sorted glassware for 12 lab sections").waitFor();
  expect(await page.getByText(/"12" isn't in what you wrote/).isVisible(), "new number not flagged");
});
await check("W8: Download PDF builds the created resume with the edited bullet", async () => {
  const [request, download] = await Promise.all([
    page.waitForRequest((r) => r.url().endsWith("/api/export/pdf")),
    page.waitForEvent("download", { timeout: 15000 }),
    page.getByRole("button", { name: "Download PDF" }).click(),
  ]);
  const sent = JSON.parse(request.postData()).resume;
  expect(sent.contact.name === "Sam Rivera", "name missing from the download");
  expect(sent.experience[0].bullets[0] === "Cleaned and sorted glassware for 12 lab sections", "edited bullet not in the download");
  expect(sent.projects[0].title === "Pond Water Study", "project missing from the download");
  const saved = path.join(SHOTS, "created.pdf");
  await download.saveAs(saved);
  expect(fs.readFileSync(saved).subarray(0, 4).toString() === "%PDF", "not a PDF");
  await page.screenshot({ path: path.join(SHOTS, "10-create-review.png"), fullPage: true });
});
await check("W8: words the model added are highlighted, the student's own are not", async () => {
  const marks = await page.locator(".drafted-bullet mark.added").count();
  const legend = await page.getByText(/aren't in what you wrote\. Keep them only if they're true/).isVisible();
  expect(marks > 0 === legend, `highlights (${marks}) and the legend (${legend}) disagree`);
  if (!WITH_KEY) expect(marks === 0, "without a key the bullets are the facts, so nothing should be highlighted");
  const edited = page.locator(".drafted-bullet", { hasText: "Cleaned and sorted glassware for 12 lab sections" });
  expect((await edited.locator("mark").count()) === 0, "the student's edited bullet should not be highlighted");
});
await check("W8: Add a bullet checks it and adds it to the entry", async () => {
  const card = page.locator(".card", { has: page.getByRole("heading", { name: /Lab Assistant/ }) });
  await card.getByRole("button", { name: "Add a bullet" }).click();
  await card.getByLabel("New bullet").fill("Trained 3 new lab assistants on safety rules");
  await card.getByRole("button", { name: "Add", exact: true }).click();
  await card.locator(".drafted-bullet", { hasText: "Trained 3 new lab assistants on safety rules" }).waitFor();
  expect(await card.getByText(/"3" isn't in what you wrote/).isVisible(), "new number in an added bullet not flagged");
});
await check("W8: Redraft rewrites one entry and leaves the others alone", async () => {
  const card = page.locator(".card", { has: page.getByRole("heading", { name: /Pond Water Study/ }) });
  const [request] = await Promise.all([
    page.waitForRequest((r) => r.url().endsWith("/api/draft")),
    card.getByRole("button", { name: "Redraft Pond Water Study" }).click(),
  ]);
  const sent = JSON.parse(request.postData()).resume;
  expect(sent.projects.length === 1 && sent.experience.length === 0, "redraft should send only that entry");
  await page.waitForFunction(() => !document.body.textContent.includes("Redrafting…"), null, { timeout: 120000 });
  expect((await card.locator(".drafted-bullet").count()) >= 1, "redrafted entry has no bullets");
  if (!WITH_KEY) expect(await card.locator(".drafted-bullet").getByText("measured pH at three ponds", { exact: true }).isVisible(), "without a key the redraft is the facts");
  expect(await page.getByText("Cleaned and sorted glassware for 12 lab sections").isVisible(), "redraft changed another entry");
});
await check("W8: Check against a job opens Upload with the created resume as a .txt", async () => {
  await page.getByRole("button", { name: "Check against a job" }).click();
  await page.waitForURL(/\/upload$/);
  await page.getByText("sam_rivera_resume.txt").first().waitFor();
  expect(await page.locator(".preview-text").getByText(/Sam Rivera/).first().isVisible(), "preview doesn't show the created resume");
  await go("/create");
  await page.getByRole("heading", { name: "Your new resume" }).waitFor();
});
await check("W8: the drafted resume survives a reload, and Edit answers keeps them", async () => {
  await page.reload({ waitUntil: "networkidle" });
  await page.getByText("Cleaned and sorted glassware for 12 lab sections").waitFor();
  await page.getByRole("button", { name: "Edit answers" }).click();
  expect((await page.getByLabel("Full name (required)").inputValue()) === "Sam Rivera", "answers lost");
  await page.screenshot({ path: path.join(SHOTS, "11-create-form.png"), fullPage: true });
});

// --- 7. Edge pages ------------------------------------------------------
await check("Unknown submission id shows Not found", async () => {
  await go("/results/does-not-exist");
  await page.getByText("Submission not found").waitFor();
});
await check("Opening /loading directly redirects to Upload", async () => {
  await go("/loading");
  await page.waitForURL(/\/upload$/);
});

// --- 8. Phone width and dark mode --------------------------------------
await check("No sideways scrolling at phone width on any page", async () => {
  await page.setViewportSize({ width: 390, height: 844 });
  const lastId = await page.evaluate(() => JSON.parse(localStorage.getItem("resume-maxxer.history"))[0].id);
  const bad = [];
  for (const p of ["/", "/upload", "/create", "/history", "/prompts", `/results/${lastId}`]) {
    await go(p);
    const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (over > 0) bad.push(`${p} (+${over}px)`);
  }
  await page.screenshot({ path: path.join(SHOTS, "07-results-phone.png"), fullPage: true });
  await go("/history");
  await page.screenshot({ path: path.join(SHOTS, "08-history-phone.png"), fullPage: true });
  expect(bad.length === 0, `overflow on ${bad.join(", ")}`);
  // W7 / W1 #7: the brand and each nav link stay on one line, and buttons are big enough to tap.
  const header = await page.evaluate(() => ({
    brand: document.querySelector(".brand").getBoundingClientRect().height,
    links: [...document.querySelectorAll(".topbar nav a")].map((a) => a.getBoundingClientRect().height),
  }));
  expect(header.brand < 32, `brand wraps (${header.brand}px tall)`);
  expect(header.links.every((h) => h < 40), `a nav link wraps (${header.links.join(", ")}px)`);
  expect(await page.locator('td[data-label="Clarity"]').first().isVisible(), "history clarity hidden on phone");
  expect(await page.getByRole("button", { name: "Delete" }).first().isVisible(), "history actions hidden on phone");
  await go(`/results/${lastId}`);
  const small = await page.evaluate(() =>
    [...document.querySelectorAll("main .button")].filter((b) => b.offsetParent && b.getBoundingClientRect().height < 40).map((b) => b.textContent.trim()));
  expect(small.length === 0, `buttons under 40px tall: ${small.join(", ")}`);
});
await check("Dark mode renders", async () => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.emulateMedia({ colorScheme: "dark" });
  const lastId = await page.evaluate(() => JSON.parse(localStorage.getItem("resume-maxxer.history"))[0].id);
  await go(`/results/${lastId}`);
  await page.screenshot({ path: path.join(SHOTS, "09-results-dark.png"), fullPage: true });
});

await check("W6: Clear all my data empties history and saved jobs, and the notice shows again", async () => {
  await go("/history");
  await page.getByRole("button", { name: "Clear all my data" }).click(); // confirm() accepted above
  await page.getByText("No submissions yet.").waitFor();
  const left = await page.evaluate(() => Object.keys(localStorage).filter((k) => k.startsWith("resume-maxxer.")));
  expect(left.length === 0, `left behind: ${left.join(", ")}`);
  await go("/upload");
  expect(await page.getByText("Where your resume goes", { exact: true }).isVisible(), "privacy notice should show again");
});

await check("Each evaluation sent exactly one request (5 attempts, one deliberately cut off)", async () => {
  expect(evaluateRequests === 5, `expected 5 POST /api/evaluate, saw ${evaluateRequests}`);
});
await check("No console or page errors during the walkthrough", async () => {
  const real = consoleErrors.filter((e) => !/status of 422|status of 400|requestfailed: GET blob:|requestfailed: POST \S+\/api\/evaluate net::ERR_CONNECTION_REFUSED|Failed to load resource: net::ERR_CONNECTION_REFUSED/.test(e)); // expected API rejections
  expect(real.length === 0, real.join(" | "));
});

await browser.close();
const failed = results.filter((r) => r[0] === "FAIL").length;
console.log(`\n${results.length - failed}/${results.length} passed`);
if (consoleErrors.length) console.log("Console:", consoleErrors);
process.exit(failed ? 1 : 0);
