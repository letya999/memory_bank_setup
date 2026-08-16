#!/usr/bin/env python3
"""Переносимо готовит .venv для документационных инструментов."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "docs_scripts"
VENV = ROOT / ".venv"


def venv_python() -> Path:
    if os.name == "nt":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["core", "site"], default="core")
    args = parser.parse_args()

    if not VENV.exists():
        venv.EnvBuilder(with_pip=True).create(VENV)

    req = SCRIPTS / f"requirements-{args.profile}.txt"
    python = venv_python()
    subprocess.check_call([str(python), "-m", "pip", "install", "-r", str(req)])
    if args.profile == "site":
        npm = shutil.which("npm")
        if not npm:
            print("npm не найден. Node/npm нужен только для docs-setup-site.", file=sys.stderr)
            return 2
        subprocess.check_call([npm, "install"], cwd=SCRIPTS)
    print(f"готово: {req.relative_to(ROOT)} установлены в .venv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
