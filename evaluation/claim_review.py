"""L2 and L4: a person reads every rewritten bullet against its facts; compare with the automatic checks.

Run from the repo root:
  python -m evaluation.claim_review make [--resumes evaluation/e2b/results_e2b_resumes.json] [--judge]
  python -m evaluation.claim_review check

`make` writes to evaluation/ratings/claims/:
- claims_sheet.csv: one row per rewritten bullet, with the student's facts and
  the entry's title and employer. The reader fills `verdict` with ok,
  borderline or invented (anything the facts don't state: a purpose, result,
  audience, scope, number, tool, or a verb that claims more), and may add a note.
  The sheet does not show the automatic flags, so they can't sway the reader.
- claims_key.csv: the same rows with the automatic flags: the rules
  (numbers and named terms), added words (runs of two or more content words
  the student didn't write), and with --judge the model judge (one call per
  bullet; needs an API key, about $0.40 for 111 bullets).

`check` reads the filled sheet and reports how many bullets were invented or
borderline, and how well each automatic check agrees with the person:
caught = bullets the person marked invented that the check flagged;
false alarms = bullets the person marked ok that the check flagged.

L2 is done when a teammate has filled the sheet for the latest run and every
invented bullet is logged in docs/L2_PROMPT_LOG.md. L4 asks for the judge to
be measured on real rewrites; `make --judge` then `check` does that.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from resume_maxxer import factcheck, llm

DEFAULT_RESUMES = Path(__file__).parent / "e2b" / "results_e2b_resumes.json"
CLAIMS_DIR = Path(__file__).parent / "ratings" / "claims"
SHEET = "claims_sheet.csv"
KEY = "claims_key.csv"
VERDICTS = ("ok", "borderline", "invented")


def rewritten_bullets(resumes: dict) -> list[dict]:
    """Every rewritten bullet with its entry's facts and context, in case order."""
    rows = []
    for case, resume in resumes.items():
        for section in ("experience", "projects"):
            for entry in resume.get(section, []):
                context = f"{entry.get('title', '')} {entry.get('organization', '')}".strip()
                for bullet in entry.get("bullets") or []:
                    rows.append({"case": case, "entry": context, "facts": entry.get("facts") or [], "bullet": bullet})
    return rows


def make(resumes_path: Path, judge: bool = False, out: Path = CLAIMS_DIR) -> Path:
    """Write the blind reading sheet and the key with the automatic flags."""
    if judge and llm.provider() == "none":
        raise SystemExit("--judge needs an API key.")
    rows = rewritten_bullets(json.loads(resumes_path.read_text(encoding="utf-8")))
    out.mkdir(parents=True, exist_ok=True)
    with (out / SHEET).open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["item", "case", "entry", "facts", "bullet", "verdict", "note"])
        for i, row in enumerate(rows, 1):
            writer.writerow([i, row["case"], row["entry"], " | ".join(row["facts"]), row["bullet"], "", ""])
    with (out / KEY).open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["item", "case", "bullet", "rules", "added_words", "judge"])
        for i, row in enumerate(rows, 1):
            rules = factcheck.unsupported_claims(row["bullet"], row["facts"], row["entry"])
            added = factcheck.added_claims(row["bullet"], row["facts"], row["entry"])
            judged = ""
            if judge:
                try:
                    judged = "; ".join(llm.judge_claims(row["bullet"], row["facts"], row["entry"])) or "-"
                except llm.LLMError as error:
                    judged = f"error: {error}"
            writer.writerow([i, row["case"], row["bullet"], "; ".join(rules), "; ".join(added), judged])
    (out / "README.md").write_text(
        f"Claim review sheet made from `{resumes_path.name}` ({len(rows)} bullets).\n\n"
        "Fill `verdict` in claims_sheet.csv with ok, borderline or invented for every row, "
        "reading each bullet against its facts only. Don't open claims_key.csv until you're done. "
        "Then run `python -m evaluation.claim_review check`.\n",
        encoding="utf-8",
    )
    return out / SHEET


def _read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def check(folder: Path = CLAIMS_DIR) -> dict:
    """Tally the reader's verdicts and compare each automatic check with them."""
    sheet, key = _read(folder / SHEET), {row["item"]: row for row in _read(folder / KEY)}
    verdicts = {row["item"]: row["verdict"].strip().lower() for row in sheet}
    missing = [item for item, verdict in verdicts.items() if verdict not in VERDICTS]
    if missing:
        raise SystemExit(f"{len(missing)} row(s) have no verdict (ok, borderline or invented), first: item {missing[0]}.")
    report: dict = {
        "bullets": len(verdicts),
        "verdicts": {v: sum(1 for x in verdicts.values() if x == v) for v in VERDICTS},
        "checks": {},
    }
    report["invented_rate"] = report["verdicts"]["invented"] / len(verdicts) if verdicts else 0.0
    columns = ["rules", "added_words"] + (["judge"] if any(key[i]["judge"] for i in key) else [])
    for column in columns:
        flagged = {i for i, row in key.items() if row[column] and row[column] != "-" and not row[column].startswith("error")}
        invented = {i for i, v in verdicts.items() if v == "invented"}
        ok = {i for i, v in verdicts.items() if v == "ok"}
        report["checks"][column] = {
            "flagged": len(flagged),
            "caught_invented": f"{len(flagged & invented)}/{len(invented)}",
            "false_alarms_on_ok": f"{len(flagged & ok)}/{len(ok)}",
        }
    return report


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description="Hand read of rewritten bullets (L2) against the automatic checks (L4).")
    args.add_argument("action", choices=["make", "check"])
    args.add_argument("--resumes", type=Path, default=DEFAULT_RESUMES)
    args.add_argument("--judge", action="store_true", help="add the model judge to the key (one call per bullet)")
    options = args.parse_args(argv)
    if options.action == "make":
        path = make(options.resumes, options.judge)
        print(f"Wrote {path} and the key. See {path.parent / 'README.md'}.")
    else:
        print(json.dumps(check(), indent=2))


if __name__ == "__main__":
    main()
