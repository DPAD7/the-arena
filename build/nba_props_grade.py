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
from ticket import implied

# the price test's own rule (information only: no call on the ticket reads it
# since Dec 18, 2026, when props went to the model's own hit rate)
PROP_LEAN = 0.05        # the model 5+ points over the price's own %
PROP_MIN = 0.25         # and never on a long shot the model gives under 25%
PROP_MAX = 0.15         # a gap of more than 15 points is news the model does not have


def prop_lean(p, b):
    return p is not None and b is not None and p >= PROP_MIN and PROP_LEAN <= p - b <= PROP_MAX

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


# ------------------------------------------- the whole season, off BettingPros ---
# The kept prices above start Dec 16, 2026. BettingPros holds DraftKings'
# closing main line on every man and game (build/nba_bp_prices.py,
# data/nba_bp/<date>.json), so the season so far is graded blind: the season
# is walked forward with the fit frozen (trained on 2024-25 and 2025-26 only),
# each priced man drawn before his game exactly as the scorer draws him, and
# his chance at DraftKings' closing line held against the close.
#
#   log loss    the model's P(over) against the close's own, the vig taken
#               out (over and under scaled to 100%); the double-double is
#               posted yes only, so its close keeps its vig
#   bets        each side of each line, at its own closing price: edge is
#               the model's % less the price's (vig in, what is paid); the
#               LEAN rule (5 to 15 over, model 25%+) and the bands 3-5, 5-10,
#               10-15, 15+, by market and over/under, won-lost and units
#   check       the same, 2025-26, on a fit from 2024-25 alone, so a cell
#               that paid this season is seen to pay on a second season too
#
# A cell (market, side, band) may TAKE when this season it holds 150+ bets
# that made money and won more often than the close said, and the 2025-26
# check did not lose money in it (30+ bets there). Those cells go to "take".
BPDIR = os.path.join(D, "data", "nba_bp")
BPMK = ("pts", "reb", "ast", "tpm", "blk", "pr", "pa", "ra", "pra", "dd")
BANDS = (("3-5", 0.03, 0.05), ("5-10", 0.05, 0.10), ("10-15", 0.10, 0.15), ("15+", 0.15, 9.0))
BPT = {"GSW": "GS", "NOR": "NO", "NOP": "NO", "NYK": "NY", "PHO": "PHX", "UTH": "UTAH", "UTA": "UTAH",
       "WAS": "WSH", "SAS": "SA", "BRK": "BKN", "CHO": "CHA"}
TAKE_N, CHECK_N = 150, 30
DRAWN = 4000


def bp_days(season):
    lo, hi = {2027: ("2026-10-01", "2027-07-01"), 2026: ("2025-10-01", "2026-07-01")}[season]
    out = []
    for f in sorted(glob.glob(os.path.join(BPDIR, "20*.json"))):
        d = os.path.basename(f)[:-5]
        if lo <= d < hi:
            out.append(load(f))
    return out


def bp_tie(season):
    """BettingPros' rows tied to ESPN: {gid: {pid: {mk: (line, over, under)}}}, and the untied"""
    import whoname
    B = nba_box.load(season)
    names = load(os.path.join(BPDIR, "names.json"))
    people = load(os.path.join(D, "data", "nba_people.json"))
    bykey = {}
    for gid, rec in B.items():
        bykey.setdefault(frozenset((rec[1], rec[2])), []).append((NP.T(rec[0]), gid))
    out, miss, games = {}, {}, set()
    for x in bp_days(season):
        evg = {}
        for eid, e in (x.get("events") or {}).items():
            k = frozenset((BPT.get(e["away"], e["away"]), BPT.get(e["home"], e["home"])))
            t = NP.T(str(e["t"]).replace(" ", "T") + "Z")
            hit = [g for when, g in bykey.get(k, []) if abs((when - t).total_seconds()) < 14 * 3600]
            if hit:
                evg[str(eid)] = hit[0]
        men = {}
        for mk, rows in (x.get("dk") or {}).items():
            for r in rows:
                gid = evg.get(str(r[0]))
                if not gid:
                    miss["no game"] = miss.get("no game", 0) + 1
                    continue
                games.add(gid)
                if gid not in men:
                    rec = B[gid]
                    m = {}
                    for p in rec[5] + rec[6]:
                        m.setdefault(whoname.key(names.get(p[0], "")), set()).add(p[0])
                    men[gid] = m
                club = BPT.get(r[3], r[3])
                ids = men[gid].get(whoname.key(r[2])) or ({people["%s|%s" % (r[2], club)]} if "%s|%s" % (r[2], club) in people else set())
                if len(ids) != 1:
                    miss[r[2]] = miss.get(r[2], 0) + 1
                    continue
                out.setdefault(gid, {}).setdefault(next(iter(ids)), {})[mk] = (r[4], r[5], r[6])
    return out, miss, len(games)


