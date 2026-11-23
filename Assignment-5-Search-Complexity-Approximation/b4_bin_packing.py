"""Task B4 - Bin packing of cloud workloads onto servers of equal capacity.

Production strategy: Best Fit Decreasing (BFD).
  Sort workloads from largest to smallest; place each one on the open server
  with the LEAST remaining capacity that can still hold it; open a new server
  only if none can. The open servers are kept in a list sorted by remaining
  capacity, so the best server is found by binary search.
An exact backtracking packer is used only to judge the heuristic on small inputs.
"""
import bisect
import math
import random
import time


# ------------------------------------------------------------ algorithms
def best_fit_decreasing(demands, capacity, counter=None):
    """demands: list of (workload_id, demand). Returns list of servers,
    each a dict {"items": [...], "free": remaining}."""
    for wid, d in demands:
        if not 0 < d <= capacity:
            raise ValueError("workload %s demand %s outside (0, %s]" % (wid, d, capacity))
    servers = []
    by_free = []                                    # sorted list of (free, server index)
    for wid, d in sorted(demands, key=lambda x: (-x[1], str(x[0]))):
        pos = bisect.bisect_left(by_free, (d, -1))  # first server with free >= d
        if counter is not None:
            counter["searches"] += 1
            counter["compares"] += max(1, math.ceil(math.log2(len(by_free) + 1)))
        if pos < len(by_free):
            free, idx = by_free.pop(pos)
        else:
            servers.append({"items": [], "free": capacity})
            idx, free = len(servers) - 1, capacity
        servers[idx]["items"].append((wid, d))
        servers[idx]["free"] = free - d
        bisect.insort(by_free, (free - d, idx))
    return servers


def exact_min_servers(demands, capacity, counter=None):
    """Backtracking: place items (largest first) into existing servers or one
    new server; prune when servers used >= best found or >= lower bound reached."""
    sizes = sorted((d for _, d in demands), reverse=True)
    lower = math.ceil(sum(sizes) / capacity)
    best = [len(sizes)]
    loads = []

    def place(i):
        if counter is not None:
            counter["nodes"] += 1
        if len(loads) >= best[0]:
            return                                  # cannot beat the best
        if i == len(sizes):
            best[0] = len(loads)
            return
        tried = set()
        for b in range(len(loads)):                 # existing servers
            if loads[b] + sizes[i] <= capacity and loads[b] not in tried:
                tried.add(loads[b])                 # equal loads are symmetric
                loads[b] += sizes[i]
                place(i + 1)
                loads[b] -= sizes[i]
                if best[0] == lower:
                    return
        loads.append(sizes[i])                      # a new server
        place(i + 1)
        loads.pop()

    place(0)
    return best[0], lower


# ------------------------------------------------------------ reporting
def show_allocation(servers, capacity):
    for k, s in enumerate(servers, 1):
        items = ", ".join("%s:%d" % w for w in s["items"])
        print("  server %-2d used %3d  free %3d | %s" % (k, capacity - s["free"], s["free"], items))
    print("  servers used = %d" % len(servers))


CAPACITY = 100
JOBS = [("W1", 62), ("W2", 45), ("W3", 38), ("W4", 30), ("W5", 27), ("W6", 55),
        ("W7", 18), ("W8", 12), ("W9", 70), ("W10", 25), ("W11", 33), ("W12", 9)]
TRAP = [("T1", 5), ("T2", 4), ("T3", 4), ("T4", 3), ("T5", 2), ("T6", 2)]


def main(part="ALL"):
    if part in ("A", "ALL"):
        print("B4.1 Best Fit Decreasing, capacity %d" % CAPACITY)
        print("  demands:", ", ".join("%s:%d" % j for j in JOBS))
        servers = best_fit_decreasing(JOBS, CAPACITY)
        show_allocation(servers, CAPACITY)
        best, lower = exact_min_servers(JOBS, CAPACITY)
        print("  exact minimum = %d (lower bound ceil(%d/%d) = %d)"
              % (best, sum(d for _, d in JOBS), CAPACITY, lower))
    if part in ("B", "ALL"):
        print("B4.2 Challenge: capacity 10, demands 5 4 4 3 2 2 (total 20)")
        servers = best_fit_decreasing(TRAP, 10)
        show_allocation(servers, 10)
        best, lower = exact_min_servers(TRAP, 10)
        print("  exact minimum = %d servers: {5,3,2} and {4,4,2}" % best)
        worse, trials, nodes_by_n = 0, 300, {}
        rng = random.Random(9)
        for t in range(trials):
            n = rng.randint(6, 12)
            jobs = [("J%d" % i, rng.randint(10, 70)) for i in range(n)]
            c = {"nodes": 0}
            opt, _ = exact_min_servers(jobs, 100, c)
            worse += len(best_fit_decreasing(jobs, 100)) > opt
        print("  300 random small inputs: BFD used an extra server in %d" % worse)
    if part in ("C", "ALL"):
        print("B4.3 Scale: exact search effort vs BFD (demands 30..45, capacity 100)")
        rng = random.Random(4)
        print("  %5s %12s %8s %8s %8s" % ("n", "exact nodes", "lower bd", "exact", "BFD"))
        for n in (8, 10, 12, 14, 16, 18):
            jobs = [("J%d" % i, rng.randint(30, 45)) for i in range(n)]
            c = {"nodes": 0}
            opt, lower = exact_min_servers(jobs, 100, c)
            print("  %5d %12d %8d %8d %8d" % (n, c["nodes"], lower, opt,
                                             len(best_fit_decreasing(jobs, 100))))
        print("  BFD at production scale (demands 1..70):")
        print("  %6s %8s %9s %9s %10s" % ("n", "BFD", "lower bd", "compares", "time(s)"))
        for n in (1000, 10000, 50000):
            jobs = [("J%d" % i, rng.randint(1, 70)) for i in range(n)]
            c = {"searches": 0, "compares": 0}
            t0 = time.perf_counter()
            servers = best_fit_decreasing(jobs, 100, c)
            dt = time.perf_counter() - t0
            lower = math.ceil(sum(d for _, d in jobs) / 100)
            print("  %6d %8d %9d %9d %10.3f" % (n, len(servers), lower, c["compares"], dt))


if __name__ == "__main__":
    main("ALL")
