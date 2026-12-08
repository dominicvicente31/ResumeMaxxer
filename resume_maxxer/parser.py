"""Read an uploaded draft resume and split it into a structured Resume."""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

from resume_maxxer import llm
from resume_maxxer.models import Contact, Education, Entry, Resume, Section

SUPPORTED_EXTENSIONS = ["docx", "pdf", "txt"]

SECTION_ALIASES = {
    # Lines under a "Contact" heading (two-column templates) belong with the header.
    "header": {"contact", "contact information", "contact info", "contact details"},
    "education": {"education", "academic background"},
    "experience": {
        "experience", "work experience", "professional experience",
        "employment", "work history", "relevant experience", "internships",
        "leadership", "leadership experience", "volunteer experience",
    },
    "projects": {"projects", "academic projects", "personal projects", "class projects"},
    "skills": {"skills", "technical skills", "skills and interests", "skills & interests", "core skills"},
}  # fmt: skip

# Headings kept as other_sections even when not written in capitals.
OTHER_HEADINGS = {
    "awards", "honors", "honors and awards", "awards and honors", "certifications",
    "certificates", "licenses and certifications", "activities", "extracurricular activities",
    "publications", "languages", "interests", "relevant coursework", "coursework",
    "involvement", "campus involvement", "achievements", "summary", "objective",
    "professional summary", "references",
}  # fmt: skip

# A bullet marker: ASCII ones need a space after them; symbol glyphs may not
# have one, since PDFs often drop it (LaTeX itemize bullets come out as U+FFFD,
# Word's Symbol-font bullet as U+F0B7).
_BULLET_RE = re.compile(
    r"^\s*(?:(?:[•·▪●◦○*–—-]|\d+[.)])\s+|[•▪●◦○‣⁃∙■□➢►▸✓\uf0b7\uf0a7\ufffd]\s*)"
)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"(?:\+?1[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)?\d{3}[\s.-]\d{4}")
_LINK_RE = re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|io|dev|org|net|me)/\S+", re.IGNORECASE)
_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?"
_DATE_POINT = rf"(?:(?:{_MONTH}|Fall|Spring|Summer|Winter)\s+)?\d{{4}}"
_DATE_RE = re.compile(
    rf"{_DATE_POINT}(?:\s*(?:-|–|—|to)\s*(?:{_DATE_POINT}|Present|Current|Now))?", re.IGNORECASE
)
# Separators inside an entry or education heading: comma, |, tab, a spaced dash
# (-, --, en or em dash), a spaced slash or middle dot, or a wide gap (layout-mode PDF text).
_SEPARATOR = r"\||\t|\s[–—-]{1,2}\s|\s/\s|\s·\s|\s{3,}"
_TITLE_SPLIT_RE = re.compile(rf"\s*(?:,|{_SEPARATOR})\s*")
_STRONG_SPLIT_RE = re.compile(rf"\s*(?:{_SEPARATOR})\s*")
_STATES = (
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ "
    "NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC"
).split()
# "Austin, TX" or "Remote" standing on its own: at the start, or after a separator.
_LOCATION_RE = re.compile(
    rf"(?:^|,\s*|{_SEPARATOR})(?:(?:[A-Z][\w.'-]+ ){{0,2}}[A-Z][\w.'-]+,\s?(?:{'|'.join(_STATES)})|Remote)"
    rf"(?=\s*(?:$|,|{_SEPARATOR}))"
)
_DEGREE_RE = re.compile(
    r"^(?:B\.?B\.?A\.?|B\.?\s?[AS]c?\.?|M\.?\s?[AS]c?\.?|MBA|Ph\.?\s?D|A\.?\s?[AS]\.?|B\.?\s?F\.?A|B\.?\s?Eng|M\.?\s?Eng"
    r"|Bachelor|Master|Doctor|Associate)\b",
    re.IGNORECASE,
)
_ROLE_WORDS = set("""
intern interns internship assistant associate analyst engineer developer programmer tutor counselor
counsellor technician volunteer cashier barista manager coordinator specialist representative
researcher scientist lead president officer member director designer consultant clerk server host
teacher instructor aide fellow trainee writer editor ambassador mentor captain supervisor operator
administrator advisor receptionist nurse technologist lifeguard chair treasurer secretary founder
""".split())
_ORG_WORDS = set("""
university college institute school academy inc llc ltd corp corporation company co department
center centre lab laboratory hospital bank union foundation association club society agency group
office library museum market store cafe coffee restaurant clinic church city county logistics
""".split())


