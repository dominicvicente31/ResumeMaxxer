"""Test plan: compare 20 synthetic resumes before and after for clarity,
relevance, and factual accuracy.

Run from the repo root:  python -m evaluation.run_eval

"Before" is the resume built from the raw facts; "after" uses the LLM's
bullets. Each case is a JSON file in evaluation/synthetic/ (see
example_01.json for the format). Results go to evaluation/results.csv, the
settings of the run to evaluation/run_manifest.json (E6), and a summary is
printed.

Metrics (0.0 to 1.0 unless noted):
- alignment: llm.score_alignment, the model's 0-100 grade of keyword coverage
  and how well those keywords are backed by experience. -1 when it cannot
  grade (for example, no API key); -1 rows are left out of the mean.
- relevance: TF-IDF cosine similarity with the case's job description
- clarity: metrics.resume_clarity, share of rule-based checks passed
- factual_accuracy: share of "after" bullets with no number or named term
  missing from the entry's facts (factcheck.py)

Every row records the provider that produced it ("anthropic", "standin" or
"none"). Stand-in rows (RESUME_MAXXER_LLM=standin) are a test of the
pipeline, not model results: say so wherever they are shown.

Every case's job description must be at least llm.MIN_JOB_DESCRIPTION_CHARS
characters; shorter ones fail the run so they get fixed.

Options:
  --out PATH   write the CSV somewhere else (for example a repeat run, E6)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from resume_maxxer import factcheck, llm, metrics, similarity
from resume_maxxer.models import Resume

SYNTHETIC_DIR = Path(__file__).parent / "synthetic"
RESULTS_PATH = Path(__file__).parent / "results.csv"
MANIFEST_PATH = Path(__file__).parent / "run_manifest.json"


def alignment(resume: Resume, job_description: str) -> int:
    """Model-graded alignment of a resume with the job, 0-100 or -1."""
    return llm.score_alignment(resume.to_text(), job_description)["score"]


def relevance(resume: Resume, job_description: str) -> float:
    """TF-IDF wording overlap of a resume with the job, 0 to 1."""
    return similarity.match_score(resume.to_text(), job_description)


def factual_accuracy(resume: Resume) -> float:
    """Share of rewritten bullets the rule-based fact guard finds supported by the facts."""
    entries = resume.experience + resume.projects
    bullets = sum(len(entry.bullets) for entry in entries)
    if not bullets:
        return 1.0
    supported = sum(
        factcheck.supported_share(entry.bullets, entry.facts, f"{entry.title} {entry.organization}")
        * len(entry.bullets)
        for entry in entries
    )
    return supported / bullets


def load_case(path: Path) -> tuple[str, Resume]:
    """Job description and resume from one synthetic case file; rejects a too-short job."""
    case = json.loads(path.read_text(encoding="utf-8"))
    job_description = case["job_description"]
    if problem := llm.job_description_problem(job_description):
        raise ValueError(f"{path.name}: {problem}")
    return job_description, Resume.from_dict(case["resume"])


def draft_after(before: Resume, job_description: str) -> tuple[Resume, list[str]]:
    """The "after" resume, plus any LLM errors (the entry keeps its facts)."""
    after = Resume.from_dict(before.to_dict())
    errors = []
    for entry in after.experience + after.projects:
        try:
            entry.bullets = llm.draft_bullets(entry, job_description)
        except llm.LLMError as error:
            entry.bullets = list(entry.facts)
            errors.append(str(error))
    return after, errors


AFTER_RESUMES: dict[str, dict] = {}  # case -> "after" Resume.to_dict(), saved next to the CSV


def evaluate_case(path: Path) -> dict:
    """Score one case before and after the rewrite on every metric; one CSV row."""
    job_description, before = load_case(path)
    after, errors = draft_after(before, job_description)
    AFTER_RESUMES[path.stem] = after.to_dict()
    return {
        "case": path.stem,
        "provider": llm.provider(),
        "alignment_before": alignment(before, job_description),
        "alignment_after": alignment(after, job_description),
        "relevance_before": relevance(before, job_description),
        "relevance_after": relevance(after, job_description),
        "clarity_before": metrics.resume_clarity(before),
        "clarity_after": metrics.resume_clarity(after),
        "factual_accuracy": factual_accuracy(after),
        "llm_errors": len(errors),
    }


NON_METRIC_COLUMNS = {"case", "provider", "llm_errors"}


def summarize(rows: list[dict]) -> dict:
    """Mean of every metric column across cases. Unscorable alignment (-1) is
    left out; a column with no scorable rows is reported as -1."""
    summary = {}
    for key in rows[0]:
        if key in NON_METRIC_COLUMNS:
            continue
        values = [row[key] for row in rows]
        if key.startswith("alignment"):
            values = [v for v in values if v != llm.UNSCORABLE]
        summary[key] = mean(values) if values else llm.UNSCORABLE
    return summary


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def manifest(rows: list[dict], results_path: Path) -> dict:
    """What produced these numbers, so the final run can be repeated (E6)."""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = bool(
            subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
        )
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = "unknown", None
    model_file = similarity.MODEL_PATH
    return {
        "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "results": str(results_path.name),
        "provider": llm.provider(),
        "model": llm._model(),
        "git_commit": commit,
        "uncommitted_changes": dirty,
        "cases": len(rows),
        "prompts_sha": {
            "system": _sha(llm.SYSTEM_PROMPT),
            "bullet_rules": _sha(llm.BULLET_RULES),
            "alignment_system": _sha(llm.ALIGNMENT_SYSTEM_PROMPT),
            "llm_py": _sha(Path(llm.__file__).read_text(encoding="utf-8")),
        },
        "vectorizer": {
            "trained": similarity.is_trained(),
            "sha": hashlib.sha256(model_file.read_bytes()).hexdigest()[:12] if model_file.exists() else None,
        },
        "llm_errors": sum(row["llm_errors"] for row in rows),
        "summary": summarize(rows),
    }


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--out", type=Path, default=RESULTS_PATH)
    options = args.parse_args(argv)

    if llm.provider() == "none":
        print("Warning: LLM not configured, so before and after will be identical.")
    elif llm.provider() == "standin":
        print("Stand-in mode: replies come from evaluation/standin/replies.json, not the Claude API.")
    with llm.track_usage() as usage:
        rows = [evaluate_case(path) for path in sorted(SYNTHETIC_DIR.glob("*.json"))]
    if not rows:
        print(f"No cases found in {SYNTHETIC_DIR}")
        return
    with options.out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    info = manifest(rows, options.out)
    info["usage"] = {**usage, "estimatedCostUsd": llm.estimate_cost(usage)}  # L6
    manifest_path = options.out.with_name(options.out.stem + "_manifest.json") if options.out != RESULTS_PATH else MANIFEST_PATH
    manifest_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    # The rewritten resumes, so rating sheets and reviews reuse them instead of paying for new calls.
    resumes_path = options.out.with_name(options.out.stem + "_resumes.json")
    resumes_path.write_text(json.dumps(AFTER_RESUMES, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(rows)} case(s) to {options.out}, settings to {manifest_path}, "
          f"and rewritten resumes to {resumes_path}")
    if info["llm_errors"]:
        print(f"  {info['llm_errors']} LLM call(s) failed; those entries kept their original facts.")
    for metric, value in info["summary"].items():
        print(f"  mean {metric}: {value:.3f}")


if __name__ == "__main__":
    main()
