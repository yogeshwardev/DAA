"""Global keyboard tracking + the typing state machine.

The low-level hook callbacks only record events into a queue (Windows drops a
hook that takes longer than a few hundred ms). A worker thread consumes the
queue, keeps track of the word being typed, asks the engine for suggestions
and injects text with SendInput.

Responsiveness rules (these fix "the app falls behind my typing"):
* the worker drains every queued keystroke before doing any expensive work,
  so suggestions and the popup are computed once per burst, not per key;
* the caret position (slow in browsers / Electron apps) is looked up once per
  word and reused while that word is being typed.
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
TEXT_KEYS = RESET_KEYS | {keyboard.Key.space, keyboard.Key.enter,
                          keyboard.Key.backspace, keyboard.Key.esc}
WM_KEYDOWN, WM_SYSKEYDOWN = 0x100, 0x104
WM_LBUTTONDOWN, WM_LBUTTONUP = 0x201, 0x202
VK_1, VK_3, VK_ESCAPE = 0x31, 0x33, 0x1B
CTRL_RELEASE_WAIT_S = 0.6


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
        self.popup_cells: list[tuple[int, int, int, int]] = []   # set by the UI thread
        self.popup_rect = (0, 0, 0, 0)
        self._suppressed_vks: set[int] = set()
        self._mouse_swallow = False
        # typing state (worker thread only)
        self.word = ""
        self.prev: list[str] = []
        self.items: list[str] = []
        self.mode = ""
        self.fix_target: tuple[str, str] | None = None    # (wrong word, separator typed after it)
        self.last_fix: tuple[str, str] | None = None      # last autocorrect, for undo
        self.anchor = None                                # cached caret rect for this word
        self.dirty = False                                # popup needs recomputing
        self.fg = 0
        self.excluded = False
        self.own_pid = os.getpid()
        self.kb = self.ms = None

    # -------------------------------------------------------------- lifecycle
    def start(self):
        threading.Thread(target=self._worker, name="typing-worker", daemon=True).start()
        self.kb = keyboard.Listener(on_press=self._on_press,
                                    win32_event_filter=self._kb_filter)
        self.ms = mouse.Listener(on_click=self._on_click,
                                 win32_event_filter=self._mouse_filter)
        self.kb.start()
        self.ms.start()

    def stop(self):
        for listener in (self.kb, self.ms):
            if listener:
                listener.stop()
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
            self.kb.suppress_event()          # raises; keeps Ctrl+1 away from the app
        if down and vk == VK_ESCAPE and self.popup_visible:
            self.events.put(("dismiss",))
            return False
        return True

    def _mouse_filter(self, msg, data):
        """Clicks on the popup are handled here and never reach any window.

        Letting the popup receive the click could activate it and steal focus
        from the app being typed in, so the inserted word would go nowhere.
        """
        if msg not in (WM_LBUTTONDOWN, WM_LBUTTONUP):
            return True
        x, y = data.pt.x, data.pt.y
        if msg == WM_LBUTTONUP and self._mouse_swallow:
            self._mouse_swallow = False
            self.ms.suppress_event()
        if msg == WM_LBUTTONDOWN and self.popup_visible:
            l, t, r, b = self.popup_rect
            if l <= x < r and t <= y < b:
                for i, (cl, ct, cr, cb) in enumerate(self.popup_cells):
                    if cl <= x < cr and ct <= y < cb:
                        self.events.put(("accept", i))
                        break
                self._mouse_swallow = True
                self.ms.suppress_event()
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
        if pressed:
            self.events.put(("reset",))           # caret moved somewhere else

    # ------------------------------------------------------------ worker side
    def _worker(self):
        while True:
            ev = self.events.get()
            while True:
                if ev is None:
                    return
                try:
                    self._handle(ev)
                except Exception:
                    log.exception("error handling %r", ev[0])
                    self._reset()
                try:
                    ev = self.events.get_nowait()     # drain the whole burst first
                except queue.Empty:
                    break
            if self.dirty:
                self.dirty = False
                try:
                    self._render()
                except Exception:
                    log.exception("render failed")

    def _handle(self, ev):
        kind = ev[0]
        fg = win32.foreground_window()
        if fg != self.fg and not self._is_own(fg):
            self.fg = fg
            self._reset()
            name = win32.process_name(fg) if fg else ""
            self.excluded = name in self.settings.excluded_apps
        if not self.settings.enabled or self.excluded:
            self._hide()
            return
        if kind == "key" and ev[1] not in TEXT_KEYS:
            return          # Ctrl, Shift, F-keys...: must not drop the popup state
        undo, self.last_fix = self.last_fix, None
        fix_target, self.fix_target = self.fix_target, None

        if kind == "reset":
            self._reset()
        elif kind == "dismiss":
            self._hide()
        elif kind == "accept":
            self._accept(ev[1], fix_target)
        elif kind == "char":
            _, c, shortcut = ev
            if shortcut:
                self._reset()
            elif c in WORD_END:
                self._finish(c)
            elif c in "\r\n":
                self._finish(None)
            elif c.isprintable():
                if not self.word:
                    self.anchor = None            # new word: look the caret up again
                self.word += c
                self._want("word")
        elif kind == "key":
            _, key, mod = ev
            if key == keyboard.Key.space:
                self._finish(" ")
            elif key == keyboard.Key.enter:
                self._finish(None)
            elif key == keyboard.Key.backspace:
                self._backspace(mod, undo)
            elif key in RESET_KEYS or key == keyboard.Key.esc:
                self._reset()
            # pure modifier / function keys: ignore

    def _is_own(self, hwnd) -> bool:
        if not hwnd:
            return False
        import ctypes
        from ctypes import wintypes as wt
        pid = wt.DWORD()
        win32.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value == self.own_pid

    # --------------------------------------------------------------- actions
    def _backspace(self, ctrl: bool, undo):
        if ctrl:
            self._reset()
        elif self.word:
            self.word = self.word[:-1]
            self._want("word")
        elif undo and self.settings.autocorrect and self.events.empty():
            original, fixed = undo            # the real Backspace already removed the space
            win32.send_backspaces(len(fixed))
            win32.send_text(original)
            self.engine.ignore(original)
            if self.prev:
                self.prev.pop()
            self.word = original
            self._hide()
            log.info("autocorrect undone")
        else:
            self._reset()

    def _finish(self, sep: str | None):
        w, self.word = self.word, ""
        prev = self.prev[-1] if self.prev else None
        final, corrected = w, False
        if w and sep is not None and self.settings.autocorrect and self.events.empty():
            fixed = self.engine.autocorrect(w, mid_sentence=bool(self.prev), prev=prev)
            if fixed:
                win32.send_backspaces(len(w) + 1)
                win32.send_text(fixed + sep)
                self.last_fix = (w, fixed)
                final, corrected = fixed, True
                log.info("autocorrect %s -> %s", w, fixed)
        if w:
            if WORD_RE.match(final):
                self.engine.learn(final, prev)
                self.prev = (self.prev + [final.lower()])[-2:]
            else:
                self.prev = []
        self.anchor = None                    # next popup: look the caret up again
        if sep is None or sep in SENTENCE_END:
            self.prev = []
        # a wrong word that was not auto-fixed: offer to replace it
        if w and not corrected and sep is not None and self.settings.suggestions \
                and WORD_RE.match(w) and not self.engine.is_known(w):
            self.fix_target = (w, sep)
            self._want("fix")
            return
        if sep == " " and self.prev:
            self._want("next")
        else:
            self._hide()

    def _accept(self, i: int, fix_target):
        if i >= len(self.items):
            return
        choice, mode = self.items[i], self.mode
        prev = self.prev[-1] if self.prev else None
        # Wait for the user to let go of Ctrl, so the app does not read our
        # Backspaces as Ctrl+Backspace (delete word) or our text as shortcuts.
        deadline = time.monotonic() + CTRL_RELEASE_WAIT_S
        while win32.key_down(win32.VK_CONTROL) and time.monotonic() < deadline:
            time.sleep(0.01)
        win32.release_modifiers()
        if mode == "fix" and fix_target:
            wrong, sep = fix_target
            win32.send_backspaces(len(wrong) + len(sep))
            win32.send_text(choice + sep)
            if self.prev and self.prev[-1] == wrong.lower():
                self.prev.pop()
                prev = self.prev[-1] if self.prev else None
            self.engine.unlearn(wrong)
            log.info("accept fix: replaced %d chars", len(wrong) + len(sep))
            typed_sep = sep
        elif mode in ("complete", "spelling") and self.word:
            win32.send_backspaces(len(self.word))
            win32.send_text(choice + " ")
            log.info("accept %s: replaced %d chars", mode, len(self.word))
            typed_sep = " "
        else:
            win32.send_text(choice + " ")
            log.info("accept next word")
            typed_sep = " "
        self.word = ""
        self.engine.learn(choice, prev)
        self.prev = (self.prev + [choice.lower()])[-2:]
        self.anchor = None
        if typed_sep == " ":
            self._want("next")
        else:
            self._hide()

    # ---------------------------------------------------------------- popup
    def _want(self, kind: str):
        self._pending = kind
        self.dirty = True

    def _render(self):
        kind = getattr(self, "_pending", "")
        prev = self.prev[-1] if self.prev else None
        if kind == "word":
            if not self.settings.suggestions or not self.word:
                return self._hide()
            mode, items = self.engine.suggest(self.word, prev)
            return self._show(mode, items) if items else self._hide()
        if kind == "fix" and self.fix_target:
            wrong, _ = self.fix_target
            before = self.prev[-2] if len(self.prev) > 1 else None
            items = self.engine.fixes(wrong, before)
            if items:
                return self._show("fix", items, target=wrong)
            self.fix_target = None
            kind = "next"
        if kind == "next" and self.settings.predictions and self.prev:
            items = self.engine.predict(self.prev[-1])
            return self._show("next", items) if items else self._hide()
        self._hide()

    def _show(self, mode, items, target=""):
        self.mode, self.items = mode, items
        if self.anchor is None:
            rect = win32.caret_rect()
            if rect is None:
                x, y = win32.cursor_pos()
                rect = (x + 12, y + 12, 1, 8)
            self.anchor = rect
        self.popup_visible = True
        self.ui.put(("show", mode, items, self.anchor, target))

    def _hide(self):
        self.items, self.mode = [], ""
        self.dirty = False
        if self.popup_visible:
            self.popup_visible = False
            self.ui.put(("hide",))

    def _reset(self):
        self.word = ""
        self.prev = []
        self.last_fix = None
        self.fix_target = None
        self.anchor = None
        self._hide()
