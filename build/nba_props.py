"""The NBA player-prop read: one model behind every NBA prop on the ticket
   (Jose, Dec 16, 2026: "a real model behind every NBA prop, backtested the
   way the NFL one was").

   One method for everything. For each man and game, from what was known
   before the tip:

     minutes   a linear fit on his season minutes (shrunk toward last
               season's), his last five, how often he started lately, the
               minutes of his club's regulars who are out, a back-to-back and
               how lopsided the two clubs are; his last two games, back from
               injury (3+ of his club's games missed, 5 or fewer back: the
               minutes cap, by how long he was gone), a center whose club's
               other centers sit, the other club's minutes out, and two days
               of rest; the miss around it is drawn from the fit's own misses
               (empirical quantiles by size)
     each stat (points, rebounds, assists, threes, blocks) a Poisson count
               regression with his minutes as the offset, on the log of:
               his season rate a minute (shrunk toward last season's, then the
               league's at his position), his last-ten rate, what the
               opponent has allowed to his position against what those men
               usually do, the two clubs' pace; and home, back-to-back, his
               share of the stat that is out of his club's lineup, and
               whether he started his last game; and (Dec 17, 2026) his
               last three against his last ten, the other club's minutes out,
               his own club's centers out (for a center, and for the rest:
               the paint against the threes), the other club's centers out,
               back from injury and two days of rest. Each stat's spread
               around that mean is a negative binomial whose dispersion
               falls with the size of the night (log alpha on log mean,
               fitted on the training seasons: a star's night is steadier
               than one alpha said).

   The chances are then put through one last map per market (Dec 17, 2026):
   a logistic curve on the log-odds (a + b x + c x^2) fitted on a season the
   fit never saw -- the 2024-25 fit's blind reads of 2025-26 -- so a 90% read
   wins 90% of the time. The main markets' rungs (20+ PTS, 1+ and 2+ 3PM,
   10+ REB, 10+ AST) each have their own map, learned the same way, and are
   written apart in each man's "main". The draws were too right-skewed at the middle: their
   median sat under their mean, so P(over) at DraftKings' main line read about
   0.45 where the over won 0.49; their means ran 1-2% and their minutes half a
   minute under the men DraftKings prices.

   Dec 17, 2026, second pass (the 60-80% overs won far more than they said:
   DD read 75 won 86, 10+ REB read 65 won 79):
     the spread's level  the training seasons' misses ran wider than this
               season's (minutes 5.7 against 4.6 at 32-35 projected), so a
               star's rungs read low. The season's own misses so far, minutes
               and each stat (small and big nights apart), set the draws'
               width, shrunk toward the fit by 400 men's worth, as the level is
     his own rate   every map also takes his own season's hit rate at the
               rung, shrunk toward the model by 10 games (own_curve, own_dd)
     the in-season map  the main markets and DD refit their map each day on
               this season's finished games before that day, ridged toward
               the 2025-26 map (InSeason; the reads are cached by game in
               data/models/nba_props_season.json)

   Dec 18, 2026, tonight's role (ROLE): both fits also take his minutes and
   rate a minute in his games with his current club, each weighed by how
   closely its lineup matches tonight's (the with/without splits of the men
   out tonight; after a trade only the new club's games), a position share of
   the minutes of a man out he has not played without, and the shots out
   tonight to whoever takes the most. Blind on DraftKings' closing main line,
   2026-27 (34,475 lines, 30,714 at -200 to +200): log loss at -200 to +200
   0.6992 -> 0.6989 with the box score's starters known, 0.7020 -> 0.7013
   with them hidden (most tickets are read before the lineups post); all
   lines 0.6522 -> 0.6519 and 0.6547 -> 0.6540; rebounds, the worst market,
   0.6990 -> 0.6974. The close's own: 0.6879. Each man's minutes note
   ("mnote") rides in the reasons, never drawn.

   A game is then 20,000 draws per man: minutes first, every stat off those
   minutes. Every price comes off the same draws -- a rung (P of 25+), the
   combos (P+R, P+A, R+A, PRA), the double- and triple-double, a head to
   head between two men (the tie is a push at DraftKings, so P(A > B | no
   tie)) and two men's points together.

   Trained on 2024-25 and 2025-26 (data/nba_box/), tested blind on this
   season walk-forward: the fit never sees this season's games. The test
   (calibration, Brier and log loss against two naive baselines, hit rate by
   band) goes to data/models/nba_props.json with the fit.

   Writes data/nba_props/<gid>.json for every game on the NBA cards still to
   tip: each man's survival curve per stat ([k0, P(k0+), P(k0+1+), ...],
   read with p_at()), his
   double- and triple-double, and every head to head (by DraftKings' selection
   id, and by "kind|a|b") and points-together line DraftKings posts. A game's file is not written again after the tip, so it
   is the read the price grader (build/nba_props_grade.py) holds against the
   closing price.

       python3 build/nba_props.py            score the games still to tip
       python3 build/nba_props.py --train    refit and retest
       python3 build/nba_props.py --calib    refit the hit map and the spots' test now
"""
import datetime as dt
import json
import math
import os
import re
import sys
import zlib

import numpy as np

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOX = os.path.join(D, "data", "nba_box")
MODEL = os.environ.get("NBA_PROPS_MODEL") or os.path.join(D, "data", "models", "nba_props.json")
OUTDIR = os.path.join(D, "data", "nba_props")
CARDS = os.path.join(D, "site", "nba_cards.json")
NOW = dt.datetime.now(dt.timezone.utc)

TRAIN = (2020, 2021, 2022, 2023, 2024, 2025, 2026)
CHECK = 2026            # the season the older seasons' fit reads blind: the maps are learned here
TEST = 2027
# the minutes fit's level (Dec 17, 2026): "anchor" fits his miss against his
# own season minutes, with the last five and last two as gaps from it -- a
# blend of the recent window and the season whose weights are learned, but
# with no pull of a 36-minute man toward the league's middle. "free" is the
# old plain fit (season, last five and last two each on their own), which
# took Jokic's 36.1 a night down to 32.3 off two short games
MIN_MODE = os.environ.get("NBA_MIN_MODE", "anchor")
# with the anchor, a man of STAR+ season minutes may carry his own level and
# his own weight on the recent dip (0: one weight for everyone)
STAR = float(os.environ.get("NBA_MIN_STAR", "0"))
STATS = ["pts", "reb", "ast", "tpm", "blk"]
SI = {"pts": 5, "reb": 6, "ast": 7, "tpm": 8, "blk": 13}
COMBO = {"pr": ["pts", "reb"], "pa": ["pts", "ast"], "ra": ["reb", "ast"], "pra": ["pts", "reb", "ast"]}
KMAX = {"pts": 70, "reb": 30, "ast": 25, "tpm": 14, "blk": 10, "pr": 80, "pa": 80, "ra": 45, "pra": 95}
POS = {"G": 0, "F": 1, "C": 2}
DRAWS = 20000
K_RATE = 120.0          # minutes of last season's (or the league's) rate a man starts with
K_L10 = 60.0
W_MIN = 3.0             # games of last season's minutes his season minutes start with
SFEAT = ["rate", "l10", "opp", "pace", "home", "b2b", "vac", "start",
         "l3", "opp_out", "c_out_c", "c_out_other", "opp_c_out", "back", "rest2"]
MFEAT = ["smin", "l5", "start5", "vac_min", "b2b", "gap", "home",
         "l2", "back", "back_gap", "c_out_c", "opp_out", "rest2"]
K_L3 = 30.0
# game-day news (Dec 17, 2026): his status on the league's injury report
# (data/nba_inj_hist/ for the past, data/nba_news.json for tonight) and the
# injury's group, first games back by what kept him out (the box score's DNP
# reason), the miles his club has come since its last game, a road
# back-to-back, and whether he starts tonight (the confirmed lineup; past
# games, the box score's starter). Appended to both fits; NBA_NEWS=0 leaves
# them out (the test without them)
NEWS = os.environ.get("NBA_NEWS", "1") == "1"
GRP = ["soft", "ankle", "knee", "back", "illness", "rest"]
NFEAT = ["q", "doubt", "prob"] + ["g_" + g for g in GRP] + ["bk_" + g for g in GRP[:5]] + ["travel", "b2b_road", "start_now"]
if NEWS:
    SFEAT = SFEAT + NFEAT
    MFEAT = MFEAT + NFEAT
# tonight's role (Dec 18, 2026): who is out tonight, read man by man. His
# minutes and his rate a minute in his games with his current club, each game
# weighed by how closely its lineup matches tonight's (a teammate out then
# and out tonight, or in then and in tonight, matches; each mismatch costs
# by that teammate's minutes) -- the with/without splits, any number of men
# at once, and after a trade only the new club's games. A teammate out
# tonight he has never played without leaves his minutes to the men at his
# position (pos_vac), and the shots he took go to whoever takes the most
# (usg_bump). NBA_ROLE=0 leaves them out (the old fit)
ROLE = os.environ.get("NBA_ROLE", "1") == "1"
LAM = float(os.environ.get("NBA_ROLE_LAM", "2.0"))       # weight lost a full mismatched 36-minute man
DEC = 0.97              # each game further back weighs 3% less
KW = 2.0                # games of his season minutes the lineup match starts with
KRW = 60.0              # minutes of his season rate it starts with
ROT_MIN = 10.0          # a teammate in the rotation: 3+ games for the club, 10+ minutes
if ROLE:
    SFEAT = SFEAT + ["ww_rate", "usg_bump"]
    MFEAT = MFEAT + ["ww_min", "pos_vac"]
# each club's floor, for the miles between games
SITE = {"ATL": (33.76, -84.40), "BKN": (40.68, -73.98), "BOS": (42.37, -71.06), "CHA": (35.23, -80.84), "CHI": (41.88, -87.67),
        "CLE": (41.50, -81.69), "DAL": (32.79, -96.81), "DEN": (39.75, -105.01), "DET": (42.34, -83.06), "GS": (37.77, -122.39),
        "HOU": (29.75, -95.36), "IND": (39.76, -86.16), "LAC": (33.94, -118.34), "LAL": (34.04, -118.27), "MEM": (35.14, -90.05),
        "MIA": (25.78, -80.19), "MIL": (43.05, -87.92), "MIN": (44.98, -93.28), "NO": (29.95, -90.08), "NY": (40.75, -73.99),
        "OKC": (35.46, -97.52), "ORL": (28.54, -81.38), "PHI": (39.90, -75.17), "PHX": (33.45, -112.07), "POR": (45.53, -122.67),
        "SA": (29.43, -98.44), "SAC": (38.58, -121.50), "TOR": (43.64, -79.38), "UTAH": (40.77, -111.90), "WSH": (38.90, -77.02)}


