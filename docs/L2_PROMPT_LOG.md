# L2: rewrites that add claims the student did not make

Owner: Prakhar Sahu (LLM and truthfulness). Written Dec 6, 2026.

**Status: measured once with the real model on Dec 6 (E2b: one run, `claude-opus-5-5`, 77 calls).** The five logged invented details are gone, and a first read finds no clear invented claim in the 111 new bullets (3 borderline). That read was done by Claude Code, not a person, and it is one run, so a teammate still has to confirm it. The cost is that rewrites now change much less (see the trade-off below). The prompt change is in `resume_maxxer/llm.py` (`BULLET_RULES`).

## What was wrong

The E2 run (Nov 28, `claude-opus-5-5`) rewrote 113 bullets. A first read, done by Claude Code and not by a person, found roughly a quarter added a purpose, outcome, audience or stronger verb that the student's facts did not state. The rule-based guard in `factcheck.py` only sees numbers and named terms, so it scored factual accuracy 1.000 anyway.

## Invented details logged so far

These are the five examples in `evaluation/e2/README.md`. Add a row for each new one found when the 113 bullets and the 20-case drafts are read by a person.

| Case | Student's fact | What the rewrite added | Kind |
| --- | --- | --- | --- |
| example_15 | explained rules clearly | "...making sure each activity's structure and expectations were understood before play began" | Added outcome |
| example_20 | trained two new employees | "...on store procedures and daily responsibilities" | Added scope, likely from the posting |
| example_11 | summarized missing responses for the research lead | "...to support reporting needs" | Added purpose, from the posting |
| example_08 | asked staff about recurring problems | "Interviewed staff..." | Verb claims more than the fact |
| example_17 | presented two recommendations | "Presented two data-informed recommendations to improve the email campaign" | Added basis and purpose |

The L1 smoke test showed the same thing: "organized circulation records" became "...maintaining orderly data for day-to-day reference".

## Likely cause

The old last rule said: "When a target job is given, lead with what is most relevant to it and use its wording only where the input supports it." That rule invites the model to borrow the posting's goals ("support reporting", "improve the campaign") and to read "supports" loosely. Nothing told it that a purpose clause counts as a new fact.

## Prompt change (`BULLET_RULES`, used by `draft_bullets` and `revise_bullets`)

- **Removed** the "use its wording" rule.
- **Added** a rule that bans adding a purpose, reason, result, audience or scope the input does not state, with the trailing-clause patterns named ("to support ...", "to improve ...", "ensuring ...", "making sure ...", "resulting in ..."), and bans verbs that claim more ("asked" to "interviewed", "helped" to "led").
- **Added** a rule that the target job only decides order and which of the input's own words to prefer, and is never a source of facts.
- **Added** a fallback: if a bullet cannot be clearer without adding something, keep it close to the input.

`SYSTEM_PROMPT` is unchanged on purpose: it is part of every stand-in request key, so changing it would orphan all 82 recorded stand-in replies, not only the bullet ones.

## Side effect handled

Stand-in replies are keyed by a hash of the prompt, so the new `BULLET_RULES` changed the key of all 39 recorded bullet replies (37 drafts for the 20 cases, 2 for the demo resume). They were re-keyed in `evaluation/standin/replies.json` and the two files under `evaluation/standin/authoring/`. The reply text is unchanged. Re-running `python -m evaluation.run_eval` in stand-in mode gives the same metrics as the saved `results_standin.csv`. These replies were written by Claude Code under the old prompt, so they say nothing about the new prompt; they only keep the stand-in pipeline and the demo rehearsal working.

## Result of the Dec 6 re-run (E2b)

