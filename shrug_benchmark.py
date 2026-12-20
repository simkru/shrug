#!/usr/bin/env python3
"""
shrug_benchmark.py -- synthetic evaluation of SHRUG.

Reproduces every number of the synthetic evaluation in the paper
"SHRUG: Evidence-Aware Post-Quantum Migration Prioritization under Incomplete
Cryptographic Inventories": the evaluation design, Tables 2 and 3, Figure 1,
the sensitivity conditions, the unequal-cost and range-answer settings, the
verification checks, the negative control, the constraint illustration and
the d = 8 comparison of the width policy with the exact planner.

Python 3.8+, standard library only, exact rational arithmetic.

    python3 shrug_benchmark.py             # a few seconds
    python3 shrug_benchmark.py --scaling   # adds the d = 6 and d = 8 run (about 10 s, under 1 GB RAM)

Each value printed in the paper is compared with the computed value. The
script ends with the number of values checked and exits with status 1 if any
of them differs.

Model
    attributes  I impact, E exposure, H confidentiality horizon, M migration lead,
                each with levels 1..5
    score       f(I,E,H,M) = I*E*(3H+2M)/625        threshold tau = 2/5
    state       one interval (lo, hi) of admissible levels per attribute;
                (v, v) is an accepted value, (1, 5) an unknown one
    bounds      f is non-decreasing in every attribute, so the lowest and highest
                admissible scores are f at the lower and upper corner of the state
    decision    high if lower bound >= tau, low if upper bound < tau, else unresolved
"""
import argparse
import sys
from fractions import Fraction
from functools import lru_cache
from itertools import combinations, permutations, product

LEVELS = (1, 2, 3, 4, 5)
UNKNOWN = (1, 5)
NAMES = "IEHM"
HIGH, LOW, UNRESOLVED = "high", "low", "unresolved"


def product_score(a=3, b=2):
    """f = I*E*(a*H + b*M) / (125*(a+b)); a = 3, b = 2 is the primary score."""
    den = 125 * (a + b)
    return lambda v: Fraction(v[0] * v[1] * (a * v[2] + b * v[3]), den)


def affine_score(v):
    return Fraction(4 * v[0] + 3 * v[1] + 2 * v[2] + v[3], 50)


def put(state, j, lo, hi):
    return state[:j] + ((lo, hi),) + state[j + 1:]


def values(state, j):
    return range(state[j][0], state[j][1] + 1)


class Model:
    """Score, threshold and query costs, with the decision rule and the acquisition policies."""

    def __init__(self, f, tau=Fraction(2, 5), d=4, cost=None):
        self.f, self.tau, self.d = f, tau, d
        self.cost = cost or (1,) * d
        self.decide = lru_cache(maxsize=None)(self._decide)
        self.worst = lru_cache(maxsize=None)(self._worst)
        self.plan = lru_cache(maxsize=None)(self._plan)

    # ---- decision layer ------------------------------------------------------------------
    def bounds(self, state):
        return self.f(tuple(lo for lo, _ in state)), self.f(tuple(hi for _, hi in state))

    def width(self, state):
        lo, hi = self.bounds(state)
        return hi - lo

    def _decide(self, state):
        lo, hi = self.bounds(state)
        return HIGH if lo >= self.tau else LOW if hi < self.tau else UNRESOLVED

    def reference(self, v):
        return HIGH if self.f(v) >= self.tau else LOW

    def unknown(self, state):
        return [j for j in range(self.d) if state[j][0] != state[j][1]]

    # ---- exact-value queries ---------------------------------------------------------------
    def _worst(self, state):
        """Equation 4: minimal worst-case remaining certification cost."""
        if self.decide(state) != UNRESOLVED:
            return 0
        return min(self.cost[j] + max(self.worst(put(state, j, v, v)) for v in values(state, j))
                   for j in self.unknown(state))

    def _plan(self, state):
        """Minimax choice of the next attribute. Ties are broken by the lowest expected remaining
        cost under a uniform prior over the admissible values, then by fewer unresolved response
        branches, then by attribute index. Returns (expected cost of this policy, attribute)."""
        if self.decide(state) != UNRESOLVED:
            return Fraction(0), None
        best = None
        for j in self.unknown(state):
            kids = [put(state, j, v, v) for v in values(state, j)]
            cand = (self.cost[j] + max(self.worst(k) for k in kids),
                    self.cost[j] + sum(self.plan(k)[0] for k in kids) / len(kids),
                    sum(self.decide(k) == UNRESOLVED for k in kids),
                    j)
            if best is None or cand < best:
                best = cand
        return best[1], best[3]

    def minimax(self, state):
        return self.plan(state)[1]

    def width_policy(self, state):
        """Greedy: the attribute whose least favorable answer leaves the narrowest score interval."""
        return min((max(self.width(put(state, j, v, v)) for v in values(state, j)), j)
                   for j in self.unknown(state))[1]

    def run(self, state, truth, choose):
        """Ask until certified; answers come from the complete vector. Returns (cost, queries)."""
        cost = n = 0
        while self.decide(state) == UNRESOLVED:
            j = choose(state)
            state = put(state, j, truth[j], truth[j])
            cost += self.cost[j]
            n += 1
        return cost, n