def miles(a, b):
    if a not in SITE or b not in SITE or a == b:
        return 0.0
    (la1, lo1), (la2, lo2) = SITE[a], SITE[b]
    p1, p2 = math.radians(la1), math.radians(la2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo2 - lo1) / 2) ** 2
    return 3959 * 2 * math.asin(math.sqrt(min(1.0, h)))


def news_of(st, reason, start=None):
    """a man's game-day news as the fits read it: {"st", "grp", "start"}"""
    import nba_inj
    t = (st or "").lower()
    st = "out" if t.startswith("out") else "doubtful" if t.startswith("doubt") else "questionable" if t.startswith("quest") \
        else "probable" if t.startswith("prob") or t.startswith("avail") else None
    return {"st": st, "grp": nba_inj.group(reason) if st else None, "start": start}


def T(x):
    return dt.datetime.fromisoformat(str(x).replace("Z", "+00:00"))


def box(season):
    try:
        B = json.load(open(os.path.join(BOX, "%d.json" % season)))
    except (OSError, ValueError):
        return []
    return sorted(((g, r) for g, r in B.items()), key=lambda x: x[1][0])


# --------------------------------------------------------- the walk ---
class Season:
    """Everything known before each tip, one season, fed game by game."""

    def __init__(self, prior, lrate, lpace):
        self.prior = prior          # pid -> {"min": m, "rate": {s: r}}
        self.lrate = lrate          # pos -> {s: rate a minute}
        self.lpace = lpace
        self.P = {}                 # pid -> {"g": [(min, pts, reb, ast, tpm, blk, start)], "team", "pos"}
        self.T = {}                 # team -> {"poss": [], "mov": [], "last": dt, "played": [set], "tot": [5 sums], "n"}
        self.DEF = {}               # team -> pos -> [A(5), E(5), g]
        self.poss_sum = 0.0
        self.poss_n = 0
        self.drift = {}             # key -> [actual, model], this season so far (the scorer's walk only)
        self.why = {}               # pid -> the box score's reason the last time he did not play

    def level(self, k):
        """this season's level against the fit: actual over model, shrunk
           toward 1 by 400 men's worth of the model's own number"""
        a, m, n = self.drift.get(k, (0.0, 0.0, 0))
        if not n:
            return 1.0
        c = 400 * m / n
        return (a + c) / (m + c)

    # a man's numbers before this game
    def man(self, pid, pos=None):
        p = self.P.get(pid)
        g = p["g"] if p else []
        pos = (p or {}).get("pos") or pos or "F"
        pr = self.prior.get(pid)
        lr = self.lrate.get(pos) or self.lrate.get("F")
        n = len(g)
        smin_raw = sum(x[0] for x in g)
        pmin = pr["min"] if pr else (sum(x[0] for x in g[:3]) / min(3, n) if n else 16.0)
        smin = (smin_raw + W_MIN * pmin) / (n + W_MIN)
        l5 = g[-5:]
        l5min = sum(x[0] for x in l5) / len(l5) if l5 else smin
        start5 = sum(x[6] for x in l5) / len(l5) if l5 else (1.0 if pmin >= 28 else 0.0)
        last_start = g[-1][6] if g else (1 if pmin >= 28 else 0)
        rate, l10 = {}, {}
        l10g = g[-10:]
        m10 = sum(x[0] for x in l10g)
        for i, s in enumerate(STATS):
            base = pr["rate"][s] if pr else lr[s]
            r = (sum(x[1 + i] for x in g) + K_RATE * base) / (smin_raw + K_RATE)
            rate[s] = max(r, 1e-4)
            l10[s] = max((sum(x[1 + i] for x in l10g) + K_L10 * rate[s]) / (m10 + K_L10), 1e-4)
        avg = {s: (sum(x[1 + i] for x in g) / n if n else rate[s] * smin) for i, s in enumerate(STATS)}
        l3g = g[-3:]
        m3 = sum(x[0] for x in l3g)
        l3 = {s: max((sum(x[1 + i] for x in l3g) + K_L3 * rate[s]) / (m3 + K_L3), 1e-4) for i, s in enumerate(STATS)}
        l2 = sum(x[0] for x in g[-2:]) / len(g[-2:]) if g else smin
        # back from injury: his club's games he sat, in a row, just before
        # the run he is on now (3+ missed, 5 or fewer back)
        back, gap = 0.0, 0.0
        tm = self.T.get((p or {}).get("team"))
        if tm and n:
            pl = tm["played"]
            i, since, miss = len(pl) - 1, 0, 0
            while i >= 0 and pid in pl[i]:
                since += 1; i -= 1
            while i >= 0 and pid not in pl[i]:
                miss += 1; i -= 1
            if miss >= 3 and since <= 5 and i >= 0:
                back = 1.0 / (since + 1)
                gap = back * min(miss, 20) / 10.0
        bgrp = None
        if back and NEWS:
            import nba_inj
            bgrp = nba_inj.group(self.why.get(pid) or "")
        return {"pid": pid, "team": (p or {}).get("team"), "n": n, "pos": pos, "smin": smin, "l5": l5min, "start5": start5, "start": last_start,
                "rate": rate, "l10": l10, "avg": avg, "g": g, "l3": l3, "l2": l2, "back": back, "back_gap": gap, "bgrp": bgrp}

    def team(self, t):
        return self.T.setdefault(t, {"poss": [], "mov": [], "last": None, "played": [], "tot": [0.0] * 5, "n": 0, "site": None,
                                     "men": {}, "unk": [], "usg": 0.0})

    def pace(self, t):
        x = self.team(t)["poss"]
        lp = self.poss_sum / self.poss_n if self.poss_n > 50 else self.lpace
        return (sum(x) + 5 * lp) / (len(x) + 5), lp

    def mov(self, t):
        x = self.team(t)["mov"]
        return sum(x) / (len(x) + 5)

    def opp(self, t, pos):
        d = self.DEF.get(t, {}).get(pos)
        if not d or not d[2]:
            return {s: 1.0 for s in STATS}
        out = {}
        for i, s in enumerate(STATS):
            e = d[1][i] / d[2]
            out[s] = (d[0][i] + 6 * e) / (d[1][i] + 6 * e) if e > 0 else 1.0
        return out

    def regulars(self, t):
        """the men who have been in this club's rotation: 3 of its last 5, 15+ minutes"""
        tm = self.team(t)
        last5 = tm["played"][-5:]
        if not last5:
            return {}
        cnt = {}
        for s in last5:
            for pid in s:
                cnt[pid] = cnt.get(pid, 0) + 1
        out = {}
        for pid, c in cnt.items():
            p = self.P.get(pid)
            if c >= min(3, len(last5)) and p and p.get("team") == t:
                m = self.man(pid)
                if m["smin"] >= 15:
                    out[pid] = m
        return out

    def context(self, t, o, home, day, out_ids):
        """the club-level numbers for one side of a game"""
        tm = self.team(t)
        floor = t if home else o
        rest = (day - tm["last"]).total_seconds() / 3600.0 if tm["last"] else 99
        pt, lp = self.pace(t)
        po, _ = self.pace(o)
        regs = self.regulars(t)
        gone = [regs[p] for p in out_ids if p in regs]
        n = max(tm["n"], 1)
        vac = {}
        for s in STATS:
            tot = tm["tot"][STATS.index(s)] / n if tm["n"] else None
            vac[s] = min(0.6, sum(m["avg"][s] for m in gone) / tot) if tot else 0.0
        ctot = sum(m["smin"] for m in regs.values() if m["pos"] == "C")
        cgone = sum(m["smin"] for m in gone if m["pos"] == "C")
        rot = self.rotation(t) if ROLE else {}
        return {"rot": rot, "absent": {p for p in out_ids if p in rot}, "t": t,
                "b2b": 1.0 if rest < 30 else 0.0, "pace": (pt + po) / (2 * lp), "gap": abs(self.mov(t) - self.mov(o)),
                "home": 1.0 if home else 0.0, "vac": vac, "vac_min": min(96.0, sum(m["smin"] for m in gone)), "opp_t": o,
                "c_out": cgone / ctot if ctot else 0.0, "rest2": 1.0 if 60 <= rest < 99 else 0.0,
                "travel": miles(tm.get("site"), floor) / 1000.0 if rest < 99 else 0.0}

    @staticmethod
    def cross(cx):
        """each side learns what the other is missing: its minutes out, its centers"""
        for a, b in (("away", "home"), ("home", "away")):
            cx[a]["opp_out"] = cx[b]["vac_min"] / 96.0
            cx[a]["opp_c_out"] = cx[b]["c_out"]
        return cx

    @staticmethod
    def news_x(m, cx, nw):
        """the game-day news inputs (NFEAT)"""
        nw = nw or {}
        st, grp = nw.get("st"), nw.get("grp")
        listed = st in ("questionable", "doubtful", "probable")
        x = [1.0 if st == "questionable" else 0.0, 1.0 if st == "doubtful" else 0.0, 1.0 if st == "probable" else 0.0]
        x += [1.0 if listed and grp == g else 0.0 for g in GRP]
        x += [m["back"] if m.get("bgrp") == g else 0.0 for g in GRP[:5]]
        x += [cx.get("travel", 0.0), cx["b2b"] * (1.0 - cx["home"]),
              float(nw["start"]) if nw.get("start") is not None else m["start5"]]
        return x

    def features(self, m, cx, nw=None):
        op = self.opp(cx["opp_t"], m["pos"])
        xs = {}
        for s in STATS:
            isc = 1.0 if m["pos"] == "C" else 0.0
            xs[s] = [math.log(m["rate"][s]), math.log(m["l10"][s] / m["rate"][s]), math.log(op[s]), math.log(cx["pace"]),
                     cx["home"], cx["b2b"], cx["vac"][s], float(m["start"]),
                     math.log(m["l3"][s] / m["l10"][s]), cx["opp_out"], cx["c_out"] * isc, cx["c_out"] * (1 - isc),
                     cx["opp_c_out"], m["back"], cx["rest2"]]
        xm = [m["smin"], m["l5"], m["start5"], cx["vac_min"], cx["b2b"], cx["gap"], cx["home"],
              m["l2"], m["back"], m["back_gap"], cx["c_out"] * (1.0 if m["pos"] == "C" else 0.0), cx["opp_out"], cx["rest2"]]
        if NEWS:
            nx = self.news_x(m, cx, nw)
            xs = {s: v + nx for s, v in xs.items()}
            xm = xm + nx
        if ROLE:
            rl = self.role(m, cx)
            m["role"] = rl
            xs = {s: v + [rl["ww_rate"][s], rl["usg_bump"]] for s, v in xs.items()}
            xm = xm + [rl["ww_min"], rl["pos_vac"]]
        return xs, xm

    def rotation(self, t):
        """the club's rotation now: {pid: (minutes a night for it, position)}"""
        out = {}
        for pid, v in self.team(t)["men"].items():
            p = self.P.get(pid)
            if v[0] >= 3 and v[1] / v[0] >= ROT_MIN and p and p.get("team") == t:
                out[pid] = (v[1] / v[0], p.get("pos") or "F", v[2] / v[0])
        return out

    def box_out(self, t, played_ids, listed=None):
        """the rotation men not in tonight's box -- less any the report had
           questionable or probable (not known out before the tip)"""
        listed = listed or {}
        return [p for p in self.rotation(t) if p not in played_ids
                and not str((listed.get(p) or [""])[0] or "").lower().startswith(("quest", "prob", "avail"))]

    def role(self, m, cx):
        """his minutes and rate tonight off the games whose lineup matches
           tonight's (see ROLE)"""
        pid, t = m["pid"], cx.get("t")
        rot, absent = cx.get("rot") or {}, cx.get("absent") or set()
        tm = self.team(t)
        cur = [x for x in m["g"] if len(x) > 11 and x[10] == t]
        smin, rate = m["smin"], m["rate"]
        out = {"ww_min": 0.0, "pos_vac": 0.0, "usg_bump": 0.0, "ww_rate": {s: 0.0 for s in STATS},
               "kmin": smin, "n_cur": len(cur), "like": 0.0, "without": {}}
        mates = [(j, v) for j, v in rot.items() if j != pid]
        wsum = wmin = 0.0
        wst = [0.0] * 5
        wo = {j: 0 for j in absent}
        n = len(cur)
        for k, x in enumerate(cur):
            P, U = tm["played"][x[11]], tm["unk"][x[11]]
            mm = 0.0
            for j, v in mates:
                if j in U:
                    continue
                then = j not in P
                if then:
                    if j in wo:
                        wo[j] += 1
                if then != (j in absent):
                    mm += v[0] / 36.0
            w = math.exp(-LAM * mm) * DEC ** (n - 1 - k)
            wsum += w; wmin += w * x[0]
            for i in range(5):
                wst[i] += w * x[1 + i]
        if wsum > 0:
            kmin = (wmin + KW * smin) / (wsum + KW)
            out["kmin"], out["ww_min"], out["like"] = kmin, kmin - smin, wsum
            for i, s in enumerate(STATS):
                out["ww_rate"][s] = math.log(max((wst[i] + KRW * rate[s]) / (wmin + KRW), 1e-4) / rate[s])
        out["without"] = wo
        # a man out tonight he has (almost) never played without: his minutes
        # to the rotation men at his position who are in
        pos = m["pos"]
        same = [j for j, v in mates if v[1] == pos and j not in absent]
        for j in absent:
            if j == pid or j not in rot or wo.get(j, 0) >= 2:
                continue
            if rot[j][1] == pos:
                out["pos_vac"] += rot[j][0] / (len(same) + 1)
        # the shots out tonight, to the men who take the most
        tu = tm["usg"] / tm["n"] if tm["n"] else 0.0
        mine = [x for x in cur if len(x) > 9]
        if tu > 0 and mine:
            share = sum(x[7] + 0.44 * x[8] + x[9] for x in mine) / len(mine) / tu
            gone = sum(rot[j][2] for j in absent if j in rot and j != pid) / tu
            out["usg_bump"] = min(0.6, gone) * share
        return out

    def feed(self, rec):
        """the game's result goes in after it is read"""
        when, A, H, sa, sh, played = T(rec[0]), rec[1], rec[2], rec[3], rec[4], rec[5]
        club = {"away": A, "home": H}
        poss = {"away": 0.0, "home": 0.0}
        tot = {"away": [0.0] * 5, "home": [0.0] * 5}
        ids = {"away": set(), "home": set()}
        # the defence's allowance, against what each man usually does
        for r in played:
            side, pos = r[1], r[2] or "F"
            other = club["home" if side == "away" else "away"]
            m = self.man(r[0], pos)
            d = self.DEF.setdefault(other, {}).setdefault(pos, [[0.0] * 5, [0.0] * 5, 0])
            for i, s in enumerate(STATS):
                d[0][i] += r[SI[s]]
                d[1][i] += m["rate"][s] * r[4]
            poss[side] += r[9] - r[12] + r[11] + 0.44 * r[10]
            for i, s in enumerate(STATS):
                tot[side][i] += r[SI[s]]
            ids[side].add(r[0])
        # one game for each position the defence saw
        seen = {}
        for r in played:
            seen.setdefault(club["home" if r[1] == "away" else "away"], set()).add(r[2] or "F")
        for t, ps in seen.items():
            for pos in ps:
                self.DEF[t][pos][2] += 1
        listed = getattr(self, "_listed", None) or {}
        usg = {"away": 0.0, "home": 0.0}
        for r in played:
            t = club[r[1]]
            tm = self.team(t)
            u = r[9] + 0.44 * r[10] + r[11]
            usg[r[1]] += u
            p = self.P.setdefault(r[0], {"g": [], "team": None, "pos": r[2] or "F"})
            p["g"].append((r[4], r[5], r[6], r[7], r[8], r[13] if len(r) > 13 else 0, r[3], r[9], r[10], r[11], t, len(tm["played"])))
            p["team"] = t
            v = tm["men"].setdefault(r[0], [0, 0.0, 0.0])
            v[0] += 1; v[1] += r[4]; v[2] += u
            if r[2]:
                p["pos"] = r[2]
        for x in rec[6] if len(rec) > 6 else []:
            if len(x) > 3 and x[3]:
                self.why[x[0]] = x[3]
        for side, t in club.items():
            tm = self.team(t)
            tm["site"] = H
            tm["poss"].append(poss[side])
            tm["mov"].append((sa - sh) if side == "away" else (sh - sa))
            tm["last"] = when
            tm["played"].append(ids[side])
            tm["unk"].append({p for p, v in listed.items() if p not in ids[side]
                              and str((v or [""])[0] or "").lower().startswith(("quest", "prob", "avail"))})
            tm["usg"] += usg[side]
            tm["tot"] = [a + b for a, b in zip(tm["tot"], tot[side])]
            tm["n"] += 1
            self.poss_sum += poss[side]
            self.poss_n += 1

    def final(self):
        """this season's end: next season's priors"""
        pr, lr = {}, {}
        agg = {}
        for pid, p in self.P.items():
            g = p["g"]
            mins = sum(x[0] for x in g)
            a = agg.setdefault(p["pos"], [0.0] * 6)
            a[0] += mins
            for i in range(5):
                a[1 + i] += sum(x[1 + i] for x in g)
        for pos, a in agg.items():
            lr[pos] = {s: a[1 + i] / max(a[0], 1) for i, s in enumerate(STATS)}
        for pid, p in self.P.items():
            g = p["g"]
            mins = sum(x[0] for x in g)
            if not g:
                continue
            base = lr.get(p["pos"]) or lr.get("F")
            pr[pid] = {"min": mins / len(g), "rate": {s: (sum(x[1 + i] for x in g) + K_RATE * base[s]) / (mins + K_RATE) for i, s in enumerate(STATS)}}
        lp = self.poss_sum / max(self.poss_n, 1)
        return pr, lr, lp


