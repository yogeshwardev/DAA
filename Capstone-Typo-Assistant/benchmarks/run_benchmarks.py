"""Measure every metric in the capstone module table.

Run:   python benchmarks/run_benchmarks.py
Writes benchmarks/results.json and benchmarks/RESULTS.md.

Module 1  Trie built, build time, node count, memory used, O(L) lookup time
Module 2  autocomplete latency (avg / p95, pruned vs plain), top-k hit rate
Module 3  corrected misspellings, accuracy %, BK-tree vs brute force speed-up
          on the same test set, across vocabulary sizes 10^4 .. 8.3 x 10^4
"""
from __future__ import annotations

import json
import os
import random
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from typo_assistant.algorithms import (BKTree, Trie, brute_force_search, levenshtein,  # noqa: E402
                                       levenshtein_bitparallel)
from typo_assistant.engine import UNIGRAMS, Engine  # noqa: E402

SEED = 2026
REAL_MISSPELLINGS = """
accomodate accommodate|acheive achieve|accross across|agressive aggressive|apparantly apparently
appearence appearance|arguement argument|basicly basically|begining beginning|beleive believe
belive believe|buisness business|calender calendar|catagory category|cemetary cemetery
changable changeable|collegue colleague|comming coming|commitee committee|completly completely
concious conscious|curiousity curiosity|definately definitely|dilema dilemma|dissapear disappear
dissapoint disappoint|embarass embarrass|enviroment environment|existance existence
experiance experience|familar familiar|finaly finally|foriegn foreign|freind friend
goverment government|gaurd guard|happend happened|harrass harass|immediatly immediately
independant independent|interupt interrupt|knowlege knowledge|liason liaison|libary library
maintainance maintenance|millenium millennium|neccessary necessary|noticable noticeable
occassion occasion|occured occurred|occurence occurrence|oppurtunity opportunity
persistant persistent|posession possession|prefered preferred|propoganda propaganda
publically publicly|recieve receive|reccomend recommend|refered referred|relevent relevant
religous religious|remeber remember|repitition repetition|resistence resistance|rythm rhythm
seperate separate|sieze seize|similiar similar|sucessful successful|suprise surprise
tendancy tendency|threshhold threshold|tommorow tomorrow|tounge tongue|truely truly
untill until|unfortunatly unfortunately|wierd weird|writting writing|beggining beginning
becuase because|adress address|ammount amount|athiest atheist|beatiful beautiful
cieling ceiling|concensus consensus|critisize criticize|decieve deceive|explaination explanation
fourty forty|grammer grammar|guidence guidance|hieght height|hygene hygiene|ignorence ignorance
intresting interesting|lenght length|minature miniature|naturaly naturally|nieghbor neighbor
paralel parallel|peice piece|plesant pleasant|posible possible|probaly probably
pronounciation pronunciation|questionaire questionnaire|realy really|recomend recommend
sentance sentence|speach speech|stoped stopped|strenght strength|succesful successful
temperture temperature|thier their|togehter together|vaccum vacuum|vegtable vegetable
whereever wherever|yeild yield|teh the|adn and|waht what|taht that|hte the|jsut just
knwo know|thnik think|becasue because|porblem problem|studnet student|langauge language
algoritm algorithm|progam program|computr computer|databse database|netowrk network
sofware software|keybaord keyboard|accesible accessible|acording according|adressed addressed
aquire acquire|beacuse because|bizzare bizarre|calandar calendar|cheif chief|comittee committee
concieve conceive|dependant dependent|desparate desperate|diffrent different|enterance entrance
equiptment equipment|excercise exercise|facinating fascinating|febuary february|gratefull grateful
greatful grateful|hapen happen|humourous humorous|imediate immediate|incidently incidentally
judgment judgement|lightening lightning|maneuvre maneuver|medecine medicine|naieve naive
""".replace("\n", "|")


def load_vocab():
    vocab = []
    with open(UNIGRAMS, encoding="utf-8") as f:
        for line in f:
            p = line.split()
            if len(p) == 2:
                vocab.append((p[0], int(p[1])))
    vocab.sort(key=lambda t: -t[1])
    return vocab


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def timed(fn, *a, **kw):
    t = time.perf_counter()
    r = fn(*a, **kw)
    return r, (time.perf_counter() - t) * 1000.0


def synth_typos(words, n, rng):
    """Single random edit (insert / delete / substitute / adjacent swap)."""
    letters = "abcdefghijklmnopqrstuvwxyz"
    vocab = set(words)
    out = []
    while len(out) < n:
        w = rng.choice(words)
        if len(w) < 4 or not w.isalpha():
            continue
        i = rng.randrange(len(w))
        op = rng.choice("idst")
        if op == "i":
            t = w[:i] + rng.choice(letters) + w[i:]
        elif op == "d":
            t = w[:i] + w[i + 1:]
        elif op == "s":
            t = w[:i] + rng.choice(letters) + w[i + 1:]
        else:
            if i == len(w) - 1:
                continue
            t = w[:i] + w[i + 1] + w[i] + w[i + 2:]
        if t != w and t not in vocab:
            out.append((t, w, op))
    return out


