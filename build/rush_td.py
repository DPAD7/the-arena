"""The quarterback's 1+ rushing touchdown read, NFL and college (Jose, Dec 16,
   2026: the one football market still on NO READ).

   What it reads, for every starting passer, from what was known before the
   game (his own last 16 starts, his club's and the defense's last 16):

     the passer  how often he scores a rushing TD (games with one, shrunk to
                 the league's rate on a short record), his carries, his
                 carries from inside the 5 and his share of the club's, his
                 rushing TDs a game; NFL also splits designed runs from
                 scrambles (nflverse play-by-play)
     his club    red-zone trips, carries from inside the 5, rushing TDs a game
     the defense how often it lets the passer score on the ground, rushing
                 TDs and red-zone trips it allows a game
     the game    the club's implied points (total and spread), home, a dome,
                 the wind (NFL; nflverse's games.csv)

   A logistic regression, one per league, run with numpy on the runner. The
   history: NFL 2016 on from nflverse (data/rtd_hist/nfl_qb.parquet, the
   finished seasons built once with --hist, this season rebuilt from
   nflverse when six hours old), college 2016 on from ESPN's box scores and
   drives, FBS against FBS only (data/cfb_hist/rtd.parquet, kept by
   cfb_reads.py with its other tables).

   The test is blind and walk-forward: every season from 2018 is read by a
   fit on the seasons before it only. The cut-offs (the penalty, the edge
   that says LEAN) are chosen on 2021-2023; 2024 to now is the test, read
   once. Held against the naive read (his season's rushing-TD rate) and
   against the closing price (build/rush_td_market.py: BettingPros' archive
   of the books' QB anytime TD prices, NFL 2020 on; college has no archive,
   so it is held against the board's own kept prices of 2026). TAKE is
   allowed in a league only where the read beat the close on log loss AND
   its bets at the edge made money on 100+ bets in the test and in 2021-23;
   otherwise its best word is LEAN, and the ticket says why.

   data/models/rush_td.json keeps the fits and the test; data/rush_td_reads.json
   the read of every passer on the board's games still to start.

       python3 build/rush_td.py --hist     rebuild the finished NFL seasons (needs pbp)
       python3 build/rush_td.py --train    backtest, choose, fit, write the model
       python3 build/rush_td.py [--dry]    read the board's next games
"""
import datetime as dt
import io
import json
import math
import os
import re
import sys
import time

import numpy as np
import pandas as pd

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
RH = os.path.join(D, "data", "rtd_hist")
NFL_HIST = os.path.join(RH, "nfl_qb.parquet")
NFL_CUR = os.path.join(RH, "nfl_cur.parquet")
NFL_PRICES = os.path.join(RH, "nfl_prices.parquet")
CFB_HIST = os.path.join(D, "data", "cfb_hist", "rtd.parquet")
MODEL = os.path.join(D, "data", "models", "rush_td.json")
READS = os.path.join(D, "data", "rush_td_reads.json")
NFV = "https://github.com/nflverse/nflverse-data/releases/download/"
GAMES = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
NOW = dt.datetime.now(dt.timezone.utc)
DRY = "--dry" in sys.argv

N_LAST = 16                 # starts, club games, defense games looked back on
SHRINK = 4                  # games of the league's rate mixed into a short record
FIRST_TEST = 2018           # the first season read blind (two seasons of history behind it)
VAL = (2021, 2022, 2023)    # where the cut-offs are chosen
TEST_FROM = 2024            # read once
PENALTY = (10.0, 30.0, 100.0, 300.0, 1000.0, 3000.0)        # L2 on the standardized weights, chosen on VAL
EDGES = (0.02, 0.04, 0.06, 0.08, 0.10)  # the read this far over the price's own %
MIN_TAKE_N = 100            # bets an edge needs, in the test and in VAL, before TAKE
LL_MARGIN = 0.002           # how much lower the read's log loss must be than the close's

PBP_COLS = ["season", "week", "season_type", "game_id", "game_date", "posteam", "defteam", "play_type", "qb_scramble",
            "rusher_player_id", "passer_id", "qb_dropback", "td_player_id", "rush_touchdown", "yardline_100", "fixed_drive",
            "drive_inside20", "rushing_yards"]

F_COMMON = ["l_rate", "car", "gl", "gl_share", "rtd_pg", "c_rz", "c_gl", "c_rtd", "d_qrate", "d_rtd", "d_rz",
            "implied", "has_line", "home", "logn"]
F_NFL = F_COMMON + ["des", "scr", "dome", "wind"]
F_CFB = F_COMMON
FEATS = {"nfl": F_NFL, "cfb": F_CFB}

