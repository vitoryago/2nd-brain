from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "bro", *args],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=25,
        env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"},
    )


def test_version_and_help():
    version = run_cli("version")
    assert version.returncode == 0 and version.stdout.strip() == "Bro Open Source 0.1.0"
    helped = run_cli("--help")
    assert helped.returncode == 0
    for command in ("run", "serve", "doctor", "demo"):
        assert command in helped.stdout


def test_demo_runs_offline_and_succeeds():
    result = run_cli("demo")
    assert result.returncode == 0, result.stderr
    assert "1) Atalho instantâneo" in result.stdout
    assert "Concluído" in result.stdout
    assert "Demonstração concluída." in result.stdout


def test_run_fast_simulation_json_has_no_key_or_network():
    result = run_cli("run", "role para baixo", "--json")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["status"] == "done" and data["source"] == "fast"
    assert data["actions"][0]["status"] == "simulated"
    assert data["timings"]["fast_path"] is True and data["timings"]["model_calls"] == 0


def test_run_fake_live_executes_only_the_fake_desktop():
    result = run_cli("run", "digite: olá", "--live", "--fake", "--json")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["status"] == "done" and data["say"] == ""
    assert data["actions"][0]["type"] == "type" and data["actions"][0]["status"] == "done"


def test_empty_task_is_a_clean_error():
    result = run_cli("run", "   ", "--json", "--fake")
    assert result.returncode == 1
    data = json.loads(result.stdout)
    assert data["status"] == "error" and "Escreva" in data["error"]


def test_provider_option_is_listed_and_unknown_env_provider_is_a_clean_error():
    import os

    for command in ("run", "serve", "doctor"):
        helped = run_cli(command, "--help")
        assert helped.returncode == 0 and "--provider" in helped.stdout, command
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "BRO_PROVIDER": "antropic", "PYTHONUTF8": "1"}
    result = subprocess.run(
        [sys.executable, "-m", "bro", "run", "role para baixo", "--json"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=25, env=env,
    )
    assert result.returncode == 2
    assert "Provedor desconhecido" in result.stderr and "anthropic" in result.stderr