# --- text extraction ---------------------------------------------------


def _is_list_item(paragraph: Paragraph) -> bool:
    properties = paragraph._p.pPr
    numbered = properties is not None and properties.numPr is not None
    return numbered or (paragraph.style.name or "").startswith("List")


def _docx_lines(parent) -> list[str]:
    """Paragraph and table text in document order. Word list items get a
    bullet marker, since their bullet is formatting rather than text."""
    lines: list[str] = []
    for block in parent.iter_inner_content():
        if isinstance(block, Paragraph):
            text = block.text.strip()
            if text:
                lines.append(f"• {text}" if _is_list_item(block) else text)
        elif isinstance(block, Table):
            for row in block.rows:
                seen = set()
                for cell in row.cells:  # merged cells repeat; read each once
                    if cell._tc not in seen:
                        seen.add(cell._tc)
                        lines += _docx_lines(cell)
    return lines


# Limits so a huge or strange upload fails fast with a clear message (T8).
# A resume is a few thousand characters on one or two pages.
MAX_TEXT_CHARS = 100_000
MAX_PDF_PAGES = 10
MAX_DOCX_XML_BYTES = 20 * 1024 * 1024  # uncompressed word/document.xml

TOO_LONG = (
    "This file is too long to be a resume (over {limit}). Upload a resume of a few pages."
)


def _read_all(data) -> bytes:
    return data if isinstance(data, (bytes, bytearray)) else data.read()


def _check_length(text: str) -> str:
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError(TOO_LONG.format(limit=f"{MAX_TEXT_CHARS:,} characters"))
    return text


def _read_txt(data) -> str:
    # Read at most a little past the limit (4 bytes per character worst case).
    raw = data[: MAX_TEXT_CHARS * 4 + 1] if isinstance(data, (bytes, bytearray)) else data.read(MAX_TEXT_CHARS * 4 + 1)
    text = raw.decode("utf-8", errors="replace")
    # Windows (\r\n) and old Mac (\r) line endings read the same as \n, so the same
    # resume gives the same text on every machine (and matches stand-in replies).
    return _check_length(text.replace("\r\n", "\n").replace("\r", "\n"))


def _read_docx(data) -> str:
    import zipfile

    stream = BytesIO(data) if isinstance(data, (bytes, bytearray)) else data
    try:
        with zipfile.ZipFile(stream) as archive:
            size = archive.getinfo("word/document.xml").file_size
    except (zipfile.BadZipFile, KeyError) as error:
        raise ValueError("Could not read that Word file. Try saving it again as .docx.") from error
    if size > MAX_DOCX_XML_BYTES:
        raise ValueError(TOO_LONG.format(limit="20 MB of text"))
    stream.seek(0)
    return _check_length("\n".join(_docx_lines(Document(stream))))


# --- PDF columns (T2) ---

_GAP = 3  # spaces that separate two columns in layout-mode text


