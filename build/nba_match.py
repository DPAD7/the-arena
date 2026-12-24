"""Who guards him, from NBA.com's own matchup record (Dec 22, 2026).

   For every man in a game, from the games before it and nothing else:

     the men likely to guard him   the opponent's rotation over its last three
                                   games (tonight: less the men listed out),
                                   each weighed by how many possessions a game
                                   he has spent guarding men of this man's
                                   position
     how soft that group is        what those defenders have given up per
                                   possession against everyone -- points,
                                   threes made and tried, assists -- beside the
                                   league's rate, weighed the same way
                                   (mu_soft_pts, mu_soft_tpm, mu_soft_tpa,
                                   mu_soft_ast: 0.10 is ten in a hundred more
                                   than the league gives up)
     his own history with them     possessions he has had against those same
                                   men and what he did with them, beside his
                                   own usual rate (mu_h_poss, mu_h_pts,
                                   mu_h_tpm, mu_h_ast)
     his shots                     how hard his shots have been over his last
                                   ten games (sq_q: the share an average man
                                   makes of them), what he has made beyond
                                   that (sq_over) and how many a game (sq_n),
                                   from Inside the Game's shot difficulty
     the one man                   the likeliest defender's share (mu_top) and
                                   his own softness (mu_top_soft), and his
                                   name with the numbers, for the reason under
                                   a call (mu_who, never a column)

   Everything is read from data/nba_com.db (build/nba_sql.py), never NBA.com.
   The loop (build/nba_loop.py) keeps the record of each of these like every
   other column and quotes one only where calls in it have hit clearly more.

   data/nba_match/ids.json    ESPN's id for a man -> NBA.com's, tied by his
                              name inside his own club's box (a recorded fact,
                              added to whenever a new man appears)
   data/nba_match/now.json    tonight: {ESPN id: {column: value, "mu_who": ..}}

       python3 build/nba_match.py              tonight's men (the cards)
       python3 build/nba_match.py --season F   every man-game so far, to F
                                               (parquet), for the season replay
"""
import collections
import json
import os
import sys

import numpy as np
import pandas as pd

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
import nba_sql  # noqa: E402
from whoname import key  # noqa: E402

DIR = os.path.join(D, "data", "nba_match")
BACK = {v: k for k, v in nba_sql.AB.items()}        # the board's club code -> NBA.com's
STATS = ("pts", "tpm", "tpa", "ast")
N0 = 150.0                    # possessions of the league's rate a defender starts with
COLS = ["mu_soft_pts", "mu_soft_tpm", "mu_soft_tpa", "mu_soft_ast", "mu_h_poss", "mu_h_pts", "mu_h_tpm", "mu_h_ast", "mu_top", "mu_top_soft", "mu_n"]


def load():
    con = nba_sql.connect()
    M = pd.read_sql("""select m.gameId, g.date, g.espn_id, m.off_id, m.def_id, m.off_team, m.def_team, m.def_name, m.partialPossessions poss,
                              m.playerPoints pts, m.matchupThreePointersMade tpm, m.matchupThreePointersAttempted tpa, m.matchupAssists ast
                       from matchups m join games g on g.gameId = m.gameId where g.date != '' and m.partialPossessions > 0""", con)
    B = pd.read_sql("""select b.gameId, g.date, g.espn_id, b.team, b.opp, b.personId, b.name, b.min_s from box_traditional b join games g on g.gameId = b.gameId
                       where g.date != '' and b.min_s > 0""", con)
    try:
        P = pd.read_sql("select PERSON_ID, POSITION from players", con)
        pos = {int(a): (str(b or "F")[:1] if str(b or "F")[:1] in "GFC" else "F") for a, b in zip(P.PERSON_ID, P.POSITION)}
    except Exception:
        pos = {}
    # every shot with how hard it was (Inside the Game: the chance an average man makes that shot). The league's
    # shot log where his Mac's season pull put it, the blueprint's postgame report (kept nightly) for the rest
    SH = []
    for tab, who, q in (("itg_shotlog_shots", "playerId", "shotQuality"), ("bp_postgame_shot_difficulty_shotdifficulty", "shooter_playerId", "expFieldGoalPct"),
                        ("itg_blueprint_postgame_shot_difficulty_shotdifficulty", "shooter_playerId", "expFieldGoalPct")):
        try:
            x = pd.read_sql("select s.gameId, g.date, s.%s he, s.%s q, s.success made from %s s join games g on g.gameId = s.gameId where g.date != ''" % (who, q, tab), con)
        except Exception:
            continue
        x = x[~x.gameId.isin(set().union(*[set(y.gameId) for y in SH]) if SH else set())]
        SH.append(x.dropna())
    SH = pd.concat(SH, ignore_index=True) if SH else pd.DataFrame(columns=["gameId", "date", "he", "q", "made"])
    SH = SH.assign(made=pd.to_numeric(SH.made, errors="coerce"), q=pd.to_numeric(SH.q, errors="coerce")).dropna()
    SH = SH.groupby(["date", "gameId", "he"]).agg(n=("q", "size"), q=("q", "sum"), made=("made", "sum")).reset_index()
    con.close()
    return M, B, pos, SH


class State:
    """the record up to a moment, added to one day at a time"""

    def __init__(self, pos):
        self.pos = pos
        self.d_all = collections.defaultdict(lambda: np.zeros(5))            # defender: poss, pts, tpm, tpa, ast given up
        self.d_pos = collections.defaultdict(lambda: collections.deque(maxlen=10))   # (defender, G/F/C): possessions a game, last ten
        self.pair = collections.defaultdict(lambda: np.zeros(5))             # (he, defender): poss, pts, tpm, tpa, ast
        self.o_all = collections.defaultdict(lambda: np.zeros(5))            # he: the same against everyone
        self.lg = np.zeros(5)
        self.last = collections.defaultdict(lambda: collections.deque(maxlen=3))     # club: its last three games' men
        self.name = {}
        self.sq = collections.defaultdict(lambda: collections.deque(maxlen=10))      # he: shots, their summed difficulty, makes; last ten games

    def add_day(self, m, b, sh=None):
        if sh is not None:
            for he, n, q, made in zip(sh.he.values, sh.n.values, sh.q.values, sh.made.values):
                self.sq[int(he)].append((float(n), float(q), float(made)))
        v = m[["poss", "pts", "tpm", "tpa", "ast"]].fillna(0).values
        for o, d, x in zip(m.off_id.values, m.def_id.values, v):
            self.d_all[d] += x
            self.pair[(o, d)] += x
            self.o_all[o] += x
            self.lg += x
        m = m.assign(g=[self.pos.get(int(o), "F") for o in m.off_id.values])
        for (gid, d), t in m.groupby(["gameId", "def_id"]):
            by = t.groupby("g").poss.sum()
            for g in "GFC":
                self.d_pos[(d, g)].append(float(by.get(g, 0.0)))
        for d, n in zip(m.def_id.values, m.def_name.values):
            self.name[d] = n
        for (gid, team), t in b.groupby(["gameId", "team"]):
            self.last[team].append(set(int(x) for x in t.personId.values))
        for p, n in zip(b.personId.values, b.name.values):
            self.name[int(p)] = n

    def shots(self, he):
        """how hard his shots have been and what he has made of them, over his last ten games"""
        d = self.sq.get(int(he))
        if not d:
            return {}
        n, q, made = (sum(x[i] for x in d) for i in range(3))
        if n < 30:
            return {}
        return {"sq_q": q / n, "sq_over": (made - q) / n, "sq_n": n / len(d)}

    def read(self, he, opp, out=()):
        """the columns for one man against one club, from the record as it stands"""
        r = self._read(he, opp, out)
        s = self.shots(he)
        if s:
            r = dict(r or {}, **s)
        return r

    def _read(self, he, opp, out=()):
        cand = sorted(set().union(*self.last[opp]) - set(out)) if self.last[opp] else []
        if not cand or self.lg[0] < 2000:
            return None
        g = self.pos.get(int(he), "F")
        w = np.array([np.mean(self.d_pos[(d, g)]) if self.d_pos[(d, g)] else 0.0 for d in cand])
        if w.sum() <= 0:
            return None
        w = w / w.sum()
        L = self.lg[1:] / self.lg[0]                                          # the league's rates per possession
        A = np.array([(self.d_all[d][1:] + L * N0) / (self.d_all[d][0] + N0) for d in cand])   # each defender's, started at the league's
        soft = (A / np.maximum(L, 1e-9) - 1.0)
        r = dict(zip(["mu_soft_pts", "mu_soft_tpm", "mu_soft_tpa", "mu_soft_ast"], (soft * w[:, None]).sum(0)))
        H = np.sum([self.pair[(he, d)] for d in cand if (he, d) in self.pair] or [np.zeros(5)], 0)
        own = self.o_all[he]
        r["mu_h_poss"] = float(H[0])
        for i, k in ((1, "pts"), (2, "tpm"), (4, "ast")):
            r["mu_h_" + k] = float(H[i] / H[0] - own[i] / own[0]) if H[0] >= 15 and own[0] >= 100 else np.nan
        j = int(np.argmax(w))
        top = cand[j]
        r["mu_top"], r["mu_top_soft"], r["mu_n"] = float(w[j]), float(soft[j][0]), float(len(cand))
        hp = self.pair.get((he, top))
        r["mu_who"] = json.dumps({"name": self.name.get(top, ""), "per100": round(100 * float(A[j][0]), 1), "lg100": round(100 * float(L[0]), 1),
                                  "poss": round(float(self.d_all[top][0])), "h_poss": round(float(hp[0])) if hp is not None else 0,
                                  "h_pts": round(float(hp[1])) if hp is not None else 0, "hg_poss": round(float(H[0])), "hg_pts": round(float(H[1]))})
        return {k: (float(v) if k != "mu_who" else v) for k, v in r.items()}


