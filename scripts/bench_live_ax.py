#!/usr/bin/env python3
"""Compare planning from a screenshot with planning from macOS Accessibility text.

Launches the floating Skydive Test Lab, runs the same real model task in two modes
alternating (3 rounds each by default), and checks the lab's own log: the button
must have been pressed once and the field must end with the exact requested text.

  foto:      always captures the screen and sends the image to the model (ax_mode=vision)
  elementos: reads buttons and fields as text from the Accessibility tree and sends
             no image at all; falls back to the photo only if the list has no usable control

Both use the same model, the same helper and the same fixed pause after each batch.

This spends real model calls and briefly moves the pointer inside the lab.
It needs macOS permissions and the API key of the chosen provider (OpenRouter by
default). Nothing is published.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from skydive.agent import Agent  # noqa: E402
from skydive.config import PROVIDER_SPECS, Settings, api_key  # noqa: E402
from skydive.planner import build_planner  # noqa: E402
from skydive.screen import MacScreen  # noqa: E402


def compile_lab() -> Path:
    binary = ROOT / "bin" / "skydive-test-lab"
    source = ROOT / "tests" / "SkydiveTestLab.swift"
    if not binary.exists() or binary.stat().st_mtime < source.stat().st_mtime:
        binary.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["swiftc", "-O", str(source), "-o", str(binary), "-framework", "AppKit"],
            check=True,
        )
    return binary


def read_lines(log_path: Path, since: int) -> list[str]:
    try:
        return log_path.read_text(encoding="utf-8", errors="replace").splitlines()[since:]
    except OSError:
        return []


def log_length(log_path: Path) -> int:
    try:
        return len(log_path.read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        return 0


def wait_for_lab_front(screen: MacScreen, timeout: float = 3.0) -> bool:
    """Never let a benchmark action land in another app if the lab lost focus."""

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        info = screen.accessibility()
        if info.get("window") == "Skydive Test Lab" and str(info.get("app", "")).lower() in {"skydive test lab", "skydive-test-lab"}:
            return True
        time.sleep(0.15)
    return False


def verify(lines: list[str], phrase: str, scenario: str = "botao") -> tuple[bool, int, str]:
    """Button press count and final field text, taken from the lab's own log."""

    clicks = 0
    typed = ""
    for line in lines:
        if " click " in f" {line}":
            clicks += 1
        elif "text=" in line:
            typed = line.split("text=", 1)[1]
    expected_clicks = 1 if scenario == "botao" else 0
    return clicks == expected_clicks and typed == phrase, clicks, typed


