# T4 to T7: exported resumes

Written Dec 8, 2026. Covers the PDF and Word downloads (`resume_maxxer/pdf_export.py`, `resume_maxxer/docx_export.py`) and the download menu (`frontend/src/components/DownloadMenu.jsx`).

## T7: a second template and a Unicode font

**Two looks, in both PDF and Word.** The download menu now has a "Look (PDF and Word)" group with two choices. The choice is remembered on the device (`resume-maxxer.template`, cleared by "Clear all my data" like every other `resume-maxxer.*` key) and sent with each download. When Modern is chosen, the main button reads "Download PDF (Modern)". Plain text has no look.

| | Classic (default) | Modern |
| --- | --- | --- |
| Name and contact | Centered, black | Left-aligned, navy name, grey contact line |
| Section headings | Bold capitals, thin black rule | Bold capitals, navy, slightly larger, thicker navy rule |
| Entry heading | Role in bold with dates at the right, employer in italics underneath | The same, with the employer and dates in grey |
| Bullets | • | • in navy |

The API takes the choice as `template` in the body of `POST /api/export/pdf` and `/docx` (`"classic"` or `"modern"`, default classic); anything else gets a 400. Both looks are one column of plain paragraphs, with no tables or text boxes.

**Unicode names in the PDF.** The PDF used fpdf2's built-in Helvetica, which covers Latin-1 only, so "Łukasiewicz" or "Петрова" printed as question marks. When every character fits Latin-1 (after smart quotes and dashes are mapped to plain ones), Helvetica is still used and the file looks as before. Otherwise the bundled DejaVu Sans (`resume_maxxer/fonts/`, Bitstream Vera license, in `LICENSE_DEJAVU.txt`) is embedded, at 10 pt instead of 10.5 because it runs wider. It covers accented Latin, Greek and Cyrillic. **Chinese, Japanese and Korean still print as empty boxes**: DejaVu has no CJK glyphs, and a CJK font would add 10 MB or more to the repository. Word files never had this problem, because Word picks fonts itself.

## T4: polish

| Change | Why |
| --- | --- |
| PDF entry headings are written before their dates | Text extraction used to read "May 2028North Valley University", with dates first and run together. Now it reads "North Valley University May 2028", which matters for tracking systems (T6). |
| PDF bullets are a real "•" character (from DejaVu, even in Helvetica resumes) | The old "-" looked unfinished. A drawn dot would leave no character in the text at all. fpdf2 embeds only the glyphs used, so this adds a few KB. |
| A section or entry heading is never the last line on a page | It moves to the next page with its first lines (PDF: a space check before each heading; Word: "keep with next"). A test grows a resume one entry at a time and checks every page break. |
| Word body text is 10.5 pt with an exact 5 mm line, like the PDF | The two files now break pages in the same places (see T5). The name line keeps single spacing so a 20 pt name isn't clipped. |
| Word bullets have a tighter hanging indent, and a little space after each entry | Easier to scan |
| Title, author and subject are set in both files | Shows the student's name instead of "python-docx" or nothing in file properties and PDF viewers |

**Checked in Word:** all 34 Word files from the T5 check (17 resumes in both looks) opened in Word 16 read-only, with no repair prompt. Two of them, one per look, were saved to PDF from Word and inspected: same layout as our PDF, headings and dates aligned, bullets indented. Calibri is narrower than Helvetica, so a long bullet can fit on one line in Word and wrap in the PDF.

**Checked in Google Docs and LibreOffice (Dec 8, after the T6 layout change):** four Word files (the demo resume in both looks, a two-page Classic resume, and a Modern resume with a Certifications section) were uploaded to Google Drive as Google Docs and exported back as PDF, and converted with LibreOffice 26.8 (`soffice --headless --convert-to pdf`). Both opened every file without complaint. Each kept the layout: centered or left-aligned header, ruled capital headings, dates right-aligned on the role line, employer in italics underneath, indented bullets, navy accents in Modern. Page counts matched ours (1, 1, 2, 1), and the two-page file broke between sections in both. Both embedded Calibri, the font the Word file asks for: Google Docs has it, and LibreOffice used the copy installed with Windows. LibreOffice on a machine without Calibri would substitute another font, which can move line breaks; that case wasn't tested. Side-by-side renders from all four (our PDF, Word, Google Docs, LibreOffice): `evaluation/reviews/t4_renders/`.

**Sign-off:** the team is now one person, so the done-when's "two teammates sign off" becomes one reviewer's sign-off, recorded with `python -m evaluation.review_page` (see `evaluation/reviews/`).

## T5: the page-count estimate against Word