try:
    from curl_cffi import requests as _rq
    S = _rq.Session(impersonate="chrome")
except Exception:
    import requests as _rq
    S = _rq.Session()


def get(url):
    for i in range(3):
        try:
            r = S.get(url, timeout=120)
            if r.status_code == 200:
                return r
        except Exception:
            pass
        time.sleep(2 * (i + 1))
    raise RuntimeError("no answer from " + url.split("?")[0])


def implied(o):
    try:
        n = int(float(str(o).replace("−", "-").replace("+", "")))
    except (TypeError, ValueError):
        return None
    if n == 0:
        return None
    return -n / (-n + 100.0) if n < 0 else 100.0 / (n + 100)


def payout(o):
    """profit on one unit at American odds o"""
    o = float(o)
    return o / 100.0 if o > 0 else 100.0 / -o


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


# ---------------------------------------------------------------- NFL history

def pbp(year):
    local = os.path.join(os.environ.get("NFLV_DIR", "/nonexistent"), "pbp_%d.parquet" % year)
    if os.path.exists(local):
        return pd.read_parquet(local, columns=PBP_COLS)
    return pd.read_parquet(io.BytesIO(get(NFV + "pbp/play_by_play_%d.parquet" % year).content), columns=PBP_COLS)


def games_csv():
    local = os.path.join(os.environ.get("NFLV_DIR", "/nonexistent"), "games.csv")
    if os.path.exists(local):
        return pd.read_csv(local, low_memory=False)
    return pd.read_csv(io.BytesIO(get(GAMES).content), low_memory=False)


def nfl_rows(P, G):
    """one row per club per game: its main passer (most dropbacks) and what he and the club did"""
    P = P[P.posteam.notna()].copy()
    db = P[(P.qb_dropback == 1) & P.passer_id.notna()].groupby(["game_id", "posteam", "passer_id"]).size().reset_index(name="n")
    qb = db.sort_values("n").groupby(["game_id", "posteam"]).tail(1)[["game_id", "posteam", "passer_id"]].rename(columns={"passer_id": "qb"})
    qb = qb.drop_duplicates(["game_id", "posteam"])
    # the passer who started (nflverse's games.csv), not the one who threw most:
    # a starter hurt in the first quarter is a lost bet and stays in the test
    st = pd.concat([G[["game_id", "home_team", "home_qb_id"]].rename(columns={"home_team": "posteam", "home_qb_id": "sq"}),
                    G[["game_id", "away_team", "away_qb_id"]].rename(columns={"away_team": "posteam", "away_qb_id": "sq"})])
    qb = qb.merge(st, on=["game_id", "posteam"], how="left")
    qb["qb"] = qb.sq.where(qb.sq.notna(), qb.qb)
    qb = qb.drop(columns=["sq"])
    P = P.merge(qb, on=["game_id", "posteam"], how="left").reset_index(drop=True)
    run = P.play_type == "run"
    mine = run & (P.rusher_player_id == P.qb)
    gl = P.yardline_100 <= 5
    P["q_car"] = mine.astype(int)
    P["q_des"] = (mine & (P.qb_scramble != 1)).astype(int)
    P["q_scr"] = (mine & (P.qb_scramble == 1)).astype(int)
    P["q_gl"] = (mine & gl).astype(int)
    P["q_yds"] = np.where(mine, P.rushing_yards.fillna(0), 0)
    P["q_rtd"] = ((P.rush_touchdown == 1) & (P.td_player_id == P.qb)).astype(int)
    P["q_any"] = (P.td_player_id == P.qb).astype(int)
    P["t_car"] = run.astype(int)
    P["t_gl"] = (run & gl).astype(int)
    P["t_rtd"] = ((P.rush_touchdown == 1) & (P.td_player_id.notna())).astype(int)
    A = P.groupby(["game_id", "posteam"]).agg(
        season=("season", "first"), week=("week", "first"), stype=("season_type", "first"), date=("game_date", "first"),
        opp=("defteam", "first"), qb=("qb", "first"),
        q_car=("q_car", "sum"), q_des=("q_des", "sum"), q_scr=("q_scr", "sum"), q_gl=("q_gl", "sum"), q_yds=("q_yds", "sum"),
        q_rtd=("q_rtd", "sum"), q_any=("q_any", "sum"), t_car=("t_car", "sum"), t_gl=("t_gl", "sum"), t_rtd=("t_rtd", "sum")).reset_index()
    dr = P[P.fixed_drive.notna()].groupby(["game_id", "posteam", "fixed_drive"]).drive_inside20.max().reset_index()
    dr = dr.groupby(["game_id", "posteam"]).agg(rz=("drive_inside20", "sum"), drives=("fixed_drive", "size")).reset_index()
    A = A.merge(dr, on=["game_id", "posteam"], how="left").rename(columns={"posteam": "team", "game_id": "gid"})
    g = G.set_index("game_id")
    out = []
    for r in A.itertuples():
        if r.gid not in g.index or r.qb != r.qb:
            continue
        x = g.loc[r.gid]
        home = r.team == x.home_team
        sp, tot = x.spread_line, x.total_line
        fav = (sp if home else -sp) if sp == sp else np.nan
        pts = x.home_score if home else x.away_score
        opp_pts = x.away_score if home else x.home_score
        neutral = str(x.location) == "Neutral"
        out.append(dict(r._asdict(), home=0.5 if neutral else float(home), fav=fav, total=tot, pts=pts, opp_pts=opp_pts,
                        dome=float(str(x.roof) in ("dome", "closed")), wind=(0.0 if str(x.roof) in ("dome", "closed") else (x.wind if x.wind == x.wind else np.nan)),
                        espn=str(int(x.espn)) if x.espn == x.espn else ""))
    R = pd.DataFrame(out).drop(columns=["Index"])
    R["date"] = pd.to_datetime(R.date, utc=True)
    R["lg"] = "nfl"
    return R


