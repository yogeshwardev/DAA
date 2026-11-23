"""Tasks B1 and B2 - Instrumented backtracking for k-colouring (cloud service deployment).

Vertices are services, edges are conflicts, colours are server groups 0..k-1.
The search function returns the colouring (or None) and a statistics dict;
printing is done by the report functions only.
"""


# ------------------------------------------------------------ graph helpers
def build_adjacency(n, edges):
    """Adjacency sets; rejects self-loops and out-of-range vertices."""
    adj = [set() for _ in range(n)]
    for u, v in edges:
        if u == v:
            raise ValueError("service %d conflicts with itself - no colouring exists" % u)
        if not (0 <= u < n and 0 <= v < n):
            raise ValueError("edge (%d, %d) uses an unknown service" % (u, v))
        adj[u].add(v)
        adj[v].add(u)
    return adj


def select_input_order(colour, adj):
    """Version 1: first uncoloured vertex in input order."""
    for v in range(len(colour)):
        if colour[v] is None:
            return v
    return None


def select_most_constrained(colour, adj):
    """Version 2 (my rule): the uncoloured vertex with the fewest legal colours
    left (= most distinct colours among its neighbours); ties -> most uncoloured
    neighbours (it will constrain the most others); then lowest index."""
    best, best_key = None, None
    for v in range(len(colour)):
        if colour[v] is not None:
            continue
        used = {colour[u] for u in adj[v] if colour[u] is not None}
        free_neighbours = sum(1 for u in adj[v] if colour[u] is None)
        key = (len(used), free_neighbours, -v)
        if best_key is None or key > best_key:
            best, best_key = v, key
    return best


# ------------------------------------------------------------ backtracking search
def colour_graph(n, edges, k, select=select_input_order, trace=None, names=None):
    """Backtracking k-colouring. Returns (colouring or None, stats)."""
    if k < 0:
        raise ValueError("k must be non-negative")
    adj = build_adjacency(n, edges)
    colour = [None] * n
    stats = {"nodes": 0, "attempts": 0, "rejected": 0, "backtracks": 0, "max_depth": 0}
    label = names or [str(v) for v in range(n)]

    def solve(depth):
        stats["nodes"] += 1                            # one search-tree node
        stats["max_depth"] = max(stats["max_depth"], depth)
        v = select(colour, adj)
        if v is None:
            return True                                # goal: every service coloured
        for c in range(k):                             # candidate server groups
            stats["attempts"] += 1
            clash = [u for u in adj[v] if colour[u] == c]
            if clash:                                  # feasibility test
                stats["rejected"] += 1
                if trace is not None:
                    trace.append("%s%s=G%d reject (%s has G%d)"
                                 % ("  " * depth, label[v], c, label[clash[0]], c))
                continue
            colour[v] = c                              # assign
            if trace is not None:
                trace.append("%s%s=G%d ok" % ("  " * depth, label[v], c))
            if solve(depth + 1):                       # explore
                return True
            colour[v] = None                           # undo
            stats["backtracks"] += 1
            if trace is not None:
                trace.append("%sbacktrack: undo %s=G%d" % ("  " * depth, label[v], c))
        return False                                   # every group failed

    found = solve(0)
    return (list(colour) if found else None), stats


def is_valid_colouring(n, edges, k, colouring):
    return (colouring is not None and len(colouring) == n
            and all(0 <= c < k for c in colouring)
            and all(colouring[u] != colouring[v] for u, v in edges))


# ------------------------------------------------------------ test graphs
def cycle(n):
    return [(i, (i + 1) % n) for i in range(n)]


def wheel(rim):
    """Hub 0 joined to a cycle 1..rim; odd rim -> needs 4 colours."""
    return [(0, i) for i in range(1, rim + 1)] + [(i, i % rim + 1) for i in range(1, rim + 1)]


PETERSEN = ([(i, (i + 1) % 5) for i in range(5)] + [(i, i + 5) for i in range(5)]
            + [(5 + i, 5 + (i + 2) % 5) for i in range(5)])
TRACE_GRAPH = (5, [(0, 1), (0, 3), (1, 3), (1, 4), (2, 4), (3, 4)], 3,
               ["A", "B", "C", "D", "E"])


def random_graph(n, p, seed):
    """Reproducible random conflict graph (each pair conflicts with probability p)."""
    import random
    rng = random.Random(seed * 7 + n)
    return [(a, b) for a in range(n) for b in range(a + 1, n) if rng.random() < p]


def wheel_hub_last(rim):
    return [(i, (i + 1) % rim) for i in range(rim)] + [(rim, i) for i in range(rim)]
