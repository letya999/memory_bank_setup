#!/usr/bin/env python3
"""Проверка документации: frontmatter, ссылки, индексы, mermaid, свежесть, язык.

Запускается через just, а не напрямую:

    just docs-check-docs   проверить
    just docs-fix          пересобрать таблицы в index.md

Флаги: --template разрешает плейсхолдеры {{...}}, --changed-only проверяет
только staged Markdown-файлы для pre-commit, --fix перегенерирует индексы,
--max-age задаёт порог протухания, --format github выводит аннотации для раннера.

Код возврата 1, если есть хотя бы одна ошибка. Предупреждения не влияют на код возврата.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys

import yaml
from dataclasses import dataclass
from pathlib import Path

from docs_scripts.index_lint import IndexMixin, TABLE_END as TABLE_END, TABLE_START as TABLE_START
from docs_scripts.links_lint import LinksMixin
from docs_scripts.markdown_utils import (
    FRONTMATTER_RE,
    PLACEHOLDER_RE,
    iter_fences,
    iter_lines_outside_fences,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_ROOT = REPO_ROOT / "memory_bank" / "project_templates"
ROOT = REPO_ROOT if (REPO_ROOT / "docs").is_dir() else TEMPLATE_ROOT

# Директории с документацией, которую проверяем.
DOC_ROOTS = ["docs"]

# Структуру .work проверяет docs_scripts/work_lint.py: там зоны, папки изменений и
# артефакты субагентов, к которым правила индексов и frontmatter неприменимы.
# Здесь у .work проверяется только целостность ссылок и разметка.
STRUCTURE_EXEMPT: list[str] = []

# Файлы в корне: проверяем ссылки, разметку и язык, но не frontmatter.
# Заготовки с суффиксом .template проверяются наравне с рабочими: разворачивать
# шаблон с битыми ссылками внутри нечестно.
ROOT_DOCS = [
    "README.md", "AGENTS.md", "CLAUDE.md", "SECURITY.md", "QUICKSTART.md",
]

REQUIRED_FRONTMATTER = {"description", "last_verified"}

# Индекс обязателен, если документов в папке больше этого числа или есть вложенные папки.
MAX_DESCRIPTION_LEN = 200

MERMAID_TYPES = {
    "flowchart", "graph", "sequenceDiagram", "classDiagram", "stateDiagram",
    "stateDiagram-v2", "erDiagram", "journey", "gantt", "pie", "mindmap",
    "timeline", "gitGraph", "quadrantChart", "C4Context", "C4Container",
    "C4Component", "C4Dynamic", "sankey-beta", "block-beta", "xychart-beta",
}

CHECKBOX_RE = re.compile(r"^\s*[-*]\s+\[[ xX]\]\s")

# Документация ведётся на русском. Считаются слова, а не буквы: имя собственное
# вроде Conventional Commits перевешивает короткую фразу по буквам, но остаётся
# двумя словами из восьми. Код и ссылки вырезаются: пути, команды и
# идентификаторы латинские по определению.
MIN_CYRILLIC_RATIO = 0.5
MIN_WORDS = 8
CODE_SPAN_RE = re.compile(r"`[^`]*`")
MD_LINK_RE = re.compile(r"\[[^\]\n]*\]\([^)]*\)")
CYRILLIC_WORD_RE = re.compile(r"[а-яёА-ЯЁ]{2,}")
LATIN_WORD_RE = re.compile(r"[a-zA-Z]{2,}")

@dataclass
class Issue:
    level: str  # error | warning
    path: Path
    line: int
    code: str
    message: str


class Linter(LinksMixin, IndexMixin):
    def __init__(
        self,
        template_mode: bool,
        max_age: int,
        fix: bool = False,
        changed_only: bool = False,
        root: Path | None = None,
        current_date: dt.date | None = None,
    ) -> None:
        self.template_mode = template_mode
        self.max_age = max_age
        self.fix = fix
        self.changed_only = changed_only
        self.root = root or ROOT
        self.current_date = current_date or dt.datetime.now(dt.UTC).date()
        self.repo_root = REPO_ROOT
        self.doc_roots = DOC_ROOTS
        self.issues: list[Issue] = []
        self.descriptions: dict[Path, str] = {}

    # -- инфраструктура --------------------------------------------------

    def error(self, path: Path, line: int, code: str, message: str) -> None:
        self.issues.append(Issue("error", path, line, code, message))

    def warn(self, path: Path, line: int, code: str, message: str) -> None:
        self.issues.append(Issue("warning", path, line, code, message))

    def collect_files(self) -> list[Path]:
        if self.changed_only:
            return self.collect_changed_files()

        files: list[Path] = []
        for name in ROOT_DOCS:
            p = self.root / name
            if p.exists():
                files.append(p)
        for root in DOC_ROOTS:
            base = self.root / root
            if base.exists():
                files.extend(sorted(base.rglob("*.md")))
        return files

    def collect_changed_files(self) -> list[Path]:
        try:
            out = subprocess.check_output(
                ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
                cwd=REPO_ROOT,
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.CalledProcessError):
            return []
        files: list[Path] = []
        template_prefix = Path("memory_bank/project_templates") if self.root == TEMPLATE_ROOT else Path()
        allowed_roots = ("docs",)
        allowed_root_docs = set(ROOT_DOCS)
        for raw in out.splitlines():
            rel = Path(raw)
            if template_prefix.parts:
                try:
                    rel = rel.relative_to(template_prefix)
                except ValueError:
                    continue
            if rel.suffix != ".md":
                continue
            if rel.as_posix() in allowed_root_docs or rel.parts[:1] and rel.parts[0] in allowed_roots:
                path = self.root / rel
                if path.exists():
                    files.append(path)
        return sorted(set(files))

    def needs_frontmatter(self, path: Path) -> bool:
        """Frontmatter несут документы, а не рабочие артефакты.

        Файл работы в .work/ живёт неделю и удаляется: описывать его для индекса
        незачем. Индексы этих папок - другое дело, они долгоживущие.
        """
        if path.parent == self.root:
            return False
        rel = path.relative_to(self.root)
        if rel.parts[0] in STRUCTURE_EXEMPT:
            return path.name == "index.md" and len(rel.parts) == 2
        return rel.parts[0] in ("docs", "specs") or path.name in ("index.md", "README.md")

    # -- проходы ---------------------------------------------------------

    def run(self) -> int:
        files = self.collect_files()

        # Первый проход: frontmatter и сбор описаний для сверки с индексами.
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.check_frontmatter(path, text)

        # Таблицы пересобираются до проверки ссылок: иначе после удаления
        # документа первый прогон ругается на ссылку в устаревшей таблице,
        # которую сам же и собирается починить, и требует второго запуска.
        if self.fix:
            self.sync_index_tables()

        # Второй проход: всё остальное, уже зная описания всех файлов.
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.check_links(path, text)
            self.check_backticked_documents(path, text)
            self.check_index_annotations(path, text)
            self.check_mermaid(path, text)
            self.check_state_leak(path, text)
            self.check_language(path, text)
            self.check_index_form(path, text)
            if not self.template_mode:
                self.check_placeholders(path, text)

        if not self.changed_only:
            self.check_indexes()
            if not self.fix:
                self.sync_index_tables()
        return 0

    def check_frontmatter(self, path: Path, text: str) -> None:
        if not self.needs_frontmatter(path):
            return

        m = FRONTMATTER_RE.match(text)
        if not m:
            self.error(path, 1, "FM001", "нет frontmatter с description и last_verified")
            return

        # Разбор настоящим парсером. Построчное чтение прощает двоеточие внутри
        # значения и фигурные скобки плейсхолдера, а любой инструмент, читающий
        # frontmatter всерьёз, на них падает.
        try:
            fields = yaml.safe_load(m.group(1)) or {}
        except yaml.YAMLError as exc:
            self.error(
                path, 2, "FM007",
                f"frontmatter не разбирается как YAML: {str(exc).splitlines()[0]}. "
                f"Значения со спецсимволами берутся в кавычки",
            )
            return
        if not isinstance(fields, dict):
            self.error(path, 2, "FM007", "frontmatter должен быть отображением")
            return

        extra = set(fields) - REQUIRED_FRONTMATTER
        missing = REQUIRED_FRONTMATTER - set(fields)
        if missing:
            self.error(path, 2, "FM003", f"нет обязательных полей: {', '.join(sorted(missing))}")
        if extra:
            self.error(
                path, 2, "FM004",
                f"лишние поля: {', '.join(sorted(extra))}. "
                f"Разрешены только description и last_verified",
            )

        description = str(fields.get("description", ""))
        if description:
            self.descriptions[path] = description
            if len(description) > MAX_DESCRIPTION_LEN:
                self.warn(
                    path, 2, "FM005",
                    f"description длиной {len(description)} символов, порог {MAX_DESCRIPTION_LEN}",
                )
            if not description.endswith("."):
                self.warn(path, 2, "FM006", "description без точки в конце")

        self.check_freshness(path, str(fields.get("last_verified", "")))

    def check_freshness(self, path: Path, value: str) -> None:
        if not value:
            return
        if PLACEHOLDER_RE.search(value):
            if not self.template_mode:
                self.error(path, 3, "FR001", "last_verified не заполнен")
            return
        try:
            verified = dt.date.fromisoformat(value.strip())
        except ValueError:
            self.error(path, 3, "FR002", f"last_verified не является датой ГГГГ-ММ-ДД: {value}")
            return
        age = (self.current_date - verified).days
        if age < 0:
            self.error(path, 3, "FR003", f"last_verified в будущем: {value}")
        elif age > self.max_age:
            self.warn(
                path, 3, "FR004",
                f"не проверялся {age} дней, порог {self.max_age}. Сверь с кодом и обнови дату",
            )

    def check_language(self, path: Path, text: str) -> None:
        """Документация ведётся на русском.

        Считается только связный текст: код, ссылки и разметка вырезаются, потому что
        пути, команды и идентификаторы латинские по определению. Строка, где после
        вырезания осталась почти одна латиница, почти наверняка забытый английский
        абзац или машинный перевод наполовину.
        """
        # Frontmatter пропускаем: там служебные поля, а не текст для читателя.
        m = FRONTMATTER_RE.match(text)
        skip_until = text[:m.end()].count("\n") if m else 0

        for line_no, line in iter_lines_outside_fences(text):
            if line_no <= skip_until:
                continue
            stripped = line.strip()
            if not stripped or stripped.startswith(("|", ">", "<!--")):
                continue
            # Ссылка целиком вырезается вместе с текстом: в нём обычно путь.
            prose = MD_LINK_RE.sub(" ", CODE_SPAN_RE.sub(" ", stripped))
            cyr = len(CYRILLIC_WORD_RE.findall(prose))
            lat = len(LATIN_WORD_RE.findall(prose))
            if cyr + lat < MIN_WORDS:
                continue
            if cyr / (cyr + lat) < MIN_CYRILLIC_RATIO:
                self.error(
                    path, line_no, "RU001",
                    "строка не на русском. Документация ведётся на русском, "
                    "латиница остаётся только в путях, командах и идентификаторах",
                )

    def check_mermaid(self, path: Path, text: str) -> None:
        for line_no, info, body in iter_fences(text):
            if info != "mermaid":
                continue
            content = [line for line in body if line.strip() and not line.strip().startswith("%%")]
            if not content:
                self.error(path, line_no, "MM001", "пустой блок mermaid")
                continue
            first = content[0].strip()
            kind = first.split()[0].rstrip(";") if first.split() else ""
            if kind not in MERMAID_TYPES:
                self.error(
                    path, line_no, "MM002",
                    f"неизвестный тип диаграммы: {kind!r}. Блок не отрендерится",
                )
            unbalanced = sum(line.count("[") - line.count("]") for line in content)
            if unbalanced:
                self.warn(path, line_no, "MM003", "несбалансированные скобки в блоке mermaid")

    def check_state_leak(self, path: Path, text: str) -> None:
        """Чек-листы прогресса не должны лежать в docs/."""
        try:
            rel = path.relative_to(self.root)
        except ValueError:
            return
        if rel.parts[0] != "docs":
            return
        for line_no, line in iter_lines_outside_fences(text):
            if CHECKBOX_RE.match(line):
                self.error(
                    path, line_no, "ST001",
                    "чек-лист в docs/. Состояние задач живёт в .work/, а не в документации",
                )
                return

    def check_placeholders(self, path: Path, text: str) -> None:
        for line_no, line in iter_lines_outside_fences(text):
            if PLACEHOLDER_RE.search(line):
                self.error(
                    path, line_no, "PH001",
                    "незаполненный плейсхолдер из шаблона",
                )
                return

    # -- вывод -----------------------------------------------------------

    def report(self) -> int:
        errors = [i for i in self.issues if i.level == "error"]
        warnings = [i for i in self.issues if i.level == "warning"]

        for issue in sorted(self.issues, key=lambda i: (str(i.path), i.line)):
            rel = issue.path.relative_to(self.root) if issue.path.is_relative_to(self.root) else issue.path
            mark = "ОШИБКА " if issue.level == "error" else "warning"
            print(f"{mark} {rel}:{issue.line} [{issue.code}] {issue.message}")

        print()
        print(f"Ошибок: {len(errors)}, предупреждений: {len(warnings)}")
        return 1 if errors else 0

    def report_github(self) -> int:
        errors = [i for i in self.issues if i.level == "error"]
        for issue in self.issues:
            rel = issue.path.relative_to(self.root) if issue.path.is_relative_to(self.root) else issue.path
            kind = "error" if issue.level == "error" else "warning"
            message = issue.message.replace("\n", "%0A")
            print(f"::{kind} file={rel},line={issue.line},title={issue.code}::{message}")
        return 1 if errors else 0


def main() -> int:
    # Консоль Windows по умолчанию не в UTF-8, а сообщения на русском.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", action="store_true",
                        help="режим шаблона: плейсхолдеры {{...}} допустимы")
    parser.add_argument("--init-template", action="store_true",
                        help=argparse.SUPPRESS)
    parser.add_argument("--max-age", type=int, default=180,
                        help="порог протухания last_verified в днях")
    parser.add_argument("--fix", action="store_true",
                        help="пересобрать таблицы содержимого в index.md")
    parser.add_argument("--changed-only", action="store_true",
                        help="проверить только staged Markdown-файлы для pre-commit")
    parser.add_argument("--format", choices=["text", "github"], default="text")
    args = parser.parse_args()

    linter = Linter(
        template_mode=(args.template and ROOT == TEMPLATE_ROOT) or args.init_template,
        max_age=args.max_age,
        fix=args.fix,
        changed_only=args.changed_only,
    )
    linter.run()
    if args.format == "github":
        return linter.report_github()
    return linter.report()


if __name__ == "__main__":
    sys.exit(main())
