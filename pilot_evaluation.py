#!/usr/bin/env python3
"""
pilot_evaluation.py -- full evaluation of the decision layer on the 8 scan-eligible lab records.

Model, threshold, baselines and metrics are the paper's (Sect. 5): f = I*E*(3H+2M)/625, tau = 2/5,
midpoint = 3 for every unknown level, upper bound = 5.

Reference values: data/owner_values.csv (frozen; SHA-256 in owner_values.sha256, checked on
every run). They are scenario values per host role, proposed by an AI assistant and accepted by
the lab owner; they are not measurements.

Part A  Realistic run (Algorithm 1): start from the scan-only evidence state
        (I,H,M in {1..5}, E in {2..5}); ask questions chosen by Eq. 4 (paper's tie-breaks) or by the
        fixed order I,E,H,M; answers come from the frozen owner values.
Part B  Controlled omissions: every one of the 16 masks for each record (128 pairs); hidden
        field -> {1..5}, exactly as in the synthetic benchmark.
Part C  Certified ordering (l_i > u_j) before and after acquisition.
Part D  Replicas, the loopback rule for E, and distance of the scores from the threshold.

USAGE   python3 pilot_evaluation.py        (prints the report and writes results/pilot_evaluation_results.md)
"""
import csv
import hashlib
import os
from fractions import Fraction
from functools import lru_cache
from itertools import combinations

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
FIELDS = ("I", "E", "H", "M")
LEVELS = (1, 2, 3, 4, 5)
TAU = Fraction(2, 5)


def f(I, E, H, M):
    return Fraction(I * E * (3 * H + 2 * M), 625)


def bounds(st):
    return f(*(min(st[k]) for k in FIELDS)), f(*(max(st[k]) for k in FIELDS))


def decide(st):
    lo, hi = bounds(st)
    return "high" if lo >= TAU else ("low" if hi < TAU else "unresolved")


def key(st):
    return tuple(tuple(st[k]) for k in FIELDS)


@lru_cache(maxsize=None)
def T(k):
    """Eq. 4, unit costs: minimal worst-case number of queries to certification."""
    st = dict(zip(FIELDS, k))
    if decide(st) != "unresolved":
        return 0
    return min(1 + max(T(key({**st, j: (v,)})) for v in st[j]) for j in FIELDS if len(st[j]) > 1)


@lru_cache(maxsize=None)
def plan(k):
    """Eq. 4 choice with the paper's tie-breaks: lowest expected remaining cost under a uniform
    prior over the admissible values, then fewer unresolved response branches, then attribute
    index. Returns (expected queries of this policy, attribute)."""
    st = dict(zip(FIELDS, k))
    if decide(st) != "unresolved":
        return Fraction(0), None
    cands = []
    for i, j in enumerate(FIELDS):
        if len(st[j]) > 1:
            kids = [key({**st, j: (v,)}) for v in st[j]]
            cands.append((1 + max(T(c) for c in kids),
                          1 + sum(plan(c)[0] for c in kids) / len(kids),
                          sum(decide(dict(zip(FIELDS, c))) == "unresolved" for c in kids), i, j))
    best = min(cands)
    return best[1], best[4]


def eq4_choice(st):
    return plan(key(st))[1]


def run(st, truth, policy):
    asked = []
    while decide(st) == "unresolved":
        j = eq4_choice(st) if policy == "eq4" else next(x for x in FIELDS if len(st[x]) > 1)
        st = {**st, j: (truth[j],)}
        asked.append(j)
    return st, asked


def fmt(x):
    return f"{float(x):.3f}"


