"""Entry point: wires engine, keyboard hook, popup and tray together."""
from __future__ import annotations

import logging
import os
import queue
import sys
import threading
import tkinter as tk

from . import settings as st
from . import win32
from .assistant import Assistant
from .engine import Engine
from .popup import Popup
from .tray import Tray

SAVE_EVERY_MS = 60_000


def main():
    win32.set_dpi_aware()
    mutex = win32.single_instance("Local\\TypoAssistantSingleInstance")
    if mutex is None:
        return  # already running
    ddir = st.data_dir()
    logging.basicConfig(filename=os.path.join(ddir, "typo_assistant.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("app")
    settings = st.Settings.load()
    if getattr(sys, "frozen", False) and st.autostart_enabled():
        st.set_autostart(True)  # keep the Run entry pointing at this exe

    root = tk.Tk()
    root.title("Typo Assistant")
    ui_q: queue.Queue = queue.Queue()
    engine = Engine(ddir)
    assistant = Assistant(engine, settings, ui_q)
    popup = Popup(root, on_pick=lambda i: assistant.events.put(("accept", i)))

    def quit_app():
        ui_q.put(("quit",))

    tray = Tray(settings, on_change=lambda: assistant.events.put(("reset",)), on_quit=quit_app)
    tray.start()

    def load():
        try:
            engine.load()
            assistant.start()
            tray.set_status("Typo Assistant - running")
            log.info("ready: %d words, %d bigram heads", len(engine.freq), len(engine.bigrams))
        except Exception:
            log.exception("failed to start")
            tray.set_status("Typo Assistant - failed to load (see log)")

    threading.Thread(target=load, name="loader", daemon=True).start()

    def pump():
        try:
            while True:
                msg = ui_q.get_nowait()
                if msg[0] == "show":
                    _, mode, items, rect, _t = msg
                    assistant.popup_rect = popup.show(mode, items, rect)
                elif msg[0] == "hide":
                    popup.hide()
                elif msg[0] == "quit":
                    assistant.stop()
                    engine.save_learned()
                    tray.stop()
                    root.destroy()
                    return
        except queue.Empty:
            pass
        if popup.idle_expired():
            popup.hide()
            assistant.popup_visible = False
        root.after(15, pump)

    def autosave():
        try:
            engine.save_learned()
        except Exception:
            log.exception("save failed")
        root.after(SAVE_EVERY_MS, autosave)

    root.after(15, pump)
    root.after(SAVE_EVERY_MS, autosave)
    try:
        root.mainloop()
    finally:
        engine.save_learned()


if __name__ == "__main__":
    main()