def league_start(season):
    """the first season's priors: that season's own league rates (positions only)"""
    agg = {}
    poss = []
    for _, r in box(season):
        for x in r[5]:
            a = agg.setdefault(x[2] or "F", [0.0] * 6)
            a[0] += x[4]
            for i, s in enumerate(STATS):
                a[1 + i] += x[SI[s]] if len(x) > SI[s] else 0
    return {pos: {s: a[1 + i] / max(a[0], 1) for i, s in enumerate(STATS)} for pos, a in agg.items()}, 99.0


def walk(season, prior, lrate, lpace, visit=None, M=None):
    """walk one season; visit(gid, rec, S, rows) sees every man who played with
       his pre-tip features before the game is fed in. With the fit (M), the
       season's level against it is kept as it goes: minutes and each stat,
       actual over the model's mean, read before each game"""
    S = Season(prior, lrate, lpace)
    INJ = {}
    if NEWS and (visit or M):
        import nba_inj
        INJ = nba_inj.load_hist(season)
    for gid, rec in box(season):
        day = T(rec[0])
        A, H = rec[1], rec[2]
        if visit or M:
            out = {"away": [x[0] for x in rec[6] if x[1] == "away"] + [], "home": [x[0] for x in rec[6] if x[1] == "home"]}
            # a regular who is not in the box at all did not play either
            gi = INJ.get(gid) or {}
            for side, t in (("away", A), ("home", H)):
                inbox = {x[0] for x in rec[5] if x[1] == side}
                out[side] = [p for p in S.regulars(t) if p not in inbox]
                if ROLE:
                    out[side] = sorted(set(out[side]) | set(S.box_out(t, inbox, gi)))
            cx = Season.cross({"away": S.context(A, H, False, day, out["away"]), "home": S.context(H, A, True, day, out["home"])})
            rows = []
            for r in rec[5]:
                m = S.man(r[0], r[2])
                li = gi.get(r[0]) or [None, ""]
                xs, xm = S.features(m, cx[r[1]], news_of(li[0], li[1], r[3]))
                rows.append((r, m, xs, xm))
            if visit:
                visit(gid, rec, S, rows)
            if M:
                lv0 = {k: S.level(k) for k in ["min"] + STATS}
                for r, m, xs, xm in rows:
                    if m["n"] < 3:
                        continue
                    mp = max(2.0, mins_pred(M, xm))
                    d = S.drift.setdefault("min", [0.0, 0.0, 0])
                    d[0] += r[4]; d[1] += mp; d[2] += 1
                    # the spread's level too (Dec 17, 2026): the training
                    # seasons' misses ran wider than this season's (their
                    # Marches rest men), so a star's rungs read low. Minutes:
                    # the squared miss against the draws' own variance;
                    # each stat, minutes known: its extra-Poisson variance
                    # against the fit's, apart for the small and big nights
                    if m["smin"] >= 15:
                        mpl = mp * lv0["min"]
                        d = S.drift.setdefault("min_sd", [0.0, 0.0, 0])
                        d[0] += (r[4] - mpl) ** 2; d[1] += mins_var(M, mpl); d[2] += 1
                        for s in STATS:
                            rt = mean_rate(M, s, xs[s]) * lv0[s]
                            mu = rt * r[4]
                            if mu < 0.3:
                                continue
                            d = S.drift.setdefault(akey(s, rt * mpl), [0.0, 0.0, 0])
                            d[0] += (r[SI[s]] - mu) ** 2 - mu; d[1] += alpha_at(M["stats"][s], mu) * mu * mu; d[2] += 1
                    for s in STATS:
                        d = S.drift.setdefault(s, [0.0, 0.0, 0])
                        d[0] += r[SI[s]]; d[1] += mean_rate(M, s, xs[s]) * r[4]; d[2] += 1
        S._listed = (INJ.get(gid) or {}) if INJ else {}
        S.feed(rec)
    return S


