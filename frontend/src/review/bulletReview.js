/**
 * Per-bullet review (work plan W2 and W3).
 *
 * Each bullet in a saved evaluation can carry the student's choice:
 *   choice: "revised" (default) | "original" | "edited"
 *   edited, editedFlags, editedIssues: the student's own wording and its checks
 * The Results page, the clarity score, and the .docx download all read the
 * "effective" bullet through effectiveBullet(), so they always agree.
 */

export const CHECK_COUNT = 5; // matches metrics.CHECK_COUNT

/** Plain-language help for each clarity check name from metrics.bullet_issues. */
export const ISSUE_HELP = {
  "no action verb": "Start with an action verb, like Built, Led, Analyzed, or Organized.",
  length: "Aim for 6 to 30 words: long enough to say what you did, short enough to skim.",
  "first person": "Drop I, me, my, we, and our. Resume bullets leave out the subject.",
  filler: "Cut filler like \"responsible for\", \"worked on\", or \"various\". Say what you did.",
  "not quantified": "Add a number if you have a real one: people, hours, items, or a percentage.",
};

/** @returns {{ text: string, flags: string[], issues: string[]|null, choice: string }} */
export function effectiveBullet(b) {
  const choice = b.choice ?? "revised";
  if (choice === "original") {
    return { text: b.original, flags: [], issues: b.originalIssues ?? null, choice };
  }
  if (choice === "edited") {
    return { text: b.edited ?? "", flags: b.editedFlags ?? [], issues: b.editedIssues ?? null, choice };
  }
  return { text: b.revised, flags: b.flags ?? [], issues: b.issues ?? null, choice };
}

/** Plain-language fact warning, or "" when nothing is flagged. */
export function describeFlags(flags) {
  if (!flags?.length) return "";
  const quoted = flags.map((f) => `"${f}"`);
  const list = quoted.length === 1 ? quoted[0] : `${quoted.slice(0, -1).join(", ")} and ${quoted.at(-1)}`;
  const verb = flags.length === 1 ? "isn't" : "aren't";
  return `${list} ${verb} in what you wrote. Keep ${flags.length === 1 ? "it" : "them"} only if true; otherwise use your original or edit the bullet.`;
}

// Small words that never count as added on their own; they join an added phrase
// when they lead into it ("to prepare it for analysis").
const STOP_WORDS = new Set(
  "a an the and or of to for in on at by with from as into onto per each about over it its their them that this which while".split(" "),
);

/** Lowercase, strip punctuation, and drop common endings, so "organized" matches "organize". */
function wordStem(word) {
  let w = word.toLowerCase().replace(/[^a-z0-9+#%]/g, "");
  if (/^[a-z]+$/.test(w) && w.length > 4) {
    w = w.replace(/(ing|ed|es|s|ly)$/, "").replace(/e$/, "").replace(/([b-df-hj-np-tv-z])\1$/, "$1");
  }
  return w;
}

/**
 * Which words of a model-written bullet aren't in what the student wrote
 * (design suggestion 1). E2 found that about a quarter of rewrites add a
 * purpose or outcome in plain words, which the fact guard can't see.
 *
 * The first word is skipped: bullets lead with an action verb by design, so
 * rewording it isn't a new claim.
 *
 * @param {string} text  the bullet
 * @param {string[]} sources  the student's own words (facts, title, organization, skills)
 * @returns {{ segments: { text: string, added: boolean }[], phrases: string[] }}
 *   segments rebuild the bullet in order (whitespace included); phrases are the added runs.
 */
export function addedWords(text, sources) {
  const known = new Set(sources.join(" ").split(/\s+/).map(wordStem).filter(Boolean));
  const parts = text.split(/(\s+)/);
  const words = parts.map((part, i) => ({ part, i })).filter(({ part }) => part.trim());
  const isStop = (w) => STOP_WORDS.has(wordStem(w.part)) || !wordStem(w.part);
  const added = words.map((w, n) => n > 0 && !isStop(w) && !known.has(wordStem(w.part)));
  // A stop word joins when it leads into an added word and either the student
  // didn't write it or it follows another added word. Repeat until nothing
  // changes, since a run of stop words joins one at a time.
  for (let changed = true; changed;) {
    changed = false;
    for (let n = 1; n + 1 < words.length; n++) {
      const joins = isStop(words[n]) && added[n + 1] && (!known.has(wordStem(words[n].part)) || added[n - 1]);
      if (joins && !added[n]) { added[n] = true; changed = true; }
    }
  }

  const addedParts = new Set(words.filter((_, n) => added[n]).map((w) => w.i));
  const segments = [];
  const phrases = [];
  let run = [];
  parts.forEach((part, i) => {
    if (!part) return;
    const isAdded = addedParts.has(i) || (!part.trim() && addedParts.has(i - 1) && addedParts.has(i + 1));
    const last = segments.at(-1);
    if (last && last.added === isAdded) last.text += part;
    else segments.push({ text: part, added: isAdded });
    if (part.trim()) {
      if (isAdded) run.push(part);
      else if (run.length) { phrases.push(run.join(" ")); run = []; }
    }
  });
  if (run.length) phrases.push(run.join(" "));
  return { segments, phrases: phrases.map((p) => p.replace(/[.,;:]+$/, "")) };
}

/** Plain-language note for added phrases of two or more words, or "" when there are none. */
export function describeAdded(phrases) {
  const clauses = phrases.filter((p) => p.split(/\s+/).length >= 2);
  if (!clauses.length) return "";
  const quoted = clauses.map((p) => `"${p}"`).join(" and ");
  return `Added: ${quoted}. Keep ${clauses.length === 1 ? "it" : "them"} only if true.`;
}

/**
 * Clarity (0..1) of the bullets the student kept, or null for submissions
 * saved before per-bullet checks existed.
 */
export function clarityOf(entries) {
  const kept = entries.flatMap((e) => e.bullets.map(effectiveBullet)).filter((b) => b.text?.trim());
  if (!kept.length || kept.some((b) => !Array.isArray(b.issues))) return null;
  return kept.reduce((sum, b) => sum + (1 - b.issues.length / CHECK_COUNT), 0) / kept.length;
}

/**
 * The resume to export: revisedResume with each entry's bullets replaced by
 * the student's choices. evaluate.py lists entries as experience, then
 * projects, in the same order as revisedResume.
 */
export function finalResume(submission) {
  const resume = structuredClone(submission.revisedResume);
  const targets = [...(resume.experience ?? []), ...(resume.projects ?? [])];
  submission.evaluation.entries.forEach((entry, i) => {
    if (targets[i]) {
      targets[i].bullets = entry.bullets.map((b) => effectiveBullet(b).text?.trim()).filter(Boolean);
    }
  });
  return resume;
}

/** Counts for the review summary line. */
export function reviewCounts(entries) {
  const all = entries.flatMap((e) => e.bullets);
  const changed = all.filter((b) => (b.choice ?? "revised") !== "revised").length;
  const flagged = all.map(effectiveBullet).filter((b) => b.flags.length).length;
  return { total: all.length, changed, flagged };
}