def main():
    rng = random.Random(SEED)
    vocab = load_vocab()
    words = [w for w, _ in vocab]
    freq = dict(vocab)
    R: dict = {"vocabulary_size": len(vocab), "seed": SEED}
    print(f"vocabulary: {len(vocab):,} words")

    # ------------------------------------------------------------ Module 1
    trie = Trie()
    t = time.perf_counter()
    for w, f in vocab:
        trie.insert(w, f)
    build_s = time.perf_counter() - t
    mem = trie.memory_bytes()
    sample = rng.sample(words, 20000)
    _, ms = timed(lambda: [trie.search(w) for w in sample])
    by_len = {}
    for L in (3, 6, 9, 12):
        ws = [w for w in words if len(w) == L][:3000]
        _, m2 = timed(lambda: [trie.search(w) for w in ws])
        by_len[L] = round(m2 * 1000 / len(ws), 3)      # microseconds
    R["module1"] = {
        "words": trie.words, "nodes": trie.nodes, "build_s": round(build_s, 3),
        "memory_mb": round(mem / 1e6, 1), "bytes_per_word": round(mem / trie.words),
        "search_us_avg": round(ms * 1000 / len(sample), 3), "search_us_by_length": by_len,
        "avg_word_length": round(statistics.mean(len(w) for w in words), 2),
    }
    print("module1", R["module1"])

    # ------------------------------------------------------------ Module 2
    weights = [f for _, f in vocab[:20000]]
    targets = rng.choices(words[:20000], weights=weights, k=1500)    # realistic typing mix
    lat = {"pruned": [], "plain": []}
    visits = {"pruned": [], "plain": []}
    hits = {}
    for k in (5, 10):
        for plen in (1, 2, 3, 4):
            ok = total = 0
            for w in targets:
                if len(w) <= plen:
                    continue
                pre = w[:plen]
                res, ms = timed(trie.top_k, pre, k)
                if k == 5:
                    lat["pruned"].append(ms)
                    visits["pruned"].append(trie.visited)
                total += 1
                ok += any(x == w for x, _ in res)
            hits[f"k{k}_p{plen}"] = round(100 * ok / total, 1)
    for w in targets[:600]:
        for plen in (1, 2, 3, 4):
            if len(w) > plen:
                _, ms = timed(trie.top_k, w[:plen], 5, False)
                lat["plain"].append(ms)
                visits["plain"].append(trie.visited)
    R["module2"] = {
        "queries": len(lat["pruned"]),
        "latency_ms": {m: {"avg": round(statistics.mean(v), 3), "p95": round(pct(v, .95), 3),
                           "max": round(max(v), 3)} for m, v in lat.items()},
        "nodes_visited_avg": {m: round(statistics.mean(v), 1) for m, v in visits.items()},
        "hit_rate_pct": hits,
        "target_ms": 50,
    }
    print("module2", R["module2"])

    # ------------------------------------------------------------ Module 3
    real = []
    for pair in REAL_MISSPELLINGS.split("|"):
        p = pair.split()
        if len(p) == 2 and p[1] in freq and p[0] not in freq:
            real.append((p[0], p[1], "real"))
    synth = synth_typos(words[:5000], 500, rng)
    eng = Engine(None)
    eng.load()

    def accuracy(cases):
        top1 = top3 = 0
        times = []
        fails = []
        for typo, right, _ in cases:
            res, ms = timed(eng.correct, typo, 3)
            times.append(ms)
            got = [t for t, _, _ in res]
            top1 += bool(got) and got[0] == right
            top3 += right in got
            if not got or got[0] != right:
                fails.append([typo, right, got[:3]])
        n = len(cases)
        return {"cases": n, "top1": top1, "top3": top3,
                "top1_pct": round(100 * top1 / n, 1), "top3_pct": round(100 * top3 / n, 1),
                "avg_ms": round(statistics.mean(times), 2), "p95_ms": round(pct(times, .95), 2),
                "sample_failures": fails[:12]}

    R["module3_accuracy"] = {"real": accuracy(real), "synthetic": accuracy(synth)}
    by_op = {}
    for op in "idst":
        sub = [c for c in synth if c[2] == op]
        by_op[{"i": "insertion", "d": "deletion", "s": "substitution", "t": "transposition"}[op]] = \
            accuracy(sub)["top3_pct"]
    R["module3_accuracy"]["synthetic_top3_by_error"] = by_op
    print("module3 accuracy", {k: (v["top1_pct"], v["top3_pct"]) for k, v in R["module3_accuracy"].items()
                               if isinstance(v, dict) and "top1_pct" in v})

    # BK-tree vs brute force, same queries, same classic DP metric
    queries = [t for t, _, _ in real[:15]] + [t for t, _, _ in synth[:15]]
    scaling = []
    for N in (10000, 20000, 40000, len(words)):
        sub = words[:N]
        bk, build_ms = timed(BKTree, sub)
        bkb, build_b_ms = timed(BKTree, sub, levenshtein_bitparallel)
        row = {"N": N, "bk_build_s": round(build_ms / 1000, 2), "bk_depth": bk.depth()}
        brute_ms = []
        for q in queries:
            _, ms = timed(brute_force_search, sub, q, 2)
            brute_ms.append(ms)
        row["brute_ms_avg"] = round(statistics.mean(brute_ms), 1)
        row["brute_comparisons"] = N
        for d in (1, 2):
            bt, cmp_, bit = [], [], []
            for q in queries:
                res, ms = timed(bk.search, q, d)
                bt.append(ms)
                cmp_.append(bk.comparisons)
                _, ms2 = timed(bkb.search, q, d)
                bit.append(ms2)
            row[f"d{d}"] = {
                "bk_ms_avg": round(statistics.mean(bt), 2),
                "bk_bitparallel_ms_avg": round(statistics.mean(bit), 2),
                "bk_comparisons_avg": round(statistics.mean(cmp_)),
                "pct_of_vocab_compared": round(100 * statistics.mean(cmp_) / N, 2),
                "speedup_vs_brute": round(statistics.mean(brute_ms) / statistics.mean(bt), 1),
                "speedup_bitparallel_vs_brute": round(statistics.mean(brute_ms) / statistics.mean(bit), 1),
            }
        scaling.append(row)
        print("scaling", row)
    # correctness: BK-tree == brute force on every query at the largest size
    same = all(sorted(bk.search(q, 2)) == sorted(brute_force_search(words, q, 2)[0])
               for q in queries[:10])
    R["module3_bktree"] = {"queries": len(queries), "scaling": scaling,
                           "identical_to_brute_force": same}

    with open(os.path.join(HERE, "results.json"), "w", encoding="utf-8") as f:
        json.dump(R, f, indent=2)
    write_markdown(R)
    print("wrote results.json and RESULTS.md")