# ------------------------------------------------------------ fitting ---
def poisson_fit(X, y, off, l2=1.0, iters=30):
    X = np.column_stack([np.ones(len(X)), X])
    w = np.zeros(X.shape[1])
    w[0] = math.log(max(y.sum(), 1) / np.exp(off).sum())
    R = l2 * np.diag(np.r_[0, np.ones(X.shape[1] - 1)])
    for _ in range(iters):
        mu = np.exp(np.clip(X @ w + off, -20, 8))
        g = X.T @ (mu - y) + R @ w
        Hs = (X * mu[:, None]).T @ X + R
        step = np.linalg.solve(Hs, g)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    mu = np.exp(X @ w + off)
    # negative binomial spread: Var = mu + a mu^2, by moments
    a = float(max(0.0, (((y - mu) ** 2 - mu).sum()) / (mu ** 2).sum()))
    return [float(v) for v in w], a


def ols(X, y, l2=1.0):
    X = np.column_stack([np.ones(len(X)), X])
    R = l2 * np.diag(np.r_[0, np.ones(X.shape[1] - 1)])
    w = np.linalg.solve(X.T @ X + R, X.T @ y)
    return [float(v) for v in w]


MBUCK = [0, 12, 20, 26, 31, 35, 99]
SHARED = ("pts", "reb", "ast")


def mbucket(m):
    for i in range(len(MBUCK) - 1):
        if MBUCK[i] <= m < MBUCK[i + 1]:
            return i
    return len(MBUCK) - 2


def collect(seasons, starts=None):
    """every man-game of the seasons with its pre-tip features; starts, if
       given, keeps each season's priors as it began"""
    rows = []
    prior, lrate, lpace = {}, None, 99.0
    for yr in seasons:
        if lrate is None:
            lrate, lpace = league_start(yr)
        if starts is not None:
            starts[yr] = (prior, lrate, lpace)

        def visit(gid, rec, S, rs, yr=yr):
            for r, m, xs, xm in rs:
                if m["n"] < 1 and r[0] not in S.prior:
                    continue
                rows.append((yr, gid, r, m, xs, xm))
        S = walk(yr, prior, lrate, lpace, visit)
        prior, lrate, lpace = S.final()
    return rows, (prior, lrate, lpace)


def fit_all(rows):
    M = {"stats": {}, "sfeat": SFEAT, "mfeat": MFEAT}
    mins = np.array([r[2][4] for r in rows], float)
    XM = np.array([r[5] for r in rows], float)
    anchor = MIN_MODE == "anchor"
    XA, base = mx_arr(XM, anchor)
    wm = ols(XA, mins - base)
    pred = base + np.column_stack([np.ones(len(XA)), XA]) @ np.array(wm)
    res = mins - pred
    qs = np.linspace(0.0025, 0.9975, 200)
    buck = {}
    for i in range(len(MBUCK) - 1):
        sel = (pred >= MBUCK[i]) & (pred < MBUCK[i + 1])
        r = res[sel] if sel.sum() >= 200 else res
        buck[str(i)] = [round(float(v), 2) for v in np.quantile(r, qs)]
    M["minutes"] = {"w": wm, "res": buck, "sd": float(res.std()), "anchor": anchor, "star": STAR if anchor else 0}
    off = np.log(np.maximum(mins, 1.0))
    for s in STATS:
        X = np.array([r[4][s] for r in rows], float)
        y = np.array([r[2][SI[s]] for r in rows], float)
        w, a = poisson_fit(X, y, off)
        # the spread by the size of the night: one alpha for every man made a
        # star's too wide (a 25-point man's misses ran 8.3 against the
        # draws' 10) and a bench man's too narrow. Moments within tenths of
        # the projected count (minutes known), then log alpha on log mean
        Xc = np.column_stack([np.ones(len(X)), X])
        mu = np.exp(Xc @ np.array(w) + off)
        edges = np.quantile(mu, np.linspace(0, 1, 11))
        lm, la, wt = [], [], []
        for i in range(10):
            sel = (mu >= edges[i]) & (mu <= edges[i + 1])
            if sel.sum() < 200 or mu[sel].mean() < 0.3:
                continue
            ai = (((y[sel] - mu[sel]) ** 2 - mu[sel]).sum()) / (mu[sel] ** 2).sum()
            if ai > 1e-3:
                lm.append(math.log(mu[sel].mean())); la.append(math.log(ai)); wt.append(sel.sum())
        ak = None
        if len(lm) >= 4:
            c1, c0 = np.polyfit(lm, la, 1, w=np.sqrt(wt))
            ak = [float(c0), float(c1)]
        M["stats"][s] = {"w": w, "alpha": a, "alpha_k": ak}
    # the night's shared factor: the covariance of the relative misses of
    # points, rebounds and assists, given the minutes
    rel = {}
    for s in SHARED:
        X = np.column_stack([np.ones(len(rows)), np.array([r[4][s] for r in rows], float)])
        mu = np.exp(X @ np.array(M["stats"][s]["w"])) * mins
        y = np.array([r[2][SI[s]] for r in rows], float)
        rel[s] = (y - mu) / mu
    cv = [float((rel[a] * rel[b] * 1.0).mean()) for a, b in (("pts", "reb"), ("pts", "ast"), ("reb", "ast"))]
    M["shared"] = max(0.0, min(min(M["stats"][s]["alpha"] for s in SHARED) * 0.9, sum(cv) / 3))
    M["shared_cov"] = cv
    return M


# --------------------------------------------------------- the draws ---
def rng_for(*keys):
    return np.random.default_rng(zlib.crc32(("|".join(map(str, keys))).encode()))


def mx_arr(XM, anchor):
    """the minutes fit's inputs: with the anchor, his season minutes are the
       base and the last five and last two go in as gaps from them"""
    if not anchor:
        return XM, np.zeros(len(XM))
    X = XM[:, 1:].copy()
    X[:, 0] = XM[:, 1] - XM[:, 0]           # last five, from the season
    X[:, 6] = XM[:, 7] - XM[:, 0]           # last two, from the season
    if STAR:
        st = (XM[:, 0] >= STAR).astype(float)
        X = np.column_stack([X, st, st * X[:, 0], st * X[:, 6]])
    return X, XM[:, 0]


def mins_pred(M, xm):
    w = M["minutes"]["w"]
    if M["minutes"].get("anchor"):
        x = list(xm[1:])
        x[0] = xm[1] - xm[0]
        x[6] = xm[7] - xm[0]
        if M["minutes"].get("star"):
            st = 1.0 if xm[0] >= M["minutes"]["star"] else 0.0
            x += [st, st * x[0], st * x[6]]
        return xm[0] + w[0] + sum(a * b for a, b in zip(w[1:], x))
    return w[0] + sum(a * b for a, b in zip(w[1:], xm))


JIT = 0.4               # the minutes draw's own jitter around the fit's misses
BIG = {"pts": 18.0, "reb": 7.0, "ast": 5.0, "tpm": 2.0, "blk": 1.0}


def mins_var(M, mp):
    q = np.array(M["minutes"]["res"][str(mbucket(mp))])
    return float(q.var()) + JIT ** 2


def akey(s, mu):
    """the spread level's key: a stat, a small or a big night"""
    return "a_%s_%s" % (s, "big" if mu >= BIG[s] else "small")


def mean_rate(M, s, x):
    w = M["stats"][s]["w"]
    return math.exp(w[0] + sum(a * b for a, b in zip(w[1:], x)))


def alpha_at(st, mu):
    """a stat's spread at a projected count mu (the fit's single alpha if no curve)"""
    k = st.get("alpha_k")
    if not k:
        return st["alpha"]
    return float(min(1.5, max(0.002, math.exp(k[0] + k[1] * math.log(max(mu, 0.3))))))


def draw(M, xs, xm, rng, n=DRAWS, lv=None):
    """n games for one man: minutes, then each stat off them; points,
       rebounds and assists share one night's factor (a big night is big
       across the board), so the combos and the double-double carry it"""
    lv = lv or (lambda k: 1.0)
    mp = max(2.0, mins_pred(M, xm)) * lv("min")
    q = np.array(M["minutes"]["res"][str(mbucket(mp))])
    u = rng.integers(0, len(q), n)
    ms = math.sqrt(min(2.0, max(0.3, lv("min_sd"))))
    mins = np.clip(mp + (q[u] + rng.normal(0, JIT, n)) * ms, 1.0, 53.0)
    out = {"min": mins}
    v = M.get("shared", 0.0)
    rate = {s: mean_rate(M, s, xs[s]) * lv(s) for s in STATS}
    A = {s: alpha_at(M["stats"][s], rate[s] * mp) * min(2.0, max(0.3, lv(akey(s, rate[s] * mp)))) for s in STATS}
    v = min(v, 0.9 * min(A[s] for s in SHARED))
    gf = rng.gamma(1.0 / v, v, n) if v > 1e-6 else 1.0
    for s in STATS:
        mu = rate[s] * mins
        a = A[s]
        if s in SHARED and v > 1e-6:
            mu = mu * gf
            a = max(1e-6, a - v)
        if a > 1e-6:
            lam = rng.gamma(1.0 / a, a * mu)
        else:
            lam = mu
        out[s] = rng.poisson(lam)
    for k, parts in COMBO.items():
        out[k] = sum(out[p] for p in parts)
    c10 = (out["pts"] >= 10).astype(int) + (out["reb"] >= 10) + (out["ast"] >= 10)
    out["dd"] = c10 >= 2
    out["td"] = c10 >= 3
    out["mp"] = mp
    return out


def sf(x, kmax):
    """P(X >= k), k = 0..kmax"""
    c = np.bincount(np.minimum(x, kmax + 1), minlength=kmax + 2)
    tail = np.cumsum(c[::-1])[::-1] / len(x)
    return tail[:kmax + 1]


def trim(c):
    """a survival curve kept short: [k0, P(k0+), P(k0+1+), ...] from the last
       rung that is all but sure to the first that is all but out"""
    c = [round(float(v), 3) for v in c]
    lo = max([k for k, v in enumerate(c) if v >= 0.999] or [0])
    hi = min([k for k, v in enumerate(c) if v <= 0.001] or [len(c) - 1])
    return [lo] + c[lo:hi + 1]


