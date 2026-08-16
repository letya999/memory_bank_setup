from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from docs_scripts.work_lint import BOARD_END, BOARD_START, WorkLinter


class WorkLintTests(unittest.TestCase):
    def test_empty_work_tree_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            work = root / ".work"
            work.mkdir()
            for zone in ("todo", "in-progress", "done"):
                (work / zone).mkdir()
            (work / "index.md").write_text(
                f"{BOARD_START}\n{BOARD_END}\n",
                encoding="utf-8",
            )

            WorkLinter(fix=True, root=root).run()
            linter = WorkLinter(fix=False, root=root)
            linter.run()

            self.assertEqual([], linter.issues)


if __name__ == "__main__":
    unittest.main()
