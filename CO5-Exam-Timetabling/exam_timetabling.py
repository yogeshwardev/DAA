"""CO5 - University examination timetabling by backtracking and branch and bound.

Hard constraints
  H1  two clashing courses never share a slot
  H2  each exam sits in one hall with capacity >= its students; one exam per hall per slot
  H3  every exam is scheduled exactly once
Soft constraint
  S1  minimise the number of clashing pairs written on the same day
Algorithm functions return data; the print functions only report it.
"""
import itertools

COURSES = {"C1": 120, "C2": 90, "C3": 110, "C4": 60,
           "C5": 150, "C6": 80, "C7": 40, "C8": 70}
CLASHES = [("C1", "C2"), ("C1", "C3"), ("C2", "C3"), ("C1", "C5"), ("C3", "C5"),
           ("C2", "C4"), ("C4", "C6"), ("C5", "C6"), ("C6", "C7"), ("C7", "C8"),
           ("C3", "C8"), ("C5", "C8"), ("C1", "C6")]
HALLS = [("Hall A", 160), ("Hall B", 120)]
SLOTS = ["S1", "S2", "S3", "S4"]
DAY = {"S1": 1, "S2": 1, "S3": 2, "S4": 2}


def build_conflicts(courses, clashes):
    conflict = {c: set() for c in courses}
    for a, b in clashes:
        conflict[a].add(b)
        conflict[b].add(a)
    return conflict


CONFLICT = build_conflicts(COURSES, CLASHES)


# ------------------------------------------------------------ constraint checks
def assign_halls(exams, halls=HALLS):
    """H2 check for one slot. Largest exam -> largest hall, next -> next.
    Returns {exam: hall} or None if the exams cannot be seated."""
    if len(exams) > len(halls):
        return None
    by_size = sorted(exams, key=lambda e: -COURSES[e])
    by_cap = sorted(halls, key=lambda h: -h[1])
    rooms = {}
    for exam, (hall, cap) in zip(by_size, by_cap):
        if COURSES[exam] > cap:
            return None
        rooms[exam] = hall
    return rooms


def why_rejected(exam, slot, timetable):
    """Return the reason a slot is infeasible for exam, or None if it is fine.
    Order: H1 clash (cheapest, most likely) then hall count, then hall size."""
    in_slot = [e for e, s in timetable.items() if s == slot]
    for other in in_slot:
        if other in CONFLICT[exam]:
            return "clash with %s" % other
    if len(in_slot) >= len(HALLS):
        return "slot full (%s)" % "+".join(in_slot)
    if assign_halls(in_slot + [exam]) is None:
        return "no hall fits %d students" % COURSES[exam]
    return None


def exam_order(courses=COURSES):
    """Most constrained first: degree, then size, then code."""
    return sorted(courses, key=lambda c: (-len(CONFLICT[c]), -COURSES[c], c))


def same_day_penalty(timetable):
    return sum(1 for a, b in CLASHES
               if a in timetable and b in timetable and DAY[timetable[a]] == DAY[timetable[b]])


# ------------------------------------------------------------ backtracking (decision)
def backtrack(order, slots, trace=None):
    """Find one timetable satisfying H1-H3. Returns (timetable or None, stats)."""
    stats = {"nodes": 0, "rejected": 0, "backtracks": 0}
    timetable = {}

    def solve(k, depth):
        if k == len(order):
            return True
        exam = order[k]
        used = max([slots.index(s) for s in timetable.values()], default=-1)
        for idx, slot in enumerate(slots):
            if idx > used + 1:                    # symmetry: empty slots are identical
                break
            stats["nodes"] += 1
            reason = why_rejected(exam, slot, timetable)
            if reason:
                stats["rejected"] += 1
                if trace is not None:
                    trace.append("%s%s -> %s  rejected: %s" % ("  " * depth, exam, slot, reason))
                continue
            timetable[exam] = slot
            if trace is not None:
                trace.append("%s%s -> %s  ok" % ("  " * depth, exam, slot))
            if solve(k + 1, depth + 1):
                return True
            del timetable[exam]                   # undo the failed assignment
            stats["backtracks"] += 1
            if trace is not None:
                trace.append("%sBACKTRACK: undo %s from %s" % ("  " * depth, exam, slot))
        return False

    found = solve(0, 0)
    return (dict(timetable) if found else None), stats