def ids(B=None):
    """ESPN's id -> NBA.com's. A man is tied once, by his name inside his own club's box of the same game."""
    try:
        have = json.load(open(os.path.join(DIR, "ids.json")))
    except (OSError, ValueError):
        have = {}
    if B is None:
        return have
    names = {}
    try:
        names = json.load(open(os.path.join(D, "data", "nba_bp", "names.json")))
    except (OSError, ValueError):
        pass
    box = {}
    for f in ("2026.json", "2027.json"):
        try:
            box.update(json.load(open(os.path.join(D, "data", "nba_box", f))))
        except (OSError, ValueError):
            pass
    votes = collections.defaultdict(collections.Counter)
    for (eg, team), t in B[B.espn_id.notna()].groupby(["espn_id", "team"]):
        x = box.get(str(eg))
        if not x:
            continue
        side = "away" if nba_sql.AB.get(team, team) == x[1] else "home"
        es = [e for e in x[5] if e[1] == side]
        for nid, nm in zip(t.personId.values, t.name.values):
            c = [e[0] for e in es if key(names.get(e[0]) or "") == key(nm)]
            if len(c) == 1:
                votes[str(c[0])][int(nid)] += 1
    n = 0
    for pid, c in votes.items():
        (nid, k), = c.most_common(1)
        if k / sum(c.values()) >= 0.9 and have.get(pid) != nid:
            have[pid] = nid
            n += 1
    if n:
        os.makedirs(DIR, exist_ok=True)
        json.dump(have, open(os.path.join(DIR, "ids.json"), "w"), separators=(",", ":"), sort_keys=True)
    return have


def season(out):
    """every man-game so far, each from the games before it"""
    M, B, pos, SH = load()
    S = State(pos)
    back = {v: k for k, v in ids(B).items()}
    rows = []
    mg = {d: t for d, t in M.groupby("date")}
    sg = {d: t for d, t in SH.groupby("date")}
    for day, b in B.groupby("date", sort=True):
        for he, opp, eg in zip(b.personId.values, b.opp.values, b.espn_id.values):
            r = S.read(int(he), opp)
            if r and eg and int(he) in back:
                r.update(pid=back[int(he)], gid=str(eg))
                rows.append(r)
        S.add_day(mg.get(day, M.iloc[:0]), b, sg.get(day))
    R = pd.DataFrame(rows)
    R.to_parquet(out, index=False)
    print("nba_match: %d man-games with matchup columns, %s to %s -> %s" % (len(R), B.date.min(), B.date.max(), out))


def tonight():
    M, B, pos, SH = load()
    S = State(pos)
    mg = {d: t for d, t in M.groupby("date")}
    sg = {d: t for d, t in SH.groupby("date")}
    for day, b in B.groupby("date", sort=True):
        S.add_day(mg.get(day, M.iloc[:0]), b, sg.get(day))
    I = ids(B)
    try:
        cards = json.load(open(os.path.join(D, "site", "nba_cards.json"))).get("games") or {}
        news = json.load(open(os.path.join(D, "data", "nba_news.json"))).get("men") or {}
    except (OSError, ValueError):
        cards, news = {}, {}
    outs = {I[p] for p, v in news.items() if v.get("st") == "out" and p in I}
    # a man on tonight's card with no id yet: his name inside his club's last games
    byname = collections.defaultdict(dict)
    for team, t in B.sort_values("date").groupby("team"):
        for nid, nm in zip(t.personId.values, t.name.values):
            byname[nba_sql.AB.get(team, team)][key(nm)] = int(nid)
    res, new = {}, 0
    for gid, G in cards.items():
        a, h = (G.get("away") or {}).get("ab"), (G.get("home") or {}).get("ab")
        for side, club, opp in (("away", a, h), ("home", h, a)):
            for pl in __import__("nba_men").called(gid, G, side):      # the card's five and every other priced man
                pid = str(pl["id"])
                nid = I.get(pid) or byname.get(club, {}).get(key(pl.get("name") or ""))
                if nid is None:
                    continue
                if pid not in I:
                    I[pid] = nid
                    new += 1
                r = S.read(int(nid), BACK.get(opp, opp), outs)
                if r:
                    res[pid] = {k: (round(v, 4) if isinstance(v, float) and v == v else None if isinstance(v, float) else v) for k, v in r.items()}
    os.makedirs(DIR, exist_ok=True)
    if new:
        json.dump(I, open(os.path.join(DIR, "ids.json"), "w"), separators=(",", ":"), sort_keys=True)
    json.dump(res, open(os.path.join(DIR, "now.json"), "w"), separators=(",", ":"), sort_keys=True)
    print("nba_match: %d men tonight with matchup columns (%d games of record, through %s; %d men newly tied)" % (len(res), B.gameId.nunique(), B.date.max(), new))


if __name__ == "__main__":
    if "--season" in sys.argv:
        season(sys.argv[sys.argv.index("--season") + 1])
    else:
        tonight()
