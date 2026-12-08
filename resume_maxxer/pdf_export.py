"""Export a Resume to PDF and to plain text, matching the DOCX templates.

Two templates (T7), the same in docx_export.py:
- classic: centered name and contact line, ruled CAPS section headings,
  "Role, Employer" in bold with dates at the right.
- modern: name and contact on the left in an accent colour, coloured
  section headings, the role in bold with dates at the right and the
  employer in italics underneath.
Both are one column of plain text with no tables, so applicant tracking
systems read them in order (T6).

Fonts: fpdf2's built-in Helvetica covers Latin-1 only. When every character
of the resume fits it (after mapping smart quotes and dashes to plain ones),
Helvetica is used; otherwise the bundled DejaVu Sans (resume_maxxer/fonts/,
Bitstream Vera licence) is embedded, which covers accented Latin, Greek and
Cyrillic. Scripts DejaVu lacks (Chinese, Japanese, Korean...) still print as
empty boxes.

Page breaks (T4): a section heading or an entry heading is never left alone
at the bottom of a page; it moves to the next page with its first lines.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fpdf import FPDF

from resume_maxxer.models import Entry, Resume

TEMPLATES = ("classic", "modern")
DEFAULT_TEMPLATE = "classic"

MARGIN_MM = 18  # about 0.7 in, as in the DOCX
BODY_PT = 10.5
NAME_PT = 20
LINE_MM = 5.0
FONT_DIR = Path(__file__).parent / "fonts"

_REPLACEMENTS = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", "•": "-", "…": "...", " ": " ",
})  # fmt: skip


@dataclass(frozen=True)
class Style:
    """What differs between templates."""

    name_align: str
    name_pt: int
    accent: tuple[int, int, int]
    muted: tuple[int, int, int]
    small_headings: bool  # body-size headings with a thin rule (classic); else larger with a thicker rule


STYLES = {
    "classic": Style(name_align="C", name_pt=NAME_PT, accent=(0, 0, 0), muted=(0, 0, 0), small_headings=True),
    "modern": Style(name_align="L", name_pt=24, accent=(31, 58, 95), muted=(85, 85, 85), small_headings=False),
}


def check_template(template: str | None) -> str:
    """The template name to use; raises ValueError for an unknown one."""
    template = (template or DEFAULT_TEMPLATE).lower()
    if template not in TEMPLATES:
        raise ValueError(f"Unknown template: {template}. Use {' or '.join(TEMPLATES)}.")
    return template


def _latin1(text: str) -> str:
    return text.translate(_REPLACEMENTS).encode("latin-1", "replace").decode("latin-1")


def _all_text(resume: Resume) -> str:
    parts = [resume.contact.name, resume.contact.email, resume.contact.phone, *resume.contact.links, *resume.skills]
    for edu in resume.education:
        parts += [edu.school, edu.degree, edu.dates, edu.details]
    for entry in resume.experience + resume.projects:
        parts += [entry.title, entry.organization, entry.dates, *(entry.bullets or entry.facts)]
    for section in resume.other_sections:
        parts += [section.heading, *section.lines]
    return "\n".join(p for p in parts if p)


def needs_unicode_font(resume: Resume) -> bool:
    """True when some character would not survive Helvetica's Latin-1."""
    try:
        _all_text(resume).translate(_REPLACEMENTS).encode("latin-1")
    except UnicodeEncodeError:
        return True
    return False


