"""NBA spots: the legs at playable prices with the strongest case (Jose,
   Dec 17, 2026: "TAKE only ever lands on -1000 to -4000 ... I will never bet
   those").

   Every man on every game, every night: each over DraftKings posts at
   -200 to +200 (the ladder's X+ rungs and the double-double) is a
   candidate. Its case is the prop model's chance (build/nba_props.py, the
   same read the ticket's TAKE/LEAN/PASS uses) and the game situations that
   push that chance up, each read off the model's own inputs, never a new
   rule on top:

     minutes   his projected minutes 4%+ over his season's (who is out on
               his club is why)
     usage     his club's men who are out leave 2%+ more of the stat to him
     defense   the other club has allowed 2%+ more of the stat to his
               position than those men usually make
     pace      the two clubs' pace adds 1%+
     form      his last ten and last three add 3%+ over his season rate
     big out   the other club's centers are out (2%+ on the stat)
     short     the other club is missing regulars (2%+)
     rest      two days' rest, or the other club on a back-to-back
     own       he has hit this rung in 60%+ of his games this season (8+)

   and the ones that pull it down (his own back-to-back, a first game back
   from injury, listed questionable) are kept beside them.

   case = the model's chance + CASE_W for each push up - CASE_W for each pull
   down. The chance is the read through the price map (Dec 18, 2026,
   build/nba_props.py cal()). The bar on the case is walk-forward on money:
   each night's legs are held to the bar at which the nights before it made
   the most at flat stakes, DraftKings' closing price, the over at -200 to
   +200 (200+ legs over it); data/models/nba_spots.json keeps the bar, what
   the legs over it won and paid, and ROI's 95% interval (nights resampled).
   It is refit with the price map when a day of closes lands. ticket.py lists
   every leg over the bar, ranked by case; a night with none over it lists
   its single strongest leg, marked under the bar. The reasons ride in
   site/ticket.json and are not drawn.

       python3 build/nba_spots.py --test     the backtest and the bar
"""
import json
import math
import os
import sys

import numpy as np

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
OUT = os.path.join(D, "data", "models", "nba_spots.json")
LO, HI = -200, 200
P_MIN, P_MIN_PLUS = 0.55, 0.45
CASE_W = 0.02
SN = {"pts": "points", "reb": "rebounds", "ast": "assists", "tpm": "threes", "blk": "blocks"}
POSN = {"G": "guards", "F": "forwards", "C": "centers"}
COMBO = {"pr": ["pts", "reb"], "pa": ["pts", "ast"], "ra": ["reb", "ast"], "pra": ["pts", "reb", "ast"], "dd": ["pts", "reb", "ast"]}


def american(o):
    try:
        return int(str(o).replace("−", "-").replace("+", ""))
    except (TypeError, ValueError):
        return None


def playable(o):
    n = american(o)
    return n is not None and (LO <= n <= -100 or 100 <= n <= HI)


def contrib(M, xs, mk):
    """each input's push on the market's mean (log), the stats' shares weighed"""
    sf = M["sfeat"]
    parts = COMBO.get(mk, [mk])
    out = {}
    wt = {}
    for s in parts:
        w = M["stats"][s]["w"]
        wt[s] = math.exp(w[0] + sum(a * b for a, b in zip(w[1:], xs[s])))
    tot = sum(wt.values()) or 1.0
    for s in parts:
        w = M["stats"][s]["w"]
        for j, f in enumerate(sf):
            out[f] = out.get(f, 0.0) + (wt[s] / tot) * w[1 + j] * xs[s][j]
    return out


