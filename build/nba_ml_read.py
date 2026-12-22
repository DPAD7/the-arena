"""The NBA moneyline's word, from stats alone (Dec 22, 2026).

   One row a club a game, from the ESPN box scores in data/nba_box/ and nothing
   else: no price, and nothing that needs to know who sits tonight. What each
   club brings in as of the morning -- its margin and wins this season and over
   its last ten, at this venue, last season's margin, its pace, its rest, a back
   to back, games in a row on the road -- and the same for the other club. A
   boosted fit on every game before today scores tonight's two clubs; the two
   numbers are squared up to add to 100.

   The words are cut where the five blind seasons held (each scored by a fit on
   only the seasons before it; `--blind` prints the record): the likelier club
   is a TAKE at TAKE and over and a LEAN under it -- a game always has a winner,
   so the read's club is always worded (Dec 22, 2026) -- and the other club is
   a PASS. The price never moves the word.

   The bands, the likelier club, won-lost (out of 100) in 2022-23 | 2023-24 |
   2024-25 | 2025-26 | 2026-27 to Dec 21:
     85 and over   7-1 (88) | 18-2 (90) | 40-3 (93) | 50-11 (82) | 21-4 (84)
     70 to 84      240-76 (76) | 269-72 (79) | 293-83 (78) | 338-82 (80) | 97-35 (73)
     under 70      477-350 (58) | 474-315 (60) | 436-298 (59) | 401-270 (60) | 114-86 (57)
   80 to 84 on its own was 30-9 (77) in 2022-23, so the TAKE starts at 85.

     data/nba_ml_reads.json   {"made", "games": {gid: {"side": away | home, "p": the
                         side's number out of 100, "call": take | lean | pass,
                         "why": what it saw, both clubs side by side}}}

   ticket.py reads it for the NBA ML rows, the way the NFL's reads data/ml_reads.json.

   --blind    the five blind seasons, by band
   --season   every night of this season, each scored by a fit on the games before it
"""
import os, sys, json, glob, datetime as dt
import numpy as np, pandas as pd

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAKE, LEAN = 0.85, 0.70
MIN_GP = 5
TC = ["t_pace", "t_mar", "t_win", "t_gp", "t_mar10", "t_win10", "t_rest", "t_b2b", "t_road", "t_prev", "t_venue"]
DC = ["t_mar", "t_mar10", "t_rest", "t_prev"]
MF = ["home"] + TC + ["x" + c for c in TC] + ["d_" + c for c in DC]


def games():
    """every club-game on file: two rows a game"""
    rows = []
    for f in sorted(glob.glob(os.path.join(D, "data", "nba_box", "*.json"))):
        y = int(os.path.basename(f)[:4])
        for gid, g in json.load(open(f)).items():
            if g[3] is None or g[4] is None:
                continue
            po = {"away": 0.0, "home": 0.0}
            for r in g[5]:
                if len(r) > 12 and r[4]:
                    po[r[1]] += (r[9] or 0) + 0.44 * (r[10] or 0) + (r[11] or 0) - (r[12] or 0)
            for w, o in (("away", "home"), ("home", "away")):
                me, ot = (g[1], g[2]) if w == "away" else (g[2], g[1])
                mp, op = (g[3], g[4]) if w == "away" else (g[4], g[3])
                rows.append({"season": y, "gid": str(gid), "tip": g[0], "team": me, "opp": ot, "home": int(w == "home"),
                             "mar": float(mp - op), "win": float(mp > op), "poss": po[w] or np.nan})
    return pd.DataFrame(rows)


def coming(have, season):
    """the games still to tip that the board holds (site/nba.json), today and tomorrow"""
    try:
        N = json.load(open(os.path.join(D, "site", "nba.json")))
    except Exception:
        return pd.DataFrame()
    now = dt.datetime.now(dt.timezone.utc)
    rows = []
    for day in sorted(N.get("days") or {}):
        for r in N["days"][day]:
            gid, tip = str(r[0]), r[1]
            if gid in have or not tip:
                continue
            t = dt.datetime.fromisoformat(tip.replace("Z", "+00:00"))
            if not (now - dt.timedelta(hours=8) < t < now + dt.timedelta(hours=40)):
                continue
            a, h = r[5][0], r[6][0]
            for me, ot, hm in ((a, h, 0), (h, a, 1)):
                rows.append({"season": season, "gid": gid, "tip": tip, "team": me, "opp": ot, "home": hm, "mar": np.nan, "win": np.nan, "poss": np.nan})
    return pd.DataFrame(rows)


