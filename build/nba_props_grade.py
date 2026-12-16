"""The NBA prop read held against the books' own prices, as they pile up.

   The blind test (build/nba_props.py --train) shows the model reads a man's
   night better than his season average does. Whether it beats the price is a
   different question, and only the prices kept since Dec 16, 2026 can answer
   it. For every finished game with all three files --

     data/nba_props/<gid>.json    the model's read, frozen at the tip
     data/nba_prices/<gid>.json   every price at DraftKings, Caesars and
                                  Fanatics, open and close (nba_prices.py)
     data/nba_box/2027.json       what happened (nba_box.py)

   -- each X+ rung, double- and triple-double, head to head and
   points-together price is graded twice: the model's chance against what
   happened, and the price's own % against it. A man who did not play is
   void; a head to head that ties is a push.

   Per market and book, at the open and at the close:
     n, model log loss and Brier, the price's (its vig left in)
     the LEAN calls the ticket would make there (build/ticket.py's cut-offs):
     won-lost, units on a one-unit stake, ROI, and what the price said

   A market "beats_close" once DraftKings' closing prices have 150+ LEAN calls
   in it and those calls won more often than the close said and made money.
   ticket.py lets that market say TAKE; until then it stops at LEAN.

   Writes data/models/nba_props_prices.json.

       python3 build/nba_props_grade.py
"""
import glob
import json
import math
import os
import sys

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
import nba_box
import nba_props as NP
from ticket import PROP_LEAN, PROP_MAX, PROP_MIN, implied, prop_lean

OUT = os.path.join(D, "data", "models", "nba_props_prices.json")
LADDER = ("pts", "reb", "ast", "tpm", "pr", "pa", "ra", "pra")
H2HK = {"Points": "pts", "Rebounds": "reb", "Assists": "ast", "Three Pointers": "tpm", "Blocks": "blk", "Points + Rebounds + Assists": "pra"}
MIN_CALLS = 150


def load(p):
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        return {}


def payout(o):
    n = int(str(o).replace("−", "-").replace("+", ""))
    return 100.0 / -n if n < 0 else n / 100.0


def actual(box):
    got = {}
    for r in box[5]:
        g = {"pts": r[5], "reb": r[6], "ast": r[7], "tpm": r[8], "blk": r[13] if len(r) > 13 else 0}
        for k, parts in NP.COMBO.items():
            g[k] = sum(g[x] for x in parts)
        n10 = sum(1 for x in ("pts", "reb", "ast") if g[x] >= 10)
        g["dd"], g["td"] = int(n10 >= 2), int(n10 >= 3)
        got[r[0]] = g
    return got


def h2h_kind(t):
    if "spread" in (t or "").lower():
        return None
    for name, k in sorted(H2HK.items(), key=lambda x: -len(x[0])):
        if ("Most %s H2H" % name) in (t or ""):
            return k
    return None