def p_at(curve, k):
    """P(k or more) off a trimmed curve"""
    k0, vals = curve[0], curve[1:]
    if k <= k0:
        return vals[0] if k == k0 else 1.0
    i = k - k0
    return vals[i] if i < len(vals) else 0.0


def h2h(a, b):
    w, t = float((a > b).mean()), float((a == b).mean())
    return w / (1 - t) if t < 1 else 0.5


# ------------------------------------------------------ recalibration ---
RECAL_MK = ["pts", "reb", "ast", "tpm", "blk", "pr", "pa", "ra", "pra"]


def recal_rows(season, M, prior, lrate, lpace):
    """every rung of every man 3+ games in and 15+ minutes, the season walked
       with the fit frozen: {market: ([p], [won])}"""
    R = {mk: ([], [], [], []) for mk in RECAL_MK + ["dd"] + list(MAIN.values())}

    def visit(gid, rec, S, rs):
        for r, m, xs, xm in rs:
            if m["n"] < 3 or m["smin"] < 15:
                continue
            d = draw(M, xs, xm, rng_for(gid, r[0]), n=2000, lv=S.level)
            got = {"pts": r[5], "reb": r[6], "ast": r[7], "tpm": r[8], "blk": r[13] if len(r) > 13 else 0}
            for k, parts in COMBO.items():
                got[k] = sum(got[x] for x in parts)
            for mk in RECAL_MK:
                c = sf(d[mk], KMAX[mk])
                h = own_curve(m, mk, c)
                for k in range(1, len(c)):
                    if 0.01 < c[k] < 0.995:
                        for key in (mk, MAIN.get((mk, k))):
                            if key:
                                R[key][0].append(float(c[k])); R[key][1].append(int(got[mk] >= k)); R[key][2].append(float(h[k]))
                                R[key][3].append(rec[0][:10])
            pd = float(d["dd"].mean())
            R["dd"][0].append(pd)
            R["dd"][1].append(int(sum(got[x] >= 10 for x in ("pts", "reb", "ast")) >= 2))
            R["dd"][2].append(own_dd(m, pd))
            R["dd"][3].append(rec[0][:10])
    walk(season, prior, lrate, lpace, visit, M)
    return R


def _lg(p):
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.clip(np.log(p / (1 - p)), -8, 8)


def fit_recal(R):
    """per market, log-odds out = a + b x + c x^2 (x the log-odds in); a
       curve that would not rise everywhere on [-8, 8] falls back to a line"""
    out = {}
    for mk, (p, y, h) in ((k, v[:3]) for k, v in R.items()):
        if len(p) < 300:
            continue
        x, y, hx = _lg(p), np.asarray(y, float), _lg(h)
        for deg in (2, 1):
            # a + b x + c x^2 (deg 2) and, last, e times the log-odds of his
            # own season's hit rate shrunk toward the model (Dec 17, 2026)
            X = np.column_stack([x ** i for i in range(deg + 1)] + [hx - x])
            w = np.zeros(deg + 2); w[1] = 1.0
            for _ in range(60):
                q = 1 / (1 + np.exp(-X @ w))
                g = X.T @ (q - y) + 1e-3 * w
                Hs = (X * (q * (1 - q))[:, None]).T @ X + 1e-3 * np.eye(deg + 2)
                st = np.linalg.solve(Hs, g); w -= st
                if np.abs(st).max() < 1e-9:
                    break
            if deg == 1 or w[1] - 16 * abs(w[2]) > 0.05:
                break
        if deg == 1:
            w = np.r_[w[:2], 0.0, w[2]]
        out[mk] = [round(float(v), 5) for v in w]
    return out


KH = 10.0               # games of the model's own chance his season's hit rate starts with


def own_vals(m, mk):
    """his numbers this season, game by game, in one market"""
    parts = COMBO.get(mk, [mk])
    return np.array([sum(x[1 + STATS.index(q)] for q in parts) for x in m["g"]], float)


def own_curve(m, mk, c):
    """his season's hit rate at every rung, shrunk toward the model's curve c"""
    v = own_vals(m, mk)
    c = np.asarray(c, float)
    if not len(v):
        return c
    hits = np.array([(v >= k).sum() for k in range(len(c))], float)
    return (hits + KH * c) / (len(v) + KH)


def own_dd(m, p):
    g = m["g"]
    hits = sum(1 for x in g if sum(1 for i in (1, 2, 3) if x[i] >= 10) >= 2)
    return (hits + KH * p) / (len(g) + KH)


def _z(w, x, hx):
    z = w[0] + w[1] * x + w[2] * x ** 2
    return z + (w[3] * (hx - x) if len(w) > 3 else 0.0)


def recal(M, mk, p, h=None):
    """the model's chance through its market's map (none kept: as drawn);
       h his own season's hit rate there, shrunk toward the model (own_curve)"""
    w = (M.get("recal") or {}).get(mk)
    if not w or p is None:
        return p
    x = float(_lg(p))
    z = _z(w, x, x if h is None else float(_lg(h)))
    return float(1 / (1 + math.exp(-z)))


def recal_arr(M, mk, a, h=None):
    w = (M.get("recal") or {}).get(mk)
    if not w:
        return np.asarray(a, float)
    x = _lg(a)
    z = _z(w, x, x if h is None else _lg(h))
    out = 1 / (1 + np.exp(-z))
    a = np.asarray(a, float)
    return np.where(a >= 1.0, np.maximum(out, 0.999), np.where(a <= 0.0, np.minimum(out, 0.001), out))


# ----------------------------------------------- the in-season map ---
# The main markets' maps learned on 2025-26 still read this season's top
# low (Dec 17, 2026: DD read 75% won 86%, 20+ PTS read 85% won 89%). So each
# main market's map is refit every day on this season's own finished games
# before that day -- never the day being read -- ridged toward the 2025-26
# map (LAM_IN rows' worth), the way the season's level is kept.
MAINMK = ["pts20", "tpm1", "tpm2", "reb10", "ast10", "dd"]
LAM_IN = 20.0
SEASON = os.path.join(D, "data", "models", "nba_props_season.json")


def main_rows(m, d, got):
    """one man's main-market reads off his draws: [(market, p, own, won)]"""
    out = []
    for (mk, k), key in MAIN.items():
        c = sf(d[mk], KMAX[mk])
        if 0.01 < c[k] < 0.995:
            out.append((key, float(c[k]), float(own_curve(m, mk, c)[k]), int(got[mk] >= k)))
    pd = float(d["dd"].mean())
    out.append(("dd", pd, own_dd(m, pd), int(sum(got[x] >= 10 for x in ("pts", "reb", "ast")) >= 2)))
    return out


class InSeason:
    def __init__(self, M):
        self.M, self.rows, self.w, self.day = M, [], {}, None

    def add(self, day, rs):
        self.rows += [(day,) + tuple(r) for r in rs]

    def at(self, day):
        """the maps for a day: fit on the rows of the days before it"""
        if day == self.day:
            return
        self.day = day
        for mk in MAINMK:
            w0 = list((self.M.get("recal") or {}).get(mk) or [0.0, 1.0, 0.0, 0.0])
            w0 = np.array((w0 + [0.0])[:4] if len(w0) == 3 else w0, float)
            R = [r for r in self.rows if r[1] == mk and r[0] < day]
            if len(R) < 50:
                self.w[mk] = w0
                continue
            p, h, y = (np.array([r[i] for r in R], float) for i in (2, 3, 4))
            x = _lg(p)
            X = np.column_stack([np.ones(len(x)), x, x ** 2, _lg(h) - x])
            w = w0.copy()
            for _ in range(40):
                q = 1 / (1 + np.exp(-X @ w))
                g = X.T @ (q - y) + LAM_IN * (w - w0)
                Hs = (X * (q * (1 - q))[:, None]).T @ X + LAM_IN * np.eye(4)
                st = np.linalg.solve(Hs, g); w -= st
                if np.abs(st).max() < 1e-8:
                    break
            self.w[mk] = w

    def recal(self, mk, p, h):
        w = self.w.get(mk)
        if w is None:
            return recal(self.M, mk, p, h)
        z = _z(list(w), float(_lg(p)), float(_lg(h)))
        return float(1 / (1 + math.exp(-z)))


def got_of(r):
    got = {"pts": r[5], "reb": r[6], "ast": r[7], "tpm": r[8], "blk": r[13] if len(r) > 13 else 0}
    for k, parts in COMBO.items():
        got[k] = sum(got[x] for x in parts)
    return got


# ------------------------------------------------------------ the test ---
RUNGS = {"pts": [10, 15, 20, 25, 30, 35], "reb": [4, 6, 8, 10, 12], "ast": [2, 4, 6, 8, 10], "tpm": [1, 2, 3, 4, 5],
         "pr": [15, 20, 25, 30, 35, 40], "pa": [15, 20, 25, 30, 35, 40], "ra": [8, 10, 15, 20], "pra": [20, 25, 30, 35, 40, 45]}
H2HK = ["pts", "reb", "ast", "tpm", "blk"]
# the NBA's main markets (Jose, Dec 17, 2026, 7:27 AM), the NFL's ML and 1+
# PTD in basketball: graded strictly, each rung on its own; the moneyline is
# build/nba_reads.py's and the double-double is the "dd" market
MAIN = {("pts", 20): "pts20", ("tpm", 1): "tpm1", ("tpm", 2): "tpm2", ("reb", 10): "reb10", ("ast", 10): "ast10"}


def metrics(ps, ys):
    ps = np.clip(np.array(ps, float), 1e-4, 1 - 1e-4)
    ys = np.array(ys, float)
    if not len(ps):
        return {"n": 0}
    return {"n": int(len(ps)), "brier": round(float(((ps - ys) ** 2).mean()), 4),
            "logloss": round(float(-(ys * np.log(ps) + (1 - ys) * np.log(1 - ps)).mean()), 4)}


def calib(ps, ys):
    out = []
    ps, ys = np.array(ps, float), np.array(ys, float)
    for lo in range(0, 100, 10):
        sel = (ps * 100 >= lo) & (ps * 100 < lo + 10 + (1 if lo == 90 else 0))
        if sel.sum():
            out.append({"bin": "%d-%d" % (lo, lo + 10), "n": int(sel.sum()), "pred": round(100 * float(ps[sel].mean()), 1),
                        "actual": round(100 * float(ys[sel].mean()), 1)})
    return out


BANDS = [(50, 55), (55, 60), (60, 65), (65, 70), (70, 75), (75, 80), (80, 90), (90, 101)]


