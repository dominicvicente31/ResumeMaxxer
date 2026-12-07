"""L6: what does a cheaper model cost, and what does it do to the scores?

Run from the repo root, after two evaluation runs made with the same prompts:
  python -m evaluation.compare_runs evaluation/e2/results_e2.csv evaluation/e2c/results_e2c.csv

Each run writes a manifest next to its CSV (model, tokens, estimated cost).
This prints the two side by side: model, calls, tokens, cost per evaluation,
and the mean of every metric, with the difference. It makes no model calls.

To make the second run, set RESUME_MAXXER_MODEL to the cheaper model and the
two price variables to that model's prices (dollars per million tokens, from
Anthropic's pricing page) so the cost column is filled in:
  RESUME_MAXXER_MODEL=<model> python -m evaluation.run_eval --out evaluation/e2c/results_e2c.csv

Read the difference with care: one run per model, 20 cases, and the same model
that rewrites the bullets also grades the alignment.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from statistics import mean

METRICS = ("alignment_after", "relevance_after", "clarity_after", "factual_accuracy")


def _manifest(results_csv: Path) -> dict:
    path = results_csv.with_name(results_csv.stem + "_manifest.json")
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _means(results_csv: Path) -> dict:
    with results_csv.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    means = {}
    for metric in METRICS:
        values = [float(r[metric]) for r in rows if r.get(metric) not in (None, "") and float(r[metric]) != -1]
        means[metric] = mean(values) if values else None
    return means


def summarize(results_csv: Path) -> dict:
    """Model, token use, cost and metric means for one run, from its CSV and manifest."""
    manifest = _manifest(results_csv)
    usage = manifest.get("usage", {})
    cost = usage.get("estimatedCostUsd")
    return {
        "file": str(results_csv),
        "provider": manifest.get("provider"),
        "model": manifest.get("model"),
        "calls": usage.get("calls"),
        "input_tokens": usage.get("inputTokens"),
        "output_tokens": usage.get("outputTokens"),
        "cost_usd": cost,
        "cost_per_case_usd": (cost / manifest["cases"]) if cost is not None and manifest.get("cases") else None,
        "llm_errors": manifest.get("llm_errors"),
        "means": _means(results_csv),
    }


def compare(first: Path, second: Path) -> dict:
    """Two runs side by side: metric differences (second minus first) and cost ratio."""
    a, b = summarize(first), summarize(second)
    differences = {
        metric: (b["means"][metric] - a["means"][metric])
        if a["means"][metric] is not None and b["means"][metric] is not None else None
        for metric in METRICS
    }
    cost_ratio = (b["cost_usd"] / a["cost_usd"]) if a["cost_usd"] and b["cost_usd"] is not None else None
    return {"first": a, "second": b, "difference_second_minus_first": differences, "cost_ratio_second_over_first": cost_ratio}


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description="Compare two evaluation runs (L6).")
    args.add_argument("first", type=Path)
    args.add_argument("second", type=Path)
    options = args.parse_args(argv)
    for path in (options.first, options.second):
        if not path.exists():
            sys.exit(f"Not found: {path}")
    print(json.dumps(compare(options.first, options.second), indent=2))


if __name__ == "__main__":
    main()
