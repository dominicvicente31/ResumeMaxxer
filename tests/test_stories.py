"""Tests for stories added on the jason/all-areas branch: stand-in LLM,
usage tracking, judge, C++/C#/.NET tokens, fallback keywords, kept sections,
two-column PDFs, parse limits, and page count. No network or API key."""

import json
from io import BytesIO

import pytest
from docx import Document
from fpdf import FPDF

from resume_maxxer import evaluate as evaluate_module
from resume_maxxer import factcheck, llm, parser, pdf_export, similarity, standin
from resume_maxxer.models import Entry, Resume, Section

JOB = "Data analyst intern. Write SQL queries, build Tableau dashboards, and present findings to managers every week."
RESUME_TEXT = """Sam Rivera
sam@example.edu

EXPERIENCE
Student Assistant, University Library
• organized circulation records
• used Excel pivot tables

AWARDS
Dean's List, Fall 2024

Certifications
Google Data Analytics Certificate

SKILLS
SQL, Excel
"""


@pytest.fixture
def no_llm(monkeypatch):
    monkeypatch.delenv("RESUME_MAXXER_LLM", raising=False)
    monkeypatch.setattr(llm, "_has_key", lambda: False)


@pytest.fixture
def standin_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("RESUME_MAXXER_LLM", "standin")
    monkeypatch.setattr(standin, "REPLIES_PATH", tmp_path / "replies.json")
    monkeypatch.setattr(standin, "PENDING_PATH", tmp_path / "pending.json")
    return tmp_path


# --- stand-in provider ---


def test_standin_wins_over_a_key(monkeypatch):
    monkeypatch.setenv("RESUME_MAXXER_LLM", "standin")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-real-looking")
    assert llm.provider() == "standin"
    assert llm.is_configured()
    assert "not the Claude API" in llm._model()


def test_standin_records_pending_then_replays(standin_dir):
    entry = Entry(title="Tutor", facts=["taught python"])
    with pytest.raises(llm.LLMError, match="Stand-in mode"):
        llm.draft_bullets(entry)
    pending = json.loads((standin_dir / "pending.json").read_text(encoding="utf-8"))
    (key,) = pending
    assert "taught python" in pending[key]["prompt"]

    standin.add_reply(key, json.dumps({"bullets": ["Taught Python"]}))
    assert llm.draft_bullets(entry) == ["Taught Python"]
    assert json.loads((standin_dir / "pending.json").read_text(encoding="utf-8")) == {}


def test_standin_evaluation_is_labeled_and_counts_calls(standin_dir):
    evaluation, _ = evaluate_module.evaluate(RESUME_TEXT, JOB)
    assert evaluation["llmProvider"] == "standin"
    assert any("Stand-in mode" in warning for warning in evaluation["warnings"])
    assert evaluation["usage"]["calls"] == 0  # nothing recorded, every call fell back
    assert evaluation["alignment"]["score"] == llm.UNSCORABLE


def test_usage_counts_tokens(monkeypatch):
    def fake_complete(prompt, system=llm.SYSTEM_PROMPT, schema=None):
        llm._record_usage(100, 20)
        return json.dumps({"bullets": ["Taught Python"]})

    monkeypatch.setattr(llm, "is_configured", lambda: True)
    monkeypatch.setattr(llm, "_complete", fake_complete)
    with llm.track_usage() as usage:
        llm.revise_bullets(["taught python"])
        llm.revise_bullets(["taught java"])
    assert usage == {"calls": 2, "inputTokens": 200, "outputTokens": 40}


def test_cost_needs_prices(monkeypatch):
    usage = {"calls": 1, "inputTokens": 1_000_000, "outputTokens": 500_000}
    monkeypatch.delenv("RESUME_MAXXER_PRICE_INPUT", raising=False)
    assert llm.estimate_cost(usage) is None
    monkeypatch.setenv("RESUME_MAXXER_PRICE_INPUT", "2")
    monkeypatch.setenv("RESUME_MAXXER_PRICE_OUTPUT", "10")
    assert llm.estimate_cost(usage) == pytest.approx(7.0)


# --- judge (L4) ---


def test_judge_adds_word_level_claims(monkeypatch):
    monkeypatch.setattr(llm, "is_configured", lambda: True)
    monkeypatch.setattr(
        llm, "_complete", lambda *a, **k: json.dumps({"unsupported_claims": ["improving team efficiency"]})
    )
    bullet = "Organized records, improving team efficiency"
    facts = ["organized circulation records"]
    assert factcheck.unsupported_claims(bullet, facts) == []
    assert factcheck.unsupported_claims(bullet, facts, judge=True) == ["improving team efficiency"]


def test_judge_failure_keeps_rule_flags(monkeypatch):
    def fail(*args, **kwargs):
        raise llm.LLMError("down")

    monkeypatch.setattr(llm, "is_configured", lambda: True)
    monkeypatch.setattr(llm, "_complete", fail)
    assert factcheck.unsupported_claims("Built a Django site", ["made a website"], judge=True) == ["Django"]


# --- matching (M4, M5) ---


@pytest.mark.parametrize("skill", ["C++", "C#", ".NET", "Node.js", "ASP.NET"])
def test_special_skills_count(skill):
    assert similarity.match_score(f"Wrote {skill} services", f"{skill} developer") > 0.1
    assert similarity.missing_keywords("Python", f"Python and {skill}") == [skill]


