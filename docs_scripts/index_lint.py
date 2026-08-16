from __future__ import annotations

from pathlib import Path

import yaml

from docs_scripts.markdown_utils import FRONTMATTER_RE


TABLE_START = "<!-- СОДЕРЖИМОЕ: генерируется через just docs-fix, руками не править -->"
TABLE_END = "<!-- КОНЕЦ СОДЕРЖИМОГО -->"
INDEX_THRESHOLD = 4


def read_frontmatter(path: Path) -> dict:
    match = FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
    if not match:
        return {}
    try:
        fields = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        return {}
    return fields if isinstance(fields, dict) else {}


class IndexMixin:
    def index_rows(self, index: Path) -> list[str]:
        children: list[tuple[str, Path]] = []
        for subdir in sorted(path for path in index.parent.iterdir() if path.is_dir()):
            child_index = subdir / "index.md"
            if child_index.exists():
                children.append((f"{subdir.name}/", child_index))
        children.extend(
            (document.name, document)
            for document in sorted(index.parent.glob("*.md"))
            if document.name != "index.md"
        )
        rows = []
        for label, target in children:
            metadata = read_frontmatter(target)
            relative = target.relative_to(index.parent).as_posix()
            rows.append(
                f"| [{label}]({relative}) | {metadata.get('description', '')} | "
                f"{metadata.get('last_verified', '')} |"
            )
        return rows

    def render_table(self, index: Path) -> str:
        rows = self.index_rows(index) or ["| - | пока пусто | - |"]
        return "\n".join(
            [
                TABLE_START,
                "",
                "| Документ | О чём | Сверено |",
                "| -------- | ----- | ------- |",
                *rows,
                "",
                TABLE_END,
            ]
        )

    def sync_index_tables(self) -> None:
        for root_name in self.doc_roots:
            base = self.root / root_name
            if not base.exists():
                continue
            for index in [base / "index.md", *base.rglob("index.md")]:
                if not index.exists():
                    continue
                text = index.read_text(encoding="utf-8")
                start, end = text.find(TABLE_START), text.find(TABLE_END)
                if start == -1 or end < start:
                    self.error(index, 1, "IX004", "в индексе нет маркеров таблицы содержимого")
                    continue
                end += len(TABLE_END)
                fresh = self.render_table(index)
                if text[start:end].strip() == fresh.strip():
                    continue
                if self.fix:
                    index.write_text(text[:start] + fresh + text[end:], encoding="utf-8", newline="\n")
                else:
                    self.error(
                        index,
                        1,
                        "IX005",
                        "таблица содержимого разошлась с папкой. Запусти just docs-fix",
                    )

    def check_index_form(self, path: Path, text: str) -> None:
        if path.name != "index.md":
            return
        match = FRONTMATTER_RE.match(text)
        body = text[match.end() :] if match else text
        start = body.find(TABLE_START)
        if start == -1:
            return
        extra = [
            line
            for line in body[:start].split("\n")
            if line.strip() and not line.lstrip().startswith("#")
        ]
        if extra:
            self.error(
                path,
                1,
                "IX006",
                f"в индексе есть текст помимо заголовка и таблицы: {extra[0][:60]}. "
                "Правила зоны живут в docs/documentation, а не здесь",
            )

    def check_indexes(self) -> None:
        for root_name in self.doc_roots:
            base = self.root / root_name
            if not base.exists():
                continue
            directories = [base, *(path for path in base.rglob("*") if path.is_dir())]
            for directory in directories:
                documents = [path for path in directory.glob("*.md") if path.name != "index.md"]
                subdirs = [path for path in directory.iterdir() if path.is_dir()]
                if (directory / "index.md").exists():
                    continue
                if len(documents) > INDEX_THRESHOLD or subdirs:
                    reason = (
                        f"{len(documents)} документов"
                        if len(documents) > INDEX_THRESHOLD
                        else f"{len(subdirs)} вложенных папок"
                    )
                    self.error(directory / "index.md", 1, "IX001", f"нет index.md, хотя в папке {reason}")