def build_hist():
    G = games_csv()
    cur = int(G[G.home_score.notna()].season.max())
    rows = [nfl_rows(pbp(y), G) for y in range(2016, cur)]
    R = pd.concat(rows, ignore_index=True)
    os.makedirs(RH, exist_ok=True)
    R.to_parquet(NFL_HIST, compression="zstd", index=False)
    print("rush_td: NFL history %d rows (%s)" % (len(R), R.groupby("season").size().to_dict()))


def nfl_current(G, force=False):
    """this season's rows, rebuilt from nflverse when a game has finished that
       they do not hold, at most once in six hours (a stamp in the repo, not the
       file's clock: a checkout sets every file's clock to now)"""
    season = int(G[G.home_score.notna()].season.max())
    stamp = NFL_CUR.replace(".parquet", ".json")
    try:
        C = pd.read_parquet(NFL_CUR)
        at = dt.datetime.fromisoformat(json.load(open(stamp))["at"])
        last = pd.to_datetime(G[(G.season == season) & G.home_score.notna()].gameday).max().tz_localize("UTC")
        held = pd.to_datetime(C.date, utc=True).max()
        fresh = int(C.season.max()) == season and (held >= last or NOW - at < dt.timedelta(hours=6))
    except Exception:
        C, fresh = None, False
    if fresh and not force:
        return C
    C = nfl_rows(pbp(season), G)
    if not DRY:
        os.makedirs(RH, exist_ok=True)
        C.to_parquet(NFL_CUR, compression="zstd", index=False)
        json.dump({"at": NOW.isoformat(), "games": int(C.gid.nunique())}, open(stamp, "w"))
    return C


def nfl_all(G, force=False):
    H = pd.read_parquet(NFL_HIST)
    C = nfl_current(G, force)
    R = pd.concat([H[~H.season.isin(set(C.season))], C], ignore_index=True)
    R["date"] = pd.to_datetime(R.date, utc=True)
    return R


# ------------------------------------------------------------- college history

def cfb_all():
    R = pd.read_parquet(CFB_HIST)
    R = R.rename(columns={"eid": "gid"})
    R["home"] = np.where(R.ha == "N", 0.5, (R.ha == "H").astype(float))
    R["fav"] = -R.spread           # ESPN's spread: negative is favored
    R["q_any"] = R.q_rtd
    for c in ("q_des", "q_scr", "dome", "wind"):
        R[c] = np.nan
    R["lg"] = "cfb"
    R["gid"] = R.gid.astype(str)
    R["qb"] = R.qb.astype(str)
    R["team"] = R.team.astype(str)
    R["opp"] = R.opp.astype(str)
    R["date"] = pd.to_datetime(R.date, utc=True)
    return R




# ---------------------------------------------------------------- the features

def _roll(df, key, cols, n=N_LAST):
    """sum of each column over the key's last n finished rows before this one"""
    g = df.groupby(key, sort=False)
    out = {}
    for c in cols:
        out[c] = g[c].transform(lambda s: s.shift().rolling(n, min_periods=1).sum())
    out["_n"] = g["hit"].transform(lambda s: s.shift().notna().astype(float).rolling(n, min_periods=1).sum())
    return pd.DataFrame(out).fillna(0)


