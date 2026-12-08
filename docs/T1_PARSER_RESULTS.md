# T1 and T2: the rule-based parser on common resume layouts

Written Dec 8, 2026. Covers the rule-based parser (`parser.parse_resume_heuristic`), which runs whenever no API key is set or the model's structuring call fails. With a key, the app structures uploads with the model first (`llm.structure_resume`); that path was not part of this test.

## The test set

`evaluation/parser_set/` has 10 resumes, one per layout, each with an answer file (`<name>.expected.json`). `python -m evaluation.parser_set.make_parser_set` rebuilds them; the three LaTeX ones need `pdflatex`, and their `.tex` sources and PDFs are committed.

**Limit: these are generated, not collected.** The story asked for real templates from Word, Google Docs and Overleaf. Each file here copies the structure of a common template (where the dates sit, how the employer and role are ordered, what the bullets are made of, tables and columns), and the content is made up. The PDFs come from real tools (pdflatex and fpdf2), so their text extraction shows real behaviour such as LaTeX bullets turning into U+FFFD. A real Word, Google Docs or Canva export can still behave differently. The answer files were written from the printed content, not from the parser's output.

| File | Copies | What makes it hard |
| --- | --- | --- |
| `word_classic.docx` | Word's simple resume | Nothing: same shape as our own export |
| `word_table.docx` | Word template built on tables | Employer above role, location and dates in a second cell |
| `word_twocol.docx` | Two-column Word template | Sidebar with a "Contact" heading; read before the main column |
| `gdocs_headings.docx` | Google Docs "Serif" | "Employer, City, ST — Role"; dates in capitals on their own line; list items marked on the paragraph |
| `gdocs_modern.docx` | Google Docs "Modern Writer" | "Role / Employer"; typed ● bullets; skills split by middle dots |
| `overleaf_jake.pdf` | Jake's Resume (LaTeX) | Locations and dates right-aligned; bullets extract as U+FFFD with no space |
| `overleaf_twocol.pdf` | AltaCV/Deedy-style two columns (LaTeX) | Headings stuck to the end of the line before them ("305-555-0164Education") |
| `moderncv.pdf` | moderncv "classic" (LaTeX) | Dates in a left margin column; "School, B.S. ..." on one line |
| `word_export.pdf` | A Word resume saved as PDF | "Role - Employer" with dates at the right |
| `plain_text.txt` | Text pasted into a form | "Employer -- Role, dates"; grouped skills ("Software: ...") |

## Results

`python -m evaluation.score_parser evaluation/parser_set` checks 10 fields per file (name, email, phone, education, skills, other sections, and the headings and bullets of experience and projects).

| File | Before T2 fixes | After |
| --- | --- | --- |
| word_classic.docx | 10/10 | 10/10 |
| word_export.pdf | 10/10 | 10/10 |
| moderncv.pdf | 9/10 (education) | 10/10 |
| plain_text.txt | 9/10 (experience headings) | 10/10 |
| word_table.docx | 8/10 (education, experience headings) | 10/10 |
| word_twocol.docx | 7/10 (email, phone, other sections) | 10/10 |
| gdocs_headings.docx | 6/10 (education, other sections, experience headings and bullets) | 10/10 |
| gdocs_modern.docx | 4/10 (education, skills, other sections, experience and project headings, project bullets) | 10/10 |
| overleaf_twocol.pdf | 3/10 (email, phone, education, skills, other sections, experience headings and bullets) | 10/10 |
| overleaf_jake.pdf | 1/10 (everything but other sections) | 10/10 |
| **Overall** | **67% of fields** | **100%** |

By field before the fixes: education 4/10, experience headings 4/10, other sections 6/10, email, phone, skills and experience bullets 7/10 each.

100% after the fixes means the parser now handles these ten layouts. It doesn't mean it handles all layouts: the fixes were made while looking at these files. The real check is new files the fixes have not seen (see "What's left").

## What was wrong, and the T2 fix for each

Each fix has a test in `tests/test_parser_layouts.py`, and the whole set is scored in CI by the same file.

1. **A date line in capitals was read as a section heading.** "SEPTEMBER 2025 - PRESENT" is short and all capitals, which is the rule for an unknown heading, so everything under it became an extra section. A line that is only a date is now never a heading.
2. **Bullets from LaTeX PDFs weren't recognized.** Itemize bullets extract as U+FFFD with no space after them. Symbol glyphs (•, ●, ➢, ▸, U+F0B7 from Word's Symbol font, U+FFFD, and others) now count as bullet markers without a following space. ASCII markers such as "-" and "*" still need one, so "-5%" is not a bullet.
3. **Right-aligned dates were read as a second column.** Jake's template leaves a gap down the page where dates and locations sit, so the T2 column splitter split it and cut the centered email in half. Now the page is kept whole when most right-hand pieces are dates or locations, and a line that crosses the gap is never cut.
4. **Employer printed before the role.** Five layouts put the employer first ("Apex Pumps / Manufacturing Intern"). The parser now swaps the two when only the second part contains a role word (intern, assistant, analyst, engineer...) or only the first contains an organization word (university, department, lab, hospital...). When neither part matches, it keeps the order as printed.
5. **Locations glued onto the employer.** "Austin, TX" (a city and a US state code) and "Remote" are dropped from entry and education headings when they stand apart: at the start, or after a comma, dash, bar, tab or wide gap.
6. **More separators.** " — ", " -- ", " / ", " · " and wide gaps (from layout-mode PDF text) now split headings, and middle dots and bullets split skill lists.
7. **Education spread over lines or joined on one.** A date on its own line now belongs to the school above it. "B.S. Biology  May 2027" under a school fills in that school instead of starting a new one. "School — B.S. Biology" and "School, B.S. Biology" split into school and degree.
8. **Contact under a heading.** Two-column templates put contact details under "Contact"; those lines now count as the header.
9. **Headings stuck to the previous line.** "305-555-0164Education" and "SpanishActivities" (from LaTeX PDFs) are split when the line ends in a known heading.
10. **Wrapped bullets.** A line under a bullet that starts in lower case and has no date joins that bullet instead of starting a new entry.

The demo resumes (`demo/`) and the e2e fixtures parse the same as before, except that "North Valley University, B.S. Information Systems" now splits into school and degree. Stand-in mode is unaffected: it uses recorded model parses, not these rules.

## What's left

- Run the same scoring on real files the fixes have not seen. Put them in `data/resumes/` (git-ignored) with answer files, then run `python -m evaluation.score_parser`. Real Word, Google Docs and Canva exports, a scanned PDF (should give the "no text found" message) and a non-English resume are the most useful additions.
- The role and employer swap works from word lists. A role with no listed word ("Barista" is listed, "Sous Chef" is not) next to an employer with no listed word keeps the printed order, which can be wrong.
- Only US state codes are recognized as locations. "Toronto, ON" or "London, UK" stay in the employer field.