def bands(ps, ys):
    """the side the model favors, by how sure it is: won how often"""
    out = []
    ps, ys = np.array(ps, float), np.array(ys, float)
    conf = np.maximum(ps, 1 - ps) * 100
    right = np.where(ps >= 0.5, ys, 1 - ys)
    for lo, hi in BANDS:
        sel = (conf >= lo) & (conf < hi)
        if sel.sum():
            out.append({"band": "%d-%d" % (lo, min(hi, 100)), "n": int(sel.sum()), "pred": round(float(conf[sel].mean()), 1),
                        "won": round(100 * float(right[sel].mean()), 1)})
    return out


def nb_sf(mu, a, k):
    """P(X >= k) for a negative binomial with mean mu, Var mu + a mu^2"""
    from math import lgamma, exp, log
    if mu <= 0:
        return 0.0 if k > 0 else 1.0
    if a < 1e-6:
        p, s = exp(-mu), 0.0
        for i in range(k):
            s += p
            p *= mu / (i + 1)
        return max(0.0, 1 - s)
    r = 1.0 / a
    q = r / (r + mu)
    s = 0.0
    for i in range(k):
        s += exp(lgamma(i + r) - lgamma(r) - lgamma(i + 1) + r * log(q) + i * log(1 - q))
    return max(0.0, 1 - s)


def train():
    starts = {}
    rows, (prior, lrate, lpace) = collect(TRAIN, starts)
    print("training rows: %d" % len(rows))
    M = fit_all(rows)
    # the last map, learned where the fit never looked: the older seasons'
    # fit (2019-20 to 2024-25), its blind reads of 2025-26
    M5 = fit_all([r for r in rows if r[0] < CHECK])
    p5, l5, lp5 = starts[CHECK]
    M["recal"] = fit_recal(recal_rows(CHECK, M5, p5, l5, lp5))
    M["recal_from"] = "2025-26 read blind by a fit on 2019-20 to 2024-25"
    print("recal:", M["recal"])
    raw, main = {}, {}
    # the test season, walked forward with the fit frozen
    R = {}          # market -> [model p], [hit p baseline], [avg baseline], [y]
    near = {}

    IS = InSeason(M)
    mrec = []               # (season minutes, projected, played): the minutes test

    def add(mk, p, b1, b2, y, h=None):
        raw.setdefault(mk, [[], []])
        raw[mk][0].append(p); raw[mk][1].append(y)
        p = IS.recal(mk, p, h) if mk == "dd" else recal(M, mk, p, h) if mk in M["recal"] else p
        r = R.setdefault(mk, [[], [], [], []])
        r[0].append(p); r[1].append(b1); r[2].append(b2); r[3].append(y)
        if 0.15 <= p <= 0.85:
            r = near.setdefault(mk, [[], [], [], []])
            r[0].append(p); r[1].append(b1); r[2].append(b2); r[3].append(y)

    def visit(gid, rec, S, rs):
        drawn = {}
        day = rec[0][:10]
        IS.at(day)
        new = []
        for r, m, xs, xm in rs:
            if m["n"] < 3 or m["smin"] < 15:
                continue
            d = draw(M, xs, xm, rng_for(gid, r[0]), n=4000, lv=S.level)
            mrec.append((m["smin"], float(d["mp"]), r[4]))
            new += main_rows(m, d, got_of(r))       # into the in-season map once the game is over
            # the men a book prices: 3+ games in and 18+ minutes a night
            if m["smin"] < 18:
                continue
            drawn[r[0]] = (r, m, d)
            got = {s: r[SI[s]] for s in STATS}
            for k, parts in COMBO.items():
                got[k] = sum(got[p] for p in parts)
            g = m["g"]
            for mk, rungs in RUNGS.items():
                parts = COMBO.get(mk, [mk])
                hist = [sum(x[1 + STATS.index(p)] for p in parts) for x in g]
                avg = sum(hist) / len(hist)
                a_nb = sum(M["stats"][p]["alpha"] for p in parts) / len(parts)
                hc = own_curve(m, mk, sf(d[mk], KMAX[mk]))
                for k in rungs:
                    p = float((d[mk] >= k).mean())
                    hit = (sum(1 for v in hist if v >= k) + 0.5) / (len(hist) + 1)
                    add(mk, p, hit, nb_sf(avg, a_nb, k), 1 if got[mk] >= k else 0, hc[k])
                    if (mk, k) in MAIN:
                        r_ = main.setdefault(MAIN[(mk, k)], [[], []])
                        r_[0].append(IS.recal(MAIN[(mk, k)], p, hc[k])); r_[1].append(1 if got[mk] >= k else 0)
            c10 = sum(1 for s in ("pts", "reb", "ast") if got[s] >= 10)
            for mk, need in (("dd", 2), ("td", 3)):
                hist = [1 if sum(1 for i in (0, 1, 2) if x[1 + i] >= 10) >= need else 0 for x in g]
                p = float(d[mk].mean())
                add(mk, p, (sum(hist) + 0.5) / (len(hist) + 1), (sum(hist) + 0.5) / (len(hist) + 1), 1 if c10 >= need else 0,
                    own_dd(m, p) if mk == "dd" else None)
        # head to head and points together: each club's two best scorers, across
        top = {}
        for pid, (r, m, d) in drawn.items():
            top.setdefault(r[1], []).append((m["avg"]["pts"], pid))
        A = [p for _, p in sorted(top.get("away", []), reverse=True)[:2]]
        H = [p for _, p in sorted(top.get("home", []), reverse=True)[:2]]
        for a in A:
            for b in H:
                ra, ma, da = drawn[a]
                rb, mb, db = drawn[b]
                for s in H2HK:
                    ya, yb = ra[SI[s]], rb[SI[s]]
                    if ya == yb:
                        continue               # a push
                    p = h2h(da[s], db[s])
                    ha = [x[1 + STATS.index(s)] for x in ma["g"]]
                    hb = [x[1 + STATS.index(s)] for x in mb["g"]]
                    # naive: season averages, each a negative binomial
                    al = M["stats"][s]["alpha"]
                    b2 = naive_h2h(sum(ha) / len(ha), sum(hb) / len(hb), al)
                    add("h2h_" + s, p, b2, b2, 1 if ya > yb else 0)
                tot = da["pts"] + db["pts"]
                avg = ma["avg"]["pts"] + mb["avg"]["pts"]
                got = ra[5] + rb[5]
                for off in (-6, -2, 2, 6):
                    k = int(2 * round((avg + off) / 2))
                    p = float((tot >= k).mean())
                    b2 = naive_sum(ma["avg"]["pts"], mb["avg"]["pts"], M["stats"]["pts"]["alpha"], k)
                    add("together", p, b2, b2, 1 if got >= k else 0)
        IS.add(day, new)

    walk(TEST, prior, lrate, lpace, visit, M)
    test = {}
    for mk, (p, b1, b2, y) in R.items():
        nr = near.get(mk) or [[], [], [], []]
        test[mk] = {"model": metrics(p, y), "base_hitrate": metrics(b1, y), "base_avg": metrics(b2, y),
                    "near": {"model": metrics(nr[0], nr[3]), "base_hitrate": metrics(nr[1], nr[3]), "base_avg": metrics(nr[2], nr[3])},
                    "calibration": calib(p, y), "bands": bands(p, y),
                    "calibration_raw": calib(*raw[mk]), "model_raw": metrics(*raw[mk])}
    for k, (p, y) in main.items():
        test[k] = {"model": metrics(p, y), "calibration": calib(p, y), "bands": bands(p, y), "main": True}
    test["dd"]["main"] = True
    # the minutes, by the size of his season: the projection's bias and miss
    mt = {}
    for lo, hi in ((15, 24), (24, 30), (30, 34), (34, 48)):
        x = [(p, a) for s_, p, a in mrec if lo <= s_ < hi]
        if x:
            mt["%d-%d" % (lo, hi)] = {"n": len(x), "bias": round(sum(p - a for p, a in x) / len(x), 2),
                                     "mae": round(sum(abs(p - a) for p, a in x) / len(x), 2)}
    test["minutes"] = mt
    print("minutes:", mt)
    out = {"trained": "2019-20 (to the stoppage, no bubble) to 2025-26 regular seasons, %d man-games; minutes %s" % (len(rows), MIN_MODE),
           "tested": "2026-27 to %s, blind, walk-forward, fit frozen; men 3+ games in and 18+ minutes a night; chances through the map learned on 2025-26 (calibration_raw: before it)" % NOW.strftime("%Y-%m-%d"),
           "model": M, "test": test, "at": NOW.strftime("%Y-%m-%dT%H:%MZ")}
    os.makedirs(os.path.dirname(MODEL), exist_ok=True)
    json.dump(out, open(MODEL, "w"), indent=1)
    report(out)


def naive_h2h(ma, mb, a, n=4000):
    rng = np.random.default_rng(7)
    def nb(mu):
        lam = rng.gamma(1.0 / a, a * max(mu, 1e-3), n) if a > 1e-6 else np.full(n, mu)
        return rng.poisson(lam)
    return h2h(nb(ma), nb(mb))


def naive_sum(ma, mb, a, k, n=4000):
    rng = np.random.default_rng(11)
    def nb(mu):
        return rng.poisson(rng.gamma(1.0 / a, a * max(mu, 1e-3), n))
    return float((nb(ma) + nb(mb) >= k).mean())


def report(out):
    t = out["test"]
    print("%-10s %7s %8s %8s %8s   %8s %8s %8s" % ("market", "n", "model", "hitrate", "avgNB", "near n", "model", "avgNB"))
    for mk in sorted(t):
        x = t[mk]
        if "base_hitrate" not in x:
            continue
        print("%-10s %7d %8.4f %8.4f %8.4f   %8d %8.4f %8.4f   (log loss)" % (mk, x["model"]["n"], x["model"]["logloss"], x["base_hitrate"]["logloss"],
              x["base_avg"]["logloss"], x["near"]["model"].get("n", 0), x["near"]["model"].get("logloss", 0), x["near"]["base_avg"].get("logloss", 0)))
    for mk in sorted(t):
        print(mk, " ".join("%s:%s/%s(%d)" % (c["bin"], c["pred"], c["actual"], c["n"]) for c in t[mk].get("calibration") or []))


# ------------------------------------------------------------ scoring ---
H2HT = [("Points + Rebounds + Assists", "pra"), ("Three Pointers", "tpm"), ("Points", "pts"), ("Rebounds", "reb"),
        ("Assists", "ast"), ("Blocks", "blk")]


def h2h_kind(t):
    if re.search(r"spread", t or "", re.I):
        return None
    for name, k in H2HT:
        if ("Most %s H2H" % name) in (t or ""):
            return k
    return None


