"""Global keyboard tracking + the typing state machine.

The low-level hook callback only records events into a queue (Windows drops
hooks that take longer than a few hundred ms). A worker thread consumes the
queue, keeps track of the word being typed, asks the engine for suggestions,
and injects corrections with SendInput.
"""
from __future__ import annotations

import logging
import os
import queue
import threading
import time

from pynput import keyboard, mouse

from . import win32
from .engine import WORD_RE, Engine

log = logging.getLogger(__name__)

WORD_END = set(" .,!?;:)]}\"")
SENTENCE_END = set(".!?")
RESET_KEYS = {
    keyboard.Key.tab, keyboard.Key.up, keyboard.Key.down, keyboard.Key.left,
    keyboard.Key.right, keyboard.Key.home, keyboard.Key.end, keyboard.Key.page_up,
    keyboard.Key.page_down, keyboard.Key.delete, keyboard.Key.insert,
}
WM_KEYDOWN, WM_SYSKEYDOWN = 0x100, 0x104
VK_1, VK_3, VK_ESCAPE = 0x31, 0x33, 0x1B


def _mods() -> tuple[bool, bool, bool]:
    return (win32.key_down(win32.VK_CONTROL), win32.key_down(win32.VK_MENU),
            win32.key_down(win32.VK_LWIN) or win32.key_down(win32.VK_RWIN))


