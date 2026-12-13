# Resume Maxxer

AI resume advice, formatting, and creation for students and recent graduates. CS 450 final project by Dominic Vicente, Prakhar Sahu, Jason Zaelit, Titus, and Adyant.

Upload a draft resume and a job posting to get a model-graded alignment score, writing advice, and rewritten bullets that stay true to what you did, then download it as PDF, Word or text in a Classic or Modern look. No resume yet? The Create page builds one from a short questionnaire.

The guiding promise is **"nothing you didn't say"**: every rewrite is checked against the student's own wording before it is shown.

![Results page: model-graded alignment, clarity, wording overlap and job keywords](docs/images/results.png)

## Contents

- [Run it locally](#run-it-locally)
- [AI techniques](#ai-techniques)
- [How it fits together](#how-it-fits-together)
- [Interpreting the results](#interpreting-the-results)
- [Evaluation](#evaluation)
- [External libraries and APIs](#external-libraries-and-apis)
- [Testing](#testing)
- [Version control and collaboration](#version-control-and-collaboration)
- [Documentation index](#documentation-index)

## Run it locally

Requires **Python 3.11+** and **Node 20+**. The app is a React frontend (`frontend/`) and a FastAPI backend (`resume_maxxer/api.py`).

```
# 1. Backend, from the repo root
python -m venv .venv
.venv\Scripts\activate                                # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                                # macOS/Linux: cp; then add your key (below)
uvicorn resume_maxxer.api:app --reload --port 8000    # http://localhost:8000

# 2. Frontend, in a second terminal
cd frontend
npm install
echo VITE_API_BASE_URL=http://localhost:8000 > .env
npm run dev                                           # open http://localhost:5173
```

Then open http://localhost:5173, choose **Upload**, add a resume (try `demo/jordan_lee_resume.txt`) and paste a job description of at least 100 characters (examples in `demo/job_descriptions.md`). `docs/DEMO_SCRIPT.md` walks through the whole app.

**Without an API key** the app still runs: alignment shows -1 ("Unable to score") and bullets are passed through unchanged. Without `VITE_API_BASE_URL` the frontend runs on built-in sample data. See [frontend/README.md](frontend/README.md).

### LLM setup

The app uses Claude through the Anthropic SDK. In `.env`, replace the placeholder `ANTHROPIC_API_KEY=sk-ant-REPLACE_ME` with your key (the placeholder counts as no key). Only the server reads it; the key never reaches the browser. `.env` is git-ignored; never commit a key. The model defaults to `claude-opus-5-5`; set `RESUME_MAXXER_MODEL` to use another. Use is capped at 150 model calls and 1,000,000 tokens a day by default (an evaluation is 3 to 5 calls); past that, model features say so instead of calling the API. Change the caps with `RESUME_MAXXER_MAX_CALLS_PER_DAY` and `RESUME_MAXXER_MAX_TOKENS_PER_DAY` (0 means no limit).

Resume text is sent to the Anthropic API when a key is set. Tell anyone whose resume you test with.

**Stand-in mode (no key).** `RESUME_MAXXER_LLM=standin` replaces API calls with replies written ahead of time in `evaluation/standin/replies.json`. The 20 evaluation cases and the demo resume have full sets of replies, so the app and `run_eval` run end to end. The app shows a banner and `run_eval` writes `provider=standin` on every row. **Stand-in results test the pipeline; they are not model results.** See `evaluation/standin/README.md`.

### Other commands

```
pytest                              # backend unit and API tests (no key or network needed)
cd frontend && npm test             # frontend unit tests (word-level diff for added words)
cd frontend && npm run e2e          # browser walkthrough of every page (servers running)
cd frontend && npm run demo:check   # rehearse docs/DEMO_SCRIPT.md (servers running)
python -m resume_maxxer.smoke       # first thing to run with a new key: calls every model function once
python -m evaluation.run_eval       # test plan: writes evaluation/results.csv and run_manifest.json
python -m evaluation.make_charts [results.csv]   # results table, Wilcoxon tests, one chart per metric
python -m resume_maxxer.fetch_postings           # job postings from USAJOBS (needs a free key), into data/;
                                                 #   --source muse for The Muse (see data/README.md)
python -m resume_maxxer.train                    # fit TF-IDF on data/job_postings/, saves models/
```

More evaluation tools (see each file's docstring): `measure_factcheck [--judge]`, `claim_review make|check` (L2 hand read), `ats_check` (read exports back), `key_runs` (every paid run in order), `calibrate_bands`, `rating_sheets make|agree`, `alignment_checks stability|length`, `advice_review`, `compare_runs`, `compare_tfidf`, `score_parser`, all run as `python -m evaluation.<name>`. Commands that need a key, with costs: [docs/KEY_RUNS.md](docs/KEY_RUNS.md).

## AI techniques

| Technique | What it does | Where |
| --- | --- | --- |
| **LLM bullet rewriting** with constrained prompts | Rewrites each bullet from the student's own facts; the prompt forbids adding purposes, outcomes, audiences or stronger verbs, and the job posting may only change order and emphasis | `resume_maxxer/llm.py` (`revise_bullets`, `draft_bullets`, `BULLET_RULES`) |
| **LLM-graded job alignment** with structured output | Grades fit to the posting 0-100 (keyword coverage, evidence, fit) and returns matched and missing keywords plus a summary as JSON; -1 when it can't grade | `llm.score_alignment` |
| **LLM writing advice** | Prioritized, quote-backed advice with questions for the student | `llm.advise` |
| **Rule-based fact guard** | Flags numbers, tools and names in a rewrite that aren't in the student's input | `resume_maxxer/factcheck.py` |
| **LLM-as-judge claim check** (optional) | A second model call that catches plain-word added claims the rule-based guard can't see; on with `RESUME_MAXXER_JUDGE=1` | `llm.judge_claims`, `factcheck.unsupported_claims(judge=True)` |
| **TF-IDF + cosine similarity** | "Wording overlap" between resume and posting, with tech-term tokens (C++, Node.js) and synonyms; can be trained on real postings | `resume_maxxer/similarity.py`, `resume_maxxer/train.py` |
| **Rule-based clarity metric** | Five checks per bullet: action verb, 6-30 words, no first person, no filler, quantified | `resume_maxxer/metrics.py` |
| **Word-level diff for added words** | Highlights words a drafted bullet adds beyond the student's answers (stems and stop words handled) | `frontend/src/review/bulletReview.js` (`addedWords`) |
| **Resume parsing** | Reads .docx, .pdf (including two-column layouts) and .txt, and splits them into sections and entries | `resume_maxxer/parser.py` |

## How it fits together

```mermaid
flowchart LR
  subgraph Browser["Browser (React, frontend/)"]
    U[Upload / Create] --> R[Results and review]
    R --> H[(History, primary resume,<br/>saved jobs: localStorage)]
  end
  subgraph Server["FastAPI server (resume_maxxer/api.py), stores nothing"]
    P[parser] --> E[evaluate.py pipeline]
    E --> X[export: PDF, DOCX, TXT]
  end
  subgraph Checks["Checks (no model)"]
    F[factcheck] --- M[metrics: clarity] --- S[similarity: TF-IDF]
  end
  U -- "POST /api/evaluate, /api/draft" --> P
  E <--> L[llm.py] <--> C[(Claude API<br/>or stand-in)]
  E --> Checks
  R -- "POST /api/export/pdf" --> X
```

**Request flow:** upload in the browser → `POST /api/evaluate` → `parser.extract_text` → `evaluate.evaluate`: `llm.score_alignment` and TF-IDF overlap → `llm.advise` → `parser.parse_resume` (the draft's bullets become `facts`) → `llm.revise_bullets` → `factcheck` flags and `metrics` clarity → the browser saves the result to its history → Results page (the student keeps, reverts, or edits each bullet) → `POST /api/export/pdf` (or `docx`, `txt`) builds the download. With `stream=true`, `/api/evaluate` sends progress events as each step finishes, which drive the Loading page's progress bar.

The Create page sends questionnaire answers to `POST /api/draft`, which turns each entry's facts into bullets with `llm.draft_bullets` and runs the same checks.

Each entry keeps the user's original wording in `facts` and the resume wording in `bullets`. Everything that checks truthfulness compares the two, so `facts` is never overwritten.

| Piece | File |
| --- | --- |
| Data model (`Resume`, `Entry`, ...) | `resume_maxxer/models.py` |
| LLM prompts and the one provider call | `resume_maxxer/llm.py` |
| Stand-in replies used when `RESUME_MAXXER_LLM=standin` | `resume_maxxer/standin.py`, `evaluation/standin/` |
| One call to every model function, for a new key | `resume_maxxer/smoke.py` |
| Fact guard | `resume_maxxer/factcheck.py` |
| Clarity score | `resume_maxxer/metrics.py` |
| TF-IDF wording overlap, and training it on postings | `resume_maxxer/similarity.py`, `resume_maxxer/train.py`, `resume_maxxer/fetch_postings.py` |
| Reading drafts and splitting them into sections | `resume_maxxer/parser.py` |
| DOCX export (python-docx); PDF and text export (fpdf2) | `resume_maxxer/docx_export.py`, `resume_maxxer/pdf_export.py` |
| One-call evaluation pipeline used by the API | `resume_maxxer/evaluate.py` |
| HTTP API | `resume_maxxer/api.py` |
| React frontend: pages, components, API client, browser storage | `frontend/src/` (`pages/`, `components/`, `api/client.js`, `history/`, `prompts/`, `review/`) |
| Test plan, metrics and charts | `evaluation/` |
| Backend tests; browser walkthrough | `tests/`; `frontend/e2e/` |

## Interpreting the results

| On the Results page | What it means | How to read it |
| --- | --- | --- |
| **Job alignment** (0-100) | The model's grade of how well the resume fits the posting: keyword coverage, evidence behind those keywords, and overall fit | Under 40 Weak, 40-69 Fair, 70+ Strong. **-1 / "Unable to score"** means it couldn't grade (no key, or a vague posting). Grades move 1-2 points run to run, so small differences aren't meaningful |
| **Job keywords** | Matched keywords (shown in your resume) and missing ones | Add a missing keyword only if it's true for you. When alignment is -1, keywords come from wording overlap instead and the page says so |
| **Clarity** (%) | Average share of five checks your kept bullets pass: action verb, 6-30 words, no I/me/my, no filler, a number | Shown against your original bullets ("Up from 57%"). Open "Passes 3 of 5 clarity checks" on a bullet to see what to fix |
| **Wording overlap** (%) | TF-IDF cosine similarity between resume and posting | A rough check of shared words. Under 2.1% Weak, 2.1-7% Fair, 7%+ Strong. Trust the alignment grade over this |
| **Writing advice** | Prioritized changes, each quoting the line it's about, with questions for you | Answer the questions with real details; the app never invents them |
| **Rewritten bullets** | Each original beside its rewrite | Keep the rewrite, use your original, or edit it. Your choices are saved and used in the download |
| **Fact flag** (yellow) | A number, tool or name in a bullet that isn't in what you wrote | Keep it only if it's true; otherwise use your original or edit |
| **Highlighted words** (Create page, green) | Words the model added beyond your answers | Same rule: keep them only if they're true |

![Create page review: each drafted bullet with its clarity checks. With the strict rewrite prompt the model kept the student's own words here, so nothing is highlighted or flagged.](docs/images/create-review.png)

## Evaluation

The test plan (`evaluation/run_eval.py`) scores 20 synthetic resume/job pairs (`evaluation/synthetic/`, no real people's data) before and after the rewrite. Every run writes a manifest with model, git commit and prompt hashes. Two full runs used the real Claude API (claude-opus-5-5, 77 calls each):

| Metric | E2, Nov 28 (first prompt) | E2b, Dec 6 (strict truthfulness prompt) |
| --- | --- | --- |
| Alignment, model grade 0-100 | 72.45 → 74.85 (+2.4, p = 0.005) | 73.30 → 71.95 (−1.35, p = 0.16) |
| Wording overlap, TF-IDF | 0.068 → 0.080 (+0.012, p = 0.14) | 0.068 → 0.067 (−0.001, p = 0.07) |
| Clarity, rule-based | 0.626 → 0.778 (+0.152, p < 0.001) | 0.626 → 0.669 (+0.043, p = 0.002) |
| Factual accuracy, rule-based guard | 1.000 | 1.000 |
| Bullets adding a clear unstated claim (first read) | about 1 in 4 | 0 of 111 (3 borderline) |
| Cost | about $0.79 | about $0.87 |

p-values are paired Wilcoxon signed-rank tests (`evaluation/make_charts.py`).

**What this shows.** The first prompt made bullets clearer, but about a quarter of rewrites added purposes or outcomes the student never stated, which the rule-based guard (only numbers and names) could not see. The stricter prompt removed those at the cost of a smaller clarity gain; we kept it because truthfulness is the core promise. On a labeled set of 40 bullets, the rule-based guard caught 100% of planted numbers and tools but 0% of plain-word claims, while the LLM judge caught 20 of 20. The "first read" counts were done by Claude Code and are queued for a teammate to confirm; confirming that read (E4) is the main open item. Human clarity and alignment ratings (E3, E9) were dropped, so those scores have no human check.

| Clarity per case, E2 | Clarity per case, E2b |
| --- | --- |
| ![E2 clarity before and after](evaluation/e2/charts/clarity.png) | ![E2b clarity before and after](evaluation/e2b/charts/clarity.png) |

Full results, charts and caveats: [evaluation/e2/README.md](evaluation/e2/README.md), [evaluation/e2b/README.md](evaluation/e2b/README.md), and the prompt change log [docs/L2_PROMPT_LOG.md](docs/L2_PROMPT_LOG.md).

## External libraries and APIs

| Library or API | Used for | Reference |
| --- | --- | --- |
| Anthropic Claude API (`anthropic` SDK) | Alignment grading, advice, bullet rewriting and drafting, claim judging | [docs.anthropic.com](https://docs.anthropic.com/), [anthropic-sdk-python](https://github.com/anthropics/anthropic-sdk-python) |
| FastAPI, Uvicorn, Pydantic, python-multipart | HTTP API, request validation, file uploads | [fastapi.tiangolo.com](https://fastapi.tiangolo.com/), [uvicorn.org](https://www.uvicorn.org/) |
| scikit-learn, joblib | TF-IDF vectorizer and cosine similarity; saving the trained vectorizer | [scikit-learn TfidfVectorizer](https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html), [joblib](https://joblib.readthedocs.io/) |
| SciPy | Wilcoxon signed-rank test and Spearman correlation in the evaluation | [scipy.stats](https://docs.scipy.org/doc/scipy/reference/stats.html) |
| matplotlib | Evaluation charts | [matplotlib.org](https://matplotlib.org/) |
| pypdf | Reading PDF resumes (layout mode for columns) | [pypdf.readthedocs.io](https://pypdf.readthedocs.io/) |
| python-docx | Reading .docx resumes and the Word export | [python-docx.readthedocs.io](https://python-docx.readthedocs.io/) |
| fpdf2 | PDF and plain-text export | [py-pdf.github.io/fpdf2](https://py-pdf.github.io/fpdf2/) |
| python-dotenv | Loading `ANTHROPIC_API_KEY` from `.env` | [pypi.org/project/python-dotenv](https://pypi.org/project/python-dotenv/) |
| pytest, httpx | Backend tests and API test client | [docs.pytest.org](https://docs.pytest.org/), [fastapi testing](https://fastapi.tiangolo.com/tutorial/testing/) |
| React, React Router, Vite | Frontend UI, routing, dev server and build | [react.dev](https://react.dev/), [reactrouter.com](https://reactrouter.com/), [vite.dev](https://vite.dev/) |
| mammoth | .docx preview in the browser before upload | [github.com/mwilliamson/mammoth.js](https://github.com/mwilliamson/mammoth.js) |
| Playwright | Browser walkthrough (`npm run e2e`) | [playwright.dev](https://playwright.dev/) |
| USAJOBS Search API | Public-domain job postings for training TF-IDF (terms in `data/README.md`) | [developer.usajobs.gov](https://developer.usajobs.gov/) |

Versions: `requirements.txt` (Python) and `frontend/package.json` (JavaScript, exact versions in `package-lock.json`).

## Testing

- `pytest`: 98 backend tests (parsing, export, fact guard, metrics, similarity, API routes, evaluation scripts). They run without an API key or network; the model is faked with the `fake_llm` fixture in `tests/test_core.py`.
- `npm test` in `frontend/`: unit tests for the added-words diff.
- `npm run e2e` in `frontend/`: a Playwright walkthrough of every page and edge case (bad files, short job descriptions, the 30-submission limit, keyboard use, phone width). It passes 66/66 without a key and 63/63 with the real key (Dec 7, 2026). `npm run demo:check` rehearses the demo script (9/9 with the real key).
- CI (`.github/workflows/tests.yml`) runs pytest, the frontend unit tests and build, and the browser walkthrough on every pull request and every push to `main`.

## Version control and collaboration

- **Branches:** `main` holds released work; `develop` collects finished stories; each story is built on a feature branch (for example `prakhar/l2-prompt-fix`) and merged by pull request after review. CI must pass before merging.
- **Commits** name the work-plan story they belong to (`L2: ...`, `M7: ...`, `W8: ...`), so history maps to the plan.
- **Who did what:** [docs/WORK_PLAN.md](docs/WORK_PLAN.md) lists every area's owner and story status; [docs/PROGRESS_AND_DECISIONS.md](docs/PROGRESS_AND_DECISIONS.md) records the timeline and the 17 decisions that shaped the project. AI-assisted work is labeled in commits and docs, and any reading of results by Claude Code is marked for teammate confirmation.

| Team member | Area |
| --- | --- |
| Dominic Vicente | Backend API and React frontend (B1-B10); Web experience (W1-W8) |
| Prakhar Sahu | LLM and truthfulness (L1-L7); Job matching and training data (M1-M7) |
| Jason Zaelit | LLM and truthfulness; Job matching (co-owner); cross-area work on `jason/all-areas` |
| Titus | Evaluation and integration (E1-E9) |
| Adyant | Draft parsing and DOCX template (T1, T4, T6, T7) |

## Documentation index

| Document | What's in it |
| --- | --- |
| [docs/PROGRESS_AND_DECISIONS.md](docs/PROGRESS_AND_DECISIONS.md) | Project timeline, decision log, evaluation summary, status |
| [docs/WORK_PLAN.md](docs/WORK_PLAN.md) | Areas, owners, stories, schedule, risks |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | Step-by-step demo |
| [docs/KEY_RUNS.md](docs/KEY_RUNS.md) | Commands that need an API key, with costs |
| [docs/L2_PROMPT_LOG.md](docs/L2_PROMPT_LOG.md) | The truthfulness problem, the prompt fix, and the free added-words check |
| [docs/T1_PARSER_RESULTS.md](docs/T1_PARSER_RESULTS.md) | Parser test set of 10 layouts, and what it found |
| [docs/T4_T7_EXPORT.md](docs/T4_T7_EXPORT.md) | Export looks, Unicode font, page count against Word, read-back check |
| [docs/RATING_RUBRICS.md](docs/RATING_RUBRICS.md) | Rubrics for human raters |
| [docs/W1_USABILITY_REVIEW.md](docs/W1_USABILITY_REVIEW.md) | Usability findings and hallway test |
| [frontend/README.md](frontend/README.md) | Frontend setup, pages, e2e |
| [data/README.md](data/README.md) | Where fetched data goes (not committed) and its terms |
| [evaluation/e2/README.md](evaluation/e2/README.md), [evaluation/e2b/README.md](evaluation/e2b/README.md) | Real-API evaluation runs |

Known gaps are marked `TODO` in the code and tracked as stories in the work plan. License: [LICENSE](LICENSE).
