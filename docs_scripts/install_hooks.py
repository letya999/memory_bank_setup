#!/usr/bin/env python3
"""Устанавливает переносимые git hooks через core.hooksPath."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / ".githooks"

HOOK_BODIES = {
    "pre-commit": "#!/bin/sh\njust pre-commit\n",
    "pre-push": "#!/bin/sh\njust pre-push\n",
}


def main() -> int:
    HOOKS.mkdir(exist_ok=True)
    for name, body in HOOK_BODIES.items():
        path = HOOKS / name
        path.write_text(body, encoding="utf-8", newline="\n")
        if os.name != "nt":
            mode = path.stat().st_mode
            path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    subprocess.check_call(["git", "config", "core.hooksPath", ".githooks"], cwd=ROOT)
    print("хуки установлены: .githooks через git config core.hooksPath")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
