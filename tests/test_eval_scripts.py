"""Tests for the evaluation scripts added for L3, M3, E3-E6, E9. No API key."""

import csv
import json
from pathlib import Path

import pytest

from evaluation import advice_review, calibrate_bands, compare_runs, make_charts, measure_factcheck, rating_sheets, run_eval
from resume_maxxer import llm


@pytest.fixture
def no_llm(monkeypatch):
    monkeypatch.delenv("RESUME_MAXXER_LLM", raising=False)
    monkeypatch.setattr(llm, "_has_key", lambda: False)


def test_factcheck_set_is_balanced_and_rules_catch_numbers_and_names():
    items = measure_factcheck.load_items()
    assert len(items) >= 40
    assert sum(bool(i["planted"]) for i in items) == sum(not i["planted"] for i in items)
    report, _ = measure_factcheck.measure(items)
    assert report["catch_rate_by_kind"]["number"] == 1.0
    assert report["catch_rate_by_kind"]["named"] == 1.0
    assert report["false_alarm_rate"] == 0.0


def test_calibration_separates_matched_from_mismatched():
    matched, mismatched = calibrate_bands.pair_scores()
    threshold, j = calibrate_bands.best_threshold(matched, mismatched)
    assert j > 0.5
    assert 0 < threshold < max(matched)


def test_run_eval_writes_csv_and_manifest(no_llm, tmp_path):
    out = tmp_path / "repeat.csv"
    run_eval.main(["--out", str(out)])
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert len(rows) == 20 and rows[0]["provider"] == "none"
    manifest = json.loads((tmp_path / "repeat_manifest.json").read_text(encoding="utf-8"))
    assert manifest["cases"] == 20 and manifest["provider"] == "none"
    assert set(manifest["prompts_sha"]) >= {"system", "alignment_system"}


def test_charts_and_table(no_llm, tmp_path):
    out = tmp_path / "results.csv"
    run_eval.main(["--out", str(out)])
    make_charts.main([str(out)])
    table = (tmp_path / "charts" / "results_table.md").read_text(encoding="utf-8")
    assert "| clarity | 20 |" in table
    assert "no scorable rows" in table  # alignment is -1 without a key
    assert (tmp_path / "charts" / "clarity.png").exists()


def test_cohen_kappa():
    assert rating_sheets.cohen_kappa(list("yyny"), list("yyny")) == 1.0
    assert rating_sheets.cohen_kappa(list("yn"), list("ny")) < 0


def test_rating_sheets_round_trip(no_llm, tmp_path, monkeypatch):
    monkeypatch.setattr(rating_sheets, "RATINGS_DIR", tmp_path)
    rating_sheets.make(None)
    assert rating_sheets.agree() == {}  # nothing filled in yet

    for rater, offset in (("rater_a", 0), ("rater_b", 1)):
        path = tmp_path / f"clarity_{rater}.csv"
        rows = list(csv.reader(path.open(encoding="utf-8")))
        for i, row in enumerate(rows[1:]):
            row[-1] = str(1 + (i + offset) % 5)
        with path.open("w", newline="", encoding="utf-8") as file:
            csv.writer(file).writerows(rows)
    report = rating_sheets.agree()
    assert report["clarity"]["raters"] == 2
    assert "rater_a~rater_b" in report["clarity"]["between_raters_spearman"]


def test_rating_sheets_label_the_run_not_the_shell(no_llm, tmp_path, monkeypatch):
    """Sheets made without a key from a real run still say the bullets came from that run's provider."""
    monkeypatch.setattr(rating_sheets, "RATINGS_DIR", tmp_path / "ratings")
    results = tmp_path / "results_x.csv"
    results.write_text("case,provider,alignment_after\nexample_01,anthropic,70\n", encoding="utf-8")
    assert rating_sheets._run_provider(results) == "anthropic"
    assert rating_sheets._run_provider(None) is None
    rating_sheets.make(results)
    readme = (tmp_path / "ratings" / "README.md").read_text(encoding="utf-8")
    assert "provider: anthropic, run results_x.csv" in readme


# --- L5 advice review, L6 run comparison ---


def test_quoted_lines_counts_only_lines_that_are_in_the_resume():
    resume = "Tutor\nhelped students with intro programming homework\nUsed Flask and SQLite"
    advice = (
        '1. **"helped students with intro programming homework"**: say how many students.\n'
        "2. \u201cused flask and sqlite\u201d: name what you built.\n"
        '3. "led a team of ten engineers": not in the resume.\n'
        "4. `Tutor`: too short to count."
    )
    result = advice_review.quoted_lines(advice, resume)
    assert result["quoted"] == 3 and result["found_in_resume"] == 2
    assert result["share_found"] == pytest.approx(2 / 3)
    assert advice_review.quoted_lines("Add more numbers.", resume) == {
        "quoted": 0, "found_in_resume": 0, "share_found": 0.0}


def test_advice_cases_are_chosen_the_same_way_every_time():
    names = [f"example_{i:02d}" for i in range(1, 21)]
    assert advice_review.pick_cases(names, 5) == advice_review.pick_cases(names, 5)
    assert len(set(advice_review.pick_cases(names, 5))) == 5


def test_advice_make_needs_the_real_model(no_llm, tmp_path):
    with pytest.raises(SystemExit):
        advice_review.make(None, 5, advice_dir=tmp_path)


def test_advice_check_needs_both_raters_and_four_of_five(tmp_path):
    def sheet(rater, answers):
        with (tmp_path / f"advice_{rater}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["case", "job_description", "resume", "advice", "useful_yes_no", "note"])
            for i, answer in enumerate(answers):
                writer.writerow([f"example_{i}", "job", "resume", "advice", answer, ""])

    sheet("rater_a", ["yes"] * 5)
    assert advice_review.check(tmp_path)["bar_met"] is False  # rater_b has not filled in a sheet
    sheet("rater_b", ["yes", "yes", "yes", "no", "yes"])
    report = advice_review.check(tmp_path)
    assert report["by_rater"]["rater_b"] == {"yes": 4, "of": 5} and report["bar_met"] is True
    sheet("rater_b", ["yes", "no", "yes", "no", "yes"])
    assert advice_review.check(tmp_path)["bar_met"] is False
    sheet("rater_b", ["yes", "yes", "", "yes", "yes"])  # unfinished sheets do not count
    assert advice_review.check(tmp_path)["raters_done"] == 1


def test_compare_runs_reads_csv_and_manifest():
    e2 = Path(__file__).parent.parent / "evaluation" / "e2" / "results_e2.csv"
    report = compare_runs.compare(e2, e2)
    assert report["first"]["model"] == report["second"]["model"]
    assert report["first"]["calls"] == 77
    assert report["cost_ratio_second_over_first"] == pytest.approx(1.0)
    assert all(d == pytest.approx(0.0) for d in report["difference_second_minus_first"].values())