def test_c_plus_plus_is_not_c_sharp():
    assert similarity.match_score("Wrote C# services", "C++ developer") == 0.0


def test_fallback_keywords_when_model_cannot_grade(no_llm):
    evaluation, _ = evaluate_module.evaluate(RESUME_TEXT, JOB)
    alignment = evaluation["alignment"]
    assert alignment["score"] == llm.UNSCORABLE
    assert alignment["missingKeywordsSource"] == "wording"
    assert "tableau" in alignment["missingKeywords"]


# --- kept sections (T3) ---


def test_unknown_sections_are_kept(no_llm):
    resume = parser.parse_resume(RESUME_TEXT)
    assert [s.heading for s in resume.other_sections] == ["Awards", "Certifications"]
    assert resume.other_sections[1].lines == ["Google Data Analytics Certificate"]
    assert resume.skills == ["SQL", "Excel"]


def test_kept_sections_are_exported_and_round_trip(no_llm):
    resume = parser.parse_resume(RESUME_TEXT)
    assert "Dean's List" in pdf_export.build_text(resume)
    from resume_maxxer import docx_export

    again = parser.parse_resume(parser.extract_text("r.docx", docx_export.build_docx(resume)))
    assert again.other_sections == resume.other_sections


def test_old_saved_resumes_still_load():
    data = Resume(skills=["SQL"]).to_dict()
    del data["other_sections"]
    assert Resume.from_dict(data).other_sections == []
    assert Resume.from_dict({**data, "other_sections": None}).other_sections == []


# --- PDFs (T2, T5, T8) ---


def _two_column_pdf() -> bytes:
    pdf = FPDF(format="Letter")
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)
    left = ["Sam Rivera", "sam@example.edu", "SKILLS", "Python, SQL", "Excel", "EDUCATION",
            "State University", "B.S. Statistics", "AWARDS", "Dean's List"]  # fmt: skip
    right = ["EXPERIENCE", "Data Intern, Acme Corp", "- Built weekly sales report",
             "- Cleaned 3 data sources", "Library Assistant", "- Shelved books daily", "PROJECTS",
             "Budget App", "- Wrote a Flask app", "- Used SQLite storage"]  # fmt: skip
    for row, (a, b) in enumerate(zip(left, right)):
        pdf.text(15, 20 + 6 * row, a)
        pdf.text(110, 20 + 6 * row, b)
    return bytes(pdf.output())


def test_two_column_pdf_reads_one_column_at_a_time():
    text = parser.extract_text("r.pdf", _two_column_pdf())
    lines = text.splitlines()
    assert lines.index("Dean's List") < lines.index("EXPERIENCE")
    resume = parser.parse_resume_heuristic(text)
    assert resume.experience[0].facts == ["Built weekly sales report", "Cleaned 3 data sources"]
    assert resume.skills == ["Python", "SQL", "Excel"]


def test_one_column_export_is_not_split(no_llm):
    resume = parser.parse_resume(RESUME_TEXT)
    text = parser.extract_text("r.pdf", pdf_export.build_pdf(resume))
    assert parser.parse_resume_heuristic(text).experience[0].facts == resume.experience[0].facts


def test_page_count_and_warning(no_llm):
    short = parser.parse_resume(RESUME_TEXT)
    assert pdf_export.page_count(short) == 1
    long = Resume(experience=[Entry(title=f"Job {i}", facts=["Did a thing"] * 8) for i in range(12)])
    assert pdf_export.page_count(long) > 1


def test_huge_text_file_is_refused_without_reading_it_all():
    class Huge:
        read_sizes = []

        def read(self, size=-1):
            self.read_sizes.append(size)
            return b"a" * (size if size > 0 else 10**9)

    with pytest.raises(ValueError, match="too long"):
        parser.extract_text("r.txt", Huge())
    assert Huge.read_sizes == [parser.MAX_TEXT_CHARS * 4 + 1]


def test_too_many_pdf_pages_is_refused():
    pdf = FPDF()
    for _ in range(parser.MAX_PDF_PAGES + 1):
        pdf.add_page()
    with pytest.raises(ValueError, match="pages"):
        parser.extract_text("r.pdf", bytes(pdf.output()))


def test_huge_docx_is_refused(monkeypatch):
    document = Document()
    document.add_paragraph("x" * 2000)
    buffer = BytesIO()
    document.save(buffer)
    monkeypatch.setattr(parser, "MAX_DOCX_XML_BYTES", 1000)
    with pytest.raises(ValueError, match="too long"):
        parser.extract_text("r.docx", buffer.getvalue())


def test_api_rejects_a_huge_txt_with_422(no_llm):
    from fastapi.testclient import TestClient

    from resume_maxxer import api

    client = TestClient(api.app)
    body = b"x" * (parser.MAX_TEXT_CHARS + 10)
    response = client.post(
        "/api/evaluate", data={"job_description": JOB}, files={"file": ("r.txt", body, "text/plain")}
    )
    assert response.status_code == 422
    assert "too long" in response.json()["detail"]


def test_section_dataclass_round_trips():
    resume = Resume(other_sections=[Section(heading="Awards", lines=["Dean's List"])])
    assert Resume.from_dict(resume.to_dict()) == resume
