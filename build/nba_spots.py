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
   down. The bar on the case is set by the blind backtest
   (build/nba_spots.py --test: the 2026-27 season walked forward with the
   fit frozen, DraftKings' closing main line off BettingPros, the over at
   -200 to +200), written to data/models/nba_spots.json with what legs over
   it won and paid. ticket.py lists every leg over the bar, ranked by case;
   a night with none over it lists its single strongest leg, marked under
   the bar. The reasons ride in site/ticket.json and are not drawn.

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
HIT_BAR = 0.57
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


def gather():
    """[(day, gid, pid, mk, line, odds, p, case, up keys, down keys, won)]: every
       DraftKings closing over (and double-double) at -200 to +200 this
       season, read blind the way the scorer reads tonight"""
    import nba_props as NP
    import nba_props_grade as G
    J = json.load(open(NP.MODEL))
    M = J["model"]
    lrate, lpace = NP.league_start(NP.TRAIN[-1])
    prior, lrate, lpace = NP.walk(NP.TRAIN[-1], {}, lrate, lpace).final()
    tied, miss, ng = G.bp_tie(NP.TEST)
    IS = NP.InSeason(M)
    rows = []

    def visit(gid, rec, S, rs):
        day = rec[0][:10]
        IS.at(day)
        A, H = rec[1], rec[2]
        new = []
        P = tied.get(gid) or {}
        cxs = None
        for r, m, xs, xm in rs:
            if m["n"] < 3 or m["smin"] < 15:
                continue
            d = NP.draw(M, xs, xm, NP.rng_for(gid, r[0]), n=4000, lv=S.level)
            got = NP.got_of(r)
            new += NP.main_rows(m, d, got)
            px = P.get(r[0])
            if not px:
                continue
            if cxs is None:
                out = {}
                for side, t in (("away", A), ("home", H)):
                    inbox = {x[0] for x in rec[5] if x[1] == side}
                    out[side] = [p for p in S.regulars(t) if p not in inbox]
                day_t = NP.T(rec[0])
                cxs = NP.Season.cross({"away": S.context(A, H, False, day_t, out["away"]), "home": S.context(H, A, True, day_t, out["home"])})
            side = r[1]
            club, opp = (A, H) if side == "away" else (H, A)
            cx, ocx = cxs[side], cxs["home" if side == "away" else "away"]
            mp = float(d["mp"])
            n10 = sum(1 for x in ("pts", "reb", "ast") if got[x] >= 10)
            for mk, (line, oo, uo) in px.items():
                if not playable(oo):
                    continue
                if mk == "dd":
                    pd = float(d["dd"].mean())
                    p = IS.recal("dd", pd, NP.own_dd(m, pd))
                    k, won = 0, int(n10 >= 2)
                else:
                    if line is None or mk not in NP.KMAX:
                        continue
                    k = int(math.floor(line)) + 1
                    if float(line).is_integer() and got[mk] == line:
                        continue
                    c = NP.sf(d[mk], NP.KMAX[mk])
                    if k >= len(c):
                        continue
                    h = NP.own_curve(m, mk, c)
                    key = NP.MAIN.get((mk, k))
                    p = IS.recal(key, float(c[k]), float(h[k])) if key else NP.recal(M, mk, float(c[k]), float(h[k]))
                    won = int(got[mk] >= k)
                up, down = factors(M, m, cx, ocx, xs, mp, mk, k, club, opp)
                rows.append((day, gid, r[0], mk, line, oo, p, case(p, up, down), [a for a, _ in up], [a for a, _ in down], won))
        IS.add(day, new)
    NP.walk(NP.TEST, prior, lrate, lpace, visit, M)
    return rows


