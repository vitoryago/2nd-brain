#!/usr/bin/env python3
"""Measure local screen capture and the instant fast path.

Safe by default: only screen capture and simulated shortcuts, no clicks.
Pass --live to also send real 'scroll down' events to whatever window is under
the pointer.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from skydive.config import Settings  # noqa: E402
from skydive.screen import MacScreen  # noqa: E402


def summary(values: list[float]) -> str:
    ordered = [round(v, 1) for v in values]
    return f"median={statistics.median(values):.1f} min={min(values):.1f} max={max(values):.1f} runs={ordered}"


def run_cli(args: list[str]) -> tuple[float, dict]:
    binary = ROOT / ".venv" / "bin" / "skydive"
    started = time.perf_counter()
    proc = subprocess.run([str(binary), *args], capture_output=True, text=True, check=True)
    wall = (time.perf_counter() - started) * 1000.0
    return wall, json.loads(proc.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=6, help="number of runs per measurement (default 6)")
    parser.add_argument("--live", action="store_true", help="also send real scroll events")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args()
    runs = max(2, args.runs)
    settings = Settings.from_env()
    screen = MacScreen(settings)
    info = screen.doctor()
    if not info.get("screen_capture"):
        print("Permissão de Gravação de Tela ausente. Rode: skydive doctor", file=sys.stderr)
        return 1
    screen.capture()  # warm-up
    captures = []
    for _ in range(max(10, runs)):
        frame = screen.capture()
        captures.append(frame.capture_ms)
    results: dict[str, object] = {
        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "screen": [info.get("screen_width"), info.get("screen_height")],
        "capture_ms": captures,
        "modes": {},
    }
    modes = [("dry_run", ["run", "role para baixo", "--json"])]
    if args.live:
        modes.append(("live", ["run", "role para baixo", "--json", "--live"]))
    for name, command in modes:
        walls, cores = [], []
        for _ in range(runs):
            wall, data = run_cli(command)
            walls.append(wall)
            cores.append(float(data["timings"]["total_ms"]))
        results["modes"][name] = {"core_ms": cores, "wall_ms": walls}  # type: ignore[index]
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print(f"Tela {info.get('screen_width')} x {info.get('screen_height')} pontos · {time.strftime('%d/%m/%Y %H:%M:%S')}")
        print(f"Captura ({len(captures)} rodadas): {summary(captures)} ms")
        for name, values in results["modes"].items():  # type: ignore[union-attr]
            print(f"Atalho simulado ({name}), núcleo: {summary(values['core_ms'])} ms")
            print(f"Atalho ({name}), Terminal completo: {summary(values['wall_ms'])} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