The Results page warns before download when the resume runs past one page. The estimate is the PDF's page count (`pdf_export.page_count`). To check it, 17 resumes were exported to Word in both looks (34 files) and opened in Word, which reported its own page count (`ComputeStatistics(wdStatisticPages)`). There were 10 short resumes (the parser test set) and 7 resumes built to cross the page boundary: the demo resume plus 4, 6, 7, 8, 9, 10 and 12 extra three-bullet entries.

| | Estimate matches Word |
| --- | --- |
| Before the Word line height matched the PDF | 32 of 34 |
| After matching line heights | 33 of 34 (one miss right at the boundary, warning when Word fit one page) |
| **After the T6 layout change (shipped)** | **34 of 34** |

Calibri is narrower than Helvetica, so a long bullet can still wrap once more in the PDF than in Word; the estimate errs toward warning.

## T6: reading the exported files back

`python -m evaluation.ats_check` exports the 10 parser-set people in both looks, reads each file back with a parser, and checks the fields an applicant tracking system fills in: name, email, phone, skills, and each job's title, employer and dates. `--command` runs any outside parser; `--formats pdf` limits it to PDFs.

**Independent parser: OpenResume.** [OpenResume](https://github.com/xitanggg/open-resume)'s open-source parser (commit `4f8255a`, Oct 2024) was built to show how a tracking system reads a resume. It reads PDFs only. Setup: `evaluation/openresume/README.md`. It is one heuristic parser, not a commercial ATS.

| PDF look | Name | Email | Phone | Skills | Job titles | Employers | Job dates |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Classic, first version | 100% | 100% | 100% | 100% | **0%** | **0%** | 100% |
| Modern, first version | 100% | 100% | 100% | 70% | 80% | 80% | 100% |
| Classic, shipped | 100% | 100% | 100% | 100% | 80% | 80% | 100% |
| Modern, shipped | 100% | 100% | 100% | 100% | 80% | 80% | 100% |

What it found, and what changed:
- **Classic's "Role, Employer" on one line** was read as all employer and no title, in every file. OpenResume, like most parsers, expects the role and the employer on separate lines. Both looks now put the employer on its own line under the role. This costs one line per entry.
- **Modern's title-case headings** weren't recognized as headings: OpenResume finds a section by a bold, all-capitals line (or a few known words like Experience). So Certifications, Activities and Languages ran into Skills. Both looks now use bold capitals for headings.
- **Still wrong (20% of jobs):** "Camp Counselor" and "Barista" are read as employers, in both looks. OpenResume recognizes a job title by a fixed word list (Assistant, Intern, Engineer...) and these aren't on it. That is the parser's limit, not the layout's; a student with an unusual title may see the same in a real ATS.

**Our own reader** (the default, `python -m evaluation.ats_check`) reads 100% of fields in every format and look, before and after these changes. It is our own text extraction and rule-based parser, so it only shows the text stays in reading order; it could not find either problem above, which is why the independent run matters.

**Word files: resume-parser.** The open-source [`resume-parser`](https://github.com/perminder-klair/resume-parser) npm package (v1.1.0, ISC license) reads .docx files, which OpenResume can't. It is a rule-based parser of the kind early ATS products used: it finds sections by heading words and pulls the name, email and phone with patterns. It is not split into jobs, so it returns the Experience section as one block of text; for it, `ats_check` counts a job's title, employer and dates as right when all of them land in the Experience section. That is weaker than OpenResume's per-job fields. Setup and the four small fixes the wrapper needs to run the package at all (the package fetches linked GitHub and LinkedIn pages, which is switched off; plus two packaging bugs): `evaluation/resume_parser/parse.js`.

| Word look | Name | Email | Phone | Skills | Job titles in Experience | Employers in Experience | Dates in Experience |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Classic | 100% | 100% | 100% | 90% | 100% | 100% | 100% |
| Modern | 100% | 100% | 100% | 90% | 100% | 100% | 100% |

The one miss (both looks): the package's list of section headings has no "Activities", so that section ran into Skills. Students with an unusual section name may see the same in a real ATS. Also: the demo resume's phone "555-0102" has no area code, and the package's phone pattern requires one; every parser-set resume has a full number. Run it with:

```
cd evaluation/resume_parser && npm install --ignore-scripts && cd ../..
python -m evaluation.ats_check --formats docx --command "node evaluation/resume_parser/parse.js {file}"
```

**T6 is done:** the exported Word file went through a free parser not written by us (resume-parser), and so did the PDF (OpenResume). Both read 100% of contact details. Neither is a commercial ATS, and both are rule-based; a trial of a commercial parser would be a stronger check.
