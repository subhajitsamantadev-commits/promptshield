import pytest


@pytest.fixture(autouse=True)
def no_real_gemini_calls(monkeypatch):
    """Tests must never call the real Gemini API."""
    monkeypatch.setattr("app.engine.judge", lambda text: None)