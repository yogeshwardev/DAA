"""Build a single-file TypoAssistant.exe with PyInstaller.

Run:  python build_exe.py
Output: dist/TypoAssistant.exe  (no console window, bundles the dictionaries).
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.join(HERE, "run_app.py")

if not os.path.exists(ENTRY):
    with open(ENTRY, "w", encoding="utf-8") as f:
        f.write("from typo_assistant.app import main\n\nif __name__ == '__main__':\n    main()\n")

cmd = [
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
    "--onefile", "--windowed", "--name", "TypoAssistant",
    "--add-data", os.path.join("typo_assistant", "data") + os.pathsep + os.path.join("typo_assistant", "data"),
    "--collect-submodules", "pynput",
    "--collect-submodules", "pystray",
    "--hidden-import", "PIL._tkinter_finder",
    ENTRY,
]
print(" ".join(cmd))
raise SystemExit(subprocess.call(cmd, cwd=HERE))
