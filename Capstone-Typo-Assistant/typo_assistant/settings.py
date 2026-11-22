"""User settings (JSON in %APPDATA%\\TypoAssistant) and Windows autostart."""
from __future__ import annotations

import json
import os
import sys
import winreg
from dataclasses import asdict, dataclass, field

APP_NAME = "TypoAssistant"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

# Password managers and remote desktops: never watch typing there.
DEFAULT_EXCLUDED = [
    "keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe",
    "lastpass.exe", "dashlane.exe", "mstsc.exe", "consent.exe",
]


def data_dir() -> str:
    d = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
    os.makedirs(d, exist_ok=True)
    return d


@dataclass
class Settings:
    enabled: bool = True
    autocorrect: bool = True
    suggestions: bool = True
    predictions: bool = True
    excluded_apps: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDED))

    @classmethod
    def load(cls) -> "Settings":
        p = os.path.join(data_dir(), "settings.json")
        s = cls()
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
                for k, v in d.items():
                    if hasattr(s, k):
                        setattr(s, k, v)
            except Exception:
                pass
        s.excluded_apps = [a.lower() for a in s.excluded_apps]
        s.save()
        return s

    def save(self):
        p = os.path.join(data_dir(), "settings.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)


def launch_command() -> str:
    if getattr(sys, "frozen", False):          # PyInstaller .exe
        return f'"{sys.executable}"'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "TypoAssistant.pyw")
    return f'"{pyw}" "{script}"'


def autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(on: bool):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass
