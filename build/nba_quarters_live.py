"""What is left of a man's night once the game is lopsided, for the tracker's
live percent (Dec 24, 2026).

The tracker says: the part of the game left is the part of his night left
(his pregame number x time left / 48). Tested blind on made threes, that
holds up well in a close game, and a man's own quarter-by-quarter curve
(nba_quarters.py) did not beat it. What it misses is the blowout: from the
half on, a starter whose game is 20 or more apart got about half the threes
the clock said he would (said 19 in 100, landed 11). So the rule kept is the
clock's, times one number for a starter by the lead:

    the rest of his night = pregame number x time left / 48
                            x exp(c + the lead's term)      from the half on

  the lead's term   nothing at 5 or less, "mid" at 15, "wide" at 25 or more,
                    a straight line between; a starter only (a man who has
                    started more than half his games this season). A bench
                    man keeps the clock's number alone: giving him the
                    blowout's extra minutes read worse on both tests.

fitted by a Poisson regression at each six-minute mark from the half to the
middle of the fourth, on every man-game of last season and this one whose
man had five or more games behind him. The pregame number in the fit is his
own average before that night (half the season's, half his last ten); the
tracker uses the board's own pregame read in its place.

Fitted for points, rebounds, assists and threes; the tracker reads it only
for the stats in "on" (threes, Dec 24, 2026: the others are not tested yet).

    python3 build/nba_quarters_live.py --test    the blind test for threes:
                 fitted on last season, graded on this one, the clock's rule
                 against this one at the end of the first quarter, the half,
                 the end of the third and the middle of the fourth; then the
                 same on the board's own kept reads (site/ticket.json)
"""
import json
import math
import os
import sys

import numpy as np

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nba_quarters as NQ  # noqa: E402

STATS = NQ.STATS
MARKS = (4, 5, 6, 7)                # the half, 30, 36 and 42 minutes in
ON = ["tpm"]


def rows(games, posof):
    """One row a man, a game: what was known before that night (his average,
       whether he is a starter), and the night itself. games: one season."""
    out, men, days = [], {}, {}
    for gid, G in games.items():
        days.setdefault(G["d"], []).append(gid)
    for d in sorted(days):
        add = []
        for gid in sorted(days[d]):
            G = games[gid]
            for pid, row in G["p"].items():
                sg = NQ.segs(row)
                m = men.get(pid)
                if m and m["g"] >= 5:
                    T = np.array(m["tot"], float)
                    mu = 0.5 * T.mean(0) + 0.5 * T[-10:].mean(0)
                    out.append({"gid": gid, "d": d, "pid": pid, "starter": m["st"] * 2 > m["g"],
                                "mu": dict(zip(STATS, mu)), "sg": sg, "mg": G["mg"]})
                add.append((pid, row, sg))
        for pid, row, sg in add:
            m = men.setdefault(pid, {"g": 0, "st": 0, "tot": []})
            m["g"] += 1
            m["st"] += row[1]
            m["tot"].append([sum(x[NQ.COL[s]] for x in sg) for s in STATS])
    return out


def poisson_fit(X, y, off, ridge=1e-3):
    w = np.zeros(X.shape[1])
    for _ in range(50):
        mu = np.exp(np.clip(off + X @ w, -20, 20))
        step = np.linalg.solve((X * mu[:, None]).T @ X + ridge * np.eye(X.shape[1]), X.T @ (y - mu) - ridge * w)
        w += step
        if np.abs(step).max() < 1e-7:
            break
    return w


def fit_rows(R):
    """{stat: {mark: [c, mid, wide]}}"""
    out = {}
    for s in STATS:
        out[s] = {}
        c = NQ.COL[s]
        for b in MARKS:
            base, F, Y = [], [], []
            for r in R:
                if r["mu"][s] <= 0.05:
                    continue
                lead = abs(r["mg"][b - 1])
                st = r["starter"]
                base.append(r["mu"][s] * (1 - b / 8.0))
                F.append([1.0, float(st and 10 <= lead < 20), float(st and lead >= 20)])
                Y.append(sum(r["sg"][i][c] for i in range(b, NQ.NSEG)))
            w = poisson_fit(np.array(F), np.array(Y, float), np.log(np.array(base)))
            out[s][str(b)] = [round(float(v), 3) for v in w]
    return out


def fit(prev, cur, boxprev=None, boxcur=None):
    """the rule the tracker reads: fitted on both seasons"""
    pos = NQ.positions((NQ.CUR - 1, NQ.CUR))
    R = rows(prev, pos) + rows(cur, pos)
    return {"rule": fit_rows(R), "on": ON, "rows": len(R)}


def mult(W, b, starter, lead):
    """the rule at a mark (src/36-app-7.js leadMult does the same between marks)"""
    if b < 4:
        return 1.0
    c, mid, wide = W[str(min(b, 7))]
    t = 0.0
    if starter:
        t = 0.0 if lead <= 5 else mid * (lead - 5) / 10 if lead <= 15 else mid + (wide - mid) * (min(lead, 25) - 15) / 10
    return math.exp(c + t)


# ------------------------------------------------------------------ the test
def pois_ge(lam, k):
    if k <= 0:
        return 1.0
    t, sm = math.exp(-lam), 0.0
    for i in range(k):
        sm += t
        t *= lam / (i + 1)
    return max(0.0, 1 - sm)


def table(P, H, bins=(0, 10, 25, 40, 60, 75, 90, 100.001)):
    P, H = np.array(P), np.array(H, float)
    out = []
    for lo, hi in zip(bins[:-1], bins[1:]):
        w = (P * 100 >= lo) & (P * 100 < hi)
        out.append((int(w.sum()), 100 * P[w].mean() if w.any() else float("nan"), 100 * H[w].mean() if w.any() else float("nan")))
    n = len(P)
    pc = np.clip(P, 0.01, 0.99)
    return {"n": n, "bins": out, "gap": sum(c * abs(a - b) for c, a, b in out if c) / max(1, n),
            "brier": float(((P - H) ** 2).mean()), "ll": float(-(H * np.log(pc) + (1 - H) * np.log(1 - pc)).mean()),
            "said": 100 * float(P.mean()), "landed": 100 * float(H.mean())}


NAME = {2: "end Q1", 4: "half", 6: "end Q3", 7: "mid Q4"}


def grade(R, W, shapes=None, s="tpm"):
    """every open rung at each mark: the clock's chance, this rule's, did it land"""
    G = {}
    c = NQ.COL[s]
    for r in R:
        sh = shapes.get((r["gid"], r["pid"])) if shapes is not None else None
        if shapes is not None and (not sh or sh.get(s) is None):
            continue
        mu = sh[s] if sh else r["mu"][s]
        if mu <= 0.05:
            continue
        fin = sum(x[c] for x in r["sg"])
        for b in (2, 4, 6, 7):
            x = sum(r["sg"][i][c] for i in range(b))
            f, lead = 1 - b / 8.0, abs(r["mg"][b - 1])
            m = mult(W[s], b, r["starter"], lead)
            for n in (1, 2, 3, 4, 5):
                pre = pois_ge(mu, n)
                if not (0.15 <= pre <= 0.90) or x >= n:
                    continue
                po = min(.99, max(.01, pois_ge(mu * f, n - x)))
                pn = min(.99, max(.01, pois_ge(mu * f * m, n - x)))
                keys = [NAME[b], "all four marks"] + (["from the half on", "from the half on, %d+" % n if n in (2, 3) else None] if b >= 4 else [])
                if b >= 4 and r["starter"] and lead >= 20:
                    keys.append("a starter, 20+ apart, from the half on")
                for k in keys:
                    if k:
                        g = G.setdefault(k, [[], [], []])
                        g[0].append(po)
                        g[1].append(pn)
                        g[2].append(1.0 if fin >= n else 0.0)
    return G


def show(G, title):
    print("\n== %s ==" % title)
    print("%-40s %7s | clock: gap brier logloss said landed | lead rule: gap brier logloss said landed" % ("", "rungs"))
    for k in ("end Q1", "half", "end Q3", "mid Q4", "all four marks", "from the half on", "from the half on, 2+", "from the half on, 3+",
              "a starter, 20+ apart, from the half on"):
        if k not in G:
            continue
        o, n = table(G[k][0], G[k][2]), table(G[k][1], G[k][2])
        print("%-40s %7d | %4.1f %.4f %.4f %5.1f %5.1f | %4.1f %.4f %.4f %5.1f %5.1f" % (
            k, o["n"], o["gap"], o["brier"], o["ll"], o["said"], o["landed"], n["gap"], n["brier"], n["ll"], n["said"], n["landed"]))
    o, n = table(G["from the half on"][0], G["from the half on"][2]), table(G["from the half on"][1], G["from the half on"][2])
    print("from the half on, by what was said:  band   count said landed (clock) | count said landed (lead rule)")
    for (c1, a1, h1), (c2, a2, h2), lab in zip(o["bins"], n["bins"], ("0-10", "10-25", "25-40", "40-60", "60-75", "75-90", "90+")):
        print("     %-6s  %6d  %5.1f  %5.1f   |  %6d  %5.1f  %5.1f" % (lab, c1, a1, h1, c2, a2, h2))


def test():
    pos = NQ.positions((NQ.CUR - 1, NQ.CUR))
    prev, cur = NQ.load(NQ.CUR - 1), NQ.load(NQ.CUR)
    Rp, Rc = rows(prev, pos), rows(cur, pos)
    W = fit_rows(Rp)
    print("made threes. fitted on %d man-games of last season; graded on %d of this one" % (len(Rp), len(Rc)))
    print("  the rule [c, mid, wide] at 24, 30, 36, 42 minutes:", W["tpm"])
    show(grade(Rc, W), "blind: fitted on last season, graded on this one (pregame number: his own average)")
    import live_pct
    T = json.load(open(os.path.join(D, "site", "ticket.json")))
    done = {g: dict(e, done=0) for g, e in T.items() if isinstance(e, dict) and e.get("sp") == "nba" and e.get("done")}
    S = live_pct.shapes(done)
    shapes = {(g, p): v for g, m in S.items() for p, v in m.items() if not g.startswith("_")}
    first = min((cur[g]["d"] for g in S if g in cur), default="9999")
    W2 = fit_rows(Rp + rows({g: G for g, G in cur.items() if G["d"] < first}, pos))
    show(grade([r for r in Rc if r["gid"] in S], W2, shapes),
         "the board's own kept pregame reads: %d games from %s on (rule fitted on the nights before)" % (len(S), first))


if __name__ == "__main__":
    if "--test" in sys.argv:
        test()
