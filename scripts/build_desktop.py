#!/usr/bin/env python3
"""Build a single-file Bro desktop executable for the current OS with PyInstaller.

Requires: python -m pip install pyinstaller
Output: dist/Bro.exe on Windows, dist/Bro on Linux/macOS.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    try:
        from PyInstaller.__main__ import run
    except ImportError:
        print("Instale o PyInstaller primeiro: python -m pip install pyinstaller", file=sys.stderr)
        return 2
    ui = ROOT / "src" / "bro" / "ui.html"
    args = [
        str(ROOT / "packaging" / "bro_desktop.py"),
        "--noconfirm", "--clean", "--onefile", "--windowed", "--name", "Bro",
        "--paths", str(ROOT / "src"),
        "--add-data", f"{ui}{os.pathsep}bro",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build" / "pyinstaller"),
        "--specpath", str(ROOT / "build"),
    ]
    run(args)
    name = "Bro.exe" if sys.platform == "win32" else "Bro"
    out = ROOT / "dist" / name
    if not out.exists():
        print(f"O executável não foi gerado em {out}", file=sys.stderr)
        return 1
    print(f"Pronto: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
