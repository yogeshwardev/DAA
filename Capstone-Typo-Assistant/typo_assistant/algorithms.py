"""Core DAA algorithms for the Autocomplete and Spell-Suggestion Engine.

Module 1 - Vocabulary loading & Trie construction      (N D Yogeshwar)
    Trie with insert / search / starts_with, O(L) per operation.
Module 2 - Prefix autocomplete with a top-k min-heap     (P Harthik)
    Walk to the prefix node in O(L), traverse its subtree and keep the k most
    frequent words in a min-heap of size k: O(L + S log k), S = subtree size.
    Subtree-max pruning skips branches that cannot beat the heap minimum.
Module 3 - Spell suggestion with edit-distance DP and a BK-tree (S. Srinath)
    Levenshtein distance by dynamic programming, O(m x n) per pair.
    Brute force compares the query with every word: O(N x m x n).
    A BK-tree uses the triangle inequality to visit only children whose edge
    label lies in [dist - d, dist + d], so far fewer DP tables are computed.

Every structure counts its work (nodes visited, DP cells / comparisons) so
the benchmarks can report measured numbers instead of claims.
"""
from __future__ import annotations

import heapq
import sys


# ======================================================================
# Module 1: Trie
# ======================================================================
class TrieNode:
    __slots__ = ("children", "freq", "best")

    def __init__(self):
        self.children: dict[str, TrieNode] = {}
        self.freq = 0          # > 0 marks the end of a word
        self.best = 0          # max word frequency anywhere in this subtree


class Trie:
    """Prefix tree over the vocabulary; each word-end node stores frequency."""

    def __init__(self):
        self.root = TrieNode()
        self.words = 0
        self.nodes = 1
        self.visited = 0       # nodes touched by the last query (for benchmarks)

    def insert(self, word: str, freq: int = 1) -> None:
        """O(L): walk/create one node per character."""
        node = self.root
        node.best = max(node.best, freq)
        for ch in word:
            nxt = node.children.get(ch)
            if nxt is None:
                nxt = TrieNode()
                node.children[ch] = nxt
                self.nodes += 1
            node = nxt
            if freq > node.best:
                node.best = freq
        if node.freq == 0:
            self.words += 1
        node.freq = max(node.freq, freq)

    def _find(self, prefix: str) -> TrieNode | None:
        node = self.root
        for ch in prefix:
            node = node.children.get(ch)
            if node is None:
                return None
        return node

    def search(self, word: str) -> bool:
        """O(L): is `word` a complete vocabulary word?"""
        node = self._find(word)
        return node is not None and node.freq > 0

    def frequency(self, word: str) -> int:
        node = self._find(word)
        return node.freq if node else 0

    def starts_with(self, prefix: str) -> bool:
        """O(L): does any word begin with `prefix`?"""
        return self._find(prefix) is not None

    # ------------------------------------------------------------------
    # Module 2: top-k completion with a min-heap of size k
    # ------------------------------------------------------------------
    def top_k(self, prefix: str, k: int = 5, prune: bool = True) -> list[tuple[str, int]]:
        """k most frequent words starting with `prefix`, best first.

        heap holds (freq, word) and never grows past k, so each push/pop is
        O(log k). With `prune`, a subtree whose best frequency cannot beat the
        current heap minimum is skipped entirely (branch and bound).
        """
        self.visited = 0
        start = self._find(prefix)
        if start is None:
            return []
        heap: list[tuple[int, str]] = []
        stack = [(start, prefix)]
        while stack:
            node, word = stack.pop()
            self.visited += 1
            if prune and len(heap) == k and node.best <= heap[0][0]:
                continue                       # nothing below can enter the top k
            if node.freq:
                if len(heap) < k:
                    heapq.heappush(heap, (node.freq, word))
                elif node.freq > heap[0][0]:
                    heapq.heapreplace(heap, (node.freq, word))
            # visit the most promising child last so it is popped first
            for ch, child in sorted(node.children.items(), key=lambda t: t[1].best):
                stack.append((child, word + ch))
        return [(w, f) for f, w in sorted(heap, reverse=True)]

    def memory_bytes(self) -> int:
        """Approximate memory of all nodes (objects + child dicts)."""
        total, stack = 0, [self.root]
        while stack:
            n = stack.pop()
            total += sys.getsizeof(n) + sys.getsizeof(n.children)
            stack.extend(n.children.values())
        return total


