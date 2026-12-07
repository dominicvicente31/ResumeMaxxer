"""L1: call every LLM function once and report what came back.

Run from the repo root once ANTHROPIC_API_KEY is in .env:
  python -m resume_maxxer.smoke

Checks draft_bullets, revise_bullets, advise, structure_resume,
score_alignment, and judge_claims on one small made-up resume, then prints
pass/fail per function, token counts, and the reply so a person can read it.
Exits with status 1 if any call fails, so it can gate the first real
evaluation run (E2).
"""

from __future__ import annotations

import json
import sys

from resume_maxxer import llm
from resume_maxxer.models import Entry

RESUME = """Sam Rivera
sam@example.edu

EXPERIENCE
Student Assistant, University Library
• organized circulation records
• used Excel pivot tables

SKILLS
SQL, Excel
"""
JOB = "Data analyst intern. Write SQL queries, build Tableau dashboards, and present findings to managers every week."


def main() -> int:
    print(f"Provider: {llm.provider()}  Model: {llm._model()}")
    if llm.provider() == "none":
        print("No API key found. Put ANTHROPIC_API_KEY in .env (see .env.example) and run again.")
        return 1
    checks = {
        "draft_bullets": lambda: llm.draft_bullets(Entry(title="Student Assistant", facts=["organized circulation records"]), JOB),
        "revise_bullets": lambda: llm.revise_bullets(["organized circulation records", "used Excel pivot tables"], JOB),
        "advise": lambda: llm.advise(RESUME, JOB),
        "structure_resume": lambda: llm.structure_resume(RESUME),
        "score_alignment": lambda: llm.score_alignment(RESUME, JOB),
        "judge_claims": lambda: llm.judge_claims(
            "Organized circulation records, improving checkout speed", ["organized circulation records"]
        ),
    }
    failures = 0
    for name, call in checks.items():
        with llm.track_usage() as usage:
            try:
                result = call()
                ok = not (name == "score_alignment" and result["score"] == llm.UNSCORABLE)
            except llm.LLMError as error:
                result, ok = f"LLMError: {error}", False
        failures += not ok
        text = result if isinstance(result, str) else json.dumps(result, indent=2)
        print(f"\n[{'PASS' if ok else 'FAIL'}] {name}  ({usage['calls']} call, "
              f"{usage['inputTokens']} in / {usage['outputTokens']} out tokens)")
        print(text[:1200])
    print(f"\n{len(checks) - failures}/{len(checks)} functions worked.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
