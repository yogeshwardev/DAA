"""Task B3 - Emergency-service set cover: exact search vs greedy approximation.

Zones are numbered 1..n. Each candidate centre serves a set of zones.
Exact: try all combinations of r centres for r = 1, 2, ... and stop at the
first r that covers every zone (so r is the minimum).
Greedy: repeatedly pick the centre covering the most uncovered zones.
"""
import itertools
import random


# ------------------------------------------------------------ algorithms
def check_instance(zones, centres):
    covered = set().union(*centres.values()) if centres else set()
    missing = set(zones) - covered
    if missing:
        raise ValueError("zones %s are not served by any centre" % sorted(missing))


def exact_cover(zones, centres):
    """Minimum cover by increasing-size enumeration. Returns (cover, stats)."""
    check_instance(zones, centres)
    names = sorted(centres)
    target = set(zones)
    stats = {"combinations": 0, "set_ops": 0}
    for r in range(len(names) + 1):
        for combo in itertools.combinations(names, r):
            stats["combinations"] += 1
            covered = set()
            for c in combo:
                covered |= centres[c]
                stats["set_ops"] += 1
            if covered >= target:
                return list(combo), stats
    return None, stats


def greedy_cover(zones, centres, log=None):
    """Greedy: largest number of currently uncovered zones; ties -> name order."""
    check_instance(zones, centres)
    uncovered = set(zones)
    selected = []
    stats = {"rounds": 0, "evaluations": 0}
    while uncovered:                                   # terminate when all covered
        stats["rounds"] += 1
        best, best_gain = None, 0
        for name in sorted(centres):                   # selection criterion
            if name in selected:
                continue
            stats["evaluations"] += 1
            gain = len(centres[name] & uncovered)
            if gain > best_gain:
                best, best_gain = name, gain
        selected.append(best)                          # state update
        uncovered -= centres[best]
        if log is not None:
            log.append("pick %s (+%d new) uncovered=%s"
                       % (best, best_gain, sorted(uncovered) if uncovered else "none"))
    return selected, stats


def random_instance(n_zones, n_centres, seed):
    rng = random.Random(seed)
    zones = list(range(1, n_zones + 1))
    centres = {"E%02d" % (i + 1): set(rng.sample(zones, rng.randint(3, 6)))
               for i in range(n_centres)}
    for z in zones:                                    # guarantee feasibility
        if not any(z in s for s in centres.values()):
            centres[rng.choice(sorted(centres))].add(z)
    return zones, centres


# ------------------------------------------------------------ test instances
CITY = (list(range(1, 11)),
        {"E1": {1, 2, 3, 4}, "E2": {3, 5, 6}, "E3": {4, 7, 8}, "E4": {5, 6, 9, 10},
         "E5": {1, 7}, "E6": {2, 8, 9}, "E7": {6, 10}, "E8": {1, 2, 5, 8}})
SMALL_2 = (list(range(1, 9)),
           {"A": {1, 2, 3}, "B": {3, 4, 5}, "C": {5, 6, 7}, "D": {7, 8, 1},
            "E": {2, 4, 6, 8}})
SMALL_3 = (list(range(1, 13)),
           {"P": {1, 2, 3, 4, 5, 6}, "Q": {7, 8, 9, 10, 11, 12},
            "R": {1, 2, 3, 7, 8, 9, 10}, "S": {4, 5, 11}, "T": {6, 12}})
COUNTER = (list(range(1, 7)),
           {"X": {1, 2, 3}, "Y": {4, 5, 6}, "G": {1, 2, 4, 5}})


# ------------------------------------------------------------ reporting
def show_instance(name, zones, centres):
    print("  %s: zones 1..%d" % (name, len(zones)))
    print("    " + "  ".join("%s%s" % (c, sorted(s)) for c, s in sorted(centres.items())))


def main(part="ALL"):
    if part in ("A", "ALL"):
        print("B3.1 Small instances")
        print("  %-9s %-14s %-14s %s" % ("instance", "exact", "greedy", "same size?"))
        for name, (zones, centres) in (("1 city", CITY), ("2 ring", SMALL_2), ("3 split", SMALL_3)):
            ex, _ = exact_cover(zones, centres)
            gr, _ = greedy_cover(zones, centres)
            print("  %-9s %d %-12s %d %-12s %s" % (name, len(ex), ex, len(gr), gr,
                                                   "yes" if len(ex) == len(gr) else "NO"))
        for name, inst in (("1", CITY), ("2", SMALL_2), ("3", SMALL_3)):
            show_instance("instance " + name, *inst)
    if part in ("B", "ALL"):
        print("B3.2 Counterexample")
        zones, centres = COUNTER
        show_instance("counter", zones, centres)
        log = []
        gr, _ = greedy_cover(zones, centres, log)
        for line in log:
            print("    greedy: " + line)
        ex, st = exact_cover(zones, centres)
        print("  greedy cover %s (%d centres), exact cover %s (%d centres)" % (gr, len(gr), ex, len(ex)))
        trace = []
        greedy_cover(*SMALL_3, log=trace)
        print("  instance 3 greedy trace:")
        for line in trace:
            print("    " + line)
    if part in ("C", "ALL"):
        print("B3.3 Growing instances (random, seed fixed)")
        print("  %6s %7s | %12s %10s | %8s | %5s %6s" % ("zones", "centres", "exact combos",
              "exact ops", "greedy ev", "exact", "greedy"))
        for n, m, seed in ((15, 8, 1), (25, 12, 2), (35, 16, 3), (45, 20, 4)):
            zones, centres = random_instance(n, m, seed)
            ex, se = exact_cover(zones, centres)
            gr, sg = greedy_cover(zones, centres)
            print("  %6d %7d | %12d %10d | %8d | %5d %6d" % (n, m, se["combinations"], se["set_ops"],
                  sg["evaluations"], len(ex), len(gr)))
        print("  full search space 2^m: m=8 -> %d, m=20 -> %d, m=60 -> %.1e"
              % (2 ** 8, 2 ** 20, 2.0 ** 60))
        worse, total, worst = 0, 300, 1.0
        for seed in range(total):
            zones, centres = random_instance(12, 8, 1000 + seed)
            ex, _ = exact_cover(zones, centres)
            gr, _ = greedy_cover(zones, centres)
            worse += len(gr) > len(ex)
            worst = max(worst, len(gr) / len(ex))
        print("  300 random small instances: greedy larger in %d (%.0f%%), worst ratio %.2f"
              % (worse, 100 * worse / total, worst))


if __name__ == "__main__":
    main("ALL")
