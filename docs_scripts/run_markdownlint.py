#!/usr/bin/env python3
"""Запускает локальный markdownlint из optional Node layer."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "docs_scripts"


def main() -> int:
    if os.name == "nt":
        exe = SCRIPTS / "node_modules" / ".bin" / "markdownlint-cli2.cmd"
    else:
        exe = SCRIPTS / "node_modules" / ".bin" / "markdownlint-cli2"
    if not exe.exists():
        print("markdownlint-cli2 не установлен. Запусти just docs-setup-site.", file=sys.stderr)
        return 2
    return subprocess.call([
        str(exe),
        "--config",
        str(SCRIPTS / ".markdownlint-cli2.jsonc"),
        "**/*.md",
        "!**/node_modules/**",
        "!.site/**",
        "!.serena/**",
        "!.venv/**",
    ], cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
