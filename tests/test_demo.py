"""The public-demo guard and saved examples (demo_guard, demo_fixtures). No key."""

import json

import pytest
from fastapi.testclient import TestClient

from resume_maxxer import api, demo_fixtures, demo_guard, llm

JOB = "Data analyst intern. Write SQL queries, build Tableau dashboards, clean spreadsheets, and present findings to business partners."
RESUME = "Jordan Lee\nEXPERIENCE\nStudent Assistant, Library\n- organized circulation records\n"


@pytest.fixture
def client(tmp_path, monkeypatch):
    for name in ("DEMO_MODE", "DEMO_RECORD", "RESUME_MAXXER_LLM"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DEMO_FIXTURES_DIR", str(tmp_path))
    monkeypatch.setattr(llm, "_has_key", lambda: False)
    monkeypatch.setattr(demo_guard, "_limiter", demo_guard._Limiter())
    return TestClient(api.app)


def evaluate(client, resume=RESUME, stream=False):
    files = {"file": ("resume.txt", resume.encode("utf-8"), "text/plain")}
    return client.post("/api/evaluate", data={"job_description": JOB, "stream": str(stream).lower()}, files=files)


def save_example(text):
    """A saved reply for RESUME, keyed the way the endpoint keys it (on the extracted text)."""
    reply = {"resumeText": text, "evaluation": {"saved": True}, "revisedResume": {}}
    path = demo_fixtures._path("/api/evaluate", {"resume_text": text, "job_description": JOB})
    path.write_text(json.dumps({"response": reply}), encoding="utf-8")


def test_off_by_default(client):
    assert client.get("/health").json() == {"status": "ok", "mode": "off"}
    response = evaluate(client)
    assert response.status_code == 200 and "Content-Security-Policy" not in response.headers


def test_replay_serves_examples_and_refuses_the_rest(client, monkeypatch):
    text = evaluate(client).json()["resumeText"]  # what the server pulls out of the upload
    monkeypatch.setenv("DEMO_MODE", "replay")
    assert evaluate(client).status_code == 503
    save_example(text)
    body = evaluate(client).json()
    assert body["evaluation"] == {"saved": True} and body["fileName"] == "resume.txt"
    streamed = [json.loads(line) for line in evaluate(client, stream=True).text.splitlines()]
    assert streamed[-1]["type"] == "result" and streamed[-1]["evaluation"] == {"saved": True}
    assert "frame-ancestors" in evaluate(client).headers["Content-Security-Policy"]
    assert client.post("/api/regenerate-bullet", json={"original": "x"}).status_code == 503


def test_record_writes_a_reply_that_replay_then_serves(client, monkeypatch):
    monkeypatch.setenv("DEMO_RECORD", "1")
    first = evaluate(client).json()
    monkeypatch.delenv("DEMO_RECORD")
    monkeypatch.setenv("DEMO_MODE", "replay")
    assert evaluate(client).json()["evaluation"] == first["evaluation"]


def test_limits_apply_only_to_model_calls(client, monkeypatch):
    save_example(evaluate(client).json()["resumeText"])
    monkeypatch.setenv("DEMO_MODE", "hybrid")
    monkeypatch.setenv("DEMO_RATE_LIMIT", "2")
    monkeypatch.setattr(llm, "_has_key", lambda: True)
    monkeypatch.setattr(api, "evaluate", lambda text, job, on_progress=None: ({"live": True}, api.Resume()))
    for _ in range(3):  # the example never counts
        assert evaluate(client).json()["evaluation"] == {"saved": True}
    other = RESUME + "- answered questions\n"
    assert [evaluate(client, other).status_code for _ in range(3)] == [200, 200, 429]
    monkeypatch.setenv("DEMO_MAX_BODY_BYTES", "10")
    assert evaluate(client).status_code == 413
