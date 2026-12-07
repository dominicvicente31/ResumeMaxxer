"""L7 and M7: is the alignment grade stable, and is the job-description minimum right (50 until Dec 6, now 100)?

Run from the repo root (both need an API key; stand-in mode only tests the
plumbing, since recorded replies never vary):
  python -m evaluation.alignment_checks stability [--cases 10] [--runs 3]
  python -m evaluation.alignment_checks length [--postings data/job_postings]

stability (L7): grades the first N synthetic cases R times each and reports
each case's spread (max - min). Done when every spread is 5 points or less.
It also grades three inputs that should come back -1 (a non-resume, a
non-posting, and gibberish).

length (M7): cuts each job posting to 25, 50, 100 and 200 characters (and
keeps the full text), grades the same synthetic resume against each, and
reports how far each cut lands from the full-posting grade. Use real postings
(ten .txt files) when M1 has them; the synthetic cases' own job descriptions
are the fallback, and most are under 200 characters.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean

from evaluation.run_eval import SYNTHETIC_DIR, load_case
from resume_maxxer import llm

JUNK = {
    "not a resume": ("Chocolate chip cookies: cream the butter and sugar, add eggs, fold in chips, bake 12 minutes.",
                     None),
    "not a posting": (None, "The weather this weekend will be sunny with a light breeze and highs near seventy degrees."),
    "gibberish": ("asdf qwer zxcv " * 20, "lorem ipsum dolor sit amet " * 4),
}


def _grade(resume_text: str, job: str) -> int:
    return llm.score_alignment(resume_text, job)["score"]


def stability(cases: int, runs: int) -> dict:
    """Grade the same resume/job pairs several times and report how far the scores spread."""
    paths = sorted(SYNTHETIC_DIR.glob("*.json"))[:cases]
    report = {"provider": llm.provider(), "runs": runs, "cases": {}}
    for path in paths:
        job, resume = load_case(path)
        scores = [_grade(resume.to_text(), job) for _ in range(runs)]
        report["cases"][path.stem] = {"scores": scores, "spread": max(scores) - min(scores)}
    spreads = [case["spread"] for case in report["cases"].values()]
    report["max_spread"] = max(spreads) if spreads else None
    report["stable_within_5"] = all(s <= 5 for s in spreads)

    job, resume = load_case(paths[0])
    report["junk_inputs"] = {
        name: _grade(text if text is not None else resume.to_text(), posting if posting is not None else job)
        for name, (text, posting) in JUNK.items()
    }
    report["junk_all_minus_one"] = all(v == llm.UNSCORABLE for v in report["junk_inputs"].values())
    return report


CUTS = (25, 50, 100, 200)


def length(postings_dir: Path | None) -> dict:
    """Grade one resume against job descriptions cut to 25/50/100/200 characters."""
    postings = sorted(postings_dir.glob("*.txt"))[:10] if postings_dir and postings_dir.exists() else []
    if postings:
        jobs = [p.read_text(encoding="utf-8", errors="replace") for p in postings]
        source = str(postings_dir)
    else:
        jobs = [load_case(p)[0] for p in sorted(SYNTHETIC_DIR.glob("*.json"))[:10]]
        source = "synthetic cases (most under 200 characters; use real postings when M1 has them)"
    _, resume = load_case(sorted(SYNTHETIC_DIR.glob("*.json"))[0])
    rows = []
    for job in jobs:
        full = _grade(resume.to_text(), job)
        cut_scores = {}
        for cut in CUTS:
            cut_scores[cut] = (
                _grade(resume.to_text(), job[:cut]) if cut < len(job) else full
            )
        rows.append({"full_length": len(job), "full": full, "cuts": cut_scores})
    summary = {}
    for cut in CUTS:
        diffs = [abs(r["cuts"][cut] - r["full"]) for r in rows if r["full"] >= 0 and r["cuts"][cut] >= 0]
        unscorable = sum(r["cuts"][cut] == llm.UNSCORABLE for r in rows)
        summary[cut] = {"mean_abs_diff_from_full": mean(diffs) if diffs else None, "unscorable": unscorable}
    return {"provider": llm.provider(), "source": source, "minimum_now": llm.MIN_JOB_DESCRIPTION_CHARS,
            "by_cut": summary, "rows": rows}


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description="Alignment stability (L7) and job description length (M7).")
    args.add_argument("check", choices=["stability", "length"])
    args.add_argument("--cases", type=int, default=10)
    args.add_argument("--runs", type=int, default=3)
    args.add_argument("--postings", type=Path, default=Path(__file__).parent.parent / "data" / "job_postings")
    options = args.parse_args(argv)
    if llm.provider() == "none":
        print("This check needs an API key (or RESUME_MAXXER_LLM=standin to test the plumbing).")
        return
    report = stability(options.cases, options.runs) if options.check == "stability" else length(options.postings)
    if report["provider"] == "standin":
        report["note"] = "Stand-in replies never vary; this only shows the script runs."
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
