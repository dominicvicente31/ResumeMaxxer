import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import Arrow from "../components/Arrow.jsx";
import DownloadMenu from "../components/DownloadMenu.jsx";
import { useUpload } from "../context/UploadContext.jsx";
import { MIN_JOB_DESCRIPTION_CHARS, checkBullet, draftResume, resumeAsText } from "../api/client.js";
import { ISSUE_HELP, addedWords, describeAdded, describeFlags } from "../review/bulletReview.js";

/**
 * Create a resume from scratch (work plan W8): a questionnaire, then a review of
 * the drafted bullets, then Download PDF (Word and plain text behind the arrow).
 *
 * In the review, words the model wrote that aren't in the student's answers are
 * highlighted (design suggestion 1). Each entry can get a bullet of the
 * student's own or be redrafted alone, and "Check against a job" hands the
 * resume to the Upload page as a .txt file.
 *
 * The student's answers and the drafted resume are kept in this browser
 * (cleared by "Clear all my data"), so a reload doesn't lose them.
 */

const ANSWERS_KEY = "resume-maxxer.create-answers";
const RESULT_KEY = "resume-maxxer.create-result";
const MAX_EDUCATION = 4;
const MAX_ENTRIES = 6; // matches MAX_CREATE_ENTRIES in api.py

const blankEducation = () => ({ school: "", degree: "", dates: "", details: "" });
const blankEntry = () => ({ title: "", organization: "", dates: "", factsText: "" });
const BLANK = {
  contact: { name: "", email: "", phone: "", linksText: "" },
  education: [blankEducation()],
  experience: [blankEntry()],
  projects: [],
  skillsText: "",
  jobDescription: "",
};

function load(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
}
function save(key, value) {
  try {
    if (value == null) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Storage blocked: the page still works, it just won't survive a reload.
  }
}

const lines = (text) => text.split("\n").map((l) => l.trim()).filter(Boolean);
const filled = (entry) => entry.title.trim() || entry.factsText.trim();

/** Questionnaire answers -> the Resume shape the API expects (models.py). */
function toResume(a) {
  const entry = (e) => ({ title: e.title.trim(), organization: e.organization.trim(), dates: e.dates.trim(), facts: lines(e.factsText), bullets: [] });
  return {
    contact: { name: a.contact.name.trim(), email: a.contact.email.trim(), phone: a.contact.phone.trim(), links: lines(a.contact.linksText) },
    education: a.education.filter((e) => e.school.trim()).map((e) => ({ ...e, school: e.school.trim() })),
    experience: a.experience.filter(filled).map(entry),
    projects: a.projects.filter(filled).map(entry),
    skills: a.skillsText.split(",").map((s) => s.trim()).filter(Boolean),
    other_sections: [],
  };
}

/** What still blocks Build resume, in plain words (same rules as the API). */
function missingSteps(a) {
  const missing = [];
  if (!a.contact.name.trim()) missing.push("enter your full name");
  const entries = [...a.experience, ...a.projects];
  if (!entries.some((e) => lines(e.factsText).length)) missing.push("describe at least one experience or project");
  if (entries.some((e) => lines(e.factsText).length && !e.title.trim())) missing.push("give each experience or project a role or name");
  return missing;
}

function TextField({ id, label, value, onChange, placeholder, hint }) {
  return (
    <label className="field" htmlFor={id}>
      <span>{label}</span>
      <input id={id} type="text" className="text-input" value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
      {hint && <span className="field-help">{hint}</span>}
    </label>
  );
}

function EntryFields({ kind, index, entry, onChange, onRemove }) {
  const project = kind === "projects";
  const id = `${kind}-${index}`;
  const set = (key) => (value) => onChange({ ...entry, [key]: value });
  return (
    <fieldset className="card create-entry">
      <legend>{project ? "Project" : "Experience"} {index + 1}</legend>
      <div className="create-grid">
        <TextField id={`${id}-title`} label={project ? "Project name" : "Role"} value={entry.title} onChange={set("title")}
          placeholder={project ? "Book Trends Report" : "Student Assistant"} />
        <TextField id={`${id}-org`} label={project ? "Course or context" : "Organization"} value={entry.organization} onChange={set("organization")}
          placeholder={project ? "Analytics class" : "University Library"} />
        <TextField id={`${id}-dates`} label="Dates" value={entry.dates} onChange={set("dates")} placeholder="Sep 2025 - Present" />
      </div>
      <label className="field" htmlFor={`${id}-facts`}>
        <span>What did you do? One fact per line, in plain words</span>
        <textarea id={`${id}-facts`} rows={4} value={entry.factsText} onChange={(e) => set("factsText")(e.target.value)}
          placeholder={"organized circulation records\nanswered questions from about 20 students a shift"} />
        <span className="field-help">Include real numbers where you have them. The app only rephrases what you write here.</span>
      </label>
      <div><button type="button" className="button small danger" onClick={onRemove}>Remove {project ? "project" : "experience"} {index + 1}</button></div>
    </fieldset>
  );
}

