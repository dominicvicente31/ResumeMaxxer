"""T1: score the rule-based parser on real-layout test resumes.

Run from the repo root:  python -m evaluation.score_parser [folder]

The folder (default data/resumes/) holds pairs: a resume file (.docx, .pdf or
.txt) and an answer file with the same name plus .expected.json, shaped like
Resume.to_dict() with each entry's bullets in "facts". Write the answer by
hand from the visible resume, not from the parser's output.

For each file it reports which fields the heuristic parser got right
(contact, each section's titles/organizations/dates, bullets, skills, other
sections), plus an overall share. Use the worst files to pick T2 fixes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from resume_maxxer import parser
from resume_maxxer.models import Resume

DEFAULT_DIR = Path(__file__).parent.parent / "data" / "resumes"


def _entries(resume: Resume, section: str) -> list[tuple]:
    return [(e.title, e.organization, e.dates, tuple(e.facts)) for e in getattr(resume, section)]


def compare(found: Resume, expected: Resume) -> dict[str, bool]:
    """Which fields the parser got right, compared with a hand-written answer file."""
    checks = {
        "name": found.contact.name == expected.contact.name,
        "email": found.contact.email == expected.contact.email,
        "phone": found.contact.phone == expected.contact.phone,
        "education": [(e.school, e.dates) for e in found.education]
        == [(e.school, e.dates) for e in expected.education],
        "skills": found.skills == expected.skills,
        "other_sections": [s.heading for s in found.other_sections]
        == [s.heading for s in expected.other_sections],
    }
    for section in ("experience", "projects"):
        f, e = _entries(found, section), _entries(expected, section)
        checks[f"{section}_headers"] = [x[:3] for x in f] == [x[:3] for x in e]
        checks[f"{section}_bullets"] = [x[3] for x in f] == [x[3] for x in e]
    return checks


def main(argv: list[str]) -> None:
    folder = Path(argv[0]) if argv else DEFAULT_DIR
    answers = sorted(folder.glob("*.expected.json"))
    if not answers:
        print(f"No *.expected.json answer files in {folder}. See this script's docstring.")
        return
    totals: dict[str, list[bool]] = {}
    for answer in answers:
        stem = answer.name[: -len(".expected.json")]
        files = [p for p in folder.glob(stem + ".*") if p.suffix.lstrip(".") in parser.SUPPORTED_EXTENSIONS]
        if not files:
            print(f"{stem}: no resume file next to the answer")
            continue
        try:
            text = parser.extract_text(files[0].name, files[0].read_bytes())
            checks = compare(parser.parse_resume_heuristic(text), Resume.from_dict(json.loads(answer.read_text(encoding="utf-8"))))
        except ValueError as error:
            print(f"{files[0].name}: could not read ({error})")
            continue
        for key, ok in checks.items():
            totals.setdefault(key, []).append(ok)
        wrong = [key for key, ok in checks.items() if not ok]
        print(f"{files[0].name}: {sum(checks.values())}/{len(checks)} right" + (f"; wrong: {', '.join(wrong)}" if wrong else ""))
    if totals:
        print("\nBy field:")
        for key, values in totals.items():
            print(f"  {key}: {sum(values)}/{len(values)}")
        overall = [v for values in totals.values() for v in values]
        print(f"Overall: {sum(overall) / len(overall):.0%} of fields right")


if __name__ == "__main__":
    main(sys.argv[1:])
