from __future__ import annotations

from pathlib import Path

from skydive.fastpath import match_fast
from skydive.screen import resolve_app_bundle


def _fake_app(folder: Path, name: str) -> str:
    path = folder / (name + ".app")
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def test_resolve_app_bundle_handles_exact_names_and_suffixes(tmp_path):
    chat = _fake_app(tmp_path, "ChatGPT")
    _fake_app(tmp_path, "ChatGPT Classic")
    whats = _fake_app(tmp_path, "WhatsApp 2")
    _fake_app(tmp_path, "Google Chrome")
    folders = [str(tmp_path)]

    assert resolve_app_bundle("ChatGPT", folders) == chat
    assert resolve_app_bundle("chat gpt", folders) == chat
    assert resolve_app_bundle("WhatsApp", folders) == whats
    assert resolve_app_bundle("Google", folders).endswith("Google Chrome.app")
    assert resolve_app_bundle("Não Existe", folders) is None
    assert resolve_app_bundle("../ChatGPT", folders) is None


def test_fast_shortcut_opens_installed_app_not_a_website():
    for phrase in (
        "abra o ChatGPT", "abre o chat GPT", "abrir o aplicativo ChatGPT", "abre para mim o aplicativo ChatGPT",
        "Abre pra mim o chatGPT, o aplicativo.", "abre o chatgpt no meu computador",
    ):
        plan = match_fast(phrase)
        assert plan is not None and plan.source == "fast", phrase
        assert plan.actions == [{"type": "open", "target": "ChatGPT"}], phrase
