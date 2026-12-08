"""T1: build the parser test set: 10 resumes in real-world layouts, with answer files.

Run from the repo root:  python -m evaluation.parser_set.make_parser_set
Then score the parser:   python -m evaluation.score_parser evaluation/parser_set

Each resume is a made-up person rendered the way a common template lays it out:
Word (classic, table header, two-column table), Google Docs (heading styles,
"modern" with typed bullets), Overleaf/LaTeX (Jake's-resume style, two-column,
moderncv-style dates in the margin), a Word "Save as PDF" export, and plain text.
The people, schools and employers are invented; any match with a real person is
accidental.

The answer file (`<name>.expected.json`) is written from the same content that
is printed on the page, by these rules, never from the parser's output:
- title is the role (or project name), organization the employer (or course);
  a printed location is not part of either
- dates as printed
- facts are the bullets as printed, without the bullet marker
- skills are the individual items, without group labels such as "Languages:"
- other_sections are the extra sections in page order

The three LaTeX resumes need pdflatex (TinyTeX or MiKTeX). Their .tex sources
and PDFs are committed, so the set can be scored without LaTeX installed;
pass --skip-latex to rebuild only the rest.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from fpdf import FPDF

HERE = Path(__file__).parent

# --- the people ------------------------------------------------------------

PEOPLE = {
    "word_classic": {
        "name": "Maya Okafor", "email": "maya.okafor@example.edu", "phone": "(619) 555-0141",
        "links": ["linkedin.com/in/mayaokafor-demo"],
        "education": [{"school": "Harbor State University", "degree": "B.S. Computer Science", "dates": "May 2027", "details": "GPA 3.6; Data Structures, Databases"}],
        "experience": [
            {"title": "IT Help Desk Assistant", "org": "Harbor State University", "dates": "Sep 2025 - Present", "loc": "San Diego, CA",
             "bullets": ["Resolved password and Wi-Fi tickets for students and staff", "Imaged 30 lab laptops before the fall term", "Wrote a how-to page for connecting printers"]},
            {"title": "Cashier", "org": "Sunrise Market", "dates": "Jun 2024 - Aug 2025", "loc": "Chula Vista, CA",
             "bullets": ["Handled cash and card payments during evening shifts", "Trained two new cashiers on the register"]},
        ],
        "projects": [{"title": "Course Planner", "org": "Software Engineering class", "dates": "Spring 2026", "bullets": ["Built a React page that checks prerequisites", "Stored course data in SQLite"]}],
        "skills": ["Python", "Java", "SQL", "React", "Git"],
        "other": [{"heading": "Awards", "lines": ["Dean's List, Fall 2025"]}],
    },
    "word_table": {
        "name": "Daniel Reyes", "email": "dreyes.demo@example.com", "phone": "415-555-0172", "links": [],
        "education": [{"school": "Bayview College", "degree": "B.A. Economics", "dates": "Dec 2026", "details": "Minor in Statistics"}],
        "experience": [
            {"title": "Finance Intern", "org": "Coastline Credit Union", "dates": "Jun 2025 - Aug 2025", "loc": "Oakland, CA",
             "bullets": ["Reconciled monthly branch expense reports in Excel", "Prepared slides summarizing loan volume for the branch manager"]},
            {"title": "Peer Tutor", "org": "Bayview College Learning Center", "dates": "Jan 2024 - May 2025", "loc": "San Francisco, CA",
             "bullets": ["Tutored introductory microeconomics twice a week", "Held review sessions before midterms"]},
        ],
        "projects": [],
        "skills": ["Excel", "Stata", "PowerPoint", "Financial modeling"],
        "other": [],
    },
    "word_twocol": {
        "name": "Priya Natarajan", "email": "priya.n.demo@example.edu", "phone": "312-555-0190",
        "links": ["github.com/priyan-demo"],
        "education": [{"school": "Lakeshore University", "degree": "B.S. Data Science", "dates": "May 2028", "details": ""}],
        "experience": [
            {"title": "Research Assistant", "org": "Urban Mobility Lab", "dates": "Jan 2026 - Present", "loc": "Chicago, IL",
             "bullets": ["Cleaned bike-share trip data with pandas", "Made weekly charts of station usage for the lab meeting"]},
        ],
        "projects": [
            {"title": "Transit Delay Dashboard", "org": "Personal project", "dates": "Summer 2025", "bullets": ["Pulled train arrival data from a public feed", "Built a Streamlit dashboard of late trains by line"]},
            {"title": "Spam Classifier", "org": "Machine Learning class", "dates": "Fall 2025", "bullets": ["Trained a logistic regression model on 5,000 emails"]},
        ],
        "skills": ["Python", "pandas", "scikit-learn", "Tableau", "SQL"],
        "other": [{"heading": "Languages", "lines": ["English, Tamil, Spanish (basic)"]}],
    },
    "gdocs_headings": {
        "name": "Elena Petrova", "email": "elena.petrova.demo@example.com", "phone": "(206) 555-0123", "links": [],
        "education": [{"school": "Cascade State University", "degree": "B.S. Biology", "dates": "June 2027", "details": ""}],
        "experience": [
            {"title": "Lab Assistant", "org": "Cascade State Biology Department", "dates": "September 2025 - Present", "loc": "Seattle, WA",
             "bullets": ["Prepared agar plates for three microbiology sections", "Logged freezer temperatures every morning"]},
            {"title": "Camp Counselor", "org": "Evergreen Day Camp", "dates": "June 2024 - August 2024", "loc": "Tacoma, WA",
             "bullets": ["Led nature walks for groups of 12 children", "Wrote daily activity notes for parents"]},
        ],
        "projects": [],
        "skills": ["Pipetting", "Microscopy", "Excel", "R"],
        "other": [{"heading": "Certifications", "lines": ["CPR and First Aid, American Heart Association, 2024"]}],
    },
    "gdocs_modern": {
        "name": "Marcus Lee", "email": "marcus.lee.demo@example.edu", "phone": "617-555-0155",
        "links": ["marcuslee-demo.dev"],
        "education": [{"school": "Northgate Institute of Technology", "degree": "B.S. Mechanical Engineering", "dates": "May 2026", "details": ""}],
        "experience": [
            {"title": "Manufacturing Intern", "org": "Apex Pumps", "dates": "May 2025 - Aug 2025", "loc": "Worcester, MA",
             "bullets": ["Measured pump housings with calipers and logged results", "Updated two SolidWorks drawings after design changes"]},
        ],
        "projects": [
            {"title": "Solar Car Team", "org": "Northgate Racing Club", "dates": "Sep 2023 - Present", "bullets": ["Designed a battery box bracket in SolidWorks", "Machined aluminum parts on a manual mill"]},
        ],
        "skills": ["SolidWorks", "MATLAB", "3D printing", "GD&T"],
        "other": [],
    },
    "overleaf_jake": {
        "name": "Aiden Brooks", "email": "aiden.brooks.demo@example.edu", "phone": "512-555-0118",
        "links": ["github.com/aidenbrooks-demo"],
        "education": [{"school": "Hill Country University", "degree": "B.S. Computer Engineering", "dates": "Aug 2023 - May 2027", "details": ""}],
        "experience": [
            {"title": "Software Engineering Intern", "org": "Pinecrest Logistics", "dates": "May 2025 - Aug 2025", "loc": "Austin, TX",
             "bullets": ["Added unit tests to a Python shipping-rate service", "Fixed date bugs in a nightly report job"]},
            {"title": "Teaching Assistant", "org": "Hill Country University", "dates": "Jan 2025 - May 2025", "loc": "Austin, TX",
             "bullets": ["Graded C programming labs for 40 students", "Held weekly office hours"]},
        ],
        "projects": [{"title": "Smart Plant Monitor", "org": "Embedded Systems class", "dates": "Fall 2024", "bullets": ["Read soil moisture with an Arduino sensor", "Sent readings to a phone over Bluetooth"]}],
        "skills": ["C", "C++", "Python", "Linux", "Arduino"],
        "other": [],
    },
    "overleaf_twocol": {
        "name": "Sofia Martinez", "email": "sofia.m.demo@example.com", "phone": "305-555-0164", "links": [],
        "education": [{"school": "Bayside University", "degree": "B.A. Communication", "dates": "May 2026", "details": ""}],
        "experience": [
            {"title": "Social Media Intern", "org": "Coral Arts Center", "dates": "Jan 2025 - May 2025", "loc": "Miami, FL",
             "bullets": ["Posted event photos to Instagram three times a week", "Drafted captions for the spring gallery show"]},
            {"title": "Barista", "org": "Palm Street Coffee", "dates": "Aug 2023 - Dec 2024", "loc": "Miami, FL",
             "bullets": ["Opened the store on weekends", "Kept the pastry case stocked"]},
        ],
        "projects": [],
        "skills": ["Canva", "Instagram", "Copywriting", "Spanish"],
        "other": [{"heading": "Activities", "lines": ["Student newspaper, staff writer"]}],
    },
    "word_export": {
        "name": "Jordan Kim", "email": "jordan.kim.demo@example.edu", "phone": "(773) 555-0107", "links": [],
        "education": [{"school": "Midway University", "degree": "B.S. Nursing", "dates": "May 2027", "details": ""}],
        "experience": [
            {"title": "Patient Care Technician", "org": "Lakeview General Hospital", "dates": "Jun. 2025 - Present", "loc": "Chicago, IL",
             "bullets": ["Recorded vital signs for patients on a medical floor", "Helped patients walk after surgery"]},
            {"title": "Volunteer", "org": "Northside Food Pantry", "dates": "Sep. 2023 - May 2025", "loc": "Chicago, IL",
             "bullets": ["Sorted donations on Saturday mornings"]},
        ],
        "projects": [],
        "skills": ["Vital signs", "Epic EHR", "BLS"],
        "other": [{"heading": "Honors", "lines": ["Midway Nursing Scholarship, 2024"]}],
    },
    "plain_text": {
        "name": "Hannah Cohen", "email": "hannah.cohen.demo@example.com", "phone": "646-555-0133", "links": [],
        "education": [{"school": "Riverside College", "degree": "B.A. Psychology", "dates": "May 2026", "details": ""}],
        "experience": [
            {"title": "Research Assistant", "org": "Riverside Child Development Lab", "dates": "Sep 2024 - May 2026", "loc": "",
             "bullets": ["Scheduled study visits with families", "Entered survey answers into SPSS"]},
            {"title": "Front Desk Assistant", "org": "Riverside Recreation Center", "dates": "Jan 2023 - Aug 2024", "loc": "",
             "bullets": ["Checked in members and answered phone calls"]},
        ],
        "projects": [],
        "skills": ["SPSS", "Qualtrics", "Excel", "Spanish"],
        "other": [],
    },
    "moderncv": {
        "name": "Omar Haddad", "email": "omar.haddad.demo@example.edu", "phone": "713-555-0186", "links": [],
        "education": [{"school": "Gulf Coast University", "degree": "B.S. Chemical Engineering", "dates": "2023 - 2027", "details": ""}],
        "experience": [
            {"title": "Process Engineering Intern", "org": "Bayou Refining", "dates": "2025 - 2025", "loc": "",
             "bullets": ["Collected flow meter readings for a heat exchanger study", "Updated piping diagrams in AutoCAD"]},
            {"title": "Tutor", "org": "Gulf Coast University", "dates": "2024 - 2025", "loc": "",
             "bullets": ["Tutored general chemistry students"]},
        ],
        "projects": [],
        "skills": ["AutoCAD", "Aspen HYSYS", "MATLAB"],
        "other": [],
    },
}


# Layouts that print dates in capitals ("JUNE 2027"); the answer keeps them as printed.
UPPER_DATES = {"gdocs_headings", "gdocs_modern"}


def expected(person: dict, upper_dates: bool = False) -> dict:
    """The answer file: what is printed on the page, in Resume.to_dict() shape."""
    case = str.upper if upper_dates else str
    def entries(items):
        return [{"title": e["title"], "organization": e["org"], "dates": case(e["dates"]), "facts": list(e["bullets"]), "bullets": []} for e in items]

    return {
        "contact": {"name": person["name"], "email": person["email"], "phone": person["phone"], "links": list(person["links"])},
        "education": [{**e, "dates": case(e["dates"])} for e in person["education"]],
        "experience": entries(person["experience"]),
        "projects": entries(person["projects"]),
        "skills": list(person["skills"]),
        "other_sections": [{"heading": o["heading"], "lines": list(o["lines"])} for o in person["other"]],
    }


# --- Word helpers ------------------------------------------------------------


def _doc(font="Calibri", size=11, margin=0.7) -> Document:
    doc = Document()
    doc.styles["Normal"].font.name = font
    doc.styles["Normal"].font.size = Pt(size)
    section = doc.sections[0]
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Inches(margin)
    return doc


def _para(container, text="", bold=False, italic=False, size=None, align=None, style=None, after=0):
    paragraph = container.add_paragraph(style=style) if style else container.add_paragraph()
    if text:
        run = paragraph.add_run(text)
        run.bold, run.italic = bold, italic
        if size:
            run.font.size = Pt(size)
    if align is not None:
        paragraph.alignment = align
    paragraph.paragraph_format.space_after = Pt(after)
    return paragraph


def _rule(paragraph) -> None:
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for key, value in (("val", "single"), ("sz", "6"), ("space", "1"), ("color", "auto")):
        bottom.set(qn(f"w:{key}"), value)
    borders.append(bottom)
    paragraph._p.get_or_add_pPr().append(borders)


def _numbered(paragraph) -> None:
    """Make a Normal paragraph a list item the way Google Docs exports it (numPr on the paragraph)."""
    num = OxmlElement("w:numPr")
    for tag, value in (("w:ilvl", "0"), ("w:numId", "1")):
        element = OxmlElement(tag)
        element.set(qn("w:val"), value)
        num.append(element)
    paragraph._p.get_or_add_pPr().append(num)


def _tab_line(container, left, right, width, bold_left=True, italic=False):
    paragraph = _para(container)
    paragraph.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
    run = paragraph.add_run(left)
    run.bold, run.italic = bold_left, italic
    if right:
        paragraph.add_run(f"\t{right}").italic = italic
    return paragraph


def _contact_parts(p):
    return [x for x in (p["email"], p["phone"], *p["links"]) if x]


# --- the layouts -------------------------------------------------------------


def word_classic(p: dict, out: Path) -> None:
    """Word's 'simple resume': centered header, ruled CAPS headings, 'Role, Company<tab>dates'."""
    doc = _doc()
    width = Inches(8.5 - 1.4)
    _para(doc, p["name"], bold=True, size=20, align=WD_ALIGN_PARAGRAPH.CENTER)
    _para(doc, " | ".join(_contact_parts(p)), align=WD_ALIGN_PARAGRAPH.CENTER, after=6)

    def heading(text):
        _rule(_para(doc, text.upper(), bold=True, after=2))

    heading("Education")
    for e in p["education"]:
        _tab_line(doc, e["school"], e["dates"], width)
        _para(doc, e["degree"])
        if e["details"]:
            _para(doc, e["details"])
    for name, key in (("Experience", "experience"), ("Projects", "projects")):
        if p[key]:
            heading(name)
            for e in p[key]:
                _tab_line(doc, f'{e["title"]}, {e["org"]}', e["dates"], width)
                for b in e["bullets"]:
                    _para(doc, b, style="List Bullet")
    heading("Skills")
    _para(doc, ", ".join(p["skills"]))
    for o in p["other"]:
        heading(o["heading"])
        for line in o["lines"]:
            _para(doc, line)
    doc.save(out)