def fixed(order):
    return lambda state: next(j for j in order if state[j][0] != state[j][1])


def stratum(k, d=4):
    """All (complete vector, mask, state) triples with k hidden attributes."""
    for v in product(LEVELS, repeat=d):
        for mask in combinations(range(d), k):
            yield v, mask, tuple(UNKNOWN if j in mask else (v[j], v[j]) for j in range(d))


def completions(state):
    return product(*(values(state, j) for j in range(len(state))))


# ---- range-answer queries: "is attribute j at least c?" --------------------------------------
class RangeQueries:
    def __init__(self, model):
        self.m = model
        self.worst = lru_cache(maxsize=None)(self._worst)
        self.plan = lru_cache(maxsize=None)(self._plan)

    def actions(self, state):
        return [(j, c) for j in self.m.unknown(state) for c in range(state[j][0] + 1, state[j][1] + 1)]

    @staticmethod
    def split(state, j, c):
        lo, hi = state[j]
        return put(state, j, lo, c - 1), put(state, j, c, hi)

    @staticmethod
    def size(state, j):
        return state[j][1] - state[j][0] + 1

    def _worst(self, state):
        if self.m.decide(state) != UNRESOLVED:
            return 0
        return min(1 + max(self.worst(k) for k in self.split(state, j, c)) for j, c in self.actions(state))

    def _plan(self, state):
        """Same rule and tie-breaks as Model.plan. Returns (expected queries, worst case, action)."""
        if self.m.decide(state) != UNRESOLVED:
            return Fraction(0), 0, None
        best = None
        for j, c in self.actions(state):
            below, above = self.split(state, j, c)
            eb, wb, _ = self.plan(below)
            ea, wa, _ = self.plan(above)
            cand = (1 + max(self.worst(below), self.worst(above)),
                    1 + (self.size(below, j) * eb + self.size(above, j) * ea) / self.size(state, j),
                    (self.m.decide(below) == UNRESOLVED) + (self.m.decide(above) == UNRESOLVED),
                    j, c, 1 + max(wb, wa))
            if best is None or cand[:5] < best[:5]:
                best = cand
        return best[1], best[5], (best[3], best[4])

    def fixed_bisection(self, order):
        """Fixed attribute order; each attribute is bisected until the record is certified.
        Returns a function state -> (expected queries, worst case)."""
        @lru_cache(maxsize=None)
        def cost(state):
            if self.m.decide(state) != UNRESOLVED:
                return Fraction(0), 0
            j = next(j for j in order if state[j][0] != state[j][1])
            c = (state[j][0] + state[j][1] + 1) // 2
            below, above = self.split(state, j, c)
            (eb, wb), (ea, wa) = cost(below), cost(above)
            return (1 + (self.size(below, j) * eb + self.size(above, j) * ea) / self.size(state, j),
                    1 + max(wb, wa))
        return cost


