#!/usr/bin/env python3
"""Проверяет структуру .work и обновляет общую доску."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_ROOT = REPO_ROOT / "memory_bank" / "project_templates"
ROOT = REPO_ROOT if (REPO_ROOT / ".work").is_dir() else TEMPLATE_ROOT
WORK = ROOT / ".work"
ZONES = ("todo", "in-progress", "done")
TASK_ZONES = ZONES
DEBT = WORK / "tech-debt"
FRONT_RE = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.S)
CHANGE_RE = re.compile(r"^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$")
DEBT_RE = re.compile(r"^DEBT-\d{3}-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
BOARD_START = "<!-- ДОСКА: генерируется через just docs-fix, руками не править -->"
BOARD_END = "<!-- КОНЕЦ ДОСКИ -->"
DEBT_START = "<!-- СОДЕРЖИМОЕ: генерируется через just docs-fix, руками не править -->"
DEBT_END = "<!-- КОНЕЦ СОДЕРЖИМОГО -->"


@dataclass
class Issue:
    path: Path
    code: str
    message: str


@dataclass
class Change:
    zone: str
    path: Path
    description: str
    updated: str
    open_findings: int
    task_done: int
    task_total: int


class WorkLinter:
    def __init__(self, fix: bool, root: Path | None = None) -> None:
        self.fix = fix
        self.root = root or ROOT
        self.work = self.root / ".work"
        self.debt = self.work / "tech-debt"
        self.issues: list[Issue] = []
        self.changes: list[Change] = []

    def error(self, path: Path, code: str, message: str) -> None:
        self.issues.append(Issue(path, code, message))

    def run(self) -> None:
        for zone in ZONES:
            base = self.work / zone
            if not base.is_dir():
                self.error(base, "WK01", f"нет рабочей зоны {zone}")
                continue
            for path in sorted(p for p in base.iterdir() if p.is_dir()):
                self.check_change(zone, path)
        self.check_debt()
        self.sync_board()

    def read_markdown(self, path: Path, code: str) -> tuple[dict, str] | None:
        if not path.is_file():
            self.error(path, code, "файл не найден")
            return None
        text = path.read_text(encoding="utf-8")
        match = FRONT_RE.match(text)
        if not match:
            self.error(path, code, "нет YAML frontmatter")
            return None
        try:
            meta = yaml.safe_load(match.group(1)) or {}
        except yaml.YAMLError as exc:
            self.error(path, code, f"frontmatter не разбирается: {exc}")
            return None
        if not isinstance(meta, dict):
            self.error(path, code, "frontmatter должен быть отображением")
            return None
        missing = {"description", "last_verified"} - set(meta)
        forbidden = {"id", "status", "owner", "depends_on", "touches"} & set(meta)
        if missing:
            self.error(path, code, f"нет полей: {', '.join(sorted(missing))}")
        if forbidden:
            self.error(path, code, f"состояние не дублируется во frontmatter: {', '.join(sorted(forbidden))}")
        return meta, match.group(2)

    def check_change(self, zone: str, path: Path) -> None:
        if not CHANGE_RE.match(path.name):
            self.error(path, "WK01", "имя изменения должно быть kebab-case")
        allowed = {"plan.md", "state.yaml", "tasks", "artifacts"}
        for child in path.iterdir():
            if child.name not in allowed:
                self.error(child, "WK05", "неизвестный файл в корне изменения")

        parsed = self.read_markdown(path / "plan.md", "WK02")
        state = self.read_state(path / "state.yaml")
        if not parsed or state is None:
            return
        meta, body = parsed
        for heading in ("## Цель", "## План", "## Критерии приёмки"):
            if heading not in body:
                self.error(path / "plan.md", "WK03", f"нет раздела {heading}")

        done, total = self.check_tasks(path / "tasks")
        self.check_artifacts(path / "artifacts")
        review = state.get("review", {})
        opened = review.get("open", []) if isinstance(review, dict) else []
        if zone == "done":
            if opened:
                self.error(path / "state.yaml", "WK40", "в done остались открытые замечания")
            if total and done != total:
                self.error(path / "tasks", "WK40", "в done остались незавершённые задачи")
            if "{{" in body:
                self.error(path / "plan.md", "WK41", "в done остались плейсхолдеры")

        self.changes.append(Change(
            zone=zone,
            path=path,
            description=str(meta.get("description", "")),
            updated=str(state.get("last_updated", "")),
            open_findings=len(opened),
            task_done=done,
            task_total=total,
        ))

    def read_state(self, path: Path) -> dict | None:
        if not path.is_file():
            self.error(path, "WK10", "нет state.yaml рядом с plan.md")
            return None
        try:
            state = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            self.error(path, "WK10", f"state.yaml не разбирается: {exc}")
            return None
        if not isinstance(state, dict):
            self.error(path, "WK10", "state.yaml должен быть отображением")
            return None
        required = {"description", "last_updated", "done", "current", "next", "evidence", "review"}
        missing = required - set(state)
        if missing:
            self.error(path, "WK11", f"нет полей: {', '.join(sorted(missing))}")
        if {"id", "status", "owner", "tasks"} & set(state):
            self.error(path, "WK11", "статус и список задач определяются файловой структурой")
        for key in ("done", "current", "next", "evidence"):
            if key in state and not isinstance(state[key], list):
                self.error(path, "WK11", f"{key} должен быть списком")
        review = state.get("review")
        if not isinstance(review, dict) or not all(isinstance(review.get(k), list) for k in ("open", "resolved")):
            self.error(path, "WK12", "review должен содержать списки open и resolved")
        return state

    def check_tasks(self, tasks: Path) -> tuple[int, int]:
        if not tasks.exists():
            return 0, 0
        if not tasks.is_dir():
            self.error(tasks, "WK20", "tasks должен быть папкой")
            return 0, 0
        names: set[str] = set()
        total = done = 0
        for child in tasks.iterdir():
            if child.name not in TASK_ZONES or not child.is_dir():
                self.error(child, "WK20", "в tasks разрешены только папки todo, in-progress и done")
                continue
            for task in sorted(child.iterdir()):
                if not task.is_file() or task.suffix != ".md":
                    self.error(task, "WK21", "задача должна быть Markdown-файлом")
                    continue
                if task.stem in names:
                    self.error(task, "WK21", "задача с таким именем уже есть в другой зоне")
                names.add(task.stem)
                total += 1
                done += child.name == "done"
                parsed = self.read_markdown(task, "WK22")
                if parsed:
                    _, body = parsed
                    for heading in ("## Цель", "## Алгоритм", "## Критерии приёмки"):
                        if heading not in body:
                            self.error(task, "WK23", f"нет раздела {heading}")
        if total == 0:
            self.error(tasks, "WK20", "пустая tasks не нужна: удали её")
        return done, total

    def check_artifacts(self, artifacts: Path) -> None:
        if not artifacts.exists():
            return
        if not artifacts.is_dir():
            self.error(artifacts, "WK30", "artifacts должен быть папкой")
            return
        children = list(artifacts.iterdir())
        if not children:
            self.error(artifacts, "WK30", "пустая artifacts не нужна: удали её")
        for child in children:
            if child.is_dir():
                self.error(child, "WK30", "artifacts должна быть плоской")
            if child.name.lower() == "readme.md":
                self.error(child, "WK30", "README-заглушка в artifacts не нужна")

    def check_debt(self) -> None:
        if not self.debt.exists():
            return
        rows: list[str] = []
        for file in sorted(self.debt.glob("*.md")):
            if file.name in ("index.md", "debt-template.md"):
                continue
            if not DEBT_RE.match(file.name):
                self.error(file, "WK80", "имя не по форме DEBT-NNN-краткое-название.md")
                continue
            text = file.read_text(encoding="utf-8")
            for heading in ("## Где", "## Чем расплачиваемся", "## Когда переделывать"):
                if heading not in text:
                    self.error(file, "WK80", f"нет раздела {heading}")
            title = re.search(r"^#\s+(.+)$", text, re.M)
            rows.append(f"| [{file.stem}]({file.name}) | {title.group(1) if title else file.stem} |")
        self.sync_block(
            self.debt / "index.md", DEBT_START, DEBT_END,
            ["| Запись | О чём |", "| ------ | ----- |", *(rows or ["| - | записей нет |"])],
            "WK80",
        )

    def render_board(self) -> list[str]:
        order = {"in-progress": 0, "todo": 1, "done": 2}
        rows = []
        for change in sorted(self.changes, key=lambda c: (order[c.zone], c.path.name)):
            link = change.path.relative_to(self.work).as_posix()
            progress = f"{change.task_done}/{change.task_total}" if change.task_total else "-"
            rows.append(
                f"| [{change.path.name}]({link}/plan.md) | {change.description} | {change.zone} | "
                f"{change.updated} | {change.open_findings} | {progress} |"
            )
        return [
            "| Изменение | О чём | Зона | Обновлено | Замечания | Задачи |",
            "| --------- | ----- | ---- | --------- | --------- | ------ |",
            *(rows or ["| - | сейчас работ нет | - | - | - | - |"]),
        ]

    def sync_board(self) -> None:
        self.sync_block(self.work / "index.md", BOARD_START, BOARD_END, self.render_board(), "WK70")

    def sync_block(self, path: Path, start: str, end: str, lines: list[str], code: str) -> None:
        if not path.is_file():
            return
        text = path.read_text(encoding="utf-8")
        a, b = text.find(start), text.find(end)
        if a < 0 or b <= a:
            self.error(path, code, "нет маркеров генерируемого блока")
            return
        block = "\n".join([start, "", *lines, "", end])
        old = text[a:b + len(end)]
        if old.strip() == block.strip():
            return
        if self.fix:
            path.write_text(text[:a] + block + text[b + len(end):], encoding="utf-8", newline="\n")
        else:
            self.error(path, code, "индекс разошёлся с файлами. Запусти just docs-fix")

    def report(self, fmt: str) -> int:
        for issue in sorted(self.issues, key=lambda x: (str(x.path), x.code)):
            rel = issue.path.relative_to(self.root) if issue.path.is_relative_to(self.root) else issue.path
            if fmt == "github":
                print(f"::error file={rel},title={issue.code}::{issue.message}")
            else:
                print(f"ОШИБКА {rel} [{issue.code}] {issue.message}")
        if fmt == "text":
            print(f"\nИзменений: {len(self.changes)}, ошибок: {len(self.issues)}")
        return 1 if self.issues else 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fix", action="store_true")
    parser.add_argument("--format", choices=("text", "github"), default="text")
    args = parser.parse_args()
    linter = WorkLinter(args.fix)
    linter.run()
    return linter.report(args.format)


if __name__ == "__main__":
    raise SystemExit(main())