def word_table(p: dict, out: Path) -> None:
    """Word template built on tables: header table (name | contact), and each
    entry a two-cell row: company over role on the left, location over dates on the right."""
    doc = _doc(font="Garamond", size=11)
    header = doc.add_table(rows=1, cols=2)
    left, right = header.rows[0].cells
    left.paragraphs[0].add_run(p["name"]).bold = True
    for part in _contact_parts(p):
        _para(right, part, align=WD_ALIGN_PARAGRAPH.RIGHT)
    right.paragraphs[0]._p.getparent().remove(right.paragraphs[0]._p)

    def heading(text):
        _rule(_para(doc, text.upper(), bold=True, after=2))

    def row(top_left, bottom_left, top_right, bottom_right):
        table = doc.add_table(rows=1, cols=2)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        a, b = table.rows[0].cells
        a.paragraphs[0].add_run(top_left).bold = True
        if bottom_left:
            _para(a, bottom_left, italic=True)
        b.paragraphs[0].add_run(top_right)
        b.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if bottom_right:
            _para(b, bottom_right, align=WD_ALIGN_PARAGRAPH.RIGHT)

    heading("Education")
    for e in p["education"]:
        row(e["school"], e["degree"], e["dates"], e["details"])
    heading("Experience")
    for e in p["experience"]:
        row(e["org"], e["title"], e["loc"], e["dates"])
        for b in e["bullets"]:
            _para(doc, b, style="List Bullet")
    heading("Skills")
    _para(doc, ", ".join(p["skills"]))
    doc.save(out)


