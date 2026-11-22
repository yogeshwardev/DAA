# Typo Assistant — System-wide Spelling, Autocorrect & Next-word Prediction

A background Windows app that watches what you type in **any** application
(Notepad, Word, browsers, VS Code, chat apps) and helps in three ways:

1. **Spelling suggestions** — a small popup near the text caret offers the
   closest dictionary words while you type (`accomodat → accommodate`).
2. **Autocorrect on space** — confident typos are fixed the moment you press
   space (`teh → the`, `dont → don't`, `recieve → receive`). Press
   **Backspace** right after to undo and teach it to leave that word alone.
3. **Next-word prediction** — after a space, it predicts the likely next word
   from an n-gram model (`thank → you`, `how → to`).

Pick a suggestion with **Ctrl+1 / Ctrl+2 / Ctrl+3**. The app learns the words
and phrases *you* type and blends them into its ranking. It lives in the system
tray, can start with Windows, and never watches password managers or remote
desktops.

This is a CSA06 Design & Analysis of Algorithms capstone: the interesting part
is the algorithms, below.

---

## The algorithms (the DAA part)

| Task | Algorithm | Why / complexity |
|---|---|---|
| Spelling correction | **SymSpell** (Symmetric Delete) over **Damerau–Levenshtein** distance | A naive corrector computes edit distance against all *N* words: `O(N · m · n)` per keystroke. SymSpell precomputes *delete*-only variants of every word, so a lookup is a handful of dictionary probes — **~O(1) average** for edit distance ≤ 2, independent of *N*. |
| Error model (ranking) | **Noisy-channel** scoring | Among equally-distant candidates, rank by `P(word) · P(typo \| word)`. The error model scores real typing mistakes — a missed letter, two swapped neighbours (transposition), or hitting an **adjacent key** — far higher than an arbitrary substitution. Keyboard adjacency uses a QWERTY coordinate map. |
| Context | **Bigram** language model | Candidates that commonly follow the previous word get a log-probability bonus (`say helo → hello`, not `help`). |
| Word completion | **Sorted array + binary search** (`bisect`) | The prefix range is found in `O(log N)`; top-k by frequency with a heap. Short prefixes (1–3 chars) have their top-k **precomputed**, so huge ranges like `"th"` stay `O(1)`. |
| Next-word prediction | **Bigram frequency table** | `P(next \| prev)` from a 243k-pair table, merged with pairs learned from the user. |
| Learning | **Counters** (hash maps) | Words and word-pairs you type are counted and folded into the ranking with a log score; an unknown word becomes "known" after a couple of uses. |

### Complexity summary
- Lookup per keystroke: **O(1) average** (SymSpell) + **O(log N + k)** (completion).
- Memory: `O(N · prefix_length)` for the delete index (bounded, prefix length 7).
- Everything runs offline on ~83k words and ~243k bigrams; suggestions return
  in well under a millisecond (see the benchmark note below).

---

## Architecture

```
engine.py      pure algorithms: SymSpell corrector, error model, bigram
               model, trie-style completion, learning. No Windows, fully tested.
assistant.py   the typing state machine + global keyboard/mouse hooks (pynput).
               The hook callback is tiny (just queues events); a worker thread
               does the thinking so Windows never drops the hook.
win32.py       ctypes wrappers: SendInput (inject text), GetGUIThreadInfo +
               MSAA for caret position, per-window process name, topmost
               no-activate overlay, DPI awareness, single-instance mutex.
popup.py       the frameless, never-focused Tk suggestion popup.
tray.py        system-tray icon and menu (pystray + Pillow).
settings.py    JSON settings in %APPDATA%\TypoAssistant + autostart registry key.
app.py         wires it all together; Tk main loop pumps the UI queue.
```

**Why the worker thread?** A low-level keyboard hook that blocks for more than a
few hundred milliseconds is silently removed by Windows. So the hook only
records events into a queue and returns immediately; a separate thread consumes
them. Injected keystrokes are tagged (`dwExtraInfo`) so the hook ignores its own
output and never loops.

**Caret tracking** tries `GetGUIThreadInfo` first (classic Win32 controls) and
falls back to **MSAA `OBJID_CARET`** (Chrome, Edge, Firefox, Office). If both
fail it falls back to the mouse position.

---

## Install & run

```powershell
pip install -r requirements.txt
pythonw TypoAssistant.pyw      # or:  python -m typo_assistant
```

A tray icon appears; typing help starts after the dictionaries finish loading
(a second or two). Right-click the tray icon to toggle features, enable
**Start with Windows**, or quit.

### Build a standalone .exe (no Python needed)

```powershell
pip install pyinstaller
python build_exe.py
```

Produces `dist\TypoAssistant.exe` (~32 MB, dictionaries bundled).

---

## Tests

```powershell
python -m unittest discover -s tests -t .
```

20 tests: the engine (correction, completion, prediction, learning,
persistence) and the full typing state machine driven deterministically with
the Win32 send-calls mocked — autocorrect-on-space, popup accept, undo, context
reset, disabled/off modes, and code identifiers left untouched.

---

## Controls

| Key | Action |
|---|---|
| `Ctrl+1` / `Ctrl+2` / `Ctrl+3` | Accept the 1st / 2nd / 3rd suggestion |
| `Space` | Autocorrect the word just typed (if confident) |
| `Backspace` (right after an autocorrect) | Undo it and stop correcting that word |
| `Esc` | Dismiss the popup |

## Privacy

Everything is offline. Learned words live only in
`%APPDATA%\TypoAssistant\learned.json`. Typing is ignored in known password
managers and remote-desktop windows (configurable in `settings.py`). Nothing is
sent anywhere.

---

*CSA06 — Design and Analysis of Algorithms capstone. N D Yogeshwar.*
