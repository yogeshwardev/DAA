# Autocomplete and Spell-Suggestion Engine for Large Search Vocabularies

**CSA0618 – Design and Analysis of Algorithms · Capstone Project**
SIMATS School of Engineering, Saveetha Institute of Medical and Technical Sciences, Chennai
Supervisor: **Dr Sairam**

| Register No. | Name | Module |
|---|---|---|
| 192465067 | N D Yogeshwar | Module 1 – Vocabulary Loading & Trie Construction |
| 192373057 | P Harthik | Module 2 – Prefix Autocomplete with Top-k Heap |
| 192521016 | S. Srinath | Module 3 – Spell Suggestion (Edit Distance DP), BK-Tree Optimisation & Interface |

**Live website: <https://typo.benzo.co.in>**

The engine suggests completions, corrects misspellings and predicts the next
word. It ships in two forms:

* **Typo Assistant for Windows**: a tray app that works in every application
  (Word, browsers, chat, editors) through a global keyboard hook.
* **Website + Typing Lab**: the same algorithms in JavaScript, with live
  panels that show the Trie walk, the heap, the DP table and a BK-tree vs
  brute-force race as you type.

---

## The three modules

| Module | Data structure / algorithm | Complexity | Code |
|---|---|---|---|
| 1 | **Trie** over 82,834 words; each node stores the best frequency in its subtree | insert / search **O(L)** | `Trie` in `typo_assistant/algorithms.py` |
| 2 | Prefix walk + DFS with a **min-heap of size k**; branches that cannot beat the heap minimum are pruned (branch and bound) | **O(L + S log k)** | `Trie.top_k` |
| 3 | **Levenshtein DP** (full table, two-row and bit-parallel forms), **brute force**, and a **BK-tree** that searches only edges within [dist − d, dist + d] | DP **O(m × n)**, brute force **O(N × m × n)** | `levenshtein_*`, `brute_force_search`, `BKTree` |

Candidates are ranked by a noisy-channel score: corpus frequency × a keyboard
error model (missed letter, swapped neighbours, adjacent key) × bigram context
with the previous word × words the user types often.

## Measured results

From `python benchmarks/run_benchmarks.py` (full results in
[`benchmarks/RESULTS.md`](benchmarks/RESULTS.md)):

| Metric | Result |
|---|---|
| Trie | 82,834 words → 204,931 nodes, built in 0.47 s, 42.4 MB; search 0.6 – 1.9 µs, linear in L |
| Autocomplete latency (k = 5) | **0.068 ms** average, 0.167 ms p95 (target < 50 ms) |
| Pruning | 109 nodes visited on average vs 4,238 without pruning (**39× fewer**) |
| Top-k hit rate after 4 letters | 90.2% (k = 5), **96.2%** (k = 10) |
| Real misspellings (165) | **94.5%** fixed at rank 1, **98.8%** in the top 3 |
| Synthetic typos (500) | 91.2% at rank 1, 99.2% in the top 3 |
| BK-tree vs brute force | **22 – 33× faster** at d = 1, 4.4 – 6.4× at d = 2, identical results |

## Windows app

```powershell
pip install -r requirements.txt
pythonw TypoAssistant.pyw
```

or build the one-file executable (no Python needed to run it):

```powershell
pip install pyinstaller
python build_exe.py
```

which creates `dist\TypoAssistant.exe`. The **Ab** icon appears in the tray;
right-click it to pause, toggle features, or turn on **Start with Windows**.

| Key | Action |
|---|---|
| `Ctrl+1` / `Ctrl+2` / `Ctrl+3` | Replace the word with suggestion 1, 2 or 3 |
| `Space` | Autocorrect a confident typo, or show “replace …” fixes for a wrong word |
| `Backspace` right after a fix | Undo it; that word is never corrected again |
| `Esc` | Hide the popup |

How it stays responsive: the keyboard hook only queues events; a worker thread
processes a whole burst of keystrokes before computing suggestions once, and
looks the caret position up once per word. Injected keys carry a tag so the
hook ignores its own output, and clicks on the popup are handled by the mouse
hook so the app you type in never loses focus.

## Website

```powershell
python -m http.server 8765 --directory website
```

Then open <http://localhost:8765>:

* `index.html`: landing page with an animated typing demo, the three modules and live results.
* `playground.html`: the Typing Lab, with sample scripts and an **Off** mode that
  turns it into a plain editor for testing the Windows app.

### Deploy on Cloudflare Pages

The site is static (no build step). Any of these works:

* **Dashboard upload:** Cloudflare dashboard → Workers & Pages → Create → Pages →
  *Upload assets* → drag the `website` folder → Deploy.
* **From GitHub:** Pages → *Connect to Git* → pick the `DAA` repo; framework preset
  *None*, build command empty, build output directory `Capstone-Typo-Assistant/website`.
* **CLI:** `npx wrangler pages deploy website --project-name typo-assistant`

`website/_headers` adds caching for the word lists and basic security headers;
`website/404.html` is served for unknown paths.

## Tests

```powershell
python -m unittest discover -s tests -t .
```

38 tests:

* `test_algorithms.py`: Trie, top-k against a sorting reference, all four
  edit-distance implementations against each other, BK-tree against brute force.
* `test_engine.py`: corrections, completion, prediction, learning, persistence.
* `test_assistant.py`: the typing state machine with Win32 calls mocked: Ctrl+1
  replaces (never appends), “replace …” after Space, undo, modifier keys,
  next-word chains.

## Layout

```
typo_assistant/    algorithms.py (modules 1-3), engine.py (ranking), assistant.py (state machine),
                   win32.py, popup.py, tray.py, settings.py, app.py, data/ (word lists)
website/           index.html, playground.html, css/, js/, data/
benchmarks/        run_benchmarks.py, results.json, RESULTS.md
presentation/      capstone slides (.pptx and .pdf)
tests/             38 unit tests
```

## Data

Word and bigram frequencies come from the SymSpell project (MIT License), see
`typo_assistant/data/NOTICE.txt`. All algorithms here are implemented from
scratch. Learned words stay on the user's machine (`%APPDATA%\TypoAssistant`,
or browser `localStorage` for the website).
