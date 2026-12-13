# Work plan

The project is split into six areas, one per team member, with the stories for each area and when they are due.

> **Assigned so far:** Dominic Vicente (Backend API and React frontend; Web experience) and Titus (Evaluation and integration). The other three areas still need owners; write your name in the Owner column once the team agrees. Unclaimed areas were re-scoped on Nov 27 to fit the React app, the model-graded alignment score, and history stored on each device (see "What changed on Nov 27"). The dates were filled in without the course deadline, so shift the weeks to match the real due date. The stories and their order still hold.

## Where the project stands (Nov 29, 2026)

The app runs locally end to end: a React frontend backed by a FastAPI server. The original Streamlit app was retired on Nov 28. 85 backend tests and a 62-check browser walkthrough pass without an API key (re-run Nov 29).

- **Done:** 20 synthetic resumes for the test plan (E1). React app with upload preview, results, history, primary resume, and saved job descriptions (B1 to B7). Model-graded job alignment, 0-100 or -1 when it can't grade (B3). CI builds the frontend (B9). B8 done on Dec 7: the browser walkthrough, `npm run e2e`, passes with the real key (63/63) and without one (66/66), and `npm run demo:check` passes 9/9 with the real key. W1 done on Dec 7 (hallway test passed). **First real-API runs on Nov 28:** the smoke test (L1) and a full evaluation (E2, `evaluation/e2/`): clarity 0.63 to 0.78, alignment 72.5 to 74.9.
- **Still open:** in the first real run (E2) about a quarter of rewritten bullets **added unstated claims in plain words** that the rule-based fact guard can't see (L2, L4, E4). After the Dec 6 prompt fix a first read of the E2b run finds none clearly; a teammate has not confirmed it. Job matching is still **untrained** (no postings in `data/`). The fact guard is checked against a read of every rewrite (E4). **E3 and E9 (human ratings of clarity and alignment) and L5 (advice ratings) were dropped on Dec 12**, so the clarity score and alignment grade are reported without a human check.

### What changed on Nov 27

These changes affect several areas; the stories below already account for them.

- **The React app (`frontend/`) is the main front end.** It covers the "improve a draft" flow.
- **Job fit is graded by the model.** `llm.score_alignment` scores keyword coverage, the evidence behind those keywords, and fit to the posting. TF-IDF from `similarity.py` is now a secondary "wording overlap" number and the offline baseline.
- **A job description is required, at least 100 characters** (raised from 50 on Dec 6, see M7), everywhere: UI, API, pipeline, and evaluation cases.
- **History stays on the user's device.** Submissions (30 max), the primary resume, and saved job descriptions live in the browser's localStorage. The server stores nothing, so there is no database.
- **One pipeline.** `resume_maxxer/evaluate.py` runs every step for the API. Anything a student should see goes in its result; problems go in `evaluation.warnings`, which the Results page already shows.
- **Uploads are capped at 5 GB.** Files are parsed in memory on the server.

### What changed on Nov 28

- **The Streamlit app is retired.** `app.py`, `resume_maxxer/ui/`, and their tests were removed; they're in git history before Nov 28. React is now the only front end.
- **Creating a resume from scratch is gone for now.** The Create questionnaire lived only in Streamlit. The app now only improves an existing draft. This was the "creation" in the project's tagline, so either W8 gets an owner before the freeze or the presentation lists it as future work. `llm.draft_bullets` is kept: `run_eval.py` uses it and W8 will need it.

### Branch `jason/all-areas` (Nov 28): progress on every area, owners unchanged

Jason worked on open stories in every area on one branch, ahead of owners being agreed. The Owner column is untouched: owners decide in review whether each piece stays. Only the L1 smoke test, the E2 run and one app walkthrough have used the real Claude API (Nov 28, about $0.95 in total).

**Stand-in model.** With no key, `RESUME_MAXXER_LLM=standin` makes the app and the evaluation run on replies written ahead of time (`resume_maxxer/standin.py`, `evaluation/standin/`). Claude Code wrote the 82 replies on this branch, acting as the model: bullet drafts for the 20 cases, 40 alignment grades, and one full demo resume. Every stand-in result is labeled as such: a `provider` column in the CSV, a banner and a warning in the app. **Stand-in numbers are a test of the pipeline, not model results.** L1 and E2 stay open until a real-key run.

