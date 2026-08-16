#!/usr/bin/env python3
"""Проверяет локальное окружение memory bank."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def ok(name: str, value: str) -> None:
    print(f"OK   {name}: {value}")


def warn(name: str, value: str) -> None:
    print(f"WARN {name}: {value}")


def main() -> int:
    ok("python", sys.version.split()[0])

    just = shutil.which("just")
    if just:
        ok("just", just)
    else:
        warn("just", "не найден в PATH")

    venv = ROOT / ".venv"
    if venv.exists():
        ok(".venv", "есть")
    else:
        warn(".venv", "нет; запусти just docs-setup-core")

    for module in ("yaml", "yamllint"):
        if importlib.util.find_spec(module):
            ok(module, "доступен")
        else:
            warn(module, "не найден; запусти just docs-setup-core")

    npm = shutil.which("npm")
    if npm:
        ok("npm", npm)
    else:
        warn("npm", "не найден; нужен только для docs-setup-site/docs-check-site")

    try:
        hooks = subprocess.check_output(
            ["git", "config", "--get", "core.hooksPath"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except subprocess.CalledProcessError:
        hooks = ""
    if hooks == ".githooks":
        ok("hooks", ".githooks")
    else:
        warn("hooks", "не установлены; запусти just docs-hooks-install")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
