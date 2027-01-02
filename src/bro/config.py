"""Configuration. Everything has a sensible default and can be changed by env vars."""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ProviderSpec:
    """Defaults for one model provider. Every value can still be overridden by env vars."""

    name: str
    label: str
    api_base: str
    api_key_env: str
    model: str
    fallback_model: str = ""


PROVIDER_SPECS: dict[str, ProviderSpec] = {
    "opendesign": ProviderSpec(
        name="opendesign", label="OpenDesign", api_base="https://amr-link.open-design.ai/v1",
        api_key_env="OPENDESIGN_API_KEY", model="deepseek-v4.1-flash-eco-1214",
    ),
    "openrouter": ProviderSpec(
        name="openrouter",
        label="OpenRouter",
        api_base="https://openrouter.ai/api/v1",
        api_key_env="OPENROUTER_API_KEY",
        model="qwen/qwen4-35b-a3b",
        fallback_model="openai/gpt-6.1-terra",
    ),
    "openai": ProviderSpec(
        name="openai",
        label="OpenAI",
        api_base="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        model="gpt-5.4-mini",
        fallback_model="gpt-6.1-terra",
    ),
    "anthropic": ProviderSpec(
        name="anthropic",
        label="Anthropic (Claude)",
        api_base="https://api.anthropic.com/v1",
        api_key_env="ANTHROPIC_API_KEY",
        model="claude-sonnet-5-5",
        fallback_model="claude-sonnet-5-6",
    ),
}

DEFAULT_PROVIDER = "openrouter"
DEFAULT_MODEL = PROVIDER_SPECS[DEFAULT_PROVIDER].model
DEFAULT_FALLBACK_MODEL = PROVIDER_SPECS[DEFAULT_PROVIDER].fallback_model
DEFAULT_API_BASE = PROVIDER_SPECS[DEFAULT_PROVIDER].api_base
DEFAULT_MAX_STEPS = 12
DEFAULT_MAX_ACTIONS = 4
DEFAULT_VERIFIER_MODEL = "typesafe/jev-1.16"
DEFAULT_VERIFIER_FALLBACK = "google/gemini-decision-2"
DEFAULT_VERIFIER_API_BASE = "https://openrouter.ai/api/v1"
DEFAULT_VERIFY_THRESHOLD = 0.80


def provider_spec(name: str | None) -> ProviderSpec:
    """Known provider defaults; raises a clear error instead of silently using another account."""

    key = (name or DEFAULT_PROVIDER).strip().lower()
    if key not in PROVIDER_SPECS:
        choices = ", ".join(PROVIDER_SPECS)
        raise ValueError(f"Provedor desconhecido: “{name}”. Use um destes: {choices}.")
    return PROVIDER_SPECS[key]