def word_twocol(p: dict, out: Path) -> None:
    """Two-column Word template: a narrow sidebar (contact, education, skills,
    languages) beside the main column (experience, projects), as one table."""
    doc = _doc(size=10.5)
    _para(doc, p["name"], bold=True, size=22, after=6)
    table = doc.add_table(rows=1, cols=2)
    side, main = table.rows[0].cells
    side.width, main.width = Inches(2.2), Inches(4.9)
    side.paragraphs[0].add_run("CONTACT").bold = True
    for part in _contact_parts(p):
        _para(side, part)
    _para(side, "EDUCATION", bold=True)
    for e in p["education"]:
        _para(side, f'{e["school"]}, {e["dates"]}')
        _para(side, e["degree"])
    _para(side, "SKILLS", bold=True)
    for skill in p["skills"]:
        _para(side, skill, style="List Bullet")
    for o in p["other"]:
        _para(side, o["heading"].upper(), bold=True)
        for line in o["lines"]:
            _para(side, line)
    main.paragraphs[0].add_run("EXPERIENCE").bold = True
    for e in p["experience"]:
        _para(main, f'{e["title"]} | {e["org"]} | {e["dates"]}', bold=True)
        for b in e["bullets"]:
            _para(main, b, style="List Bullet")
    _para(main, "PROJECTS", bold=True)
    for e in p["projects"]:
        _para(main, f'{e["title"]} | {e["org"]} | {e["dates"]}', bold=True)
        for b in e["bullets"]:
            _para(main, b, style="List Bullet")
    doc.save(out)


