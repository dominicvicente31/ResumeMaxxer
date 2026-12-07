"""L5: is the writing advice specific, and do two teammates find it useful?

Run from the repo root:
  python -m evaluation.advice_review make [--results evaluation/e2/results_e2.csv] [--cases 5]
  python -m evaluation.advice_review check

`make` needs an API key (the advice is a model reply, and stand-in replies for
it exist only for the demo resume). It picks 5 of the 20 synthetic cases with a
fixed seed, asks `llm.advise` for advice on each draft resume (the "before"
text, as the app does), and writes to evaluation/ratings/advice/:
- advice_pack.json: the advice, the provider and model, and an automatic
  check of how many quoted lines really appear in the resume.
- advice_rater_a.csv and advice_rater_b.csv: one sheet per rater with the
  resume, the job, the advice, and two empty answer columns.

Each rater reads the draft and the advice and answers, alone:
  useful_yes_no: would you act on this advice for this draft?
  note: optional, what was missing or wrong.
`check` reads the filled sheets and reports, per rater, how many of the cases
were rated useful. The story's bar (L5) is met when both raters give "yes" to at
least 4 of 5. If it is not met, revise the `advise` prompt in
resume_maxxer/llm.py, run `make` again, and log what changed in
docs/L5_ADVICE_LOG.md.

The automatic check (`quoted_lines`) is a floor, not a verdict: advice that
quotes lines which are not in the resume is not pointing at specific lines.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from pathlib import Path

from evaluation.rating_sheets import SEED, _cases
from resume_maxxer import llm

ADVICE_DIR = Path(__file__).parent / "ratings" / "advice"
RATERS = ("rater_a", "rater_b")
PASS_YES = 4  # of 5 cases, for both raters

_QUOTE_RE = re.compile(r'"([^"\n]{8,}?)"|“([^”\n]{8,}?)”|`([^`\n]{8,}?)`')


def _normalize(text: str) -> str:
    text = text.lower().replace("’", "'")
    text = re.sub(r"^[\s.…]+|[\s.…,;:]+$", "", text)  # leading/trailing ellipsis and punctuation
    return re.sub(r"\s+", " ", text)


def quoted_lines(advice: str, resume_text: str) -> dict:
    """How many lines the advice quotes, and how many of them are in the resume.

    A quote is text in straight or curly double quotes or backticks of at least
    8 characters. It counts as found when it appears in the resume text after
    lower-casing and collapsing whitespace.
    """
    resume = _normalize(resume_text)
    quotes = [next(g for g in match.groups() if g) for match in _QUOTE_RE.finditer(advice)]
    found = [q for q in quotes if _normalize(q) and _normalize(q) in resume]
    return {
        "quoted": len(quotes),
        "found_in_resume": len(found),
        "share_found": (len(found) / len(quotes)) if quotes else 0.0,
    }


def pick_cases(case_names: list[str], count: int) -> list[str]:
    """`count` cases, chosen with the same fixed seed as the other rating sheets."""
    return sorted(random.Random(SEED).sample(case_names, min(count, len(case_names))))


def _write(path: Path, header: list[str], rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


def make(results_csv: Path | None, count: int, advice_dir: Path = ADVICE_DIR) -> dict:
    """Get real-model advice for a few drafts and write the advice pack and one blank sheet per rater."""
    provider = llm.provider()
    if provider != "anthropic":
        raise SystemExit(
            "Advice review needs the real model (ANTHROPIC_API_KEY set, RESUME_MAXXER_LLM blank). "
            f"Provider is '{provider}', so there is no real advice to review."
        )
    cases = {case: (job, before) for case, job, before, _ in _cases(results_csv)}
    chosen = pick_cases(sorted(cases), count)
    pack = {"provider": provider, "model": llm._model(), "cases": {}}
    rows = []
    with llm.track_usage() as usage:
        for case in chosen:
            job, before = cases[case]
            resume_text = before.to_text()
            advice = llm.advise(resume_text, job)
            pack["cases"][case] = {"advice": advice, **quoted_lines(advice, resume_text)}
            rows.append([case, job, resume_text, advice, "", ""])
    pack["usage"] = usage
    advice_dir.mkdir(parents=True, exist_ok=True)
    (advice_dir / "advice_pack.json").write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for rater in RATERS:
        _write(advice_dir / f"advice_{rater}.csv",
               ["case", "job_description", "resume", "advice", "useful_yes_no", "note"], rows)
    shares = [c["share_found"] for c in pack["cases"].values()]
    print(f"Wrote advice for {len(chosen)} case(s) to {advice_dir} ({usage['calls']} call(s)).")
    print(f"Quoted lines found in the resume: {sum(shares) / len(shares):.0%} on average.")
    return pack


def check(advice_dir: Path = ADVICE_DIR) -> dict:
    """Per-rater count of 'yes' and whether both raters meet the bar."""
    results = {}
    for rater in RATERS:
        path = advice_dir / f"advice_{rater}.csv"
        if not path.exists():
            continue
        with path.open(encoding="utf-8") as file:
            answers = [row["useful_yes_no"].strip().lower() for row in csv.DictReader(file)]
        if answers and all(answers):
            results[rater] = {"yes": sum(a.startswith("y") for a in answers), "of": len(answers)}
    report = {"raters_done": len(results), "by_rater": results}
    report["bar_met"] = len(results) == len(RATERS) and all(r["yes"] >= PASS_YES for r in results.values())
    if len(results) < len(RATERS):
        print(f"Waiting on {len(RATERS) - len(results)} rater(s): only fully filled sheets count.")
    print(json.dumps(report, indent=2))
    return report


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description="Advice review for L5.")
    args.add_argument("command", choices=["make", "check"])
    args.add_argument("--results", type=Path, default=Path(__file__).parent / "e2" / "results_e2.csv")
    args.add_argument("--cases", type=int, default=5)
    options = args.parse_args(argv)
    make(options.results, options.cases) if options.command == "make" else check()


if __name__ == "__main__":
    main()
