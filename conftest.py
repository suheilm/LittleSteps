import pytest


@pytest.fixture(autouse=True)
def isolate_provider(monkeypatch):
    monkeypatch.setenv("STEPS_IGNORE_DOTENV", "1")
    for name in (
        "OPENAI_API_KEY",
        "OPENROUTER_API_KEY",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "OPENROUTER_MODEL",
        "OPENAI_MODEL",
    ):
        monkeypatch.delenv(name, raising=False)