def gdocs_headings(p: dict, out: Path) -> None:
    """Google Docs 'Serif' template exported as .docx: Title and Heading styles,
    'Company, Location — Role' on one line, dates on the next, numPr list items."""
    doc = _doc(font="Georgia", size=10.5, margin=1)
    doc.add_paragraph(p["name"], style="Title")
    _para(doc, "  •  ".join(_contact_parts(p)), after=8)
    doc.add_paragraph("Education", style="Heading 1")
    for e in p["education"]:
        _para(doc, f'{e["school"]} — {e["degree"]}', bold=True)
        _para(doc, e["dates"].upper())
    doc.add_paragraph("Experience", style="Heading 1")
    for e in p["experience"]:
        line = _para(doc)
        line.add_run(e["org"]).bold = True
        line.add_run(f', {e["loc"]} — ')
        line.add_run(e["title"]).italic = True
        _para(doc, e["dates"].upper())
        for b in e["bullets"]:
            _numbered(_para(doc, b))
    doc.add_paragraph("Skills", style="Heading 1")
    _para(doc, ", ".join(p["skills"]))
    for o in p["other"]:
        doc.add_paragraph(o["heading"], style="Heading 1")
        for line in o["lines"]:
            _para(doc, line)
    doc.save(out)


def gdocs_modern(p: dict, out: Path) -> None:
    """Google Docs 'Modern Writer': CAPS headings, 'Role / Company' bold, a small
    CAPS date line, and bullets typed as ● characters rather than Word lists."""
    doc = _doc(font="Arial", size=10.5, margin=0.8)
    _para(doc, p["name"], bold=True, size=24)
    _para(doc, "\n".join(_contact_parts(p)), after=10)
    for heading, key in (("EXPERIENCE", "experience"), ("PROJECTS", "projects")):
        _para(doc, heading, bold=True, after=4)
        for e in p[key]:
            _para(doc, f'{e["title"]} / {e["org"]}', bold=True)
            _para(doc, e["dates"].upper(), size=9)
            for b in e["bullets"]:
                _para(doc, f"● {b}")
    _para(doc, "EDUCATION", bold=True, after=4)
    for e in p["education"]:
        _para(doc, f'{e["school"]} / {e["degree"]}', bold=True)
        _para(doc, e["dates"].upper(), size=9)
    _para(doc, "SKILLS", bold=True, after=4)
    _para(doc, " · ".join(p["skills"]))
    doc.save(out)