def table(tm):
    """what each club brings into each game, from the games before it only"""
    tm = tm.sort_values(["tip", "gid"]).reset_index(drop=True)
    k = tm.team + tm.season.astype(str)
    gk = tm.groupby(k)
    played = tm.mar.notna().astype(float)
    n = (played.groupby(k).cumsum() - played).replace(0, np.nan)
    for c, o in (("poss", "t_pace"), ("mar", "t_mar"), ("win", "t_win")):
        v = tm[c].fillna(0.0)
        m = tm[c].notna().astype(float)
        tm[o] = (v.groupby(k).cumsum() - v) / ((m.groupby(k).cumsum() - m).replace(0, np.nan) if c == "poss" else n)
    tm["t_gp"] = (played.groupby(k).cumsum() - played)
    tm["t_mar10"] = gk.mar.transform(lambda x: x.shift(1).rolling(10, min_periods=3).mean())
    tm["t_win10"] = gk.win.transform(lambda x: x.shift(1).rolling(10, min_periods=3).mean())
    tt = pd.to_datetime(tm.tip, utc=True)
    tm["t_rest"] = ((tt - tt.groupby(k).shift(1)).dt.total_seconds() / 86400).clip(upper=7)
    tm["t_b2b"] = (tm.t_rest < 1.6).astype(float)
    away = 1 - tm.home
    run = (away != away.groupby(k).shift(1)).groupby(k).cumsum()
    tm["t_road"] = away.groupby([k, run]).cumsum() * away          # games in a row away, this one included
    ps = tm.groupby(["team", "season"]).mar.mean().reset_index()
    ps["season"] += 1
    tm = tm.merge(ps.rename(columns={"mar": "t_prev"}), on=["team", "season"], how="left")
    kv = tm.team + tm.season.astype(str) + tm.home.astype(str)
    w, m = tm.win.fillna(0.0), tm.win.notna().astype(float)
    tm["t_venue"] = (w.groupby(kv).cumsum() - w) / (m.groupby(kv).cumsum() - m).replace(0, np.nan)
    T = tm.merge(tm[["gid", "team"] + TC].rename(columns={"team": "opp", **{c: "x" + c for c in TC}}), on=["gid", "opp"], how="left")
    for c in DC:
        T["d_" + c] = T[c] - T["x" + c]
    return T


def fit(tr):
    from sklearn.ensemble import HistGradientBoostingClassifier as HGB
    return HGB(max_iter=150, learning_rate=0.05, max_leaf_nodes=8, min_samples_leaf=80, l2_regularization=1.0,
               early_stopping=False, random_state=0).fit(tr[MF].astype(float), tr.win)


def score(c, te):
    """each club's number, the two of a game squared up to add to 1"""
    te = te.copy()
    te["raw"] = c.predict_proba(te[MF].astype(float))[:, 1]
    o = te[["gid", "team", "raw"]].rename(columns={"team": "opp", "raw": "oraw"})
    te = te.merge(o, on=["gid", "opp"], how="left")
    te["q"] = (te.raw + 1 - te.oraw.fillna(1 - te.raw)) / 2
    return te


def call(q):
    """a game always has a winner, so the likelier club is always worded (Jose, Dec 22, 2026): a TAKE at TAKE and
       over, a LEAN under it. LEAN is kept as the line the record is read at: 70 to 84 held, under 70 did not"""
    return "take" if q >= TAKE else "lean"


def why(a, h):
    """what the read saw, both clubs side by side, away first: the lines the sheet lists under the ML read"""
    out = []
    def line(label, c, fmt, scale=1.0):
        if pd.notna(a[c]) and pd.notna(h[c]):
            out.append("%s: %s %s, %s %s" % (label, a.team, fmt % (scale * a[c]), h.team, fmt % (scale * h[c])))
    line("Scoring margin", "t_mar", "%+.1f")
    line("Last 10, margin", "t_mar10", "%+.1f")
    line("Win %", "t_win", "%.0f%%", 100)
    if pd.notna(a.t_venue) and pd.notna(h.t_venue):
        out.append("Win %% on the road %s %.0f%%, at home %s %.0f%%" % (a.team, 100 * a.t_venue, h.team, 100 * h.t_venue))
    line("Days of rest", "t_rest", "%.0f")
    line("Last season, margin", "t_prev", "%+.1f")
    return out


