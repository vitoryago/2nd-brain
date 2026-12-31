#!/usr/bin/env python3
"""Compare the previous slow behaviour with the current one on the same live task.

Launches the floating Skydive Test Lab, runs real model tasks in two modes
alternating (3 rounds each by default), checks the typed text in the lab's own
log, and reports median, worst round and successes.

  legado: one helper process per call and a new connection per model call
  novo:   helper kept alive between calls and the provider connection reused

Both use the same fixed pause after each batch, so steps and screenshots match.

This spends real model calls and briefly moves the pointer inside the lab.
It needs macOS permissions and OPENROUTER_API_KEY. Nothing is published.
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
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from skydive.agent import Agent  # noqa: E402
from skydive.config import Settings  # noqa: E402
from skydive.planner import OpenRouterPlanner  # noqa: E402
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


def last_text_in_log(log_path: Path, since: int) -> str:
    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[since:]
    except OSError:
        return ""
    values = [line.split("text=", 1)[1] for line in lines if "text=" in line]
    return values[-1] if values else ""


def log_length(log_path: Path) -> int:
    try:
        return len(log_path.read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        return 0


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
    parser.add_argument("--out", help="save full JSON results to this path")
    args = parser.parse_args()
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        print("Defina OPENROUTER_API_KEY para rodar o teste com o modelo real.", file=sys.stderr)
        return 2
    rounds = max(1, args.rounds)
    # ax_mode="vision" keeps this comparison about the helper and the connection: both sides
    # plan from the screenshot, as before Accessibility existed. See bench_live_ax.py for AX.
    settings = dataclasses.replace(
        Settings.from_env(), settle_ms=280, launch_settle_ms=900, voice=False, ax_mode="vision"
    )

    binary = compile_lab()
    work = Path(tempfile.mkdtemp(prefix="skydive-ab-"))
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

        # Alternate modes so machine load and provider drift affect both sides alike.
        order = ["legado" if index % 2 == 0 else "novo" for index in range(rounds * 2)]
        for index, mode in enumerate(order, start=1):
            phrase = f"skydive {index}"
            task = f"Clique no campo de texto, pressione cmd+a e digite exatamente: {phrase}"
            screen = MacScreen(settings)
            legacy = mode == "legado"
            if legacy:
                screen.native.persistent = False
            planner = OpenRouterPlanner(
                settings, key=key, opener=urllib.request.urlopen if legacy else None
            )
            agent = Agent(screen, planner, settings)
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
            except Exception as exc:  # keep the benchmark going, record the failure
                error = str(exc)
                status, steps, model_calls, timings = "error", 0, 0, {}
            finally:
                agent.close()
            wall_ms = (time.perf_counter() - started) * 1000.0
            typed = last_text_in_log(log_path, since)
            accepted = status == "done" and typed == phrase
            row = {
                "round": index,
                "mode": mode,
                "phrase": phrase,
                "task": task,
                "wall_ms": wall_ms,
                "accepted": accepted,
                "status": status,
                "steps": steps,
                "model_calls": model_calls,
                "typed_in_lab_log": typed,
                "error": error,
                "timings": timings,
                "actions": actions,
            }
            rows.append(row)
            print(
                f"[{index}/{rounds * 2}] {mode:6s} {'ok' if accepted else 'FALHOU':6s} "
                f"{wall_ms / 1000.0:5.2f} s · passos {steps} · modelo {model_calls}x · "
                f"modelo {float(timings.get('planner_ms', 0.0)) / 1000.0:.2f}s · "
                f"tela {float(timings.get('capture_ms', 0.0)) / 1000.0:.2f}s · "
                f"espera {float(timings.get('settle_ms', 0.0)) / 1000.0:.2f}s",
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
        "model": settings.model,
        "modes": {
            "legado": summary([row for row in rows if row["mode"] == "legado"]),
            "novo": summary([row for row in rows if row["mode"] == "novo"]),
        },
        "rounds": rows,
    }
    print()
    for mode, label in (("legado", "antes (legado)"), ("novo", "depois (novo)")):
        data = report["modes"][mode]
        print(
            f"{label}: mediana {data['median_ms'] / 1000.0:.2f} s · pior {data['worst_ms'] / 1000.0:.2f} s · "
            f"melhor {data['best_ms'] / 1000.0:.2f} s · acertos {data['successes']}/{data['rounds']}"
        )
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if all(row["accepted"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
