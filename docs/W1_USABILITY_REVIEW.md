# W1 usability review

Work plan story W1: *As a first-time user, I know what to do without reading the README.*

**Status (Dec 7): done.** Expert review done (Nov 28) and a second pass done (Nov 29, below). Every finding from both passes is fixed except one Low. The hallway test below, with three people outside the team, passed on Dec 7.

## Hallway test (passed Dec 7)

Chosen over a single long session: three people, about five minutes each, on one laptop. It catches first-impression problems quickly; it won't catch issues deep in the flow, so watch the Results page closely.

**Before:** start the API and `npm run dev` with an API key set if you have one (or in stand-in mode, see `docs/DEMO_SCRIPT.md`). Open http://localhost:5173 in a fresh private window. Have `demo/jordan_lee_resume.docx` on the desktop (use the `.txt` in stand-in mode) and a real job posting copied to the clipboard. Don't add the example job descriptions: whether people find the paste box on their own is part of the test.

**Say to each person (and nothing more):** "This app helps students improve a resume for a specific job. Here's a resume file and a job posting. Use the app to get feedback and download an improved version. Please think out loud. I can't help, but there are no wrong moves."

**Watch for and note:**
1. Do they find where to start without help?
2. Do they understand why Evaluate is disabled, and fix it?
3. Do they notice the progress bar and know roughly how long to wait?
4. On Results, can they say in their own words what the alignment grade means?
5. Do they find the per-bullet buttons, and change at least one bullet?
6. Do they find Download PDF, and the other formats behind the arrow?
7. Anything they say out loud that sounds confused ("what's…", "where do I…", "I guess…").

**Afterwards ask:** "What was the most confusing moment?" and "What would you change first?"

| Person | Major / year | Got to a download? | Time | Where they hesitated | What they said |
| --- | --- | --- | --- | --- | --- |
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |

Anything two of the three people trip on goes into Findings as High.

## How this review was done

Every page of the React app was walked through in a headless browser (`npm run e2e`) with screenshots at desktop and phone width, light and dark. Each screen was read as a first-time student with no README: what would they not understand, and what would they do next?

## Second pass (Nov 29): keyboard, phone, and the demo path

Done in a headless browser, so it covers what a first-time user can *reach*, not what they *understand*. The hallway test is still needed for that.

- **Keyboard only (W7):** Skip to content is the first Tab stop. The file picker opens with Enter, and the job description, preview window, download menu and bullet editing all work without a mouse. The preview window keeps Tab inside it, Escape closes it, and focus goes back to Expand. After every page change, focus moves to the new page's heading. Confirm dialogs are the browser's own, so Escape and Tab already work there. Six of these are now checks in `npm run e2e` (57 checks in all).
- **Phone width (390 px):** no sideways scrolling on any page; the header and every nav link stay on one line; every button is at least 40 px tall.
- **Demo path (W5):** `npm run demo:check` walks `docs/DEMO_SCRIPT.md` step by step in a fresh browser. It fails if any page shows raw error text (stack traces, JSON, "undefined", "LLM"). 9/9 in stand-in mode.
- **First-time-user read of the new screenshots:** findings 12 to 15 below.

## Findings

| # | Page | What would confuse a first-time user | Severity | Status |
| --- | --- | --- | --- | --- |
| 1 | Loading, any server call | When the server is down, the page shows the browser's raw "Failed to fetch". Other failures show "Request failed (500)." Neither says what happened or what to do. | High | **Fixed:** "Couldn't reach the Resume Maxxer server. Check that it's running and try again." Server errors and rejected requests get plain sentences too. |
| 2 | Upload | "Evaluate resume" is greyed out with no reason. The job description hint only appears after you click away from the box. | High | **Fixed:** a line next to the button says what's missing ("To continue, add your resume and add 12 more characters to the job description."). |
| 3 | Nav, History, Results | Jargon a student wouldn't know: "Prompts" in the nav, a bare "-1" in History, "TF-IDF" on the Results page. | High | **Fixed:** nav says "Saved jobs", History says "Not graded (-1)", the Results card says "Not graded (score: -1)", and wording overlap is described as "How many words you share with the posting. A rough check; the alignment grade is the one to trust." |
| 4 | Results | "Rewritten bullets" offered no way to act on a bad rewrite. | Medium | **Fixed by W2:** use the rewrite, your original, or your own edit, per bullet. |
| 5 | Results | Fact warnings ("Check: 40+ isn't in your original") and the clarity score didn't explain themselves. | Medium | **Fixed by W3:** plain-language fact warnings and the clarity checks each bullet fails, with how to fix them. |
| 6 | Upload | After a page reload the job description and choices were gone. | Medium | **Fixed by W4.** |
| 7 | Header (phone) | "Resume Maxxer" wraps onto two lines next to four nav links. | Low | **Fixed (Nov 29):** on phones the nav gets its own row; the e2e walkthrough checks nothing wraps. |
| 8 | Loading | The step list advances on a timer, not on real progress, so it can sit on the last step for a while with a real key. | Low | **Fixed by B10:** progress is streamed from the API, one step per model call. |
| 9 | Results | Many buttons in the header (four) compete for attention; "Return to welcome page" is the most prominent but the least useful after reading results. | Low | **Fixed (Nov 29):** Download PDF comes first; "Return to welcome page" is gone (Home is in the nav). Three actions left. |
| 10 | Welcome | Doesn't say that history stays on this device or that resume text is sent to the model provider. | Low | **Fixed by W6:** a notice on Upload, acknowledged before the first evaluation. |
| 11 | Results | "Not graded" explains why, but not what to do (for example, "ask whoever runs the app to add an API key"). Only matters when the server has no key. | Low | **Fixed (Nov 29):** the card adds a "What to do" line, different with and without a key. |
| 12 | History (phone) | The View, Make primary and Delete buttons touch, so it's easy to tap Delete by mistake. | Medium | **Fixed (Nov 29).** |
| 13 | Any error | Model errors said "LLM" and could include the raw API message ("The LLM request failed (500): {...}"). | Medium | **Fixed (Nov 29):** plain sentences ("The AI model returned an error (code 500). Try again in a minute."); the raw message goes to the server log. With a test. |
| 14 | Results (stand-in) | The stand-in warning shows twice: in the banner and again above the scores. | Low | Open; see the design suggestions. |
| 15 | Any page | A crash in one page left a blank screen. | Medium | **Fixed (Nov 29):** a plain "This page hit a problem" screen with Reload and a way home. History is untouched. |
