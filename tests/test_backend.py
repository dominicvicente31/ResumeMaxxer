"""Tests for the API backend: alignment grading, the evaluation pipeline,
and the (stateless) HTTP routes. No network or API key needed."""

import json

import pytest
from fastapi.testclient import TestClient

from evaluation import run_eval
from resume_maxxer import api, llm
from resume_maxxer.evaluate import evaluate

JOB = "Data analyst intern. Write SQL queries, build Tableau dashboards, and present findings to managers every week."
RESUME_TEXT = """Sam Rivera
sam@example.edu

EXPERIENCE
Student Assistant, University Library
• organized circulation records
• used Excel pivot tables

SKILLS
SQL, Excel
"""

ALIGNMENT_REPLY = {
    "scorable": True,
    "score": 72,
    "matched_keywords": ["SQL", "Excel"],
    "missing_keywords": ["Tableau"],
    "summary": "Good SQL basics; no dashboard work shown.",
}


@pytest.fixture
def no_llm(monkeypatch):
    monkeypatch.setattr(llm, "is_configured", lambda: False)


@pytest.fixture
def fake_llm(monkeypatch):
    """Answers each prompt type with a canned reply, chosen by its schema."""
    replies = {"alignment": json.dumps(ALIGNMENT_REPLY)}

    def fake_complete(prompt, system=llm.SYSTEM_PROMPT, schema=None):
        if schema is llm._ALIGNMENT_SCHEMA:
            return replies["alignment"]
        if schema is llm._BULLETS_SCHEMA:
            return json.dumps({"bullets": ["Organized 2 years of records", "Built Excel pivot tables"]})
        if schema is llm._RESUME_SCHEMA:
            raise llm.LLMError("force the heuristic parser")
        return "- Add numbers."

    monkeypatch.setattr(llm, "is_configured", lambda: True)
    monkeypatch.setattr(llm, "_complete", fake_complete)
    return replies


# --- alignment grading ---


def test_alignment_score_from_model(fake_llm):
    result = llm.score_alignment(RESUME_TEXT, JOB)
    assert result["score"] == 72
    assert result["band"] == "Strong"
    assert result["missingKeywords"] == ["Tableau"]


def test_alignment_is_minus_one_without_key(no_llm):
    assert llm.score_alignment(RESUME_TEXT, JOB)["score"] == llm.UNSCORABLE


def test_alignment_is_minus_one_for_short_job_description(fake_llm):
    result = llm.score_alignment(RESUME_TEXT, "Intern wanted.")
    assert result["score"] == llm.UNSCORABLE
    assert "100 characters" in result["summary"]


@pytest.mark.parametrize(
    "reply",
    [
        json.dumps({**ALIGNMENT_REPLY, "scorable": False, "score": -1, "summary": "Not a resume."}),
        "not json",
        json.dumps({"score": 50}),
    ],
)
def test_alignment_is_minus_one_when_model_cannot_grade(fake_llm, reply):
    fake_llm["alignment"] = reply
    assert llm.score_alignment(RESUME_TEXT, JOB)["score"] == llm.UNSCORABLE


def test_alignment_is_minus_one_on_llm_error(fake_llm, monkeypatch):
    def failing(*args, **kwargs):
        raise llm.LLMError("rate limited")

    monkeypatch.setattr(llm, "_complete", failing)
    result = llm.score_alignment(RESUME_TEXT, JOB)
    assert result["score"] == llm.UNSCORABLE and "rate limited" in result["summary"]