def graded(gid):
    """[(market, book, snap, p_model, odds, won 0/1)] for one game"""
    R = load(os.path.join(D, "data", "nba_props", "%s.json" % gid))
    Pr = load(os.path.join(D, "data", "nba_prices", "%s.json" % gid))
    box = nba_box.load(nba_box.CUR).get(gid)
    if not R or not Pr or not box:
        return []
    got = actual(box)
    men = R.get("men") or {}
    out = []
    for snap in ("open", "close"):
        S = Pr.get(snap) or {}
        for book in ("dk", "czr", "fan"):
            for pid, kinds in (S.get(book) or {}).items():
                me, g = men.get(pid), got.get(pid)
                if not me or g is None:
                    continue                       # no read, or he did not play
                for k, rungs in kinds.items():
                    if k in LADDER:
                        for v, o in rungs.items():
                            if not v.isdigit() or implied(o) is None:
                                continue
                            out.append((k, book, snap, NP.p_at(me["sf"][k], int(v)), o, int(g[k] >= int(v))))
                    elif k in ("dd", "td") and isinstance(rungs, dict) and rungs.get("y") and implied(rungs["y"]) is not None:
                        out.append((k, book, snap, me[k], rungs["y"], g[k]))
        # head to head, two rows a pair
        hh = S.get("h2h") or []
        for i in range(0, len(hh) - 1, 2):
            a, b = hh[i], hh[i + 1]
            k = h2h_kind(a[0])
            if not k or a[0] != b[0]:
                continue
            pa = (R.get("h2h") or {}).get("%s|%s|%s" % (k, a[1], b[1]))
            ga, gb = got.get(str(a[1])), got.get(str(b[1]))
            if pa is None or ga is None or gb is None or ga[k] == gb[k]:
                continue
            for x, p, w in ((a, pa, ga[k] > gb[k]), (b, 1 - pa, gb[k] > ga[k])):
                if implied(x[2]) is not None:
                    out.append(("h2h_" + k, "dk", snap, p, x[2], int(w)))
        for c in S.get("combo") or []:
            if c.get("k") != "pts":
                continue
            both = (R.get("both") or {}).get("%s|%s" % (c["a"], c["b"])) or {}
            ga, gb = got.get(str(c["a"])), got.get(str(c["b"]))
            if ga is None or gb is None:
                continue
            for v, o in (c.get("ln") or {}).items():
                if v in both and implied(o) is not None:
                    out.append(("together", "dk", snap, both[v], o, int(ga["pts"] + gb["pts"] >= int(v))))
    return out


def summary(rows):
    n = len(rows)
    if not n:
        return {"n": 0}
    ll = lambda q, y: -(y * math.log(q) + (1 - y) * math.log(1 - q))
    cl = lambda q: min(max(q, 1e-4), 1 - 1e-4)
    out = {"n": n,
           "logloss_model": round(sum(ll(cl(r[3]), r[5]) for r in rows) / n, 4),
           "logloss_price": round(sum(ll(cl(implied(r[4])), r[5]) for r in rows) / n, 4),
           "brier_model": round(sum((r[3] - r[5]) ** 2 for r in rows) / n, 4),
           "brier_price": round(sum((implied(r[4]) - r[5]) ** 2 for r in rows) / n, 4)}
    calls = [r for r in rows if prop_lean(r[3], implied(r[4]))]
    if calls:
        w = sum(r[5] for r in calls)
        u = sum(payout(r[4]) if r[5] else -1.0 for r in calls)
        out["lean"] = {"n": len(calls), "w": w, "l": len(calls) - w, "pct": round(100.0 * w / len(calls), 1),
                       "price_said": round(100.0 * sum(implied(r[4]) for r in calls) / len(calls), 1),
                       "model_said": round(100.0 * sum(r[3] for r in calls) / len(calls), 1),
                       "units": round(u, 2), "roi": round(100.0 * u / len(calls), 1)}
    return out


def main():
    gids = sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(D, "data", "nba_props", "*.json")))
    rows = []
    games = 0
    for g in gids:
        r = graded(g)
        if r:
            games += 1
            rows += r
    by = {}
    for r in rows:
        by.setdefault(r[0], {}).setdefault("%s_%s" % (r[1], r[2]), []).append(r)
    markets = {}
    for mk, books in sorted(by.items()):
        m = {k: summary(v) for k, v in sorted(books.items())}
        c = (m.get("dk_close") or {}).get("lean") or {}
        m["beats_close"] = bool(c.get("n", 0) >= MIN_CALLS and c["pct"] > c["price_said"] and c["units"] > 0)
        markets[mk] = m
    out = {"games": games, "rows": len(rows), "markets": markets,
           "rule": "TAKE allowed in a market once DraftKings' closing prices hold %d+ LEAN calls (model %d to %d points over the price, model %d%%+) that won more often than the close said and made money" %
                   (MIN_CALLS, round(100 * PROP_LEAN), round(100 * PROP_MAX), round(100 * PROP_MIN))}
    if "--dry" not in sys.argv:
        json.dump(out, open(OUT, "w"), indent=1, sort_keys=True)
    print("nba props vs prices: %d games, %d prices graded; TAKE on: %s" % (games, len(rows), ", ".join(k for k, v in markets.items() if v["beats_close"]) or "none"))


if __name__ == "__main__":
    main()
