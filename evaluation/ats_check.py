"""T6: can a resume parser read our exported files back?

Run from the repo root:
  python -m evaluation.ats_check                       # our own reader (see below)
  python -m evaluation.ats_check --command "<cmd> {file}"   # any external parser
  python -m evaluation.ats_check --command "..." --formats pdf   # a PDF-only parser

Takes the 10 people in evaluation/parser_set (their answer files), exports
each to .docx and .pdf in both templates, reads every file back with a
parser, and checks the fields an applicant tracking system (ATS) fills in:
name, email, phone, skills, and each job's title, employer and dates.
Prints a table per format and template, and writes evaluation/ats_results.csv.

Readers:
- default ("rules"): our own text extraction plus the rule-based parser.
  It is NOT an independent ATS: it shows the files keep their text in
  reading order and in a shape a parser can split, nothing more.
- --command: any parser that takes a file path and prints JSON to stdout,
  shaped like {"name", "email", "phone", "skills": [...],
  "experience": [{"title", "organization", "dates"}]}, or "experience_text"
  (the Experience section as text) for a parser that doesn't split jobs.
  Missing keys count as wrong. evaluation/openresume/ wraps OpenResume's parser this way (PDF only):
  --formats pdf --command "node evaluation/openresume/openresume_parse.cjs {file}"
  evaluation/resume_parser/ wraps the resume-parser npm package (Word files):
  --formats docx --command "node evaluation/resume_parser/parse.js {file}"

Comparison is case-insensitive and ignores spaces and punctuation at the ends,
so "B.S." and "b.s" match but a missing or extra word does not.
"""

from __future__ import annotations

import argparse
import csv
import json
import shlex
import subprocess
import tempfile
from pathlib import Path

from resume_maxxer import docx_export, parser, pdf_export
from resume_maxxer.models import Resume

PARSER_SET = Path(__file__).parent / "parser_set"
RESULTS_PATH = Path(__file__).parent / "ats_results.csv"
FIELDS = ("name", "email", "phone", "skills", "job_titles", "employers", "job_dates")


def _norm(value: str) -> str:
    return " ".join(value.lower().split()).strip(" .,;:|-")


def read_with_rules(path: Path) -> dict:
    """Our own reader: extract the text and split it with the rule-based parser."""
    resume = parser.parse_resume_heuristic(parser.extract_text(path.name, path.read_bytes()))
    return {
        "name": resume.contact.name,
        "email": resume.contact.email,
        "phone": resume.contact.phone,
        "skills": resume.skills,
        "experience": [{"title": e.title, "organization": e.organization, "dates": e.dates} for e in resume.experience],
    }


def read_with_command(command: str):
    """A reader that runs `command` with {file} replaced by the path and reads JSON from stdout."""
    def read(path: Path) -> dict:
        args = [part.replace("{file}", str(path)) for part in shlex.split(command, posix=True)]
        result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False)
        # Some parsers print warnings before their answer: use the last line that is JSON.
        for line in reversed(result.stdout.splitlines()):
            try:
                found = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(found, dict):
                return found
        return {}
    return read


def _in_section(section: str, values: list[str]) -> bool:
    """Every value appears in the section text (case and spacing ignored)."""
    text = " ".join(section.lower().split())
    return all(" ".join(v.lower().split()) in text for v in values)


def check(found: dict, expected: Resume) -> dict[str, bool]:
    """Which ATS fields came back right.

    A parser that returns jobs (`experience`: title, organization, dates) is
    checked field by field. One that only returns the Experience section as
    text (`experience_text`) is checked more weakly: each job's title,
    employer and dates must land in that section, not elsewhere or nowhere.
    """
    fields = {
        "name": _norm(str(found.get("name", ""))) == _norm(expected.contact.name),
        "email": _norm(str(found.get("email", ""))) == _norm(expected.contact.email),
        "phone": _norm(str(found.get("phone", ""))) == _norm(expected.contact.phone),
        "skills": [_norm(str(s)) for s in found.get("skills") or []] == [_norm(s) for s in expected.skills],
    }
    if "experience" not in found and "experience_text" in found:
        section = str(found.get("experience_text") or "")
        return {**fields,
                "job_titles": _in_section(section, [e.title for e in expected.experience]),
                "employers": _in_section(section, [e.organization for e in expected.experience]),
                "job_dates": _in_section(section, [e.dates for e in expected.experience])}
    jobs = [j if isinstance(j, dict) else {} for j in found.get("experience") or []]
    column = lambda key: [_norm(str(j.get(key, ""))) for j in jobs]
    return {**fields,
            "job_titles": column("title") == [_norm(e.title) for e in expected.experience],
            "employers": column("organization") == [_norm(e.organization) for e in expected.experience],
            "job_dates": column("dates") == [_norm(e.dates) for e in expected.experience]}


FORMATS = ("docx", "pdf")


def run(read, folder: Path = PARSER_SET, formats: tuple[str, ...] = FORMATS) -> list[dict]:
    """Export every answer-file resume in each format and template, read it back, and check it."""
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for answer in sorted(folder.glob("*.expected.json")):
            person = answer.name[: -len(".expected.json")]
            expected = Resume.from_dict(json.loads(answer.read_text(encoding="utf-8")))
            for template in pdf_export.TEMPLATES:
                for fmt, build in (("docx", docx_export.build_docx), ("pdf", pdf_export.build_pdf)):
                    if fmt not in formats:
                        continue
                    path = Path(tmp) / f"{person}_{template}.{fmt}"
                    path.write_bytes(build(expected, template))
                    try:
                        found = read(path)
                    except Exception as error:  # a reader that crashes on a file gets every field wrong
                        found = {"error": str(error)}
                    rows.append({"person": person, "format": fmt, "template": template, **check(found, expected)})
    return rows


def summary(rows: list[dict]) -> dict:
    """Share of fields right per format and template, and per field."""
    out: dict = {}
    for fmt in ("docx", "pdf"):
        for template in pdf_export.TEMPLATES:
            group = [r for r in rows if r["format"] == fmt and r["template"] == template]
            if group:
                out[f"{fmt}/{template}"] = {field: sum(r[field] for r in group) / len(group) for field in FIELDS}
    return out


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description="Read exported resumes back with a parser (T6).")
    args.add_argument("--command", help='external parser, e.g. "node parse.js {file}"; prints JSON')
    args.add_argument("--formats", default=",".join(FORMATS), help="comma-separated, e.g. pdf for a PDF-only parser")
    options = args.parse_args(argv)
    formats = tuple(f.strip() for f in options.formats.split(",") if f.strip() in FORMATS)
    read = read_with_command(options.command) if options.command else read_with_rules
    rows = run(read, formats=formats)
    with RESULTS_PATH.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["person", "format", "template", *FIELDS])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Reader: {options.command or 'rules (our own extraction and rule-based parser; not an independent ATS)'}")
    print(f"{'file type':16}" + "".join(f"{field:>12}" for field in FIELDS))
    for key, shares in summary(rows).items():
        print(f"{key:16}" + "".join(f"{shares[field]:>12.0%}" for field in FIELDS))
    wrong = [f"{r['person']} {r['format']}/{r['template']}: {', '.join(k for k in FIELDS if not r[k])}" for r in rows if not all(r[k] for k in FIELDS)]
    if wrong:
        print("\nWrong fields:\n  " + "\n  ".join(wrong))
    print(f"\nPer-file results in {RESULTS_PATH}")


if __name__ == "__main__":
    main()
