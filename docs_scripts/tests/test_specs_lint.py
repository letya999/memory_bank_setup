from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from docs_scripts.specs_lint import SpecsLinter

START = "<!-- СОДЕРЖИМОЕ: генерируется через just docs-fix, руками не править -->"
END = "<!-- КОНЕЦ СОДЕРЖИМОГО -->"


GOOD_SPEC = """---
description: "Проверка."
last_verified: "2026-08-03"
---

# Проверка

## Задача

Наблюдаемый результат.

## Требования

- R1. Первый результат.
- R2. Второй результат.

## Чего не делаем

- Не делаем лишнее.

## Критерии приёмки

| Условие | Требование | Чем проверяется |
| ------- | ---------- | --------------- |
| Первое истинно | R1 | Тест |
| Второе истинно | R2 | Тест |
"""


class SpecsLintTests(unittest.TestCase):
    def make_linter(self, text: str) -> SpecsLinter:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        root = Path(holder.name)
        specs = root / "specs"
        active = specs / "active"
        archive = specs / "archive"
        active.mkdir(parents=True)
        archive.mkdir()
        (specs / "spec-template.md").write_text(GOOD_SPEC, encoding="utf-8")
        empty_index = f"{START}\n{END}\n"
        (specs / "index.md").write_text(empty_index, encoding="utf-8")
        (active / "index.md").write_text(empty_index, encoding="utf-8")
        (archive / "index.md").write_text(empty_index, encoding="utf-8")
        (active / "example.md").write_text(text, encoding="utf-8")

        SpecsLinter(fix=True, root=root).run()

        return SpecsLinter(fix=False, root=root)

    def test_each_requirement_needs_acceptance(self) -> None:
        broken = GOOD_SPEC.replace("| Второе истинно | R2 | Тест |\n", "")
        linter = self.make_linter(broken)

        linter.run()

        self.assertIn("SP13", {issue.code for issue in linter.issues})

    def test_complete_spec_tree_passes(self) -> None:
        linter = self.make_linter(GOOD_SPEC)

        linter.run()

        self.assertEqual([], linter.issues)


if __name__ == "__main__":
    unittest.main()
