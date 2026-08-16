from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

from docs_scripts.docs_lint import Linter, TABLE_END, TABLE_START


DOCUMENT = """---
description: "Проверка."
last_verified: "2026-08-03"
---

# Проверка

{body}
"""


class FreshnessTests(unittest.TestCase):
    def test_future_utc_date_fails(self) -> None:
        linter = Linter(template_mode=False, max_age=90, current_date=date(2026, 8, 12))

        linter.check_freshness(Path("document.md"), "2026-08-13")

        self.assertEqual([issue.code for issue in linter.issues], ["FR003"])


class BacktickedDocumentTests(unittest.TestCase):
    def issues(self, body: str, *, existing: tuple[str, ...] = ()) -> list[str]:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in existing:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("# Есть\n", encoding="utf-8")
            document = root / "docs" / "adr" / "ADR-0001-test.md"
            document.parent.mkdir(parents=True, exist_ok=True)
            document.write_text(DOCUMENT.format(body=body), encoding="utf-8")

            linter = Linter(template_mode=False, max_age=10_000, root=root)
            linter.check_backticked_documents(document, document.read_text(encoding="utf-8"))
            return [issue.code for issue in linter.issues]

    def test_missing_markdown_document_fails(self) -> None:
        self.assertEqual(self.issues("См. `docs/contracts/absent.md`."), ["LN003"])

    def test_existing_markdown_document_passes(self) -> None:
        self.assertEqual(
            self.issues("См. `../contracts/http.md`.", existing=("docs/contracts/http.md",)),
            [],
        )

    def test_bare_markdown_name_is_not_treated_as_path(self) -> None:
        self.assertEqual(self.issues("Шаблон называется `example.md`."), [])

    def test_non_markdown_artifact_is_ignored(self) -> None:
        self.assertEqual(self.issues("Артефакт называется `bundle.json`."), [])


class DocsLintRunTests(unittest.TestCase):
    def test_full_run_uses_injected_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            docs = root / "docs"
            docs.mkdir()
            (docs / "index.md").write_text(
                DOCUMENT.format(
                    body=f"{TABLE_START}\n{TABLE_END}"
                ),
                encoding="utf-8",
            )
            (docs / "page.md").write_text(
                DOCUMENT.format(body="Русский текст достаточно длинный для проверки языка."),
                encoding="utf-8",
            )

            fixer = Linter(template_mode=False, max_age=10_000, fix=True, root=root)
            fixer.run()

            linter = Linter(template_mode=False, max_age=10_000, root=root)
            linter.run()

            self.assertEqual([], linter.issues)


if __name__ == "__main__":
    unittest.main()
