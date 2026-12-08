"""L3/L4: how well the fact guard catches planted invented claims.

Run from the repo root:
  python -m evaluation.measure_factcheck            # rule-based guard only
  python -m evaluation.measure_factcheck --judge    # rules + model judge (needs a key)

Uses evaluation/factcheck_set.json: bullets with one planted claim (labeled
by construction) and faithful rewrites. Reports, overall and per kind of
planted claim:
- catch rate: share of planted bullets that get at least one flag
- false alarm rate: share of faithful bullets that get any flag
The same two numbers are reported for each layer on its own, under "layers":
the rules (numbers and named terms), added words (factcheck.added_claims:
runs of two or more content words the student didn't write; free), the two
together, and with --judge the model judge too.
Writes evaluation/factcheck_results.csv with each bullet's flags.

A judge run in stand-in mode measures the stand-in, not the model: whoever
wrote the replies could see the labels. Only a run with a real key counts.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from resume_maxxer import factcheck, llm

SET_PATH = Path(__file__).parent / "factcheck_set.json"
RESULTS_PATH = Path(__file__).parent / "factcheck_results.csv"


def load_items(path: Path = SET_PATH) -> list[dict]:
    """The labeled bullets in evaluation/factcheck_set.json."""
    return json.loads(path.read_text(encoding="utf-8"))["items"]


def _rates(rows: list[dict], key: str) -> dict:
    planted = [row for row in rows if row["planted"]]
    clean = [row for row in rows if not row["planted"]]
    by_kind: dict[str, list[dict]] = defaultdict(list)
    for row in planted:
        by_kind[row["kind"]].append(row)
    return {
        "catch_rate": sum(bool(r[key]) for r in planted) / len(planted) if planted else 0.0,
        "false_alarm_rate": sum(bool(r[key]) for r in clean) / len(clean) if clean else 0.0,
        "catch_rate_by_kind": {kind: sum(bool(r[key]) for r in g) / len(g) for kind, g in sorted(by_kind.items())},
    }


def measure(items: list[dict], judge: bool = False) -> tuple[dict, list[dict]]:
    """Run the fact guard on every labeled bullet; report catch rate by kind and false alarms."""
    rows = []
    for item in items:
        flags = factcheck.unsupported_claims(item["bullet"], item["facts"], item["context"], judge=judge)
        rules = factcheck.unsupported_claims(item["bullet"], item["facts"], item["context"])
        added = factcheck.added_claims(item["bullet"], item["facts"], item["context"])
        rows.append({**item, "flags": flags, "flagged": bool(flags), "rules": rules, "added": added,
                     "rules_and_added": rules + added, "all": flags + added})

    planted = [row for row in rows if row["planted"]]
    clean = [row for row in rows if not row["planted"]]
    by_kind: dict[str, list[dict]] = defaultdict(list)
    for row in planted:
        by_kind[row["kind"]].append(row)
    report = {
        "judge": judge,
        "provider": llm.provider() if judge else "rules only",
        "planted": len(planted),
        "clean": len(clean),
        "catch_rate": sum(r["flagged"] for r in planted) / len(planted) if planted else 0.0,
        "false_alarm_rate": sum(r["flagged"] for r in clean) / len(clean) if clean else 0.0,
        "catch_rate_by_kind": {
            kind: sum(r["flagged"] for r in group) / len(group) for kind, group in sorted(by_kind.items())
        },
        "layers": {
            "rules": _rates(rows, "rules"),
            "added_words": _rates(rows, "added"),
            "rules_and_added_words": _rates(rows, "rules_and_added"),
            **({"rules_judge_and_added_words": _rates(rows, "all")} if judge else {}),
        },
    }
    return report, rows


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description="Measure the fact guard on the labeled set.")
    args.add_argument("--judge", action="store_true", help="add the model judge (one call per bullet)")
    options = args.parse_args(argv)
    if options.judge and llm.provider() == "none":
        print("--judge needs an API key (or RESUME_MAXXER_LLM=standin to test the plumbing).")
        return

    report, rows = measure(load_items(), judge=options.judge)
    with RESULTS_PATH.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["bullet", "kind", "planted", "flags", "flagged", "added_words"])
        for row in rows:
            writer.writerow([row["bullet"], row["kind"] or "clean", row["planted"] or "", "; ".join(row["flags"]), row["flagged"], "; ".join(row["added"])])
    print(json.dumps(report, indent=2))
    print(f"Per-bullet flags in {RESULTS_PATH}")


if __name__ == "__main__":
    main()