# ---- comparison with the values printed in the paper -------------------------------------------
CHECKED = []


def fmt(x, places=2):
    """Exact rounding (half up) of a rational number."""
    x = Fraction(x)
    q = (abs(x) * 10 ** places + Fraction(1, 2)).__floor__()
    s = f"{q // 10 ** places}.{q % 10 ** places:0{places}d}" if places else str(q)
    return ("-" if x < 0 and q else "") + s


def check(label, computed, paper, places=2):
    got = fmt(computed, places) if not isinstance(computed, (int, str)) else str(computed)
    CHECKED.append((label, got, str(paper)))
    return got


def pct(n, total):
    return 100 * Fraction(n, total) if total else Fraction(0)


def heading(text):
    print(f"\n{text}\n{'-' * len(text)}")


# ---- sections ------------------------------------------------------------------------------------
def design(m):
    heading("Evaluation design (Section 5)")
    refs = [m.reference(v) for v in product(LEVELS, repeat=4)]
    sizes = [sum(1 for _ in stratum(k)) for k in range(5)]
    partial = {s for k in range(5) for _, _, s in stratum(k)}
    print(f"complete vectors: {len(refs)}; high {check('high vectors', refs.count(HIGH), 97)}, "
          f"low {check('low vectors', refs.count(LOW), 528)}")
    print("pairs with k = 0..4 hidden fields: "
          + ", ".join(check(f'pairs k={k}', n, p) for k, (n, p) in enumerate(zip(sizes, (625, 2500, 3750, 2500, 625))))
          + f"; total {check('pairs', sum(sizes), 10000)}")
    print(f"unique partial assignments: {check('partial states', len(partial), 1296)}")


def table2(m):
    heading("Table 2: classification without additional queries (percent)")
    paper = {0: ("0.00", "0.00", "0.00", "0.00", "100.00", "100.00"),
             1: ("39.69", "4.31", "21.16", "0.00", "69.40", "69.40"),
             2: ("67.18", "4.23", "53.44", "3.44", "51.33", "39.33"),
             3: ("100.00", "0.00", "88.16", "6.44", "35.00", "10.00"),
             4: ("100.00", "0.00", "100.00", "0.00", "0.00", "0.00")}
    alpha = Fraction(9, 10)
    print("k  midpoint FNR  midpoint FPR  upper FPR  P0.9 FNR  P0.9 cov.  SHRUG cov.  SHRUG errors")
    for k in range(5):
        n = nh = nl = mid_fn = mid_fp = up_fp = p_fn = p_cov = cov = err = 0
        for v, mask, state in stratum(k):
            high = m.reference(v) == HIGH
            n += 1
            nh += high
            nl += not high
            mid = m.f(tuple(3 if j in mask else v[j] for j in range(4))) >= m.tau
            mid_fn += high and not mid
            mid_fp += (not high) and mid
            up_fp += (not high) and m.bounds(state)[1] >= m.tau
            d = m.decide(state)
            if d != UNRESOLVED:
                cov += 1
                err += d != m.reference(v)
            comps = list(completions(state))
            p = Fraction(sum(m.f(c) >= m.tau for c in comps), len(comps))
            pd = HIGH if p >= alpha else LOW if p <= 1 - alpha else UNRESOLVED
            if pd != UNRESOLVED:
                p_cov += 1
                p_fn += high and pd == LOW
        row = [check(f"Table 2 k={k} {name}", val, paper[k][i]) for i, (name, val) in enumerate((
            ("midpoint FNR", pct(mid_fn, nh)), ("midpoint FPR", pct(mid_fp, nl)), ("upper FPR", pct(up_fp, nl)),
            ("P0.9 FNR", pct(p_fn, nh)), ("P0.9 coverage", pct(p_cov, n)), ("SHRUG coverage", pct(cov, n))))]
        check(f"SHRUG errors k={k}", err, 0)
        print(f"{k}  {row[0]:>12}  {row[1]:>12}  {row[2]:>9}  {row[3]:>8}  {row[4]:>9}  {row[5]:>10}  {err:>12}")
        if k == 2:
            counts = (f"   k=2 counts: midpoint defers {check('k=2 midpoint FN', mid_fn, 391)} of "
                      f"{check('k=2 high pairs', nh, 582)} high pairs; upper bound escalates "
                      f"{check('k=2 upper FP', up_fp, 1693)} of {check('k=2 low pairs', nl, 3168)} low pairs; "
                      f"SHRUG decides {check('k=2 certified', cov, 1475)} of {n}, "
                      f"{check('k=2 unresolved', n - cov, 2275)} unresolved")
    print(counts)

    best = max(m.f(tuple(v if j == keep else 3 for j in range(4))) for keep in range(4) for v in LEVELS)
    print(f"three fields at level 3 give at most {check('midpoint ceiling k=3', best, '0.36')} < tau")
    fn = fp = nh = nl = 0
    for v, mask, _ in stratum(3):
        high = m.reference(v) == HIGH
        guess = m.f(tuple(4 if j in mask else v[j] for j in range(4))) >= m.tau
        nh += high
        nl += not high
        fn += high and not guess
        fp += (not high) and guess
    print(f"imputing level 4 with three hidden fields: FNR {check('impute-4 FNR', pct(fn, nh), '13.66')}, "
          f"FPR {check('impute-4 FPR', pct(fp, nl), '49.24')}")