def main():
    path = os.path.join(DATA, "owner_values.csv")
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    frozen = open(os.path.join(DATA, "owner_values.sha256")).read().split()[0]
    assert digest == frozen, "owner_values.csv changed after freezing"
    recs = [{"id": r["service_id"], "protocol": r["protocol"].split(" ")[0],
             **{k: int(r[k]) for k in FIELDS}} for r in csv.DictReader(open(path))]

    out = ["# Pilot evaluation on the 8 scan-eligible lab records", "",
           f"Owner values: `owner_values.csv` (SHA-256 {digest[:16]}…, verified unchanged). "
           "Model f = I·E·(3H+2M)/625, τ = 0.4.", ""]

    # ---------------- Part A -----------------
    out += ["## A. Realistic run from the scan-only state (Algorithm 1)", "",
            "| Service | I | E | H | M | True score | Reference | Midpoint (scan-only) | Upper bound (scan-only) "
            "| Certified (scan-only) | Eq. 4 questions | Fixed-order questions | Final certified | Final range |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    scan_state = {"I": LEVELS, "E": (2, 3, 4, 5), "H": LEVELS, "M": LEVELS}
    A = []
    for r in recs:
        true = f(*(r[k] for k in FIELDS))
        ref = "high" if true >= TAU else "low"
        mid = "high" if f(3, 3, 3, 3) >= TAU else "low"
        up = "high" if bounds(scan_state)[1] >= TAU else "low"
        fin, q_eq4 = run(dict(scan_state), r, "eq4")
        _, q_fix = run(dict(scan_state), r, "fixed")
        lo, hi = bounds(fin)
        A.append({**r, "true": true, "ref": ref, "mid": mid, "up": up, "final": decide(fin),
                  "q_eq4": q_eq4, "q_fix": q_fix, "lo": lo, "hi": hi})
        out.append(f"| {r['id']} | {r['I']} | {r['E']} | {r['H']} | {r['M']} | {fmt(true)} | {ref} | {mid} | {up} "
                   f"| {decide(scan_state)} | {len(q_eq4)} ({','.join(q_eq4)}) | {len(q_fix)} ({','.join(q_fix)}) "
                   f"| {decide(fin)} | [{fmt(lo)}, {fmt(hi)}] |")
    n_high = sum(a["ref"] == "high" for a in A)
    mid_fn = sum(a["ref"] == "high" and a["mid"] == "low" for a in A)
    up_fp = sum(a["ref"] == "low" and a["up"] == "high" for a in A)
    wrong_final = sum(a["final"] != a["ref"] for a in A)
    eq4_total = sum(len(a["q_eq4"]) for a in A)
    fix_total = sum(len(a["q_fix"]) for a in A)
    out += ["", f"- Reference: {n_high} high, {len(A) - n_high} low.",
            f"- Midpoint (scan-only) wrongly defers {mid_fn} of {n_high} high records; "
            f"upper bound wrongly escalates {up_fp} of {len(A) - n_high} low records.",
            f"- Certification: 0 of 8 decided from scan evidence; after acquisition all 8 decided, "
            f"{wrong_final} wrong.",
            f"- Questions to certify all 8: Eq. 4 = {eq4_total} (mean {eq4_total / len(A):.2f}), "
            f"fixed order = {fix_total} (mean {fix_total / len(A):.2f}); "
            f"answering all owner questions would take {len(A) * 4} (4 per record).", ""]

    # ---------------- Part B -----------------
    out += ["## B. Controlled omissions (all 16 masks per record, hidden field → {1..5})", "",
            "| Hidden fields k | Pairs | Ref. high | Midpoint FNR | Midpoint FPR | Upper FPR | Certified coverage "
            "| Certified errors | Mean Eq. 4 queries | Mean fixed queries |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for kk in range(5):
        pairs = [(a, set(m)) for a in A for m in combinations(FIELDS, kk)]
        hi_n = sum(a["ref"] == "high" for a, _ in pairs)
        lo_n = len(pairs) - hi_n
        m_fn = m_fp = u_fp = cov = err = 0
        qe = qf = 0
        for a, mask in pairs:
            st = {k: (LEVELS if k in mask else (a[k],)) for k in FIELDS}
            mid = f(*(3 if k in mask else a[k] for k in FIELDS)) >= TAU
            up = bounds(st)[1] >= TAU
            high = a["ref"] == "high"
            m_fn += high and not mid
            m_fp += (not high) and mid
            u_fp += (not high) and up
            d = decide(st)
            if d != "unresolved":
                cov += 1
                err += (d == "high") != high
            qe += len(run(st, a, "eq4")[1])
            qf += len(run(st, a, "fixed")[1])
        pct = lambda x, n: f"{100 * x / n:.1f}% ({x}/{n})" if n else "–"
        out.append(f"| {kk} | {len(pairs)} | {hi_n} | {pct(m_fn, hi_n)} | {pct(m_fp, lo_n)} | {pct(u_fp, lo_n)} "
                   f"| {pct(cov, len(pairs))} | {err} | {qe / len(pairs):.2f} | {qf / len(pairs):.2f} |")

    # ---------------- Part C -----------------
    def order(states):
        rel = []
        for i, si in states:
            for j, sj in states:
                if i != j and bounds(si)[0] > bounds(sj)[1]:
                    rel.append((i, j))
        return rel
    before = order([(a["id"], scan_state) for a in A])
    after = order([(a["id"], {k: (a[k],) for k in FIELDS}) for a in A])
    total_pairs = len(A) * (len(A) - 1) // 2
    out += ["", "## C. Certified ordering (i before j only if ℓ_i > u_j)", "",
            f"- Scan-only: {len(before)} of {total_pairs} pairs ordered.",
            f"- Full owner evidence: {len(after)} of {total_pairs} pairs ordered "
            "(ties between identical records stay unordered).", "",
            "Ranking with full evidence:", ""]
    for a in sorted(A, key=lambda a: -a["true"]):
        out.append(f"- {a['id']}: {fmt(a['true'])} ({a['ref']})")

    # ---------------- Part D -----------------
    roles = {}
    for a in A:
        roles.setdefault((a["protocol"],) + tuple(a[k] for k in FIELDS), a)
    reuse_total = sum(len(a["q_eq4"]) for a in roles.values())
    all_levels = {k: LEVELS for k in FIELDS}
    no_rule_total = sum(len(run(dict(all_levels), a, "eq4")[1]) for a in A)
    near = sum(abs(a["true"] - TAU) <= Fraction(12, 100) for a in A)
    out += ["", "## D. Replicas, the loopback rule and distance from the threshold", "",
            f"- The {len(A)} records represent {len(roles)} roles (identical protocol and owner values). "
            f"Reusing answers across replicas needs {reuse_total} owner answers instead of {eq4_total}.",
            f"- Without the rule that a network-bound service cannot have E = 1 (E in {{1..5}}), "
            f"Eq. 4 needs {no_rule_total} owner answers.",
            f"- {near} of {len(A)} scores lie within 0.12 of the threshold.",
            f"- Scan-only midpoint score {fmt(f(3, 3, 3, 3))}, upper bound {fmt(bounds(scan_state)[1])}."]

    text = "\n".join(out) + "\n"
    dest = os.path.join(HERE, "results", "pilot_evaluation_results.md")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    open(dest, "w", encoding="utf-8").write(text)
    print(text)
    print(f"-> {os.path.relpath(dest)}")


if __name__ == "__main__":
    main()
