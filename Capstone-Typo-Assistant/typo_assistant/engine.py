"""Suggestion engine: completion, spelling correction, next-word prediction.

Built on the three capstone modules in algorithms.py:

* Module 1 - the whole 82,834-word vocabulary lives in a Trie (O(L) lookups).
* Module 2 - completions come from Trie.top_k: prefix walk + a size-k min-heap
  with subtree-max pruning.
* Module 3 - spelling candidates come from a BK-tree over the Levenshtein
  metric (bit-parallel DP). A Trie check of the O(L) adjacent swaps adds
  transpositions ('teh' -> 'the') at distance 1.

Candidates are then ranked by a noisy-channel score: corpus frequency x a
keyboard error model x bigram context x what the user has typed before.
"""
from __future__ import annotations

import json
import math
import os
import pickle
import re
import sys
import threading
from collections import Counter, OrderedDict, defaultdict

from .algorithms import BKTree, Trie, damerau_osa, levenshtein_bitparallel

WORD_RE = re.compile(r"^[A-Za-z]+(?:'[A-Za-z]+)*$")
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
UNIGRAMS = os.path.join(DATA_DIR, "frequency_dictionary_en_82_765.txt")
BIGRAMS = os.path.join(DATA_DIR, "frequency_bigramdictionary_en_243_342.txt")

# Common apostrophe-less spellings the edit-distance search would rank badly.
CONTRACTIONS = {
    "dont": "don't", "didnt": "didn't", "doesnt": "doesn't", "isnt": "isn't",
    "wasnt": "wasn't", "arent": "aren't", "werent": "weren't", "hasnt": "hasn't",
    "havent": "haven't", "hadnt": "hadn't", "couldnt": "couldn't",
    "shouldnt": "shouldn't", "wouldnt": "wouldn't", "mustnt": "mustn't",
    "im": "I'm", "ive": "I've", "youre": "you're", "youve": "you've",
    "theyre": "they're", "theyve": "they've", "thats": "that's",
    "whats": "what's", "theres": "there's", "heres": "here's", "wheres": "where's",
    "hes": "he's", "shes": "she's", "itll": "it'll", "youll": "you'll",
    "i": "I", "alot": "a lot",
}

BK_VOCAB = 40000       # most frequent words indexed for spelling candidates
BK_CACHE_VERSION = 1
TOPK_POOL = 25         # completions pulled from the trie before re-ranking
LEARN_WEIGHT = 1.5     # weight of log2(user count) against log10(corpus count)
LEARN_THRESHOLD = 3    # unknown word becomes "known" after this many uses
MIN_AUTOCORRECT_FREQ = 5000

KEY_ROWS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
KEY_POS = {c: (r, i + 0.3 * r) for r, row in enumerate(KEY_ROWS) for i, c in enumerate(row)}


def _adjacent(a: str, b: str) -> bool:
    if a not in KEY_POS or b not in KEY_POS:
        return False
    (r1, c1), (r2, c2) = KEY_POS[a], KEY_POS[b]
    return abs(r1 - r2) <= 1 and abs(c1 - c2) <= 1.3


def typo_likelihood(typed: str, cand: str) -> float:
    """Relative likelihood that `cand` was mistyped as `typed` (error model).

    Missed letters and swapped neighbours are the most common real typing
    errors; a substituted key is far likelier if it sits next to the right one.
    """
    if len(cand) == len(typed) + 1:
        return 8.0                                   # a letter was left out
    if len(cand) == len(typed):
        diff = [i for i in range(len(typed)) if typed[i] != cand[i]]
        if len(diff) == 2 and diff[1] == diff[0] + 1 and \
                typed[diff[0]] == cand[diff[1]] and typed[diff[1]] == cand[diff[0]]:
            return 8.0                               # two letters swapped
        if len(diff) == 1 and _adjacent(typed[diff[0]], cand[diff[0]]):
            return 4.0                               # neighbouring key hit
        return 1.0
    if len(cand) == len(typed) - 1:
        i = next((j for j in range(len(cand)) if cand[j] != typed[j]), len(cand))
        if i > 0 and typed[i] == typed[i - 1]:
            return 4.0                               # key repeated by accident
    return 1.0


def match_case(template: str, word: str) -> str:
    """Give `word` the capitalisation pattern of `template`."""
    if word.startswith("I'") or word == "I":
        return word
    if len(template) > 1 and template.isupper():
        return word.upper()
    if template[:1].isupper():
        return word[:1].upper() + word[1:]
    return word


