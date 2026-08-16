#!/usr/bin/env python3
"""Проверяет структуру specs и обновляет её индексы."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_ROOT = REPO_ROOT / "memory_bank" / "project_templates"
ROOT = REPO_ROOT if (REPO_ROOT / "specs").is_dir() else TEMPLATE_ROOT
SPECS = ROOT / "specs"
ZONES = ("active", "archive")
TEMPLATE = SPECS / "spec-template.md"
FRONT_RE = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.S)
REQ_RE = re.compile(r"^\s*[-*]\s+(R\d+)\.\s+", re.M)
REF_RE = re.compile(r"\bR\d+\b")
START = "<!-- СОДЕРЖИМОЕ: генерируется через just docs-fix, руками не править -->"
END = "<!-- КОНЕЦ СОДЕРЖИМОГО -->"


@dataclass
class Issue:
    path: Path
    code: str
    message: str


class SpecsLinter:
    def __init__(self, fix: bool, root: Path | None = None) -> None:
        self.fix = fix
        self.root = root or ROOT
        self.specs = self.root / "specs"
        self.template = self.specs / "spec-template.md"
        self.issues: list[Issue] = []
        self.docs: dict[Path, tuple[str, str]] = {}

    def error(self, path: Path, code: str, message: str) -> None:
        self.issues.append(Issue(path, code, message))

    def run(self) -> None:
        if not self.template.is_file():
            self.error(self.template, "SP01", "нет spec-template.md")
        else:
            self.check_spec(self.template, template=True)

        seen: dict[str, Path] = {}
        for zone in ZONES:
            base = self.specs / zone
            if not base.is_dir():
                self.error(base, "SP02", f"нет папки {zone}")
                continue
            for path in sorted(base.glob("*.md")):
                if path.name == "index.md":
                    continue
                if path.stem in seen:
                    self.error(path, "SP03", f"такое имя уже используется: {seen[path.stem].relative_to(self.specs)}")
                seen[path.stem] = path
                self.check_spec(path, template=False)

        self.sync_indexes()

    def check_spec(self, path: Path, template: bool) -> None:
        parsed = self.read_markdown(path)
        if not parsed:
            return
        meta, body = parsed
        for heading in ("## Задача", "## Требования", "## Чего не делаем", "## Критерии приёмки"):
            if heading not in body:
                self.error(path, "SP11", f"нет раздела {heading}")

        requirements = REQ_RE.findall(body)
        if not requirements:
            self.error(path, "SP12", "нет требований вида `- R1. ...`")
        if len(requirements) != len(set(requirements)):
            self.error(path, "SP12", "номер требования повторяется")

        acceptance = body.split("## Критерии приёмки", 1)[-1].split("\n## ", 1)[0]
        accepted = set(REF_RE.findall(acceptance))
        missing = set(requirements) - accepted
        if missing:
            self.error(path, "SP13", f"для требований нет критериев приёмки: {', '.join(sorted(missing))}")
        unknown = accepted - set(requirements)
        if unknown:
            self.error(path, "SP13", f"критерии ссылаются на неизвестные требования: {', '.join(sorted(unknown))}")
        if not template and "{{" in body:
            self.error(path, "SP14", "в активной спецификации остались плейсхолдеры")

        self.docs[path] = (str(meta.get("description", "")), str(meta.get("last_verified", "")))

    def read_markdown(self, path: Path) -> tuple[dict, str] | None:
        text = path.read_text(encoding="utf-8")
        match = FRONT_RE.match(text)
        if not match:
            self.error(path, "SP10", "нет YAML frontmatter")
            return None
        try:
            meta = yaml.safe_load(match.group(1)) or {}
        except yaml.YAMLError as exc:
            self.error(path, "SP10", f"frontmatter не разбирается: {exc}")
            return None
        if not isinstance(meta, dict):
            self.error(path, "SP10", "frontmatter должен быть отображением")
            return None
        missing = {"description", "last_verified"} - set(meta)
        forbidden = {"id", "status"} & set(meta)
        if missing:
            self.error(path, "SP10", f"нет полей: {', '.join(sorted(missing))}")
        if forbidden:
            self.error(path, "SP10", f"состояние задаётся папкой, удали: {', '.join(sorted(forbidden))}")
        return meta, match.group(2)

    def sync_indexes(self) -> None:
        for zone in ZONES:
            base = self.specs / zone
            rows = []
            for path in sorted(base.glob("*.md")):
                if path.name == "index.md" or path not in self.docs:
                    continue
                description, verified = self.docs[path]
                rows.append(f"| [{path.name}]({path.name}) | {description} | {verified} |")
            self.sync_index(base / "index.md", rows)

        root_rows = [
            "| [active/](active/index.md) | Действующие требования. | - |",
            "| [archive/](archive/index.md) | Прежние требования. | - |",
        ]
        if self.template in self.docs:
            description, verified = self.docs[self.template]
            root_rows.append(f"| [spec-template.md](spec-template.md) | {description} | {verified} |")
        self.sync_index(self.specs / "index.md", root_rows)

    def sync_index(self, path: Path, rows: list[str]) -> None:
        if not path.is_file():
            self.error(path, "SP20", "нет index.md")
            return
        text = path.read_text(encoding="utf-8")
        a, b = text.find(START), text.find(END)
        if a < 0 or b <= a:
            self.error(path, "SP20", "нет маркеров генерируемого индекса")
            return
        block = "\n".join([
            START, "", "| Документ | О чём | Сверено |", "| -------- | ----- | ------- |",
            *(rows or ["| - | документов нет | - |"]), "", END,
        ])
        old = text[a:b + len(END)]
        if old.strip() == block.strip():
            return
        if self.fix:
            path.write_text(text[:a] + block + text[b + len(END):], encoding="utf-8", newline="\n")
        else:
            self.error(path, "SP20", "индекс разошёлся с файлами. Запусти just docs-fix")

    def report(self) -> int:
        for issue in sorted(self.issues, key=lambda x: (str(x.path), x.code)):
            rel = issue.path.relative_to(self.root) if issue.path.is_relative_to(self.root) else issue.path
            print(f"ОШИБКА {rel} [{issue.code}] {issue.message}")
        print(f"\nСпецификаций: {len(self.docs) - int(self.template in self.docs)}, ошибок: {len(self.issues)}")
        return 1 if self.issues else 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fix", action="store_true")
    args = parser.parse_args()
    linter = SpecsLinter(args.fix)
    linter.run()
    return linter.report()


if __name__ == "__main__":
    raise SystemExit(main())