Run by Prakhar on `develop`/`main` (commit 8b5c802) with the new `BULLET_RULES`: `python -m evaluation.run_eval --out evaluation/e2b/results_e2b.csv`. Files: `evaluation/e2b/`. 77 calls, 72,691 input and 28,977 output tokens (about $0.87, scaled from E2's $0.79; the price variables were not set, so the run did not print a cost). No call failed.

| | E2 (Nov 28, old prompt) | E2b (Dec 6, new prompt) |
| --- | --- | --- |
| Bullets rewritten | 112 (the E2 README says 113; the saved file has 112) | 111 |
| Bullets that add a clear invented claim | about a quarter (first read, README) | 0 in a first read |
| Borderline bullets (see below) | not counted | 3 |
| Bullets within 80% similarity of an original fact | 17 (15%) | 87 (78%) |
| The five logged examples | present | all gone |

The five logged examples now read: "Explained rules clearly to children", "Trained two new employees", "Summarized missing responses for the research lead", "Asked staff about recurring problems", "Presented two recommendations".

**Borderline bullets** (small additions, probably acceptable, a rater should decide):

| Case | Fact | Bullet | Why borderline |
| --- | --- | --- | --- |
| example_01 | we used git for the code | "Used Git for version control of the team's code" | "version control" names what Git is for |
| example_11 | designed tables for books and borrowers | "Designed relational tables for books and borrowers in a library database" | "relational" is not stated; the SQL joins imply it |
| example_15 | explained rules clearly | "Explained rules clearly to children" | The audience is implied by the job, not stated |

**Model judge (L4)** on the labeled set of 40 bullets: caught 20 of 20 planted claims (all three kinds, including plain-word claims) with no false alarms. The planted claims were written for the test, so this says less than it seems. The judge has not been run on the 111 new bullets.

## The trade-off

The stricter prompt makes the model copy more and change less, and the scores moved with it:

| Metric | E2 change | E2b change |
| --- | --- | --- |
| Clarity | +0.152 (0.626 to 0.778) | +0.043 (0.626 to 0.669) |
| Alignment (model grade) | +2.4 | -1.35 (73.30 to 71.95) |

Per case in E2b, clarity went up in 13 of 20, was the same in 6 and went down in 1. Alignment went up in 5, stayed the same in 5 and went down in 10.

Do not read the alignment drop as proof that the rewrites got worse. The grader is noisy: the "before" resumes are identical in both runs, yet their mean grade moved from 72.45 to 73.30. In `example_14` the rewritten bullets are word for word the original facts, so the text graded is identical, and the grade still went from 66 to 64. That is run-to-run noise of a point or two per case, which the L7 stability check measures. The 10-point drops in `example_10` and `example_20` are larger than that and deserve a look.

For the report: the fix trades some polish for truthfulness. The project's promise is "nothing you didn't say", so keeping the strict prompt is the consistent choice, but say plainly that clarity gains are smaller (+0.04 instead of +0.15) and the alignment gain disappeared.

## A free check for added words (Dec 8)

`factcheck.added_claims` is the Create page's "added words" highlight ported to Python: it lists runs of two or more content words in a bullet that the student never wrote. It makes no model call. The Results page now shows the same note under a rewrite ("Added: "...". Keep it only if true."), so the plain-word additions E2 found are pointed out even without the judge.

On the 40-bullet labeled set (`python -m evaluation.measure_factcheck`, report key `layers`):

| Layer | Numbers | Named terms | Plain words | False alarms |
| --- | --- | --- | --- | --- |
| Rules | 5/5 | 6/6 | 0/9 | 0/20 |
| Added words | 1/5 | 3/6 | 8/9 | 0/20 |
| Both (free) | 5/5 | 6/6 | **8/9** | **0/20** |
| Judge (Dec 6, paid) | 5/5 | 6/6 | 9/9 | 0/20 |

The one miss is "Redesigned the signup flow, increasing volunteer signups": "volunteer" and "signups" are the student's own words, so only "increasing" is new and one word is below the threshold. Counting words can't see a claim built from words the student already used. With one content word as the threshold it catches 9 of 9 but false-alarms on 5 of 20 faithful bullets (synonyms like "Tutored" for "helped"), so the threshold stays at two.

On real rewrites it flags 39 of 112 bullets in E2 (35%, before the prompt fix; it finds the logged examples) and 1 of 111 in E2b ("Used Git for version control of the team's code", which most readers would call fine). That fits the first read of E2b. It is not a substitute for the hand read below: it is a rule written by us and checked on our own labeled set.

**Hand-read sheet:** `python -m evaluation.claim_review make` writes `evaluation/ratings/claims/claims_sheet.csv`: all 111 E2b bullets with their facts, a blank `verdict` column (ok, borderline, invented), and no automatic flags shown. `claim_review check` then reports the invented rate and how many invented bullets each check caught. `make --judge` (about $0.40) adds the model judge to the key, which is item 3 below and the L4 measurement on real rewrites.

## Repeat run (Dec 8, E6)

Same prompts, run again: `evaluation/key_runs/2026-12-08/repeat/` (77 calls, 0 errors). 112 rewritten bullets; 91 (81%) are within 80% similarity of one of their facts (E2b: 78%). Clarity 0.626 to 0.667, as in E2b. Automatic checks on the 112: the model judge flagged none, the rules none, and added words one ("Used Git for version control of the project code"). Claude Code's read finds no invented claim and 2 borderline rows (the same two kinds as E2b: "version control", "relational tables"). The near-zero rate holds over two runs.

## What is left for L2 to be done

1. The reviewer reads the 112 repeat-run bullets against their facts in the review page (`python -m evaluation.review_page make`, then `import`). The story asks for a hand read; the 3 borderline rows from the first read are among them.
2. Repeat the run once more (E6) after the last prompt change, to check the near-zero rate holds. One run is a sample, not a guarantee.
3. About $0.40 in calls: `python -m evaluation.claim_review make --judge` puts the model judge next to the free checks, for comparison with the hand read (also L4). `python -m evaluation.key_runs` does this with the E6 repeat.
4. Decide with the team whether to keep the strict prompt given the smaller clarity gain.
5. GitHub issues for the invented details, if the team wants them: the five in the table above are the ones that existed before the fix.
