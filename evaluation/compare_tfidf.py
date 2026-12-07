"""M2: how does training TF-IDF on real postings change the wording-overlap scores?

Run from the repo root, after `python -m resume_maxxer.fetch_postings` and
`python -m resume_maxxer.train`:
  python -m evaluation.compare_tfidf [--model models/tfidf.joblib]

Scores the 20 synthetic cases two ways, with no model calls:
- untrained: IDF fit on just the resume and its job description (the old way)
- trained: the vectorizer fit on the postings corpus (models/tfidf.joblib)

Prints per-case scores, the means, and how well each way separates a resume's
own job from the other cases' jobs (Youden J, the same measure as
calibrate_bands.py). Training is useful if the separation holds or improves
and generic posting words stop dominating. If the scores shift, re-run
`python -m evaluation.calibrate_bands` and update BANDS in similarity.py.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean

import joblib
from sklearn.metrics.pairwise import cosine_similarity

from evaluation.calibrate_bands import best_threshold
from evaluation.run_eval import SYNTHETIC_DIR, load_case
from resume_maxxer import similarity


def untrained_score(resume_text: str, job_text: str) -> float:
    """Cosine similarity with a vectorizer fitted on just this resume and job (the baseline)."""
    try:
        matrix = similarity.build_vectorizer().fit_transform([resume_text, job_text])
    except ValueError:
        return 0.0
    return float(cosine_similarity(matrix[0], matrix[1])[0, 0])


def trained_score(vectorizer, resume_text: str, job_text: str) -> float:
    """Cosine similarity with the vectorizer trained on job postings."""
    try:
        matrix = vectorizer.transform([resume_text, job_text])
    except ValueError:
        return 0.0
    return float(cosine_similarity(matrix[0], matrix[1])[0, 0])


def compare(vectorizer) -> dict:
    """Matched vs. mismatched scores on the synthetic cases, untrained and trained."""
    cases = [(path.stem, *load_case(path)) for path in sorted(SYNTHETIC_DIR.glob("*.json"))]
    texts = [(name, resume.to_text(), job) for name, job, resume in cases]
    scorers = {
        "untrained": untrained_score,
        "trained": lambda resume, job: trained_score(vectorizer, resume, job),
    }
    report: dict = {"cases": {name: {} for name, *_ in texts}}
    for label, scorer in scorers.items():
        matched, mismatched = [], []
        for i, (name, resume, job) in enumerate(texts):
            report["cases"][name][label] = scorer(resume, job)
            for j, (_, _, other_job) in enumerate(texts):
                if i != j:
                    mismatched.append(scorer(resume, other_job))
            matched.append(report["cases"][name][label])
        threshold, youden = best_threshold(matched, mismatched)
        report[label] = {
            "mean_matched": mean(matched),
            "mean_mismatched": mean(mismatched),
            "best_threshold": threshold,
            "youden_j": youden,
        }
    return report


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description="Untrained vs trained TF-IDF on the synthetic cases (M2).")
    args.add_argument("--model", type=Path, default=similarity.MODEL_PATH)
    options = args.parse_args(argv)
    if not options.model.exists():
        raise SystemExit(f"No trained vectorizer at {options.model}. Run `python -m resume_maxxer.train` first.")
    print(json.dumps(compare(joblib.load(options.model)), indent=2))


if __name__ == "__main__":
    main()