class Engine:
    def __init__(self, data_dir: str | None = None):
        self.data_dir = data_dir
        self.lock = threading.RLock()
        self.trie = Trie()
        self.bk = BKTree(metric=levenshtein_bitparallel)
        self.freq: dict[str, int] = {}
        self.bigrams: dict[str, list[tuple[str, int]]] = {}
        self.bigram_index: dict[str, dict[str, int]] = {}
        self._cache: OrderedDict = OrderedDict()
        # learned from the user
        self.user_words: Counter = Counter()
        self.user_bigrams: dict[str, Counter] = defaultdict(Counter)
        self.ignored: set[str] = set()      # words the user refused to autocorrect
        self.dirty = False

    # ------------------------------------------------------------------ load
    def load(self):
        with open(UNIGRAMS, encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) == 2:
                    w, c = parts[0], int(parts[1])
                    self.freq[w] = c
                    self.trie.insert(w, c)                    # Module 1
        self._load_bk()                                       # Module 3
        bi: dict[str, list[tuple[str, int]]] = defaultdict(list)
        with open(BIGRAMS, encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) == 3:
                    bi[parts[0]].append((parts[1], int(parts[2])))
        for lst in bi.values():
            lst.sort(key=lambda t: -t[1])
        self.bigrams = dict(bi)
        self.bigram_index = {k: dict(v) for k, v in self.bigrams.items()}
        self._load_learned()

    def _load_bk(self):
        cache = os.path.join(self.data_dir, f"bktree_v{BK_CACHE_VERSION}.pickle") if self.data_dir else None
        if cache and os.path.exists(cache):
            try:
                with open(cache, "rb") as f:
                    self.bk.root, self.bk.size = pickle.load(f)
                return
            except Exception:
                pass
        top = sorted(self.freq, key=self.freq.__getitem__, reverse=True)[:BK_VOCAB]
        for w in top:
            self.bk.add(w)
        if cache:
            old = sys.getrecursionlimit()
            sys.setrecursionlimit(max(old, 20000))
            try:
                with open(cache, "wb") as f:
                    pickle.dump((self.bk.root, self.bk.size), f, protocol=pickle.HIGHEST_PROTOCOL)
            except Exception:
                pass
            finally:
                sys.setrecursionlimit(old)

    # -------------------------------------------------------------- learning
    def _learned_path(self):
        return os.path.join(self.data_dir, "learned.json") if self.data_dir else None

    def _add_vocab(self, w: str):
        if w not in self.freq:
            self.trie.insert(w, 1)
            self.bk.add(w)
            self._cache.clear()

    def _load_learned(self):
        p = self._learned_path()
        if not (p and os.path.exists(p)):
            return
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            self.user_words = Counter(d.get("words", {}))
            for prev, nxt in d.get("bigrams", {}).items():
                self.user_bigrams[prev] = Counter(nxt)
            self.ignored = set(d.get("ignored", []))
            for w, c in self.user_words.items():
                if c >= LEARN_THRESHOLD:
                    self._add_vocab(w)
        except Exception:
            pass

    def save_learned(self):
        p = self._learned_path()
        if not p or not self.dirty:
            return
        with self.lock:
            d = {
                "words": dict(self.user_words),
                "bigrams": {k: dict(v) for k, v in self.user_bigrams.items() if v},
                "ignored": sorted(self.ignored),
            }
            self.dirty = False
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, p)

    def learn(self, word: str, prev: str | None = None):
        w = word.lower()
        if not WORD_RE.match(w):
            return
        with self.lock:
            self.user_words[w] += 1
            if prev:
                self.user_bigrams[prev.lower()][w] += 1
            if self.user_words[w] == LEARN_THRESHOLD:
                self._add_vocab(w)
            self.dirty = True

    def unlearn(self, word: str):
        """The user replaced `word` with a correction: forget that it was typed."""
        w = word.lower()
        with self.lock:
            if self.user_words.get(w, 0) > 0:
                self.user_words[w] -= 1
                self.dirty = True

    def ignore(self, word: str):
        """User undid an autocorrect: never correct this word again."""
        w = word.lower()
        with self.lock:
            self.ignored.add(w)
            self.user_words[w] += LEARN_THRESHOLD
            self._add_vocab(w)
            self.dirty = True

    # --------------------------------------------------------------- queries
    def is_known(self, word: str) -> bool:
        w = word.lower()
        return (self.trie.search(w) or w in self.ignored
                or self.user_words.get(w, 0) >= LEARN_THRESHOLD)

    def _score(self, base: int, learned: int) -> float:
        return math.log10(base + 1) + LEARN_WEIGHT * math.log2(1 + learned)

    def bigram_count(self, prev: str, word: str) -> int:
        return self.bigram_index.get(prev, {}).get(word, 0)

    def _context(self, prev: str | None, word: str) -> float:
        """Bonus for candidates that often follow the previous word (bigram)."""
        if not prev:
            return 0.0
        pv = prev.lower()
        c = self.bigram_count(pv, word) + 1000 * self.user_bigrams.get(pv, {}).get(word, 0)
        return 0.5 * math.log10(1 + c)

    def complete(self, prefix: str, prev: str | None = None, k: int = 3) -> list[str]:
        """Most likely words starting with `prefix` (excluding prefix itself)."""
        p = prefix.lower()
        if not p:
            return []
        cands: dict[str, float] = {}
        if prev:                       # words that often follow `prev` and match
            pv = prev.lower()
            ub = self.user_bigrams.get(pv, {})
            for w, c in self.bigrams.get(pv, ())[:400]:
                if w.startswith(p) and w != p:
                    cands[w] = 4 + self._score(c, ub.get(w, 0))
            for w, c in ub.items():
                if w.startswith(p) and w != p:
                    cands[w] = max(cands.get(w, 0), 4 + self._score(0, c))
        for w, f in self.trie.top_k(p, TOPK_POOL):          # Module 2
            if w != p:
                s = self._score(f, self.user_words.get(w, 0))
                cands[w] = max(cands.get(w, 0), s)
        for w, c in self.user_words.items():
            if c >= LEARN_THRESHOLD and w.startswith(p) and w != p:
                s = self._score(self.freq.get(w, 0), c)
                cands[w] = max(cands.get(w, 0), s)
        return [w for w, _ in sorted(cands.items(), key=lambda t: -t[1])[:k]]

    def _candidates(self, w: str) -> list[tuple[str, int]]:
        """(word, edit distance) within 1 (or 2 for longer words), cached."""
        hit = self._cache.get(w)
        if hit is not None:
            self._cache.move_to_end(w)
            return hit
        found = {t: dist for t, dist in self.bk.search(w, 1)}         # Module 3
        for i in range(len(w) - 1):                                  # transpositions
            t = w[:i] + w[i + 1] + w[i] + w[i + 2:]
            if t != w and self.trie.search(t):
                found[t] = 1
        if not found and len(w) >= 5:
            found = {t: damerau_osa(w, t) for t, _ in self.bk.search(w, 2)}
        found.pop(w, None)
        out = list(found.items())
        self._cache[w] = out
        if len(self._cache) > 4096:
            self._cache.popitem(last=False)
        return out

    def correct(self, word: str, k: int = 3, prev: str | None = None) -> list[tuple[str, int, int]]:
        """Spelling candidates as (term, distance, count), best first."""
        w = word.lower()
        if w in CONTRACTIONS:
            return [(CONTRACTIONS[w], 0, 10**9)]
        with self.lock:
            cands = self._candidates(w)
        out = [(t, dist, self.freq.get(t, 0)) for t, dist in cands]
        # noisy-channel ranking: corpus frequency x how likely the typo is x context
        out.sort(key=lambda t: (t[1], -(self._score(t[2], self.user_words.get(t[0], 0))
                                       + math.log10(typo_likelihood(w, t[0]))
                                       + self._context(prev, t[0]))))
        return out[:k]

    def suggest(self, word: str, prev: str | None = None, k: int = 3) -> tuple[str, list[str]]:
        """Suggestions for the word being typed. Returns (mode, words)."""
        if len(word) < 2 or not WORD_RE.match(word.rstrip("'")):
            return "", []
        known = self.is_known(word)
        comps = self.complete(word, prev, k)
        # A fragment that begins real words (e.g. "algo") is a completion;
        # one that begins none (e.g. "helo", "accomodat") is a misspelling.
        if comps:
            corrs = [] if known else [t for t, _, _ in self.correct(word, k, prev)]
            items = comps + [c for c in corrs if c not in comps]
            mode = "complete"
        else:
            items = [] if known else [t for t, _, _ in self.correct(word, k, prev)]
            mode = "spelling"
        return mode, [match_case(word, w) for w in items[:k]]

    def fixes(self, word: str, prev: str | None = None, k: int = 3) -> list[str]:
        """Corrections for a finished word that is not in the vocabulary."""
        if not WORD_RE.match(word) or self.is_known(word):
            return []
        return [match_case(word, t) for t, _, _ in self.correct(word, k, prev)]

    def predict(self, prev: str, prev2: str | None = None, k: int = 3) -> list[str]:
        """Most likely next words after `prev` (bigram model)."""
        pv = prev.lower()
        cands: dict[str, float] = {}
        for w, c in self.bigrams.get(pv, ())[:50]:
            cands[w] = self._score(c, 0)
        for w, c in self.user_bigrams.get(pv, {}).items():
            cands[w] = self._score(self.bigram_count(pv, w), c) + 1
        return [w for w, _ in sorted(cands.items(), key=lambda t: -t[1])[:k]]

    def autocorrect(self, word: str, mid_sentence: bool, prev: str | None = None) -> str | None:
        """Return a confident correction for a finished word, or None."""
        w = word.lower()
        if w in self.ignored or not WORD_RE.match(word):
            return None
        if w in CONTRACTIONS:
            fixed = match_case(word, CONTRACTIONS[w])
            return fixed if fixed != word else None
        if len(word) < 3 or self.is_known(word):
            return None
        if len(word) > 1 and word.isupper():          # acronym
            return None
        if any(ch.isupper() for ch in word[1:]):      # iPhone, McDonald
            return None
        if mid_sentence and word[0].isupper():        # probably a name
            return None
        cands = self.correct(word, k=2, prev=prev)
        if not cands:
            return None
        term, dist, count = cands[0]
        if dist == 1 or (dist == 2 and len(word) >= 7):
            if count >= MIN_AUTOCORRECT_FREQ or self.user_words.get(term, 0) >= LEARN_THRESHOLD:
                return match_case(word, term)
        return None
