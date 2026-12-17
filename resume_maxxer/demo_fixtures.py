"""Saved replies for the demo's example inputs (adapted from the Live Demo Kit).

In replay and hybrid mode (demo_guard), /api/evaluate serves a saved reply
when the resume text and job description match an example exactly, so the
examples cost nothing and work without an API key.

    DEMO_FIXTURES_DIR   where the replies live          (default: demo_fixtures/ at the repo root)
    DEMO_RECORD         "1" saves each live reply as a fixture (local use only)

Record locally against the real model, read the JSON, and commit it. Use
fictional people only.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_DIR = Path(__file__).parent.parent / "demo_fixtures"


def _dir() -> Path:
    return Path(os.environ.get("DEMO_FIXTURES_DIR") or DEFAULT_DIR)


def fixture_key(endpoint: str, payload: Any) -> str:
    """Stable key for an endpoint and payload (key order and spacing don't matter)."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(f"{endpoint}:{canonical}".encode("utf-8")).hexdigest()[:16]


def _path(endpoint: str, payload: Any) -> Path:
    slug = endpoint.strip("/").replace("/", "_") or "root"
    return _dir() / f"{slug}-{fixture_key(endpoint, payload)}.json"


def lookup(endpoint: str, payload: Any) -> Any | None:
    """The saved reply for exactly this input, or None."""
    path = _path(endpoint, payload)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))["response"]


def record(endpoint: str, payload: Any, response: Any) -> None:
    """Save a live reply as a fixture when DEMO_RECORD=1 (otherwise nothing)."""
    if os.environ.get("DEMO_RECORD") != "1":
        return
    folder = _dir()
    folder.mkdir(parents=True, exist_ok=True)
    _path(endpoint, payload).write_text(
        json.dumps({"endpoint": endpoint, "request": payload, "response": response}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