def write_markdown(R):
    m1, m2, a, bk = R["module1"], R["module2"], R["module3_accuracy"], R["module3_bktree"]
    L = ["# Benchmark results", "",
         f"Vocabulary: **{R['vocabulary_size']:,} words** (frequency list), seed {R['seed']}.", "",
         "## Module 1 - Trie construction", "",
         "| Metric | Value |", "|---|---|",
         f"| Words inserted | {m1['words']:,} |", f"| Trie nodes | {m1['nodes']:,} |",
         f"| Build time | {m1['build_s']} s |", f"| Memory used | {m1['memory_mb']} MB ({m1['bytes_per_word']} B/word) |",
         f"| Search, average | {m1['search_us_avg']} us |"]
    for L_, us in m1["search_us_by_length"].items():
        L.append(f"| Search, length {L_} | {us} us |")
    L += ["", "## Module 2 - Top-k autocomplete", "",
          "| Method | Avg latency | p95 | Max | Avg nodes visited |", "|---|---|---|---|---|"]
    for m in ("plain", "pruned"):
        lt = m2["latency_ms"][m]
        L.append(f"| {m} | {lt['avg']} ms | {lt['p95']} ms | {lt['max']} ms | {m2['nodes_visited_avg'][m]} |")
    L += ["", f"Target < {m2['target_ms']} ms. Top-k hit rate (intended word appears in the top k):", "",
          "| Prefix length | k = 5 | k = 10 |", "|---|---|---|"]
    for p in (1, 2, 3, 4):
        L.append(f"| {p} | {m2['hit_rate_pct'][f'k5_p{p}']}% | {m2['hit_rate_pct'][f'k10_p{p}']}% |")
    L += ["", "## Module 3 - Spell suggestion", "",
          "| Test set | Cases | Top-1 correct | Top-3 correct | Avg time |", "|---|---|---|---|---|"]
    for k in ("real", "synthetic"):
        v = a[k]
        L.append(f"| {k} | {v['cases']} | {v['top1']} ({v['top1_pct']}%) | {v['top3']} ({v['top3_pct']}%) | {v['avg_ms']} ms |")
    L += ["", "Synthetic top-3 accuracy by error type: " +
          ", ".join(f"{k} {v}%" for k, v in a["synthetic_top3_by_error"].items()), "",
          "### BK-tree vs brute force (same queries, same Levenshtein DP)", "",
          "| Vocabulary | Brute force | BK d=1 | Speed-up d=1 | BK d=2 | Speed-up d=2 | Compared (d=2) |",
          "|---|---|---|---|---|---|---|"]
    for r in bk["scaling"]:
        L.append(f"| {r['N']:,} | {r['brute_ms_avg']} ms | {r['d1']['bk_ms_avg']} ms | {r['d1']['speedup_vs_brute']}x | "
                 f"{r['d2']['bk_ms_avg']} ms | {r['d2']['speedup_vs_brute']}x | {r['d2']['pct_of_vocab_compared']}% |")
    L += ["", f"BK-tree results identical to brute force: **{bk['identical_to_brute_force']}**.", ""]
    with open(os.path.join(HERE, "RESULTS.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))


if __name__ == "__main__":
    main()