def count_all_assignments_naive(order, slots):
    """Plain backtracking without symmetry breaking or ordering - counts nodes."""
    nodes = 0
    timetable = {}

    def solve(k):
        nonlocal nodes
        if k == len(order):
            return True
        for slot in slots:
            nodes += 1
            if why_rejected(order[k], slot, timetable):
                continue
            timetable[order[k]] = slot
            if solve(k + 1):
                return True
            del timetable[order[k]]
        return False

    solve(0)
    return nodes


def three_colourable(courses):
    """Ignoring halls: can the clash graph alone be coloured with 3 slots?"""
    order = exam_order(courses)
    colour = {}

    def solve(k):
        if k == len(order):
            return True
        for c in range(3):
            if all(colour.get(n) != c for n in CONFLICT[order[k]]):
                colour[order[k]] = c
                if solve(k + 1):
                    return True
                del colour[order[k]]
        return False

    return dict(colour) if solve(0) else None


# ------------------------------------------------------------ branch and bound (soft S1)
def branch_and_bound(order, slots):
    """Minimise same-day clashes subject to H1-H3.
    Bound: the penalty of a partial timetable can only grow, so prune when
    partial penalty >= best penalty found so far.
    Symmetry: swapping the two days or the two slots of a day keeps the
    penalty, so the first exam is fixed to S1 (safe for the soft objective)."""
    best = {"penalty": None, "timetable": None}
    stats = {"nodes": 0, "pruned": 0, "improvements": []}
    timetable = {}

    def solve(k, penalty):
        if best["penalty"] is not None and penalty >= best["penalty"]:
            stats["pruned"] += 1
            return
        if k == len(order):
            best["penalty"], best["timetable"] = penalty, dict(timetable)
            stats["improvements"].append((stats["nodes"], penalty))
            return
        exam = order[k]
        for slot in (slots[:1] if k == 0 else slots):
            stats["nodes"] += 1
            if why_rejected(exam, slot, timetable):
                continue
            added = sum(1 for o in CONFLICT[exam] if o in timetable and DAY[timetable[o]] == DAY[slot])
            timetable[exam] = slot
            solve(k + 1, penalty + added)
            del timetable[exam]

    solve(0, 0)
    return best["timetable"], best["penalty"], stats


_FEASIBLE = {}


def all_feasible_timetables(slots):
    """Exhaustive reference: every slot assignment (4^8) that meets H1-H3."""
    key = tuple(slots)
    if key not in _FEASIBLE:
        names = list(COURSES)
        result = []
        for combo in itertools.product(slots, repeat=len(names)):
            tt = dict(zip(names, combo))
            if verify(tt, slots)[0]:
                result.append(tt)
        _FEASIBLE[key] = result
    return _FEASIBLE[key]


def edge_disjoint_triangles():
    """Greedy set of clash triangles sharing no edge (a lower bound for S1)."""
    chosen, used = [], set()
    for t in itertools.combinations(sorted(COURSES), 3):
        edges = {frozenset(p) for p in itertools.combinations(t, 2)}
        if all(b in CONFLICT[a] for a, b in itertools.combinations(t, 2)) and not edges & used:
            chosen.append(t)
            used |= edges
    return chosen


# ------------------------------------------------------------ certificate check (NP)
def verify(timetable, slots):
    """Polynomial-time check of a proposed timetable. Returns (ok, ops, message)."""
    ops = 0
    for c in COURSES:                                   # H3
        ops += 1
        if timetable.get(c) not in slots:
            return False, ops, "%s not scheduled exactly once" % c
    for a, b in CLASHES:                                # H1
        ops += 1
        if timetable[a] == timetable[b]:
            return False, ops, "clash %s-%s in %s" % (a, b, timetable[a])
    for s in slots:                                     # H2
        ops += 1
        if assign_halls([c for c in COURSES if timetable[c] == s]) is None:
            return False, ops, "halls overloaded in %s" % s
    return True, ops, "valid"


# ------------------------------------------------------------ reporting
def print_timetable(timetable, slots):
    print("  Slot  Day  Hall A (160)        Hall B (120)")
    for s in slots:
        exams = [c for c in COURSES if timetable[c] == s]
        rooms = assign_halls(exams)
        cell = {hall: "" for hall, _ in HALLS}
        for e, hall in rooms.items():
            cell[hall] = "%s (%d)" % (e, COURSES[e])
        print("  %-4s  %-3d  %-18s  %-18s" % (s, DAY[s], cell["Hall A"], cell["Hall B"]))
    pairs = [(a, b) for a, b in CLASHES if DAY[timetable[a]] == DAY[timetable[b]]]
    print("  same-day clashing pairs: %d %s" % (len(pairs), ["%s-%s" % p for p in pairs]))