def summary(rows: list[dict]) -> dict:
    walls = [row["wall_ms"] for row in rows]
    return {
        "rounds": len(rows),
        "successes": sum(1 for row in rows if row["accepted"]),
        "median_ms": round(statistics.median(walls), 1) if walls else None,
        "worst_ms": round(max(walls), 1) if walls else None,
        "best_ms": round(min(walls), 1) if walls else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rounds", type=int, default=3, help="rounds per mode (default 3)")
    parser.add_argument("--task", choices=("botao", "campo"), default="botao",
                        help="botao: press the button and fill the field; campo: only fill the field (default botao)")
    parser.add_argument("--provider", choices=tuple(PROVIDER_SPECS), help="openrouter, openai or anthropic (default: env or openrouter)")
    parser.add_argument("--model", help="override the main model of the chosen provider")
    parser.add_argument("--modes", choices=("ambos", "foto", "elementos"), default="ambos",
                        help="which observation modes to run (default: both, alternating)")
    parser.add_argument("--out", help="save full JSON results to this path")
    args = parser.parse_args()
    base = dataclasses.replace(Settings.from_env(provider=args.provider), settle_ms=280, launch_settle_ms=900, voice=False)
    if args.model:
        base = dataclasses.replace(base, model=args.model)
    key = api_key(base.api_key_env)
    if not key:
        print(f"Defina {base.api_key_env} para rodar o teste com o modelo real.", file=sys.stderr)
        return 2
    rounds = max(1, args.rounds)
    modes = ["foto", "elementos"] if args.modes == "ambos" else [args.modes]

    binary = compile_lab()
    work = Path(tempfile.mkdtemp(prefix="skydive-ax-ab-"))
    log_path = work / "lab.log"
    lab_env = {**os.environ, "SKYDIVE_TEST_LOG": str(log_path), "SKYDIVE_TEST_STAY_FRONT": "1"}
    lab = subprocess.Popen([str(binary)], env=lab_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rows: list[dict] = []
    try:
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            try:
                if "ready" in log_path.read_text(encoding="utf-8", errors="replace"):
                    break
            except OSError:
                pass
            time.sleep(0.15)
        else:
            print("A janela de teste não abriu.", file=sys.stderr)
            return 1

        order = [modes[index % len(modes)] for index in range(rounds * len(modes))]
        for index, mode in enumerate(order, start=1):
            phrase = f"skydive ax {index}"
            if args.task == "botao":
                task = (
                    "Clique no botão “Clique aqui”, depois clique no campo de texto, "
                    f"pressione cmd+a e digite exatamente: {phrase}"
                )
            else:
                task = f"Clique no campo de texto, pressione cmd+a e digite exatamente: {phrase}"
            local = dataclasses.replace(base, ax_mode="vision" if mode == "foto" else "auto")
            screen = MacScreen(local)
            if not wait_for_lab_front(screen):
                screen.close()
                print("A janela de teste não estava na frente; rodada abortada sem gastar chamada.", file=sys.stderr)
                return 2
            planner = build_planner(local)
            agent = Agent(screen, planner, local)
            since = log_length(log_path)
            started = time.perf_counter()
            error = ""
            actions: list[dict] = []
            try:
                result = agent.run(task, mode="live", max_steps=6)
                status, steps, model_calls, timings = (
                    result.status, result.steps, int(result.timings.get("model_calls", 0)), dict(result.timings)
                )
                actions = [dict(item) for item in result.actions]
                said = result.say
            except Exception as exc:  # keep the benchmark going, record the failure
                error = str(exc)
                status, steps, model_calls, timings, said = "error", 0, 0, {}, ""
            finally:
                agent.close()
            wall_ms = (time.perf_counter() - started) * 1000.0
            time.sleep(0.25)
            good, clicks, typed = verify(read_lines(log_path, since), phrase, args.task)
            accepted = status == "done" and good
            row = {
                "round": index,
                "mode": mode,
                "scenario": args.task,
                "phrase": phrase,
                "task": task,
                "wall_ms": wall_ms,
                "accepted": accepted,
                "status": status,
                "steps": steps,
                "model_calls": model_calls,
                "button_clicks_in_lab_log": clicks,
                "typed_in_lab_log": typed,
                "say": said,
                "error": error,
                "timings": timings,
                "actions": actions,
            }
            rows.append(row)
            sources = ",".join(str(step.get("source", "?")) for step in timings.get("steps", []))
            print(
                f"[{index}/{len(order)}] {mode:9s} {'ok' if accepted else 'FALHOU':6s} "
                f"{wall_ms / 1000.0:5.2f} s · passos {steps} · modelo {model_calls}x · "
                f"modelo {float(timings.get('planner_ms', 0.0)) / 1000.0:.2f}s · "
                f"tela {float(timings.get('capture_ms', 0.0)) / 1000.0:.2f}s · "
                f"elementos {float(timings.get('ax_ms', 0.0)) / 1000.0:.2f}s · "
                f"ações {float(timings.get('actions_ms', 0.0)) / 1000.0:.2f}s · "
                f"via {sources or '-'} · cliques {clicks} · texto {typed!r}",
                flush=True,
            )
    finally:
        lab.terminate()
        try:
            lab.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            lab.kill()
        try:
            log_path.unlink(missing_ok=True)
            work.rmdir()
        except OSError:
            pass

    report = {
        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "provider": base.provider,
        "scenario": args.task,
        "model": base.model,
        "fallback_model": base.fallback_model,
        "modes": {
            mode: summary([row for row in rows if row["mode"] == mode])
            for mode in modes
        },
        "rounds": rows,
    }
    print()
    for mode, label in (("foto", "foto (como antes)"), ("elementos", "elementos (Acessibilidade)")):
        data = report["modes"].get(mode)
        if not data or not data["rounds"]:
            continue
        print(
            f"{label}: mediana {data['median_ms'] / 1000.0:.2f} s · pior {data['worst_ms'] / 1000.0:.2f} s · "
            f"melhor {data['best_ms'] / 1000.0:.2f} s · acertos {data['successes']}/{data['rounds']}"
        )
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if all(row["accepted"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