def _gutter(lines: list[str]) -> int | None:
    """Column where a two-column layout splits, or None for one column.

    Looks for a position that is blank (inside a run of at least _GAP spaces)
    in most lines while many lines have text on both sides of it.
    """
    lines = [line.rstrip() for line in lines if line.strip()]
    if len(lines) < 8:
        return None
    width = max(len(line) for line in lines)
    best, best_score = None, 0.0
    for column in range(int(width * 0.25), int(width * 0.75)):
        blank = both = 0
        for line in lines:
            window = line[max(column - 1, 0) : column + _GAP - 1]
            if len(line) <= column or not window.strip():
                blank += 1
                if line[:column].strip() and line[column:].strip():
                    both += 1
        if blank / len(lines) >= 0.9 and both / len(lines) >= 0.3:
            score = both / len(lines)
            if score > best_score:
                best, best_score = column, score
    return best


def _is_aside(fragment: str) -> bool:
    """A date or a location: what one-column templates right-align beside a heading."""
    fragment = fragment.strip()
    return bool(_DATE_RE.fullmatch(fragment) or _LOCATION_RE.fullmatch(fragment))


def _split_columns(page_text: str) -> str:
    """Read a two-column page one column at a time.

    Right-aligned dates and locations (Jake's resume and similar one-column
    templates) also leave a gap down the page; when most of the right-hand
    pieces are dates or locations, the page is kept whole. A line that runs
    across the gap (a centered header) stays whole too, so no word is cut.
    """
    lines = page_text.splitlines()
    column = _gutter(lines)
    if column is None:
        return page_text
    pieces = [line[column:].strip() for line in lines if line[column:].strip()]
    if pieces and sum(map(_is_aside, pieces)) / len(pieces) >= 0.6:
        return page_text
    left: list[str] = []
    right: list[str] = []
    for line in lines:
        if line[max(column - 1, 0) : column + _GAP - 1].strip():
            left.append(line.strip())  # runs across the gap
        else:
            left.append(line[:column].strip())
            right.append(line[column:].strip())
    return "\n".join(part for part in left + right if part)


def _read_pdf(data) -> str:
    reader = PdfReader(BytesIO(data) if isinstance(data, (bytes, bytearray)) else data)
    if len(reader.pages) > MAX_PDF_PAGES:
        raise ValueError(TOO_LONG.format(limit=f"{MAX_PDF_PAGES} pages"))
    texts = []
    for page in reader.pages:
        try:
            layout = page.extract_text(extraction_mode="layout") or ""
        except Exception:  # layout mode fails on some odd PDFs; plain mode still works
            layout = ""
        if layout and _gutter(layout.splitlines()) is not None:
            texts.append(_split_columns(layout))
        else:
            texts.append(page.extract_text() or "")
        _check_length("\n".join(texts))
    text = "\n".join(texts)
    if not text.strip():
        raise ValueError("No text found in this PDF. Scanned PDFs are not supported.")
    return text


def extract_text(filename: str, data) -> str:
    """Return the plain text of an uploaded resume file.

    `data` is the file's bytes or a binary file object (the API passes the
    upload's file so a huge file is not read into memory first). Raises
    ValueError with a message for the student when the file can't be used.
    """
    extension = Path(filename).suffix.lower().lstrip(".")
    if extension == "txt":
        return _read_txt(data)
    if extension == "docx":
        return _read_docx(data)
    if extension == "pdf":
        return _read_pdf(data)
    raise ValueError(f"Unsupported file type: .{extension}")


# --- structure ---------------------------------------------------------


_OTHER = "other:"  # prefix for the key of a section kept as written


def _section_of(line: str) -> str | None:
    """Section key if the line is a heading, None for ordinary text.

    Known headings map to education/experience/projects/skills. Other headings
    (all caps, or a common one like "Awards") get the key "other:<Heading>",
    and their lines are kept in Resume.other_sections.
    """
    heading = line.strip().rstrip(":").strip()
    lowered = heading.lower()
    for section, aliases in SECTION_ALIASES.items():
        if lowered in aliases:
            return section
    if _BULLET_RE.match(line) or not heading or _DATE_RE.fullmatch(heading):
        return None
    if lowered in OTHER_HEADINGS or (line.isupper() and len(line.split()) <= 4):
        return _OTHER + heading
    return None


