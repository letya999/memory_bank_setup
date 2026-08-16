from __future__ import annotations

import re
from pathlib import Path

from docs_scripts.markdown_utils import (
    PLACEHOLDER_RE,
    annotations_agree,
    iter_lines_outside_fences,
    iter_list_items,
    slugify,
)


LINK_RE = re.compile(r'\[([^\]\n]+)\]\(([^)\s]+?)(?:\s+"[^"]*")?\)')
BACKTICKED_DOCUMENT_RE = re.compile(r"`([A-Za-z0-9_./-]+\.md)`")


class LinksMixin:
    def check_links(self, path: Path, text: str) -> None:
        for line_no, line in iter_lines_outside_fences(text):
            for match in LINK_RE.finditer(line):
                target = match.group(2)
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                if PLACEHOLDER_RE.search(target) or "*" in target:
                    continue
                target, _, anchor = target.partition("#")
                if not target:
                    continue
                resolved = self.resolve_link(path, target)
                if not resolved.exists():
                    self.error(path, line_no, "LN001", f"ссылка ведёт в никуда: {match.group(2)}")
                elif anchor and resolved.suffix == ".md":
                    self.check_anchor(path, line_no, resolved, anchor, match.group(2))

    def check_backticked_documents(self, path: Path, text: str) -> None:
        """Проверить только явные относительные пути, а не случайные имена файлов."""
        for line_no, line in iter_lines_outside_fences(text):
            for match in BACKTICKED_DOCUMENT_RE.finditer(line):
                reference = match.group(1)
                if "/" not in reference or PLACEHOLDER_RE.search(reference) or "*" in reference:
                    continue
                top_level = reference.split("/", 1)[0]
                if top_level in {"docs", "specs", ".work", "docs_scripts"}:
                    target = self.root / reference
                    if not target.exists():
                        deployed_target = self.repo_root / reference
                        target = deployed_target if deployed_target.exists() else target
                else:
                    target = path.parent / reference
                if not target.exists():
                    self.error(
                        path,
                        line_no,
                        "LN003",
                        f"документ в обратных кавычках не существует: {reference}",
                    )

    def check_index_annotations(self, path: Path, text: str) -> None:
        for line_no, item in iter_list_items(text):
            match = LINK_RE.search(item)
            if not match:
                continue
            target = match.group(2).split("#")[0]
            if target.startswith(("http://", "https://", "mailto:")) or not target:
                continue
            if PLACEHOLDER_RE.search(target) or "*" in target:
                continue
            resolved = self.resolve_link(path, target)
            if resolved.exists() and resolved.suffix == ".md":
                self.check_annotation(path, line_no, item, match, resolved)

    def resolve_link(self, path: Path, target: str) -> Path:
        resolved = (path.parent / target).resolve()
        if resolved.exists() or not resolved.is_relative_to(self.root):
            return resolved
        repo_target = self.repo_root / resolved.relative_to(self.root)
        return repo_target if repo_target.exists() else resolved

    def check_anchor(self, path: Path, line_no: int, target: Path, anchor: str, raw: str) -> None:
        text = target.read_text(encoding="utf-8")
        slugs = {slugify(match.group(1)) for match in re.finditer(r"^#{1,6}\s+(.+)$", text, re.M)}
        if anchor.lower() not in slugs:
            self.warn(path, line_no, "LN002", f"якорь не найден в целевом файле: {raw}")

    def check_annotation(
        self, path: Path, line_no: int, item: str, match: re.Match[str], target: Path
    ) -> None:
        tail = item[match.end() :]
        if not tail.startswith(":"):
            self.error(
                path,
                line_no,
                "AN001",
                f"ссылка в индексе без аннотации: {match.group(2)}. "
                "Формат: `[путь](относительный): описание. Читать когда ...`",
            )
            return
        annotation = tail[1:].strip()
        if len(annotation) < 10:
            self.error(path, line_no, "AN002", f"аннотация слишком короткая: {annotation!r}")
            return
        expected = self.descriptions.get(target)
        if expected and not annotations_agree(annotation, expected):
            self.warn(
                path,
                line_no,
                "AN003",
                "аннотация разошлась с description целевого файла.\n"
                f"    в индексе: {annotation[:80]}\n"
                f"    в файле:   {expected[:80]}",
            )
