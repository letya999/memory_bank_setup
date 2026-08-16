from __future__ import annotations

import re
import unittest
from pathlib import PurePosixPath, PureWindowsPath

from docs_scripts import bootstrap


class ProfilePathTests(unittest.TestCase):
    def test_size_profiles_use_relative_posix_paths(self) -> None:
        for profile in bootstrap.SIZES.glob("*.yaml"):
            with self.subTest(profile=profile.name):
                for item in bootstrap.load_profile(profile.stem):
                    for value in (item.path, item.template):
                        self.assertFalse(PurePosixPath(value).is_absolute())
                        self.assertFalse(PureWindowsPath(value).is_absolute())
                        self.assertNotIn("\\", value)
                        self.assertNotIn("..", PurePosixPath(value).parts)

    def test_minimal_router_links_stay_inside_profile(self) -> None:
        profile = bootstrap.load_profile("minimal")
        deployed = {item.path for item in profile}
        for item in profile:
            if item.path not in {"AGENTS.md", "README.md"}:
                continue
            text = (bootstrap.PROJECT_TEMPLATES / item.template).read_text(encoding="utf-8")
            for target in re.findall(r"\[[^]]+]\(([^)]+\.md)\)", text):
                with self.subTest(document=item.path, target=target):
                    self.assertIn(target, deployed)


if __name__ == "__main__":
    unittest.main()
