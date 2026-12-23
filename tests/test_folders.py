import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import config
import utils


class TestFolders(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.chosen = Path(self._tmp.name)

    def test_output_goes_to_chosen_folder(self):
        self.assertEqual(config.get_output_dir({"custom_output_path": str(self.chosen)}), self.chosen)
        self.assertEqual(config.get_output_dir({}), config.OUTPUT_DIR)

    def test_chosen_output_is_forgotten_when_the_app_restarts(self):
        settings_file = self.chosen / "settings.json"
        with patch.object(config, "SETTINGS_FILE", settings_file):
            config.save_settings({"custom_output_path": "/some/folder", "ai_threshold": 0.3})
            self.assertNotIn("custom_output_path", json.loads(settings_file.read_text()))
            # A path left behind by an older version is ignored too
            settings_file.write_text(json.dumps({"custom_output_path": "/some/folder", "ai_threshold": 0.3}))
            loaded = config.load_settings()
        self.assertEqual(loaded["custom_output_path"], "")
        self.assertEqual(loaded["ai_threshold"], 0.3)

    def test_wipe_never_deletes_the_operators_own_files(self):
        own_file = self.chosen / "my_research" / "notes.txt"
        own_file.parent.mkdir()
        own_file.write_text("keep")
        staging = config.resolve_staging_dir({"custom_staging_path": str(self.chosen)})
        staged_file = staging / "ABCD1234" / "record.pdf"
        staged_file.parent.mkdir(parents=True)
        staged_file.write_text("temporary")

        with patch.object(config, "STAGING_DIR", staging), \
             patch.object(utils, "BASE_DIR", self.chosen):
            utils.cleanup_session_traces()

        self.assertTrue(own_file.exists())
        self.assertFalse(staged_file.exists())

    def test_output_inside_staging_is_detected(self):
        with patch.object(config, "STAGING_DIR", self.chosen / "staging"):
            self.assertTrue(config.is_inside_staging(self.chosen / "staging" / "out"))
            self.assertFalse(config.is_inside_staging(self.chosen))


if __name__ == "__main__":
    unittest.main()