def single_field(m):
    heading("Single-field deletion (Section 6.1, percent)")
    paper = {"I": ("60.80", "55.67"), "E": ("60.80", "55.67"), "H": ("72.80", "27.84"), "M": ("83.20", "19.59")}
    for j, name in enumerate(NAMES):
        n = cov = nh = fn = 0
        for v in product(LEVELS, repeat=4):
            state = put(tuple((x, x) for x in v), j, *UNKNOWN)
            high = m.reference(v) == HIGH
            n += 1
            cov += m.decide(state) != UNRESOLVED
            nh += high
            fn += high and m.f(v[:j] + (3,) + v[j + 1:]) < m.tau
        print(f"hide {name}: SHRUG coverage {check(f'hide {name} coverage', pct(cov, n), paper[name][0])}, "
              f"midpoint FNR {check(f'hide {name} midpoint FNR', pct(fn, nh), paper[name][1])}")


def acquisition(m):
    heading("Figure 1: certified decisions (percent) after at most b queries per record")
    paper = {2: ("39.33", "76.00", "100.00", "100.00", "100.00"),
             3: ("10.00", "50.00", "80.60", "100.00", "100.00"),
             4: ("0.00", "20.00", "60.00", "83.20", "100.00")}
    policies = (("minimax", m.minimax), ("width", m.width_policy), ("fixed I,E,H,M", fixed((0, 1, 2, 3))))
    for k in (2, 3, 4):
        for name, choose in policies:
            counts = [0] * 5
            n = 0
            for v, _, state in stratum(k):
                q = m.run(state, v, choose)[1]
                n += 1
                for b in range(q, 5):
                    counts[b] += 1
            row = [check(f"Figure 1 k={k} b={b} {name}", pct(c, n), paper[k][b]) for b, c in enumerate(counts)]
            print(f"k={k}  {name:<14} " + "  ".join(f"{x:>6}" for x in row))

    heading("Table 3: mean additional queries to certification")
    paper = {1: ("0.3060", "0.3060", "0.3060", "0.3060"), 2: ("0.8467", "0.8467", "0.9127", "0.9787"),
             3: ("1.5940", "1.5940", "1.8127", "2.0320"), 4: ("2.3680", "2.3680", "2.8127", "3.2320")}
    orders = list(permutations(range(4)))
    means = {}
    print("k  minimax   width     I,E,H,M   all orders  M,H,E,I   (max queries: minimax, I,E,H,M)")
    for k in range(1, 5):
        cases = list(stratum(k))

        def mean(choose, what=1):
            return Fraction(sum(m.run(s, v, choose)[what] for v, _, s in cases), len(cases))
        by_order = {o: mean(fixed(o)) for o in orders}
        means[k] = by_order
        mm, wd = mean(m.minimax), mean(m.width_policy)
        row = [check(f"Table 3 k={k} minimax", mm, paper[k][0], 4), check(f"Table 3 k={k} width", wd, paper[k][0], 4),
               check(f"Table 3 k={k} I,E,H,M", by_order[(0, 1, 2, 3)], paper[k][1], 4),
               check(f"Table 3 k={k} all orders", sum(by_order.values()) / 24, paper[k][2], 4),
               check(f"Table 3 k={k} M,H,E,I", by_order[(3, 2, 1, 0)], paper[k][3], 4)]
        mx = (max(m.run(s, v, m.minimax)[1] for v, _, s in cases),
              max(m.run(s, v, fixed((0, 1, 2, 3)))[1] for v, _, s in cases))
        print(f"{k}  " + "    ".join(row) + f"      {mx[0]}, {mx[1]}")
    best = min(means[4].values())
    print(f"k=4: no fixed order is better than I,E,H,M ({fmt(best, 4)}); an arbitrary order needs "
          f"{check('all orders vs best, percent', 100 * (sum(means[4].values()) / 24 / best - 1), 19, 0)}% more "
          f"queries on average, the reversed order "
          f"{check('reversed vs best, percent', 100 * (means[4][(3, 2, 1, 0)] / best - 1), 36, 0)}% more")


