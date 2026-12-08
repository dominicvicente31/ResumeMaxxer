/**
 * Backend connection points (server: resume_maxxer/api.py).
 *
 * With VITE_API_BASE_URL unset, every function here runs on mock data so the
 * whole flow can be clicked through without the Python server.
 *
 * The Anthropic API key lives only on the server, in the repo-root .env
 * (ANTHROPIC_API_KEY). The browser never sees it; getStatus() only reports
 * whether one is set.
 *
 * The server stores nothing. After each evaluation the result is saved in
 * this browser (history/historyStore.js, prompts/promptStore.js).
 */

import { addSubmission, getPrimary } from "../history/historyStore.js";
import { savePrompt } from "../prompts/promptStore.js";
import { finalResume } from "../review/bulletReview.js";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
export const USING_MOCK = !API_BASE_URL;

export const SUPPORTED_EXTENSIONS = ["docx", "pdf", "txt"];
export const MAX_FILE_BYTES = 5 * 1024 ** 3; // 5 GB, matches MAX_UPLOAD_BYTES in api.py
export const MIN_JOB_DESCRIPTION_CHARS = 100; // matches llm.MIN_JOB_DESCRIPTION_CHARS
export const UNSCORABLE = -1; // alignment score when the model can't grade

export function fileExtension(file) {
  return file?.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
}

/**
 * Check a file before sending it anywhere. Runs entirely in the browser.
 * @returns {{ ok: true } | { ok: false, reason: string }}
 */
export function validateFile(file) {
  if (!file) return { ok: false, reason: "No file was selected." };
  const extension = fileExtension(file);
  if (!SUPPORTED_EXTENSIONS.includes(extension)) {
    return {
      ok: false,
      reason: `"${extension ? "." + extension : file.name}" files are not supported. Upload a ${SUPPORTED_EXTENSIONS.map((e) => "." + e).join(", ")} file.`,
    };
  }
  if (file.size === 0) return { ok: false, reason: "That file is empty." };
  if (file.size > MAX_FILE_BYTES) {
    return { ok: false, reason: "That file is larger than 5 GB." };
  }
  return { ok: true };
}

/** @returns {string|null} why the job description can't be used, or null */
export function jobDescriptionProblem(text) {
  const length = text.trim().length;
  if (length < MIN_JOB_DESCRIPTION_CHARS) {
    return `Add at least ${MIN_JOB_DESCRIPTION_CHARS - length} more characters. Paste the full posting so your resume is graded against real requirements.`;
  }
  return null;
}

/** Thrown when the backend reads the file but cannot use it (corrupt, scanned PDF, no text). */
export class IncompatibleFileError extends Error {}

export const OFFLINE_MESSAGE =
  "Couldn't reach the Resume Maxxer server. Check that it's running (uvicorn resume_maxxer.api:app --port 8000) and try again.";

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, options);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error(OFFLINE_MESSAGE, { cause: error }); // the browser's "Failed to fetch" means nothing to a student
  }
  if (response.ok) return response.status === 204 ? null : response.json();
  const body = await response.json().catch(() => ({}));
  const message =
    typeof body.detail === "string"
      ? body.detail
      : response.status >= 500
        ? "Something went wrong on the server. Try again in a minute."
        : `The request was rejected (${response.status}). Reload the page and try again.`;
  if (response.status === 422 && path === "/api/evaluate") throw new IncompatibleFileError(message);
  throw new Error(message);
}

/**
 * @returns {Promise<{ llmConfigured: boolean, model: string, maxSubmissions: number, minJobDescriptionChars: number }>}
 */
export async function getStatus() {
  if (USING_MOCK) return { llmConfigured: false, model: "mock", maxSubmissions: 30, minJobDescriptionChars: 100 };
  return request("/api/status");
}