def word_export(p: dict, out: Path) -> None:
    """A Word resume saved as PDF: 'Role — Company' with dates at the right,
    • bullets, Title-case headings with a rule."""
    pdf = FPDF(format="Letter")
    pdf.set_margins(19, 16, 19)
    pdf.add_page()
    width = pdf.w - 38

    def text(s):
        return s.replace("—", "-").replace("–", "-").replace("•", chr(149))

    pdf.set_font("Times", "B", 18)
    pdf.cell(0, 9, p["name"], align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Times", "", 11)
    pdf.cell(0, 6, "  |  ".join(_contact_parts(p)), align="C", new_x="LMARGIN", new_y="NEXT")

    def heading(s):
        pdf.ln(2)
        pdf.set_font("Times", "B", 12)
        pdf.cell(0, 6, s, new_x="LMARGIN", new_y="NEXT")
        pdf.line(19, pdf.get_y(), pdf.w - 19, pdf.get_y())
        pdf.ln(1)

    def line_with_dates(left, dates):
        pdf.set_font("Times", "B", 11)
        pdf.cell(width - 45, 6, text(left))
        pdf.set_font("Times", "", 11)
        pdf.cell(45, 6, text(dates), align="R", new_x="LMARGIN", new_y="NEXT")

    heading("Education")
    for e in p["education"]:
        line_with_dates(e["school"], e["dates"])
        pdf.set_font("Times", "", 11)
        pdf.cell(0, 6, e["degree"], new_x="LMARGIN", new_y="NEXT")
    heading("Experience")
    for e in p["experience"]:
        line_with_dates(f'{e["title"]} - {e["org"]}', e["dates"])
        pdf.set_font("Times", "", 11)
        for b in e["bullets"]:
            pdf.cell(6, 6, chr(149))
            pdf.multi_cell(0, 6, b, new_x="LMARGIN", new_y="NEXT")
    heading("Skills")
    pdf.set_font("Times", "", 11)
    pdf.multi_cell(0, 6, ", ".join(p["skills"]), new_x="LMARGIN", new_y="NEXT")
    for o in p["other"]:
        heading(o["heading"])
        pdf.set_font("Times", "", 11)
        for line in o["lines"]:
            pdf.multi_cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(out))


