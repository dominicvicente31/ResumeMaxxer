# Resume Maxxer: project progress and decision record

Dec 7, 2026 · Copied from the team's [Google Doc](https://docs.google.com/document/d/1l4sjYTXrpMVn9NAerEG_TQ9fRxcqfvZWQm0HpdwR5gw/edit), which also holds the timeline and architecture figures.

As of Dec 7, 2026, Resume Maxxer runs end to end as a React app on a FastAPI backend, has been measured twice with the real Claude API, and has entered report-and-demo week. This record traces how it got there and why each major direction was chosen, drawn from the repository's commit history, work plan and evaluation logs.

## Project overview

Resume Maxxer is an AI resume tool for students and recent graduates. A student uploads a draft resume and a job posting. The app returns a model-graded alignment score, writing advice, and rewritten bullets that stay true to what the student actually did, then exports the result in a consistent template (PDF, Word or plain text). A Create page builds a resume from scratch through a questionnaire.

The guiding promise is **"nothing you didn't say"**: every rewrite is checked against the student's original wording, and several decisions below trade polish for truthfulness to keep that promise.

| Team member | Area owned |
| --- | --- |
| Dominic Vicente | Backend API and React frontend (B1–B10); Web experience (W1–W8) |
| Prakhar Sahu | LLM and truthfulness (L1–L7); Job matching and training data (M1–M7) |
| Jason Zaelit | LLM and truthfulness; Job matching (co-owner); cross-area work on branch `jason/all-areas` |
| Titus | Evaluation and integration (E1–E9) |
| Adyant | Draft parsing and DOCX template: open stories T1, T4, T6, T7 |

Draft parsing and DOCX template (T1–T8) had no named owner; Jason completed most of it on Nov 28, and Adyant claimed the remaining open stories (T1, T4, T6, T7) on Dec 7.

## Milestone timeline

The first version of every module was written on Nov 15; most of the shipped app was built between Nov 26 and Dec 6.

No commits landed between Nov 15 and Nov 26; Nov 26–29 then carried the re-scope, the React app, the first real-API run and the feature freeze. The Dec 6 truthfulness fix is the last change to model behaviour before report week. (Timeline figure: see the Google Doc.)

## System architecture

A React frontend sends each resume and job posting to a stateless FastAPI server, which runs one pipeline (`evaluate.py`) and stores nothing. (Architecture figure: see the Google Doc.)

The evaluation harness calls the same pipeline modules as the app, so the measured numbers come from the code students use. Without an API key, a stand-in provider replays pre-written replies so the app and tests still run.

## Decision log

Seventeen direction-setting decisions shaped the project; the biggest were moving to React with a model-graded score (Nov 27) and tightening the rewrite prompt for truthfulness (Dec 6). Newest first.