def main(part="ALL"):
    order = exam_order()
    if part in ("A", "ALL"):
        print("A  Data analysis")
        print("  course students degree  clashes")
        for c in order:
            print("  %-6s %8d %6d  %s" % (c, COURSES[c], len(CONFLICT[c]), " ".join(sorted(CONFLICT[c]))))
        seats = len(SLOTS) * len(HALLS)
        print("  exams = %d, hall-slots in 4 slots = %d, in 3 slots = %d"
              % (len(COURSES), seats, 3 * len(HALLS)))
        big = [c for c in COURSES if COURSES[c] > HALLS[1][1]]
        print("  exams that need Hall A (> 120):", big)
        tri = [t for t in itertools.combinations(COURSES, 3)
               if all(b in CONFLICT[a] for a, b in itertools.combinations(t, 2))]
        print("  triangles in clash graph:", ["-".join(t) for t in tri])
        print("  search order:", " ".join(order))
    if part in ("B", "ALL"):
        print("B  Backtracking trace, 4 slots, most-constrained order")
        trace = []
        timetable, stats = backtrack(order, SLOTS, trace)
        for line in trace:
            print("  " + line)
        print("  nodes=%(nodes)d rejected=%(rejected)d backtracks=%(backtracks)d" % stats)
        print_timetable(timetable, SLOTS)
    if part in ("C", "ALL"):
        print("C  Backtracking trace, 4 slots, plain order C1..C8")
        trace = []
        timetable, stats = backtrack(sorted(COURSES), SLOTS, trace)
        for line in trace:
            print("  " + line)
        print("  nodes=%(nodes)d rejected=%(rejected)d backtracks=%(backtracks)d" % stats)
        print_timetable(timetable, SLOTS)
    if part in ("D", "ALL"):
        print("D  Three slots")
        timetable, stats = backtrack(order, SLOTS[:3])
        print("  result:", timetable, " nodes=%d" % stats["nodes"])
        colouring = three_colourable(COURSES)
        print("  clash graph alone 3-colourable:", colouring is not None)
        if colouring:
            groups = [sorted(c for c in colouring if colouring[c] == k) for k in range(3)]
            print("  colour classes:", groups, "sizes", [len(g) for g in groups])
        print("  -> 8 exams need 8 hall-slots; 3 slots give only 6")
    if part in ("E", "ALL"):
        print("E  Search effort and certificate check")
        print("  full space: 4^8 = %d slot maps, 8^8 = %d (slot,hall) maps" % (4 ** 8, 8 ** 8))
        least = sorted(COURSES, key=lambda c: (len(CONFLICT[c]), COURSES[c]))
        for name, o in (("most constrained first", order), ("plain C1..C8", sorted(COURSES)),
                        ("least constrained first", least)):
            _, st = backtrack(o, SLOTS)
            print("  %-24s nodes=%3d backtracks=%2d" % (name, st["nodes"], st["backtracks"]))
        print("  C1..C8 without symmetry rule: nodes=%d"
              % count_all_assignments_naive(sorted(COURSES), SLOTS))
        feasible = all_feasible_timetables(SLOTS)
        print("  feasible 4-slot timetables (exhaustive): %d" % len(feasible))
        ok, ops, msg = verify(backtrack(order, SLOTS)[0], SLOTS)
        print("  certificate check: %s, %d checks (n + m + slots = %d)"
              % (msg, ops, len(COURSES) + len(CLASHES) + len(SLOTS)))
        bad = dict(backtrack(order, SLOTS)[0]); bad["C2"] = bad["C1"]
        print("  tampered timetable (C2 moved to C1's slot):", verify(bad, SLOTS)[2])
    if part in ("F", "ALL"):
        print("F  Branch and bound on same-day clashes (S1)")
        tri = edge_disjoint_triangles()
        print("  edge-disjoint clash triangles:", ["-".join(t) for t in tri],
              "-> penalty >= %d" % len(tri))
        tt, penalty, stats = branch_and_bound(order, SLOTS)
        print("  improvements (node, penalty):", stats["improvements"])
        print("  nodes=%d pruned=%d" % (stats["nodes"], stats["pruned"]))
        print_timetable(tt, SLOTS)
        feasible = all_feasible_timetables(SLOTS)
        best = min(same_day_penalty(t) for t in feasible)
        count = sum(1 for t in feasible if same_day_penalty(t) == best)
        print("  exhaustive check: minimum penalty %d over %d feasible timetables (%d optimal)"
              % (best, len(feasible), count))


if __name__ == "__main__":
    main("ALL")