/**
 * Evaluate a resume and save it to history. Returns the new Submission
 * (see history/historyStore.js).
 *
 * @param {{ file?: File, usePrimary?: boolean, makePrimary?: boolean, jobDescription: string }} input
 * @param {AbortSignal} [signal]
 *
 * @typedef {Object} Alignment          model-graded fit to the job (llm.score_alignment)
 * @property {number}      score          0..100, or -1 (UNSCORABLE) when it could not be graded
 * @property {string|null} band           "Weak" | "Fair" | "Strong", null when unscorable
 * @property {string[]}    matchedKeywords
 * @property {string[]}    missingKeywords
 * @property {string}      summary        strengths and gaps, or why it couldn't be graded
 *
 * @typedef {Object} Evaluation
 * @property {Alignment} alignment
 * @property {{ score: number, band: string }} wordingMatch  TF-IDF overlap, 0..1
 * @property {number} clarityScore   0..1, after rewriting
 * @property {number} clarityBefore  0..1, the user's original bullets
 * @property {string} advice         markdown
 * @property {{ section: string, title: string, facts: string[], context: string,
 *   bullets: { original: string, revised: string, flags: string[], issues: string[], originalIssues: string[],
 *              choice?: "revised"|"original"|"edited", edited?: string, editedFlags?: string[], editedIssues?: string[] }[] }[]} entries
 *   choice/edited* are added in the browser by the Results page (see review/bulletReview.js).
 * @property {string[]} warnings
 * @property {boolean} llmConfigured
 */
export async function evaluateResume({ file, usePrimary = false, makePrimary = false, jobDescription }, signal, onProgress = () => {}) {
  let primary = null;
  if (usePrimary) {
    primary = await getPrimary();
    if (!primary) throw new Error("No primary resume is set.");
  }

  let result; // { fileName, resumeText, evaluation, revisedResume }
  if (USING_MOCK) {
    result = await mockEvaluate({ fileName: primary?.fileName ?? file.name, jobDescription }, signal, onProgress);
  } else {
    const form = new FormData();
    form.append("job_description", jobDescription);
    if (primary) {
      // Re-check the saved text; the original file isn't kept.
      form.append("resume_text", primary.resumeText ?? "");
      form.append("file_name", primary.fileName);
    } else {
      form.append("file", file);
    }
    form.append("stream", "true");
    result = await streamEvaluation(form, signal, onProgress);
  }

  // Saving prompt history is best effort; a full browser storage shouldn't hide the results.
  await savePrompt(jobDescription, { used: true }).catch(() => {});
  return addSubmission({ ...result, jobDescription, makePrimary: makePrimary && !usePrimary });
}

/**
 * POST /api/evaluate with stream=true and read its newline-delimited JSON:
 * progress events go to onProgress({ done, total, label }); the last line is
 * the result or an error.
 */