def sensitivity():
    heading("Sensitivity conditions: mean queries with all four fields hidden (Section 6.3)")
    start = (UNKNOWN,) * 4
    results = []
    for a, b in ((1, 1), (3, 2), (4, 1)):
        for tau in (Fraction(1, 4), Fraction(2, 5), Fraction(11, 20)):
            m = Model(product_score(a, b), tau)
            e = m.plan(start)[0]
            results.append(e)
            print(f"product score, H:M weights {a}:{b}, tau {float(tau):.2f}: {fmt(e, 4)}")
    print(f"range over the nine product conditions: {check('sensitivity min', min(results), '1.8880', 4)} "
          f"to {check('sensitivity max', max(results), '2.6320', 4)}")
    m = Model(affine_score, Fraction(3, 5))
    print(f"affine score (4I+3E+2H+M)/50, tau 0.60: {check('affine', m.plan(start)[0], '2.7520', 4)}")


def costs_and_ranges():
    heading("Unequal costs and range answers, all four fields hidden")
    start = (UNKNOWN,) * 4
    m = Model(product_score(), cost=(4, 1, 4, 4))
    cases = list(stratum(4))
    fixed_cost = Fraction(sum(m.run(s, v, fixed((0, 1, 2, 3)))[0] for v, _, s in cases), len(cases))
    print(f"costs I,E,H,M = 4,1,4,4: planner mean cost {check('cost planner', m.plan(start)[0], '6.47')}, "
          f"fixed order I,E,H,M {check('cost fixed', fixed_cost, '7.07')}")
    r = RangeQueries(Model(product_score()))
    e, w, _ = r.plan(start)
    fe, fw = r.fixed_bisection((0, 1, 2, 3))(start)
    print(f"range answers: planner mean {check('range planner', e, '4.05')} queries, worst case "
          f"{check('range planner worst', w, 7)}; fixed order I,E,H,M with bisection mean "
          f"{check('range fixed', fe, '5.14')}, worst case {check('range fixed worst', fw, 11)}")


