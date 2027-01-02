import pytest
from bro import screen_windows as windows
from bro.config import Settings
from bro.fastpath import match_fast
from bro.planner import desktop_prompt

@pytest.mark.parametrize("name,alias", [
    ("Google Chrome","chrome"),("Navegador","chrome"),
    ("Microsoft Edge","msedge"),("Mozilla Firefox","firefox"),
    ("Bloco de notas","notepad")])
def test_windows_app_aliases(name, alias,monkeypatch):
    screen=windows.WindowsScreen(Settings())
    commands=[]
    monkeypatch.setattr(windows,"_browser_path",lambda app:None)
    monkeypatch.setattr(screen,"_run_ps",lambda script,timeout:commands.append(script))
    monkeypatch.setattr(screen,"_wait_front",lambda wanted:alias if alias in wanted else "")
    try:
        assert screen.open_target(name)["opened"]==alias
        assert commands==[f"Start-Process -FilePath '{alias}'"]
    finally:
        screen.close()

def test_windows_browser_plan(monkeypatch):
    import sys
    monkeypatch.setattr(sys,"platform","win32")
    assert "Safari" not in desktop_prompt()
    assert "Google Chrome" in desktop_prompt()
    assert match_fast("abra o navegador, va no wikipedia e encontre o nome cientifico do calango do ceara") is None
