from bro.config import Settings
from bro.planner import build_planner
from bro.verifier import build_verifier


def test_opendesign_isolated(monkeypatch):
    monkeypatch.setenv("OPENDESIGN_API_KEY", "fake")
    monkeypatch.setenv("OPENROUTER_API_KEY", "unrelated")
    settings = Settings.from_env(provider="opendesign")
    assert settings.api_base == "https://amr-link.open-design.ai/v1"
    assert settings.model == "deepseek-v4.1-flash-eco-1214"
    assert not settings.fallback_model
    assert build_verifier(settings) is None
    planner = build_planner(settings)
    assert planner.key == "fake"
    payload = planner._payload(settings.model, "teste", None, [], 1, 3, [], "",
                               elements=[{"id": 1, "name": "Botão"}])
    assert payload["reasoning_effort"] == "none"
    assert "provider" not in payload and "reasoning" not in payload
