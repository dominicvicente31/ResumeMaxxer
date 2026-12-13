"""E3, E4, E9: make the sheets teammates fill in, then measure agreement.

Run from the repo root:
  python -m evaluation.rating_sheets make [--results evaluation/results.csv]
  python -m evaluation.rating_sheets agree

`make` writes three CSVs to evaluation/ratings/, one copy per rater
(rater_a, rater_b, rater_c) so nobody sees anyone else's answers:
- clarity_<rater>.csv (E3): 40 bullets, half original and half rewritten,
  shuffled. Rate 1-5 with the rubric in docs/RATING_RUBRICS.md.
- factual_<rater>.csv (E4): every rewritten bullet with its facts. Mark
  supported yes/no and copy any unsupported phrase.
- alignment_<rater>.csv (E9, shared with M6): the 20 resume/job pairs. Grade
  0-100 with the same rubric the model uses.
The answer columns are empty. Bullets are drawn with a fixed seed, so every
rater gets the same items in the same order.

`agree` reads whatever filled sheets exist and prints:
- agreement between raters (Spearman for 1-5 and 0-100 ratings, Cohen's
  kappa for yes/no)
- agreement between the mean rater and the automatic metric
  (metrics.bullet_clarity, factcheck flags, llm alignment from the results CSV)

The rewritten bullets and alignment grades come from the results CSV's run.
If that run was a stand-in run, the sheets say so: ratings of stand-in output
check the metrics, not the model.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path
from statistics import mean

from evaluation.run_eval import SYNTHETIC_DIR, draft_after, load_case
from resume_maxxer import factcheck, llm, metrics
from resume_maxxer.models import Resume

RATINGS_DIR = Path(__file__).parent / "ratings"
RATERS = ("rater_a", "rater_b", "rater_c")
SEED = 450


def _cases(results_csv: Path | None = None) -> list[tuple[str, str, object, object]]:
    """(case, job, before, after). The "after" resumes come from the run's
    <results>_resumes.json when it exists, so no model calls are made again."""
    saved = {}
    if results_csv is not None:
        resumes_path = results_csv.with_name(results_csv.stem + "_resumes.json")
        if resumes_path.exists():
            saved = json.loads(resumes_path.read_text(encoding="utf-8"))
    rows = []
    for path in sorted(SYNTHETIC_DIR.glob("*.json")):
        job, before = load_case(path)
        if path.stem in saved:
            after = Resume.from_dict(saved[path.stem])
        else:
            after, _ = draft_after(before, job)
        rows.append((path.stem, job, before, after))
    return rows


def _run_provider(results_csv: Path | None) -> str | None:
    """The provider the run itself recorded, so the sheets aren't labeled with
    whatever provider happens to be set when they are made."""
    if results_csv is None or not results_csv.exists():
        return None
    with results_csv.open(encoding="utf-8") as file:
        providers = {row.get("provider", "") for row in csv.DictReader(file)} - {""}
    return ", ".join(sorted(providers)) or None


def _write(path: Path, header: list[str], rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


def make(results_csv: Path | None) -> None:
    """Write shuffled, blind rating sheets for each rater plus answer keys, from a saved run."""
    provider = _run_provider(results_csv) or llm.provider()
    cases = _cases(results_csv)
    bullets_before, bullets_after, factual = [], [], []
    for case, _, before, after in cases:
        for b_entry, a_entry in zip(before.experience + before.projects, after.experience + after.projects):
            context = f"{a_entry.title} {a_entry.organization}"
            bullets_before += [(case, "original", fact) for fact in b_entry.facts]
            bullets_after += [(case, "rewritten", bullet) for bullet in a_entry.bullets]
            for bullet in a_entry.bullets:
                flags = factcheck.unsupported_claims(bullet, a_entry.facts, context)
                factual.append([case, context, " | ".join(a_entry.facts), bullet, "; ".join(flags)])

    rng = random.Random(SEED)
    sample = rng.sample(bullets_before, 20) + rng.sample(bullets_after, 20)
    rng.shuffle(sample)
    clarity_rows = [[i + 1, case, text, ""] for i, (case, _, text) in enumerate(sample)]
    key_rows = [[i + 1, case, kind, text, f"{metrics.bullet_clarity(text):.2f}"]
                for i, (case, kind, text) in enumerate(sample)]

    alignment_rows = [[case, job, after.to_text(), ""] for case, job, _, after in cases]
    note = [f"# Bullets and grades come from provider: {provider}"
            + (" (stand-in, not the Claude API)" if provider == "standin" else "")
            + (f", run {results_csv.name}" if results_csv and results_csv.exists() else "")]

    for rater in RATERS:
        _write(RATINGS_DIR / f"clarity_{rater}.csv", ["item", "case", "bullet", "clarity_1_to_5"], clarity_rows)
        _write(RATINGS_DIR / f"factual_{rater}.csv",
               ["case", "entry", "facts", "bullet", "supported_yes_no", "unsupported_phrase"],
               [[c, e, f, b, "", ""] for c, e, f, b, _ in factual])
        _write(RATINGS_DIR / f"alignment_{rater}.csv",
               ["case", "job_description", "resume", "alignment_0_to_100"], alignment_rows)
    # Answer keys for `agree`; raters should not open these.
    _write(RATINGS_DIR / "key_clarity.csv", ["item", "case", "kind", "bullet", "metric"], key_rows)
    _write(RATINGS_DIR / "key_factual.csv", ["case", "entry", "facts", "bullet", "guard_flags"], factual)
    model_grades = {}
    if results_csv and results_csv.exists():
        with results_csv.open(encoding="utf-8") as file:
            model_grades = {row["case"]: row["alignment_after"] for row in csv.DictReader(file)}
    _write(RATINGS_DIR / "key_alignment.csv", ["case", "model_alignment"],
           [[case, model_grades.get(case, "")] for case, *_ in cases])
    (RATINGS_DIR / "README.md").write_text(
        "\n".join(note) + "\n\nEach rater fills in only their own three files (the empty last column). "
        "Rubrics: docs/RATING_RUBRICS.md. Don't open key_*.csv until you're done.\n",
        encoding="utf-8",
    )
    print(f"Wrote sheets for {', '.join(RATERS)} to {RATINGS_DIR} "
          f"({len(clarity_rows)} clarity, {len(factual)} factual, {len(alignment_rows)} alignment items)")


# --- agreement ----------------------------------------------------------


def _column(path: Path, column: str) -> list[str] | None:
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as file:
        values = [row[column].strip() for row in csv.DictReader(file)]
    return values if values and all(values) else None  # only fully filled sheets


def spearman(x: list[float], y: list[float]) -> float:
    """Spearman rank correlation between two lists of scores."""
    from scipy.stats import spearmanr

    return float(spearmanr(x, y).statistic)


def cohen_kappa(x: list[str], y: list[str]) -> float:
    """Cohen's kappa: agreement between two raters' labels beyond chance."""
    labels = sorted(set(x) | set(y))
    n = len(x)
    observed = sum(a == b for a, b in zip(x, y)) / n
    expected = sum((x.count(label) / n) * (y.count(label) / n) for label in labels)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def _pairs(sheets: dict[str, list]) -> list[tuple[str, str]]:
    names = sorted(sheets)
    return [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]


def agree() -> dict:
    """Agreement between raters, and between raters and each metric, from the filled-in sheets."""
    report: dict = {}

    clarity = {r: v for r in RATERS if (v := _column(RATINGS_DIR / f"clarity_{r}.csv", "clarity_1_to_5"))}
    if clarity:
        scores = {r: [float(v) for v in values] for r, values in clarity.items()}
        metric = [float(v) for v in _column(RATINGS_DIR / "key_clarity.csv", "metric")]
        report["clarity"] = {
            "raters": len(scores),
            "between_raters_spearman": {f"{a}~{b}": spearman(scores[a], scores[b]) for a, b in _pairs(scores)},
            "mean_rater_vs_metric_spearman": spearman([mean(v) for v in zip(*scores.values())], metric),
        }

    factual = {r: v for r in RATERS if (v := _column(RATINGS_DIR / f"factual_{r}.csv", "supported_yes_no"))}
    if factual:
        labels = {r: [v.lower().startswith("y") for v in values] for r, values in factual.items()}
        guard = [not flags for flags in _column_any(RATINGS_DIR / "key_factual.csv", "guard_flags")]
        majority = [sum(votes) * 2 >= len(votes) for votes in zip(*labels.values())]
        report["factual"] = {
            "raters": len(labels),
            "between_raters_kappa": {
                f"{a}~{b}": cohen_kappa([str(v) for v in labels[a]], [str(v) for v in labels[b]])
                for a, b in _pairs(labels)
            },
            "manual_supported_rate": mean(majority),
            "guard_supported_rate": mean(guard),
            "majority_vs_guard_kappa": cohen_kappa([str(v) for v in majority], [str(v) for v in guard]),
        }

    alignment = {r: v for r in RATERS if (v := _column(RATINGS_DIR / f"alignment_{r}.csv", "alignment_0_to_100"))}
    if alignment:
        grades = {r: [float(v) for v in values] for r, values in alignment.items()}
        model = [float(v) if v else -1.0 for v in _column_any(RATINGS_DIR / "key_alignment.csv", "model_alignment")]
        people = [mean(v) for v in zip(*grades.values())]
        scored = [(p, m) for p, m in zip(people, model) if m >= 0]
        report["alignment"] = {
            "raters": len(grades),
            "between_raters_spearman": {f"{a}~{b}": spearman(grades[a], grades[b]) for a, b in _pairs(grades)},
            "mean_rater_vs_model_spearman": spearman(*zip(*scored)) if len(scored) > 2 else None,
            "mean_abs_difference_points": mean(abs(p - m) for p, m in scored) if scored else None,
        }
    if not report:
        print(f"No fully filled sheets in {RATINGS_DIR} yet.")
    else:
        print(json.dumps(report, indent=2))
    return report


def _column_any(path: Path, column: str) -> list[str]:
    with path.open(encoding="utf-8") as file:
        return [row[column].strip() for row in csv.DictReader(file)]


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description="Rating sheets for E3, E4, E9.")
    args.add_argument("command", choices=["make", "agree"])
    args.add_argument("--results", type=Path, default=Path(__file__).parent / "results.csv")
    options = args.parse_args(argv)
    make(options.results) if options.command == "make" else agree()


if __name__ == "__main__":
    main()
