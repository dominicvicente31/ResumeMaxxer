"""Stand-in LLM: replies written ahead of time instead of a Claude API call.

Used only when RESUME_MAXXER_LLM=standin. It lets the app, the API and the
evaluation run end to end before the team has an API key: someone (a person,
or an assistant such as Claude Code acting as the model) reads each pending
request and writes the reply the model should give.

How it works:
- Every request is keyed by a hash of (system prompt, prompt, schema).
- A request with a recorded reply in REPLIES_PATH gets that reply.
- Any other request is saved to PENDING_PATH and fails with LLMError, so the
  app falls back exactly as it does when a real call fails.
- `python -m resume_maxxer.standin pending` lists what still needs a reply;
  `python -m resume_maxxer.standin add <key> <reply-file>` records one.

Results made this way are NOT Claude API results: different author, no
sampling, and whoever writes the replies can see the test cases. The
evaluation, the API and the frontend label them "stand-in".
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from pathlib import Path

STANDIN_DIR = Path(
    os.environ.get("RESUME_MAXXER_STANDIN_DIR") or Path(__file__).parent.parent / "evaluation" / "standin"
)
REPLIES_PATH = STANDIN_DIR / "replies.json"
PENDING_PATH = STANDIN_DIR / "pending.json"

_lock = threading.Lock()


def request_key(prompt: str, system: str, schema: dict | None) -> str:
    """Short stable hash of a model request, used to look up its pre-written reply."""
    payload = json.dumps([system, prompt, schema], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _kind(schema: dict | None) -> str:
    if schema is None:
        return "text"
    return "json:" + ",".join(schema.get("required", []))


def complete(prompt: str, system: str, schema: dict | None) -> str:
    """The recorded reply for this request, or LLMError after saving it as pending."""
    from resume_maxxer.llm import LLMError

    key = request_key(prompt, system, schema)
    with _lock:
        replies = _load(REPLIES_PATH)
        if key in replies:
            return replies[key]["reply"]
        pending = _load(PENDING_PATH)
        pending[key] = {"kind": _kind(schema), "system": system, "prompt": prompt, "schema": schema}
        _save(PENDING_PATH, pending)
    raise LLMError(
        "Stand-in mode has no reply recorded for this request yet "
        f"(key {key}). See evaluation/standin/README.md."
    )


def add_reply(key: str, reply: str, note: str = "") -> None:
    """Record a reply and drop the request from the pending list."""
    with _lock:
        pending = _load(PENDING_PATH)
        request = pending.pop(key, None)
        replies = _load(REPLIES_PATH)
        entry = {"reply": reply}
        if request:
            entry["kind"] = request["kind"]
            entry["prompt_start"] = request["prompt"][:160]
        if note:
            entry["note"] = note
        replies[key] = entry
        _save(REPLIES_PATH, replies)
        _save(PENDING_PATH, pending)


def _main(argv: list[str]) -> None:
    if argv[:1] == ["pending"]:
        pending = _load(PENDING_PATH)
        for key, request in pending.items():
            print(f"{key}  {request['kind']}  {request['prompt'][:90]!r}")
        print(f"{len(pending)} pending request(s) in {PENDING_PATH}")
    elif argv[:1] == ["add"] and len(argv) == 3:
        add_reply(argv[1], Path(argv[2]).read_text(encoding="utf-8"))
        print(f"Recorded reply for {argv[1]}")
    elif argv[:1] == ["import"] and len(argv) == 2:
        # {key: reply}: a string is stored as is, a list as {"bullets": [...]},
        # any other JSON value is stored as its JSON text.
        replies = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        for key, reply in replies.items():
            if isinstance(reply, list):
                reply = {"bullets": reply}
            add_reply(key, reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False))
        print(f"Recorded {len(replies)} replies from {argv[1]}")
    else:
        print(
            "usage: python -m resume_maxxer.standin pending | add <key> <reply-file> | import <replies.json>"
        )


if __name__ == "__main__":
    _main(sys.argv[1:])
