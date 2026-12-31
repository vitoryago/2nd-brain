from __future__ import annotations

import pytest

from skydive.config import Settings, provider_spec


@pytest.fixture(autouse=True)
def clean_provider_env(monkeypatch):
    import os

    for name in list(os.environ):
        if name.startswith("SKYDIVE_"):
            monkeypatch.delenv(name, raising=False)


def test_default_provider_stays_openrouter(monkeypatch):
    settings = Settings.from_env()
    assert settings.provider == "openrouter"
    assert settings.model == "qwen/qwen4-35b-a3b"
    assert settings.fallback_model == "openai/gpt-6.1-terra"
    assert settings.api_base == "https://openrouter.ai/api/v1"
    assert settings.api_key_env == "OPENROUTER_API_KEY"


def test_openai_direct_defaults(monkeypatch):
    settings = Settings.from_env(provider="openai")
    assert settings.provider == "openai"
    assert settings.api_base == "https://api.openai.com/v1"
    assert settings.api_key_env == "OPENAI_API_KEY"
    assert settings.model == "gpt-5.4-mini"
    assert settings.fallback_model == "gpt-6.1-terra"


def test_anthropic_direct_defaults(monkeypatch):
    settings = Settings.from_env(provider="anthropic")
    assert settings.provider == "anthropic"
    assert settings.api_base == "https://api.anthropic.com/v1"
    assert settings.api_key_env == "ANTHROPIC_API_KEY"
    assert settings.model == "claude-sonnet-5-5"
    assert settings.fallback_model == "claude-sonnet-5-6"


def test_provider_can_come_from_env_and_individual_overrides_win(monkeypatch):
    monkeypatch.setenv("SKYDIVE_PROVIDER", "anthropic")
    monkeypatch.setenv("SKYDIVE_MODEL", "claude-opus-5-6")
    monkeypatch.setenv("SKYDIVE_FALLBACK_MODEL", "")
    settings = Settings.from_env()
    assert settings.provider == "anthropic" and settings.model == "claude-opus-5-6"
    assert settings.fallback_model == ""
    assert settings.api_base == "https://api.anthropic.com/v1"


def test_explicit_provider_argument_wins_over_environment(monkeypatch):
    monkeypatch.setenv("SKYDIVE_PROVIDER", "anthropic")
    settings = Settings.from_env(provider="openai")
    assert settings.provider == "openai" and settings.api_key_env == "OPENAI_API_KEY"


def test_unknown_provider_is_a_clear_localized_error():
    with pytest.raises(ValueError) as info:
        provider_spec("antropic")
    assert "Provedor desconhecido" in str(info.value)
    assert "anthropic" in str(info.value)


def test_takeover_mode_defaults_to_active_and_accepts_overrides(monkeypatch):
    monkeypatch.delenv("SKYDIVE_TAKEOVER", raising=False)
    assert Settings.from_env().takeover == "active"
    for raw, expected in [("move", "move"), ("any", "move"), ("off", "off"), ("0", "off"), ("active", "active"), ("qualquer", "active")]:
        monkeypatch.setenv("SKYDIVE_TAKEOVER", raw)
        assert Settings.from_env().takeover == expected, raw