| Date | Decision | Why | Trade-off or alternative |
| --- | --- | --- | --- |
| Dec 8 | Generate the T1 parser test set (fake people, real template layouts) instead of waiting for collected resumes | Unblocks T2; the layouts are the common ones students use | The parser is now tuned to files we made; real resumes will still find failures |
| Dec 8 | Put the role and employer on separate lines and use bold capital headings in both looks (T6) | OpenResume's parser read no job titles from Classic's "Role, Employer" line and missed Modern's title-case headings | One more line per entry in Classic |
| Dec 8 | Add The Muse as a second posting source; keep USAJOBS (M1) | Private-sector internships read differently from federal postings | Terms not yet confirmed; the run must record them |
| Dec 6 | Raise the job-description minimum from 50 to 100 characters (M7) | With the real model, 7 of 10 jobs cut to 50 characters could not be graded; none failed at 100 | Tested on synthetic jobs only; nothing tested between 50 and 100. To be repeated on real postings |
| Dec 6 | Build the job-posting corpus from USAJOBS student and recent-graduate listings (M1) | Public-domain OPM data with clear terms; avoids scraping against site terms | Federal postings are more formal than private internships; fetch needs a free key and has not been run yet |
| Dec 6 | Rewrite prompt forbids added purposes, outcomes, audiences and stronger verbs; the job posting may only decide order (L2) | E2 showed about a quarter of rewrites added unstated claims the rule-based guard could not see | Clarity gain fell from +0.15 to +0.04 and the alignment gain disappeared; kept because truthfulness is the core promise |
| Dec 6 | Leave `SYSTEM_PROMPT` unchanged during the L2 fix | Changing it would invalidate all 82 recorded stand-in replies | Only `BULLET_RULES` changed; 39 bullet replies were re-keyed |
| Dec 1 | Rebuild resume creation in React (W8) | Retiring Streamlit had dropped the "creation" the tagline promises | Added a `POST /api/draft` route; more surface to test before the freeze |
| Nov 28 | Add a stand-in model (`RESUME_MAXXER_LLM=standin`) | No shared API key yet; the team was blocked on real runs | Every stand-in result is labeled; stand-in numbers count as pipeline tests, never model results |
| Nov 28 | Add an LLM-as-judge fact check behind the same interface, off by default (L4) | Rule-based guard catches 100% of planted numbers and names but 0% of plain-word claims | Extra model calls per evaluation; enabled with `RESUME_MAXXER_JUDGE=1` |
| Nov 28 | Retire the Streamlit app; React is the only front end | Two front ends doubled the work; React already covered the main flow | Temporarily lost the Create questionnaire (restored Dec 1) |
| Nov 28 | Add PDF and plain-text export, with PDF as the main download (B10, T7) | Students submit PDFs; Word stays behind an arrow | PDF still needs a Unicode font for non-Latin names |
| Nov 28 | Cap parsing at 100,000 characters, 10 PDF pages or 20 MB of Word text (T8) | A huge upload could exhaust server memory | Very long resumes are refused with a clear 422 message |
| Nov 27 | Grade job fit with the model (`score_alignment`, 0–100 or -1); keep TF-IDF as a secondary "wording overlap" score | TF-IDF rewards repeated words, not evidence; the model can judge keyword coverage, evidence and fit | Model grades are noisy (about 1–2 points run to run) and the same model rewrites and grades |
| Nov 27 | Store history, the primary resume and saved jobs in the browser; the server stores nothing | Privacy: no database, no one sees anyone else's resumes | Clearing the browser loses history; the app says so (W6) |
| Nov 27 | Require a job description everywhere (UI, API, pipeline, evaluation) | Grading against a one-liner is meaningless | Students without a target job must paste one |
| Nov 27 | Make React the main front end, served by a FastAPI API through one pipeline (`evaluate.py`) | A stateless API keeps the key server-side and gives one place to add result fields | Re-scoped the unclaimed work-plan areas |

Two working practices also count as decisions. **Keep the student's original wording** in facts beside the rewritten bullets, so every truthfulness check can compare the two. **Label AI-assisted work:** commits made with Claude Code appear under the author "Claude" in git history, and any reading of results done by Claude Code rather than a teammate is marked as such and queued for human confirmation.

## Evaluation

Two full real-API runs on 20 synthetic resumes show the truthfulness fix worked at a cost: clarity gains shrank from +0.15 to +0.04, and no clear invented claims remain in a first read of 111 bullets.

