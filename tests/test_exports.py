"""T4-T7: export templates, the Unicode font, page breaks, and reading the files back. No key."""

import copy
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfReader

from evaluation import ats_check
from resume_maxxer import api, docx_export, parser, pdf_export
from resume_maxxer.models import Entry

DEMO = Path(__file__).parent.parent / "demo" / "jordan_lee_resume.txt"


@pytest.fixture
def resume():
    return parser.parse_resume_heuristic(DEMO.read_text(encoding="utf-8"))


def pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(BytesIO(data)).pages)


@pytest.mark.parametrize("template", pdf_export.TEMPLATES)
def test_pdf_text_reads_in_order_with_real_bullets(resume, template):
    text = pdf_text(pdf_export.build_pdf(resume, template))
    lines = text.splitlines()
    assert "North Valley University May 2028" in lines  # heading before its dates, on one line
    assert "• organized circulation records" in lines
    assert "�" not in text


def zlib_text(pdf: bytes) -> bytes:
    """The PDF's page content streams, uncompressed."""
    import re
    import zlib
    out = b""
    for stream in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", pdf, re.S):
        try:
            out += zlib.decompress(stream)
        except zlib.error:
            pass
    return out


def test_templates_differ_where_they_should(resume):
    classic = pdf_text(pdf_export.build_pdf(resume, "classic")).splitlines()
    modern = pdf_text(pdf_export.build_pdf(resume, "modern")).splitlines()
    for lines in (classic, modern):
        # T6: bold capital headings, and role and employer on separate lines, in both looks
        assert "EXPERIENCE" in lines
        assert "Student Assistant Sep 2025 - Present" in lines and "University Library" in lines
    navy = b"0.1216 0.2275 0.3725 rg"  # modern's accent colour, as fpdf writes it
    raw = {t: zlib_text(pdf_export.build_pdf(resume, t)) for t in ("classic", "modern")}
    assert navy in raw["modern"] and navy not in raw["classic"]


def test_unknown_template_is_refused(resume):
    with pytest.raises(ValueError):
        pdf_export.build_pdf(resume, "fancy")
    with pytest.raises(ValueError):
        docx_export.build_docx(resume, "fancy")
    assert pdf_export.check_template(None) == "classic" and pdf_export.check_template("MODERN") == "modern"


def test_unicode_names_print_with_the_bundled_font(resume):
    assert not pdf_export.needs_unicode_font(resume)
    named = copy.deepcopy(resume)
    named.contact.name = "Zoë Łukasiewicz-Петрова"
    named.experience[0].facts[0] = "Translated guides into Ελληνικά"
    assert pdf_export.needs_unicode_font(named)
    for template in pdf_export.TEMPLATES:
        text = pdf_text(pdf_export.build_pdf(named, template))
        assert "Zoë Łukasiewicz-Петрова" in text and "Ελληνικά" in text and "?" not in text


def test_smart_quotes_alone_do_not_switch_fonts(resume):
    quoted = copy.deepcopy(resume)
    quoted.experience[0].facts[0] = "Wrote the “how to” page – twice"
    assert not pdf_export.needs_unicode_font(quoted)
    assert 'Wrote the "how to" page - twice' in pdf_text(pdf_export.build_pdf(quoted))


def test_a_section_heading_is_not_left_alone_at_the_bottom_of_a_page(resume):
    long = copy.deepcopy(resume)
    extra = Entry(title="Peer Mentor", organization="First-Year Program", dates="2024 - 2025",
                  facts=["Met weekly with six first-year students to talk through course planning and campus resources"] * 3)
    for count in range(4, 14):
        long.experience = resume.experience + [copy.deepcopy(extra) for _ in range(count)]
        for template in pdf_export.TEMPLATES:
            pages = [page.extract_text().splitlines() for page in PdfReader(BytesIO(pdf_export.build_pdf(long, template))).pages]
            for page in pages[:-1]:
                assert page[-1].upper() not in {"EDUCATION", "EXPERIENCE", "PROJECTS", "SKILLS"}, (count, template, page[-1])


@pytest.mark.parametrize("template", pdf_export.TEMPLATES)
def test_docx_polish(resume, template):
    doc = Document(BytesIO(docx_export.build_docx(resume, template)))
    assert doc.core_properties.title == "Jordan Lee - Resume" and doc.core_properties.author == "Jordan Lee"
    assert doc.styles["Normal"].font.size.pt == 10.5
    headings = [p for p in doc.paragraphs if p.text.lower() in {"education", "experience", "projects", "skills"}]
    assert len(headings) == 4 and all(p.paragraph_format.keep_with_next for p in headings)
    assert [p.text for p in doc.paragraphs if p.style.name == "List Bullet"][0] == "organized circulation records"
    assert not doc.tables  # one column of paragraphs, for applicant tracking systems


def test_docx_and_pdf_share_the_line_height():
    doc = Document(BytesIO(docx_export.build_docx(parser.parse_resume_heuristic("Ann Lee\nSKILLS\nExcel"))))
    assert round(doc.styles["Normal"].paragraph_format.line_spacing.mm, 1) == pdf_export.LINE_MM


@pytest.mark.parametrize("fmt", ["pdf", "docx"])
def test_api_export_takes_a_template(resume, fmt):
    client = TestClient(api.app)
    body = {"resume": resume.to_dict()}
    classic = client.post(f"/api/export/{fmt}", json=body)
    modern = client.post(f"/api/export/{fmt}", json={**body, "template": "modern"})
    assert classic.status_code == modern.status_code == 200
    assert classic.content != modern.content
    assert client.post(f"/api/export/{fmt}", json={**body, "template": "fancy"}).status_code == 400


def test_text_export_ignores_the_template(resume):
    client = TestClient(api.app)
    body = {"resume": resume.to_dict()}
    assert client.post("/api/export/txt", json=body).text == client.post("/api/export/txt", json={**body, "template": "modern"}).text


def test_ats_check_reads_every_export_back():
    rows = ats_check.run(ats_check.read_with_rules)
    assert len(rows) == 10 * 2 * 2
    assert all(all(row[field] for field in ats_check.FIELDS) for row in rows)


def test_ats_check_command_reader_counts_bad_output_as_wrong(tmp_path):
    script = tmp_path / "fake_parser.py"
    script.write_text('import json, sys\nprint(json.dumps({"name": "Nobody", "skills": []}))\n', encoding="utf-8")
    import sys
    read = ats_check.read_with_command(f'"{sys.executable}" "{script}" {{file}}')
    rows = ats_check.run(read)
    assert not any(row["name"] for row in rows)


def test_ats_check_section_text_mode():
    """A parser that only returns the Experience section as text is checked section by section."""
    from evaluation import ats_check
    from resume_maxxer.models import Contact, Entry, Resume

    expected = Resume(contact=Contact(name="Ana Diaz", email="ana@example.edu", phone="555-123-4567"),
                      experience=[Entry(title="Tutor", organization="Learning Center", dates="2025")], skills=["Python"])
    found = {"name": "Ana Diaz", "email": "ana@example.edu", "phone": "", "skills": ["Python"],
             "experience_text": "Tutor 2025\nLearning Center\nhelped students"}
    result = ats_check.check(found, expected)
    assert result["job_titles"] and result["employers"] and result["job_dates"] and not result["phone"]
    assert not ats_check.check({**found, "experience_text": "Learning Center"}, expected)["job_titles"]