def plain_text(p: dict, out: Path) -> None:
    """A resume pasted into a text box: 'Company -- Role, dates', * bullets, grouped skills."""
    lines = [p["name"], f'{p["email"]} / {p["phone"]}', "", "EDUCATION"]
    for e in p["education"]:
        lines += [f'{e["school"]}, {e["dates"]}', e["degree"]]
    lines += ["", "WORK EXPERIENCE"]
    for e in p["experience"]:
        lines.append(f'{e["org"]} -- {e["title"]}, {e["dates"]}')
        lines += [f"* {b}" for b in e["bullets"]]
        lines.append("")
    lines += ["SKILLS", f'Software: {", ".join(p["skills"][:3])}', f'Languages: {", ".join(p["skills"][3:])}']
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


# --- LaTeX layouts -------------------------------------------------------------

_TEX_HEAD = r"""\documentclass[10.5pt,letterpaper]{article}
\usepackage[margin=0.6in]{geometry}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{tabularx}
\pagestyle{empty}
\setlength{\parindent}{0pt}
\newcommand{\rsection}[1]{\vspace{6pt}{\large\scshape #1}\\[-6pt]\rule{\linewidth}{0.4pt}\vspace{2pt}}
"""


def _tex(s: str) -> str:
    return s.replace("\\", r"\textbackslash{}").replace("&", r"\&").replace("%", r"\%").replace("#", r"\#").replace("_", r"\_")