def test_placeholder_key_does_not_count_as_configured(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", llm.PLACEHOLDER_KEY)
    assert not llm.is_configured()


# --- pipeline ---


def test_evaluate_without_llm_still_scores(no_llm):
    evaluation, resume = evaluate(RESUME_TEXT, JOB)
    assert evaluation["alignment"]["score"] == llm.UNSCORABLE
    assert 0 <= evaluation["wordingMatch"]["score"] <= 1
    assert evaluation["entries"][0]["bullets"][0]["original"] == "organized circulation records"
    assert any("API key" in w for w in evaluation["warnings"])


def test_evaluate_flags_invented_numbers(fake_llm):
    evaluation, _ = evaluate(RESUME_TEXT, JOB)
    bullets = evaluation["entries"][0]["bullets"]
    assert bullets[0]["revised"] == "Organized 2 years of records"
    assert "2" in bullets[0]["flags"]
    assert evaluation["alignment"]["score"] == 72


def test_evaluate_rejects_short_job_description(no_llm):
    with pytest.raises(ValueError, match="100 characters"):
        evaluate(RESUME_TEXT, "too short")


def test_run_eval_summary_skips_unscorable_alignment():
    rows = [
        {"case": "a", "alignment_after": 80, "clarity_after": 0.5},
        {"case": "b", "alignment_after": -1, "clarity_after": 1.0},
    ]
    assert run_eval.summarize(rows) == {"alignment_after": 80, "clarity_after": 0.75}


# --- HTTP API ---


@pytest.fixture
def client(no_llm):
    return TestClient(api.app)


def upload(client, name="resume.txt", data=RESUME_TEXT.encode(), job=JOB, **form):
    return client.post(
        "/api/evaluate", files={"file": (name, data)}, data={"job_description": job, **form}
    )


def test_api_evaluate_returns_everything_the_browser_stores(client):
    response = upload(client)
    assert response.status_code == 200
    body = response.json()
    assert body["fileName"] == "resume.txt"
    assert body["resumeText"] == RESUME_TEXT
    assert body["revisedResume"]["experience"][0]["facts"] == [
        "organized circulation records", "used Excel pivot tables",
    ]  # fmt: skip
    assert "alignment" in body["evaluation"]


def test_api_reevaluates_saved_resume_text(client):
    response = client.post(
        "/api/evaluate",
        data={"job_description": JOB, "resume_text": RESUME_TEXT, "file_name": "primary.docx"},
    )
    assert response.status_code == 200
    assert response.json()["fileName"] == "primary.docx"


def test_api_needs_a_file_or_text(client):
    assert client.post("/api/evaluate", data={"job_description": JOB}).status_code == 422


def test_api_rejects_bad_file_with_422(client):
    assert upload(client, name="resume.png").status_code == 422
    assert upload(client, data=b"   ").status_code == 422


def test_api_rejects_short_job_description_with_400(client):
    assert upload(client, job="short").status_code == 400


def test_api_builds_docx_from_revised_resume(client):
    revised = upload(client).json()["revisedResume"]
    response = client.post("/api/docx", json={"resume": revised})
    assert response.status_code == 200 and response.content[:2] == b"PK"
    assert client.post("/api/docx", json={"resume": {"contact": "bad"}}).status_code == 400


def test_api_status_never_returns_the_key(client):
    body = client.get("/api/status").json()
    assert body["minJobDescriptionChars"] == 100
    assert not any("key" in field.lower() for field in body)


def test_api_allows_the_vite_dev_origin(client):
    response = client.get("/api/status", headers={"Origin": "http://localhost:5173"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_api_upload_limit_is_5_gb():
    assert api.MAX_UPLOAD_BYTES == 5 * 1024**3


# --- per-bullet review (W2, W3) ---


def test_evaluate_includes_clarity_issues_and_entry_facts(no_llm):
    evaluation, _ = evaluate(RESUME_TEXT, JOB)
    entry = evaluation["entries"][0]
    assert entry["facts"] == ["organized circulation records", "used Excel pivot tables"]
    assert "University Library" in entry["context"]
    bullet = entry["bullets"][0]
    assert "not quantified" in bullet["issues"]
    assert bullet["originalIssues"] == bullet["issues"]  # unchanged without a key


def test_api_check_bullet_flags_and_issues(client):
    body = client.post(
        "/api/check-bullet",
        json={"bullet": "Organized 500 records in Salesforce", "facts": ["organized records"]},
    ).json()
    assert set(body["flags"]) == {"500", "Salesforce"}
    assert "not quantified" not in body["issues"]


def test_api_regenerate_needs_a_key(client):
    response = client.post("/api/regenerate-bullet", json={"original": "helped fix bugs"})
    assert response.status_code == 503


def test_api_regenerate_returns_checked_rewrite(fake_llm):
    response = TestClient(api.app).post(
        "/api/regenerate-bullet",
        json={"original": "organized records", "facts": ["organized records"], "job_description": JOB},
    )
    body = response.json()
    assert response.status_code == 200
    assert body["revised"] == "Organized 2 years of records"
    assert "2" in body["flags"]


# --- streamed progress, exports, regenerate wording ---


def test_evaluate_reports_progress_in_order(no_llm):
    calls = []
    evaluate(RESUME_TEXT, JOB, on_progress=lambda done, total, label: calls.append((done, total, label)))
    assert calls[0] == (0, 5, "Grading alignment with the job")
    assert any(label.startswith("Rewriting Student Assistant") for _, _, label in calls)
    assert calls[-1][0] == calls[-1][1] and calls[-1][2] == "Done"
    assert [done for done, _, _ in calls] == sorted(done for done, _, _ in calls)


def test_api_streams_progress_then_result(client):
    response = upload(client, stream="true")
    assert response.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in response.text.splitlines()]
    assert {e["type"] for e in events[:-1]} == {"progress"}
    assert events[-1]["type"] == "result" and events[-1]["fileName"] == "resume.txt"
    assert events[-2]["done"] == events[-2]["total"]


def test_api_stream_still_rejects_bad_input_up_front(client):
    assert upload(client, job="short", stream="true").status_code == 400
    assert upload(client, name="photo.png", stream="true").status_code == 422


@pytest.mark.parametrize(
    ("fmt", "starts_with", "media"),
    [("pdf", b"%PDF", "application/pdf"), ("docx", b"PK", "officedocument"), ("txt", b"Sam Rivera", "text/plain")],
)
def test_api_exports_each_format(client, fmt, starts_with, media):
    revised = upload(client).json()["revisedResume"]
    response = client.post(f"/api/export/{fmt}", json={"resume": revised})
    assert response.status_code == 200
    assert response.content.startswith(starts_with)
    assert media in response.headers["content-type"]


def test_api_export_unknown_format_is_404(client):
    assert client.post("/api/export/rtf", json={"resume": {}}).status_code == 404


def test_pdf_handles_typographic_characters():
    from resume_maxxer import pdf_export
    from resume_maxxer.models import Contact, Entry, Resume

    resume = Resume(
        contact=Contact(name="José Núñez"),
        experience=[Entry(title="Tutor", bullets=["Taught “intro” Python — 3 sections • weekly"])],
    )
    assert pdf_export.build_pdf(resume).startswith(b"%PDF")
    assert "Taught “intro” Python" in pdf_export.build_text(resume)


def test_regenerate_asks_for_different_wording(fake_llm, monkeypatch):
    prompts = []
    original = llm._complete

    def spy(prompt, system=llm.SYSTEM_PROMPT, schema=None):
        prompts.append(prompt)
        return original(prompt, system, schema)

    monkeypatch.setattr(llm, "_complete", spy)
    TestClient(api.app).post(
        "/api/regenerate-bullet",
        json={"original": "organized records", "avoid": ["Organized 2 years of records"]},
    )
    assert "Do not reuse the wording" in prompts[0]
    assert "Organized 2 years of records" in prompts[0]


def test_txt_line_endings_are_normalized():
    """A .txt saved on Windows reads the same as one saved on macOS/Linux."""
    from resume_maxxer import parser

    unix = parser.extract_text("r.txt", b"Jordan Lee\nEXPERIENCE\n- organized records\n")
    windows = parser.extract_text("r.txt", b"Jordan Lee\r\nEXPERIENCE\r\n- organized records\r\n")
    assert windows == unix and "\r" not in windows


def test_empty_cors_setting_falls_back_to_the_default(monkeypatch):
    """A .env copied from .env.example has RESUME_MAXXER_CORS= (empty)."""
    import importlib

    monkeypatch.setenv("RESUME_MAXXER_CORS", "")
    fresh = importlib.reload(api)
    try:
        response = TestClient(fresh.app).get("/api/status", headers={"Origin": "http://localhost:5173"})
        assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
    finally:
        monkeypatch.delenv("RESUME_MAXXER_CORS")
        importlib.reload(api)


def test_claude_api_errors_reach_the_student_in_plain_words(monkeypatch):
    """W5: the raw API error goes to the server log; the student sees a plain sentence."""
    import anthropic
    import httpx

    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx.Response(500, request=request)
    raw = '{"type":"error","error":{"type":"api_error","message":"Internal server error"}}'

    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.messages = self
            self.beta = self

        def create(self, **kwargs):
            raise anthropic.InternalServerError(raw, response=response, body=None)

    monkeypatch.delenv("RESUME_MAXXER_LLM", raising=False)
    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    with pytest.raises(llm.LLMError) as info:
        llm._complete("hello")
    message = str(info.value)
    assert message == "The AI model returned an error (code 500). Try again in a minute."
    assert "{" not in message and "LLM" not in message


DRAFT_ANSWERS = {
    "contact": {"name": "Sam Rivera", "email": "sam@example.edu", "phone": "", "links": []},
    "education": [{"school": "North Valley University", "degree": "B.S. Biology", "dates": "2027", "details": ""}],
    "experience": [
        {"title": "Lab Assistant", "organization": "Biology Dept", "dates": "2025", "facts": ["cleaned glassware", "logged samples"]}
    ],
    "projects": [],
    "skills": ["Excel"],
}


def test_draft_builds_a_resume_from_answers(fake_llm):
    """W8: facts become bullets through the model, each with fact and clarity checks."""
    response = TestClient(api.app).post("/api/draft", json={"resume": DRAFT_ANSWERS, "job_description": ""})
    assert response.status_code == 200
    body = response.json()
    assert body["resume"]["contact"]["name"] == "Sam Rivera"
    entry = body["entries"][0]
    assert entry["section"] == "Experience" and entry["bullets"]
    assert {"text", "flags", "issues"} <= set(entry["bullets"][0])
    assert body["resume"]["experience"][0]["bullets"] == [b["text"] for b in entry["bullets"]]
    # The drafted resume exports as a PDF.
    pdf = TestClient(api.app).post("/api/export/pdf", json={"resume": body["resume"]})
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


def test_draft_without_a_key_keeps_the_facts(no_llm):
    response = TestClient(api.app).post("/api/draft", json={"resume": DRAFT_ANSWERS})
    assert response.status_code == 200
    body = response.json()
    assert body["resume"]["experience"][0]["bullets"] == ["cleaned glassware", "logged samples"]
    assert any("No Anthropic API key" in w for w in body["warnings"])


def test_draft_rejects_answers_with_no_name_or_facts():
    answers = {**DRAFT_ANSWERS, "contact": {"name": " "}, "experience": [{"title": "", "facts": []}]}
    response = TestClient(api.app).post("/api/draft", json={"resume": answers})
    assert response.status_code == 400
    assert "full name" in response.json()["detail"] and "at least one" in response.json()["detail"]