def injuries():
    """ESPN's injury report: {ESPN id: (status, what)} -- status Out,
       Doubtful, Questionable, Day-To-Day; what the injury, e.g. "hamstring" """
    from curl_cffi import requests as rq
    try:
        j = rq.get("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries", impersonate="chrome", timeout=30).json()
    except Exception:
        return {}
    out = {}
    for t in j.get("injuries", []):
        for i in t.get("injuries", []):
            for l in ((i.get("athlete") or {}).get("links") or []):
                m = re.search(r"/id/(\d+)", l.get("href") or "")
                if m:
                    d = i.get("details") or {}
                    what = " ".join(x for x in (d.get("side") if d.get("side") not in (None, "Not Specified") else "", d.get("type") or "") if x)
                    if not what:
                        w = re.search(r"\(([^)]+)\)", i.get("shortComment") or "")
                        what = w.group(1) if w else ""
                    out[m.group(1)] = (i.get("status") or "", what.lower())
                    break
    return out


def spot_names():
    """ESPN id -> name, for the men out named in a spot's reasons"""
    try:
        return dict(json.load(open(os.path.join(D, "data", "nba_bp", "names.json"))))
    except (OSError, ValueError):
        return {}


def news_now():
    """data/nba_news.json, if it was read in the last six hours"""
    try:
        J = json.load(open(os.path.join(D, "data", "nba_news.json")))
    except (OSError, ValueError):
        return None
    if NOW - T(J.get("at") or "2000-01-01T00:00Z") > dt.timedelta(hours=6):
        return None
    return J


# ------------------------------------------------------- the hit map ---
# Dec 18, 2026 (Jose: props are judged on the model's own hit rate, never on
# DraftKings' close). The read was too sure on the legs a book posts at
# -200 to +200 (blind 2026-27: its 60-70% won 55%), so those legs go through
# one last map learned only from what hit, per market:
#     logit(p') = a + b logit(read)
# fit on every main line posted this season (the line is only where the leg
# sits; its price never enters the map), read blind the way the scorer reads
# tonight (starters hidden), on the days before the day being read. It is
# used only while its walk-forward log loss against what hit beats the
# read's own at -200 to +200, and only on legs at -200 to +200, the ground
# it was learned on; a heavier rung keeps the read (its 90+ band won 90%+
# blind). The fit, its test, how often each band hit and the spots' test
# (build/nba_spots.py) are refit when a day of games lands and kept in
# data/models/nba_calib.json. A head to head or points-together price keeps
# the read's own chance.
CALIB = os.path.join(D, "data", "models", "nba_calib.json")
CAL_MIN = 1500          # legs the map needs before it is used
CAL_MK_N = 300          # and a market's own before it gets one
CAL_MK = set(STATS) | set(COMBO) | {"dd"}
CAL_LO, CAL_HI = -200, 200
_CAL = None


def calib_rows():
    """[{day, gid, pid, mk, line, oo, uo, p, qv, qn, won, up, down, elig}]: every
       DraftKings closing main line this season, read blind as the scorer and
       the ticket read tonight (main rungs through the in-season map), with
       the spots' push and pull keys"""
    import nba_props_grade as G
    import nba_spots as SP
    from ticket import implied
    J = json.load(open(MODEL))
    M = J["model"]
    lrate, lpace = league_start(TRAIN[-1])
    prior, lrate, lpace = walk(TRAIN[-1], {}, lrate, lpace).final()
    tied, miss, ng = G.bp_tie(TEST)
    IS = InSeason(M)
    rows = []

    def visit(gid, rec, S, rs):
        day = rec[0][:10]
        IS.at(day)
        A, H = rec[1], rec[2]
        new = []
        P = tied.get(gid) or {}
        cxs = None
        for r, m, xs, xm in rs:
            if m["n"] < 1:
                continue
            d = draw(M, xs, xm, rng_for(gid, r[0]), n=4000, lv=S.level)
            got = got_of(r)
            if m["n"] >= 3 and m["smin"] >= 15:
                new += main_rows(m, d, got)
            px = P.get(r[0])
            if not px:
                continue
            if cxs is None:
                out = {}
                for side, t in (("away", A), ("home", H)):
                    inbox = {x[0] for x in rec[5] if x[1] == side}
                    out[side] = [p for p in S.regulars(t) if p not in inbox]
                cxs = Season.cross({"away": S.context(A, H, False, T(rec[0]), out["away"]), "home": S.context(H, A, True, T(rec[0]), out["home"])})
            side = r[1]
            club, opp = (A, H) if side == "away" else (H, A)
            n10 = sum(1 for x in ("pts", "reb", "ast") if got[x] >= 10)
            for mk, (line, oo, uo) in px.items():
                if implied(oo) is None:
                    continue
                if mk == "dd":
                    pd = float(d["dd"].mean())
                    p, k, won, qn = IS.recal("dd", pd, own_dd(m, pd)), 0, int(n10 >= 2), None
                else:
                    if line is None or implied(uo) is None or mk not in KMAX:
                        continue
                    L = float(line)
                    if L.is_integer() and got[mk] == L:
                        continue                # a push: void
                    c = sf(d[mk], KMAX[mk])
                    h = own_curve(m, mk, c)
                    rc = recal_arr(M, mk, c, h)

                    def at(k):
                        if k >= len(rc):
                            return 0.0
                        key = MAIN.get((mk, k))
                        return IS.recal(key, float(c[k]), float(h[k])) if key else float(rc[k])
                    k = int(math.floor(L)) + 1
                    if L.is_integer():
                        pe = at(int(L)) - at(k)
                        p = at(k) / (1 - pe) if pe < 1 else 0.5
                    else:
                        p = at(k)
                    won = int(got[mk] > L)
                    qn = implied(oo) / (implied(oo) + implied(uo))
                up, down = SP.factors(M, m, cxs[side], cxs["home" if side == "away" else "away"], xs, float(d["mp"]), mk, k, club, opp)
                rows.append({"day": day, "gid": gid, "pid": r[0], "mk": mk, "line": line, "oo": oo, "uo": uo, "p": float(p),
                             "qv": implied(oo), "qn": qn, "won": won, "up": sorted({a for a, _ in up}), "down": sorted({a for a, _ in down}),
                             "elig": int(m["n"] >= 3 and m["smin"] >= 15)})
        IS.add(day, new)
    # the hour's lineups are not posted when most tickets are read: hidden
    nw0 = globals()["news_of"]
    globals()["news_of"] = lambda st, reason, start=None: nw0(st, reason, None)
    try:
        walk(TEST, prior, lrate, lpace, visit, M)
    finally:
        globals()["news_of"] = nw0
    return rows


def _cal_x(p):
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.column_stack([np.ones(len(p)), np.log(p / (1 - p))])


def calib_fit(R):
    """{market: (a, b)} on rows R, by Newton, lightly ridged toward the read as is"""
    by = {}
    for r in R:
        by.setdefault(r["mk"], []).append(r)
    out = {}
    for mk, rr in by.items():
        if len(rr) < CAL_MK_N:
            continue
        X = _cal_x([r["p"] for r in rr])
        y = np.array([r["won"] for r in rr], float)
        w0 = np.array([0.0, 1.0])
        w = w0.copy()
        for _ in range(40):
            s = 1 / (1 + np.exp(-X @ w))
            st = np.linalg.solve((X * (s * (1 - s))[:, None]).T @ X + np.eye(2), X.T @ (s - y) + (w - w0))
            w -= st
            if np.abs(st).max() < 1e-9:
                break
        out[mk] = [float(v) for v in w]
    return out


def _cal_one(W, mk, p):
    w = W.get(mk)
    if w is None:
        return p
    return float(1 / (1 + np.exp(-(_cal_x([p]) @ np.array(w))[0])))


def calib_walk(rows):
    """each row's chance through the map fit on the days before its own (the
       read itself until CAL_MIN legs are in)"""
    out = [r["p"] for r in rows]
    for day in sorted({r["day"] for r in rows}):
        tr = [r for r in rows if r["day"] < day]
        if len(tr) < CAL_MIN:
            continue
        W = calib_fit(tr)
        for i, r in enumerate(rows):
            if r["day"] == day:
                out[i] = _cal_one(W, r["mk"], r["p"])
    return out


def _am(o):
    return int(str(o).replace("−", "-").replace("+", ""))


def calib_test(rows, pc):
    def ll(ps, R):
        ps = np.clip(np.array(ps, float), 1e-4, 1 - 1e-4)
        y = np.array([r["won"] for r in R], float)
        return round(float(-(y * np.log(ps) + (1 - y) * np.log(1 - ps)).mean()), 4) if len(R) else None

    out = {}
    for nm, sel in (("band", lambda r: CAL_LO <= _am(r["oo"]) <= CAL_HI), ("all", lambda r: True),
                    ("band_since_dec1", lambda r: CAL_LO <= _am(r["oo"]) <= CAL_HI and r["day"] >= "2026-12-01")):
        ix = [i for i, r in enumerate(rows) if sel(r)]
        R = [rows[i] for i in ix]
        out[nm] = {"n": len(R), "read": ll([rows[i]["p"] for i in ix], R), "mapped": ll([pc[i] for i in ix], R)}
    tab = []
    for raw in (True, False):
        for lo in range(0, 100, 10):
            ix = [i for i, r in enumerate(rows) if CAL_LO <= _am(r["oo"]) <= CAL_HI and lo <= 100 * (r["p"] if raw else pc[i]) < lo + 10]
            if ix:
                tab.append({"of": "read" if raw else "mapped", "bin": "%d-%d" % (lo, lo + 10), "n": len(ix),
                            "said": round(100 * float(np.mean([rows[i]["p"] if raw else pc[i] for i in ix])), 1),
                            "won": round(100 * float(np.mean([rows[i]["won"] for i in ix])), 1)})
    out["calibration_band"] = tab
    return out


def words_test(rows, pc, use):
    """the ticket's TAKE and LEAN, blind, on the props it may call: priced
       -300 or better (Jose's floor, Dec 18, 2026; build/ticket.py PRICE_FLOOR).
       Each row's chance is the one the ticket would read (the map inside
       -200 to +200, the read elsewhere), its word by the market's own bands"""
    import ticket
    PB = ticket.prop_bands()
    out = {"take": [0, 0], "lean": [0, 0], "floor": ticket.PRICE_FLOOR}
    for r, q in zip(rows, pc):
        o = _am(r["oo"])
        if o < ticket.PRICE_FLOOR:
            continue
        p = q if use and CAL_LO <= o <= CAL_HI else r["p"]
        w = ticket.word_of(p, PB.get(r["mk"]) or {})
        if w in out:
            out[w][0] += 1
            out[w][1] += r["won"]
    return out


