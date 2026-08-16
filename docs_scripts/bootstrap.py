#!/usr/bin/env python3
"""Разворачивает шаблон выбранного размера.

Запускается через just:

    just docs-init minimal
    just docs-init medium
    just docs-init maximum

Состав memory bank лежит в docs_scripts/memory_bank/sizes/*.yaml. Скрипт не
знает структуру проекта заранее: он проверяет YAML, разворачивает root-шаблоны
и удаляет только те управляемые файлы, которые перечислены в других размерах.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("Нужен PyYAML: запусти just docs-setup-core", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parent.parent
MB = ROOT / "docs_scripts" / "memory_bank"
SIZES = MB / "sizes"
STACKS = MB / "stacks"
AGENT_TEMPLATES = MB / "agent_templates"

ROOT_RENAMES = {
    "AGENTS.template.md": "AGENTS.md",
    "CLAUDE.template.md": "CLAUDE.md",
    "README.template.md": "README.md",
    "QUICKSTART.template.md": "QUICKSTART.md",
}


@dataclass(frozen=True)
class ProfileFile:
    path: str
    template: str
    agent_template: str | None
    required: bool


def read_yaml(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: YAML должен быть отображением")
    return data


def load_profile(size: str) -> list[ProfileFile]:
    path = SIZES / f"{size}.yaml"
    data = read_yaml(path)
    files = data.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError(f"{path}: нет непустого списка files")

    result: list[ProfileFile] = []
    seen: set[str] = set()
    for item in files:
        if not isinstance(item, dict):
            raise ValueError(f"{path}: file item должен быть отображением")
        file_path = str(item.get("path", "")).strip()
        template = str(item.get("template", file_path)).strip()
        agent_template = item.get("agent_template")
        required = bool(item.get("required", True))
        if not file_path:
            raise ValueError(f"{path}: file item без path")
        if file_path in seen:
            raise ValueError(f"{path}: path указан дважды: {file_path}")
        seen.add(file_path)
        result.append(ProfileFile(file_path, template, str(agent_template) if agent_template else None, required))
    return result


def all_managed_files() -> set[str]:
    managed: set[str] = set()
    for path in SIZES.glob("*.yaml"):
        for item in load_profile(path.stem):
            managed.add(item.path)
            managed.add(item.template)
    managed.update(ROOT_RENAMES)
    managed.update(ROOT_RENAMES.values())
    return managed


def ensure_inside_root(rel: str) -> Path:
    target = (ROOT / rel).resolve()
    if not target.is_relative_to(ROOT):
        raise ValueError(f"путь выходит за репозиторий: {rel}")
    return target


def remove_empty_parents(path: Path) -> None:
    keep = {ROOT, ROOT / "docs", ROOT / "specs", ROOT / ".work"}
    parent = path.parent
    while parent not in keep and parent.is_relative_to(ROOT):
        try:
            parent.rmdir()
        except OSError:
            return
        parent = parent.parent


def check_profiles() -> int:
    errors: list[str] = []
    for path in sorted(SIZES.glob("*.yaml")):
        try:
            files = load_profile(path.stem)
        except Exception as exc:  # noqa: BLE001 - это валидатор, сообщение важнее типа
            errors.append(str(exc))
            continue
        for item in files:
            for rel in (item.path, item.template):
                try:
                    ensure_inside_root(rel)
                except ValueError as exc:
                    errors.append(f"{path}: {exc}")
                    continue
            if item.agent_template:
                target = ensure_inside_root(item.agent_template)
                if not target.exists():
                    errors.append(f"{path}: не найден agent_template {item.agent_template}")

    for path in sorted(STACKS.glob("*.yaml")):
        try:
            data = read_yaml(path)
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))
            continue
        if not data.get("id"):
            errors.append(f"{path}: нет id")
        if not isinstance(data.get("alternatives", []), list):
            errors.append(f"{path}: alternatives должен быть списком")

    if not AGENT_TEMPLATES.exists():
        errors.append(f"нет папки {AGENT_TEMPLATES.relative_to(ROOT)}")

    if errors:
        for error in errors:
            print(f"ОШИБКА {error}")
        return 1
    print("YAML-профили memory bank корректны")
    return 0


def apply_size(size: str, dry_run: bool = False) -> int:
    selected = load_profile(size)
    selected_paths = {item.path for item in selected}
    managed = all_managed_files()

    for src, dst in ROOT_RENAMES.items():
        source = ROOT / src
        target = ROOT / dst
        if source.exists():
            if dry_run:
                print(f"будет: {src} -> {dst}")
                continue
            if target.exists():
                target.unlink()
            shutil.move(source, target)
            print(f"{src} -> {dst}")

    for rel in sorted(managed - selected_paths):
        if rel in ROOT_RENAMES:
            continue
        target = ensure_inside_root(rel)
        if target.exists() and target.is_file():
            if dry_run:
                print(f"будет удалено: {rel}")
                continue
            target.unlink()
            print(f"удалено: {rel}")
            remove_empty_parents(target)

    for item in selected:
        target = ensure_inside_root(item.path)
        template = ensure_inside_root(item.template)
        if target.exists():
            continue
        if dry_run:
            print(f"будет создано: {item.path}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(template, target)
        print(f"создано: {item.path}")

    print()
    if dry_run:
        print(f"Dry-run размера завершён: {size}")
    else:
        print(f"Развёрнут размер: {size}")
        print("Дальше: заполни AGENTS.md, затем `just docs-fix` и `just docs-check`.")
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=["minimal", "medium", "maximum"], default="medium")
    parser.add_argument("--check-profiles", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.check_profiles:
        return check_profiles()
    return apply_size(args.size, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