# B2: same 12 vertices, same k = 3
GRAPH_A = (12, [(0, 1), (2, 3), (4, 5), (6, 7), (8, 9), (8, 10), (9, 10), (9, 11), (10, 11)])
GRAPH_B = (12, [(0, 1), (2, 3), (4, 5), (6, 7), (8, 9), (8, 10), (8, 11), (9, 10), (9, 11), (10, 11)])


# ------------------------------------------------------------ reporting
def show_stats(name, colouring, s):
    if colouring is None:
        result = "NOT colourable"
    else:
        result = "colouring " + ("".join(str(c) for c in colouring) or "(empty)")
    print("  %-22s nodes=%-6d try=%-6d rej=%-6d back=%-6d depth=%-3d %s"
          % (name, s["nodes"], s["attempts"], s["rejected"], s["backtracks"], s["max_depth"], result))


def validation():
    print("B1.1 Validation (Version 1, input order)")
    tests = [("C5 cycle, k=3", 5, cycle(5), 3, True),
             ("Petersen, k=3", 10, PETERSEN, 3, True),
             ("odd wheel W5, k=3", 6, wheel(5), 3, False),
             ("K4, k=3", 4, [(a, b) for a in range(4) for b in range(a + 1, 4)], 3, False),
             ("boundary: no services", 0, [], 2, True),
             ("boundary: 1 service, k=1", 1, [], 1, True),
             ("boundary: 1 edge, k=1", 2, [(0, 1)], 1, False),
             ("boundary: k=0", 1, [], 0, False)]
    for name, n, edges, k, expected in tests:
        colouring, s = colour_graph(n, edges, k)
        ok = (colouring is not None) == expected and (colouring is None or
                                                      is_valid_colouring(n, edges, k, colouring))
        print("  [%s] %s" % ("PASS" if ok else "FAIL", name))
        show_stats("", colouring, s)
    try:
        colour_graph(2, [(1, 1)], 3)
    except ValueError as err:
        print("  [PASS] invalid input rejected:", err)


def compare_orders():
    print("B1.3/B1.4 Version 1 (input order) vs Version 2 (most constrained)")
    graphs = [("Petersen k=3", 10, PETERSEN, 3),
              ("W7 hub first k=3", 8, wheel(7), 3),
              ("W7 hub last k=3", 8, wheel_hub_last(7), 3),
              ("R1 n=20 p=.25 k=3", 20, random_graph(20, 0.25, 1), 3),
              ("R2 n=20 p=.30 k=4", 20, random_graph(20, 0.30, 4), 4),
              ("R3 n=25 p=.20 k=3", 25, random_graph(25, 0.20, 1), 3),
              ("R4 n=20 p=.25 k=3", 20, random_graph(20, 0.25, 0), 3),
              ("Graph A k=3", *GRAPH_A, 3)]
    print("  %-18s %-3s %7s %7s %7s %7s  %s" % ("graph", "ver", "nodes", "tries",
                                              "reject", "backtr", "result"))
    for name, n, edges, k in graphs:
        for label, rule in (("V1", select_input_order), ("V2", select_most_constrained)):
            colouring, s = colour_graph(n, edges, k, rule)
            print("  %-18s %-3s %7d %7d %7d %7d  %s" % (name if label == "V1" else "", label,
                  s["nodes"], s["attempts"], s["rejected"], s["backtracks"],
                  "colourable" if colouring is not None else "no colouring"))


def adversarial():
    print("B2 Same size (12 services, k=3), different structure")
    for name, (n, edges) in (("Graph A", GRAPH_A), ("Graph B", GRAPH_B)):
        colouring, s = colour_graph(n, edges, 3)
        print("  %s: %d edges" % (name, len(edges)))
        show_stats("V1 input order", colouring, s)
    n, edges = GRAPH_B
    moved = [((u + 4) % 12, (v + 4) % 12) for u, v in edges]   # K4 becomes vertices 0..3
    colouring, s = colour_graph(n, moved, 3)
    print("  Graph B relabelled so the K4 comes first:")
    show_stats("V1 input order", colouring, s)
    colouring, s = colour_graph(n, edges, 3, select_most_constrained)
    print("  Graph B with Version 2 ordering:")
    show_stats("V2 constrained", colouring, s)


def small_trace():
    n, edges, k, names = TRACE_GRAPH
    print("A1.5 trace graph: A-B A-D B-D B-E C-E D-E, k=3")
    trace = []
    colouring, s = colour_graph(n, edges, k, trace=trace, names=names)
    for line in trace:
        print("  " + line)
    show_stats("result", colouring, s)


def main(part="ALL"):
    if part in ("A", "ALL"):
        small_trace()
    if part in ("B", "ALL"):
        validation()
    if part in ("C", "ALL"):
        compare_orders()
    if part in ("D", "ALL"):
        adversarial()


if __name__ == "__main__":
    main("ALL")
