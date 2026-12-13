"""L2-L4: the free added-words check, the claim review sheet, and the key-run plan. No key."""

import csv
import json

import pytest

from evaluation import claim_review, key_runs, measure_factcheck
from resume_maxxer import factcheck, llm


@pytest.fixture
def no_llm(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("RESUME_MAXXER_LLM", raising=False)


@pytest.mark.parametrize("bullet, facts, expected", [
    # The same cases the frontend highlights (bulletReview.test.js) and E2 logged.
    ("Cleaned a small CSV dataset to prepare it for quarterly reporting", ["cleaned a small CSV dataset"], ["to prepare it for quarterly reporting"]),
    ("Summarized missing responses for the research lead to support reporting needs", ["summarized missing responses for the research lead"], ["to support reporting needs"]),
    ("Organized circulation records", ["organized circulation records"], []),
    ("Tutored about 10 students a week", ["helped about 10 students a week"], []),  # the first word is the verb, never counted
])
def test_added_phrases(bullet, facts, expected):
    assert factcheck.added_phrases(bullet, facts) == expected


def test_added_claims_needs_two_content_words():
    facts = ["designed tables for books and borrowers"]
    assert factcheck.added_claims("Designed relational tables for books and borrowers", facts) == []
    assert factcheck.added_claims("Designed tables for books and borrowers to speed up checkout", facts) == ["to speed up checkout"]


def test_measure_reports_each_layer_on_the_labeled_set():
    report, rows = measure_factcheck.measure(measure_factcheck.load_items())
    layers = report["layers"]
    assert layers["rules"]["catch_rate_by_kind"]["wording"] == 0.0
    assert layers["added_words"]["catch_rate_by_kind"]["wording"] >= 0.8
    assert layers["rules_and_added_words"]["catch_rate"] >= 0.9
    assert layers["rules_and_added_words"]["false_alarm_rate"] == 0.0
    assert report["catch_rate"] == layers["rules"]["catch_rate"]  # the old top-level numbers are unchanged


def test_added_words_flag_few_of_the_strict_prompt_rewrites():
    resumes = json.loads((claim_review.DEFAULT_RESUMES).read_text(encoding="utf-8"))
    rows = claim_review.rewritten_bullets(resumes)
    flagged = [r for r in rows if factcheck.added_claims(r["bullet"], r["facts"], r["entry"])]
    assert len(rows) == 111 and len(flagged) <= 3


def test_claim_review_sheet_is_blind_and_check_compares(tmp_path, no_llm):
    resumes = {"case_a": {"experience": [{"title": "Tutor", "organization": "Center", "facts": ["helped students with homework"],
                                          "bullets": ["Helped students with homework", "Helped students with homework to raise their grades"]}],
                          "projects": []}}
    path = tmp_path / "resumes.json"
    path.write_text(json.dumps(resumes), encoding="utf-8")
    sheet = claim_review.make(path, out=tmp_path)
    with sheet.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert "added_words" not in rows[0] and "rules" not in rows[0]
    rows[0]["verdict"], rows[1]["verdict"] = "ok", "invented"
    with sheet.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = claim_review.check(tmp_path)
    assert report["verdicts"] == {"ok": 1, "borderline": 0, "invented": 1}
    assert report["checks"]["added_words"]["caught_invented"] == "1/1"
    assert report["checks"]["added_words"]["false_alarms_on_ok"] == "0/1"
    assert "judge" not in report["checks"]


def test_claim_review_check_refuses_an_unfinished_sheet(tmp_path, no_llm):
    path = tmp_path / "resumes.json"
    path.write_text(json.dumps({"c": {"experience": [{"title": "T", "organization": "O", "facts": ["x"], "bullets": ["X"]}]}}), encoding="utf-8")
    claim_review.make(path, out=tmp_path)
    with pytest.raises(SystemExit):
        claim_review.check(tmp_path)


def test_key_runs_plan_and_refusal(tmp_path, no_llm, capsys):
    names = [name for name, _, _ in key_runs.steps(tmp_path, "claude-haiku-5-5")]
    assert names[:3] == ["L1", "L4", "E6"] and "L6" in names and "L6-compare" in names
    assert "L6" not in [name for name, _, _ in key_runs.steps(tmp_path, None)]
    key_runs.main(["--dry-run", "--only", "L1,L7", "--out", str(tmp_path)])
    printed = capsys.readouterr().out
    assert "resume_maxxer.smoke" in printed and "stability" in printed and "run_eval" not in printed
    assert llm.provider() == "none"
    with pytest.raises(SystemExit):
        key_runs.main(["--out", str(tmp_path)])


def test_review_page_make_and_import(tmp_path, monkeypatch, no_llm):
    """The L2/E4, T4 review page: built from the claim sheet, and its download recorded back."""
    from evaluation import review_page

    claims_dir = tmp_path / "claims"
    resumes = tmp_path / "resumes.json"
    resumes.write_text(json.dumps({"c": {"experience": [{"title": "Tutor", "organization": "Center", "facts": ["helped students"],
                                                        "bullets": ["Helped students", "Helped students to raise grades"]}]}}), encoding="utf-8")
    claim_review.make(resumes, out=claims_dir)
    prefill = tmp_path / "prefill.json"
    prefill.write_text(json.dumps({"l2": {"1": {"verdict": "ok", "note": ""}, "2": {"verdict": "ok", "note": ""}}}), encoding="utf-8")
    for name, value in {"PREFILL": prefill, "PAGE": tmp_path / "review.html", "REVIEWS": tmp_path / "reviews",
                        "RENDERS": tmp_path / "none"}.items():
        monkeypatch.setattr(review_page, name, value)
    monkeypatch.setattr(claim_review, "CLAIMS_DIR", claims_dir)

    page = review_page.make().read_text(encoding="utf-8")
    assert "Helped students to raise grades" in page and "__DATA__" not in page and "E9" not in page

    results = tmp_path / "review_results.json"
    results.write_text(json.dumps({"reviewer": "R", "date": "2026-12-08", "answered": {"l2": 2},
                                   "l2": {"1": {"verdict": "ok", "note": ""}, "2": {"verdict": "invented", "note": "raise grades"}},
                                   "t4": {"signoff": "yes", "fixes": ""}}), encoding="utf-8")
    report = review_page.import_results(results)
    assert report["l2"]["verdicts"]["invented"] == 1 and report["l2"]["changed_from_claude"] == 1
    assert report["l2"]["checks"]["added_words"]["caught_invented"] == "1/1"
    assert report["e4"]["manual_supported_rate"] == 0.5 and report["e4"]["guard_supported_rate"] == 1.0
    assert report["e4"]["guard_passed_but_reviewer_not_ok"] == 1
    assert "e3" not in report and "e9" not in report
    assert report["t4"]["signoff"] == "yes" and (tmp_path / "reviews" / "review_report_rater_a.json").exists()
    assert review_page.import_results(results, rater="b")["rater"] == "rater_b"
    assert (tmp_path / "reviews" / "l2_claims_reviewed_rater_b.csv").exists()