def features(R, base=None):
    """every row's pre-game features; rows still to play carry NaN outcomes"""
    R = R.sort_values(["date", "gid", "team"]).reset_index(drop=True)
    R["hit"] = (R.q_rtd >= 1).astype(float).where(R.q_rtd.notna())
    done = R[R.hit.notna()]
    b = base or {}
    b.setdefault("hit", float(done.hit.mean()))
    for c in ("q_car", "q_gl", "q_rtd", "q_des", "q_scr", "rz", "t_gl", "t_rtd", "pts"):
        b.setdefault(c, float(done[c].mean()) if done[c].notna().any() else 0.0)
    # the passer, his last 16 starts
    Q = _roll(R, "qb", ["hit", "q_car", "q_gl", "q_rtd", "q_des", "q_scr", "t_gl"])
    n = Q._n
    R["qn"] = n
    R["qhits"] = Q.hit
    R["l_rate"] = logit((Q.hit + SHRINK * b["hit"]) / (n + SHRINK))
    R["car"] = (Q.q_car + SHRINK * b["q_car"]) / (n + SHRINK)
    R["gl"] = (Q.q_gl + SHRINK * b["q_gl"]) / (n + SHRINK)
    R["gl_share"] = (Q.q_gl + 1) / (Q.t_gl + 6)
    R["rtd_pg"] = (Q.q_rtd + SHRINK * b["q_rtd"]) / (n + SHRINK)
    R["des"] = (Q.q_des + SHRINK * b["q_des"]) / (n + SHRINK)
    R["scr"] = (Q.q_scr + SHRINK * b["q_scr"]) / (n + SHRINK)
    R["logn"] = np.log1p(n)
    R["car_raw"] = Q.q_car / n.clip(lower=1)
    R["gl_raw"] = Q.q_gl / n.clip(lower=1)
    R["gl_share_raw"] = Q.q_gl / Q.t_gl.clip(lower=1)
    # his club, its last 16 games
    T = _roll(R, "team", ["rz", "t_gl", "t_rtd", "pts"])
    tn = T._n + 2
    R["c_rz"] = (T.rz + 2 * b["rz"]) / tn
    R["c_gl"] = (T.t_gl + 2 * b["t_gl"]) / tn
    R["c_rtd"] = (T.t_rtd + 2 * b["t_rtd"]) / tn
    R["c_pts"] = (T.pts + 2 * b["pts"]) / tn
    # the defense: what the clubs that played it did, its last 16 games
    Dd = _roll(R, "opp", ["hit", "t_rtd", "rz"])
    dn = Dd._n + 4
    R["d_qrate"] = (Dd.hit + 4 * b["hit"]) / dn
    R["d_rtd"] = (Dd.t_rtd + 4 * b["t_rtd"]) / dn
    R["d_rz"] = (Dd.rz + 4 * b["rz"]) / dn
    R["d_qhits"], R["dn"] = Dd.hit, Dd._n
    R["d_rtd_raw"] = np.where(Dd._n > 0, Dd.t_rtd / Dd._n.clip(lower=1), b["t_rtd"])
    # the game
    has = R.total.notna() & R.fav.notna()
    R["has_line"] = has.astype(float)
    R["implied"] = np.where(has, (R.total + R.fav) / 2.0, R.c_pts)
    R["dome"] = R.dome.fillna(0.0)
    R["wind"] = R.wind.fillna(R.wind.mean() if R.wind.notna().any() else 0.0).fillna(0.0)
    # the naive read: his rate this season (two games of the league's rate behind it)
    g = R.groupby(["qb", "season"], sort=False)
    sh = g.hit.transform(lambda s: s.shift().fillna(0).cumsum())
    sn = g.hit.transform(lambda s: s.shift().notna().astype(float).cumsum())
    R["naive"] = (sh + 2 * b["hit"]) / (sn + 2)
    return R, b


# ---------------------------------------------------------------- the fit (numpy)

def fit(X, y, lam):
    """L2 logistic regression by Newton steps on standardized columns"""
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1
    Z = np.c_[np.ones(len(X)), (X - mu) / sd]
    w = np.zeros(Z.shape[1])
    L = np.eye(Z.shape[1]) * lam
    L[0, 0] = 0
    for _ in range(50):
        p = 1 / (1 + np.exp(-Z @ w))
        gr = Z.T @ (p - y) + L @ w
        H = (Z * (p * (1 - p))[:, None]).T @ Z + L
        step = np.linalg.solve(H, gr)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    return {"mu": mu.tolist(), "sd": sd.tolist(), "w": w.tolist()}


