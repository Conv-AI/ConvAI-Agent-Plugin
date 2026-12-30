import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from scripts import build


class SkillTargetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.packages = {name: self.root / "packages" / name for name in ("openai", "claude")}
        for skill in ("author", "engine-setup"):
            path = self.root / "shared" / "skills" / skill / "references"
            path.mkdir(parents=True)
            (path.parent / "SKILL.md").write_text(skill)
            (path / "guide.md").write_text(skill)
        self.targets = self.root / "shared" / "skill-targets.json"
        self.set_targets({})
        patcher = mock.patch.multiple(
            build,
            ROOT=self.root,
            SHARED=self.root / "shared" / "skills",
            TARGETS=self.targets,
            PACKAGES=self.packages,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def set_targets(self, targets):
        self.targets.write_text(json.dumps(targets))

    def run_build(self, *args):
        self.stderr = StringIO()
        with (
            mock.patch("sys.argv", ["build.py", *args]),
            redirect_stdout(StringIO()),
            redirect_stderr(self.stderr),
        ):
            return build.main()

    def shipped(self, platform):
        return {path.name for path in (self.packages[platform] / "skills").iterdir()}

    def test_skills_ship_everywhere_by_default(self):
        self.assertEqual(self.run_build(), 0)
        for platform in self.packages:
            self.assertEqual(self.shipped(platform), {"author", "engine-setup"})
        self.assertEqual(self.run_build("--check"), 0)

    def test_limited_skill_ships_only_to_its_platforms(self):
        self.run_build()
        self.set_targets({"engine-setup": ["openai"]})
        self.assertEqual(self.run_build("--check"), 1)
        self.assertIn("claude", self.stderr.getvalue())

        self.assertEqual(self.run_build(), 0)
        self.assertEqual(self.shipped("openai"), {"author", "engine-setup"})
        self.assertEqual(self.shipped("claude"), {"author"})
        self.assertEqual(self.run_build("--check"), 0)

    def test_check_reports_edited_missing_and_extra_files(self):
        skills = self.packages["claude"] / "skills"
        changes = {
            "edited": lambda: (skills / "author" / "references" / "guide.md").write_text("edited"),
            "missing": lambda: (skills / "author" / "SKILL.md").unlink(),
            "extra": lambda: (skills / "extra").mkdir(),
        }
        for name, change in changes.items():
            with self.subTest(change=name):
                self.run_build()
                change()
                self.assertEqual(self.run_build("--check"), 1)

    def test_invalid_targets_leave_packages_unchanged(self):
        self.run_build()
        for targets in ({"missing": ["openai"]}, {"author": ["other"]}, {"author": []}, {"author": "openai"}):
            with self.subTest(targets=targets):
                self.set_targets(targets)
                self.assertEqual(self.run_build(), 1)
                self.assertIn("skill-targets.json", self.stderr.getvalue())
                self.assertEqual(self.shipped("openai"), {"author", "engine-setup"})


if __name__ == "__main__":
    unittest.main()
