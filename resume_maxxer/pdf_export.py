"""Export a Resume to PDF and to plain text, matching the DOCX template.

Same single-column layout as docx_export.py: centered name and contact line,
ruled section headings, bold entry headings with dates on the right, bullets.

Uses fpdf2's built-in Helvetica, which covers Latin-1 only. Common typographic
characters (smart quotes, dashes, bullets) are mapped to plain equivalents and
anything else outside Latin-1 becomes "?". TODO: bundle a Unicode TTF font so
names in other scripts print correctly.
"""

from __future__ import annotations

from fpdf import FPDF

from resume_maxxer.models import Entry, Resume

MARGIN_MM = 18  # about 0.7 in, as in the DOCX
BODY_PT = 10.5
NAME_PT = 20
LINE_MM = 5.0

_REPLACEMENTS = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", "•": "-", "…": "...", " ": " ",
})  # fmt: skip


def _latin1(text: str) -> str:
    return text.translate(_REPLACEMENTS).encode("latin-1", "replace").decode("latin-1")


class _ResumePDF(FPDF):
    def section_heading(self, text: str) -> None:
        self.ln(3)
        self.set_font("Helvetica", "B", BODY_PT)
        self.cell(0, LINE_MM, _latin1(text.upper()), new_x="LMARGIN", new_y="NEXT")
        y = self.get_y()
        self.line(self.l_margin, y, self.w - self.r_margin, y)
        self.ln(1.5)

    def heading_with_dates(self, left: str, dates: str) -> None:
        width = self.w - self.l_margin - self.r_margin
        date_width = 0.0
        if dates:
            # Dates go on the first line at the right; a long heading wraps beside them.
            self.set_font("Helvetica", "", BODY_PT)
            date_width = self.get_string_width(_latin1(dates)) + 4
            y = self.get_y()
            self.set_x(self.w - self.r_margin - date_width)
            self.cell(date_width, LINE_MM, _latin1(dates), align="R")
            self.set_xy(self.l_margin, y)
        self.set_font("Helvetica", "B", BODY_PT)
        self.multi_cell(width - date_width, LINE_MM, _latin1(left), align="L", new_x="LMARGIN", new_y="NEXT")

    def centered_lines(self, parts: list[str]) -> None:
        """Center parts joined by " | ", wrapping between parts so none runs past the margins."""
        width = self.w - self.l_margin - self.r_margin
        lines: list[str] = []
        for part in map(_latin1, parts):
            joined = f"{lines[-1]} | {part}" if lines else part
            if lines and self.get_string_width(joined) <= width:
                lines[-1] = joined
            else:
                lines.append(part)
        for line in lines:
            self.multi_cell(0, LINE_MM, line, align="C", new_x="LMARGIN", new_y="NEXT")

    def paragraph(self, text: str) -> None:
        self.set_font("Helvetica", "", BODY_PT)
        self.multi_cell(0, LINE_MM, _latin1(text), align="L", new_x="LMARGIN", new_y="NEXT")

    def bullet(self, text: str) -> None:
        self.set_font("Helvetica", "", BODY_PT)
        indent = 5
        self.cell(indent, LINE_MM, "-")
        self.multi_cell(0, LINE_MM, _latin1(text), align="L", new_x="LMARGIN", new_y="NEXT")

    def entries(self, entries: list[Entry]) -> None:
        for entry in entries:
            left = ", ".join(part for part in (entry.title, entry.organization) if part)
            self.heading_with_dates(left, entry.dates)
            for bullet in entry.bullets or entry.facts:
                self.bullet(bullet)
            self.ln(1)


def build_pdf(resume: Resume) -> bytes:
    """Render the resume and return the PDF file contents."""
    pdf = _ResumePDF(format="Letter")
    pdf.set_margins(MARGIN_MM, MARGIN_MM, MARGIN_MM)
    pdf.set_auto_page_break(True, MARGIN_MM)
    pdf.add_page()
    pdf.set_title(_latin1(resume.contact.name or "Resume"))

    contact = resume.contact
    pdf.set_font("Helvetica", "B", NAME_PT)
    pdf.multi_cell(0, 9, _latin1(contact.name), align="C", new_x="LMARGIN", new_y="NEXT")
    contact_parts = [part for part in (contact.email, contact.phone, *contact.links) if part]
    if contact_parts:
        pdf.set_font("Helvetica", "", BODY_PT)
        pdf.centered_lines(contact_parts)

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


def page_count(resume: Resume) -> int:
    """Pages the exported PDF takes. The DOCX uses the same margins and a
    similar font size, so this is also the estimate shown before download."""
    from io import BytesIO

    from pypdf import PdfReader

    return len(PdfReader(BytesIO(build_pdf(resume))).pages)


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