| Story | Where it stands on this branch |
| --- | --- |
| L1 | Done on Nov 28. `python -m resume_maxxer.smoke` passed 6/6 against the real API with Jason's key (about $0.08). The draft rewrite added an unstated detail ("maintaining orderly data for day-to-day reference"), which L2 and L4 should look at. |
| L3 | Dec 8: a free third layer, `factcheck.added_claims` (runs of two or more words the student didn't write), catches 8 of 9 planted plain-word claims with no false alarms; rules plus added words catch 19 of 20 (`measure_factcheck`, key `layers`). The Results page now shows the "Added:" note under rewrites. See `docs/L2_PROMPT_LOG.md`. Done for the rule-based guard. `evaluation/factcheck_set.json` has 40 bullets, 20 with one planted claim (labels by construction; teammates should check them). `python -m evaluation.measure_factcheck`: catches 100% of planted numbers and tool names, 0% of planted claims in plain words, no false alarms. |
| L4 | `llm.judge_claims` and `unsupported_claims(..., judge=True)`; on in the app only with `RESUME_MAXXER_JUDGE=1`. Measure with `measure_factcheck --judge` once there is a key. Dec 6: on the 40-bullet labeled set it caught 20 of 20 planted claims (including plain-word ones) with no false alarms; not yet run on real rewrites. Dec 8: `python -m evaluation.claim_review make --judge` runs it on the 111 E2b rewrites and `check` compares it with the hand read (about $0.40, not run: no credits). **Dec 8, real rewrites:** on the 112 rewrites of the repeat run the judge flagged none, the rules none, and added words one ("version control"). That agrees with Claude Code's read (no invented claims, 2 borderline); the human read is in the review page. Labeled set re-run with the judge: 20 of 20 caught, no false alarms. Logs: `evaluation/key_runs/2026-12-08/`. |
| L6 | Every evaluation reports `usage` (calls, input and output tokens). A dollar estimate appears when `RESUME_MAXXER_PRICE_INPUT` and `_OUTPUT` are set. Needs a real run for numbers. Dec 6 (Prakhar): `python -m evaluation.compare_runs A.csv B.csv` puts two runs side by side (model, tokens, cost, metric means); no model calls. Needs a second real run on a cheaper model. **Dec 8:** the same 20 cases on claude-haiku-5-5 (77 calls each). Tokens: Opus 72,684 in / 28,531 out, Haiku 73,629 in / 35,575 out. Rewritten clarity 0.761 on Haiku vs 0.667 on Opus; rule-based factual accuracy 1.00 on both. Alignment after 65.3 vs 72.1, but every call in a run uses the run's model, so Haiku also graded itself: the alignment numbers aren't comparable. Dollar costs need the price variables, which weren't set. Haiku's higher clarity needs a truthfulness read before switching models. |
| L7 | `python -m evaluation.alignment_checks stability` (10 cases x 3 runs, plus three junk inputs that should get -1). Needs a key. Exact commands for the key runs: `docs/KEY_RUNS.md`. Dec 8: `python -m evaluation.key_runs` runs every paid step (L1, L4, E6 repeat, L2 judge, L7, L5, L6) in order and stops if the smoke test fails. Not run: the account is out of credits. **Dec 8, measured:** 8 of 10 cases varied by 5 points or less across 3 runs; example_02 by 6 and example_07 by 8 (62, 54, 55). All three junk inputs got -1. **Not met:** the rubric prompt needs tightening and the check re-run (about $0.35 a run). `evaluation/key_runs/2026-12-08/L7.log`. |
| L2 | Measured once on Dec 6 (E2b, `evaluation/e2b/`): the five logged examples are gone and a first read finds no clear invented claim in 111 bullets (3 borderline); clarity gain fell from +0.15 to +0.04 and the alignment gain disappeared. **The read was by Claude Code; a teammate must confirm it, and the run should be repeated once (E6).** Log and trade-off: `docs/L2_PROMPT_LOG.md`. Dec 8: the hand-read sheet is ready (`python -m evaluation.claim_review make`, then fill `evaluation/ratings/claims/claims_sheet.csv` and run `check`); the free added-words check flags 1 of the 111. |
| L5 | **Dropped Dec 12** (no raters); the advice pack stays in `evaluation/ratings/advice/` and the step is out of `key_runs`. Dec 6 (Prakhar): `python -m evaluation.advice_review make` writes advice for 5 drafts and a sheet per rater (`useful_yes_no`); `check` reports whether both raters gave at least 4 of 5. A rule-based check counts how many lines the advice quotes really appear in the resume. Rubric: `docs/RATING_RUBRICS.md`. **Needs the real model to make the advice and two teammates to rate it. Not measured.** **Dec 8:** advice for the 5 drafts is written (from the repeat run; 69% of quoted lines are found in the resume) in `evaluation/ratings/advice/`. Needs the ratings. |
| M3 | Done on synthetic data. `python -m evaluation.calibrate_bands`; `BANDS` are now 0.021 / 0.07 (Youden J 0.82). The old 0.15 / 0.30 labeled every synthetic resume Weak. Re-run after M2. |
| M4 | Done. C++, C#, F#, .NET, ASP.NET, Node.js, Vue.js and Next.js are kept as tokens and shown with their usual spelling; seven synonyms added. With tests. |
| M5 | Done. When alignment is -1, missing keywords come from wording overlap (ranked with trained IDF weights when a vectorizer exists, with posting boilerplate filtered out), and the Results page says where they came from. |
| M7 | `python -m evaluation.alignment_checks length` cuts postings to 25/50/100/200 characters. Needs a key and real postings. **Dec 8, real postings:** 10 USAJOBS postings (2,969 to 9,254 characters) cut to their first 25/50/100/200 characters: none gradable at 25 or 50, 1 of 10 at 100, 3 of 10 at 200. A posting's opening is its title, agency and promotional text, so a prefix cut says little about pasting a short real posting. Keep 100 as a floor (it stops empty and one-line pastes) and tell students to paste the whole posting; the app already shows "Unable to score" when the model returns -1. `evaluation/key_runs/2026-12-08/M7.log`. |
| M1, M2 | Dec 6 (Prakhar): `python -m resume_maxxer.fetch_postings` builds the corpus from USAJOBS student and recent-graduate announcements (public-domain OPM data; terms recorded in `data/README.md`), then `python -m resume_maxxer.train`, then `python -m evaluation.compare_tfidf` for the before/after on the 20 synthetic cases. **The fetch needs a free USAJOBS API key and a network, so it has not been run: no postings are in `data/` yet.** Dec 8: a second source, The Muse (private-sector entry-level and internship postings): `fetch_postings --source muse`, key optional (`MUSE_API_KEY`). Its terms and response shape are unchecked (their site refused automated reads); whoever runs it records the terms in `data/README.md` first. Federal postings are more formal than private-sector internships; the report should say so. **Dec 8, run:** 150 USAJOBS student and recent-graduate postings fetched (213 results, 62 duplicates dropped; median 1,180 words), kept local in `data/job_postings/` (git-ignored; terms allow redistribution, manifest records the date). **M2 trained and compared:** trained TF-IDF separates matched from mismatched synthetic pairs worse than untrained (Youden J 0.58 vs 0.82; `evaluation/key_runs/2026-12-08/M2_compare_tfidf.json`). Federal vocabulary doesn't match the synthetic tech and business internships. The trained model is saved as `models/tfidf_usajobs.joblib`, a name the app doesn't load, so the app keeps the untrained scoring its bands were calibrated on. The Muse (private-sector) postings would be the next thing to try. |
| M6 | Not started. E9 was dropped on Dec 12, so there is no human relevance rating; M6 can still compare the model grade with TF-IDF on the 20 pairs. |
| T1 | Dec 8: 10 resumes in Word, Google Docs, Overleaf, moderncv, PDF-export and plain-text layouts, generated with fake content (`evaluation/parser_set/`), with answer files. The parser scored 67% of fields at first. Table and failures: `docs/T1_PARSER_RESULTS.md`. Generated, not collected: real resumes would still find more. |
| T2 | Done for side-by-side columns: PDFs are read in layout mode, and a column gap is found and read one column at a time. Dec 8: the T1 failures are fixed, each with a test (`tests/test_parser_layouts.py`): date lines taken for headings, employer-first entries, symbol bullets, wrapped bullets, glued headings, education layouts, and right-aligned dates mistaken for a second column. 100% on the T1 set. |
| T3 | Done. `Resume.other_sections` keeps Awards, Certifications and other unknown sections, exports them in PDF, DOCX and text, and old saved resumes still load. **This changes `models.py`, the shared data model.** |
| T5 | Done. `pageCount` in the evaluation result, measured by rendering the PDF; the Results page warns above one page. Dec 8: checked against Word's own page count on 34 files (17 resumes, both looks): all 34 agree. `docs/T4_T7_EXPORT.md`. |
| T8 | Done. Parsing stops early with a 422: over 100,000 characters, over 10 PDF pages, or over 20 MB of Word text. The API passes the upload's file object, so a huge .txt is never read whole. The 5 GB upload cap is unchanged. |
| T4 | Dec 8: headings kept with their first lines, PDF text in reading order, real bullets, Word line height matching the PDF, file properties set. All 34 Word files open in Word 16 without repair. **Not checked in Google Docs or LibreOffice; needs two teammates to sign off on the look.** `docs/T4_T7_EXPORT.md`. |
| T6 | Dec 8: `python -m evaluation.ats_check` exports 10 resumes in both looks and reads them back. **Independent parser (OpenResume, PDF only):** it read no job titles or employers in the Classic look ("Role, Employer" on one line) and mixed other sections into Skills in Modern (title-case headings). Both fixed: role and employer on separate lines, bold capital headings. Now 100% of name, contact, skills and dates, 80% of titles and employers (OpenResume doesn't know "Camp Counselor" or "Barista" as titles). **Word file (Dec 8):** the open-source resume-parser package read 100% of name, email and phone and put every job's title, employer and dates in the Experience section; skills 90% (it doesn't know an "Activities" heading). **Done**, with two free rule-based parsers, not a commercial ATS. `docs/T4_T7_EXPORT.md`, setup in `evaluation/openresume/`. |
| T7 | Done Dec 8. A Modern look next to Classic, in PDF and Word, chosen in the download menu and remembered. DejaVu Sans is embedded in the PDF for names outside Latin-1 (accented Latin, Greek, Cyrillic; not Chinese, Japanese or Korean). |
| W5 | Done on Nov 29 (Dominic). `docs/DEMO_SCRIPT.md`, prepared resumes in `demo/` (.txt, plus .docx and .pdf from `make_demo_files.py`), example job descriptions on the Saved jobs page, a crash screen instead of a blank page, plain-word model errors, and `npm run demo:check`, which rehearses the script and fails on raw error text (9/9 in stand-in mode). Rehearse once with the real key before presenting. |
| W6 | Done. A notice on Upload must be acknowledged before the first evaluation. History has "Clear all my data", which removes every `resume-maxxer.*` key. Both are in the e2e walkthrough. |
| W1, W7, W8 | W1: expert review (Nov 28) and second pass (Nov 29) done, findings 1 to 15 fixed except one Low; hallway test with three people passed (Dec 7), so W1 is done. W7: done on Nov 29 (see below). W8: done on Dec 1, extended Dec 7 (see the Web experience table). |
| E2 | Done on Nov 28 with the real API: `evaluation/e2/` (77 calls, about $0.79). Clarity 0.63 to 0.78, alignment 72.5 to 74.9, rule-based factual accuracy 1.00. **A first read finds about a quarter of rewritten bullets add unstated purpose or outcome clauses the rule-based guard can't see**; see `evaluation/e2/README.md`. The stand-in run stays in `evaluation/standin/` as a pipeline test. |
| B8 | Done on Dec 7 (Dominic): `E2E_EXPECT_KEY=1 npm run e2e` passed 63/63 against the real API (every page, bad file, short job description, the 30 limit, primary resume, saved prompts, Create), and `npm run demo:check` passed 9/9 with the real key. Earlier, on Nov 28, one resume (`demo/jordan_lee_resume.txt` plus an Awards section) went through the React app with the real key: upload, streamed progress, a 67/100 grade with keywords and summary, eight-point writing advice, six rewritten bullets, the Awards section kept, and PDF and text downloads. 5 calls, about $0.08. Two of the six rewrites added unstated clauses ("to keep information accurate and accessible") with no fact flag, as in E2. |
| E3, E9 | **Dropped Dec 12.** With one team member left there is no second rater, so the clarity and alignment ratings are out of scope; the report lists it as a limitation. The review page no longer has their tabs. |
| E4 | `python -m evaluation.rating_sheets make` writes blind sheets for three raters; `agree` reports Spearman and Cohen's kappa between raters and against each metric. Rubrics are in `docs/RATING_RUBRICS.md`. **Dec 11:** the sheets are made from E2b (`--results evaluation/e2b/results_e2b.csv`; the README now names the run's provider instead of the shell's). The review page (`python -m evaluation.review_page make`) covers E4 through the L2 claims read: its import reports the reviewer's supported rate next to the guard's on the same 112 bullets. Claude Code's E4 first read of the 111 E2b bullets (`evaluation/reviews/e4_claude_first_read_e2b.csv`, not a human rating): all supported, 2 borderline, guard 1.000, so manual and automatic agree on this run. **Still needs a person:** Dominic confirms the read in the review page. |
| E5 | Done. `python -m evaluation.make_charts <csv>` writes a results table with Wilcoxon tests and one chart per metric. |
| E6 | Done. Every run writes a manifest: provider, model, git commit, prompt hashes, vectorizer hash, summary. `run_eval --out` makes a separate repeat run. **Dec 8 repeat run** (`evaluation/key_runs/2026-12-08/repeat/`): clarity 0.626 to 0.667 (+0.04, as in E2b), alignment 71.75 to 72.10 (+0.35), rule-based factual accuracy 1.00, 0 model errors. The E2b result holds. |
| E8 | **Dec 11:** report draft written in a shared doc ([Resume Maxxer Final Report](https://claude.ai/artifact/L7h2ZWQsS5JZ7xVtRN7HtL); private until shared): abstract, introduction, system design, AI techniques, data, evaluation method, results, discussion and limitations, team and process, future work, references. Drafted by Claude Code from the repo's docs and run outputs; needs a read by the team. **Still open:** slides, and a live demo rehearsal (the automated `npm run demo:check` passed 9/9 with the real key on Dec 7). |

## Schedule

| Week | Dates | Goal | Checkpoint |
| --- | --- | --- | --- |
| 1 | Nov 16 to 22 | Real inputs: API key working, data fetched, 20 synthetic cases | Sun Nov 22: first full evaluation run with the real LLM |
| 2 | Nov 23 to 29 | Quality: tune prompts, train matching, harden parsing and UI | Sun Nov 29: feature freeze (short week, Thanksgiving is Nov 26) |
| 3 | Nov 30 to Dec 6 | Proof: human ratings, final numbers, bug fixes only | Sun Dec 6: final evaluation results locked |
| 4 | Dec 7 to 13 | Report, slides, demo rehearsal | Demo and submission |

The week 1 checkpoint slipped: there has been no run with the real key yet. L1 and E2 are the first priority.

## Areas

| Area | Stories | Owner | Main files |
| --- | --- | --- | --- |
| LLM and truthfulness | L1 to L7 | Prakhar Sahu, Jason Zaelit | `llm.py`, `factcheck.py` |
| Job matching and training data | M1 to M7 | Prakhar Sahu, Jason Zaelit | `similarity.py`, `train.py`, `data/` |
| Draft parsing and DOCX template | T1 to T8 | _unassigned_ | `parser.py`, `docx_export.py` |
| Web experience | W1 to W8 | Dominic Vicente | `frontend/src/pages/`, `frontend/src/components/` |
| Evaluation and integration | E1 to E9 | Titus | `evaluation/`, `metrics.py`, CI, report |
| Backend API and React frontend | B1 to B10 | Dominic Vicente | `api.py`, `evaluate.py`, `frontend/src/api/`, `frontend/src/history/`, `frontend/src/prompts/` |

Everyone: branch from `main`, open a pull request, get one review from the person whose module you touch. Tests must pass without an API key.

---

## LLM and truthfulness

**Starting point.** `llm.py` has five prompts, all going through `_complete`: draft bullets, revise bullets, writing advice, structure a draft, and `score_alignment` (0-100 job fit, -1 when it can't grade). `factcheck.py` flags numbers and named terms that are in a bullet but not in the user's facts; the React Results page shows these flags next to each rewritten bullet. None of it has been tried on real model output.

| # | Week | Story | Done when |
| --- | --- | --- | --- |
| L1 | 1 | As a teammate, I can set one key and have every LLM feature work. | All five `llm.py` functions have been run against the real API (four through `POST /api/evaluate`, `draft_bullets` through `run_eval.py`), and any request errors fixed. The team has agreed how keys and cost are shared, and the README says so. |
| L2 | 1 | As a student, my rough notes come back as bullets that sound professional and say nothing I did not say. | Drafted bullets for the 20 synthetic cases have been read by hand. Every invented detail is logged in an issue with the prompt change that fixed it. |
| L3 | 2 | As a student, I am warned when a bullet claims something I did not tell the app. | `factcheck.py` is measured on a hand-labeled set of at least 40 bullets (half with a planted invented claim). Its catch rate and false alarm rate are reported. |
| L4 | 2 | As a student, invented claims made of ordinary words ("improved efficiency") are caught too. | An LLM-as-judge check is added alongside the rules, behind the same `unsupported_claims` interface, and measured on the L3 set. Its flags show up on the React Results page with no frontend change. |
| L5 | 2 | As a student, the advice I get points at specific lines and tells me what to change. | **Dropped Dec 12.** Advice for five drafts has been reviewed by two teammates. The prompt is revised until both rate it useful for at least four of five. |
| L6 | 3 | As the team, we know what a session costs. | Tokens and cost per evaluation are measured (one evaluation now makes at least three calls: alignment, advice, and one rewrite per entry). A cheaper model is tried through `RESUME_MAXXER_MODEL` and the quality difference noted. |
| L7 | 2 | As a student, my alignment grade is stable and fair. | `score_alignment` run three times on each of 10 cases varies by 5 points or less; the rubric prompt is tightened if not. It returns -1 for a non-resume, a non-posting, and gibberish. Keyword lists use the posting's wording. Results shared with E9. |

## Job matching and training data

**Starting point.** Job fit is now graded by the model (`llm.score_alignment`). TF-IDF in `similarity.py` stays as the secondary "wording overlap" score on the Results page, the relevance metric in `run_eval.py`, and the only job-fit signal when the model can't grade. `train.py` fits the vectorizer on `data/job_postings/`. There are no postings yet, so scoring runs untrained and the Weak/Fair/Strong bands are placeholders. The smaller role of TF-IDF means less corpus work and more comparison work.

| # | Week | Story | Done when |
| --- | --- | --- | --- |
| M1 | 1 | As the team, we have a job-posting corpus to train on. | At least 100 entry-level and internship postings (down from 300, since TF-IDF is now secondary) are in a shared folder as one `.txt` each, with the source and terms of use recorded in `data/README.md`. A fetch or cleaning script is in the repo. |
| M2 | 2 | As a student, boilerplate like "team player" does not inflate my score. | `python -m resume_maxxer.train` runs on the corpus. A short before/after comparison shows how wording-overlap scores changed on the 20 synthetic cases. |
| M3 | 2 | As a student, the wording-overlap label means something. | The band thresholds in `similarity.py` are set from data: score well-matched and mismatched resume/job pairs and choose cut-offs that separate them. The method is written up in two or three sentences. |
| M4 | 2 | As a student, "C++", "C#", and ".NET" count as skills. | The tokenizer keeps these tokens, with tests. The synonym table is extended from the most common abbreviations found in the corpus. |
| M5 | 2 | As a student, I still see missing keywords when the model can't grade. | When alignment is -1, `evaluate.py` fills the missing keywords from `similarity.missing_keywords` (ranked with the trained IDF weights, two-word terms included, generic words filtered), and the Results page labels them as a fallback. Coordinate the field with the backend owner. |
| M6 | 3 | As the team, we can say why the model grade replaced TF-IDF. | For the report: model alignment, TF-IDF overlap, and a human relevance rating compared on at least 20 resume/job pairs (shared with E9), with two or three example disagreements. |
| M7 | 2 | As a student, the job description minimum is set at the right length. | Ten real postings are cut to 25, 50, 100, and 200 characters and graded. The minimum (`llm.MIN_JOB_DESCRIPTION_CHARS`, now 100) is kept or changed based on where grades become unstable, and the reason written down. **Interim answer (Dec 6):** on 10 synthetic jobs (107 to 183 characters) with the real model, 7 of 10 could not be graded when cut to 50 characters and 10 of 10 when cut to 25; none failed at 100 or 200. The mean grade moved 5.4 points at 100 (5.0 over the 3 gradable cases at 50). Raised from 50 to 100. Limits: synthetic jobs, nothing tested between 50 and 100, and a cut at 100 keeps most of each text. Open until the same run is repeated on real postings after M1. |

## Draft parsing and DOCX template

**Starting point.** `parser.py` reads `.docx` (including tables), `.pdf`, and `.txt`, then splits the text into a `Resume`: with the LLM when a key is set, otherwise with rules based on section headings, bullet markers, and dates. `docx_export.py` writes a single-column template, served by `POST /api/docx` for the React app's download button. Uploads can now be up to 5 GB and are parsed in memory on the server. Real-world resumes have not been tried.

| # | Week | Story | Done when |
| --- | --- | --- | --- |
| T1 | 1 | As a student, I can upload the resume I already have and the app reads it correctly. | At least 10 real-layout resumes (templates from Word, Google Docs, Overleaf; fake content) are collected as test files. A table records what each parser gets right and wrong per file. |
| T2 | 2 | As a student with a two-column PDF, my text does not come out scrambled. | The worst failures from T1 are fixed in the rule-based parser, each with a test. Two-column PDFs are either handled or detected and reported through `evaluation.warnings`, which the Results page shows. |
| T3 | 2 | As a student, sections like Awards or Certifications are not silently dropped. | Unknown sections are kept (an "other sections" field on `Resume`, exported as written). Coordinate the model change with everyone, since all modules use `Resume` and the browser stores it as `revisedResume`. |
| T4 | 2 | As a student, my exported resume looks finished. | Spacing, fonts, and alignment are polished. The file from the React download button opens cleanly in Word, Google Docs, and LibreOffice. Two teammates sign off on the look. |
| T5 | 3 | As a student, I am told when my resume runs past one page. | A length estimate is added to the evaluation result and shown on the Results page before download. Checked against Word's real page count on five resumes. |
| T6 | 3 | As a student, my resume survives an applicant tracking system. | The exported DOCX is run through at least one free resume parser, and the fields it extracts are compared with the input. Results go in the report. |
| T7 | stretch | As a student, I can pick a second template or export a PDF. | Only if T1 to T6 are done. PDF and plain-text export were added on Nov 28 (`resume_maxxer/pdf_export.py`, Download PDF on the Results page); a second template is still open, and the PDF needs a Unicode font for non-Latin names. |
| T8 | 2 | As the team, a huge or strange upload can't take the server down. | A 1 GB PDF and a 1 GB `.txt` are tried against the API. Parsing stops early with a clear 422 message (for example, a page or character limit) instead of running out of memory. The limits are written in the README. |

## Web experience

**Owner: Dominic Vicente** (claimed Nov 28), who also owns the backend, so W2, W3 and W8 need no hand-off for their API changes. **Starting point.** The React app has every page of the "improve a draft" flow: Welcome, Upload (with preview), Incompatible, Loading, Results, History, and Prompts. The backend owner maintains the API calls and storage (`frontend/src/api/`, `history/`, `prompts/`); this area owns how the pages look and behave. The Streamlit app, and with it the Create questionnaire, was retired on Nov 28. `npm run e2e` checks every page in a browser, so extend it when you change a page.

| # | Week | Story | Done when | Status |
| --- | --- | --- | --- | --- |
| W1 | 2 | As a first-time user, I know what to do without reading the README. | One person outside the team uses the React app while we watch. Every point of confusion is filed, and the top three are fixed (copy, empty states, error wording). | Expert review (Nov 28) and second pass (Nov 29) done; 14 of 15 findings fixed. See [W1_USABILITY_REVIEW.md](W1_USABILITY_REVIEW.md). Hallway test with three people passed (Dec 7). Done. |
| W2 | 2 | As a student, I can accept or reject each suggested bullet. | Accept, revert to original, and edit per bullet on the Results page. Choices are saved with the submission in local history, and the .docx download uses them. Regenerate needs a per-bullet `llm.py` function (coordinate with the LLM owner) and an API route. | Done (Nov 28). Use rewrite, use original, edit, and regenerate (needs a key) per bullet; saved in history; used in the download. |
| W3 | 2 | As a student, I understand why a bullet was flagged or scored low. | The Results page shows which clarity checks each bullet fails and explains fact warnings in plain words. Needs `metrics.bullet_issues` added per bullet in `evaluate.py`. | Done (Nov 28). Each bullet shows which clarity checks it fails and how to fix them; fact warnings in plain words. |
| W4 | 2 | As a student, I don't lose what I typed on refresh. | The job description box and upload choices on the Upload page survive a reload. History and saved prompts already do. | Done (Nov 28). Job description and choices survive a reload; the file name is shown so you can pick it again. |
| W5 | 3 | As a presenter, the demo runs smoothly. | A scripted demo path with prepared resume files and saved job descriptions, loading states for every wait, and no raw error traces anywhere. | Done (Nov 29). Demo script, prepared .txt/.docx/.pdf resumes, example job descriptions, no raw errors anywhere, and `npm run demo:check` to rehearse (9/9 in stand-in mode). Rehearse once with the real key. |
| W6 | 3 | As a student, I know where my resume goes and what's kept. | A notice before the first evaluation says the text goes to the LLM provider and that history stays on this device. The History page has a "Clear all my data" button. | Done (Nov 28). Notice acknowledged before the first evaluation; Clear all my data removes every `resume-maxxer.*` key. Both in the e2e walkthrough. |
| W7 | 3 | As a student on a phone or using a keyboard, the app still works. | Every page is checked at phone width and with keyboard only. The preview window and confirm dialogs work with Escape and Tab. | Done (Nov 29). Skip link; focus moves to each new page's heading; the preview window traps Tab and returns focus; the download menu and bullet edits work by keyboard (Escape cancels); confirm dialogs are the browser's own. At 390 px the header fits and buttons are at least 40 px tall. Six new e2e checks (57 in all). |
| W8 | stretch | As a student, I can build a resume from scratch in the React app. | The Create questionnaire is rebuilt in React from the retired Streamlit version (`resume_maxxer/ui/create.py` in git history before Nov 28). Needs a `POST /api/draft` route around `llm.draft_bullets`. Until then the app only improves existing drafts. | Done (Dec 1, Dominic). Create page: a questionnaire (contact, education, experience, projects, skills, optional job), `POST /api/draft` (one model call per entry, facts kept as written without a key), a review where each bullet can be edited or removed with the fact and clarity checks, and Download PDF (Word and text behind the arrow). Answers and the draft survive a reload. Five e2e checks and three backend tests; checked once with the real key. **Dec 7:** words a drafted bullet adds beyond the student's answers are highlighted, with an "Added: …" note for phrases (design suggestion 1, `addedWords` in `review/bulletReview.js`, unit tests via `npm test`); each entry has Add a bullet and Redraft (one model call for that entry only); Check against a job hands the resume to Upload as a .txt to grade like any upload. Four more e2e checks, passing with and without the key. |

## Evaluation and integration

**Owner: Titus.** `evaluation/run_eval.py` runs each synthetic case before and after the LLM and reports alignment (model grade, -1 rows left out of the mean), relevance (TF-IDF), clarity, and factual accuracy. All 20 cases are in. `metrics.py` scores clarity with five rule checks. CI runs the Python tests on every pull request.

| # | Week | Story | Done when |
| --- | --- | --- | --- |
| E1 | 1 | As the team, we have the 20 synthetic resumes the proposal promised. | 20 cases in `evaluation/synthetic/`, each paired with a job description of at least 50 characters, varied by major, experience level, and how messy the facts are. No real people's data. **Done (Nov 27).** |
| E2 | 1 | As the team, we see our first real numbers. | A full evaluation run with the real LLM, including the alignment columns, shared with the team with the three worst cases called out. **Done (Nov 28)**; see `evaluation/e2/README.md`. |
| E3 | 2 | As a grader, I can trust the clarity score. | **Dropped Dec 12.** Three teammates rate a sample of at least 40 bullets with a written rubric. Agreement between raters, and between raters and `metrics.py`, is reported. Checks are adjusted if they disagree with people. |
| E4 | 2 | As a grader, I can trust the factual accuracy number. | Every "after" bullet in the 20 cases is hand-checked against its facts. The manual rate is reported next to the automatic one from `factcheck.py` (shared with L3). |
| E5 | 3 | As a grader, I can see the before/after result at a glance. | A results table and one chart per metric (alignment included), generated by a script from `results.csv`, with a note on whether each difference is larger than run-to-run variation. |
| E6 | 3 | As the team, the final numbers are reproducible. | The model, prompts (including the alignment rubric), and trained vectorizer used for the final run are recorded. The run is repeated once to confirm the numbers hold. |
| E7 | all | As the team, `main` always works. | Pull requests reviewed within a day, CI green, and merge conflicts on `models.py` and `evaluate.py` resolved by talking to both sides. |
| E8 | 4 | As the team, the report and slides are done on time. | Sections assigned by Dec 7, a draft by Dec 10, and a demo rehearsal before submission. |
| E9 | 3 | As a grader, I can trust the alignment score. | **Dropped Dec 12.** On at least 20 resume/job pairs, two teammates rate fit 0-100 with the same rubric the model uses. Agreement between raters and between raters and `score_alignment` is reported, with how often it returned -1 and why. Uses L7's stability numbers; shared with M6. |

---

## Backend API and React frontend

**Owner: Dominic Vicente.** A React (Vite) frontend in `frontend/` talks to a FastAPI server in `resume_maxxer/api.py`. The server reuses the existing modules through one pipeline (`resume_maxxer/evaluate.py`) and is stateless: submission history, the primary resume, and saved job descriptions are kept in each user's browser (localStorage), so there is no database and no one sees anyone else's history. The Anthropic key stays on the server in `.env`; the browser never sees it. Run with `uvicorn resume_maxxer.api:app --port 8000` and `npm run dev` in `frontend/`. This area also owns the API routes other areas need (W2, W3, W8, M5, T5).

| # | Week | Story | Done when | Status |
| --- | --- | --- | --- | --- |
| B1 | 2 | As a student, I go from a welcome page to an upload, a loading screen, and my results, and a bad file sends me back to upload with the reason. | Welcome, Upload, Incompatible, Loading and Results pages, with a demo mode that runs without the backend. | Done (Nov 26) |
| B2 | 2 | As a student, I can check the file I picked before sending it. | The Upload page previews .pdf (browser viewer), .txt and .docx (text extracted in the browser) in a panel that expands to a full window. Large files are previewed partly or not at all so the tab doesn't freeze. | Done (Nov 27) |
| B3 | 2 | As a student, I get one grade for how well my resume fits the job. | `llm.score_alignment` grades 0-100 on keyword coverage (40), evidence behind those keywords (40), and fit to the posting's expectations (20), and lists matched and missing keywords. It returns -1 when it cannot grade (no key, thin posting, ungradable input, LLM error). TF-IDF overlap is still shown as a secondary number. | Done (Nov 27) |
| B4 | 2 | As a student, I'm graded against a real posting, not a one-liner. | Job descriptions under 100 characters (50 until Dec 6, M7) are refused in the UI (live counter) and by the API (400) and the pipeline. | Done (Nov 27) |
| B5 | 2 | As a student, I can look back at my earlier evaluations, and no one else can. | The last 30 submissions are kept on my device; past 30 the oldest drafts are removed automatically. History page with view, delete, and "Scrap older drafts" (keep the newest N). | Done (Nov 27) |
| B6 | 2 | As a student, I can save my main resume once and check it against new jobs. | One submission can be the primary resume. It is never removed automatically, and the Upload page can evaluate it against a new posting without uploading again. | Done (Nov 27) |
| B7 | 2 | As a student, I can reuse or tweak a job description I pasted before. | Every job description used is saved on my device (30 max, same text stored once). A Prompts page lists them with search, Use (fills the upload form), Edit, Delete, and New. | Done (Nov 27) |
| B8 | 3 | As a presenter, the React app works end to end with the real key. | Every page walked through in a browser with the backend and a real key, including a bad file, a short job description, the 30 limit, the primary resume, and saved prompts. Every bug filed and the blocking ones fixed. Automated as `npm run e2e` (`frontend/e2e/walkthrough.mjs`), which CI also runs without a key. | Without a key: done (Nov 28), 57 checks, running in CI. With a real key: done on Dec 7, `E2E_EXPECT_KEY=1 npm run e2e` 63/63 and `npm run demo:check` 9/9. Done. |
| B9 | 2 | As the team, a broken frontend can't be merged. | CI also runs `npm ci` and `npm run build` in `frontend/` on every pull request. | Done (Nov 28) |
| B10 | 2 | As a student, I see real progress while I wait, and can download the format I need. | `/api/evaluate` streams progress (stream=true) and the Loading page shows a bar, the current step, elapsed time, and the expected wait. Download PDF is the main button, with Word and plain text behind an arrow. Regenerate asks the model to avoid the wording already shown. | Done (Nov 28) |

## Where the work crosses over

- **`Resume` in `models.py` is shared by everything,** and the browser now stores it with each submission (`revisedResume`). Announce any field change before making it (T3 is the one planned change), and keep old saved submissions loading.
- **`evaluate.py` feeds the React app.** Adding a field there (W3 clarity checks, M5 fallback keywords, T5 page length) is a change to the backend owner's module; renaming or removing one means updating the `Evaluation` typedef in `frontend/src/api/client.js` and the Results page.
- **Alignment is shared by three areas:** L7 tunes the rubric prompt and M6 compares it with TF-IDF (E9, the check against people, was dropped Dec 12).
- **LLM and evaluation** share the truthfulness numbers: L3 builds the labeled set, E4 uses it.
- **Matching and evaluation:** retraining changes every relevance score, so the vectorizer is frozen at the Nov 29 feature freeze.
- **Parsing and web experience:** parser problems reach the student through `evaluation.warnings` on the Results page. Agree on the wording when a draft can't be split into sections.
- **LLM, backend, and web experience:** W2 (regenerate one bullet) needs a per-bullet function in `llm.py` and an API route.

## Risks

| Risk | What we do about it |
| --- | --- |
| The LLM invents facts despite the prompt | The fact guard warns on the Results page, L3 and E4 measure it, and the user can revert to their own wording (W2). |
| API cost or no shared key | Jason's key works (L1, about $0.95 spent by Nov 28; a full evaluation run is about $0.80). Agree how cost is shared. The app and all tests run without a key; alignment then shows -1, so no one is blocked. |
| The alignment grade varies between runs or disagrees with people | L7 measures stability (E9's human check was dropped). If it's unreliable, report it and lean on TF-IDF and the human ratings. |
| Not enough job postings, or terms forbid using them | Untrained scoring still works, and TF-IDF is now secondary. Report it as a limitation rather than scraping against terms. |
| A very large upload exhausts server memory | T8 adds parse limits. For the demo, run the server on a machine with spare RAM. |
| A student clears their browser and loses history | History on the device is a deliberate privacy choice. W6 says so on screen. |
| Retiring Streamlit dropped resume creation, which the tagline promises | Resolved Dec 1: W8 rebuilt creation in React (the Create page). |
| The before/after difference is small | Report it honestly. The E4 read of every rewrite says more than the automatic scores. |
| Short week 2 | Feature freeze on Nov 29 holds even if a story slips. Unfinished stories move to stretch. |

## Contributions outside the owner's area

Work a teammate did in an area they don't own, so credit is clear in the report.

**Dominic Vicente**

- **Whole project (before areas were split):** wrote the project skeleton and the first version of every module: the LLM prompts, parser, TF-IDF matching, clarity metric, fact guard, DOCX export, the Streamlit app, the evaluation script, and this work plan.
- **LLM and truthfulness:** added `llm.score_alignment` (the model-graded alignment score, -1 when unscorable) and its rubric prompt. Made `llm.is_configured` ignore the `.env.example` placeholder key, so copying the file without editing it doesn't break the app.
- **Job matching:** set the 50-character minimum for job descriptions (`llm.MIN_JOB_DESCRIPTION_CHARS`). Kept the TF-IDF score as a secondary "wording overlap" number next to the model grade.
- **Evaluation and integration:** added `alignment_before` and `alignment_after` columns to `evaluation/run_eval.py` (-1 rows left out of the mean), and made the run fail on a job description under 50 characters. Added `tests/test_backend.py` (alignment grading, pipeline, API).
- **Retired the Streamlit app** on Nov 28, with the README and work plan updates.
- **Work plan:** re-scoped the unclaimed areas on Nov 27 to fit the React app, model-graded alignment, and on-device history.

**Jason Zaelit** (branch `jason/all-areas`, Nov 28; see the table under "What changed on Nov 28")

- **LLM and truthfulness:** stand-in provider and its replies; usage tracking; the model judge; the smoke test; the labeled fact-check set and its measurement.
- **Job matching:** C++/C#/.NET tokens, fallback keywords, band calibration, the length-check script.
- **Draft parsing and DOCX:** kept sections (`other_sections`), two-column PDFs, parse limits, page count, the parser scoring script.
- **Web experience:** privacy notice, Clear all my data, stand-in banner, fallback-keyword note, demo script.
- **Evaluation and integration:** provider column and run manifest in `run_eval.py`, charts and tests, rating sheets and agreement, the stand-in E2 run.
