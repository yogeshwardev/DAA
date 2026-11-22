"""Suggestion engine: spelling correction, word completion, next-word prediction.

Algorithms
----------
* Spelling correction  - SymSpell (symmetric delete) over Damerau-Levenshtein
  (optimal string alignment) distance. Lookup is ~O(1) average per candidate
  delete instead of O(N * m * n) for a brute-force edit-distance scan.
* Word completion      - sorted word list + binary search (bisect) for the
  prefix range, O(log N + R). Short prefixes (1-3 chars) have their top-k
  answers precomputed, so the huge ranges ("a", "th") stay O(1).
* Next-word prediction - bigram language model P(next | prev) from a
  243k-pair frequency table, merged with bigrams learned from the user.
* Learning             - counters of words / word pairs the user types,
  blended into the ranking with a log score.
"""
from __future__ import annotations

import bisect
import heapq
import importlib.resources
import json
import math
import os
import re
import threading
from collections import Counter, defaultdict

from symspellpy import SymSpell, Verbosity

WORD_RE = re.compile(r"^[A-Za-z]+(?:'[A-Za-z]+)*$")

# Common apostrophe-less spellings the edit-distance search would rank badly.
CONTRACTIONS = {
    "dont": "don't", "didnt": "didn't", "doesnt": "doesn't", "isnt": "isn't",
    "wasnt": "wasn't", "arent": "aren't", "werent": "weren't", "hasnt": "hasn't",
    "havent": "haven't", "hadnt": "hadn't", "couldnt": "couldn't",
    "shouldnt": "shouldn't", "wouldnt": "wouldn't", "mustnt": "mustn't",
    "im": "I'm", "ive": "I've", "id": None, "youre": "you're", "youve": "you've",
    "theyre": "they're", "theyve": "they've", "thats": "that's",
    "whats": "what's", "theres": "there's", "heres": "here's", "wheres": "where's",
    "hes": "he's", "shes": "she's", "itll": "it'll", "youll": "you'll",
    "doesn't": None, "i": "I", "alot": "a lot",
}
CONTRACTIONS = {k: v for k, v in CONTRACTIONS.items() if v}

PREFIX_CACHE_LEN = 3   # precompute top-k completions for prefixes up to this length
PREFIX_CACHE_K = 25
LEARN_WEIGHT = 1.5     # weight of log2(user count) against log10(corpus count)
LEARN_THRESHOLD = 2    # unknown word becomes "known" after this many uses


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
    return 1.0


