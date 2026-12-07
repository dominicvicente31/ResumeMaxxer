"""E5: results table and one chart per metric from a run_eval CSV.

Run from the repo root:
  python -m evaluation.make_charts                          # evaluation/results.csv
  python -m evaluation.make_charts evaluation/standin/results_standin.csv

Writes, next to the CSV in a charts/ folder:
- results_table.md: mean before, mean after, mean change, and a Wilcoxon
  signed-rank test of before vs. after per metric (paired by case)
- one PNG per metric: each case's before and after joined by a line
- factual_accuracy.png: one dot per case (there is no "before")

Rows from a stand-in run are titled as such on every chart and in the table.
Alignment rows at -1 (could not grade) are left out, as in run_eval.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from scipy.stats import wilcoxon  # noqa: E402

DEFAULT_CSV = Path(__file__).parent / "results.csv"
METRICS = {
    "alignment": ("Job alignment (model grade, 0-100)", (0, 100)),
    "relevance": ("Wording overlap with the job (TF-IDF, 0-1)", (0, None)),
    "clarity": ("Clarity (share of checks passed, 0-1)", (0, 1)),
}
BEFORE_COLOR, AFTER_COLOR = "#eb6834", "#2a78d6"  # categorical slots 2 and 1
INK, MUTED, GRID = "#1f1f1e", "#6b6a63", "#e6e5df"


def load(path: Path) -> list[dict]:
    """Rows of a results CSV as dicts."""
    with path.open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


def paired(rows: list[dict], metric: str) -> list[tuple[str, float, float]]:
    """(case, before, after) for one metric, skipping alignment grades of -1."""
    pairs = []
    for row in rows:
        before, after = float(row[f"{metric}_before"]), float(row[f"{metric}_after"])
        if metric == "alignment" and (before < 0 or after < 0):
            continue
        pairs.append((row["case"], before, after))
    return pairs


def test(pairs: list[tuple[str, float, float]]) -> str:
    """Paired Wilcoxon signed-rank test on before vs. after, as a short sentence."""
    diffs = [after - before for _, before, after in pairs]
    if len(pairs) < 6 or not any(diffs):
        return "n/a (too few cases or no change)"
    p = wilcoxon([b for _, b, _ in pairs], [a for _, _, a in pairs]).pvalue
    return f"p = {p:.3g}" + (" (significant at 0.05)" if p < 0.05 else " (not significant at 0.05)")


def provider_note(rows: list[dict]) -> str:
    """Footnote naming the provider, with a loud label for stand-in runs."""
    providers = {row.get("provider", "unknown") for row in rows}
    if "standin" in providers:
        return "STAND-IN RUN: replies written ahead of time, not by the Claude API"
    return "provider: " + ", ".join(sorted(providers))


def _style(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def slope_chart(pairs, title: str, limits, note: str, out: Path) -> None:
    """Before/after slope chart: one line per case, means marked, saved as PNG."""
    fig, ax = plt.subplots(figsize=(5, 5), dpi=150)
    _style(ax)
    for _, before, after in pairs:
        ax.plot([0, 1], [before, after], color=GRID, linewidth=1.5, zorder=1)
    ax.scatter([0] * len(pairs), [b for _, b, _ in pairs], s=36, color=BEFORE_COLOR,
               edgecolor="white", linewidth=1.5, zorder=2, label="Before")
    ax.scatter([1] * len(pairs), [a for _, _, a in pairs], s=36, color=AFTER_COLOR,
               edgecolor="white", linewidth=1.5, zorder=2, label="After")
    mean_before, mean_after = mean(b for _, b, _ in pairs), mean(a for _, _, a in pairs)
    ax.plot([0, 1], [mean_before, mean_after], color=INK, linewidth=2, zorder=3)
    ax.annotate(f"mean {mean_before:.2f}", (0, mean_before), xytext=(-8, 0), textcoords="offset points",
                ha="right", va="center", fontsize=9, color=INK)
    ax.annotate(f"mean {mean_after:.2f}", (1, mean_after), xytext=(8, 0), textcoords="offset points",
                ha="left", va="center", fontsize=9, color=INK)
    ax.set_xticks([0, 1], ["Before", "After"])
    ax.set_xlim(-0.6, 1.6)
    low, high = limits
    ax.set_ylim(low, high if high is not None else max(max(b, a) for _, b, a in pairs) * 1.15 or 1)
    ax.set_title(title, fontsize=11, color=INK, loc="left")
    ax.legend(frameon=False, fontsize=9, loc="upper left", labelcolor=INK)
    fig.text(0.01, 0.01, f"{len(pairs)} cases. {note}", fontsize=7, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out)
    plt.close(fig)


def accuracy_chart(rows, note: str, out: Path) -> None:
    """Dot chart of rule-based factual accuracy per case, saved as PNG."""
    values = [float(row["factual_accuracy"]) for row in rows]
    fig, ax = plt.subplots(figsize=(6, 3), dpi=150)
    _style(ax)
    ax.scatter(range(len(values)), values, s=36, color=AFTER_COLOR, edgecolor="white", linewidth=1.5)
    ax.set_xticks(range(len(values)), [row["case"].replace("example_", "") for row in rows], fontsize=7)
    ax.set_ylim(0, 1.05)
    ax.set_title("Factual accuracy of rewritten bullets (rule-based guard)", fontsize=11, color=INK, loc="left")
    fig.text(0.01, 0.01, f"Mean {mean(values):.2f}. {note}", fontsize=7, color=MUTED)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out)
    plt.close(fig)


def main(argv: list[str]) -> None:
    path = Path(argv[0]) if argv else DEFAULT_CSV
    rows = load(path)
    out_dir = path.parent / "charts"
    out_dir.mkdir(exist_ok=True)
    note = provider_note(rows)

    lines = [f"# Results ({path.name})", "", f"_{note}_", "",
             "| Metric | Cases | Mean before | Mean after | Mean change | Before vs. after |",
             "| --- | --- | --- | --- | --- | --- |"]
    for metric, (title, limits) in METRICS.items():
        pairs = paired(rows, metric)
        if not pairs:
            lines.append(f"| {metric} | 0 | | | | no scorable rows |")
            continue
        mb, ma = mean(b for _, b, _ in pairs), mean(a for _, _, a in pairs)
        lines.append(f"| {metric} | {len(pairs)} | {mb:.3f} | {ma:.3f} | {ma - mb:+.3f} | {test(pairs)} |")
        slope_chart(pairs, title, limits, note, out_dir / f"{metric}.png")
    accuracy = [float(row["factual_accuracy"]) for row in rows]
    lines.append(f"| factual_accuracy | {len(rows)} | | {mean(accuracy):.3f} | | after only |")
    accuracy_chart(rows, note, out_dir / "factual_accuracy.png")
    lines += ["", "Wilcoxon signed-rank test, paired by case, two-sided."]
    (out_dir / "results_table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nCharts in {out_dir}")


if __name__ == "__main__":
    main(sys.argv[1:])
