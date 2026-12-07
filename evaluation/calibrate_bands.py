"""M3: choose the Weak/Fair/Strong cut-offs for the TF-IDF wording score from data.

Run from the repo root:  python -m evaluation.calibrate_bands

Pairs every synthetic resume with its own job (well matched) and with every
other case's job (mismatched), scores them with similarity.match_score, and
picks:
- Weak/Fair: the threshold that best separates matched from mismatched pairs
  (highest true-positive rate minus false-positive rate)
- Fair/Strong: the median score of the well-matched pairs, so "Strong" means
  "better than a typical good match"

Re-run after training on real postings (the scores shift) and before the
Nov 29 freeze; then copy the printed BANDS into similarity.py.
"""

from __future__ import annotations

from pathlib import Path
from statistics import median

from evaluation.run_eval import SYNTHETIC_DIR, load_case
from resume_maxxer import similarity


def pair_scores() -> tuple[list[float], list[float]]:
    """Wording-overlap scores for each resume with its own job (matched) and every other job (mismatched)."""
    cases = [load_case(path) for path in sorted(SYNTHETIC_DIR.glob("*.json"))]
    matched, mismatched = [], []
    for i, (_, resume) in enumerate(cases):
        text = resume.to_text()
        for j, (job, _) in enumerate(cases):
            (matched if i == j else mismatched).append(similarity.match_score(text, job))
    return matched, mismatched


def best_threshold(matched: list[float], mismatched: list[float]) -> tuple[float, float]:
    """(threshold, Youden's J): scores at or above the threshold count as matched."""
    best, best_j = 0.0, -1.0
    for threshold in sorted(set(matched + mismatched)):
        tpr = sum(s >= threshold for s in matched) / len(matched)
        fpr = sum(s >= threshold for s in mismatched) / len(mismatched)
        if tpr - fpr > best_j:
            best, best_j = threshold, tpr - fpr
    return best, best_j


def main() -> None:
    matched, mismatched = pair_scores()
    threshold, j = best_threshold(matched, mismatched)
    strong = median(matched)
    print(f"{len(matched)} matched and {len(mismatched)} mismatched pairs "
          f"({'trained' if similarity.is_trained() else 'untrained'} vectorizer)")
    print(f"matched:    min {min(matched):.3f}  median {median(matched):.3f}  max {max(matched):.3f}")
    print(f"mismatched: min {min(mismatched):.3f}  median {median(mismatched):.3f}  max {max(mismatched):.3f}")
    print(f"best Weak/Fair threshold {threshold:.3f} (Youden J {j:.2f})")
    print(f"Suggested: BANDS = [({round(threshold, 3)}, \"Weak\"), ({round(max(strong, threshold), 3)}, \"Fair\")]")
    print(f"Current:   BANDS = {similarity.BANDS}")


if __name__ == "__main__":
    main()