def _split_dates(line: str) -> tuple[str, str]:
    match = _DATE_RE.search(line)
    if not match:
        return line.strip(), ""
    rest = (line[: match.start()] + line[match.end() :]).strip(" \t,|()-–—")
    return rest, match.group().strip()


def _strip_location(text: str) -> str:
    """Remove a printed location ("Austin, TX", "Remote") from a heading line."""
    return _LOCATION_RE.sub(" ", text).strip(" \t,|-–—")


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+", text.lower()))


def _looks_like_role(text: str) -> bool:
    return bool(_words(text) & _ROLE_WORDS)


def _looks_like_org(text: str) -> bool:
    return bool(_words(text) & _ORG_WORDS)


def _title_and_org(parts: list[str]) -> tuple[str, str]:
    """Role and employer from a heading's parts. Many templates print the
    employer first ("Apex Pumps / Intern"); swap when only the second part
    reads like a role, or only the first like an organization."""
    parts = [part for part in parts if part]
    if not parts:
        return "", ""
    first, rest = parts[0], ", ".join(parts[1:])
    if rest and (
        (_looks_like_role(rest) and not _looks_like_role(first))
        or (_looks_like_org(first) and not _looks_like_org(rest) and not _looks_like_role(first))
    ):
        return rest, first
    return first, rest


def _heading_parts(line: str) -> tuple[list[str], str]:
    """A heading line split into its parts, with dates and any location taken out."""
    rest, dates = _split_dates(line)
    rest = _strip_location(rest)
    return [part for part in _TITLE_SPLIT_RE.split(rest) if part.strip()], dates


def _parse_contact(lines: list[str]) -> Contact:
    contact = Contact(name=lines[0].strip() if lines else "")
    rest = " ".join(lines[1:])
    if email := _EMAIL_RE.search(rest):
        contact.email = email.group()
        rest = rest.replace(contact.email, " ")
    contact.links = [link.rstrip(".,|") for link in _LINK_RE.findall(rest)]
    for link in contact.links:
        rest = rest.replace(link, " ")
    if phone := _PHONE_RE.search(rest):
        contact.phone = phone.group().strip()
    return contact


def _school_and_degree(text: str) -> tuple[str, str]:
    """ "School — B.S. Biology" or "School, B.S. Biology" -> (school, degree)."""
    parts = [part for part in _STRONG_SPLIT_RE.split(text) if part.strip()]
    if len(parts) == 1 and "," in text:
        head, tail = text.rsplit(",", 1)
        if _DEGREE_RE.match(tail.strip()):
            parts = [head, tail]
    degrees = [part for part in parts if _DEGREE_RE.match(part.strip())]
    others = [part for part in parts if part not in degrees]
    return ", ".join(o.strip() for o in others), ", ".join(d.strip() for d in degrees)


def _parse_education(lines: list[str]) -> list[Education]:
    schools: list[Education] = []
    for line in lines:
        text = _BULLET_RE.sub("", line).strip()
        rest, dates = _split_dates(text)
        rest = _strip_location(rest)
        current = schools[-1] if schools else None
        if current and not rest and dates and not current.dates:
            current.dates = dates  # dates on their own line under the school
        elif current and not current.degree and _DEGREE_RE.match(rest):
            current.degree = rest  # "B.S. Biology   May 2027" under the school
            current.dates = current.dates or dates
        elif dates or not schools:
            school, degree = _school_and_degree(rest)
            schools.append(Education(school=school or rest, degree=degree, dates=dates))
        elif not current.degree:
            current.degree = text
        else:
            current.details = f"{current.details}; {text}" if current.details else text
    return schools


