import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from llm_engine import LLMEngine, WINDOW_WORDS, _WORD_PATTERN, split_entity_lines, split_into_windows


class FakeModel:
    """Finds fixed names, but like GLiNER reads only the first 384 words."""

    def __init__(self, *names):
        self.names = names

    def predict_entities(self, text, labels, threshold):
        words = list(_WORD_PATTERN.finditer(text))[:384]
        visible = text[:words[-1].end()] if words else ""
        return [{"text": n} for n in self.names if n in visible]


def engine_with(*names):
    engine = LLMEngine.__new__(LLMEngine)
    engine.model = FakeModel(*names)
    engine.labels = ["Paziente"]
    return engine


class TestMissedNames(unittest.TestCase):
    def test_name_is_found_anywhere_on_a_long_page(self):
        engine = engine_with("Carlo Esposito")
        for words_before in range(0, 1200, 37):
            text = "parola " * words_before + "Carlo Esposito " + "parola " * 200
            self.assertEqual(engine.extract_pii(text), ["Carlo Esposito"], words_before)

    def test_windows_cover_every_word(self):
        words = [f"w{i}" for i in range(1000)]
        windows = split_into_windows(" ".join(words))
        self.assertEqual(set(" ".join(windows).split()), set(words))
        self.assertTrue(all(len(w.split()) <= WINDOW_WORDS for w in windows))

    def test_name_split_over_two_lines_is_kept(self):
        engine = engine_with("Mario\nRossi")
        self.assertEqual(sorted(engine.extract_pii("Paziente: Mario\nRossi\nReferto")), ["Mario", "Rossi"])

    def test_connecting_words_do_not_become_terms(self):
        self.assertEqual(split_entity_lines("Maria\ndi\nLorenzo"), ["Maria", "Lorenzo"])
        self.assertEqual(split_entity_lines("Mario Rossi"), ["Mario Rossi"])


if __name__ == "__main__":
    unittest.main()
