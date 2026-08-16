from __future__ import annotations

import re


FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.S)
FENCE_RE = re.compile(r"^([ \t]*)(`{3,}|~{3,})[ \t]*([^\s`]*)[ \t]*$")
PLACEHOLDER_RE = re.compile(r"\{\{[^}]*\}\}")


def iter_fences(text: str):
    """Отдаёт (номер строки, язык, строки тела) для каждого блока кода."""
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        match = FENCE_RE.match(lines[i])
        if match:
            fence = match.group(2)
            info = match.group(3)
            start = i + 1
            body: list[str] = []
            i += 1
            while i < len(lines):
                closing = FENCE_RE.match(lines[i])
                if (
                    closing
                    and closing.group(2)[0] == fence[0]
                    and len(closing.group(2)) >= len(fence)
                    and not closing.group(3)
                ):
                    break
                body.append(lines[i])
                i += 1
            yield start, info, body
        i += 1


def iter_lines_outside_fences(text: str):
    """Отдаёт (номер строки, строка) только вне блоков кода."""
    inside = None
    for line_no, line in enumerate(text.split("\n"), start=1):
        match = FENCE_RE.match(line)
        if match:
            marker = match.group(2)
            if inside is None:
                inside = marker
            elif marker[0] == inside[0] and len(marker) >= len(inside) and not match.group(3):
                inside = None
            continue
        if inside is None:
            yield line_no, line


def iter_list_items(text: str):
    """Отдаёт номер и полный текст каждого пункта списка."""
    item_start = re.compile(r"^\s*[-*+]\s+")
    lines = list(iter_lines_outside_fences(text))
    i = 0
    while i < len(lines):
        line_no, line = lines[i]
        if not item_start.match(line):
            i += 1
            continue
        parts = [line]
        j = i + 1
        while j < len(lines):
            next_no, next_line = lines[j]
            if next_no != lines[j - 1][0] + 1:
                break
            if (
                not next_line.strip()
                or item_start.match(next_line)
                or not next_line.startswith((" ", "\t"))
            ):
                break
            parts.append(next_line.strip())
            j += 1
        yield line_no, " ".join(parts)
        i = j


def slugify(heading: str) -> str:
    text = re.sub(r"[`*_]", "", heading).strip().lower()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    return re.sub(r"[\s]+", "-", text)


def annotations_agree(annotation: str, description: str) -> bool:
    def words(text: str) -> set[str]:
        return {word for word in re.findall(r"\w+", text.lower()) if len(word) > 3}

    actual, expected = words(annotation), words(description)
    return not expected or len(actual & expected) / len(expected) >= 0.4
