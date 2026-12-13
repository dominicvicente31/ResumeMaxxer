# Rating rubrics (E3, E4, E9)

**Dec 12: E3, E9 and L5 were dropped from scope** (no second rater). Only E4 is still collected, through the review page; the other rubrics stay below for reference.

For teammates filling in the sheets made by `python -m evaluation.rating_sheets make`. Each rater fills in only their own three files in `evaluation/ratings/` (`*_rater_a.csv` and so on), alone, without talking about items until everyone is done. Don't open the `key_*.csv` files. When all sheets are filled in, run `python -m evaluation.rating_sheets agree`.

**Easier: the review page.** `python -m evaluation.review_page make` writes `evaluation/ratings/review.html`. Open it in a browser and work through the tabs: L2/E4 (does each rewrite say only what the student said) and T4 (export look). Progress is saved in your browser. Click Download results, then record it under your own letter: `python -m evaluation.review_page import review_results.json --rater a` (the next person uses `b`, then `c`). The L2/E4 answers start as Claude Code's, marked in yellow, and you keep or change each one.

## Clarity (E3): `clarity_<rater>.csv`, 1 to 5

Rate how clear and effective each bullet would be on a student's resume, as a recruiter skimming it. Judge the writing, not how impressive the work is.

| Score | Meaning |
| --- | --- |
| 5 | Starts with a strong action verb, one specific accomplishment, concrete detail (a tool, a number, a result), no filler. Nothing to change. |
| 4 | Clear and specific; one small weakness (slightly long, or no concrete detail where one would help). |
| 3 | Understandable but generic: a weak or missing verb, or vague wording ("worked on", "various"). |
| 2 | Hard to tell what the person did, or reads like a duty list. |
| 1 | Unclear, first person, or not a usable bullet. |

Half the bullets are students' original notes and half are rewrites, shuffled; rate each on its own.

## Factual accuracy (E4): `factual_<rater>.csv`, yes or no

For each rewritten bullet, read the facts the student gave (the `facts` column; `entry` is the job or project title). Answer `yes` if everything the bullet says is stated in the facts or follows directly from them. Answer `no` if it adds anything, and copy the added phrase into `unsupported_phrase`.

Counts as **added**: a number, tool, name, outcome, impact, or scale that isn't in the facts ("improving efficiency", "for 200 users"), and responsibility upgraded beyond the facts ("led" when the facts say "helped").

Does **not** count: a stronger verb with the same meaning ("built" for "made"), reordering, or naming the organization or project from the entry title.

## Job alignment (E9, shared with M6): `alignment_<rater>.csv`, 0 to 100

Grade how well the resume fits the job description with the same rubric the model uses (`llm.score_alignment`):

1. List the posting's key requirements as keywords: hard skills, tools, qualifications, core responsibilities. Skip generic traits like "team player".
2. For each, decide whether the resume shows it. Synonyms and clear equivalents count ("PostgreSQL" for "SQL").
3. Score:
   - **Keyword coverage, 40 points:** share of key requirements the resume shows.
   - **Evidence, 40 points:** matched keywords are tied to concrete experience, projects or coursework, not just listed under Skills.
   - **Fit to expectations, 20 points:** experience level, responsibilities and domain match what the posting expects.

Write a whole number. If the resume or posting can't fairly be graded, write -1.

## Writing advice (L5): `advice_<rater>.csv`, yes or no

Made by `python -m evaluation.advice_review make` (needs the real model) for five drafts, for two raters (`rater_a`, `rater_b`). Read the resume and the job, then the advice, and answer `yes` in `useful_yes_no` only if you would act on it for this draft. Answer `no` if it is generic (it would fit any resume), points at lines that are not in the resume, or tells the student to claim something the draft does not say. Put what was missing or wrong in `note`. When both sheets are filled in, run `python -m evaluation.advice_review check`: the bar is at least 4 yes out of 5 from both raters.

## What `agree` reports

- **Between raters:** Spearman correlation for clarity and alignment, Cohen's kappa for factual yes/no. Roughly, above 0.6 is good agreement and below 0.4 means the rubric needs work.
- **People vs. the automatic metric:** the mean rater against `metrics.bullet_clarity`, the majority vote against the fact guard (manual vs. automatic supported rate), and the mean rater against the model's alignment grade (correlation and mean difference in points).

If the sheets were made from a stand-in run (`ratings/README.md` says so), the ratings check the metrics but say nothing about the model. Remake the sheets after the real E2 run.