def _items(bullets):
    return "\\begin{itemize}\\setlength{\\itemsep}{0pt}\n" + "".join(f"\\item {_tex(b)}\n" for b in bullets) + "\\end{itemize}\n"


def overleaf_jake(p: dict) -> str:
    """Jake's Resume (the most-copied Overleaf template): org and location on
    one line, italic role and dates under it, small-caps ruled headings."""
    def pair(a, b, c, d):
        return (f"\\begin{{tabularx}}{{\\linewidth}}{{@{{}}X r@{{}}}}\\textbf{{{_tex(a)}}} & {_tex(b)}\\\\\n"
                f"\\textit{{{_tex(c)}}} & \\textit{{{_tex(d)}}}\\end{{tabularx}}\n")
    body = [f"\\begin{{center}}{{\\Huge\\scshape {_tex(p['name'])}}}\\\\[4pt]\n{' $|$ '.join(_tex(x) for x in _contact_parts(p))}\\end{{center}}\n"]
    body.append("\\rsection{Education}\n")
    for e in p["education"]:
        body.append(pair(e["school"], "Austin, TX", e["degree"], e["dates"]))
    body.append("\\rsection{Experience}\n")
    for e in p["experience"]:
        body.append(pair(e["org"], e["loc"], e["title"], e["dates"]) + _items(e["bullets"]))
    body.append("\\rsection{Projects}\n")
    for e in p["projects"]:
        body.append(f"\\textbf{{{_tex(e['title'])}}} $|$ \\textit{{{_tex(e['org'])}}} \\hfill {_tex(e['dates'])}\n" + _items(e["bullets"]))
    body.append(f"\\rsection{{Technical Skills}}\n\\textbf{{Languages}}: {_tex(', '.join(p['skills'][:3]))}\\\\\n\\textbf{{Tools}}: {_tex(', '.join(p['skills'][3:]))}\n")
    return _TEX_HEAD + "\\begin{document}\n" + "".join(body) + "\\end{document}\n"