def cell(R):
    if not R:
        return {"n": 0}
    w = sum(r[10] for r in R)
    u = sum(payout(r[5]) if r[10] else -1.0 for r in R)
    return {"n": len(R), "w": w, "pct": round(100.0 * w / len(R), 1), "price_said": round(100.0 * sum(implied(r[5]) for r in R) / len(R), 1),
            "model_said": round(100.0 * sum(r[6] for r in R) / len(R), 1), "units": round(u, 1), "roi": round(100.0 * u / len(R), 1)}


def eligible(r):
    """the ticket's own markets (no blocks ladder on the card), at the floor"""
    return r[3] != "blk" and r[6] >= (P_MIN if american(r[5]) < 0 else P_MIN_PLUS)


def test():
    import pickle
    rows = gather()
    if "--keep" in sys.argv:
        pickle.dump(rows, open(sys.argv[sys.argv.index("--keep") + 1], "wb"))
    return judge(rows)


def judge(rows):
    import nba_props as NP
    E = [r for r in rows if eligible(r)]
    split = "2026-12-01"
    first, last = [r for r in E if r[0] < split], [r for r in E if r[0] >= split]
    # the bar: the lowest case at which every leg over it, before Dec 1,
    # won more often than its price said (so made money at flat stakes);
    # the legs from Dec 1 on are the bar's own blind check
    grid = [round(x, 3) for x in np.arange(0.50, 0.90, 0.01)]
    by = []
    for b in grid:
        f = cell([r for r in first if r[7] >= b])
        by.append({"bar": b, "first": f, "last": cell([r for r in last if r[7] >= b]), "all": cell([r for r in E if r[7] >= b])})
    # the bar answers "will it hit" (Jose's rule): the lowest case at which
    # the legs over it, before Dec 1, won HIT_BAR or more on 200+ legs; the
    # legs from Dec 1 on are its own blind check. Units are reported, never
    # the gate (the blind test found no bar that beat the close: see units)
    pick = None
    for x in by:
        if x["first"].get("n", 0) >= 200 and x["first"]["pct"] >= 100 * HIT_BAR:
            pick = x["bar"]
            break
    nights = {}
    for r in E:
        nights.setdefault(r[0], []).append(r)
    top = [max(v, key=lambda r: r[7]) for v in nights.values()]
    fac = {}
    for r in E:
        n = len(set(r[8])) - len(set(r[9]))
        fac.setdefault(min(max(n, -1), 3), []).append(r)
    pband = {}
    for r in E:
        pband.setdefault(int(r[6] * 20) * 5, []).append(r)
    mk = {}
    for r in E:
        if pick is not None and r[7] >= pick:
            mk.setdefault(r[3], []).append(r)
    out = {"season": "2026-27 to %s, blind: fit frozen (%s), walked forward; DraftKings' closing main line (BettingPros), the over at %d to +%d" % (
               max(r[0] for r in rows), NP.TRAIN[-1], LO, HI),
           "rule": "model %d%%+ (%d%%+ at plus money); case = model + %.2f a push up - %.2f a pull down" % (100 * P_MIN, 100 * P_MIN_PLUS, CASE_W, CASE_W),
           "eligible": cell(E), "bar": pick, "over_bar": cell([r for r in E if pick is not None and r[7] >= pick]),
           "over_bar_since_dec1": cell([r for r in last if pick is not None and r[7] >= pick]),
           "nightly_best": cell(top), "by_bar": by,
           "by_factors": {str(k): cell(v) for k, v in sorted(fac.items())},
           "by_model": {"%d-%d" % (k, k + 5): cell(v) for k, v in sorted(pband.items())},
           "over_bar_by_market": {k: cell(v) for k, v in sorted(mk.items())},
           "per_night": round(len([r for r in E if pick is not None and r[7] >= pick]) / max(len(nights), 1), 1)}
    json.dump(out, open(OUT, "w"), indent=1)
    return out


if __name__ == "__main__":
    if "--test" in sys.argv:
        o = test()
        print(json.dumps({k: v for k, v in o.items() if k != "by_bar"}, indent=1))
