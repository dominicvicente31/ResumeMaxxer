import pytest

from resume_maxxer import llm


@pytest.fixture(autouse=True)
def separate_api_usage_counter(tmp_path, monkeypatch):
    """Tests never touch the real daily Claude API counter in .api_usage/."""
    monkeypatch.setattr(llm, "USAGE_DIR", tmp_path / "api_usage")
