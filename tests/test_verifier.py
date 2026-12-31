from __future__ import annotations

import io
import json
import urllib.error
from dataclasses import replace

from skydive.config import Settings
from skydive.models import Frame
from skydive.verifier import DecisionVerifier, Verdict, build_state, build_verifier


class _Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _payload(goal=0.97, needs=0.04, requires=0.95, model="typesafe/jev-1.16-20261216"):
    return {
        "id": "gen-dec-1", "model": model, "provider": "TypeSafe",
        "answers": {
            "goal_achieved": {"type": "noul", "noul": goal, "confidence": 0.95},
            "needs_user_input": {"type": "noul", "noul": needs, "confidence": 0.9},
            "requires_action": {"type": "noul", "noul": requires, "confidence": 0.9},
        },
        "usage": {"input_tokens": 220, "output_tokens": 0, "cost": 0.0000074},
    }


def _http_error(url, code, body):
    return urllib.error.HTTPError(url, code, "erro", {}, io.BytesIO(body.encode()))


def _settings(**overrides):
    base = Settings(verifier="on", verifier_model="typesafe/jev-1.16", verifier_fallback="google/gemini-decision-2")
    return replace(base, **overrides)


def test_decisions_request_uses_noul_questions_and_parses_probabilities():
    seen = []

    def opener(request, timeout=None):
        seen.append((request, timeout))
        return _Reply(json.dumps(_payload()).encode())

    verifier = DecisionVerifier(_settings(), key="chave-de-teste", opener=opener)
    verdict = verifier.verify(
        "Abre pra mim o chatGPT, o aplicativo.",
        [{"type": "open", "target": "ChatGPT", "status": "done"}],
        {"frontmost": "ChatGPT", "app": "ChatGPT", "window": "ChatGPT", "elements": []},
        proposed="Pronto, abri o ChatGPT.",
    )

    assert verdict.answered and verdict.goal_ok and not verdict.needs_user_ok
    assert verdict.goal_probability == 0.97 and verdict.needs_user_probability == 0.04
    assert verdict.requires_action_probability == 0.95 and verdict.requires_action_ok
    assert verdict.model == "typesafe/jev-1.16-20261216" and verdict.cost > 0
    request, timeout = seen[0]
    assert request.full_url == "https://openrouter.ai/api/v1/decisions"
    assert request.get_header("Authorization") == "Bearer chave-de-teste"
    assert timeout == 4.0
    body = json.loads(request.data.decode("utf-8"))
    assert body["model"] == "typesafe/jev-1.16"
    assert set(body["questions"]) == {"goal_achieved", "needs_user_input", "requires_action"}
    assert all(q["type"] == "noul" for q in body["questions"].values())
    assert "OBSERVAÇÃO ATUAL DO COMPUTADOR" in body["state"]
    assert "ChatGPT" in body["state"] and "Abrir o app ChatGPT" in body["state"]


def test_verifier_falls_back_to_google_decision_model():
    calls = []

    def opener(request, timeout=None):
        body = json.loads(request.data.decode("utf-8"))
        calls.append(body["model"])
        if body["model"] == "typesafe/jev-1.16":
            raise _http_error(request.full_url, 503, json.dumps({"error": {"message": "indisponível"}}))
        return _Reply(json.dumps(_payload(goal=0.94, needs=0.06, model="google/gemini-decision-2-20261215")).encode())

    verdict = DecisionVerifier(_settings(), key="k", opener=opener).verify(
        "role a página para baixo", [{"type": "scroll", "dy": 6, "status": "done"}],
        {"frontmost": "Google Chrome", "window": "Notícias", "elements": []},
    )
    assert calls == ["typesafe/jev-1.16", "google/gemini-decision-2"]
    assert verdict.answered and verdict.goal_ok
    assert verdict.model == "google/gemini-decision-2-20261215"


def test_verifier_refusal_or_error_is_unanswered_and_never_raises():
    def opener(request, timeout=None):
        return _Reply(json.dumps({"answers": {
            "goal_achieved": {"type": "refusal"},
            "needs_user_input": {"type": "noul", "noul": 0.1},
            "requires_action": {"type": "noul", "noul": 0.9},
        }}).encode())

    verdict = DecisionVerifier(_settings(), key="k", opener=opener).verify(
        "faça algo", [], {"frontmost": "Finder", "elements": []},
    )
    assert not verdict.answered and not verdict.goal_ok and not verdict.needs_user_ok
    assert "não foi respondida" in verdict.error
    assert verdict.goal_probability is None


def test_verifier_rejects_out_of_range_probability():
    def opener(request, timeout=None):
        return _Reply(json.dumps(_payload(goal=1.2)).encode())

    verdict = DecisionVerifier(_settings(), key="k", opener=opener).verify("algo", [], {"frontmost": "Finder"})
    assert not verdict.answered and "fora de 0 a 1" in verdict.error


def test_build_state_contains_photo_only_when_frame_is_given():
    frame = Frame(jpeg=b"\xff\xd8\xff\xd9", width=1, height=1, screen_width=1512, screen_height=982)
    state = build_state(
        "clique no botão verde",
        [{"type": "click", "x": 500, "y": 500, "sx": 756, "sy": 491, "status": "done"}],
        {"frontmost": "Jogo", "app": "", "window": "", "elements": []},
        proposed="Cliquei.",
        frame=frame,
    )
    assert isinstance(state, list)
    assert state[0].startswith("PEDIDO ORIGINAL") and "Aplicativo em primeiro plano: Jogo" in state[0]
    assert state[2]["type"] == "image_url" and state[2]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    text_only = build_state("x", [], {"frontmost": "Finder", "elements": []})
    assert isinstance(text_only, str) and "(nenhuma ação foi executada)" in text_only


def test_build_verifier_needs_key_and_respects_off(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("SKYDIVE_OPENAI_KEY", raising=False)
    auto = Settings(provider="openai", api_key_env="SKYDIVE_OPENAI_KEY", verifier="auto")
    assert build_verifier(auto) is None
    monkeypatch.setenv("OPENROUTER_API_KEY", "chave-teste")
    built = build_verifier(replace(auto, verifier="auto"))
    assert isinstance(built, DecisionVerifier) and built.models[0] == "typesafe/jev-1.16"
    assert built.models[1] == "google/gemini-decision-2"
    assert build_verifier(replace(auto, verifier="off")) is None
    selected = build_verifier(replace(auto, verifier="on", verifier_model="google/gemini-decision-2", verifier_fallback=""))
    assert isinstance(selected, DecisionVerifier) and selected.models == ["google/gemini-decision-2"]


def test_settings_read_verifier_controls_from_environment(monkeypatch):
    monkeypatch.setenv("SKYDIVE_VERIFIER", "off")
    monkeypatch.setenv("SKYDIVE_VERIFIER_MODEL", "google/gemini-decision-2")
    monkeypatch.setenv("SKYDIVE_VERIFIER_FALLBACK", "")
    monkeypatch.setenv("SKYDIVE_VERIFY_THRESHOLD", "0.9")
    monkeypatch.setenv("SKYDIVE_VERIFIER_TIMEOUT", "2.5")
    settings = Settings.from_env(provider="openai")
    assert settings.verifier == "off" and settings.verifier_model == "google/gemini-decision-2"
    assert settings.verifier_fallback == "" and settings.verify_threshold == 0.9 and settings.verifier_timeout == 2.5