def price_map(force=False):
    """refit the hit map (and the spots' test) when a day of games lands"""
    import nba_props_grade as G
    import nba_spots
    J = json.load(open(MODEL))
    sig = [J.get("at"), len(G.bp_days(TEST)), len(G.nba_box.load(TEST)), "hits"]
    try:
        old = json.load(open(CALIB))
    except (OSError, ValueError):
        old = {}
    if old.get("sig") == sig and not force and "words" in old:
        return old
    rows = calib_rows()
    if not rows:
        return old
    pc = calib_walk(rows)
    t = calib_test(rows, pc)
    use = bool(t["band"]["mapped"] < t["band"]["read"])
    out = {"sig": sig, "at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "w": calib_fit(rows), "use": use, "rows": len(rows),
           "through": max(r["day"] for r in rows), "test": t, "words": words_test(rows, pc, use),
           "rule": "per market, logit(p') = a + b logit(read), fit on what hit on every main line of the season before the day read; "
                   "used only on legs at %d to +%d and only while its walk-forward log loss there beats the read's" % (CAL_LO, CAL_HI)}
    json.dump(out, open(CALIB, "w"), indent=1)
    global _CAL
    _CAL = None
    nba_spots.judge(rows, pc if use else [r["p"] for r in rows])
    return out


def cal(p, o, mk="pts"):
    """the read through the hit map on a leg at -200 to +200; the read itself
       anywhere else (the price only says where the leg sits)"""
    global _CAL
    if _CAL is None:
        try:
            _CAL = json.load(open(CALIB))
        except (OSError, ValueError):
            _CAL = {}
    W = _CAL.get("w")
    if p is None or mk not in CAL_MK or not _CAL.get("use") or not isinstance(W, dict) or (_CAL.get("rows") or 0) < CAL_MIN:
        return p
    try:
        n = _am(o)
    except (TypeError, ValueError):
        return p
    if not (CAL_LO <= n <= -100 or 100 <= n <= CAL_HI):
        return p
    return _cal_one(W, mk, p)


def mnote(m, mp, names):
    """one line on his minutes tonight, for the reasons (never drawn)"""
    rl = m.get("role")
    s = "%.0f min projected (season %.0f" % (mp, m["smin"])
    if not rl:
        return s + ")"
    s += ", lineup match %.0f" % rl["kmin"]
    wo = [(names.get(j, j), n) for j, n in rl["without"].items()]
    if wo:
        s += "; out tonight: " + ", ".join("%s (%d game%s without)" % (a, n, "" if n == 1 else "s") for a, n in wo[:4])
    if rl["pos_vac"] >= 1:
        s += "; +%.0f at his position from men he has not played without" % rl["pos_vac"]
    if rl["n_cur"] < m["n"]:
        s += "; %d of %d games with this club" % (rl["n_cur"], m["n"])
    return s + ")"


def score():
    J = json.load(open(MODEL))
    M = J["model"]
    price_map()                        # the hit map, refit when a day of games lands
    # this season's priors are last season's own games (final() reads
    # nothing earlier), so only the last training season is walked
    lrate, lpace = league_start(TRAIN[-1])
    prior, lrate, lpace = walk(TRAIN[-1], {}, lrate, lpace).final()
    # this season's main-market reads of its finished games, for the
    # in-season map (cached by game: the fit is frozen, so they never change)
    try:
        C = json.load(open(SEASON))
    except (OSError, ValueError):
        C = {}
    if C.get("model") != J.get("at"):
        C = {"model": J.get("at"), "games": {}}
    IS = InSeason(M)

    def visit(gid, rec, S_, rs):
        if gid not in C["games"]:
            new = []
            for r, m, xs, xm in rs:
                if m["n"] < 3 or m["smin"] < 15:
                    continue
                d = draw(M, xs, xm, rng_for(gid, r[0]), n=4000, lv=S_.level)
                new += [list(x) for x in main_rows(m, d, got_of(r))]
            C["games"][gid] = [rec[0][:10], new]
        day, new = C["games"][gid]
        IS.add(day, new)
    S = walk(TEST, prior, lrate, lpace, visit, M)
    if "--dry" not in sys.argv:
        json.dump(C, open(SEASON, "w"), separators=(",", ":"))
    IS.at("9999")
    G = (json.load(open(CARDS)).get("games") or {})
    # tonight's news: build/nba_news.py's merge (the league's report first),
    # else ESPN's injury list alone
    NW = news_now()
    if NW:
        inj = {p: (v["st"], v.get("why") or "") for p, v in (NW.get("men") or {}).items()}
    else:
        inj = injuries()
    out_ids = {p for p, (st, _) in inj.items() if st.lower() in ("out", "doubtful")}
    lineup = (NW or {}).get("start") or {}
    lineup_clubs = {S.P.get(p, {}).get("team") for p in lineup}
    os.makedirs(OUTDIR, exist_ok=True)
    n = 0
    for gid, g in G.items():
        kick = T(g.get("when") or "2000-01-01T00:00Z")
        if kick <= NOW:
            continue                   # read frozen at the tip
        A, H = (g.get("away") or {}).get("ab"), (g.get("home") or {}).get("ab")
        if not A or not H:
            continue
        # every man of each club listed out or doubtful: the regulars' share
        # of the stats (vac) reads the regulars among them, the role (ROLE)
        # the rotation
        cx = Season.cross({"away": S.context(A, H, False, kick, [p for p in out_ids if S.P.get(p, {}).get("team") == A]),
                           "home": S.context(H, A, True, kick, [p for p in out_ids if S.P.get(p, {}).get("team") == H])})
        men, drawn = {}, {}
        side_of, nm = {}, {}
        # the spots' reasons (build/nba_spots.py): who is out on each club
        import nba_spots
        NMS = spot_names()
        gone = {sd: [NMS.get(p, p) for p in S.regulars(t) if p in out_ids] for sd, t in (("away", A), ("home", H))}
        dkp = {}
        # every man DraftKings prices and a call is made on, the card's five and the rest (build/nba_men.py)
        import nba_men
        for sd in ("away", "home"):
            for p in nba_men.called(gid, g, sd):
                NMS.setdefault(str(p["id"]), p.get("name") or "")
                dkp[str(p["id"])] = p.get("dk") or {}
        for side in ("away", "home"):
            for p in nba_men.called(gid, g, side):
                side_of[str(p["id"])] = side
                nm[str(p["id"])] = p.get("name") or ""
        for h in g.get("h2h") or []:
            side_of.setdefault(str(h["pid"]), None)
        for c in g.get("combo") or []:
            side_of.setdefault(str(c["a"]), None)
            side_of.setdefault(str(c["b"]), None)
        for pid, side in side_of.items():
            p = S.P.get(pid)
            if not p:
                continue                       # never played: no read
            if side is None:
                side = "away" if p.get("team") == A else "home" if p.get("team") == H else None
            if side is None:
                continue
            m = S.man(pid)
            st, why = inj.get(pid) or (None, "")
            # a club whose starting five NBA.com has posted: in it or not
            stn = 1 if pid in lineup else (0 if p.get("team") in lineup_clubs else None)
            nw = news_of(st, why, stn)
            xs, xm = S.features(m, cx[side], nw)
            d = draw(M, xs, xm, rng_for(gid, pid), lv=S.level)
            drawn[pid] = d
            # every playable over DraftKings posts on him: the situations
            # that push its chance up or down, for the spots list
            why = {}
            other = "home" if side == "away" else "away"
            club, opp = (A, H) if side == "away" else (H, A)
            for mk, lad in (dkp.get(pid) or {}).items():
                if mk == "dd":
                    if lad and nba_spots.playable(lad[0]):
                        why["dd"] = nba_spots.factors(M, m, cx[side], cx[other], xs, float(d["mp"]), "dd", 0, club, opp, gone[side], gone[other], nw)
                elif (mk in COMBO or mk in STATS) and isinstance(lad, dict):
                    for v, slot in lad.items():
                        if str(v).isdigit() and slot and nba_spots.playable(slot[0]):
                            why["%s|%s" % (mk, v)] = nba_spots.factors(M, m, cx[side], cx[other], xs, float(d["mp"]), mk, int(v), club, opp,
                                                                     gone[side], gone[other], nw)
            men[pid] = {"side": side, "min": round(float(d["mp"]), 1), "gp": m["n"], "news": [nw["st"], nw["grp"], stn],
                        "mnote": mnote(m, float(d["mp"]), NMS),
                        "mean": {k: round(float(d[k].mean()), 2) for k in list(STATS) + list(COMBO)},
                        "sf": {k: trim(recal_arr(M, k, sf(d[k], KMAX[k]), own_curve(m, k, sf(d[k], KMAX[k])))) for k in list(STATS) + list(COMBO)},
                        "dd": round(IS.recal("dd", float(d["dd"].mean()), own_dd(m, float(d["dd"].mean()))), 4), "td": round(float(d["td"].mean()), 4),
                        "main": {key: round(IS.recal(key, float((d[mk] >= k).mean()), own_curve(m, mk, sf(d[mk], KMAX[mk]))[k]), 4)
                                 for (mk, k), key in MAIN.items()},
                        "why": why}
        hh = {}
        for h in g.get("h2h") or []:
            hh.setdefault(h["m"], []).append(h)
        h2 = {}
        for mid, pair in hh.items():
            if len(pair) != 2:
                continue
            k = h2h_kind(pair[0].get("type"))
            a, b = str(pair[0]["pid"]), str(pair[1]["pid"])
            if not k or a not in drawn or b not in drawn:
                continue
            pa = h2h(drawn[a][k], drawn[b][k])
            h2[pair[0]["sel"]] = round(pa, 4)
            h2[pair[1]["sel"]] = round(1 - pa, 4)
            h2["%s|%s|%s" % (k, a, b)] = round(pa, 4)       # the grader's key
            h2["%s|%s|%s" % (k, b, a)] = round(1 - pa, 4)
        both = {}
        for c in g.get("combo") or []:
            a, b = str(c["a"]), str(c["b"])
            if c.get("k") != "pts" or a not in drawn or b not in drawn:
                continue
            tot = drawn[a]["pts"] + drawn[b]["pts"]
            both["%s|%s" % (a, b)] = {v: round(float((tot >= int(v)).mean()), 4) for v in (c.get("ln") or {})}
        if "--dry" in sys.argv:
            n += 1
            continue
        json.dump({"gid": gid, "kick": g.get("when"), "at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "out": sorted(p for p in out_ids if p in men or S.P.get(p, {}).get("team") in (A, H)),
                   "men": men, "h2h": h2, "both": both}, open(os.path.join(OUTDIR, "%s.json" % gid), "w"), separators=(",", ":"), sort_keys=True)
        n += 1
    print("nba props: %d games read" % n)


if __name__ == "__main__":
    if "--train" in sys.argv:
        train()
    elif "--calib" in sys.argv:
        print(json.dumps({k: v for k, v in price_map(force=True).items() if k != "test"}, indent=1))
    else:
        score()
