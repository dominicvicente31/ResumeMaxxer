# Demo script (W5)

About five minutes. One presenter drives. Everything below works with a real API key or, without one, in stand-in mode.

## Before the demo

1. Start the API and the frontend (see the README). For a stand-in demo, start the API with `RESUME_MAXXER_LLM=standin`. The banner then says "Stand-in mode"; say so out loud and don't present those numbers as model output.
2. **Rehearse automatically:** from `frontend/`, run `npm run demo:check`. It walks every step below in a fresh browser, saves a screenshot per step to `frontend/e2e/demo-shots/`, and fails if any page shows a raw error. With a real key it costs about $0.08.
3. Open http://localhost:5173 in a fresh private window, so history is empty and the privacy notice shows.
4. Have the demo resume on the desktop:
   - Stand-in mode: `demo/jordan_lee_resume.txt` (only the .txt matches the recorded replies).
   - Real key: `demo/jordan_lee_resume.docx` or `.pdf` shows off Word or PDF support. Rebuild them with `python demo/make_demo_files.py`.
5. With a real key, do one practice run first: the first evaluation takes 30 to 60 seconds.

No clipboard needed: the job description comes from **Saved jobs > Add example job descriptions**. The first example, "Data analyst intern (demo)", is the exact text the stand-in replies are keyed to:

```
Data analyst intern. Write SQL queries, build Tableau dashboards, clean spreadsheets, and present findings to business partners.
```

## The path

| Step | Do | Say |
| --- | --- | --- |
| 1 | Welcome page, then Get started. | Who it's for: students turning coursework and early jobs into a resume for a specific posting. |
| 2 | On Upload, point at the privacy notice, click Got it. | The resume goes to the Claude API for grading and rewrites; the server keeps nothing, and history stays on this device. |
| 3 | Saved jobs, Add example job descriptions, then Use on "Data analyst intern (demo)". | Every posting you evaluate against is saved here, so you can check one resume against several jobs. |
| 4 | Back on Upload, drop in the resume and show the preview. | Accepts .docx, .pdf and .txt, including two-column PDFs. Point at the character counter: grading needs a real posting, at least 100 characters. |
| 5 | Evaluate, and show the progress bar. | Each step is one model call: alignment, advice, splitting the resume, one rewrite per entry. |
| 6 | Results: the alignment grade and its summary. | 0 to 100 on keyword coverage, evidence and fit. The keyword chips show what is matched and what is missing. |
| 7 | Scroll to Review your bullets. Show one rewrite next to its original; use Edit to add a number that isn't in the original. Then Use rewrite to undo it. | The fact guard flags numbers and names the student never gave us. Be honest here: it doesn't catch claims made in plain words (see `evaluation/e2/README.md`), which is why every change is the student's choice. |
| 8 | Download PDF, and open it. | One clean, single-column template that applicant tracking systems can read. Word and plain text are behind the arrow. |
| 9 | History page. | The last 30 evaluations, kept only in this browser. Clear all my data removes everything. |
| 10 | Close on the evaluation results (charts in `evaluation/e2/charts/`). | Before vs. after on the 20 synthetic resumes. Only use real-key results here. |

## If something goes wrong

Every error in the app is a plain sentence with a next step. If you see anything else, that's a bug: note it and carry on.

- **The banner says the backend can't be reached:** the API isn't running on port 8000.
- **Alignment shows -1 in stand-in mode:** the job description or file differs from the recorded one. Use the example job description and the `.txt` resume.
- **A model call fails with a real key:** the Results page shows the reason as a warning; carry on with the original bullets.
- **A page shows "This page hit a problem":** click Reload. History is safe.
