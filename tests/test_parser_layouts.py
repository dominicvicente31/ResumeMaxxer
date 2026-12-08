"""T1/T2: the rule-based parser on common resume layouts. No network, no key."""

import json
from pathlib import Path

import pytest

from evaluation.score_parser import compare
from resume_maxxer import parser
from resume_maxxer.models import Resume

PARSER_SET = Path(__file__).parent.parent / "evaluation" / "parser_set"


@pytest.mark.parametrize("answer", sorted(PARSER_SET.glob("*.expected.json")), ids=lambda p: p.name.split(".")[0])
def test_every_layout_in_the_parser_set_parses_fully(answer):
    stem = answer.name[: -len(".expected.json")]
    resume_file = next(p for p in PARSER_SET.glob(stem + ".*") if p.suffix in (".docx", ".pdf", ".txt"))
    found = parser.parse_resume_heuristic(parser.extract_text(resume_file.name, resume_file.read_bytes()))
    checks = compare(found, Resume.from_dict(json.loads(answer.read_text(encoding="utf-8"))))
    assert all(checks.values()), [key for key, ok in checks.items() if not ok]


def test_parser_set_has_ten_layouts():
    assert len(list(PARSER_SET.glob("*.expected.json"))) == 10


def test_a_date_line_in_capitals_is_not_a_heading():
    resume = parser.parse_resume_heuristic(
        "Ann Lee\nEXPERIENCE\nLab Assistant, Biology Department\nSEPTEMBER 2025 - PRESENT\n• Prepared plates"
    )
    assert resume.other_sections == []
    entry = resume.experience[0]
    assert (entry.title, entry.dates, entry.facts) == ("Lab Assistant", "SEPTEMBER 2025 - PRESENT", ["Prepared plates"])


@pytest.mark.parametrize("heading", [
    "Apex Pumps / Manufacturing Intern",
    "Apex Pumps -- Manufacturing Intern",
    "Apex Pumps, Worcester, MA — Manufacturing Intern",
    "Apex Pumps   Worcester, MA\nManufacturing Intern   May 2025 - Aug 2025",
])
def test_employer_first_headings_are_swapped_and_locations_dropped(heading):
    resume = parser.parse_resume_heuristic(f"Ann Lee\nEXPERIENCE\n{heading}\n• Measured housings")
    entry = resume.experience[0]
    assert (entry.title, entry.organization) == ("Manufacturing Intern", "Apex Pumps")


def test_role_first_headings_are_left_alone():
    resume = parser.parse_resume_heuristic("Ann Lee\nPROJECTS\nSolar Car Team | Racing Club | Fall 2024\n• Built a bracket")
    entry = resume.projects[0]
    assert (entry.title, entry.organization, entry.dates) == ("Solar Car Team", "Racing Club", "Fall 2024")


@pytest.mark.parametrize("line", ["�Added unit tests", "Added unit tests", "●  Added unit tests", "➢ Added unit tests"])
def test_bullet_glyphs_without_a_space_still_count(line):
    resume = parser.parse_resume_heuristic(f"Ann Lee\nEXPERIENCE\nIntern, Pinecrest\n{line}")
    assert resume.experience[0].facts == ["Added unit tests"]


def test_a_bullet_that_wraps_onto_the_next_line_is_joined():
    resume = parser.parse_resume_heuristic(
        "Ann Lee\nEXPERIENCE\nIntern, Pinecrest\n• Added unit tests to a\nshipping-rate service\n• Fixed bugs"
    )
    assert resume.experience[0].facts == ["Added unit tests to a shipping-rate service", "Fixed bugs"]


def test_a_heading_glued_to_the_line_before_is_split():
    resume = parser.parse_resume_heuristic("Ann Lee\nContact\nann@example.com\n555-555-0100Education\nNorth College\nMay 2026Skills\nExcel")
    assert resume.contact.email == "ann@example.com" and resume.contact.phone == "555-555-0100"
    assert [(e.school, e.dates) for e in resume.education] == [("North College", "May 2026")]
    assert resume.skills == ["Excel"]


@pytest.mark.parametrize("lines, school, degree, dates", [
    (["Cascade State University — B.S. Biology", "JUNE 2027"], "Cascade State University", "B.S. Biology", "JUNE 2027"),
    (["2023 - 2027 Gulf Coast University, B.S. Chemical Engineering"], "Gulf Coast University", "B.S. Chemical Engineering", "2023 - 2027"),
    (["Hill University   Austin, TX", "B.S. Computer Engineering   Aug 2023 - May 2027"], "Hill University", "B.S. Computer Engineering", "Aug 2023 - May 2027"),
    (["Bayview College", "B.A. Economics", "Dec 2026"], "Bayview College", "B.A. Economics", "Dec 2026"),
    (["Central College, B.B.A. Management, 2026"], "Central College", "B.B.A. Management", "2026"),
])
def test_education_layouts(lines, school, degree, dates):
    resume = parser.parse_resume_heuristic("Ann Lee\nEDUCATION\n" + "\n".join(lines))
    assert [(e.school, e.degree, e.dates) for e in resume.education] == [(school, degree, dates)]


def test_skills_split_on_middle_dots():
    assert parser.parse_resume_heuristic("Ann Lee\nSKILLS\nSolidWorks · MATLAB · GD&T").skills == ["SolidWorks", "MATLAB", "GD&T"]


def test_right_aligned_dates_are_not_read_as_a_second_column():
    page = "\n".join([
        "                        ann.lee@example.edu | 512-555-0118 | github.com/annlee",
        "Hill University                                                       Austin, TX",
        "B.S. Computer Engineering                                     Aug 2023 - May 2027",
        "Pinecrest Logistics                                                   Austin, TX",
        "Software Engineering Intern                                   May 2025 - Aug 2025",
        "   • Added unit tests to a Python service",
        "Hill University                                                       Austin, TX",
        "Teaching Assistant                                            Jan 2025 - May 2025",
        "   • Graded labs",
        "Smart Plant Monitor | Embedded Systems class                            Fall 2024",
    ])
    assert parser._split_columns(page) == page


def test_a_real_second_column_is_still_split_without_cutting_words():
    left = ["Experience", "Social Media Intern", "Posted photos weekly", "Drafted captions", "Barista", "Opened the store", "Kept the case stocked", "Trained staff", "Closed on Sundays", "Cleaned machines"]
    right = ["Contact", "ann@example.com", "Education", "Bayside University", "Skills", "Canva", "Instagram", "Spanish", "Activities", "Newspaper"]
    page = "                    A centered header line that runs right across the middle\n"
    page += "\n".join(f"{l:<45}{r}" for l, r in zip(left, right))
    out = parser._split_columns(page).splitlines()
    assert out[0] == "A centered header line that runs right across the middle"
    assert out[1:] == left + right
