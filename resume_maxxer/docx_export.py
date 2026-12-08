"""Export a Resume to DOCX in one of two templates (python-docx).

Same templates as pdf_export.py (T7): "classic" (centered header, ruled CAPS
headings, "Role, Employer" with dates at the right) and "modern" (left-aligned
header in an accent colour, coloured headings, the employer in italics under
the role). Both are plain paragraphs and real Word list items, with no tables
or text boxes, so applicant tracking systems read them in order (T6).

Polish (T4): body text and margins match the PDF (10.5 pt, 0.7 in), so the PDF
page count is also the Word page count (checked in docs/T4_T7_EXPORT.md);
headings are kept with the text under them so none is left alone at the
bottom of a page; the document's title and author are set, and the theme's
East Asian font is set too so names in other scripts fall back cleanly.
"""

from __future__ import annotations

from io import BytesIO

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor

from resume_maxxer.models import Entry, Resume
from resume_maxxer.pdf_export import DEFAULT_TEMPLATE, LINE_MM, STYLES, check_template

FONT_NAME = "Calibri"
BODY_SIZE = Pt(10.5)
NAME_SIZE = Pt(20)
MARGIN = Inches(0.7)


def _rgb(colour: tuple[int, int, int]) -> RGBColor:
    return RGBColor(*colour)


def _add_rule_below(paragraph, colour: str = "auto", size: str = "6") -> None:
    """Thin line under the paragraph (python-docx has no API for borders)."""
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for attribute, value in (("val", "single"), ("sz", size), ("space", "1"), ("color", colour)):
        bottom.set(qn(f"w:{attribute}"), value)
    borders.append(bottom)
    paragraph._p.get_or_add_pPr().append(borders)


class _Writer:
    def __init__(self, template: str) -> None:
        self.style = STYLES[template]
        self.doc = Document()
        normal = self.doc.styles["Normal"]
        normal.font.name = FONT_NAME
        normal.font.size = BODY_SIZE
        normal.paragraph_format.space_after = Pt(0)
        # Exactly the PDF's 5 mm line, so both files break pages in the same places (T5).
        normal.paragraph_format.line_spacing = Mm(LINE_MM)
        fonts = normal.element.rPr.rFonts
        fonts.set(qn("w:eastAsia"), FONT_NAME)
        bullets = self.doc.styles["List Bullet"]
        bullets.paragraph_format.space_after = Pt(0)
        bullets.paragraph_format.left_indent = Inches(0.22)
        bullets.paragraph_format.first_line_indent = Inches(-0.16)

        section = self.doc.sections[0]
        section.left_margin = section.right_margin = MARGIN
        section.top_margin = section.bottom_margin = MARGIN
        self.text_width = section.page_width - section.left_margin - section.right_margin

    def accent(self, run, muted: bool = False) -> None:
        colour = self.style.muted if muted else self.style.accent
        if colour != (0, 0, 0):
            run.font.color.rgb = _rgb(colour)

    def header(self, resume: Resume) -> None:
        align = WD_ALIGN_PARAGRAPH.CENTER if self.style.name_align == "C" else WD_ALIGN_PARAGRAPH.LEFT
        contact = resume.contact
        name = self.doc.add_paragraph()
        name.alignment = align
        name.paragraph_format.line_spacing = 1.0  # a 20+ pt name would be clipped by the exact body line
        run = name.add_run(contact.name)
        run.bold = True
        run.font.size = Pt(self.style.name_pt)
        self.accent(run)
        parts = [part for part in (contact.email, contact.phone, *contact.links) if part]
        if parts:
            line = self.doc.add_paragraph()
            line.alignment = align
            self.accent(line.add_run(" | ".join(parts)), muted=True)

    def section_heading(self, text: str) -> None:
        caps = self.style.heading_caps
        paragraph = self.doc.add_paragraph()
        hex_colour = "auto" if self.style.accent == (0, 0, 0) else "%02X%02X%02X" % self.style.accent
        _add_rule_below(paragraph, hex_colour, "6" if caps else "8")  # before spacing, to keep Word's element order
        paragraph.paragraph_format.space_before = Pt(8)
        paragraph.paragraph_format.space_after = Pt(3)
        paragraph.paragraph_format.keep_with_next = True
        run = paragraph.add_run(text.upper() if caps else text)
        run.bold = True
        if not caps:
            run.font.size = Pt(12)
        self.accent(run)

    def heading_with_dates(self, left: str, dates: str, sub: str = "") -> None:
        """Bold text on the left, dates at the right margin; `sub` in italics underneath."""
        paragraph = self.doc.add_paragraph()
        paragraph.paragraph_format.keep_with_next = True
        paragraph.paragraph_format.tab_stops.add_tab_stop(self.text_width, WD_TAB_ALIGNMENT.RIGHT)
        paragraph.add_run(left).bold = True
        if dates:
            self.accent(paragraph.add_run(f"\t{dates}"), muted=True)
        if sub:
            line = self.doc.add_paragraph()
            line.paragraph_format.keep_with_next = True
            run = line.add_run(sub)
            run.italic = True
            self.accent(run, muted=True)

    def paragraph(self, text: str) -> None:
        self.doc.add_paragraph(text)

    def entries(self, entries: list[Entry]) -> None:
        for entry in entries:
            if self.style.org_on_own_line:
                self.heading_with_dates(entry.title or entry.organization, entry.dates, entry.organization if entry.title else "")
            else:
                self.heading_with_dates(", ".join(p for p in (entry.title, entry.organization) if p), entry.dates)
            bullets = entry.bullets or entry.facts
            for index, bullet in enumerate(bullets):
                item = self.doc.add_paragraph(bullet, style="List Bullet")
                if index == len(bullets) - 1:
                    item.paragraph_format.space_after = Pt(4)


def build_docx(resume: Resume, template: str = DEFAULT_TEMPLATE) -> bytes:
    """Render the resume in `template` and return the .docx file contents."""
    writer = _Writer(check_template(template))
    properties = writer.doc.core_properties
    properties.title = f"{resume.contact.name} - Resume" if resume.contact.name else "Resume"
    properties.author = resume.contact.name
    properties.subject = "Resume"
    properties.comments = "Made with Resume Maxxer"

    writer.header(resume)
    if resume.education:
        writer.section_heading("Education")
        for edu in resume.education:
            writer.heading_with_dates(edu.school, edu.dates)
            for line in (edu.degree, edu.details):
                if line:
                    writer.paragraph(line)
    if resume.experience:
        writer.section_heading("Experience")
        writer.entries(resume.experience)
    if resume.projects:
        writer.section_heading("Projects")
        writer.entries(resume.projects)
    if resume.skills:
        writer.section_heading("Skills")
        writer.paragraph(", ".join(resume.skills))
    for other in resume.other_sections:
        writer.section_heading(other.heading)
        for line in other.lines:
            writer.paragraph(line)

    buffer = BytesIO()
    writer.doc.save(buffer)
    return buffer.getvalue()