def overleaf_twocol(p: dict) -> str:
    """A two-column Overleaf template (AltaCV/Deedy style): wide main column on
    the left, narrow sidebar on the right."""
    main = ["\\rsection{Experience}\n"]
    for e in p["experience"]:
        main.append(f"\\textbf{{{_tex(e['title'])}}}\\\\\n{_tex(e['org'])} \\hfill {_tex(e['dates'])}\n" + _items(e["bullets"]))
    side = ["\\rsection{Contact}\n" + "\\\\\n".join(_tex(x) for x in _contact_parts(p)) + "\n",
            "\\rsection{Education}\n"]
    for e in p["education"]:
        side.append(f"{_tex(e['school'])}\\\\\n{_tex(e['degree'])}\\\\\n{_tex(e['dates'])}\n")
    side.append("\\rsection{Skills}\n" + "\\\\\n".join(_tex(s) for s in p["skills"]) + "\n")
    for o in p["other"]:
        side.append(f"\\rsection{{{_tex(o['heading'])}}}\n" + "\\\\\n".join(_tex(l) for l in o["lines"]) + "\n")
    return (_TEX_HEAD + "\\begin{document}\n"
            f"{{\\Huge {_tex(p['name'])}}}\\\\[8pt]\n"
            "\\begin{minipage}[t]{0.62\\linewidth}\n" + "".join(main) + "\\end{minipage}\\hfill\n"
            "\\begin{minipage}[t]{0.32\\linewidth}\n" + "".join(side) + "\\end{minipage}\n\\end{document}\n")


def moderncv(p: dict) -> str:
    """moderncv 'classic': dates in a left margin column beside each entry."""
    def entry(dates, head, sub, bullets=()):
        inner = f"\\textbf{{{_tex(head)}}}, \\textit{{{_tex(sub)}}}" + (_items(bullets) if bullets else "")
        return f"\\begin{{tabularx}}{{\\linewidth}}{{@{{}}p{{0.17\\linewidth}} X@{{}}}}{_tex(dates)} & {inner}\\end{{tabularx}}\n"
    body = [f"{{\\Huge {_tex(p['name'])}}}\\\\[2pt]\n{_tex(p['email'])}\\\\\n{_tex(p['phone'])}\n\n"]
    body.append("\\rsection{Education}\n")
    for e in p["education"]:
        body.append(entry(e["dates"], e["school"], e["degree"]))
    body.append("\\rsection{Experience}\n")
    for e in p["experience"]:
        body.append(entry(e["dates"], e["title"], e["org"], e["bullets"]))
    body.append("\\rsection{Skills}\n" + _tex(", ".join(p["skills"])) + "\n")
    return _TEX_HEAD + "\\begin{document}\n" + "".join(body) + "\\end{document}\n"


def _pdflatex(source: str, out: Path) -> None:
    out.with_suffix(".tex").write_text(source, encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "-output-directory", tmp,
                        str(out.with_suffix(".tex"))], check=True, capture_output=True)
        shutil.copy(Path(tmp) / (out.stem + ".pdf"), out)


BUILDERS = {
    "word_classic": ("docx", word_classic),
    "word_table": ("docx", word_table),
    "word_twocol": ("docx", word_twocol),
    "gdocs_headings": ("docx", gdocs_headings),
    "gdocs_modern": ("docx", gdocs_modern),
    "word_export": ("pdf", word_export),
    "plain_text": ("txt", plain_text),
}
LATEX = {"overleaf_jake": overleaf_jake, "overleaf_twocol": overleaf_twocol, "moderncv": moderncv}


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description="Build the T1 parser test set.")
    args.add_argument("--out", type=Path, default=HERE)
    args.add_argument("--skip-latex", action="store_true")
    options = args.parse_args(argv)
    options.out.mkdir(parents=True, exist_ok=True)
    for stem, person in PEOPLE.items():
        (options.out / f"{stem}.expected.json").write_text(json.dumps(expected(person, stem in UPPER_DATES), indent=2) + "\n", encoding="utf-8")
        if stem in BUILDERS:
            extension, build = BUILDERS[stem]
            build(person, options.out / f"{stem}.{extension}")
        elif not options.skip_latex:
            _pdflatex(LATEX[stem](person), options.out / f"{stem}.pdf")
    print(f"Wrote {len(PEOPLE)} resumes and answer files to {options.out}")


if __name__ == "__main__":
    main()
