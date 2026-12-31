from __future__ import annotations

import base64
import subprocess
from types import SimpleNamespace

import pytest


# ------------------------------------------------------------------ portable helpers
def test_key_tokens_accepts_list_and_string():
    from bro.screen_portable import is_modifier, key_tokens

    assert key_tokens(["cmd", "Shift", "t"]) == ["cmd", "shift", "t"]
    assert key_tokens("ctrl+alt+delete") == ["ctrl", "alt", "delete"]
    assert is_modifier("cmd") and is_modifier("option") and not is_modifier("l")


# ------------------------------------------------------------------ Windows
def _windows(settings):
    from bro.screen_windows import WindowsScreen

    return WindowsScreen(settings)


def test_windows_double_click_and_scroll_scripts(settings, monkeypatch):
    screen = _windows(settings)
    scripts: list[str] = []
    monkeypatch.setattr(screen, "_run_ps", lambda script, timeout=15.0: scripts.append(script) or {})
    screen.run_native([{"type": "click", "x": 120, "y": 240, "button": "right", "clicks": 2}])
    screen.run_native([{"type": "scroll", "dx": 0, "dy": 3, "x": 10, "y": 20}])
    assert "SetCursorPos(120, 240)" in scripts[0]
    assert scripts[0].count("mouse_event(8, 0, 0, 0, [UIntPtr]::Zero)") == 2
    assert scripts[0].count("mouse_event(16, 0, 0, 0, [UIntPtr]::Zero)") == 2
    assert "SetCursorPos(10, 20)" in scripts[1]
    assert "mouse_event(0x0800, 0, 0, -360, [UIntPtr]::Zero)" in scripts[1]


def test_windows_press_and_type_use_win32_events_and_unicode_clipboard(settings, monkeypatch):
    screen = _windows(settings)
    scripts: list[str] = []
    monkeypatch.setattr(screen, "_run_ps", lambda script, timeout=15.0: scripts.append(script) or {})
    screen.run_native([{"type": "press", "keys": ["cmd", "l"]}])
    screen.run_native([{"type": "type", "text": "olá, coração"}])
    press, typed = scripts
    assert "keybd_event(17, 0, 0, [UIntPtr]::Zero)" in press  # Ctrl down
    assert "keybd_event(76, 0, 0, [UIntPtr]::Zero)" in press  # L
    assert "keybd_event(17, 0, 2, [UIntPtr]::Zero)" in press  # Ctrl up
    encoded = base64.b64encode("olá, coração".encode("utf-8")).decode("ascii")
    assert encoded in typed and "Set-Clipboard -Value $text" in typed
    assert "keybd_event(0x56, 0, 0" in typed and "keybd_event(0x56, 0, 2" in typed


def test_windows_open_url_and_app_alias(settings, monkeypatch):
    screen = _windows(settings)
    scripts: list[str] = []
    monkeypatch.setattr(screen, "_run_ps", lambda script, timeout=15.0: scripts.append(script) or {})
    monkeypatch.setattr(screen, "frontmost", lambda: "chrome")
    answer = screen.open_target("https://example.com")
    assert answer["matched"] is True and "Start-Process -FilePath 'https://example.com'" in scripts[0]
    monkeypatch.setattr(screen, "_wait_front", lambda wanted: "Calculator" if "calc" in wanted else "")
    answer = screen.open_target("Calculadora")
    assert "Start-Process -FilePath 'calc'" in scripts[1]
    assert answer["opened"] == "calc" and answer["frontmost"] == "Calculator"


def test_windows_unknown_key_is_a_clean_error(settings, monkeypatch):
    from bro.screen import PlanExecutionError

    screen = _windows(settings)
    monkeypatch.setattr(screen, "_run_ps", lambda script, timeout=15.0: {})
    with pytest.raises(PlanExecutionError):
        screen.run_native([{"type": "press", "keys": ["notakey"]}])


# ------------------------------------------------------------------ Linux
def _linux(settings, monkeypatch):
    from bro import screen_linux

    tools = {
        "xdotool": "/usr/bin/xdotool", "convert": "/usr/bin/convert", "import": "/usr/bin/import",
        "xclip": "/usr/bin/xclip", "xdg-open": "/usr/bin/xdg-open", "gnome-calculator": "/usr/bin/gnome-calculator",
    }
    real_which = screen_linux.shutil.which
    monkeypatch.setenv("DISPLAY", ":99")
    monkeypatch.setattr(screen_linux.shutil, "which", lambda name: tools.get(name) or real_which(name))
    return screen_linux.LinuxScreen(settings)


