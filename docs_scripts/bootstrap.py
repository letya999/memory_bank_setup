#!/usr/bin/env python3
"""Разворачивает выбранный размер из канонического project_templates."""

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
MEMORY_BANK = ROOT / "memory_bank"
SIZES = MEMORY_BANK / "sizes"
STACKS = MEMORY_BANK / "stacks"
AGENT_TEMPLATES = MEMORY_BANK / "agent_templates"
PROJECT_TEMPLATES = MEMORY_BANK / "project_templates"
ROOT_PROJECT_FILES = {"AGENTS.md", "CLAUDE.md", "README.md", "QUICKSTART.md", "SECURITY.md"}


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
        if not file_path:
            raise ValueError(f"{path}: file item без path")
        if file_path in seen:
            raise ValueError(f"{path}: path указан дважды: {file_path}")
        seen.add(file_path)
        result.append(ProfileFile(
            path=file_path,
            template=template,
            agent_template=str(agent_template) if agent_template else None,
            required=bool(item.get("required", True)),
        ))
    return result


def inside(base: Path, rel: str, kind: str) -> Path:
    path = (base / rel).resolve()
    if not path.is_relative_to(base.resolve()):
        raise ValueError(f"{kind} выходит за разрешённый каталог: {rel}")
    return path


def target_path(rel: str) -> Path:
    return inside(ROOT, rel, "целевой путь")


def source_path(rel: str) -> Path:
    return inside(PROJECT_TEMPLATES, rel, "путь шаблона")


def agent_path(rel: str) -> Path:
    normalized = rel.removeprefix("docs_scripts/memory_bank/").removeprefix("memory_bank/")
    return inside(MEMORY_BANK, normalized, "agent_template")


def all_managed_files() -> set[str]:
    return {item.path for profile in SIZES.glob("*.yaml") for item in load_profile(profile.stem)}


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
    profiles: dict[str, list[ProfileFile]] = {}
    for path in sorted(SIZES.glob("*.yaml")):
        try:
            files = load_profile(path.stem)
            profiles[path.stem] = files
        except Exception as exc:  # noqa: BLE001 - валидатор собирает все ошибки
            errors.append(str(exc))
            continue
        for item in files:
            try:
                target_path(item.path)
                if not source_path(item.template).is_file():
                    errors.append(f"{path}: не найден шаблон {item.template}")
                if item.agent_template and not agent_path(item.agent_template).is_file():
                    errors.append(f"{path}: не найден agent_template {item.agent_template}")
            except ValueError as exc:
                errors.append(f"{path}: {exc}")

    maximum = {item.template for item in profiles.get("maximum", [])}
    if PROJECT_TEMPLATES.exists() and maximum:
        actual = {
            path.relative_to(PROJECT_TEMPLATES).as_posix()
            for path in PROJECT_TEMPLATES.rglob("*") if path.is_file()
        }
        for rel in sorted(actual - maximum):
            errors.append(f"project_templates содержит файл вне maximum.yaml: {rel}")
        for rel in sorted(maximum - actual):
            errors.append(f"maximum.yaml ссылается на отсутствующий шаблон: {rel}")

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

    for required in (SIZES, STACKS, AGENT_TEMPLATES, PROJECT_TEMPLATES):
        if not required.is_dir():
            errors.append(f"нет папки {required.relative_to(ROOT)}")

    if errors:
        for error in errors:
            print(f"ОШИБКА {error}")
        return 1
    print("YAML-профили и project_templates согласованы")
    return 0


def apply_size(size: str, dry_run: bool = False) -> int:
    selected = load_profile(size)
    selected_paths = {item.path for item in selected}
    for rel in sorted(all_managed_files() - selected_paths):
        target = target_path(rel)
        if target.is_file():
            if dry_run:
                print(f"будет удалено: {rel}")
            else:
                target.unlink()
                print(f"удалено: {rel}")
                remove_empty_parents(target)

    for item in selected:
        source = source_path(item.template)
        target = target_path(item.path)
        replace = item.path in ROOT_PROJECT_FILES
        if target.exists() and not replace:
            continue
        action = "будет заменено" if target.exists() else "будет создано"
        if dry_run:
            print(f"{action}: {item.path} <- project_templates/{item.template}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        print(f"{'заменено' if replace else 'создано'}: {item.path}")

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
