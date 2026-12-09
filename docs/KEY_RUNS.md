# Runs that need an API key

One page for whoever has a working key (copy `.env.example` to `.env`, put the key in, leave `RESUME_MAXXER_LLM` blank, and activate the venv from the README). Run from the repo root. Send the output files back to the story's owner; never paste or commit the key.

**Daily cap:** the app and these scripts stop calling the API after 150 calls or 1,000,000 tokens a day (`RESUME_MAXXER_MAX_CALLS_PER_DAY`, `RESUME_MAXXER_MAX_TOKENS_PER_DAY` in `.env`; 0 means no limit). All of `key_runs` is about 250 calls, so raise the call cap for that day, then set it back. Today's count is in `.api_usage/` and at `/api/status`.

**Ran Dec 8, 2026** with `key_runs --cheaper-model claude-haiku-5-5` (all steps ok; outputs and logs in `evaluation/key_runs/2026-12-08/`; results in `docs/WORK_PLAN.md` under L4 to L7 and E6). Live e2e 64/64 and demo check 9/9 the same day.

**One command for steps 1 to 6:** `python -m evaluation.key_runs --cheaper-model claude-haiku-5-5` runs them in order, keeps every log and output file in `evaluation/key_runs/<date>/`, and stops after step 1 if the smoke test fails. Add `--dry-run` to see the plan, or `--only L1,L7` for some steps. The table below is the same thing by hand.

| Order | Story | Command | Cost (about) | Output to send back |
| --- | --- | --- | --- | --- |
| 1 | L1 | `python -m resume_maxxer.smoke` | $0.08 | Pass/fail line. It must pass 6/6 before spending more. |
| 2 | L4 | `python -m evaluation.measure_factcheck --judge` | $0.06 | The printed report |
| 3 | L2, E6 repeat | `python -m evaluation.run_eval --out evaluation/e2c/results_e2c.csv` (make the folder first) | $0.80 | The three files it writes |
| 3b | L2, L4 | `python -m evaluation.claim_review make --resumes evaluation/e2c/results_e2c_resumes.json --judge` | about $0.40 | `evaluation/ratings/claims/` (a teammate then fills `claims_sheet.csv` and runs `claim_review check`) |
| 4 | L7 | `python -m evaluation.alignment_checks stability` | about $0.35 | The printed report (the whole JSON) |
| 5 | L5 | `python -m evaluation.advice_review make --results evaluation/e2c/results_e2c.csv` | about $0.10 | `evaluation/ratings/advice/advice_pack.json` and the two `advice_rater_*.csv` sheets |
| 6 | L6 | `RESUME_MAXXER_MODEL=<cheaper model> python -m evaluation.run_eval --out evaluation/e2d/results_e2d.csv`, then `python -m evaluation.compare_runs evaluation/e2c/results_e2c.csv evaluation/e2d/results_e2d.csv` | depends on the model | The comparison output and the files in `evaluation/e2d/` |
| 7 | B8 | From `frontend/`: `E2E_EXPECT_KEY=1 npm run e2e`, then `npm run demo:check` | $0.08 | Done Dec 7: 63/63 and 9/9 |

Notes:
- Step 3 already ran once (Dec 6, `evaluation/e2b/`); this is the repeat E6 asks for. The free hand-read sheet for E2b exists without a key: `python -m evaluation.claim_review make`.
- The final locked run (E5, E6) comes after the last prompt change, and a repeat of it shows the numbers hold.
- Costs are the plan's estimates, not measured for steps 4 to 6. Set `RESUME_MAXXER_PRICE_INPUT` and `RESUME_MAXXER_PRICE_OUTPUT` (dollars per million tokens) to see the real total printed.
- Step 6 changes only the model. Use the prompts as they are on the branch, so the two runs differ in one thing.
- Rating sheets for E3, E4 and E9 are made from a saved run, so they cost nothing: `python -m evaluation.rating_sheets make --results evaluation/e2b/results_e2b.csv`.
