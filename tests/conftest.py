import pytest


@pytest.fixture(autouse=True)
def no_langfuse(monkeypatch):
    """Tests never send traces."""
    monkeypatch.setattr("rep_coach.llms.tracing.ON", False)
