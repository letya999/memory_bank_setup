#!/usr/bin/env python3
"""Проверка папок изменений в .work.

Запуск:
    python tools/work_lint.py           проверить
    python tools/work_lint.py --fix     нормализовать frontmatter и пересобрать доску
    python tools/work_lint.py --format github

Состояние изменения - это frontmatter его change.md и зона, в которой лежит папка.
Ничего, что выводится из имени папки, зоны или git, в файле не хранится.

Код возврата 1, если есть хотя бы одна ошибка.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("Нужен PyYAML: pip install -r requirements-docs.txt", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / ".work"
ZONES = ("todo", "in-progress", "done")

DIR_RE = re.compile(r"^CHG-\d{3}-[a-z0-9]+(?:-[a-z0-9]+)*$")
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.S)

# Списки задач. Порядок значим: он же порядок ключей при нормализации.
BUCKETS = ("done", "now", "next", "blocked")

class _Dumper(yaml.SafeDumper):
    """Списки с отступом под ключом: так их видит yamllint и так их пишут руками."""

    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


BOARD_START = "<!-- ДОСКА: генерируется через work_lint.py --fix, руками не править -->"
BOARD_END = "<!-- КОНЕЦ ДОСКИ -->"


@dataclass
class Issue:
    level: str
    path: Path
    code: str
    message: str


@dataclass
class Change:
    zone: str
    path: Path
    meta: dict
    body: str

    @property
    def id(self) -> str:
        return "-".join(self.path.name.split("-")[:2])

    @property
    def title(self) -> str:
        m = re.search(r"^#\s+(.+)$", self.body, re.M)
        return m.group(1).strip() if m else self.path.name

    @property
    def branch(self) -> str:
        return f"feature/{self.path.name}"

    def bucket(self, name: str) -> list:
        value = self.meta.get(name) or []
        return value if isinstance(value, list) else []

    @property
    def total(self) -> int:
        return sum(len(self.bucket(b)) for b in BUCKETS)

    @property
    def progress(self) -> str:
        return f"{len(self.bucket('done'))}/{self.total}" if self.total else "-"


class WorkLinter:
    def __init__(self, fix: bool) -> None:
        self.fix = fix
        self.issues: list[Issue] = []
        self.changes: list[Change] = []

    def error(self, path: Path, code: str, message: str) -> None:
        self.issues.append(Issue("error", path, code, message))

    def warn(self, path: Path, code: str, message: str) -> None:
        self.issues.append(Issue("warning", path, code, message))

    # -- обход -----------------------------------------------------------

    def run(self) -> None:
        if not WORK.exists():
            return
        for zone in ZONES:
            zone_dir = WORK / zone
            if not zone_dir.exists():
                continue
            for path in sorted(p for p in zone_dir.iterdir() if p.is_dir()):
                self.check_change(zone, path)
        self.check_unique_ids()
        self.write_board() if self.fix else self.check_board()

    def check_change(self, zone: str, path: Path) -> None:
        if not DIR_RE.match(path.name):
            self.error(path, "WK01", "имя папки не по форме CHG-NNN-краткое-название")

        file = path / "change.md"
        if not file.exists():
            self.error(path, "WK02", "нет change.md")
            return

        text = file.read_text(encoding="utf-8")
        m = FRONTMATTER_RE.match(text)
        if not m:
            self.error(file, "WK03", "нет frontmatter со списками задач")
            return
        try:
            meta = yaml.safe_load(m.group(1)) or {}
        except yaml.YAMLError as exc:
            self.error(file, "WK04", f"frontmatter не разбирается: {exc}")
            return
        if not isinstance(meta, dict):
            self.error(file, "WK04", "frontmatter должен быть отображением")
            return

        change = Change(zone=zone, path=path, meta=meta, body=m.group(2))
        self.check_meta(file, change)
        self.check_zone(file, change)
        self.changes.append(change)

        if self.fix:
            self.normalise(file, change)

    # -- проверки --------------------------------------------------------

    def check_meta(self, file: Path, change: Change) -> None:
        allowed = {"spec", *BUCKETS}
        extra = set(change.meta) - allowed
        if extra:
            self.error(
                file, "WK10",
                f"лишние поля: {', '.join(sorted(extra))}. Разрешены только "
                f"{', '.join(sorted(allowed))}. Остальное выводится из имени папки, зоны или git",
            )
        for name in BUCKETS:
            if name not in change.meta:
                self.error(file, "WK11", f"нет списка задач: {name}")
            elif not isinstance(change.meta[name], (list, type(None))):
                self.error(file, "WK12", f"{name} должно быть списком")

        for name in ("done", "now", "next"):
            for task in change.bucket(name):
                if not isinstance(task, str) or not task.strip():
                    self.error(file, "WK13", f"{name}: задача должна быть непустой строкой")
                elif len(task) < 10:
                    self.warn(file, "WK14", f"{name}: задача слишком коротка: {task!r}")

        # Блокер записывается как «задача: чего не хватает». YAML читает это
        # отображением, и это удачно: причина обязательна на уровне синтаксиса,
        # а не на уровне договорённости.
        for item in change.bucket("blocked"):
            if not isinstance(item, dict) or len(item) != 1:
                self.error(
                    file, "WK15",
                    f"блокер записывается как «задача: чего не хватает», получено {item!r}",
                )
            elif not str(next(iter(item.values())) or "").strip():
                self.error(file, "WK15", f"блокер без причины: {next(iter(item))!r}")

        spec = change.meta.get("spec")
        if spec and not (ROOT / str(spec)).exists():
            self.error(file, "WK16", f"постановка не найдена: {spec}")

        if not re.search(r"^#\s+.+$", change.body, re.M):
            self.error(file, "WK17", "нет заголовка первого уровня с названием изменения")

    def check_zone(self, file: Path, change: Change) -> None:
        """Зона несёт смысл, поэтому её проверяют, а не дублируют полем."""
        now, done = change.bucket("now"), change.bucket("done")
        blocked, nxt = change.bucket("blocked"), change.bucket("next")

        if change.zone == "todo" and (now or done):
            self.error(
                file, "WK20",
                "работа уже идёт, а папка в todo. Заведи ветку и перенеси в in-progress",
            )

        if change.zone == "in-progress" and not (now or blocked):
            self.error(
                file, "WK21",
                "папка в in-progress, но ничего не взято в работу и нет блокеров",
            )

        if change.zone == "done":
            if now or nxt or blocked:
                left = ", ".join(as_text(t) for t in (*now, *nxt, *blocked))
                self.error(file, "WK22", f"в done с незакрытыми задачами: {left}")
            if not done:
                self.error(file, "WK23", "в done без единой выполненной задачи")
            if "{{" in change.body:
                self.error(file, "WK24", "в done с незаполненными плейсхолдерами")

    def check_unique_ids(self) -> None:
        seen: dict[str, Path] = {}
        for change in self.changes:
            if change.id in seen:
                self.error(
                    change.path, "WK30",
                    f"идентификатор {change.id} уже занят: {seen[change.id].relative_to(ROOT)}",
                )
            seen[change.id] = change.path

    # -- доска -----------------------------------------------------------

    def render_board(self) -> str:
        order = {"in-progress": 0, "todo": 1, "done": 2}
        rows = []
        for c in sorted(self.changes, key=lambda c: (order[c.zone], c.path.name)):
            spec = f"`{Path(str(c.meta['spec'])).stem}`" if c.meta.get("spec") else "-"
            link = c.path.relative_to(WORK).as_posix()
            rows.append(
                f"| [{c.id}]({link}/change.md) | {c.title} | {c.zone} | {c.progress} | {spec} |"
            )
        if not rows:
            rows = ["| - | сейчас работ нет | - | - | - |"]
        return "\n".join([
            BOARD_START, "",
            "| CHG | Что делаем | Зона | Готово | Спека |",
            "| --- | ---------- | ---- | ------ | ----- |",
            *rows, "", BOARD_END,
        ])

    def board_bounds(self, text: str):
        start, end = text.find(BOARD_START), text.find(BOARD_END)
        return (start, end + len(BOARD_END)) if start != -1 and end > start else None

    def write_board(self) -> None:
        index = WORK / "index.md"
        text = index.read_text(encoding="utf-8")
        bounds = self.board_bounds(text)
        if not bounds:
            self.error(index, "WK40", "в index.md нет маркеров доски")
            return
        start, end = bounds
        index.write_text(text[:start] + self.render_board() + text[end:], encoding="utf-8", newline="\n")

    def check_board(self) -> None:
        index = WORK / "index.md"
        if not index.exists():
            return
        text = index.read_text(encoding="utf-8")
        bounds = self.board_bounds(text)
        if not bounds:
            self.error(index, "WK40", "в index.md нет маркеров доски")
            return
        start, end = bounds
        if text[start:end].strip() != self.render_board().strip():
            self.error(index, "WK41", "доска разошлась с работами. Запусти work_lint.py --fix")

    # -- нормализация ----------------------------------------------------

    def normalise(self, file: Path, change: Change) -> None:
        """Канонический frontmatter: фиксированный порядок ключей, блочные списки.

        Комментариев во frontmatter нет по определению, поэтому обычного дампа
        достаточно и round-trip библиотека не нужна.
        """
        ordered = {"spec": change.meta.get("spec")}
        ordered.update({b: change.bucket(b) for b in BUCKETS})
        dumped = yaml.dump(
            ordered, Dumper=_Dumper, allow_unicode=True, sort_keys=False, indent=2,
            default_flow_style=False, width=100,
        )
        new = f"---\n{dumped}---\n{change.body}"
        if new != file.read_text(encoding="utf-8"):
            file.write_text(new, encoding="utf-8", newline="\n")

    # -- вывод -----------------------------------------------------------

    def report(self, fmt: str) -> int:
        errors = [i for i in self.issues if i.level == "error"]
        if fmt == "github":
            for i in self.issues:
                kind = "error" if i.level == "error" else "warning"
                print(f"::{kind} file={i.path.relative_to(ROOT)},title={i.code}::{i.message}")
        else:
            for i in sorted(self.issues, key=lambda i: (str(i.path), i.code)):
                mark = "ОШИБКА " if i.level == "error" else "warning"
                print(f"{mark} {i.path.relative_to(ROOT)} [{i.code}] {i.message}")
            print()
            print(f"Изменений: {len(self.changes)}, ошибок: {len(errors)}, "
                  f"предупреждений: {len(self.issues) - len(errors)}")
        return 1 if errors else 0


def as_text(task) -> str:
    """Блокер хранится отображением «задача: причина», остальные задачи - строкой."""
    if isinstance(task, dict) and len(task) == 1:
        key, value = next(iter(task.items()))
        return f"{key} ({value})"
    return str(task)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fix", action="store_true",
                        help="нормализовать frontmatter и пересобрать доску")
    parser.add_argument("--format", choices=["text", "github"], default="text")
    args = parser.parse_args()

    linter = WorkLinter(fix=args.fix)
    linter.run()
    return linter.report(args.format)


if __name__ == "__main__":
    sys.exit(main())
