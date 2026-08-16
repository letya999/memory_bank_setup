from __future__ import annotations

import unittest

from docs_scripts.branch_flow import valid_source


class BranchFlowTests(unittest.TestCase):
    def test_main_accepts_dev(self) -> None:
        self.assertTrue(valid_source("main", "dev"))

    def test_main_rejects_feature(self) -> None:
        self.assertFalse(valid_source("main", "feature/example"))

    def test_other_targets_accept_feature(self) -> None:
        self.assertTrue(valid_source("dev", "feature/example"))


if __name__ == "__main__":
    unittest.main()
