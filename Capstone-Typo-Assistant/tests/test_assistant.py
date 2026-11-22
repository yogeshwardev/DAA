"""Deterministic test of the typing state machine.

No real keyboard/mouse hooks and no focus stealing: Win32 send/caret calls are
mocked and a simulated text buffer records what the app would have injected, so
we can assert the exact text a real editor would end up showing.
"""
import queue
import tempfile
import unittest
from unittest import mock

from pynput import keyboard

from typo_assistant import win32
from typo_assistant.assistant import Assistant
from typo_assistant.engine import Engine
from typo_assistant.settings import Settings

_ENGINE = None


def get_engine():
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = Engine(tempfile.mkdtemp())
        _ENGINE.load()
    return _ENGINE


class Editor:
    """Minimal text field: user keystrokes and the app's injections both land here."""

    def __init__(self):
        self.text = ""

    def backspaces(self, n):
        if n:
            self.text = self.text[:-n]

    def insert(self, s):
        self.text += s


class Harness:
    def __init__(self, **settings):
        self.ed = Editor()
        self.ui = queue.Queue()
        self.shown = []
        s = Settings()
        for k, v in settings.items():
            setattr(s, k, v)
        eng = get_engine()
        eng.user_words.clear()         # isolate learned state between cases
        eng.user_bigrams.clear()
        eng.ignored.clear()
        self.a = Assistant(eng, s, self.ui)
        self.a.fg = 1          # pretend a window is focused; skip fg bookkeeping
        self._patches = [
            mock.patch.object(win32, "foreground_window", return_value=1),
            mock.patch.object(win32, "process_name", return_value="notepad.exe"),
            mock.patch.object(win32, "send_backspaces", self.ed.backspaces),
            mock.patch.object(win32, "send_text", self.ed.insert),
            mock.patch.object(win32, "release_modifiers", lambda: None),
            mock.patch.object(win32, "caret_rect", return_value=(0, 0, 1, 10)),
            mock.patch.object(win32, "cursor_pos", return_value=(0, 0)),
        ]
        for p in self._patches:
            p.start()

    def close(self):
        for p in self._patches:
            p.stop()

    # -- simulate the user pressing keys; the editor echoes printable chars --
    def type(self, s):
        for ch in s:
            if ch == " ":
                self.ed.insert(" ")
                self.a._handle(("key", keyboard.Key.space, False))
            elif ch == "\n":
                self.a._handle(("key", keyboard.Key.enter, False))
            else:
                self.ed.insert(ch)
                self.a._handle(("char", ch, False))
        return self

    def backspace(self):
        # A real Backspace keypress always deletes one char first (the app never
        # suppresses Backspace); on the undo path the app then rewrites the word.
        self.ed.backspaces(1)
        self.a._handle(("key", keyboard.Key.backspace, False))
        return self

    def accept(self, i):
        self.a._handle(("accept", i))
        return self

    def suggestions(self):
        items = []
        while not self.ui.empty():
            m = self.ui.get()
            items = [] if m[0] == "hide" else list(m[2])
        return items


class AssistantTest(unittest.TestCase):
    def run_case(self, fn, **settings):
        h = Harness(**settings)
        try:
            return fn(h)
        finally:
            h.close()

    def test_autocorrect_on_space(self):
        def case(h):
            h.type("teh quick brwon fox ")
            self.assertEqual(h.ed.text, "the quick brown fox ")
        self.run_case(case)

    def test_leaves_correct_words_and_names(self):
        def case(h):
            h.type("The algorithm is correct ")
            self.assertEqual(h.ed.text, "The algorithm is correct ")
        self.run_case(case)

    def test_contraction_and_i(self):
        def case(h):
            h.type("i dont think its weird ")
            self.assertEqual(h.ed.text, "I don't think its weird ")
        self.run_case(case)

    def test_undo_autocorrect(self):
        def case(h):
            h.type("helo ")
            self.assertEqual(h.ed.text, "help ")   # corrected
            h.backspace()
            self.assertEqual(h.ed.text, "helo")     # reverted, trailing space gone
            self.assertTrue(h.a.engine.is_known("helo"))
        self.run_case(case)

    def test_accept_completion(self):
        def case(h):
            h.type("the algo")
            items = h.suggestions()
            self.assertIn("algorithm", items)
            h.accept(items.index("algorithm"))
            self.assertEqual(h.ed.text, "the algorithm ")
        self.run_case(case)

    def test_accept_spelling(self):
        def case(h):
            h.type("accomodat")
            items = h.suggestions()
            self.assertEqual(items[0], "accommodate")
            h.accept(0)
            self.assertEqual(h.ed.text, "accommodate ")
        self.run_case(case)

    def test_prediction_after_space(self):
        def case(h):
            h.type("thank ")
            self.assertIn("you", h.suggestions())
        self.run_case(case, autocorrect=False)

    def test_disabled_does_nothing(self):
        def case(h):
            h.type("teh brwon ")
            self.assertEqual(h.ed.text, "teh brwon ")
        self.run_case(case, enabled=False)

    def test_autocorrect_off(self):
        def case(h):
            h.type("teh ")
            self.assertEqual(h.ed.text, "teh ")
        self.run_case(case, autocorrect=False)

    def test_sentence_resets_context(self):
        def case(h):
            h.type("hello world. ")
            self.assertEqual(h.a.prev, [])
        self.run_case(case)

    def test_code_identifier_untouched(self):
        def case(h):
            h.type("getElementById ")
            self.assertEqual(h.ed.text, "getElementById ")
        self.run_case(case)


if __name__ == "__main__":
    unittest.main()
