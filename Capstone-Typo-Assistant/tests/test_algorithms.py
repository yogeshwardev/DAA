"""Correctness of the three capstone modules against brute-force references."""
import random
import unittest

from typo_assistant.algorithms import (BKTree, Trie, brute_force_search, damerau_osa,
                                       levenshtein, levenshtein_bitparallel,
                                       levenshtein_bounded, levenshtein_table)

random.seed(7)
ALPHA = "abcdefg"


def rand_word(lo=1, hi=9):
    return "".join(random.choice(ALPHA) for _ in range(random.randint(lo, hi)))


VOCAB = {}
while len(VOCAB) < 3000:
    VOCAB[rand_word()] = random.randint(1, 10**6)


class TrieTest(unittest.TestCase):          # Module 1
    @classmethod
    def setUpClass(cls):
        cls.t = Trie()
        for w, f in VOCAB.items():
            cls.t.insert(w, f)

    def test_counts(self):
        self.assertEqual(self.t.words, len(VOCAB))
        self.assertGreater(self.t.nodes, len(VOCAB))

    def test_search_and_prefix(self):
        for w in list(VOCAB)[:500]:
            self.assertTrue(self.t.search(w))
            self.assertEqual(self.t.frequency(w), VOCAB[w])
            self.assertTrue(self.t.starts_with(w[:1]))
        self.assertFalse(self.t.search("zzz"))
        self.assertFalse(self.t.starts_with("z"))

    def test_prefix_is_not_a_word_unless_inserted(self):
        t = Trie()
        t.insert("algorithm", 5)
        self.assertFalse(t.search("algo"))
        self.assertTrue(t.starts_with("algo"))


class TopKTest(unittest.TestCase):          # Module 2
    @classmethod
    def setUpClass(cls):
        cls.t = Trie()
        for w, f in VOCAB.items():
            cls.t.insert(w, f)

    def reference(self, prefix, k):
        hits = [(w, f) for w, f in VOCAB.items() if w.startswith(prefix)]
        return sorted(hits, key=lambda x: (-x[1], x[0]))[:k]

    def test_matches_sorting_reference(self):
        for prefix in ["a", "b", "ab", "abc", "gfe", "c", "dd"]:
            for k in (1, 5, 10):
                got = self.t.top_k(prefix, k)
                want = self.reference(prefix, k)
                self.assertEqual([f for _, f in got], [f for _, f in want], (prefix, k))

    def test_pruning_gives_same_answer_with_less_work(self):
        full = self.t.top_k("a", 5, prune=False)
        full_nodes = self.t.visited
        pruned = self.t.top_k("a", 5, prune=True)
        self.assertEqual(full, pruned)
        self.assertLess(self.t.visited, full_nodes)

    def test_missing_prefix(self):
        self.assertEqual(self.t.top_k("zz", 5), [])


class EditDistanceTest(unittest.TestCase):  # Module 3a
    def test_known_values(self):
        self.assertEqual(levenshtein("kitten", "sitting"), 3)
        self.assertEqual(levenshtein("", "abc"), 3)
        self.assertEqual(levenshtein("flaw", "lawn"), 2)
        self.assertEqual(levenshtein("teh", "the"), 2)
        self.assertEqual(damerau_osa("teh", "the"), 1)

    def test_all_implementations_agree(self):
        for _ in range(3000):
            a, b = rand_word(0, 11), rand_word(0, 11)
            d = levenshtein(a, b)
            self.assertEqual(levenshtein_table(a, b)[-1][-1], d)
            self.assertEqual(levenshtein_bitparallel(a, b), d)
            for lim in (0, 1, 2, 3):
                self.assertEqual(levenshtein_bounded(a, b, lim), d if d <= lim else lim + 1)

    def test_table_base_cases(self):
        t = levenshtein_table("abc", "ab")
        self.assertEqual([row[0] for row in t], [0, 1, 2, 3])
        self.assertEqual(t[0], [0, 1, 2])


class BKTreeTest(unittest.TestCase):        # Module 3b
    @classmethod
    def setUpClass(cls):
        cls.words = list(VOCAB)
        cls.trees = [BKTree(cls.words), BKTree(cls.words, metric=levenshtein_bitparallel)]

    def test_same_results_as_brute_force(self):
        for _ in range(60):
            q = rand_word(2, 9)
            for d in (1, 2):
                want, runs = brute_force_search(self.words, q, d)
                self.assertEqual(runs, len(self.words))
                for tree in self.trees:
                    got = tree.search(q, d)
                    self.assertEqual(sorted(got), sorted(want), (q, d))
                    self.assertLessEqual(tree.comparisons, len(self.words))

    def test_unbounded_search_agrees(self):
        q = "abcab"
        self.assertEqual(sorted(self.trees[0].search(q, 2, bounded=False)),
                         sorted(self.trees[0].search(q, 2, bounded=True)))

    def test_duplicates_ignored(self):
        t = BKTree(["cat", "cat", "cart"])
        self.assertEqual(t.size, 2)


if __name__ == "__main__":
    unittest.main()