def factors(M, m, cx, ocx, xs, mp, mk, k, club, opp, out_names=None, opp_out_names=None, news=None):
    """(up, down): [(key, plain reason)] for one man's rung k+ in market mk"""
    c = contrib(M, xs, mk)
    parts = COMBO.get(mk, [mk])
    st = " + ".join(SN[s] for s in parts) if mk != "dd" else "points, rebounds and assists"
    up, down = [], []
    dm = mp / max(m["smin"], 1.0) - 1
    if dm >= 0.04:
        why = (" with %s out" % ", ".join(out_names[:3])) if out_names else ""
        up.append(("minutes", "%.0f minutes projected, %+.0f on his season%s" % (mp, mp - m["smin"], why)))
    elif dm <= -0.06:
        down.append(("minutes", "%.0f minutes projected, %+.0f on his season" % (mp, mp - m["smin"])))
    if c.get("vac", 0) >= 0.02:
        up.append(("usage", "%s out leaves %s more of the %s" % (", ".join(out_names[:3]) if out_names else "%s regulars" % club, "him", st)))
    if c.get("opp", 0) >= 0.02:
        up.append(("defense", "%s has given %s %.0f%% more %s than they usually make" % (opp, POSN.get(m["pos"], "his position"), 100 * (math.exp(c["opp"]) - 1), st)))
    elif c.get("opp", 0) <= -0.03:
        down.append(("defense", "%s holds %s under their usual %s" % (opp, POSN.get(m["pos"], "his position"), st)))
    if c.get("pace", 0) >= 0.01:
        up.append(("pace", "fast game: the two clubs' pace adds %.0f%%" % (100 * (math.exp(c["pace"]) - 1))))
    fm = c.get("l10", 0) + c.get("l3", 0)
    if fm >= 0.03:
        up.append(("form", "in form: his last ten and last three run %.0f%% over his season" % (100 * (math.exp(fm) - 1))))
    elif fm <= -0.04:
        down.append(("form", "cold: his last ten run under his season"))
    if c.get("opp_c_out", 0) >= 0.02 or (ocx.get("c_out", 0) >= 0.5 and (set(parts) & {"reb", "pts"})):
        up.append(("big", "%s's centers are out" % opp))
    if c.get("opp_out", 0) >= 0.02:
        up.append(("short", "%s is short-handed%s" % (opp, (": " + ", ".join(opp_out_names[:3]) + " out") if opp_out_names else "")))
    if cx.get("rest2"):
        up.append(("rest", "two days' rest"))
    if ocx.get("b2b") and not cx.get("b2b"):
        up.append(("rest", "%s on the second night of a back-to-back" % opp))
    if cx.get("b2b"):
        down.append(("b2b", "%s on the second night of a back-to-back" % club))
    if m.get("back"):
        down.append(("back", "first games back from missing time"))
    if (news or {}).get("st") == "questionable":
        down.append(("q", "listed questionable"))
    g = m.get("g") or []
    if mk == "dd":
        hits = sum(1 for x in g if sum(1 for i in (1, 2, 3) if x[i] >= 10) >= 2)
    else:
        idx = {"pts": 1, "reb": 2, "ast": 3, "tpm": 4, "blk": 5}
        hits = sum(1 for x in g if sum(x[idx[s]] for s in parts) >= k)
    if len(g) >= 8 and hits / len(g) >= 0.6:
        up.append(("own", "hit it in %d of %d games this season" % (hits, len(g))))
    return up, down


def case(p, up, down):
    return p + CASE_W * (len({k for k, _ in up}) - len({k for k, _ in down}))


def bar():
    try:
        return json.load(open(OUT)).get("bar")
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------ the test ---
def payout(o):
    n = american(o)
    return 100.0 / -n if n < 0 else n / 100.0


def implied(o):
    n = american(o)
    return -n / (-n + 100.0) if n < 0 else 100.0 / (n + 100)


def cell(R):
    """R: [(odds, won, p)]"""
    if not R:
        return {"n": 0}
    w = sum(r[1] for r in R)
    u = sum(payout(r[0]) if r[1] else -1.0 for r in R)
    return {"n": len(R), "w": w, "pct": round(100.0 * w / len(R), 1), "price_said": round(100.0 * sum(implied(r[0]) for r in R) / len(R), 1),
            "model_said": round(100.0 * sum(r[2] for r in R) / len(R), 1), "units": round(u, 1), "roi": round(100.0 * u / len(R), 1)}


