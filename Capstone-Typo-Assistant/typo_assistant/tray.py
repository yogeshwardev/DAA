"""System tray icon and menu (pystray)."""
from __future__ import annotations

import os
import threading

import pystray
from PIL import Image, ImageDraw, ImageFont

from . import settings as st


def make_icon(enabled: bool = True, size: int = 64) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bg = (30, 30, 30, 255) if enabled else (130, 130, 130, 255)
    d.rounded_rectangle((2, 2, size - 3, size - 3), radius=size // 5, fill=bg)
    try:
        font = ImageFont.truetype("segoeuib.ttf", int(size * 0.46))
    except OSError:
        font = ImageFont.load_default()
    d.text((size / 2, size * 0.44), "Ab", font=font, fill="white", anchor="mm")
    d.line((size * 0.22, size * 0.76, size * 0.78, size * 0.76), fill="white", width=max(2, size // 16))
    return img


class Tray:
    def __init__(self, settings: st.Settings, on_change, on_quit):
        self.s = settings
        self.on_change = on_change
        self.on_quit = on_quit
        self.icon = pystray.Icon(st.APP_NAME, make_icon(), "Typo Assistant (loading...)",
                                 menu=self._menu())

    def _toggle(self, attr):
        def fn(_icon, _item):
            setattr(self.s, attr, not getattr(self.s, attr))
            self.s.save()
            if attr == "enabled":
                self.icon.icon = make_icon(self.s.enabled)
            self.on_change()
        return fn

    def _toggle_autostart(self, _icon, _item):
        st.set_autostart(not st.autostart_enabled())

    def _menu(self):
        I, M = pystray.MenuItem, pystray.Menu
        return M(
            I("Typo Assistant", None, enabled=False),
            M.SEPARATOR,
            I("Enabled", self._toggle("enabled"), checked=lambda _: self.s.enabled, default=True),
            I("Autocorrect on space", self._toggle("autocorrect"), checked=lambda _: self.s.autocorrect),
            I("Spelling / completion popup", self._toggle("suggestions"), checked=lambda _: self.s.suggestions),
            I("Next-word prediction", self._toggle("predictions"), checked=lambda _: self.s.predictions),
            M.SEPARATOR,
            I("Start with Windows", self._toggle_autostart, checked=lambda _: st.autostart_enabled()),
            I("Open data folder", lambda *_: os.startfile(st.data_dir())),
            M.SEPARATOR,
            I("Quit", lambda *_: self.on_quit()),
        )

    def set_status(self, text: str):
        self.icon.title = text

    def start(self):
        threading.Thread(target=self.icon.run, name="tray", daemon=True).start()

    def stop(self):
        self.icon.stop()
