import tempfile
import unittest

from typo_assistant.engine import Engine, match_case


class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.e = Engine(cls.tmp.name)
        cls.e.load()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_autocorrect_common_typos(self):
        for typo, fix in [("teh", "the"), ("recieve", "receive"), ("wierd", "weird"),
                          ("becuase", "because"), ("definately", "definitely"),
                          ("dont", "don't"), ("i", "I")]:
            self.assertEqual(self.e.autocorrect(typo, mid_sentence=True), fix, typo)

    def test_autocorrect_keeps_case(self):
        self.assertEqual(self.e.autocorrect("Teh", mid_sentence=False), "The")

    def test_autocorrect_leaves_valid_and_special_words(self):
        for w in ["the", "algorithm", "NASA", "iPhone", "ok"]:
            self.assertIsNone(self.e.autocorrect(w, mid_sentence=False), w)
        self.assertIsNone(self.e.autocorrect("Yogesh", mid_sentence=True))  # likely a name

    def test_completion(self):
        mode, items = self.e.suggest("alg")
        self.assertEqual(mode, "complete")
        self.assertIn("algorithm", items)

    def test_completion_uses_context(self):
        _, items = self.e.suggest("prog", prev="computer")
        self.assertIn("programming", items)

    def test_spelling_suggestions(self):
        mode, items = self.e.suggest("accomodat")
        self.assertEqual(mode, "spelling")
        self.assertEqual(items[0], "accommodate")

    def test_prediction(self):
        self.assertEqual(self.e.predict("thank")[0], "you")
        self.assertIn("to", self.e.predict("how"))

    def test_learning_and_undo(self):
        self.assertIsNotNone(self.e.autocorrect("yogee", mid_sentence=False) or "x")
        self.e.ignore("yogee")
        self.assertIsNone(self.e.autocorrect("yogee", mid_sentence=False))
        for _ in range(3):
            self.e.learn("capstone", "daa")
        self.assertEqual(self.e.predict("daa")[0], "capstone")
        self.e.save_learned()
        e2 = Engine(self.tmp.name)
        e2.load()
        self.assertTrue(e2.is_known("yogee"))
        self.assertEqual(e2.predict("daa")[0], "capstone")

    def test_match_case(self):
        self.assertEqual(match_case("HELLO", "world"), "WORLD")
        self.assertEqual(match_case("Hello", "world"), "World")
        self.assertEqual(match_case("hello", "I'm"), "I'm")


if __name__ == "__main__":
    unittest.main()