def boot(R, n=4000, seed=7):
    """ROI's 95% interval, resampling whole nights. R: [(day, odds, won)]"""
    by = {}
    for d, o, w in R:
        by.setdefault(d, []).append(payout(o) if w else -1.0)
    ds = sorted(by)
    if not ds:
        return None
    rng = np.random.default_rng(seed)
    S = []
    for _ in range(n):
        x = [u for i in rng.integers(0, len(ds), len(ds)) for u in by[ds[i]]]
        S.append(sum(x) / len(x))
    return [round(100 * float(v), 1) for v in np.percentile(S, [2.5, 97.5])]


GRID = [round(x, 2) for x in np.arange(0.50, 0.80, 0.01)]
BAR_N = 200


def pick_bar(L):
    """the bar the legs L (before the day) made the most at flat stakes over, 200+ of them"""
    best = None
    for b in GRID:
        S = [r for r in L if r["case"] >= b]
        if len(S) < BAR_N:
            break
        u = sum(payout(r["oo"]) if r["won"] else -1.0 for r in S) / len(S)
        if best is None or u > best[1]:
            best = (b, u)
    return best[0] if best else None


def judge(rows, pc):
    """the spots' bar, walk-forward: each night's legs are held to the bar
       the nights before it set (the case off the price-mapped chance);
       rows and pc from build/nba_props.py's calib_rows() and calib_walk()"""
    E = []
    for r, p in zip(rows, pc):
        if r["mk"] == "blk" or not r["elig"] or not playable(r["oo"]) or p < (P_MIN if american(r["oo"]) < 0 else P_MIN_PLUS):
            continue
        E.append(dict(r, p=p, case=p + CASE_W * (len(r["up"]) - len(r["down"]))))
    days = sorted({r["day"] for r in E})
    took, bars = [], {}
    for d in days:
        b = pick_bar([r for r in E if r["day"] < d])
        bars[d] = b
        if b is not None:
            took += [r for r in E if r["day"] == d and r["case"] >= b]
    bar = pick_bar(E)
    dec = "2026-12-01"
    T = lambda R: dict(cell([(r["oo"], r["won"], r["p"]) for r in R]), ci95=boot([(r["day"], r["oo"], r["won"]) for r in R]),
                       nights=len({r["day"] for r in R}))
    out = {"season": "2026-27 to %s, blind: DraftKings' closing main line (BettingPros), the over at %d to +%d, the read through the price map "
                     "fit on the days before" % (days[-1] if days else "-", LO, HI),
           "rule": "model %d%%+ (%d%%+ at plus money), mapped; case = mapped chance + %.2f a push up - %.2f a pull down; the bar is the case "
                   "the nights before made the most over at flat stakes (%d+ legs); a night with none lists its strongest" % (
                       100 * P_MIN, 100 * P_MIN_PLUS, CASE_W, CASE_W, BAR_N),
           "bar": bar, "eligible": cell([(r["oo"], r["won"], r["p"]) for r in E]),
           "walk_forward": T(took), "walk_forward_since_dec1": T([r for r in took if r["day"] >= dec]),
           "bars": bars, "per_night": round(len([r for r in E if bar is not None and r["case"] >= bar and r["day"] >= dec]) /
                                            max(len({r["day"] for r in E if r["day"] >= dec}), 1), 1),
           "by_bar": [{"bar": b, "all": cell([(r["oo"], r["won"], r["p"]) for r in E if r["case"] >= b])} for b in GRID]}
    json.dump(out, open(OUT, "w"), indent=1)
    return out


def test():
    import nba_props as NP
    rows = NP.calib_rows()
    return judge(rows, NP.calib_walk(rows))


if __name__ == "__main__":
    if "--test" in sys.argv:
        o = test()
        print(json.dumps({k: v for k, v in o.items() if k not in ("by_bar", "bars")}, indent=1))
