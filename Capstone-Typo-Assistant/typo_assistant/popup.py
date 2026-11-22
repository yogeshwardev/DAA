"""Suggestion popup: a small topmost Tk window that never steals focus."""
from __future__ import annotations

import ctypes
import time
import tkinter as tk

from . import win32

BG, FG, DIM, ACCENT, BORDER = "#1f1f1f", "#f2f2f2", "#9a9a9a", "#3a3a3a", "#4a4a4a"
MODE_LABEL = {"spelling": "spelling", "complete": "complete", "next": "next word"}
IDLE_HIDE_S = 8.0


class Popup:
    def __init__(self, root: tk.Tk, on_pick):
        self.root = root
        self.on_pick = on_pick
        self.shown_at = 0.0
        self.visible = False
        root.overrideredirect(True)
        root.configure(bg=BORDER)
        root.attributes("-topmost", True)
        self.frame = tk.Frame(root, bg=BG, padx=6, pady=4)
        self.frame.pack(padx=1, pady=1)
        self.mode = tk.Label(self.frame, bg=BG, fg=DIM, font=("Segoe UI", 8))
        self.mode.grid(row=0, column=0, padx=(2, 8))
        self.cells = []
        for i in range(3):
            cell = tk.Frame(self.frame, bg=BG, cursor="hand2")
            num = tk.Label(cell, text=f"Ctrl+{i + 1}", bg=ACCENT, fg=DIM,
                           font=("Segoe UI", 7), padx=3)
            word = tk.Label(cell, bg=BG, fg=FG, font=("Segoe UI", 10), padx=4)
            num.pack(side="left")
            word.pack(side="left")
            for w in (cell, num, word):
                w.bind("<Button-1>", lambda _e, i=i: self.on_pick(i))
            self.cells.append((cell, word))
        root.update_idletasks()
        self.hwnd = win32.root_hwnd(root.winfo_id())
        win32.make_overlay(self.hwnd)
        try:  # rounded corners on Windows 11
            pref = ctypes.c_int(3)  # DWMWCP_ROUNDSMALL
            ctypes.windll.dwmapi.DwmSetWindowAttribute(self.hwnd, 33, ctypes.byref(pref), 4)
        except Exception:
            pass
        win32.hide(self.hwnd)

    def show(self, mode, items, rect):
        self.mode.config(text=MODE_LABEL.get(mode, ""))
        for i, (cell, word) in enumerate(self.cells):
            if i < len(items):
                word.config(text=items[i])
                cell.grid(row=0, column=i + 1, padx=2)
            else:
                cell.grid_remove()
        self.root.update_idletasks()
        w, h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        cx, cy, _cw, ch = rect
        left, top, right, bottom = win32.work_area(cx, cy)
        x = min(max(cx, left), right - w)
        y = cy + ch + 4
        if y + h > bottom:
            y = cy - h - 4
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        win32.show_no_activate(self.hwnd, x, y, w, h)
        self.visible = True
        self.shown_at = time.monotonic()
        return (x, y, x + w, y + h)

    def hide(self):
        if self.visible:
            win32.hide(self.hwnd)
            self.visible = False

    def idle_expired(self) -> bool:
        return self.visible and time.monotonic() - self.shown_at > IDLE_HIDE_S