# ======================================================================
# Module 3a: edit distance by dynamic programming
# ======================================================================
def levenshtein_table(a: str, b: str) -> list[list[int]]:
    """Full (m+1) x (n+1) DP table; D[i][j] = distance of a[:i] and b[:j].

    D[i][j] = min(D[i-1][j] + 1,            # delete a[i-1]
                  D[i][j-1] + 1,            # insert b[j-1]
                  D[i-1][j-1] + (a[i-1] != b[j-1]))   # match / substitute
    """
    m, n = len(a), len(b)
    D = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        D[i][0] = i
    for j in range(n + 1):
        D[0][j] = j
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            D[i][j] = min(D[i - 1][j] + 1, D[i][j - 1] + 1,
                          D[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
    return D


def levenshtein(a: str, b: str) -> int:
    """O(m x n) time, O(n) space: only two DP rows are kept."""
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def levenshtein_bounded(a: str, b: str, limit: int) -> int:
    """Same DP, but stops as soon as every cell in a row exceeds `limit`.

    Returns limit + 1 when the true distance is larger. This early exit makes
    brute force and BK-tree verification much cheaper in practice.
    """
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        best = i
        for j, cb in enumerate(b, 1):
            v = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            cur.append(v)
            if v < best:
                best = v
        if best > limit:
            return limit + 1
        prev = cur
    return prev[-1] if prev[-1] <= limit else limit + 1


def levenshtein_bitparallel(a: str, b: str) -> int:
    """Myers' / Hyyrö's bit-parallel form of the same Levenshtein DP.

    One DP column of the pattern `a` is packed into the bits of an integer as
    vertical +1/-1 deltas (pv / mv). Each text character updates the whole
    column with a constant number of bitwise operations, so a pair costs
    O(ceil(m / w) * n) word operations instead of m * n cell updates. Python's
    big integers make w unbounded. Returns exactly levenshtein(a, b).
    """
    m = len(a)
    if m == 0:
        return len(b)
    if not b:
        return m
    peq: dict[str, int] = {}
    for i, c in enumerate(a):
        peq[c] = peq.get(c, 0) | (1 << i)
    mask = (1 << m) - 1
    last = 1 << (m - 1)
    pv, mv, score = mask, 0, m
    for c in b:
        eq = peq.get(c, 0)
        xv = eq | mv
        xh = (((eq & pv) + pv) ^ pv) | eq
        ph = (mv | ~(xh | pv)) & mask
        mh = pv & xh & mask
        if ph & last:
            score += 1
        elif mh & last:
            score -= 1
        ph = ((ph << 1) | 1) & mask
        mh = (mh << 1) & mask
        pv = (mh | ~(xv | ph)) & mask
        mv = ph & xv
    return score


def damerau_osa(a: str, b: str) -> int:
    """Levenshtein plus adjacent transposition (optimal string alignment).

    Used only to rank candidates: 'teh' -> 'the' is 1 edit here, 2 in plain
    Levenshtein, which matches how people actually mistype.
    """
    m, n = len(a), len(b)
    D = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        D[i][0] = i
    for j in range(n + 1):
        D[0][j] = j
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            cost = a[i - 1] != b[j - 1]
            D[i][j] = min(D[i - 1][j] + 1, D[i][j - 1] + 1, D[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                D[i][j] = min(D[i][j], D[i - 2][j - 2] + 1)
    return D[m][n]


# ======================================================================
# Module 3b: brute force vs BK-tree
# ======================================================================
def brute_force_search(words, query: str, d: int) -> tuple[list[tuple[str, int]], int]:
    """Compare `query` with every vocabulary word. Returns (matches, DP runs)."""
    out, runs = [], 0
    for w in words:
        runs += 1
        dist = levenshtein(query, w)
        if dist <= d:
            out.append((w, dist))
    return out, runs


class BKTree:
    """Burkhard-Keller tree over the Levenshtein metric.

    Each child edge is labelled with its distance to the parent word. For a
    query at distance `dist` from a node, the triangle inequality guarantees
    every match lies under an edge labelled within [dist - d, dist + d], so
    all other subtrees are skipped.
    """

    __slots__ = ("root", "size", "comparisons", "metric")

    def __init__(self, words=(), metric=None):
        self.root = None          # [word, {distance: child}]
        self.size = 0
        self.comparisons = 0
        self.metric = metric or levenshtein   # any exact Levenshtein implementation
        for w in words:
            self.add(w)

    def add(self, word: str) -> None:
        if self.root is None:
            self.root = [word, {}]
            self.size = 1
            return
        node = self.root
        while True:
            dist = self.metric(word, node[0])
            if dist == 0:
                return                          # duplicate
            child = node[1].get(dist)
            if child is None:
                node[1][dist] = [word, {}]
                self.size += 1
                return
            node = child

    def search(self, query: str, d: int, bounded: bool = True) -> list[tuple[str, int]]:
        """All words within distance d of `query`, nearest first.

        With `bounded`, each node's DP stops early once the distance exceeds
        (largest child edge + d): beyond that no child can be in range and
        the node itself is not a match, so the exact value is not needed.
        """
        self.comparisons = 0
        if self.root is None:
            return []
        out, stack = [], [self.root]
        while stack:
            word, children = stack.pop()
            if bounded and self.metric is levenshtein:
                limit = (max(children) if children else 0) + d
                dist = levenshtein_bounded(query, word, limit)
            else:
                dist = self.metric(query, word)
            self.comparisons += 1
            if dist <= d:
                out.append((word, dist))
            lo, hi = dist - d, dist + d
            for edge, child in children.items():
                if lo <= edge <= hi:
                    stack.append(child)
        out.sort(key=lambda t: t[1])
        return out

    def depth(self) -> int:
        best, stack = 0, [(self.root, 1)] if self.root else []
        while stack:
            node, dpt = stack.pop()
            best = max(best, dpt)
            stack.extend((c, dpt + 1) for c in node[1].values())
        return best