def verification(m):
    heading("Verification and negative control")
    states = sorted({s for k in range(5) for _, _, s in stratum(k)})
    pairs = refinements = 0
    for s in states:
        lo, hi = m.bounds(s)
        scores = [m.f(c) for c in completions(s)]
        pairs += len(scores)
        assert min(scores) == lo and max(scores) == hi, "corner bounds are not exact"
        for j in m.unknown(s):
            for v in values(s, j):
                child = put(s, j, v, v)
                clo, chi = m.bounds(child)
                assert lo <= clo and chi <= hi, "refinement widened the interval"
                assert m.decide(s) in (UNRESOLVED, m.decide(child)), "refinement changed a definite decision"
                refinements += 1
        realized = max(m.run(s, c, m.minimax)[1] for c in completions(s))
        assert realized == m.worst(s), "minimax depth differs from the largest realized query count"
    print(f"exact bounds: {check('states verified', len(states), 1296)} partial states against "
          f"{check('state-completion pairs', pairs, 10000)} compatible completions")
    print(f"one-field refinements checked: {check('refinements', refinements, 4320)}")
    print("minimax depth equals the largest realized query count at every state")
    true, wrong = (5, 5, 5, 5), (1, 5, 5, 5)
    print(f"negative control: true vector {true} scores {check('negative control true', m.f(true), '1.00')}; "
          f"accepted {wrong} scores {check('negative control wrong', m.f(wrong), '0.20')} and is certified "
          f"{check('negative control decision', m.decide(tuple((x, x) for x in wrong)), LOW)}")


def constraint(m):
    heading("Constraint illustration |I - H| <= 1 (Section 8, percent)")
    def coverage(allowed, k):
        vectors = [v for v in product(LEVELS, repeat=4) if allowed(v)]
        n = cov = 0
        for v in vectors:
            for mask in combinations(range(4), k):
                scores = [m.f(x) for x in vectors if all(x[j] == v[j] for j in range(4) if j not in mask)]
                n += 1
                cov += min(scores) >= m.tau or max(scores) < m.tau
        return len(vectors), pct(cov, n)
    _, free = coverage(lambda v: True, 2)
    count, tied = coverage(lambda v: abs(v[0] - v[2]) <= 1, 2)
    print(f"initial coverage with two hidden fields: {check('unconstrained coverage', free, '39.33')} without the "
          f"constraint, {check('constrained coverage', tied, '52.41')} with it ({count} admissible vectors)")


def scaling():
    heading("Width policy against the exact expected-cost planner, all attributes hidden (Section 4.2)")
    for d in (4, 6, 8):
        w = (3, 2, 2, 1, 1, 1)[:d - 2]
        den = 125 * sum(w)
        m = Model(lambda v, w=w, den=den: Fraction(v[0] * v[1] * sum(a * b for a, b in zip(w, v[2:])), den), d=d)

        @lru_cache(maxsize=None)
        def optimal(state):
            if m.decide(state) != UNRESOLVED:
                return Fraction(0)
            return min(1 + sum(optimal(put(state, j, v, v)) for v in LEVELS) / 5 for j in m.unknown(state))

        @lru_cache(maxsize=None)
        def greedy(state):
            if m.decide(state) != UNRESOLVED:
                return Fraction(0)
            j = m.width_policy(state)
            return 1 + sum(greedy(put(state, j, v, v)) for v in LEVELS) / 5

        start = (UNKNOWN,) * d
        e, g = optimal(start), greedy(start)
        if d == 8:
            check("d=8 width equals exact planner", fmt(g, 4), fmt(e, 4))
        print(f"d={d}: exact expected-cost planner {fmt(e, 4)} mean queries "
              f"({optimal.cache_info().currsize} states); width policy {fmt(g, 4)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--scaling", action="store_true", help="also run the d = 6 and d = 8 comparison (slow)")
    args = ap.parse_args()
    sys.setrecursionlimit(10000)

    m = Model(product_score())
    print("SHRUG synthetic benchmark: f = I*E*(3H+2M)/625, tau = 2/5")
    design(m)
    table2(m)
    single_field(m)
    acquisition(m)
    sensitivity()
    costs_and_ranges()
    verification(m)
    constraint(m)
    if args.scaling:
        scaling()

    bad = [(label, got, paper) for label, got, paper in CHECKED if got != paper]
    print(f"\n{len(CHECKED)} values compared with the paper: {len(CHECKED) - len(bad)} reproduced, {len(bad)} differ")
    for label, got, paper in bad:
        print(f"  DIFFERS  {label}: computed {got}, paper {paper}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