def _recorder(monkeypatch, screen, stdout: str = ""):
    calls: list[tuple[list[str], str | None]] = []

    def fake_run(args, timeout=10.0, input_text=None):
        calls.append((list(args), input_text))
        return subprocess.CompletedProcess(args, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(screen, "_run", fake_run)
    return calls


def test_linux_press_click_scroll_and_type(settings, monkeypatch):
    screen = _linux(settings, monkeypatch)
    calls = _recorder(monkeypatch, screen)
    screen.run_native([{"type": "press", "keys": ["cmd", "shift", "t"]}])
    assert calls[-1][0] == ["/usr/bin/xdotool", "key", "--clearmodifiers", "ctrl+shift+t"]
    screen.run_native([{"type": "click", "x": 50, "y": 60, "button": "right", "clicks": 2}])
    assert "mousemove" in calls[-1][0] and "--repeat" in calls[-1][0] and calls[-1][0][-1] == "3"
    screen.run_native([{"type": "scroll", "dx": 0, "dy": 2}])
    assert calls[-1][0][-5:] == ["--repeat", "2", "--delay", "25", "5"]
    screen.run_native([{"type": "type", "text": "olá, coração"}])
    clip_call, paste_call = calls[-2], calls[-1]
    assert clip_call[1] == "olá, coração" and "xclip" in clip_call[0][0]
    assert paste_call[0] == ["/usr/bin/xdotool", "key", "--clearmodifiers", "ctrl+v"]


def test_linux_type_uses_special_keys_and_waits(settings, monkeypatch):
    screen = _linux(settings, monkeypatch)
    calls = _recorder(monkeypatch, screen)
    screen.run_native([{"type": "press", "keys": ["return"]}, {"type": "wait", "ms": 1}])
    assert calls[-1][0] == ["/usr/bin/xdotool", "key", "--clearmodifiers", "Return"]


def test_linux_open_url_and_app_alias(settings, monkeypatch):
    from bro import screen_linux

    screen = _linux(settings, monkeypatch)
    spawned: list[list[str]] = []
    monkeypatch.setattr(screen_linux.subprocess, "Popen", lambda args, **kw: spawned.append(list(args)))
    monkeypatch.setattr(screen, "frontmost", lambda: "Firefox")
    answer = screen.open_target("https://example.com")
    assert answer["matched"] is True and spawned[-1] == ["/usr/bin/xdg-open", "https://example.com"]
    monkeypatch.setattr(screen, "_wait_front", lambda wanted: "gnome-calculator")
    answer = screen.open_target("Calculadora")
    assert spawned[-1] == ["/usr/bin/gnome-calculator"]
    assert answer["opened"] == "gnome-calculator" and answer["frontmost"] == "gnome-calculator"


def test_linux_missing_display_or_tools_is_a_clear_error(settings, monkeypatch):
    from bro import screen_linux
    from bro.screen import ScreenError

    monkeypatch.delenv("DISPLAY", raising=False)
    with pytest.raises(ScreenError) as err:
        screen_linux.LinuxScreen(settings)
    assert "X11" in str(err.value)
    monkeypatch.setenv("DISPLAY", ":99")
    monkeypatch.setattr(screen_linux.shutil, "which", lambda name: None)
    with pytest.raises(ScreenError) as err:
        screen_linux.LinuxScreen(settings)
    assert "xdotool" in str(err.value)


# ------------------------------------------------------------------ factory
def test_screen_factory_picks_backend_by_platform(settings, monkeypatch):
    import bro.screen_factory as factory
    import bro.screen_linux as linux_mod
    import bro.screen_windows as windows_mod
    from bro.screen import FakeScreen, ScreenError

    assert isinstance(factory.build_screen(settings, fake=True), FakeScreen)
    monkeypatch.setattr(factory.sys, "platform", "linux")
    monkeypatch.setattr(linux_mod, "LinuxScreen", lambda s: SimpleNamespace(kind="linux"))
    assert factory.build_screen(settings).kind == "linux"
    monkeypatch.setattr(factory.sys, "platform", "win32")
    monkeypatch.setattr(windows_mod, "WindowsScreen", lambda s: SimpleNamespace(kind="windows"))
    assert factory.build_screen(settings).kind == "windows"
    monkeypatch.setattr(factory.sys, "platform", "plan9")
    with pytest.raises(ScreenError):
        factory.build_screen(settings)