def bp_rows(season, M, prior, lrate, lpace):
    """[(mk, side, p_model, odds, won, q_close_novig)] for every priced man who
       played, the season walked forward with the fit frozen; the over side
       carries the line's log-loss pair"""
    tied, miss, ng = bp_tie(season)
    rows = []

    def visit(gid, rec, S, rs):
        P = tied.get(gid)
        if not P:
            return
        for r, m, xs, xm in rs:
            px = P.get(r[0])
            if not px or m["n"] < 1:
                continue
            d = NP.draw(M, xs, xm, NP.rng_for(gid, r[0]), n=DRAWN, lv=S.level)
            g = {"pts": r[5], "reb": r[6], "ast": r[7], "tpm": r[8], "blk": r[13] if len(r) > 13 else 0}
            for k, parts in NP.COMBO.items():
                g[k] = sum(g[x] for x in parts)
            g["dd"] = int(sum(1 for x in ("pts", "reb", "ast") if g[x] >= 10) >= 2)
            for mk, (line, oo, uo) in px.items():
                if mk == "dd":
                    if implied(oo) is None:
                        continue
                    p = NP.recal(M, "dd", float(d["dd"].mean()))
                    rows.append((mk, "over", p, oo, g["dd"], implied(oo)))
                    continue
                if line is None or implied(oo) is None or implied(uo) is None:
                    continue
                v = d[mk]
                push = float((v == line).mean()) if float(line).is_integer() else 0.0
                if float(line).is_integer() and g[mk] == line:
                    continue                    # a push: void
                po = float((v > line).mean()) / (1 - push) if push < 1 else 0.5
                po = NP.recal(M, mk, po)          # the market's map (the 2025-26 check's fit has none)
                io, iu = implied(oo), implied(uo)
                qo = io / (io + iu)
                won = int(g[mk] > line)
                rows.append((mk, "over", po, oo, won, qo))
                rows.append((mk, "under", 1 - po, uo, 1 - won, 1 - qo))
    NP.walk(season, prior, lrate, lpace, visit, M)
    return rows, miss, ng


def bp_cell(rs):
    if not rs:
        return {"n": 0}
    w = sum(r[4] for r in rs)
    u = sum(payout(r[3]) if r[4] else -1.0 for r in rs)
    return {"n": len(rs), "w": w, "pct": round(100.0 * w / len(rs), 1),
            "price_said": round(100.0 * sum(implied(r[3]) for r in rs) / len(rs), 1),
            "model_said": round(100.0 * sum(r[2] for r in rs) / len(rs), 1),
            "units": round(u, 1), "roi": round(100.0 * u / len(rs), 1)}


def bp_grade(rows):
    ll = lambda q, y: -(y * math.log(q) + (1 - y) * math.log(1 - q))
    cl = lambda q: min(max(q, 1e-4), 1 - 1e-4)
    out = {}
    for mk in BPMK:
        R = [r for r in rows if r[0] == mk]
        if not R:
            continue
        L = [r for r in R if r[1] == "over"]
        m = {"lines": len(L),
             "logloss_model": round(sum(ll(cl(r[2]), r[4]) for r in L) / len(L), 4),
             "logloss_close": round(sum(ll(cl(r[5]), r[4]) for r in L) / len(L), 4),
             "lean": bp_cell([r for r in R if prop_lean(r[2], implied(r[3]))]), "sides": {}}
        for sd in ("over", "under"):
            S = [r for r in R if r[1] == sd]
            if not S:
                continue
            e = lambda r: r[2] - implied(r[3])
            m["sides"][sd] = {"lean": bp_cell([r for r in S if prop_lean(r[2], implied(r[3]))]),
                              "bands": {b: bp_cell([r for r in S if lo <= e(r) < hi and r[2] >= PROP_MIN]) for b, lo, hi in BANDS}}
        m["bets"] = sum(c["n"] for s in m["sides"].values() for c in s["bands"].values())
        m["units"] = round(sum(c.get("units", 0) for s in m["sides"].values() for c in s["bands"].values()), 1)
        out[mk] = m
    return out