def predict(m, X):
    Z = np.c_[np.ones(len(X)), (X - np.array(m["mu"])) / np.array(m["sd"])]
    return 1 / (1 + np.exp(-Z @ np.array(m["w"])))


def ll(y, p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def brier(y, p):
    return float(np.mean((p - y) ** 2))


# ---------------------------------------------------------------- the prices

def nfl_prices(R):
    try:
        Pr = pd.read_parquet(NFL_PRICES)
    except Exception:
        return R.assign(cost=np.nan)
    Pr = Pr.rename(columns={"game_id": "gid", "gsis": "qb"})[["gid", "qb", "cost", "book"]]
    return R.merge(Pr, on=["gid", "qb"], how="left")


def board_prices():
    """college (and NFL) QB anytime TD prices the board itself kept this season:
       (gid, ESPN id) -> American odds, the card's own man on each side"""
    import pagefile
    page = pagefile.read()
    P = json.load(open(os.path.join(D, "site", "prices.json")))
    out = {}
    for name in ("SCHED", "CFB"):
        m = re.search(r"\b%s\s*=\s*(\[\[.*?\]\]);" % name, page, re.S)
        for g in json.loads(m.group(1)) if m else []:
            gid = str(g[1])
            kept = {}
            f = os.path.join(D, "site", "prices", "%s.json" % gid)
            if os.path.exists(f):
                try:
                    kept = json.load(open(f)).get("props") or {}
                except ValueError:
                    pass
            at = ((P.get("PROPS") or {}).get(gid) or {}).get("atd") or kept.get("atd") or []
            for i, qid in ((0, g[6]), (1, g[8])):
                s = at[i] if len(at) > i and at[i] else None
                o = s[0][0] if s and s[0] else None
                if o and qid:
                    out[(gid, str(qid))] = int(str(o).replace("−", "-").replace("+", ""))
    return out


# ---------------------------------------------------------------- the test

def bands(y, p, cost):
    out = []
    for lo, hi in ((0, .1), (.1, .2), (.2, .3), (.3, .4), (.4, .5), (.5, 1.01)):
        k = (p >= lo) & (p < hi)
        if not k.any():
            continue
        r = dict(band="%d-%d%%" % (100 * lo, min(100, 100 * hi)), n=int(k.sum()), won=int(y[k].sum()),
                 hit=round(100 * float(y[k].mean()), 1), read=round(100 * float(p[k].mean()), 1))
        c = cost[k]
        has = ~np.isnan(c)
        if has.any():
            u = np.where(y[k][has] == 1, [payout(o) for o in c[has]], -1.0)
            r.update(priced=int(has.sum()), book=round(100 * float(np.mean([implied(o) for o in c[has]])), 1),
                     units=round(float(u.sum()), 1), roi=round(100 * float(u.mean()), 1))
        out.append(r)
    return out


def bets(y, p, cost, edge, cap=None):
    has = ~np.isnan(cost)
    b = np.array([implied(o) if o == o else np.nan for o in cost])
    k = has & (p - b >= edge)
    if cap is not None:
        k &= (p - b) < cap
    if not k.any():
        return dict(edge=edge, n=0, won=0, units=0.0, roi=None)
    u = np.where(y[k] == 1, [payout(o) for o in cost[k]], -1.0)
    return dict(edge=edge, n=int(k.sum()), won=int(y[k].sum()), units=round(float(u.sum()), 1), roi=round(100 * float(u.mean()), 1))


def walk(R, lg, lam):
    """every season from FIRST_TEST read by a fit on the seasons before it"""
    F = FEATS[lg]
    R = R[R.hit.notna() & (R.season >= 2017)].copy()
    R["p"] = np.nan
    for s in sorted(R.season.unique()):
        if s < FIRST_TEST:
            continue
        tr, te = R[R.season < s], R.season == s
        m = fit(tr[F].values.astype(float), tr.hit.values, lam)
        R.loc[te, "p"] = predict(m, R.loc[te, F].values.astype(float))
    return R[R.p.notna()].copy()


def close_fair(W, lg):
    """the close with its vig out: a fit of the result on the price, on the
       seasons before (college: on itself -- in-sample, which favors the close)"""
    W = W.copy()
    W["book"] = [implied(o) if o == o else np.nan for o in W.cost]
    W["close"] = np.nan
    W["blend"] = np.nan
    pr = W[W.book.notna()]
    for s in sorted(pr.season.unique()):
        tr = pr[pr.season < s] if lg == "nfl" else pr
        if len(tr) < 200:
            continue
        te = W.book.notna() & (W.season == s)
        m = fit(logit(tr.book.values)[:, None], tr.hit.values, 0.01)
        W.loc[te, "close"] = predict(m, logit(W.loc[te, "book"].values)[:, None])
        if lg == "nfl":
            mb = fit(np.c_[logit(tr.p.values), logit(tr.book.values)], tr.hit.values, 0.01)
            W.loc[te, "blend"] = predict(mb, np.c_[logit(W.loc[te, "p"].values), logit(W.loc[te, "book"].values)])
    return W


def report(W, lg, val, test):
    out = {}
    for name, seas in (("val", val), ("test", test)):
        X = W[W.season.isin(seas)]
        y = X.hit.values
        r = {"seasons": [int(s) for s in seas], "n": int(len(X)), "rate": round(100 * float(y.mean()), 1),
             "model": {"logloss": round(ll(y, X.p.values), 4), "brier": round(brier(y, X.p.values), 4)},
             "naive": {"logloss": round(ll(y, X.naive.values), 4), "brier": round(brier(y, X.naive.values), 4)},
             "bands": bands(y, X.p.values, X.cost.values.astype(float))}
        P = X[X.close.notna()]
        if len(P):
            yp = P.hit.values
            yb = P.q_any.ge(1).astype(float).values if lg == "nfl" else yp
            r["priced"] = {"n": int(len(P)), "rate": round(100 * float(yp.mean()), 1),
                           "model": {"logloss": round(ll(yp, P.p.values), 4), "brier": round(brier(yp, P.p.values), 4)},
                           "close_raw": {"logloss": round(ll(yp, P.book.values), 4), "brier": round(brier(yp, P.book.values), 4)},
                           "close": {"logloss": round(ll(yp, P.close.values), 4), "brier": round(brier(yp, P.close.values), 4)},
                           "naive": {"logloss": round(ll(yp, P.naive.values), 4), "brier": round(brier(yp, P.naive.values), 4)}}
            if P.blend.notna().all():
                r["priced"]["blend"] = {"logloss": round(ll(yp, P.blend.values), 4), "brier": round(brier(yp, P.blend.values), 4)}
            # flat one-unit bets at the price where the read is this far over it
            # (graded as the book grades it: any touchdown he scores)
            r["bets"] = [bets(yb, P.p.values, P.cost.values.astype(float), e) for e in EDGES]
            gap = P.p.values - P.book.values
            r["by_gap"] = []
            for lo, hi in ((-1, -0.05), (-0.05, 0), (0, 0.02), (0.02, 0.04), (0.04, 0.06), (0.06, 0.10), (0.10, 1)):
                b_ = bets(yb, P.p.values, P.cost.values.astype(float), lo, cap=hi)
                r["by_gap"].append(dict(b_, gap="%+d to %+d" % (round(100 * lo), round(100 * hi))))
            r["by_season"] = {}
            for s_ in sorted(P.season.unique()):
                k = (P.season == s_).values
                r["by_season"][int(s_)] = dict(n=int(k.sum()), model=round(ll(yp[k], P.p.values[k]), 4), close=round(ll(yp[k], P.close.values[k]), 4),
                                               naive=round(ll(yp[k], P.naive.values[k]), 4),
                                               bets=bets(yb[k], P.p.values[k], P.cost.values[k].astype(float), 0.02))
        out[name] = r
    return out


def train():
    G = games_csv()
    out = {"at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "leagues": {}}
    for lg in ("nfl", "cfb"):
        R = nfl_all(G) if lg == "nfl" else cfb_all()
        R, base = features(R)
        last = int(R.season.max())
        test = list(range(TEST_FROM, last + 1))
        # the penalty, chosen on 2021-23 by log loss
        best = None
        for lam in PENALTY:
            W = walk(R, lg, lam)
            v = W[W.season.isin(VAL)]
            s = ll(v.hit.values, v.p.values)
            print("%s lam %.1f: val log loss %.4f" % (lg, lam, s))
            if best is None or s < best[0]:
                best = (s, lam, W)
        lam, W = best[1], best[2]
        if lg == "nfl":
            W = nfl_prices(W)
        else:
            bp = board_prices()
            W["cost"] = [bp.get((g, q), np.nan) for g, q in zip(W.gid, W.qb)]
        W = close_fair(W, lg)
        rep = report(W, lg, list(VAL), test)
        # the calls: TAKE only where the read beat the close and its bets paid
        # in both windows on 100+ bets; the LEAN edge is the one 2021-23 liked
        # college has no archive of prices before 2026, so nothing to choose
        # its edge on: it takes the edge the NFL's 2021-23 chose
        calls = {"lean_edge": (out["leagues"].get("nfl") or {}).get("calls", {}).get("lean_edge", 0.04), "take": None,
                 "beat_close": False, "edge_from": "nfl 2021-23" if lg == "cfb" else "2021-23"}
        t, v = rep["test"].get("priced"), rep["val"].get("priced")
        if t:
            calls["beat_close"] = t["model"]["logloss"] < t["close"]["logloss"] - LL_MARGIN
        vb = {b["edge"]: b for b in rep["val"].get("bets", [])}
        tb = {b["edge"]: b for b in rep["test"].get("bets", [])}
        good = [e for e in EDGES if (vb.get(e) or {}).get("n", 0) >= 50 and (vb[e]["roi"] or -1) > 0]
        if good:
            calls["lean_edge"] = min(good)
        for e in EDGES:
            if (calls["beat_close"] and (vb.get(e) or {}).get("n", 0) >= MIN_TAKE_N and (tb.get(e) or {}).get("n", 0) >= MIN_TAKE_N
                    and vb[e]["units"] > 0 and tb[e]["units"] > 0):
                calls["take"] = {"edge": e, "test": tb[e], "val": vb[e]}
                break
        # the final fit, every finished season
        tr = R[R.hit.notna() & (R.season >= 2017)]
        m = fit(tr[FEATS[lg]].values.astype(float), tr.hit.values, lam)
        out["leagues"][lg] = {"feats": FEATS[lg], "fit": m, "lam": lam, "base": base, "test": rep, "calls": calls,
                              "rows": int(len(tr)), "seasons": [int(tr.season.min()), int(tr.season.max())]}
        W.to_parquet(os.path.join(RH, "walk_%s.parquet" % lg), compression="zstd", index=False)
        print(json.dumps({lg: {"lam": lam, "calls": calls, "test": rep["test"].get("priced"), "val": rep["val"].get("priced")}}, indent=1))
    os.makedirs(os.path.dirname(MODEL), exist_ok=True)
    json.dump(out, open(MODEL, "w"), indent=1)


# ---------------------------------------------------------------- the reads

def why(r, lg, team, opp):
    """what the read stands on: his carries, the goal line, the points, the defense
       (never a "2 of 4": a hit rate is not a reason)"""
    w = []
    if r.qn:
        w.append("%.1f carries a game, %.1f from inside the 5 (%.0f%% of his club's there), last %d starts" %
                 (r.car_raw, r.gl_raw, 100 * r.gl_share_raw, r.qn))
    else:
        w.append("No starts on record: read at the league's rate")
    if r.has_line:
        w.append("%s implied %.1f points" % (team, r.implied))
    w.append("%s allow %.2f rushing TDs a game" % (opp, r.d_rtd_raw))
    return w


def score(M, lg, R, U):
    """read the rows still to play (U) on top of the history (R)"""
    m = M["leagues"][lg]
    X, _ = features(pd.concat([R, U], ignore_index=True), dict(m["base"]))
    X = X[X.hit.isna() & X.gid.isin(set(U.gid))].copy()
    X["p"] = predict(m["fit"], X[m["feats"]].values.astype(float))
    return X


def nfl_upcoming(G, page):
    """the board's NFL games still to start, its card passers, nflverse ids"""
    sched = json.loads(re.search(r"\bSCHED\s*=\s*(\[\[.*?\]\]);", page, re.S).group(1))
    try:
        e2g = json.load(open(os.path.join(D, "data", "nfl_reads_cache.json"))).get("e2g") or {}
    except Exception:
        e2g = {}
    B2G = {"LAR": "LA", "WSH": "WAS"}
    G = G.copy()
    G["espn_s"] = G.espn.apply(lambda x: str(int(x)) if x == x else "")
    gi = G.set_index("espn_s")
    rows, meta = [], {}
    for g in sched:
        gid, kick = str(g[1]), g[2]
        if not kick or g[3] == "TBD":
            continue
        k = pd.Timestamp(kick)
        if not (pd.Timestamp(NOW) < k <= pd.Timestamp(NOW) + pd.Timedelta(days=9)):
            continue
        x = gi.loc[gid] if gid in gi.index else None
        if x is None:
            ga, gh = B2G.get(g[3], g[3]), B2G.get(g[4], g[4])
            c = G[(G.away_team == ga) & (G.home_team == gh) & G.home_score.isna()]
            x = c.iloc[0] if len(c) else None
        if x is None:
            continue
        for w, qid, qn in (("away", g[6], g[5]), ("home", g[8], g[7])):
            home = w == "home"
            team, opp = (x.home_team, x.away_team) if home else (x.away_team, x.home_team)
            sp, tot = x.spread_line, x.total_line
            rows.append(dict(gid=gid, date=k, season=int(x.season), week=int(x.week), team=team, opp=opp,
                             qb=e2g.get(str(qid)) or ("espn:%s" % qid), home=0.5 if str(x.location) == "Neutral" else float(home),
                             fav=(sp if home else -sp) if sp == sp else np.nan, total=tot,
                             dome=float(str(x.roof) in ("dome", "closed")), wind=np.nan, lg="nfl"))
            meta[(gid, rows[-1]["qb"])] = (str(qid), qn, w, kick, g[3] if w == "away" else g[4], g[4] if w == "away" else g[3])
    return pd.DataFrame(rows), meta


def cfb_upcoming(page):
    import cfb_reads as C
    season = C.season_of(pd.Timestamp.now(tz="UTC"))
    H = {"fbs": {int(k): set(v) for k, v in json.load(open(os.path.join(D, "data", "cfb_hist", "fbs.json"))).items()}}
    ev = C.scoreboards(season)
    now = pd.Timestamp.now(tz="UTC")
    U, games = C.slate(ev, H["fbs"], now, now + pd.Timedelta(days=9))
    board = C.board_qbs()
    if U.empty:
        return pd.DataFrame(), {}
    R = cfb_all()
    last = R.sort_values("date").groupby("team").tail(1).set_index("team")
    rows, meta = [], {}
    for r in U.itertuples():
        w = "home" if r.is_home else "away"
        b = board.get((str(r.eid), w))
        qid = str(b[0]) if b and b[0] else (str(last.qb.get(str(r.team))) if str(r.team) in last.index else "")
        qn = b[1] if b and b[0] else (last.qb_name.get(str(r.team)) if str(r.team) in last.index else "")
        if not qid:
            continue
        rows.append(dict(gid=str(r.eid), date=r.date, season=int(r.season), week=int(r.week), team=str(r.team), opp=str(r.opp),
                         qb=qid, home=0.5 if r.ha == "N" else float(r.ha == "H"),
                         fav=(-r.spread) if r.spread == r.spread else np.nan, total=r.total, lg="cfb",
                         dome=np.nan, wind=np.nan))
        meta[(str(r.eid), qid)] = (qid, qn, w, str(r.date), r.team_abbr, r.opp_abbr)
    return pd.DataFrame(rows), meta


def main():
    if "--hist" in sys.argv:
        build_hist()
        return
    if "--train" in sys.argv:
        train()
        return
    import pagefile
    M = json.load(open(MODEL))
    page = pagefile.read()
    try:
        old = json.load(open(READS)).get("games") or {}
    except Exception:
        old = {}
    games = {}
    for lg in ("nfl", "cfb"):
        try:
            if lg == "nfl":
                G = games_csv()
                U, meta = nfl_upcoming(G, page)
                R = nfl_all(G) if len(U) else None
            else:
                U, meta = cfb_upcoming(page)
                R = cfb_all() if len(U) else None
        except Exception as e:
            print("rush_td: %s not read (%s)" % (lg, e))
            continue
        if U is None or U.empty:
            continue
        X = score(M, lg, R, U)
        for r in X.itertuples():
            qid, qn, w, kick, team, opp = meta[(r.gid, r.qb)]
            e = games.setdefault(r.gid, {"lg": lg, "kick": str(kick), "men": {}})
            e["men"][qid] = {"name": qn, "side": w, "p": round(float(r.p), 4), "starts": int(r.qn),
                             "why": why(r, lg, team, opp)}
    # a game already started keeps the read it had, two days
    for gid, e in old.items():
        try:
            k = pd.Timestamp(e["kick"])
        except Exception:
            continue
        if gid not in games and k <= pd.Timestamp(NOW) < k + pd.Timedelta(days=2):
            games[gid] = e
    for gid, e in sorted(games.items(), key=lambda kv: kv[1]["kick"]):
        print("%s %s %s" % (e["lg"], gid, ", ".join("%s %.0f%%" % (m["name"], 100 * m["p"]) for m in e["men"].values())))
    print("rush_td: %d games read" % len(games))
    if not DRY:
        json.dump({"at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "games": games}, open(READS, "w"), indent=1)


if __name__ == "__main__":
    main()
