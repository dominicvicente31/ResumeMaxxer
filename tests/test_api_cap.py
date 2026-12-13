"""The daily cap on Claude API use (llm.daily_limits). No real calls."""

from types import SimpleNamespace

import pytest

from resume_maxxer import llm


@pytest.fixture
def fake_api(monkeypatch):
    """A stand-in for the Anthropic client that counts calls and returns a reply."""
    calls = []

    class Messages:
        def create(self, **request):
            calls.append(request)
            return SimpleNamespace(stop_reason="end_turn", usage=SimpleNamespace(input_tokens=100, output_tokens=50),
                                   content=[SimpleNamespace(type="text", text="ok")])

    monkeypatch.setattr(llm.anthropic, "Anthropic", lambda: SimpleNamespace(messages=Messages(), beta=SimpleNamespace(messages=Messages())))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.delenv("RESUME_MAXXER_LLM", raising=False)
    return calls


def test_calls_stop_at_the_daily_limit(fake_api, monkeypatch):
    monkeypatch.setenv("RESUME_MAXXER_MAX_CALLS_PER_DAY", "2")
    assert llm._complete("a") == "ok" and llm._complete("b") == "ok"
    with pytest.raises(llm.LLMError, match="today's limit"):
        llm._complete("c")
    assert len(fake_api) == 2  # the third never reached the API
    assert llm.usage_today() == {"calls": 2, "tokens": 300}


def test_token_limit_and_zero_means_no_limit(fake_api, monkeypatch):
    monkeypatch.setenv("RESUME_MAXXER_MAX_CALLS_PER_DAY", "0")
    monkeypatch.setenv("RESUME_MAXXER_MAX_TOKENS_PER_DAY", "200")
    llm._complete("a")
    llm._complete("b")  # 150 tokens used so far, under 200
    with pytest.raises(llm.LLMError):
        llm._complete("c")
    assert len(fake_api) == 2


def test_defaults_and_bad_values(monkeypatch):
    monkeypatch.delenv("RESUME_MAXXER_MAX_TOKENS_PER_DAY", raising=False)
    monkeypatch.setenv("RESUME_MAXXER_MAX_CALLS_PER_DAY", "lots")  # not a number: the default applies
    assert llm.daily_limits() == {"calls": llm.DEFAULT_MAX_CALLS_PER_DAY, "tokens": llm.DEFAULT_MAX_TOKENS_PER_DAY}


def test_standin_replies_are_not_counted(monkeypatch):
    monkeypatch.setenv("RESUME_MAXXER_LLM", "standin")
    monkeypatch.setenv("RESUME_MAXXER_MAX_CALLS_PER_DAY", "1")
    try:
        llm._complete("anything")
    except Exception:
        pass  # an unrecorded prompt may have no stand-in reply; only the counter matters here
    assert llm.usage_today()["calls"] == 0
