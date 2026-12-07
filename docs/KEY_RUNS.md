# Runs that need an API key

One page for whoever has a working key (copy `.env.example` to `.env`, put the key in, leave `RESUME_MAXXER_LLM` blank, and activate the venv from the README). Run from the repo root. Send the output files back to the story's owner; never paste or commit the key.

| Order | Story | Command | Cost (about) | Output to send back |
| --- | --- | --- | --- | --- |
| 1 | L1 | `python -m resume_maxxer.smoke` | $0.08 | Pass/fail line. It must pass 6/6 before spending more. |
| 2 | L4 | `python -m evaluation.measure_factcheck --judge` | $0.06 | The printed report |
| 3 | L2, E2 repeat | `python -m evaluation.run_eval --out evaluation/e2b/results_e2b.csv` (make `evaluation/e2b/` first) | $0.80 | The three files it writes in `evaluation/e2b/` |
| 4 | L7 | `python -m evaluation.alignment_checks stability` | about $0.35 | The printed report (the whole JSON) |
| 5 | L5 | `python -m evaluation.advice_review make --results evaluation/e2b/results_e2b.csv` | about $0.10 | `evaluation/ratings/advice/advice_pack.json` and the two `advice_rater_*.csv` sheets |
| 6 | L6 | `RESUME_MAXXER_MODEL=<cheaper model> python -m evaluation.run_eval --out evaluation/e2c/results_e2c.csv`, then `python -m evaluation.compare_runs evaluation/e2b/results_e2b.csv evaluation/e2c/results_e2c.csv` | depends on the model | The comparison output and the files in `evaluation/e2c/` |
| 7 | B8 | From `frontend/`: `E2E_EXPECT_KEY=1 npm run e2e`, then `npm run demo:check` | $0.08 | Done Dec 7: 63/63 and 9/9 |

Notes:
- Run step 3 once for now. The final locked run (E5, E6) comes after the last prompt change, and a repeat of it shows the numbers hold.
- Costs are the plan's estimates, not measured for steps 4 to 6. Set `RESUME_MAXXER_PRICE_INPUT` and `RESUME_MAXXER_PRICE_OUTPUT` (dollars per million tokens) to see the real total printed.
- Step 6 changes only the model. Use the prompts as they are on the branch, so the two runs differ in one thing.
- Rating sheets for E3, E4 and E9 are made from a saved run, so they cost nothing: `python -m evaluation.rating_sheets make --results evaluation/e2b/results_e2b.csv`.
