# T4 to T7: exported resumes

Written Dec 8, 2026. Covers the PDF and Word downloads (`resume_maxxer/pdf_export.py`, `resume_maxxer/docx_export.py`) and the download menu (`frontend/src/components/DownloadMenu.jsx`).

## T7: a second template and a Unicode font

**Two looks, in both PDF and Word.** The download menu now has a "Look (PDF and Word)" group with two choices. The choice is remembered on the device (`resume-maxxer.template`, cleared by "Clear all my data" like every other `resume-maxxer.*` key) and sent with each download. When Modern is chosen, the main button reads "Download PDF (Modern)". Plain text has no look.

| | Classic (default, unchanged layout) | Modern |
| --- | --- | --- |
| Name and contact | Centered, black | Left-aligned, navy name, grey contact line |
| Section headings | CAPS, bold, thin black rule | Title case, navy, slightly larger, navy rule |
| Entry heading | "Role, Employer" in bold, dates at the right | Role in bold with dates at the right, employer in grey italics underneath |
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

**Not checked:** Google Docs and LibreOffice (LibreOffice isn't installed on the machine used). **T4's done-when also needs two teammates to sign off on the look**; this table is the input for that, not the sign-off.

## T5: the page-count estimate against Word

The Results page warns before download when the resume runs past one page. The estimate is the PDF's page count (`pdf_export.page_count`). To check it, 17 resumes were exported to Word in both looks (34 files) and opened in Word, which reported its own page count (`ComputeStatistics(wdStatisticPages)`). There were 10 short resumes (the parser test set) and 7 resumes built to cross the page boundary: the demo resume plus 4, 6, 7, 8, 9, 10 and 12 extra three-bullet entries.

| | Estimate matches Word |
| --- | --- |
| Before the Word line height matched the PDF | 32 of 34 |
| After (shipped) | **33 of 34** |

The one miss is the classic look with 6 extra entries: the estimate says 2 pages, and Word fits it on 1, because Calibri wraps one long bullet fewer times than Helvetica. Both misses were right at the boundary, and both erred toward warning the student, not toward hiding a second page.

## T6: reading the exported files back

`python -m evaluation.ats_check` exports the 10 parser-set people in both formats and both looks (40 files), reads each one back, and checks the fields an applicant tracking system fills in: name, email, phone, skills, and each job's title, employer and dates.

| File type | Fields right |
| --- | --- |
| Word, classic | 100% |
| Word, modern | 100% |
| PDF, classic | 100% |
| PDF, modern | 100% |

Before the T4 changes, PDF text came out with dates glued to the front of every heading, so a reader splitting on lines would have mixed dates into titles.

**This is not the T6 test the story asks for.** The reader here is our own text extraction and rule-based parser. It shows the files keep their text in reading order, in a shape a parser can split, and nothing more: the same code wrote the files. Installing a third-party parser was not possible in this session. To finish T6, run the same script with a free parser wrapped in a small script that prints JSON (the shape is in the script's docstring), for example:

```
python -m evaluation.ats_check --command "node openresume_parse.js {file}"
```

OpenResume's parser (open source, PDF only) or a trial of a commercial parser such as Affinda are options. Record what the parser was, its version, and the table it prints here.
