from __future__ import annotations

import dataclasses
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_load_keys_reads_files_only_when_env_is_missing(tmp_path):
    from bro import desktop

    (tmp_path / "openrouter_key").write_text("  or-key  \n", encoding="utf-8")
    (tmp_path / "openai_key").write_text("openai-key", encoding="utf-8")
    env = {"OPENAI_API_KEY": "from-env"}
    loaded = desktop.load_keys(env, tmp_path)
    assert loaded == ["OPENROUTER_API_KEY"]
    assert env["OPENROUTER_API_KEY"] == "or-key"
    assert env["OPENAI_API_KEY"] == "from-env"
    assert "ANTHROPIC_API_KEY" not in env


def test_config_dir_honors_env_and_platform_default(monkeypatch, tmp_path):
    from bro import desktop

    monkeypatch.setenv("BRO_CONFIG_DIR", str(tmp_path / "custom"))
    assert desktop.config_dir() == tmp_path / "custom"
    monkeypatch.delenv("BRO_CONFIG_DIR", raising=False)
    monkeypatch.setattr(desktop.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    assert desktop.config_dir() == tmp_path / "appdata" / "Bro"
    monkeypatch.setattr(desktop.sys, "platform", "linux")
    assert desktop.config_dir() == Path.home() / ".config" / "bro"


def test_friendly_status_in_portuguese():
    from bro.desktop import friendly_status

    assert friendly_status("done", "live") == "Concluído"
    assert friendly_status("waiting_confirmation", "live") == "Esperando seu ok"
    assert friendly_status("unknown", "dry_run") == "Unknown"


def test_embedded_engine_runs_a_fake_task_and_reports_status(settings):
    from bro.desktop import EmbeddedEngine

    engine = EmbeddedEngine(dataclasses.replace(settings, settle_ms=0, launch_settle_ms=0), fake=True)
    try:
        status = engine.status()
        assert status["name"] == "Bro Open Source" and status["fake"] is True
        snapshot = engine.submit("faça um teste de demonstração", "dry_run")
        task_id = snapshot["id"]
        deadline = time.time() + 6
        current = snapshot
        while time.time() < deadline:
            current = engine.task(task_id)
            if current.get("status") in {"done", "error", "needs_user", "cancelled", "stopped"}:
                break
            time.sleep(0.05)
        assert current["status"] == "done", current
        assert current["say"]
    finally:
        engine.close()


@pytest.mark.skipif(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"), reason="sem tela (DISPLAY)")
def test_desktop_window_smoke():
    if sys.platform == "darwin":
        # Local Mac has Tk in the project venv; CI uses the same interpreter.
        pass
    result = subprocess.run(
        [sys.executable, "-m", "bro.desktop", "--smoke"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=30,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"},
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "desktop smoke ok" in result.stdout


def test_report_startup_error_writes_smoke_log(tmp_path, monkeypatch):
    from bro import desktop

    log = tmp_path / "smoke.log"
    monkeypatch.setenv("BRO_SMOKE_LOG", str(log))
    try:
        raise ImportError("No module named 'PIL'")
    except ImportError as exc:
        desktop._report_startup_error("Não consegui abrir a janela do Bro", exc, True)
    text = log.read_text(encoding="utf-8")
    assert "No module named 'PIL'" in text
    assert "ImportError" in text