def bp_fit_2026():
    """the check season's fit: 2024-25 alone, and the priors into 2025-26"""
    rows, (prior, lrate, lpace) = NP.collect((2025,))
    return NP.fit_all(rows), prior, lrate, lpace


def bp_main():
    J = load(NP.MODEL)
    M = J.get("model")
    if not M or not bp_days(2027):
        return None
    # graded again only when a day lands or the fit changes
    bl_path = os.path.join(BPDIR, "blind_2027.json")
    sig = [J.get("at"), len(bp_days(2027)), len(nba_box.load(NP.TEST))]
    bl = load(bl_path)
    if bl.get("sig") != sig:
        prior, lrate, lpace = {}, None, 99.0
        for yr in NP.TRAIN:
            if lrate is None:
                lrate, lpace = NP.league_start(yr)
            S = NP.walk(yr, prior, lrate, lpace)
            prior, lrate, lpace = S.final()
        rows, miss, ng = bp_rows(NP.TEST, M, prior, lrate, lpace)
        bl = {"sig": sig, "games": ng, "miss": miss, "markets": bp_grade(rows)}
        json.dump(bl, open(bl_path, "w"), indent=1, sort_keys=True)
    blind, miss, ng = bl["markets"], bl["miss"], bl["games"]
    # the check season never changes once kept: graded once, kept
    ck_path = os.path.join(BPDIR, "check_2026.json")
    check = load(ck_path)
    nd = len(bp_days(2026))
    if nd and (check.get("days") != nd or "--check" in sys.argv):
        M6, p6, l6, lp6 = bp_fit_2026()
        r6, miss6, ng6 = bp_rows(2026, M6, p6, l6, lp6)
        check = {"season": "2025-26, fit on 2024-25 alone", "days": nd, "games": ng6, "untied": sum(miss6.values()), "markets": bp_grade(r6)}
        json.dump(check, open(ck_path, "w"), indent=1, sort_keys=True)
    take = []
    for mk, m in blind.items():
        for sd, s in m["sides"].items():
            for b, lo, hi in BANDS:
                c = s["bands"][b]
                cc = ((((check.get("markets") or {}).get(mk) or {}).get("sides") or {}).get(sd) or {}).get("bands", {}).get(b) or {}
                ok = (c.get("n", 0) >= TAKE_N and c["units"] > 0 and c["pct"] > c["price_said"]
                      and (cc.get("n", 0) < CHECK_N or cc["units"] > 0))
                if ok:
                    take.append({"mk": mk, "side": sd, "band": b, "lo": lo, "hi": hi, "n": c["n"], "w": c["w"], "units": c["units"],
                                 "check": {k: cc.get(k) for k in ("n", "w", "units")} if cc.get("n") else None})
    return {"season": "2026-27, blind: fit on 2024-25 + 2025-26, walked forward with it frozen",
            "source": "BettingPros, DraftKings (book 12) closing main line", "games": ng,
            "lines": sum(m["lines"] for m in blind.values()), "untied": sum(miss.values()),
            "untied_names": sorted(miss, key=lambda k: -miss[k])[:25],
            "markets": blind, "check": check, "take": take,
            "rule": "TAKE only in a market, side and edge band (model %% less DraftKings' closing price, vig in) that this season holds %d+ bets "
                    "that made money and beat the close's own %%, and did not lose money in the 2025-26 check (%d+ bets there)" % (TAKE_N, CHECK_N)}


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
    bp = bp_main()
    if bp:
        out["bp"] = bp
    if "--dry" not in sys.argv:
        json.dump(out, open(OUT, "w"), indent=1, sort_keys=True)
    print("nba props vs prices: %d games, %d prices graded; TAKE on: %s" % (games, len(rows), ", ".join(k for k, v in markets.items() if v["beats_close"]) or "none"))
    if bp:
        print("nba props vs DK close (BettingPros), this season blind: %d games, %d lines, %d untied" % (bp["games"], bp["lines"], bp["untied"]))
        for mk, m in bp["markets"].items():
            print("  %-4s lines %5d  log loss %.4f v close %.4f  bets %5d  %+7.1fu  lean %s" % (
                mk, m["lines"], m["logloss_model"], m["logloss_close"], m["bets"], m["units"],
                "%d %+.1fu" % (m["lean"]["n"], m["lean"].get("units", 0))))
        print("  TAKE: %s" % ("; ".join("%s %s %s (%d, %+.1fu)" % (t["mk"], t["side"], t["band"], t["n"], t["units"]) for t in bp["take"]) or "none"))


if __name__ == "__main__":
    main()
