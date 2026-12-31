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
        "abre o aplicativo chat gpt pra mim, por favor", "abre o chat gpt pra mim",
    ):
        plan = match_fast(phrase)
        assert plan is not None and plan.source == "fast", phrase
        assert plan.actions == [{"type": "open", "target": "ChatGPT"}], phrase


def test_open_target_reports_failure_when_app_never_comes_to_front(monkeypatch):
    import subprocess

    from skydive import screen as screen_mod
    from skydive.screen import MacScreen, PlanExecutionError

    class _Proc:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(screen_mod.subprocess, "run", lambda *a, **k: _Proc())
    monkeypatch.setattr(screen_mod, "frontmost_app_name", lambda: "Google Chrome")
    ticks = iter([0.0, 3.0, 3.0, 3.0])
    monkeypatch.setattr(screen_mod.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(screen_mod.time, "sleep", lambda *_: None)
    screen = object.__new__(MacScreen)
    try:
        screen.open_target("ChatGPT")
        raise AssertionError("deveria falhar quando o app não vem para a frente")
    except PlanExecutionError as exc:
        assert "não consegui confirmar" in str(exc).lower()


def test_open_target_uses_macos_name_when_planner_says_calculadora(monkeypatch):
    from skydive import screen as screen_mod
    from skydive.screen import MacScreen

    calls = []

    class _Proc:
        def __init__(self, code: int, err: str = "") -> None:
            self.returncode = code
            self.stdout = ""
            self.stderr = err

        def check_returncode(self) -> None:
            pass

    def fake_run(cmd, **kwargs):
        calls.append(cmd[-1])
        if cmd[-1] == "Calculator":
            return _Proc(0)
        return _Proc(1, "Unable to find application named 'Calculadora'")

    monkeypatch.setattr(screen_mod.subprocess, "run", fake_run)
    monkeypatch.setattr(screen_mod, "frontmost_app_name", lambda: "Calculator")
    monkeypatch.setattr(screen_mod.time, "sleep", lambda *_: None)
    answer = object.__new__(MacScreen).open_target("Calculadora")
    assert calls == ["Calculadora", "Calculator"]
    assert answer["opened"] == "Calculator" and answer["frontmost"] == "Calculator" and answer["matched"] is True
