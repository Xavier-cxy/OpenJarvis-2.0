# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Checks for the preference-memory CLI and private storage permissions."""
import os
from contextlib import closing
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openjarvis.jarvis_routing import personal

import memory

ROOT = Path(__file__).resolve().parents[1]


class MemoryCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TemporaryDirectory())
        self.db = Path(self.tmp) / "private" / "workspace.db"
        self.db.parent.mkdir(mode=0o700)
        self.env = dict(os.environ, JARVIS_PERSONAL_DB=str(self.db))

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "memory.py", *args], cwd=ROOT, env=self.env,
            capture_output=True, text=True, check=True, timeout=60,
        ).stdout

    def test_preferences_survive_a_separate_process(self):
        self.assertIn("brief", self.run_cli("style", "brief"))
        self.assertIn("french", self.run_cli("language", "french"))
        self.assertIn("style: brief", self.run_cli("style"))
        self.assertIn("language: french", self.run_cli("language"))
        summary = self.run_cli()
        self.assertIn("style: brief", summary)
        self.assertIn("language: french", summary)
        self.assertIn("French", summary)
        self.assertIn("style: auto", self.run_cli("style", "auto"))
        self.assertIn("language: auto", self.run_cli("language", "auto"))

    def test_storage_permissions_are_repaired(self):
        self.db.write_text("", encoding="utf-8")
        self.db.chmod(0o644)
        self.db.parent.chmod(0o755)
        with patch.dict(os.environ, {"JARVIS_PERSONAL_DB": str(self.db)}), closing(personal.connect()):
            pass
        self.assertEqual(self.db.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.db.parent.stat().st_mode & 0o777, 0o700)

    def test_unknown_command_is_rejected(self):
        with patch("builtins.print"):
            self.assertEqual(memory.main(["unknown"]), 2)

    def test_relative_db_path_does_not_chmod_cwd(self):
        with TemporaryDirectory() as directory:
            previous = os.getcwd()
            try:
                os.chdir(directory)
                Path(directory).chmod(0o755)
                with patch.dict(os.environ, {"JARVIS_PERSONAL_DB": "workspace.db"}), \
                        closing(personal.connect()):
                    pass
                self.assertEqual(Path(directory).stat().st_mode & 0o777, 0o755)
                self.assertEqual(Path("workspace.db").stat().st_mode & 0o777, 0o600)
            finally:
                Path(directory).chmod(0o700)
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
