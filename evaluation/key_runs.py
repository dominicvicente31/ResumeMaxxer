"""Every run that needs an API key, in order, with one command (docs/KEY_RUNS.md).

Run from the repo root with a working key in .env:
  python -m evaluation.key_runs [--cheaper-model claude-haiku-5-5] [--only L1,L4,...] [--dry-run]

Writes everything to evaluation/key_runs/<today>/ (one log per step) and stops
if the L1 smoke test fails, so a broken key or an empty balance costs nothing
more. Each step is a command that already exists; this only runs them in the
order KEY_RUNS.md gives and keeps their output together.

| Step | Story | What it runs | About |
| --- | --- | --- | --- |
| L1 | L1 | resume_maxxer.smoke | $0.08 |
| L4 | L4 | measure_factcheck --judge (labeled set) | $0.06 |
| E6 | L2, E6 | run_eval: a repeat run with the current prompts | $0.80 |
| L2 | L2, L4 | claim_review make --judge on that repeat run (sheet for the hand read) | $0.40 |
| L7 | L7 | alignment_checks stability | $0.35 |
| L5 | L5 | advice_review make on that repeat run (sheets for two raters) | $0.10 |
| L6 | L6 | run_eval again on --cheaper-model, then compare_runs | depends on the model |
| M7 | M7 | alignment_checks length on data/job_postings (skipped when empty) | $0.15 |

Set RESUME_MAXXER_PRICE_INPUT and RESUME_MAXXER_PRICE_OUTPUT first to get
dollar totals in the run manifests. What people still do afterwards: the L2
hand read (claims_sheet.csv), the L5 ratings, and reading the L6 comparison.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from resume_maxxer import llm

OUT_ROOT = Path(__file__).parent / "key_runs"
POSTINGS = Path(__file__).parent.parent / "data" / "job_postings"


def steps(out: Path, cheaper_model: str | None) -> list[tuple[str, list[str], dict]]:
    """(name, python -m arguments, extra environment) for each step, in order."""
    repeat = out / "repeat" / "results_repeat.csv"
    repeat_resumes = repeat.with_name("results_repeat_resumes.json")
    plan = [
        ("L1", ["resume_maxxer.smoke"], {}),
        ("L4", ["evaluation.measure_factcheck", "--judge"], {}),
        ("E6", ["evaluation.run_eval", "--out", str(repeat)], {}),
        ("L2", ["evaluation.claim_review", "make", "--resumes", str(repeat_resumes), "--judge"], {}),
        ("L7", ["evaluation.alignment_checks", "stability"], {}),
        ("L5", ["evaluation.advice_review", "make", "--results", str(repeat)], {}),
    ]
    if cheaper_model:
        cheaper = out / "cheaper" / "results_cheaper.csv"
        plan += [
            ("L6", ["evaluation.run_eval", "--out", str(cheaper)], {"RESUME_MAXXER_MODEL": cheaper_model}),
            ("L6-compare", ["evaluation.compare_runs", str(repeat), str(cheaper)], {}),
        ]
    if any(POSTINGS.glob("*.txt")):
        plan.append(("M7", ["evaluation.alignment_checks", "length", "--postings", str(POSTINGS)], {}))
    return plan


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description="Run every step that needs an API key, in order.")
    args.add_argument("--cheaper-model", help="model for the L6 comparison, e.g. claude-haiku-5-5 (skipped if unset)")
    args.add_argument("--only", help="comma-separated step names to run, e.g. L1,L7")
    args.add_argument("--out", type=Path, default=OUT_ROOT / date.today().isoformat())
    args.add_argument("--dry-run", action="store_true", help="print the plan without running anything")
    options = args.parse_args(argv)

    plan = steps(options.out, options.cheaper_model)
    if options.only:
        wanted = {name.strip() for name in options.only.split(",")}
        plan = [step for step in plan if step[0] in wanted or step[0].split("-")[0] in wanted]
    if options.dry_run:
        for name, module_args, env in plan:
            extra = " ".join(f"{k}={v}" for k, v in env.items())
            print(f"{name:11} {extra + ' ' if extra else ''}python -m {' '.join(module_args)}")
        return
    if llm.provider() != "anthropic":
        sys.exit("These runs need a real ANTHROPIC_API_KEY in .env (and RESUME_MAXXER_LLM unset).")

    options.out.mkdir(parents=True, exist_ok=True)
    for name, module_args, env in plan:
        if "--out" in module_args:  # run_eval doesn't create its output folder
            Path(module_args[module_args.index("--out") + 1]).parent.mkdir(parents=True, exist_ok=True)
        log = options.out / f"{name}.log"
        print(f"{name}: python -m {' '.join(module_args)}  ->  {log}")
        result = subprocess.run(
            [sys.executable, "-m", *module_args], env={**os.environ, **env},
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        log.write_text(result.stdout + ("\n--- stderr ---\n" + result.stderr if result.stderr else ""), encoding="utf-8")
        status = "ok" if result.returncode == 0 else f"exit {result.returncode}"
        print(f"    {status}")
        if name == "L1" and result.returncode != 0:
            sys.exit(f"The smoke test failed; stopping before anything else spends money. See {log}.")
    print(f"\nDone. Logs and files in {options.out}. Next: the L2 hand read and the L5 ratings (see docs/KEY_RUNS.md).")


if __name__ == "__main__":
    main()
