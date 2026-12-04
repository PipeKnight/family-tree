"""Run the browser-free relationship UI regressions from the existing CI suite."""
from pathlib import Path
import shutil
import subprocess
import unittest


class RelationshipDisplayRunner(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_relationship_display_contract(self):
        suite = Path(__file__).with_name("test_relationship_display.js")
        completed = subprocess.run(
            ["node", "--test", str(suite)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