def match_case(template: str, word: str) -> str:
    """Give `word` the capitalisation pattern of `template`."""
    if word in ("I", "I'm", "I've", "I'll", "I'd"):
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
        self.sym = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)
        self.freq: dict[str, int] = {}
        self.sorted_words: list[str] = []
        self.prefix_top: dict[str, list[str]] = {}
        self.bigrams: dict[str, list[tuple[str, int]]] = {}
        # learned from the user
        self.user_words: Counter = Counter()
        self.user_bigrams: dict[str, Counter] = defaultdict(Counter)
        self.ignored: set[str] = set()      # words the user refused to autocorrect
        self.dirty = False

    # ------------------------------------------------------------------ load
    def load(self):
        pkg = importlib.resources.files("symspellpy")
        uni_path = str(pkg / "frequency_dictionary_en_82_765.txt")
        bi_path = str(pkg / "frequency_bigramdictionary_en_243_342.txt")

        if not self._load_symspell_cache():
            self.sym.load_dictionary(uni_path, term_index=0, count_index=1, encoding="utf-8")
            self._save_symspell_cache()

        with open(uni_path, encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) == 2:
                    self.freq[parts[0]] = int(parts[1])
        self.sorted_words = sorted(self.freq)
        self._build_prefix_cache()

        bi: dict[str, list[tuple[str, int]]] = defaultdict(list)
        with open(bi_path, encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) == 3:
                    bi[parts[0]].append((parts[1], int(parts[2])))
        for lst in bi.values():
            lst.sort(key=lambda t: -t[1])
        self.bigrams = dict(bi)
        self._load_learned()

    def _cache_path(self):
        return os.path.join(self.data_dir, "symspell.pickle") if self.data_dir else None

    def _load_symspell_cache(self) -> bool:
        p = self._cache_path()
        if p and os.path.exists(p):
            try:
                return bool(self.sym.load_pickle(p))
            except Exception:
                pass
        return False

    def _save_symspell_cache(self):
        p = self._cache_path()
        if p:
            try:
                self.sym.save_pickle(p)
            except Exception:
                pass

    def _build_prefix_cache(self):
        buckets: dict[str, list[str]] = defaultdict(list)
        for w in self.sorted_words:
            for n in range(1, min(PREFIX_CACHE_LEN, len(w)) + 1):
                buckets[w[:n]].append(w)
        self.prefix_top = {
            p: heapq.nlargest(PREFIX_CACHE_K, ws, key=self.freq.__getitem__)
            for p, ws in buckets.items()
        }

    # -------------------------------------------------------------- learning
    def _learned_path(self):
        return os.path.join(self.data_dir, "learned.json") if self.data_dir else None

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
                if c >= LEARN_THRESHOLD and w not in self.freq:
                    self.sym.create_dictionary_entry(w, 1)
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
            if self.user_words[w] == LEARN_THRESHOLD and w not in self.freq:
                self.sym.create_dictionary_entry(w, 1)
            self.dirty = True

    def ignore(self, word: str):
        """User undid an autocorrect: never correct this word again."""
        w = word.lower()
        with self.lock:
            self.ignored.add(w)
            self.user_words[w] += LEARN_THRESHOLD
            if w not in self.freq:
                self.sym.create_dictionary_entry(w, 1)
            self.dirty = True

    # --------------------------------------------------------------- queries
    def is_known(self, word: str) -> bool:
        w = word.lower()
        return (w in self.freq or w in self.ignored
                or self.user_words.get(w, 0) >= LEARN_THRESHOLD)

    def _score(self, word: str, base: int, learned: int) -> float:
        return math.log10(base + 1) + LEARN_WEIGHT * math.log2(1 + learned)

    def complete(self, prefix: str, prev: str | None = None, k: int = 3) -> list[str]:
        """Most likely words starting with `prefix` (excluding prefix itself)."""
        p = prefix.lower()
        if not p:
            return []
        cands: dict[str, float] = {}
        # context: words that often follow `prev` and match the prefix
        if prev:
            pv = prev.lower()
            for w, c in self.bigrams.get(pv, ())[:400]:
                if w.startswith(p) and w != p:
                    cands[w] = 4 + self._score(w, c, self.user_bigrams[pv][w] if pv in self.user_bigrams else 0)
            for w, c in self.user_bigrams.get(pv, {}).items():
                if w.startswith(p) and w != p:
                    cands[w] = max(cands.get(w, 0), 4 + self._score(w, 0, c))
        # unigram completions
        if len(p) <= PREFIX_CACHE_LEN:
            pool = self.prefix_top.get(p, [])
        else:
            lo = bisect.bisect_left(self.sorted_words, p)
            hi = bisect.bisect_left(self.sorted_words, p + "￿")
            pool = heapq.nlargest(PREFIX_CACHE_K, self.sorted_words[lo:hi], key=self.freq.__getitem__)
        for w in pool:
            if w != p:
                s = self._score(w, self.freq[w], self.user_words.get(w, 0))
                cands[w] = max(cands.get(w, 0), s)
        for w, c in self.user_words.items():
            if w.startswith(p) and w != p and c >= LEARN_THRESHOLD:
                s = self._score(w, self.freq.get(w, 0), c)
                cands[w] = max(cands.get(w, 0), s)
        return [w for w, _ in sorted(cands.items(), key=lambda t: -t[1])[:k]]

    def correct(self, word: str, k: int = 3, prev: str | None = None) -> list[tuple[str, int, int]]:
        """Spelling candidates as (term, distance, count), best first."""
        w = word.lower()
        if w in CONTRACTIONS:
            return [(CONTRACTIONS[w], 0, 10**9)]
        max_d = 1 if len(w) <= 4 else 2
        res = self.sym.lookup(w, Verbosity.CLOSEST, max_edit_distance=max_d,
                              transfer_casing=False)
        out = [(r.term, r.distance, r.count) for r in res if r.term != w]
        # noisy-channel style ranking: corpus frequency x how likely the typo is
        out.sort(key=lambda t: (t[1], -(self._score(t[0], t[2], self.user_words.get(t[0], 0))
                                       + math.log10(typo_likelihood(w, t[0]))
                                       + self._context(prev, t[0]))))
        return out[:k]

    def _context(self, prev: str | None, word: str) -> float:
        """Bonus for candidates that often follow the previous word (bigram)."""
        if not prev:
            return 0.0
        pv = prev.lower()
        c = self.bigram_count(pv, word) + 1000 * self.user_bigrams.get(pv, {}).get(word, 0)
        return 0.5 * math.log10(1 + c)

    def suggest(self, word: str, prev: str | None = None, k: int = 3) -> tuple[str, list[str]]:
        """Suggestions for the word being typed. Returns (mode, words)."""
        if len(word) < 2 or not WORD_RE.match(word.rstrip("'")):
            return "", []
        known = self.is_known(word)
        comps = self.complete(word, prev, k)
        corrs = [] if known else [t for t, _, _ in self.correct(word, k, prev)]
        # A fragment that begins real words (e.g. "algo") is a completion;
        # one that begins none (e.g. "helo", "accomodat") is a misspelling.
        if comps:
            items = comps + [c for c in corrs if c not in comps]
            mode = "complete"
        else:
            items = corrs
            mode = "spelling"
        items = [match_case(word, w) for w in items[:k]]
        return mode, items

    def predict(self, prev: str, prev2: str | None = None, k: int = 3) -> list[str]:
        """Most likely next words after `prev`."""
        pv = prev.lower()
        cands: dict[str, float] = {}
        for w, c in self.bigrams.get(pv, ())[:50]:
            cands[w] = self._score(w, c, 0)
        for w, c in self.user_bigrams.get(pv, {}).items():
            cands[w] = self._score(w, self.bigram_count(pv, w), c) + 1
        return [w for w, _ in sorted(cands.items(), key=lambda t: -t[1])[:k]]

    def bigram_count(self, prev: str, word: str) -> int:
        for w, c in self.bigrams.get(prev, ()):
            if w == word:
                return c
        return 0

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
            if count >= 5000 or self.user_words.get(term, 0) >= LEARN_THRESHOLD:
                return match_case(word, term)
        return None