def ready(T):
    return T[(T.t_gp >= MIN_GP) & (T.xt_gp >= MIN_GP)]


def wl(h):
    n, w = len(h), int(h.sum())
    return "%d-%d (%d)" % (w, n - w, round(100 * w / n)) if n else "none"


def blind():
    T = table(games())
    R = ready(T)
    out = []
    for y in sorted(T.season.unique())[3:]:
        out.append(score(fit(R[R.season < y]), R[R.season == y]))
    P = pd.concat(out)
    P = P[P.q >= 0.5]
    P = P[~((P.q == 0.5) & (P.home == 0))]
    bands = [(.90, 1.01), (.85, .90), (.80, .85), (.75, .80), (.70, .75), (.65, .70), (.60, .65), (.55, .60), (.50, .55)]
    print("the likelier club, by its number, each season scored by a fit on the seasons before it")
    for lo, hi in bands:
        print("  %2d-%-3d " % (100 * lo, min(99, 100 * hi - 1)) + " | ".join("%d %s" % (y, wl(P[(P.season == y) & (P.q >= lo) & (P.q < hi)].win)) for y in sorted(P.season.unique())))
    for nm, lo, hi in (("TAKE", TAKE, 1.01), ("LEAN 70 to 84", LEAN, TAKE), ("LEAN under 70", 0.5, LEAN), ("LEAN, all", 0.5, TAKE)):
        print("  %s " % nm + " | ".join("%d %s" % (y, wl(P[(P.season == y) & (P.q >= lo) & (P.q < hi)].win)) for y in sorted(P.season.unique())) + " || all " + wl(P[(P.q >= lo) & (P.q < hi)].win))
    return P


def season(path=None):
    """every night of this season, the fit seeing only the games before that night"""
    T = table(games())
    R = ready(T)
    y = T.season.max()
    R = R.assign(day=(pd.to_datetime(R.tip, utc=True) - pd.Timedelta(hours=10)).dt.strftime("%Y-%m-%d"))
    out = []
    days = sorted(R[R.season == y].day.unique())
    for i, d in enumerate(days):
        out.append(score(fit(R[R.day < d]), R[R.day == d]))
        print("night %d of %d %s" % (i + 1, len(days), d), flush=True)
    P = pd.concat(out)
    P["call"] = [call(q) if q >= 0.5 else "pass" for q in P.q]
    if path:
        P.to_csv(path, index=False)
    S = P[(P.q > 0.5) | ((P.q == 0.5) & (P.home == 1))]
    for nm, lo, hi in (("TAKE", TAKE, 1.01), ("LEAN 70 to 84", LEAN, TAKE), ("LEAN under 70", 0.5, LEAN), ("LEAN, all", 0.5, TAKE)):
        print("  %s %s" % (nm, wl(S[(S.q >= lo) & (S.q < hi)].win)))
    return P


def main():
    if "--blind" in sys.argv:
        return blind()
    if "--season" in sys.argv:
        return season(sys.argv[sys.argv.index("--season") + 1] if len(sys.argv) > sys.argv.index("--season") + 1 else None)
    G = games()
    if not len(G):
        return
    nx = coming(set(G.gid), int(G.season.max()))
    if not len(nx):
        json.dump({"made": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "games": {}}, open(os.path.join(D, "data", "nba_ml_reads.json"), "w"), indent=0)
        print("nba_ml_read: no game to tip")
        return
    T = table(pd.concat([G, nx], ignore_index=True))
    R = ready(T)
    te = R[R.win.isna() & R.gid.isin(set(nx.gid))]
    games_out = {}
    if len(te):
        P = score(fit(R[R.win.notna()]), te)
        for gid, g in P.groupby("gid"):
            if len(g) != 2:
                continue
            b = g.sort_values(["q", "home"]).iloc[-1]
            games_out[gid] = {"side": "home" if b.home else "away", "club": b.team, "p": round(100 * float(b.q), 1), "call": call(float(b.q)),
                              "why": why(g[g.home == 0].iloc[0], g[g.home == 1].iloc[0])}
    json.dump({"made": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "games": games_out}, open(os.path.join(D, "data", "nba_ml_reads.json"), "w"), indent=0, sort_keys=True)
    print("nba_ml_read: %d games worded: %s" % (len(games_out), ", ".join("%s %s %s" % (v["club"], v["p"], v["call"]) for v in games_out.values())))


if __name__ == "__main__":
    main()