async function streamEvaluation(form, signal, onProgress) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/evaluate`, { method: "POST", body: form, signal });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error(OFFLINE_MESSAGE, { cause: error });
  }
  if (!response.ok) {
    // Rejected before work started: bad file (422) or short job description (400).
    const body = await response.json().catch(() => ({}));
    const message = typeof body.detail === "string" ? body.detail : "Something went wrong on the server. Try again in a minute.";
    throw response.status === 422 ? new IncompatibleFileError(message) : new Error(message);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });
    let newline;
    while ((newline = buffer.indexOf("\n")) !== -1) {
      const line = buffer.slice(0, newline).trim();
      buffer = buffer.slice(newline + 1);
      if (!line) continue;
      const event = JSON.parse(line);
      if (event.type === "progress") onProgress(event);
      else if (event.type === "result") {
        const { type, ...result } = event; // eslint-disable-line no-unused-vars
        return result;
      } else if (event.type === "error") {
        throw event.status === 422 ? new IncompatibleFileError(event.detail) : new Error(event.detail);
      }
    }
    if (done) throw new Error("The server stopped before finishing. Try again.");
  }
}

export const EXPORT_FORMATS = {
  pdf: { label: "PDF", file: "resume.pdf" },
  docx: { label: "Word (.docx)", file: "resume.docx" },
  txt: { label: "Plain text (.txt)", file: "resume.txt" },
};

/** Looks for the PDF and Word downloads (T7); plain text has none. */
export const EXPORT_TEMPLATES = {
  classic: { label: "Classic", hint: "Centered header, ruled headings" },
  modern: { label: "Modern", hint: "Left-aligned, blue headings" },
};

/**
 * Download the resume with the student's per-bullet choices.
 * @param {import("../history/historyStore").Submission} submission
 * @param {"pdf"|"docx"|"txt"} format
 * @param {"classic"|"modern"} [template]
 */
export async function downloadResume(submission, format = "pdf", template = "classic") {
  if (USING_MOCK) {
    alert("Downloads need the backend. Start it with: uvicorn resume_maxxer.api:app --port 8000");
    return;
  }
  if (!submission.revisedResume) throw new Error("This submission has no rewritten resume to download.");
  await exportResume(finalResume(submission), format, template); // uses the student's per-bullet choices
}

/**
 * Download any resume object (the Resume shape in models.py) as a file.
 * Used for evaluated resumes above and for resumes built on the Create page (W8).
 * @param {object} resume
 * @param {"pdf"|"docx"|"txt"} format
 * @param {"classic"|"modern"} [template]
 */
export async function exportResume(resume, format = "pdf", template = "classic") {
  if (USING_MOCK) {
    alert("Downloads need the backend. Start it with: uvicorn resume_maxxer.api:app --port 8000");
    return;
  }
  const response = await postExport(resume, format, template);
  const url = URL.createObjectURL(await response.blob());
  const link = Object.assign(document.createElement("a"), { href: url, download: EXPORT_FORMATS[format].file });
  link.click();
  URL.revokeObjectURL(url);
}

/**
 * The resume as plain text, the same text as the .txt download. The Create
 * page uses it to hand a new resume to the Upload page for a job check (W8).
 * @returns {Promise<string>}
 */
export async function resumeAsText(resume) {
  if (USING_MOCK) {
    const entries = [...resume.experience, ...resume.projects];
    return [resume.contact.name, ...entries.flatMap((e) => [e.title, ...e.bullets.map((b) => `- ${b}`)])].join("\n");
  }
  return (await postExport(resume, "txt")).text();
}

async function postExport(resume, format, template = "classic") {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/export/${format}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ resume, template }),
    });
  } catch (error) {
    throw new Error(OFFLINE_MESSAGE, { cause: error });
  }
  if (!response.ok) throw new Error("The download couldn't be built. Try again in a minute.");
  return response;
}

/**
 * Re-check a bullet the student edited: fact-guard flags and clarity issues.
 * @returns {Promise<{ flags: string[], issues: string[] }>}
 */
export async function checkBullet(bullet, entry) {
  if (USING_MOCK) return mockCheck(bullet, entry.facts ?? []);
  return request("/api/check-bullet", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ bullet, facts: entry.facts ?? [], context: entry.context ?? "" }),
  });
}

/**
 * Ask the model for a new rewrite of one original bullet. Needs an API key on the server.
 * @returns {Promise<{ revised: string, flags: string[], issues: string[] }>}
 */
export async function regenerateBullet(original, entry, jobDescription, avoid = []) {
  if (USING_MOCK) throw new Error("Regenerating needs the backend and an Anthropic API key.");
  return request("/api/regenerate-bullet", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ original, facts: entry.facts ?? [], context: entry.context ?? "", job_description: jobDescription, avoid }),
  });
}

/**
 * Build a new resume from questionnaire answers (W8). One model call per
 * experience or project; without a key the bullets are the facts as written.
 * @param {object} answers  a Resume whose entries have `facts`
 * @param {string} jobDescription  optional
 * @returns {Promise<{ resume: object, entries: { section: string, title: string,
 *   bullets: { text: string, flags: string[], issues: string[] }[] }[], warnings: string[] }>}
 */
export async function draftResume(answers, jobDescription = "") {
  if (USING_MOCK) {
    const resume = structuredClone(answers);
    const entries = [];
    for (const [section, items] of [["Experience", resume.experience], ["Projects", resume.projects]]) {
      for (const entry of items) {
        entry.bullets = [...entry.facts];
        entries.push({ section, title: entry.title, bullets: entry.facts.map((text) => ({ text, flags: [], issues: [] })) });
      }
    }
    return { resume, entries, warnings: ["Demo mode: bullets are your facts as written."] };
  }
  return request("/api/draft", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume: answers, job_description: jobDescription }),
  });
}

// --- mock ---------------------------------------------------------------

/** Rough stand-in for evaluate.check_bullet in demo mode. */
function mockCheck(bullet, facts) {
  const source = facts.join(" ").toLowerCase();
  const flags = (bullet.match(/\d[\d,.%+]*|\b[A-Z][a-zA-Z+#.]+\b/g) ?? [])
    .slice(1)
    .filter((t) => !source.includes(t.toLowerCase()));
  const words = bullet.trim().split(/\s+/);
  const issues = [];
  if (!/(ed|built|led|wrote|ran|taught)$/i.test(words[0] ?? "")) issues.push("no action verb");
  if (words.length < 6 || words.length > 30) issues.push("length");
  if (/\b(i|me|my|we|our)\b/i.test(bullet)) issues.push("first person");
  if (/responsible for|worked on|various/i.test(bullet)) issues.push("filler");
  if (!/\d/.test(bullet)) issues.push("not quantified");
  return { flags: [...new Set(flags)], issues };
}

function wait(ms, signal) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    });
  });
}

async function mockEvaluate({ fileName, jobDescription }, signal, onProgress) {
  const steps = ["Grading alignment with the job", "Writing advice", "Splitting your resume into sections", "Rewriting Software Intern, Acme Corp", "Rewriting Course Planner", "Scoring clarity"];
  for (const [i, label] of steps.entries()) {
    onProgress({ done: i, total: steps.length, label });
    await wait(400, signal);
  }
  onProgress({ done: steps.length, total: steps.length, label: "Done" });
  // Lets you see the backend-rejection path: name a file "corrupt.pdf".
  if (fileName.toLowerCase().includes("corrupt")) {
    throw new IncompatibleFileError("Could not read that file. Try saving it again.");
  }
  // Lets you see the unscorable path: put "unscorable" in the job description.
  const unscorable = jobDescription.toLowerCase().includes("unscorable");
  const evaluation = {
    alignment: unscorable
      ? { score: UNSCORABLE, band: null, matchedKeywords: [], missingKeywords: [], summary: "The posting is too vague to grade against." }
      : {
          score: 64,
          band: "Fair",
          matchedKeywords: ["REST APIs", "Python", "React"],
          missingKeywords: ["Kubernetes", "CI/CD", "TypeScript"],
          summary: "Your backend internship lines up well with the API work in this posting. The posting stresses deployment, which your resume never mentions.",
        },
    wordingMatch: { score: 0.31, band: "Strong" },
    clarityScore: 0.74,
    clarityBefore: 0.42,
    advice:
      "- Lead each bullet with a strong action verb.\n" +
      "- Add numbers where you have them (users, time saved, team size).\n" +
      "- Move Skills above Projects so recruiters see them sooner.",
    entries: [
      {
        section: "Experience",
        title: "Software Intern, Acme Corp",
        facts: ["worked on the backend team doing api stuff", "helped fix bugs"],
        context: "Software Intern Acme Corp",
        bullets: [
          { original: "worked on the backend team doing api stuff", revised: "Built REST endpoints in Flask for the internal inventory service", flags: ["Flask"], issues: ["not quantified"], originalIssues: ["no action verb", "filler", "not quantified"] },
          { original: "helped fix bugs", revised: "Resolved 40+ bug reports across the order pipeline", flags: ["40+"], issues: [], originalIssues: ["no action verb", "length", "not quantified"] },
        ],
      },
      {
        section: "Projects",
        title: "Course Planner",
        facts: ["made a website to plan classes"],
        context: "Course Planner",
        bullets: [{ original: "made a website to plan classes", revised: "Developed a React course planner that checks prerequisites", flags: [], issues: ["not quantified"], originalIssues: ["no action verb", "not quantified"] }],
      },
    ],
    warnings: ["Demo mode: these are sample results, not an evaluation of your file."],
    llmConfigured: false,
  };
  return { fileName, resumeText: "(demo mode: file text isn't read)", evaluation, revisedResume: null };
}