def _env_int(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(os.environ.get(name, "").strip())
    except ValueError:
        return default
    return max(low, min(high, value))


def _env_float(name: str, default: float, low: float, high: float) -> float:
    try:
        value = float(os.environ.get(name, "").strip())
    except ValueError:
        return default
    return max(low, min(high, value))


def _ax_mode(raw: str | None) -> str:
    """auto: text from Accessibility when useful, photo otherwise. vision: photo always. off: no Accessibility."""

    value = (raw or "auto").strip().lower()
    if value in {"off", "none", "0", "false", "nao", "não"}:
        return "off"
    if value in {"vision", "photo", "foto", "pixels"}:
        return "vision"
    return "auto"


def _takeover_mode(raw: str | None) -> str:
    """active (default): pause only if the pointer is still moving when checked.
    move: pause on any cursor shift since the last step. off: never pause for the pointer."""

    value = (raw or "active").strip().lower()
    if value in {"off", "none", "0", "false", "nao", "não"}:
        return "off"
    if value in {"move", "any", "jump"}:
        return "move"
    return "active"


def _verifier_mode(raw: str | None) -> str:
    """auto: use the decision model when an OpenRouter key is available. on: require it. off: never."""

    value = (raw or "auto").strip().lower()
    if value in {"off", "none", "0", "false", "nao", "não", "disabled"}:
        return "off"
    if value in {"on", "yes", "1", "true", "ligado"}:
        return "on"
    return "auto"


@dataclass(frozen=True)
class Settings:
    provider: str = DEFAULT_PROVIDER
    model: str = DEFAULT_MODEL
    fallback_model: str = DEFAULT_FALLBACK_MODEL
    api_base: str = DEFAULT_API_BASE
    max_steps: int = DEFAULT_MAX_STEPS
    max_actions: int = DEFAULT_MAX_ACTIONS
    planner_timeout: float = 40.0
    settle_ms: int = 280
    launch_settle_ms: int = 900
    viewport_width: int = 1280
    jpeg_quality: int = 72
    reasoning: str = "low"
    voice: bool = False
    say_voice: str = ""
    api_key_env: str = "OPENROUTER_API_KEY"
    routing: str = "throughput"
    ax_mode: str = "auto"
    takeover: str = "active"
    verifier: str = "auto"
    verifier_model: str = DEFAULT_VERIFIER_MODEL
    verifier_fallback: str = DEFAULT_VERIFIER_FALLBACK
    verifier_api_base: str = DEFAULT_VERIFIER_API_BASE
    verifier_timeout: float = 4.0
    verify_threshold: float = DEFAULT_VERIFY_THRESHOLD
    server_host: str = "127.0.0.1"
    server_port: int = 8787

    @classmethod
    def from_env(cls, provider: str | None = None, **overrides: object) -> "Settings":
        chosen = provider if provider is not None else os.environ.get("BRO_PROVIDER")
        spec = provider_spec(chosen)
        # Provider defaults apply when the individual variables are not set. An explicit empty
        # BRO_FALLBACK_MODEL disables the fallback for the selected provider.
        fallback_raw = os.environ.get("BRO_FALLBACK_MODEL")
        fallback = spec.fallback_model if fallback_raw is None else fallback_raw.strip()
        base = cls(
            provider=spec.name,
            model=os.environ.get("BRO_MODEL", "").strip() or spec.model,
            fallback_model=fallback,
            api_base=(os.environ.get("BRO_API_BASE", "").strip() or spec.api_base).rstrip("/"),
            max_steps=_env_int("BRO_MAX_STEPS", DEFAULT_MAX_STEPS, 1, 40),
            max_actions=_env_int("BRO_MAX_ACTIONS", DEFAULT_MAX_ACTIONS, 1, 8),
            planner_timeout=_env_float("BRO_PLANNER_TIMEOUT", 40.0, 3.0, 180.0),
            settle_ms=_env_int("BRO_SETTLE_MS", 280, 0, 3000),
            launch_settle_ms=_env_int("BRO_LAUNCH_SETTLE_MS", 900, 0, 6000),
            viewport_width=_env_int("BRO_VIEWPORT_WIDTH", 1280, 640, 2048),
            jpeg_quality=_env_int("BRO_JPEG_QUALITY", 72, 30, 95),
            reasoning=os.environ.get("BRO_REASONING", "low").strip() or "low",
            voice=os.environ.get("BRO_VOICE", "").strip().lower() in {"1", "true", "yes", "on"},
            say_voice=os.environ.get("BRO_SAY_VOICE", "").strip(),
            api_key_env=os.environ.get("BRO_API_KEY_ENV", "").strip() or spec.api_key_env,
            routing=os.environ.get("BRO_ROUTING", "throughput").strip() or "throughput",
            ax_mode=_ax_mode(os.environ.get("BRO_AX", "auto")),
            takeover=_takeover_mode(os.environ.get("BRO_TAKEOVER")),
            verifier=_verifier_mode(os.environ.get("BRO_VERIFIER")),
            verifier_model=os.environ.get("BRO_VERIFIER_MODEL", "").strip() or DEFAULT_VERIFIER_MODEL,
            verifier_fallback=(
                os.environ["BRO_VERIFIER_FALLBACK"].strip()
                if "BRO_VERIFIER_FALLBACK" in os.environ else DEFAULT_VERIFIER_FALLBACK
            ),
            verifier_timeout=_env_float("BRO_VERIFIER_TIMEOUT", 4.0, 1.0, 20.0),
            verify_threshold=_env_float("BRO_VERIFY_THRESHOLD", DEFAULT_VERIFY_THRESHOLD, 0.5, 0.99),
            server_host=os.environ.get("BRO_HOST", "127.0.0.1").strip() or "127.0.0.1",
            server_port=_env_int("BRO_PORT", 8787, 1, 65535),
        )
        return replace(base, **overrides) if overrides else base


def api_key(env_name: str = "OPENROUTER_API_KEY") -> str:
    """Read the API key from the environment. Never log or return it in errors."""

    return os.environ.get(env_name, "").strip()
