#!/usr/bin/env python3
"""Запускает документационный инструмент через .venv, если он есть."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV = ROOT / ".venv"


def venv_python() -> Path:
    if os.name == "nt":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: run_tool.py [--module module|script.py] [args...]", file=sys.stderr)
        return 2

    python = venv_python()
    if not python.exists():
        python = Path(sys.executable)

    if argv[0] == "--module":
        if len(argv) < 2:
            print("run_tool.py: --module требует имя модуля", file=sys.stderr)
            return 2
        cmd = [str(python), "-m", argv[1], *argv[2:]]
    else:
        cmd = [str(python), *argv]

    return subprocess.call(cmd, cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