def _parse_entries(lines: list[str]) -> list[Entry]:
    entries: list[Entry] = []
    parts: list[list[str]] = []  # each entry's heading parts, from one or more lines
    for line in lines:
        if _BULLET_RE.match(line):
            if not entries:
                entries.append(Entry())
                parts.append([])
            entries[-1].facts.append(_BULLET_RE.sub("", line).strip())
            continue
        if entries and entries[-1].facts and line.strip()[:1].islower() and not _DATE_RE.search(line):
            entries[-1].facts[-1] += " " + line.strip()  # a bullet that wrapped onto a new line
            continue
        found, dates = _heading_parts(line)
        if entries and not entries[-1].facts:
            # Another heading line of the same entry (company under the role, dates on their own line).
            parts[-1] += found
            entries[-1].dates = entries[-1].dates or dates
            continue
        entries.append(Entry(dates=dates))
        parts.append(found)
    for entry, found in zip(entries, parts):
        entry.title, entry.organization = _title_and_org(found)
    return entries


def _parse_skills(lines: list[str]) -> list[str]:
    skills: list[str] = []
    for line in lines:
        text = _BULLET_RE.sub("", line)
        if ":" in text:  # "Languages: Python, Java"
            text = text.split(":", 1)[1]
        skills += [skill.strip() for skill in re.split(r"[,;|·•]", text) if skill.strip()]
    return skills


def _known_headings() -> list[str]:
    names = {alias for aliases in SECTION_ALIASES.values() for alias in aliases} | OTHER_HEADINGS
    return sorted(names, key=len, reverse=True)


# A heading stuck to the end of the line before it, as PDFs from LaTeX often
# extract ("305-555-0164Education", "SpanishActivities").
_GLUED_HEADING_RE = re.compile(
    r"^(.*[a-z0-9).])(" + "|".join(
        re.escape(h.title()) + "|" + re.escape(h.upper()) for h in _known_headings()
    ) + r"):?$"
)


def _unglue(line: str) -> list[str]:
    match = _GLUED_HEADING_RE.match(line.strip())
    return [match.group(1), match.group(2)] if match else [line]


def parse_resume_heuristic(text: str) -> Resume:
    """Rule-based parser: section headings, bullet markers, and dates.
    Works on conventionally laid-out resumes; needs no API key."""
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in (piece for raw in text.splitlines() for piece in _unglue(raw)):
        if not line.strip():
            continue
        section = _section_of(line.strip())
        if section is None:
            sections.setdefault(current, []).append(line.strip())
        else:
            current = section
    return Resume(
        contact=_parse_contact(sections["header"]),
        education=_parse_education(sections.get("education", [])),
        experience=_parse_entries(sections.get("experience", [])),
        projects=_parse_entries(sections.get("projects", [])),
        skills=_parse_skills(sections.get("skills", [])),
        other_sections=[
            Section(heading=_heading_case(key[len(_OTHER):]), lines=[_BULLET_RE.sub("", l).strip() for l in lines])
            for key, lines in sections.items()
            if key.startswith(_OTHER) and lines
        ],
    )


def _heading_case(heading: str) -> str:
    """ "HONORS AND AWARDS" -> "Honors and Awards"; leaves mixed case alone."""
    if not heading.isupper():
        return heading
    small = {"and", "of", "the", "in", "for", "&"}
    words = heading.lower().split()
    return " ".join(w if w in small and i else w.capitalize() for i, w in enumerate(words))


def _from_llm(text: str) -> Resume:
    data = llm.structure_resume(text)
    for entry in data["experience"] + data["projects"]:
        entry["facts"] = entry.pop("bullets")
    data["other_sections"] = [s for s in data.get("other_sections", []) if s.get("lines")]
    return Resume.from_dict(data)


def parse_resume(text: str) -> Resume:
    """Split draft text into a Resume. The draft's own bullets are stored as
    each entry's `facts`, so revisions can be checked against them.

    Uses the LLM when configured (handles unusual layouts) and falls back to
    the rule-based parser.
    """
    if llm.is_configured():
        try:
            return _from_llm(text)
        except (llm.LLMError, KeyError, TypeError):
            pass
    return parse_resume_heuristic(text)