/** Fact-guard flags and clarity issues for a bullet the student wrote or changed. */
async function checkOwnBullet(text, entry) {
  const checks = await checkBullet(text, { facts: entry.facts, context: `${entry.title} ${entry.organization}` });
  return { text, flags: checks.flags, issues: checks.issues, own: true };
}

/** A drafted bullet with the words the model added marked. The student's own wording is shown as is. */
function BulletText({ bullet, sources }) {
  if (bullet.own) return <span>{bullet.text}</span>;
  const { segments } = addedWords(bullet.text, sources);
  return <span>{segments.map((s, i) => (s.added ? <mark key={i} className="added">{s.text}</mark> : s.text))}</span>;
}

function DraftedBullet({ bullet, entry, sources, onSave, onRemove }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(bullet.text);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const addedNote = bullet.own ? "" : describeAdded(addedWords(bullet.text, sources).phrases);

  const saveEdit = async () => {
    const text = draft.trim();
    if (!text) { setError("A bullet can't be empty. Use Remove to drop it."); return; }
    setBusy(true);
    setError("");
    try {
      onSave(await checkOwnBullet(text, entry));
      setEditing(false);
    } catch (err) {
      setError(err.message || "That didn't work. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <li className="drafted-bullet">
      {editing ? (
        <div className="bullet-edit">
          <textarea aria-label="Bullet wording" rows={2} value={draft} autoFocus onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Escape" && !busy) { e.preventDefault(); setDraft(bullet.text); setEditing(false); } }} />
          <div className="bullet-actions">
            <button type="button" className="button small primary" onClick={saveEdit} disabled={busy}>{busy ? "Checking…" : "Save"}</button>
            <button type="button" className="button small" onClick={() => { setDraft(bullet.text); setEditing(false); }} disabled={busy}>Cancel</button>
          </div>
        </div>
      ) : (
        <>
          <BulletText bullet={bullet} sources={sources} />
          {addedNote && <div className="flag">{addedNote}</div>}
          {bullet.flags?.length > 0 && <div className="flag">{describeFlags(bullet.flags)}</div>}
          {bullet.issues?.length > 0 && (
            <details className="issues">
              <summary>Passes {5 - bullet.issues.length} of 5 clarity checks</summary>
              <ul>{bullet.issues.map((name) => <li key={name}>{ISSUE_HELP[name] ?? name}</li>)}</ul>
            </details>
          )}
          <div className="bullet-actions">
            <button type="button" className="button small" onClick={() => { setDraft(bullet.text); setEditing(true); }}>Edit</button>
            <button type="button" className="button small danger" onClick={onRemove}>Remove</button>
          </div>
        </>
      )}
      {error && <p className="field-help error">{error}</p>}
    </li>
  );
}

function AddBullet({ entry, onAdd }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const close = () => { setOpen(false); setDraft(""); setError(""); };

  const add = async () => {
    const text = draft.trim();
    if (!text) { setError("Write the bullet first."); return; }
    setBusy(true);
    setError("");
    try {
      onAdd(await checkOwnBullet(text, entry));
      close();
    } catch (err) {
      setError(err.message || "That didn't work. Try again.");
    } finally {
      setBusy(false);
    }
  };

  if (!open) return <button type="button" className="button small" onClick={() => setOpen(true)}>Add a bullet</button>;
  return (
    <div className="bullet-edit">
      <textarea aria-label="New bullet" rows={2} value={draft} autoFocus onChange={(e) => setDraft(e.target.value)}
        placeholder="Trained two new student assistants on the checkout desk"
        onKeyDown={(e) => { if (e.key === "Escape" && !busy) { e.preventDefault(); close(); } }} />
      <div className="bullet-actions">
        <button type="button" className="button small primary" onClick={add} disabled={busy}>{busy ? "Checking…" : "Add"}</button>
        <button type="button" className="button small" onClick={close} disabled={busy}>Cancel</button>
      </div>
      {error && <p className="field-help error">{error}</p>}
    </div>
  );
}

export default function CreatePage() {
  const navigate = useNavigate();
  const upload = useUpload();
  const [answers, setAnswers] = useState(() => load(ANSWERS_KEY, BLANK));
  const [result, setResult] = useState(() => load(RESULT_KEY, null));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [downloadError, setDownloadError] = useState("");
  const [redrafting, setRedrafting] = useState(null); // entry index being redrafted
  const [entryErrors, setEntryErrors] = useState({}); // entry index -> message
  const [handingOff, setHandingOff] = useState(false);

  // An untouched form isn't saved, so "Clear all my data" leaves nothing behind.
  useEffect(() => save(ANSWERS_KEY, JSON.stringify(answers) === JSON.stringify(BLANK) ? null : answers), [answers]);
  useEffect(() => save(RESULT_KEY, result), [result]);

  const update = (patch) => setAnswers((a) => ({ ...a, ...patch }));
  const setContact = (key) => (value) => update({ contact: { ...answers.contact, [key]: value } });
  const setListItem = (list, index, value) => update({ [list]: answers[list].map((item, i) => (i === index ? value : item)) });
  const removeListItem = (list, index) => update({ [list]: answers[list].filter((_, i) => i !== index) });

  const missing = missingSteps(answers);
  const entryCount = [...answers.experience, ...answers.projects].filter((e) => lines(e.factsText).length).length;

  const build = async (event) => {
    event.preventDefault();
    if (missing.length) return;
    setBusy(true);
    setError("");
    try {
      setResult(await draftResume(toResume(answers), answers.jobDescription.trim()));
      window.scrollTo(0, 0);
    } catch (err) {
      setError(err.message || "The resume couldn't be built. Try again.");
    } finally {
      setBusy(false);
    }
  };

  // --- Review: the drafted resume, editable, ready to download ------------
  if (result) {
    const resume = result.resume;
    const allEntries = [...resume.experience, ...resume.projects];
    const changeBullets = (entryIndex, change) => {
      setResult((r) => {
        const next = structuredClone(r);
        const bullets = change(next.entries[entryIndex].bullets);
        next.entries[entryIndex].bullets = bullets;
        const nExp = next.resume.experience.length;
        const target = entryIndex < nExp ? next.resume.experience[entryIndex] : next.resume.projects[entryIndex - nExp];
        target.bullets = bullets.map((b) => b.text);
        return next;
      });
    };
    const flagged = result.entries.flatMap((e) => e.bullets).filter((b) => b.flags?.length).length;
    const sourcesFor = (entry) => [...entry.facts, entry.title, entry.organization, ...resume.skills];
    const anyAdded = result.entries.some((e, i) =>
      e.bullets.some((b) => !b.own && addedWords(b.text, sourcesFor(allEntries[i])).phrases.length));

    // One model call for one entry: the same /api/draft route, sent a resume holding only that entry.
    const redraft = async (entryIndex) => {
      const source = allEntries[entryIndex];
      if (result.entries[entryIndex].bullets.some((b) => b.own)
        && !window.confirm("Redrafting replaces this entry's bullets, including the ones you wrote or edited. Redraft anyway?")) return;
      const isProject = entryIndex >= resume.experience.length;
      const only = { ...source, bullets: [] };
      setRedrafting(entryIndex);
      setEntryErrors((errors) => ({ ...errors, [entryIndex]: "" }));
      try {
        const fresh = await draftResume(
          { contact: resume.contact, education: [], experience: isProject ? [] : [only], projects: isProject ? [only] : [], skills: [], other_sections: [] },
          answers.jobDescription.trim(),
        );
        changeBullets(entryIndex, () => fresh.entries[0].bullets);
        if (fresh.warnings?.length) setEntryErrors((errors) => ({ ...errors, [entryIndex]: fresh.warnings.join(" ") }));
      } catch (err) {
        setEntryErrors((errors) => ({ ...errors, [entryIndex]: err.message || "That entry couldn't be redrafted. Try again." }));
      } finally {
        setRedrafting(null);
      }
    };

    // Hand the resume to the Upload page as a .txt file, so it gets graded against a job like any upload.
    const checkAgainstJob = async () => {
      setHandingOff(true);
      setDownloadError("");
      try {
        const text = await resumeAsText(resume);
        const name = resume.contact.name.trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || "my";
        upload.reset();
        upload.setFile(new File([text], `${name}_resume.txt`, { type: "text/plain" }));
        if (!upload.jobDescription.trim() && answers.jobDescription.trim().length >= MIN_JOB_DESCRIPTION_CHARS) {
          upload.setJobDescription(answers.jobDescription.trim());
        }
        navigate("/upload");
      } catch (err) {
        setDownloadError(err.message || "The resume couldn't be prepared. Try again.");
        setHandingOff(false);
      }
    };

    return (
      <section>
        <div className="results-header">
          <div>
            <h1>Your new resume</h1>
            <p className="muted">
              {resume.contact.name} · {allEntries.length} {allEntries.length === 1 ? "entry" : "entries"}.
              Check every bullet, edit anything that isn't quite right, then download.
              {flagged > 0 ? ` ${flagged} bullet${flagged === 1 ? " needs" : "s need"} a fact check.` : ""}
            </p>
            {anyAdded && (
              <p className="muted small"><mark className="added">Highlighted words</mark> aren't in what you wrote. Keep them only if they're true.</p>
            )}
          </div>
          <div className="actions results-actions">
            <DownloadMenu resume={resume} onError={setDownloadError} />
            <button type="button" className="button" onClick={checkAgainstJob} disabled={handingOff}>
              {handingOff ? "Preparing…" : "Check against a job"}
            </button>
            <button type="button" className="button" onClick={() => setResult(null)}>Edit answers</button>
          </div>
        </div>
        {downloadError && <p className="notice error">{downloadError}</p>}
        {result.warnings?.length > 0 && <div className="notice">{result.warnings.map((w) => <p key={w}>{w}</p>)}</div>}

        {result.entries.map((entry, entryIndex) => {
          const source = allEntries[entryIndex];
          return (
            <div key={`${entry.section}-${entryIndex}`} className="card">
              <h2>{entry.title} <span className="muted small">· {entry.section}</span></h2>
              {source.organization || source.dates ? <p className="muted small">{[source.organization, source.dates].filter(Boolean).join(" · ")}</p> : null}
              {entry.bullets.length === 0 ? (
                <p className="muted">No bullets left. Edit your answers to add facts for this entry.</p>
              ) : (
                <ul className="drafted-list">
                  {entry.bullets.map((bullet, bulletIndex) => (
                    <DraftedBullet
                      key={`${bulletIndex}-${bullet.text}`}
                      bullet={bullet}
                      entry={source}
                      sources={sourcesFor(source)}
                      onSave={(next) => changeBullets(entryIndex, (list) => list.map((b, i) => (i === bulletIndex ? next : b)))}
                      onRemove={() => changeBullets(entryIndex, (list) => list.filter((_, i) => i !== bulletIndex))}
                    />
                  ))}
                </ul>
              )}
              <div className="bullet-actions entry-actions">
                <AddBullet entry={source} onAdd={(next) => changeBullets(entryIndex, (list) => [...list, next])} />
                <button type="button" className="button small" onClick={() => redraft(entryIndex)} disabled={redrafting !== null}
                  aria-label={`Redraft ${entry.title}`}>
                  {redrafting === entryIndex ? "Redrafting…" : "Redraft"}
                </button>
              </div>
              {entryErrors[entryIndex] && <p className="field-help error" role="status">{entryErrors[entryIndex]}</p>}
              <details className="issues facts-used">
                <summary>What you wrote</summary>
                <ul>{source.facts.map((f) => <li key={f}>{f}</li>)}</ul>
              </details>
            </div>
          );
        })}

        <div className="card clear-data">
          <h2>Start a different resume</h2>
          <p className="muted">Clears your answers and this draft from this browser. Download first if you want to keep it.</p>
          <button type="button" className="button danger" onClick={() => { setResult(null); setAnswers(BLANK); }}>Start over</button>
        </div>
      </section>
    );
  }

  // --- Questionnaire --------------------------------------------------------
  return (
    <section className="narrow create">
      <h1>Create a resume</h1>
      <p className="muted">
        No resume yet? Answer a few questions in your own words. The app turns your facts into resume bullets, never adds
        anything you didn't write, and gives you a PDF to download. Already have one? <Link to="/upload">Upload it instead</Link>.
      </p>

      <form onSubmit={build} noValidate className="create-form">
        <fieldset className="card">
          <legend>Contact</legend>
          <div className="create-grid">
            <TextField id="contact-name" label="Full name (required)" value={answers.contact.name} onChange={setContact("name")} placeholder="Jordan Lee" />
            <TextField id="contact-email" label="Email" value={answers.contact.email} onChange={setContact("email")} placeholder="jordan.lee@example.edu" />
            <TextField id="contact-phone" label="Phone" value={answers.contact.phone} onChange={setContact("phone")} placeholder="555-0102" />
          </div>
          <label className="field" htmlFor="contact-links">
            <span>Links, one per line (LinkedIn, GitHub, portfolio)</span>
            <textarea id="contact-links" rows={2} value={answers.contact.linksText} onChange={(e) => setContact("linksText")(e.target.value)} />
          </label>
        </fieldset>

        {answers.education.map((edu, i) => (
          <fieldset key={`edu-${i}`} className="card">
            <legend>Education {i + 1}</legend>
            <div className="create-grid">
              <TextField id={`edu-${i}-school`} label="School" value={edu.school} onChange={(v) => setListItem("education", i, { ...edu, school: v })} placeholder="North Valley University" />
              <TextField id={`edu-${i}-degree`} label="Degree and major" value={edu.degree} onChange={(v) => setListItem("education", i, { ...edu, degree: v })} placeholder="B.S. Information Systems" />
              <TextField id={`edu-${i}-dates`} label="Dates" value={edu.dates} onChange={(v) => setListItem("education", i, { ...edu, dates: v })} placeholder="May 2028" />
              <TextField id={`edu-${i}-details`} label="GPA, coursework, honors" value={edu.details} onChange={(v) => setListItem("education", i, { ...edu, details: v })} />
            </div>
            {answers.education.length > 1 && (
              <div><button type="button" className="button small danger" onClick={() => removeListItem("education", i)}>Remove education {i + 1}</button></div>
            )}
          </fieldset>
        ))}
        {answers.education.length < MAX_EDUCATION && (
          <button type="button" className="button small" onClick={() => update({ education: [...answers.education, blankEducation()] })}>Add education</button>
        )}

        {["experience", "projects"].map((kind) => (
          <div key={kind} className="create-group">
            <h2>{kind === "experience" ? "Experience" : "Projects"}</h2>
            <p className="muted small">
              {kind === "experience" ? "Jobs, internships, volunteering, campus roles." : "Class projects, personal projects, hackathons, research."}
            </p>
            {answers[kind].map((entry, i) => (
              <EntryFields key={`${kind}-${i}`} kind={kind} index={i} entry={entry}
                onChange={(value) => setListItem(kind, i, value)} onRemove={() => removeListItem(kind, i)} />
            ))}
            {answers[kind].length < MAX_ENTRIES && (
              <button type="button" className="button small" onClick={() => update({ [kind]: [...answers[kind], blankEntry()] })}>
                Add {kind === "experience" ? "experience" : "project"}
              </button>
            )}
          </div>
        ))}

        <fieldset className="card">
          <legend>Skills and target job</legend>
          <TextField id="skills" label="Skills, separated by commas" value={answers.skillsText} onChange={(v) => update({ skillsText: v })} placeholder="SQL, Excel, Tableau" />
          <label className="field" htmlFor="create-job">
            <span>Target job description <span className="muted">(optional)</span></span>
            <textarea id="create-job" rows={4} value={answers.jobDescription} onChange={(e) => update({ jobDescription: e.target.value })}
              placeholder="Paste a posting and the bullets will use its wording where your facts support it." />
          </label>
        </fieldset>

        {error && <p className="notice error">{error}</p>}
        <div className="actions">
          <button type="submit" className="button primary cta" disabled={busy || missing.length > 0} aria-describedby="build-help">
            {busy ? "Building your resume…" : "Build resume"} <Arrow />
          </button>
          <span id="build-help" className="field-help" role="status">
            {busy
              ? `Writing bullets for ${entryCount} ${entryCount === 1 ? "entry" : "entries"}. This takes about ${Math.max(10, entryCount * 8)} seconds.`
              : missing.length
                ? `To continue, ${missing.join(" and ")}.`
                : "Your answers go to Anthropic's Claude API to write the bullets. The server keeps nothing."}
          </span>
        </div>
      </form>
    </section>
  );
}