**Method.** `evaluation/run_eval.py` scores each of 20 synthetic resume/job pairs (E1; varied by major, experience and how messy the facts are; no real people's data) before and after the rewrite, on four metrics: model alignment grade, TF-IDF wording overlap, a five-check rule-based clarity score, and rule-based factual accuracy. Every run writes a manifest with the model, git commit and prompt hashes (E6). Both runs used claude-opus-5-5, 77 calls each.

| Metric | E2, Nov 28 (old prompt) | E2b, Dec 6 (strict prompt) |
| --- | --- | --- |
| Alignment, model grade 0–100 | 72.45 → 74.85 (+2.4, p = 0.005) | 73.30 → 71.95 (−1.35) |
| Wording overlap, TF-IDF | 0.068 → 0.080 (+0.012, not significant) | 0.068 → 0.067 (−0.001) |
| Clarity, rule-based | 0.626 → 0.778 (+0.152, p < 0.001) | 0.626 → 0.669 (+0.043) |
| Factual accuracy, rule-based guard | 1.000 | 1.000 |
| Bullets adding a clear unstated claim (first read) | about 1 in 4 | 0 of 111 (3 borderline) |
| Bullets within 80% similarity of the original fact | 15% | 78% |
| Approximate cost | $0.79 | $0.87 |

E2 p-values are paired Wilcoxon tests; no significance tests were run on E2b.

**How to read these numbers.**

- The rule-based guard only sees numbers and named terms, so its 1.000 says nothing about plain-word claims. The "first read" counts were done by Claude Code, not a teammate, and still need human confirmation.
- The alignment grader is noisy: identical "before" resumes scored 72.45 in E2 and 73.30 in E2b. Moves of 1–2 points are not results.
- On a labeled set of 40 bullets (20 with a planted claim), the rule-based guard caught 100% of planted numbers and tool names and 0% of plain-word claims; the model judge (L4) caught 20 of 20 with no false alarms. The planted claims were written for the test, so this is a minimum check.
- Usability: an expert review (Nov 28) and second pass (Nov 29) produced 15 findings; 14 are fixed, and a hallway test with three people outside the team passed on Dec 7. 98 backend tests pass, and the browser walkthrough passes 66/66 without an API key and 63/63 with the real key (Dec 7).

## Status and open items

The app and every planned feature work; what remains before submission is mostly human judgment (ratings) and real-data runs that need a key or network.

| Area | Done | Still open |
| --- | --- | --- |
| Backend API and React frontend (B) | B1–B10 (B8 real-key walkthrough done Dec 7) | — |
| Web experience (W) | W1–W8 (W1 hallway test passed Dec 7; W8 extended Dec 7) | — |
| LLM and truthfulness (L) | L1 smoke test; L2 prompt fix measured once; L3 labeled set plus a free added-words check (19 of 20 caught, Dec 8); L4 judge on the labeled set; one script for every paid run | Teammate fills the L2 hand-read sheet; L4 judge on real rewrites, L5 advice ratings, L6 cheaper-model run, L7 stability run (all need credits) |
| Job matching (M) | M3 band calibration (synthetic); M4 tokens; M5 fallback keywords; M7 interim answer; M1 second source (The Muse) | M1 fetch postings (record The Muse's terms first), then M2 retrain; M6 model vs TF-IDF vs human |
| Parsing and export (T) | T1 10-layout test set and T2 fixes (67% to 100%); T3 kept sections; T5 page count, checked against Word; T6 read back by two free parsers (OpenResume for PDF, resume-parser for Word); T7 second template and Unicode font; T8 parse limits; T4 checked in Word, Google Docs and LibreOffice | T1 real resumes; T4 sign-off (review page) |
| Evaluation (E) | E1 cases; E2 first run; E5 charts; E6 manifests | E3, E4, E9 human ratings; repeat run to confirm E2b |

The original schedule slipped once: the week 1 checkpoint (first real-key run by Nov 22) was met on Nov 28.

**Report-week plan (from the work plan, E8):**

- [ ] Report sections assigned by Dec 7
- [ ] Report draft by Dec 10
- [ ] Demo rehearsed once with the real key ([DEMO_SCRIPT.md](DEMO_SCRIPT.md))
- [ ] E4 read confirmed; E3, E9 and L5 dropped Dec 12 and listed as a limitation
- [ ] Team decides whether to keep the strict rewrite prompt given the smaller clarity gain

## Sources

Every claim comes from the project repository (GitHub `dominicvicente31/cs450resumemaxxer`, branch `develop` at commit `e620046`, Dec 7, 2026), plus the Dec 7 B8, W1 and W8 updates.

- `README.md`: product description, architecture table, request flow
- [WORK_PLAN.md](WORK_PLAN.md): areas, owners, stories, schedule, "What changed" notes, risks, contributions
- [L2_PROMPT_LOG.md](L2_PROMPT_LOG.md): the truthfulness problem, prompt change and E2b comparison
- `evaluation/e2/README.md` and `evaluation/e2b/README.md`: run results, costs and caveats
- [W1_USABILITY_REVIEW.md](W1_USABILITY_REVIEW.md): usability findings and hallway-test plan
- Git history (41 commits, Nov 15 – Dec 6, 2026) and pull requests #1–#17
