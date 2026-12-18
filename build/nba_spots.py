"""NBA spots: the legs at playable prices the model says hit (Jose,
   Dec 17, 2026: "TAKE only ever lands on -1000 to -4000 ... I will never bet
   those"; Dec 18: judged on the model's own hit rate, never the close).

   Every man on every game, every night: each over DraftKings posts at
   -200 to +200 (the ladder's X+ rungs and the double-double) whose chance
   from the prop model (build/nba_props.py, the read through its hit map,
   the same chance the ticket's TAKE/LEAN/PASS uses) is 50%+ is a spot.
   The night's list is every spot, ranked by that chance alone; no price,
   edge or return gate. A night with none lists its single likeliest leg at
   -200 to +200, marked under. Nothing worse than -200 is ever listed.

   The game situations that push the chance up, each read off the model's
   own inputs, ride beside each spot as its reasons (kept for chat, not
   drawn; they do not move the rank):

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

   The test (data/models/nba_spots.json, refit with the hit map): every main
   line of the season at -200 to +200, read blind, the chance through the
   map fit on the days before; how often the legs at 50%+ hit, by band.

       python3 build/nba_spots.py --test     the blind test
"""
import json
import math
import os
import sys

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
OUT = os.path.join(D, "data", "models", "nba_spots.json")
LO, HI = -200, 200
P_MIN = 0.50           # the model says it hits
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


# ------------------------------------------------------------ the test ---
def cell(R):
    """R: [(won, p)]"""
    if not R:
        return {"n": 0}
    w = sum(r[0] for r in R)
    return {"n": len(R), "w": w, "pct": round(100.0 * w / len(R), 1), "model_said": round(100.0 * sum(r[1] for r in R) / len(R), 1)}


BANDS = [(0.50, 0.55), (0.55, 0.60), (0.60, 0.65), (0.65, 1.01)]


def judge(rows, pc):
    """how often the spots hit, blind: every main line at -200 to +200 the
       model, through the map fit on the days before, gave 50%+; rows and pc
       from build/nba_props.py's calib_rows() and calib_walk()"""
    E = [dict(r, p=p) for r, p in zip(rows, pc)
         if r["mk"] != "blk" and r["elig"] and playable(r["oo"]) and p >= P_MIN]
    days = sorted({r["day"] for r in E})
    dec = "2026-12-01"
    C = lambda R: cell([(r["won"], r["p"]) for r in R])
    out = {"season": "2026-27 to %s, blind: every main line posted at %d to +%d, the model's chance through its hit map fit on "
                     "the days before" % (days[-1] if days else "-", LO, HI),
           "rule": "the model %d%%+; ranked by the model's chance alone" % (100 * P_MIN),
           "spots": C(E), "spots_since_dec1": C([r for r in E if r["day"] >= dec]),
           "bands": {"%d-%d" % (100 * lo, min(100, 100 * hi)): C([r for r in E if lo <= r["p"] < hi]) for lo, hi in BANDS},
           "per_night": round(len(E) / max(len(days), 1), 1)}
    json.dump(out, open(OUT, "w"), indent=1)
    return out


def test():
    import nba_props as NP
    rows = NP.calib_rows()
    return judge(rows, NP.calib_walk(rows))


if __name__ == "__main__":
    if "--test" in sys.argv:
        o = test()
        print(json.dumps(o, indent=1))
