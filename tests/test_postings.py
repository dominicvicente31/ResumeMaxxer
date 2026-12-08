"""M1 and M2: the posting fetcher's cleaning and the TF-IDF comparison. No network, no key."""

import json

import joblib
import pytest

from evaluation import compare_tfidf
from evaluation.run_eval import SYNTHETIC_DIR, load_case
from resume_maxxer import fetch_postings, train

LONG = "Assist with data entry and reporting for a federal program office. " * 8


def descriptor(position_id="X1", title="Student Trainee (Data)", duties=None, summary=LONG):
    return {
        "PositionID": position_id,
        "PositionTitle": title,
        "OrganizationName": "Example Agency",
        "QualificationSummary": "<p>Currently enrolled in a bachelor&#39;s program.</p><ul><li>Excel</li></ul>",
        "UserArea": {"Details": {
            "JobSummary": summary,
            "MajorDuties": duties if duties is not None else ["Clean datasets", "Prepare weekly reports"],
            "Education": "Bachelor's degree in progress.",
            "KeyRequirements": ["U.S. citizenship"],
        }},
    }


def page(*descriptors):
    return {"SearchResult": {"SearchResultItems": [{"MatchedObjectDescriptor": d} for d in descriptors]}}


def test_clean_handles_html_lists_and_none():
    assert fetch_postings.clean(None) == ""
    assert fetch_postings.clean(["Clean datasets", "", "Write <b>reports</b>"]) == "Clean datasets\nWrite reports"
    assert fetch_postings.clean("<p>One&nbsp;thing</p><p>Two &amp; three</p>") == "One thing\nTwo & three"


def test_posting_text_gathers_the_fields_in_order():
    text = fetch_postings.posting_text(descriptor())
    assert text.startswith("Student Trainee (Data)\n\nExample Agency")
    for part in ("Clean datasets", "Prepare weekly reports", "bachelor's program", "Excel", "U.S. citizenship"):
        assert part in text
    assert "<p>" not in text


def test_collect_skips_short_and_duplicate_postings_and_stops_at_target():
    pages = [
        page(
            descriptor("A1"),
            descriptor("A2"),  # same text as A1, posted again
            descriptor("B1", title="Tiny", duties=[], summary="short"),
            descriptor("C1", title="Recent Graduate (Analyst)"),
            descriptor("D1", title="Intern (Statistics)"),
        )
    ]
    postings, counts = fetch_postings.collect(pages, target=10)
    assert sorted(postings) == ["usajobs_A1", "usajobs_C1", "usajobs_D1"]
    assert counts == {"results": 5, "too_short": 1, "duplicate": 1, "kept": 3}
    limited, _ = fetch_postings.collect(pages, target=2)
    assert len(limited) == 2


def test_write_saves_one_txt_per_posting_and_a_manifest(tmp_path):
    postings, counts = fetch_postings.collect([page(descriptor("A1"), descriptor("C1", title="Other"))], 10)
    manifest_path = fetch_postings.write(postings, counts, tmp_path)
    assert sorted(p.name for p in tmp_path.glob("*.txt")) == ["usajobs_A1.txt", "usajobs_C1.txt"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["counts"]["kept"] == 2 and "terms-of-service" in manifest["terms"]
    assert len(train.load_postings(tmp_path)) == 2  # train.py reads these files, and ignores the manifest


def test_fetch_needs_a_key(monkeypatch):
    # Empty, not unset: main() loads .env, which never overrides a variable already set.
    monkeypatch.setenv("USAJOBS_API_KEY", "")
    monkeypatch.setenv("USAJOBS_EMAIL", "")
    with pytest.raises(SystemExit):
        fetch_postings.main([])


def test_compare_tfidf_scores_the_synthetic_cases_both_ways(tmp_path):
    jobs = [load_case(path)[0] for path in sorted(SYNTHETIC_DIR.glob("*.json"))]
    model = train.train(jobs, tmp_path / "tfidf.joblib")
    report = compare_tfidf.compare(joblib.load(model))
    assert len(report["cases"]) == 20
    for label in ("untrained", "trained"):
        assert 0 <= report[label]["mean_matched"] <= 1
        assert report[label]["mean_matched"] > report[label]["mean_mismatched"]
        assert -1 <= report[label]["youden_j"] <= 1


def test_compare_tfidf_needs_a_trained_model(tmp_path):
    with pytest.raises(SystemExit):
        compare_tfidf.main(["--model", str(tmp_path / "missing.joblib")])


# --- The Muse (M1, second source) ----------------------------------------

MUSE_BODY = "<p>Join our analytics team as an intern.</p><ul><li>Write SQL queries</li><li>Build dashboards</li></ul>" * 5


def muse_job(job_id=101, name="Data Analyst Intern", contents=MUSE_BODY, company="Example Co"):
    return {
        "id": job_id,
        "name": name,
        "contents": contents,
        "company": {"id": 7, "name": company},
        "levels": [{"name": "Internship", "short_name": "internship"}],
        "categories": [{"name": "Data and Analytics"}],
        "locations": [{"name": "Remote"}],
        "refs": {"landing_page": f"https://www.themuse.com/jobs/example/{job_id}"},
    }


def test_muse_posting_text_is_plain_text_with_header():
    text = fetch_postings.muse_posting_text(muse_job())
    assert text.startswith("Data Analyst Intern\n\nExample Co\n\nInternship\n\nData and Analytics")
    assert "Write SQL queries" in text and "<li>" not in text


def test_collect_muse_skips_short_and_duplicates_and_keeps_links():
    pages = [{"page": 0, "page_count": 1, "results": [
        muse_job(1), muse_job(2), muse_job(3, name="Tiny", contents="short"),
        muse_job(4, name="Marketing Coordinator"),
    ]}]
    postings, counts, links = fetch_postings.collect_muse(pages, target=10)
    assert sorted(postings) == ["muse_1", "muse_4"]
    assert counts == {"results": 4, "too_short": 1, "duplicate": 1, "kept": 2}
    assert links["muse_4"].endswith("/4")


def test_write_muse_uses_its_own_manifest(tmp_path):
    postings, counts, links = fetch_postings.collect_muse([{"results": [muse_job(1)]}], 10)
    path = fetch_postings.write(postings, counts, tmp_path, source="muse", links=links)
    assert path.name == "_manifest_muse.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert "themuse.com" in manifest["source"] and manifest["levels"] == ["Entry Level", "Internship"]
    assert manifest["links"]["muse_1"].startswith("https://")
    assert len(train.load_postings(tmp_path)) == 1


def test_muse_main_saves_pages_without_a_network(tmp_path, monkeypatch):
    pages = {0: {"page_count": 2, "results": [muse_job(1)]}, 1: {"page_count": 2, "results": [muse_job(2, name="Other")]}}
    monkeypatch.setattr(fetch_postings, "fetch_muse_page", lambda page, key="": pages[page])
    fetch_postings.main(["--source", "muse", "--out", str(tmp_path)])
    assert sorted(p.name for p in tmp_path.glob("*.txt")) == ["muse_1.txt", "muse_2.txt"]


def test_muse_main_exits_cleanly_when_refused(tmp_path, monkeypatch):
    def refuse(page, key=""):
        raise OSError("HTTP Error 403: Forbidden")
    monkeypatch.setattr(fetch_postings, "fetch_muse_page", refuse)
    with pytest.raises(SystemExit):
        fetch_postings.main(["--source", "muse", "--out", str(tmp_path)])