class _ResumePDF(FPDF):
    def __init__(self, style: Style, unicode_font: bool) -> None:
        super().__init__(format="Letter")
        self.style_ = style
        self.unicode_font = unicode_font
        # Always registered: the bullet glyph comes from it even in Helvetica resumes,
        # so the PDF's text has a real "•" for applicant tracking systems (T6).
        # fpdf2 embeds only the glyphs used, so this adds a few KB.
        self.add_font("DejaVu", "", str(FONT_DIR / "DejaVuSans.ttf"))
        if unicode_font:
            self.add_font("DejaVu", "B", str(FONT_DIR / "DejaVuSans-Bold.ttf"))
            self.add_font("DejaVu", "I", str(FONT_DIR / "DejaVuSans-Oblique.ttf"))
        self.font_name_ = "DejaVu" if unicode_font else "Helvetica"
        # DejaVu is wider than Helvetica; a slightly smaller size keeps the same line count.
        self.body_pt = BODY_PT - 0.5 if unicode_font else BODY_PT

    # --- small helpers ---

    def t(self, text: str) -> str:
        return text.replace(" ", " ") if self.unicode_font else _latin1(text)

    def use_font(self, weight: str = "", size: float | None = None) -> None:
        self.set_font(self.font_name_, weight, size or self.body_pt)

    def text_width(self) -> float:
        return self.w - self.l_margin - self.r_margin

    def keep_room(self, lines: int) -> None:
        """Start a new page unless `lines` more lines fit on this one."""
        if self.get_y() + lines * LINE_MM > self.h - self.b_margin:
            self.add_page()

    # --- blocks ---

    def header_block(self, resume: Resume) -> None:
        style, contact = self.style_, resume.contact
        self.set_text_color(*style.accent)
        self.use_font("B", style.name_pt)
        self.multi_cell(0, style.name_pt * 0.45, self.t(contact.name), align=style.name_align, new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(*style.muted)
        parts = [part for part in (contact.email, contact.phone, *contact.links) if part]
        if parts:
            self.ln(0.5)
            self.use_font()
            self.joined_lines(parts, align=style.name_align)
        self.set_text_color(0, 0, 0)

    def joined_lines(self, parts: list[str], align: str) -> None:
        """Parts joined by " | ", wrapping between parts so none runs past the margins."""
        lines: list[str] = []
        for part in map(self.t, parts):
            joined = f"{lines[-1]} | {part}" if lines else part
            if lines and self.get_string_width(joined) <= self.text_width():
                lines[-1] = joined
            else:
                lines.append(part)
        for line in lines:
            self.multi_cell(0, LINE_MM, line, align=align, new_x="LMARGIN", new_y="NEXT")

    def section_heading(self, text: str) -> None:
        style = self.style_
        self.ln(3)
        self.keep_room(4)  # the heading plus its first entry's first lines
        self.set_text_color(*style.accent)
        self.use_font("B", self.body_pt + (0 if style.small_headings else 1.5))
        # Bold capitals in both looks: tracking systems use them to find section headings (T6).
        self.cell(0, LINE_MM + (0 if style.small_headings else 1), self.t(text.upper()), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*style.accent)
        self.set_line_width(0.2 if style.small_headings else 0.4)
        y = self.get_y()
        self.line(self.l_margin, y, self.w - self.r_margin, y)
        self.set_text_color(0, 0, 0)
        self.set_draw_color(0, 0, 0)
        self.ln(1.5)

    def heading_with_dates(self, left: str, dates: str, sub: str = "") -> None:
        """Bold heading with dates on the first line at the right; a long heading
        wraps beside them. `sub` (the employer) goes
        underneath in italics."""
        self.keep_room(3 if sub else 2)
        date_width = 0.0
        if dates:
            self.use_font()
            date_width = self.get_string_width(self.t(dates)) + 4
        # The heading is written before the dates, so text extraction (and an
        # applicant tracking system) reads "Role, Employer  dates" in that order.
        top = self.get_y()
        self.use_font("B")
        self.multi_cell(self.text_width() - date_width, LINE_MM, self.t(left), align="L", new_x="LMARGIN", new_y="NEXT")
        if dates:
            bottom = self.get_y()
            self.set_xy(self.w - self.r_margin - date_width, top)
            self.set_text_color(*self.style_.muted)
            self.use_font()
            self.cell(date_width, LINE_MM, self.t(dates), align="R")
            self.set_text_color(0, 0, 0)
            self.set_xy(self.l_margin, bottom)
        if sub:
            self.set_text_color(*self.style_.muted)
            self.use_font("I")
            self.multi_cell(0, LINE_MM, self.t(sub), align="L", new_x="LMARGIN", new_y="NEXT")
            self.set_text_color(0, 0, 0)

    def paragraph(self, text: str) -> None:
        self.use_font()
        self.multi_cell(0, LINE_MM, self.t(text), align="L", new_x="LMARGIN", new_y="NEXT")

    def bullet(self, text: str) -> None:
        """A "•" bullet (a real character, so text extraction sees it) with a hanging indent."""
        indent = 5
        self.set_text_color(*self.style_.accent)
        self.set_font("DejaVu", "", self.body_pt)
        self.cell(indent, LINE_MM, "•")
        self.set_text_color(0, 0, 0)
        self.use_font()
        self.multi_cell(0, LINE_MM, self.t(text), align="L", new_x="LMARGIN", new_y="NEXT")

    def entries(self, entries: list[Entry]) -> None:
        for entry in entries:
            # Role and employer on separate lines: a tracking system reading "Role, Employer"
            # as one line took it all for the employer (T6).
            self.heading_with_dates(entry.title or entry.organization, entry.dates, entry.organization if entry.title else "")
            for bullet in entry.bullets or entry.facts:
                self.bullet(bullet)
            self.ln(1.2)


def build_pdf(resume: Resume, template: str = DEFAULT_TEMPLATE) -> bytes:
    """Render the resume in `template` and return the PDF file contents."""
    pdf = _ResumePDF(STYLES[check_template(template)], needs_unicode_font(resume))
    pdf.set_margins(MARGIN_MM, MARGIN_MM, MARGIN_MM)
    pdf.set_auto_page_break(True, MARGIN_MM)
    pdf.add_page()
    name = resume.contact.name or "Resume"
    pdf.set_title(pdf.t(f"{name} - Resume" if resume.contact.name else name))
    pdf.set_author(pdf.t(resume.contact.name))
    pdf.set_subject("Resume")
    pdf.set_creator("Resume Maxxer")

    pdf.header_block(resume)
    if resume.education:
        pdf.section_heading("Education")
        for edu in resume.education:
            pdf.heading_with_dates(edu.school, edu.dates)
            for line in (edu.degree, edu.details):
                if line:
                    pdf.paragraph(line)
    if resume.experience:
        pdf.section_heading("Experience")
        pdf.entries(resume.experience)
    if resume.projects:
        pdf.section_heading("Projects")
        pdf.entries(resume.projects)
    if resume.skills:
        pdf.section_heading("Skills")
        pdf.paragraph(", ".join(resume.skills))
    for other in resume.other_sections:
        pdf.section_heading(other.heading)
        for line in other.lines:
            pdf.paragraph(line)

    return bytes(pdf.output())


def page_count(resume: Resume, template: str = DEFAULT_TEMPLATE) -> int:
    """Pages the exported PDF takes. The DOCX uses the same margins and font
    size, so this is also the estimate shown before download (checked against
    Word's own count in docs/T4_T7_EXPORT.md)."""
    from io import BytesIO

    from pypdf import PdfReader

    return len(PdfReader(BytesIO(build_pdf(resume, template))).pages)


def build_text(resume: Resume) -> str:
    """Plain-text version, for pasting into application forms."""
    lines: list[str] = []
    contact = resume.contact
    if contact.name:
        lines.append(contact.name)
    contact_line = " | ".join(part for part in (contact.email, contact.phone, *contact.links) if part)
    if contact_line:
        lines.append(contact_line)

    def section(title: str) -> None:
        lines.extend(["", title.upper(), "-" * len(title)])

    def heading(left: str, dates: str) -> None:
        lines.append(f"{left} ({dates})" if dates else left)

    if resume.education:
        section("Education")
        for edu in resume.education:
            heading(edu.school, edu.dates)
            lines.extend(line for line in (edu.degree, edu.details) if line)
    for title, entries in (("Experience", resume.experience), ("Projects", resume.projects)):
        if entries:
            section(title)
            for entry in entries:
                heading(", ".join(p for p in (entry.title, entry.organization) if p), entry.dates)
                lines.extend(f"- {bullet}" for bullet in entry.bullets or entry.facts)
                lines.append("")
            if lines[-1] == "":
                lines.pop()
    if resume.skills:
        section("Skills")
        lines.append(", ".join(resume.skills))
    for other in resume.other_sections:
        section(other.heading)
        lines.extend(other.lines)
    return "\n".join(lines).strip() + "\n"