class Assistant:
    def __init__(self, engine: Engine, settings, ui_queue: queue.Queue):
        self.engine = engine
        self.settings = settings
        self.ui = ui_queue
        self.events: queue.Queue = queue.Queue()
        self.popup_visible = False
        self.popup_rect = (0, 0, 0, 0)       # set by the UI thread
        self._suppressed_vks: set[int] = set()
        # typing state (worker thread only)
        self.word = ""
        self.prev: list[str] = []
        self.items: list[str] = []
        self.mode = ""
        self.last_fix: tuple[str, str] | None = None
        self.fg = 0
        self.excluded = False
        self.own_pid = os.getpid()
        self.kb = self.ms = None

    # -------------------------------------------------------------- lifecycle
    def start(self):
        threading.Thread(target=self._worker, name="typing-worker", daemon=True).start()
        self.kb = keyboard.Listener(on_press=self._on_press,
                                    win32_event_filter=self._kb_filter)
        self.ms = mouse.Listener(on_click=self._on_click)
        self.kb.start()
        self.ms.start()

    def stop(self):
        for l in (self.kb, self.ms):
            if l:
                l.stop()
        self.events.put(None)

    # ----------------------------------------------------- hook thread (fast!)
    def _kb_filter(self, msg, data):
        if data.dwExtraInfo == win32.INJECT_TAG:
            return False                      # our own SendInput, don't track it
        vk = data.vkCode
        down = msg in (WM_KEYDOWN, WM_SYSKEYDOWN)
        if not down and vk in self._suppressed_vks:
            self._suppressed_vks.discard(vk)
            self.kb.suppress_event()
        if (down and self.popup_visible and VK_1 <= vk <= VK_3
                and win32.key_down(win32.VK_CONTROL) and not win32.key_down(win32.VK_MENU)):
            self.events.put(("accept", vk - VK_1))
            self._suppressed_vks.add(vk)
            self.kb.suppress_event()          # raises; keeps Ctrl+1 from the app
        if down and vk == VK_ESCAPE and self.popup_visible:
            self.events.put(("dismiss",))
            return False
        return True

    def _on_press(self, key):
        ctrl, alt, win = _mods()
        char = getattr(key, "char", None)
        if char is not None:
            altgr = ctrl and alt                  # AltGr layouts produce real chars
            self.events.put(("char", char, (ctrl or alt or win) and not altgr))
        else:
            self.events.put(("key", key, ctrl or alt or win))

    def _on_click(self, x, y, button, pressed):
        if not pressed:
            return
        l, t, r, b = self.popup_rect
        if self.popup_visible and l <= x < r and t <= y < b:
            return                                # click on our popup itself
        self.events.put(("reset",))

    # ------------------------------------------------------------ worker side
    def _worker(self):
        while True:
            ev = self.events.get()
            if ev is None:
                return
            try:
                self._handle(ev)
            except Exception:
                log.exception("error handling %r", ev)
                self._reset()

    def _handle(self, ev):
        kind = ev[0]
        fg = win32.foreground_window()
        if fg != self.fg:
            self.fg = fg
            self._reset()
            name = win32.process_name(fg) if fg else ""
            self.excluded = name in self.settings.excluded_apps
        if not self.settings.enabled or self.excluded:
            self._hide()
            return
        fix, self.last_fix = self.last_fix, None

        if kind == "reset":
            self._reset()
        elif kind == "dismiss":
            self._hide()
        elif kind == "accept":
            self._accept(ev[1])
        elif kind == "char":
            _, c, shortcut = ev
            if shortcut:
                self._reset()
            elif c in WORD_END:
                self._finish(c)
            elif c == "\r" or c == "\n":
                self._finish(None)
            elif c.isprintable():
                self.word += c
                self._refresh()
        elif kind == "key":
            _, key, mod = ev
            if key == keyboard.Key.space:
                self._finish(" ")
            elif key == keyboard.Key.enter:
                self._finish(None)
            elif key == keyboard.Key.backspace:
                self._backspace(mod, fix)
            elif key in RESET_KEYS or key == keyboard.Key.esc:
                self._reset()
            # pure modifier / function keys: ignore

    # --------------------------------------------------------------- actions
    def _backspace(self, ctrl: bool, fix):
        if ctrl:
            self._reset()
        elif self.word:
            self.word = self.word[:-1]
            self._refresh()
        elif fix and self.settings.autocorrect:
            original, fixed = fix                 # undo the autocorrect we just did
            if self.events.empty():
                win32.send_backspaces(len(fixed))
                win32.send_text(original)
                self.engine.ignore(original)
                if self.prev:
                    self.prev.pop()
                self.word = original
                log.info("autocorrect undone: %s", original)
            self._hide()
        else:
            self._reset()

    def _finish(self, sep: str | None):
        w, self.word = self.word, ""
        prev = self.prev[-1] if self.prev else None
        if w:
            final = w
            if (sep is not None and self.settings.autocorrect and self.events.empty()):
                fixed = self.engine.autocorrect(w, mid_sentence=bool(self.prev), prev=prev)
                if fixed:
                    win32.send_backspaces(len(w) + 1)
                    win32.send_text(fixed + sep)
                    self.last_fix = (w, fixed)
                    final = fixed
                    log.info("autocorrect %s -> %s", w, fixed)
            if WORD_RE.match(final):
                self.engine.learn(final, prev)
                self.prev = (self.prev + [final.lower()])[-2:]
            else:
                self.prev = []
        if sep is None or sep in SENTENCE_END:
            self.prev = []
            self._hide()
        elif sep == " " and self.prev:
            self._show_predictions()
        else:
            self._hide()

    def _accept(self, i: int):
        if i >= len(self.items):
            return
        choice = self.items[i]
        prev = self.prev[-1] if self.prev else None
        win32.release_modifiers()
        if self.mode in ("complete", "spelling") and self.word:
            win32.send_backspaces(len(self.word))
        win32.send_text(choice + " ")
        self.word = ""
        self.engine.learn(choice, prev)
        self.prev = (self.prev + [choice.lower()])[-2:]
        self._show_predictions()

    # ---------------------------------------------------------------- popup
    def _refresh(self):
        if not self.settings.suggestions:
            return self._hide()
        prev = self.prev[-1] if self.prev else None
        mode, items = self.engine.suggest(self.word, prev)
        if items:
            self._show(mode, items)
        else:
            self._hide()

    def _show_predictions(self):
        if not (self.settings.predictions and self.prev):
            return self._hide()
        items = self.engine.predict(self.prev[-1], self.prev[0] if len(self.prev) > 1 else None)
        if items:
            self._show("next", items)
        else:
            self._hide()

    def _show(self, mode, items):
        self.mode, self.items = mode, items
        self.popup_visible = True
        rect = win32.caret_rect()
        if rect is None:
            x, y = win32.cursor_pos()
            rect = (x + 12, y + 12, 1, 8)
        self.ui.put(("show", mode, items, rect, time.monotonic()))

    def _hide(self):
        self.items, self.mode = [], ""
        if self.popup_visible:
            self.popup_visible = False
            self.ui.put(("hide",))

    def _reset(self):
        self.word = ""
        self.prev = []
        self.last_fix = None
        self._hide()
