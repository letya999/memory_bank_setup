#!/usr/bin/env python3
"""Разрешает слияние в main только из dev."""

from __future__ import annotations

import os


def valid_source(base: str, head: str) -> bool:
    return base != "main" or head == "dev"


def main() -> int:
    base = os.getenv("GITHUB_BASE_REF") or os.getenv("CI_MERGE_REQUEST_TARGET_BRANCH_NAME", "")
    head = os.getenv("GITHUB_HEAD_REF") or os.getenv("CI_MERGE_REQUEST_SOURCE_BRANCH_NAME", "")
    if valid_source(base, head):
        return 0
    print(f"Слияние в main разрешено только из dev, получено: {head or '<неизвестно>'}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
