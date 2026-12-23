import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import llm_engine
from llm_engine import AIUnavailableError, LLMEngine
from redaction_logic import RedactionMemory, TextAnalyzer


class FakeModel:
    def __init__(self, broken=False):
        self.broken = broken

    def predict_entities(self, text, labels, threshold):
        if self.broken:
            raise RuntimeError("inference crashed")
        return [{"text": "Mario Rossi"}]


class FakeEngine(LLMEngine):
    """Each load takes the next item: a model, or None for a failed load."""

    def __init__(self, *loads):
        self.model = None
        self.labels = ["Paziente"]
        self.load_error = None
        self.degraded = False
        self.loads = list(loads)

    def initialize_engine(self):
        self.model = self.loads.pop(0)
        if self.model is None:
            self.load_error = "ImportError: broken install"


class TestAIFailure(unittest.TestCase):
    def setUp(self):
        settings = patch.dict(llm_engine.SETTINGS, {"manual_mode": False})
        settings.start()
        self.addCleanup(settings.stop)

    def analyze(self, engine):
        return TextAnalyzer(RedactionMemory(ephemeral=True), engine).analyze_text("Paziente: Mario Rossi")

    def test_failed_load_is_retried(self):
        self.assertIn("Mario Rossi", self.analyze(FakeEngine(None, FakeModel())))

    def test_crash_during_detection_reloads_the_model(self):
        self.assertIn("Mario Rossi", self.analyze(FakeEngine(FakeModel(broken=True), FakeModel())))

    def test_permanent_load_failure_raises_with_the_reason(self):
        with self.assertRaisesRegex(AIUnavailableError, "broken install"):
            self.analyze(FakeEngine(None, None))

    def test_permanent_crash_raises_with_the_reason(self):
        with self.assertRaisesRegex(AIUnavailableError, "inference crashed"):
            self.analyze(FakeEngine(FakeModel(broken=True), FakeModel(broken=True)))

    def test_manual_mode_chosen_by_operator_still_works(self):
        with patch.dict(llm_engine.SETTINGS, {"manual_mode": True}):
            self.assertEqual(self.analyze(FakeEngine()), [])


if __name__ == "__main__":
    unittest.main()
