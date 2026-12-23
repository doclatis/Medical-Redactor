import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from ui_components import pick_folder_natively


class TestFolderDialog(unittest.TestCase):
    def pick(self, platform="darwin", returncode=0, stdout="", stderr="", error=None):
        result = SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)
        with patch.object(sys, "platform", platform), \
             patch.object(subprocess, "run", return_value=result, side_effect=error):
            return pick_folder_natively()

    def test_chosen_folder_is_returned(self):
        self.assertEqual(self.pick(stdout="/tmp/out/\n"), "/tmp/out/")

    def test_cancel_is_not_mistaken_for_a_missing_dialog(self):
        self.assertEqual(self.pick(returncode=1, stderr="execution error: Annullato dall'utente. (-128)"), "")
        self.assertEqual(self.pick(platform="linux", returncode=1), "")
        self.assertEqual(self.pick(error=subprocess.TimeoutExpired("osascript", 300)), "")

    def test_unavailable_dialog_returns_none(self):
        self.assertIsNone(self.pick(returncode=1, stderr="execution error: not allowed (-1743)"))
        self.assertIsNone(self.pick(platform="linux", error=FileNotFoundError()))


if __name__ == "__main__":
    unittest.main()
