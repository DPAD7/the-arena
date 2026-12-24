"""A model of made threes alone: each man's chance of 2+ and of 3+ tonight
(Jose, Dec 24, 2026: "a model just around 3s, 2 and 3 3pm" -- the NBA's
1+ and 2+ passing touchdowns).

The general prop model reads every market off one table and takes
DraftKings' own line as a column. This one is built around the shot: how
many threes he takes, in how many minutes, how well he makes them, when in
the game he takes them, who is missing beside him and across from him, what
the other club allows from three and to his position, how fast the two play,
and how lopsided the night is expected to be. No price of his is an input,
and nothing is graded against a price: only "did he make 2", "did he make 3".

One row a man a game, every number from the games before that night:

  volume    threes tried a game this season, his last 10, 5 and 3, his last
            game, last season; tried a minute; how steady the count is
  minutes   season, last 10, 5, 3, the last game, last season; how often he
            started lately; rest and a back-to-back; home
  making    his three-point rate over everything the record holds, drawn
            toward the league's by 100 tries; this season's and his last
            10's drawn the same way
  the count his usual tries x his rate, and the plain chance of 2 and of 3
            that count gives; how often he has made 2 and 3 this season, in
            his last 10, and last season
  timing    the part of his tries that comes in the fourth and in the first
            half, and his fourth-quarter minutes in close games against
            lopsided ones (build/nba_quarters.py's record, data/nba_q/)
  who is out   the minutes, starters and threes missing from his club, by
            position and by type, and from the other club (build/nba_calls.py
            who_out and play_types, the same columns the general model reads)
  the other club   threes it allows a game, tried and made, the rate, and
            the tries it allows to his position; its pace
  his club  its threes a game and its pace
  the night the chance his club wins, off the game's moneyline (ESPN's
            DraftKings line for a played game, the card's for tonight), and
            how far that is from even

Two fits a rung, averaged (a boosted one and a logistic one, as the
moneyline's are), then set straight on the latest fifth of the nights it
was fitted on. Fitted on 2023-24 through last night.

The words are the board's own: TAKE at TAKE or more in 100, LEAN at LEAN or
more, PASS under that.

How the board reads it (build/ticket.py, while status.json says "on"): on a
man's 2+ and 3+ the board's own word stands, and where this model's word is
the stronger one the rung takes it, with this model's number. It never turns
a board TAKE or LEAN into a PASS.

Why it adds and does not replace. Walked blind through this season (53
nights to Dec 23, 2026) its TAKEs won 83 in 100 on 2+ and 82 on 3+, its LEANs
68 and 67. The board's word since Dec 22, 2026 is the nightly loop's
(build/nba_loop.py), which has made no TAKE on a made-threes rung all season
and few LEANs; rebuilt from its kept cuts, the LEANs this model read under 60
still won 15 of 20, so they stand. Cut at the same lines this model's number
and the general model's are as sharp as each other (the general one reads
DraftKings' line; this one reads no price).

  data/nba_threes.json           tonight: {gid: {pid: {"2": pct, "3": pct}}}
  data/nba_threes/status.json    the blind walk's record and whether the
                                 board reads this model for 2+ and 3+ ("on")

    python3 build/nba_threes.py           fit on everything, read tonight
    python3 build/nba_threes.py --walk    the blind test: this season one
                 night at a time, each night read by a fit that saw only the
                 nights before it; 2+ and 3+ apart, by word and by price
                 group; beside the general model's calls where kept
"""
import datetime as dt
import gzip
import json
import math
import os
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nba_calls as NC  # noqa: E402
import nba_quarters as NQ  # noqa: E402

warnings.filterwarnings("ignore")
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(D, "data", "nba_threes.json")
STATUS = os.path.join(D, "data", "nba_threes", "status.json")
YEARS = (2024, 2025, 2026, 2027)
TAKE, LEAN = 75.0, 60.0
LG_PCT = 0.36
WHO = ['out_pts', 'out_min', 'o_tpm', 'o_st', 'o_min_G', 'o_min_F', 'o_min_C', 'o_min_same', 'o_max_pts', 'n_pts', 'n_min',
       'x_out_pts', 'x_out_min', 'x_o_st', 'x_o_min_G', 'x_o_min_F', 'x_o_min_C', 'to_shoot', 'to_hand', 'to_big', 'to_use',
       'own_st', 'b_n', 'b_miss', 'min_l1r']
F = ['home', 'rest', 'b2b', 'gp', 'st_l5', 'min_l5', 'min_l10', 'min_szn', 'min_prev', 'min_l3', 'min_last',
     'tpa_szn', 'tpa_l10', 'tpa_l5', 'tpa_l3', 'tpa_last', 'tpa_sd', 'tpa_prev', 'tpm_szn', 'tpm_l10', 'tpm_l5', 'tpm_prev', 'tpm_sd',
     'rate_szn', 'rate_l10', 'pct_all', 'pct_szn', 'pct_l10', 'xa', 'xm', 'p2x', 'p3x',
     'h2_szn', 'h3_szn', 'h2_l10', 'h3_l10', 'h2_prev', 'h3_prev', 'ty_3r', 'ty_use', 'fga_szn',
     't_tpa', 't_fga', 'd_tpa', 'd_tpm', 'd_pct', 'd_fga', 'd_tpa_pos', 'o_fga',
     'q4_share', 'h1_share', 'q4min_close', 'q4min_wide', 'q4min_drop', 'pwin', 'lop'] + WHO


def imp(o):
    try:
        o = float(str(o).replace("\u2212", "-").replace("+", ""))
    except (TypeError, ValueError):
        return None
    return -o / (-o + 100) if o < 0 else 100 / (o + 100)


def pwin_pair(a, h):
    """the chance each side wins off the two moneylines, the hold taken out"""
    pa, ph = imp(a), imp(h)
    if pa is None or ph is None or pa + ph <= 0:
        return None, None
    return pa / (pa + ph), ph / (pa + ph)


def pois_ge(lam, k):
    t, s = np.exp(-lam), 0.0
    for i in range(k):
        s = s + t
        t = t * lam / (i + 1)
    return 1 - s


def timing(Q, tonight_men):
    """each man's timing before each of his games (and as it stands now, for
       the men still to play): the part of his tries in the fourth and in
       the first half, and his fourth-quarter minutes by the lead after three"""
    out, now = {}, {}
    for y in sorted(Q):
        men = {}
        games = Q[y]
        for gid in sorted(games, key=lambda g: (games[g]["d"], g)):
            G = games[gid]
            band = NQ.lead_band(G["mg"][5])
            for pid, row in G["p"].items():
                m = men.setdefault(pid, {"a": [0.0] * 9, "c": [0, 0.0], "w": [0, 0.0], "g": 0})
                if m["g"] >= 5:
                    out[(gid, pid)] = line(m)
                sg = NQ.segs(row)
                for i in range(9):
                    m["a"][i] += sg[i][5]
                q4 = (sg[6][0] + sg[7][0]) / 60.0
                b = m["c"] if band == "close" else m["w"] if band == "wide" else None
                if b is not None:
                    b[0] += 1
                    b[1] += q4
                m["g"] += 1
        if y == NQ.CUR:
            now = {p: line(m) for p, m in men.items() if m["g"] >= 5}
    return out, now


def line(m):
    tot = sum(m["a"])
    c = m["c"][1] / m["c"][0] if m["c"][0] >= 2 else np.nan
    w = m["w"][1] / m["w"][0] if m["w"][0] >= 2 else np.nan
    return ((m["a"][6] + m["a"][7] + m["a"][8]) / tot if tot >= 10 else np.nan,
            sum(m["a"][:4]) / tot if tot >= 10 else np.nan, c, w, c - w)


def table(tonight=(), outs_now=(), status_now=None, ml_now=None):
    """the rows (see the top). tonight: [(gid, tip, date, away, home)];
       ml_now: {gid: (away price, home price)}"""
    pg, gs = NC.build_pg(list(tonight), set(outs_now), years=YEARS, status_now=status_now)
    Q = {y: NQ.load(y) for y in YEARS}
    # threes tried, from the plays (the older box scores did not keep them)
    tpa = {(g, p): sum(NQ.segs(r)[i][5] for i in range(9)) for y in Q for g, G in Q[y].items() for p, r in G["p"].items()}
    k = list(zip(pg.gid, pg.pid))
    pg['tpa'] = [tpa.get(x, v) for x, v in zip(k, pg.tpa)]
    pg.loc[pg.tpm.notna() & pg.tpa.isna(), 'tpa'] = pg.tpm
    pg['tpa'] = np.maximum(pg.tpa, pg.tpm)
    pos = NQ.positions(YEARS)
    pg['pos'] = [(pos.get(p) or 'F') for p in pg.pid]
    pg = pg.sort_values(['pid', 'tipts']).reset_index(drop=True)
    kk = pg._k
    for s in ('tpa', 'fga'):
        sh = pg.groupby(kk)[s].shift(1)
        g = sh.groupby(kk)
        pg[s + '_szn'] = g.expanding().mean().reset_index(level=0, drop=True)
        if s == 'tpa':
            pg['tpa_l10'] = g.rolling(10, 1).mean().reset_index(level=0, drop=True)
            pg['tpa_l5'] = g.rolling(5, 1).mean().reset_index(level=0, drop=True)
            pg['tpa_l3'] = g.rolling(3, 1).mean().reset_index(level=0, drop=True)
            pg['tpa_sd'] = g.expanding().std().reset_index(level=0, drop=True)
            pg['tpa_last'] = sh
    sh = pg.groupby(kk)['min'].shift(1)
    pg['min_last'] = sh
    pg['min_l3'] = sh.groupby(kk).rolling(3, 1).mean().reset_index(level=0, drop=True)
    for n in (2, 3):
        h = (pg.tpm >= n).astype(float).where(pg.tpm.notna())
        pg['hit%d' % n] = h
        sh = h.groupby(kk).shift(1)
        g = sh.groupby(kk)
        pg['h%d_szn' % n] = g.expanding().mean().reset_index(level=0, drop=True)
        pg['h%d_l10' % n] = g.rolling(10, 1).mean().reset_index(level=0, drop=True)
    ps = pg.groupby(['pid', 'season'])[['tpa', 'hit2', 'hit3']].mean().reset_index()
    ps['season'] += 1
    pg = pg.merge(ps.rename(columns={'tpa': 'tpa_prev', 'hit2': 'h2_prev', 'hit3': 'h3_prev'}), on=['pid', 'season'], how='left')
    pg = pg.sort_values(['pid', 'tipts']).reset_index(drop=True)
    # making: everything before tonight, drawn toward the league's by 100 tries
    ca = pg.groupby('pid').tpa.transform(lambda x: x.fillna(0).cumsum().shift(1).fillna(0))
    cm = pg.groupby('pid').tpm.transform(lambda x: x.fillna(0).cumsum().shift(1).fillna(0))
    pg['pct_all'] = (cm + LG_PCT * 100) / (ca + 100)
    kk = pg._k
    sa = pg.groupby(kk).tpa.transform(lambda x: x.fillna(0).cumsum().shift(1).fillna(0))
    sm = pg.groupby(kk).tpm.transform(lambda x: x.fillna(0).cumsum().shift(1).fillna(0))
    pg['pct_szn'] = (sm + pg.pct_all * 60) / (sa + 60)
    pg['pct_l10'] = (pg.tpm_l10 * 10 + pg.pct_all * 30) / (pg.tpa_l10 * 10 + 30)
    pg['rate_szn'] = pg.tpa_szn / pg.min_szn.clip(lower=4)
    pg['rate_l10'] = pg.tpa_l10 / pg.min_l10.clip(lower=4)
    pg['xa'] = (0.5 * pg.rate_szn + 0.5 * pg.rate_l10) * pg.min_l5
    pg['xm'] = pg.xa * (0.5 * pg.pct_all + 0.5 * pg.pct_szn)
    pg['p2x'] = pois_ge(pg.xm.fillna(0).values, 2)
    pg['p3x'] = pois_ge(pg.xm.fillna(0).values, 3)
    pg['b2b'] = (pg.rest < 1.5).astype(float).where(pg.rest.notna())
    # the clubs: what each takes and allows, before that night
    gs = gs.copy()
    gs['tipts'] = pd.to_datetime(gs.tip, utc=True)
    tg = pd.concat([gs.assign(team=gs.away, opp=gs.home), gs.assign(team=gs.home, opp=gs.away)])[['season', 'gid', 'tipts', 'team', 'opp']]
    sums = pg[pg.tpm.notna()].groupby(['gid', 'team'])[['tpa', 'tpm', 'fga']].sum().reset_index()
    tg = tg.merge(sums, on=['gid', 'team'], how='left').sort_values('tipts').reset_index(drop=True)

    def asof(by, col):
        key = tg[by] + tg.season.astype(str)
        sh = tg.groupby(key)[col].shift(1)
        return sh.groupby(key).expanding().mean().reset_index(level=0, drop=True)
    tg['t_tpa'], tg['t_fga'] = asof('team', 'tpa'), asof('team', 'fga')
    tg['a_tpa'], tg['a_tpm'], tg['a_fga'] = asof('opp', 'tpa'), asof('opp', 'tpm'), asof('opp', 'fga')
    pg = pg.merge(tg[['gid', 'team', 't_tpa', 't_fga']], on=['gid', 'team'], how='left')
    # what the other club has allowed: the lines of tg where it was the "opp", as they stand at this game
    al = tg[['gid', 'opp', 'a_tpa', 'a_tpm', 'a_fga']].rename(columns={'a_tpa': 'd_tpa', 'a_tpm': 'd_tpm', 'a_fga': 'd_fga'})
    pg = pg.merge(al, on=['gid', 'opp'], how='left')
    pg['d_pct'] = pg.d_tpm / pg.d_tpa
    own = tg[['gid', 'team', 't_fga']].rename(columns={'team': 'opp', 't_fga': 'o_fga'})
    pg = pg.merge(own, on=['gid', 'opp'], how='left')
    # tries allowed to his position
    pp = pg[pg.tpm.notna()].groupby(['gid', 'opp', 'pos']).tpa.sum().reset_index()
    grid = pd.concat([tg[['season', 'gid', 'tipts', 'opp']].assign(pos=p) for p in ('G', 'F', 'C')]).merge(pp, on=['gid', 'opp', 'pos'], how='left')
    played = set(sums.gid)
    grid.loc[grid.tpa.isna() & grid.gid.isin(played), 'tpa'] = 0.0
    grid = grid.sort_values('tipts').reset_index(drop=True)
    key = grid.opp + grid.season.astype(str) + grid.pos
    sh = grid.groupby(key).tpa.shift(1)
    grid['d_tpa_pos'] = sh.groupby(key).expanding().mean().reset_index(level=0, drop=True)
    pg = pg.merge(grid[['gid', 'opp', 'pos', 'd_tpa_pos']], on=['gid', 'opp', 'pos'], how='left')
    # timing
    T, Tnow = timing(Q, None)
    tm = [T.get((g, p)) or (Tnow.get(p) if str(g).startswith('T') else None) or (np.nan,) * 5 for g, p in zip(pg.gid, pg.pid)]
    for i, c in enumerate(('q4_share', 'h1_share', 'q4min_close', 'q4min_wide', 'q4min_drop')):
        pg[c] = [x[i] for x in tm]
    # the night: the chance his club wins
    pw = {}
    for y in Q:
        for g, G in Q[y].items():
            if G.get("ml"):
                a, h = pwin_pair(G["ml"][0], G["ml"][1])
                if a is not None:
                    pw[(g, 0)], pw[(g, 1)] = a, h
    for g, (a, h) in (ml_now or {}).items():
        a, h = pwin_pair(a, h)
        if a is not None:
            pw[('T' + g, 0)], pw[('T' + g, 1)] = a, h
    pg['pwin'] = [pw.get((g, int(h)), np.nan) for g, h in zip(pg.gid, pg.home)]
    pg['lop'] = (pg.pwin - 0.5).abs()
    for f in F:
        pg[f] = pg[f].astype(float)
    return pg


def eligible(d):
    """the men the model is fitted on and reads: five games in, in the rotation, and a shooter"""
    return d[(d.gp >= 5) & (d.min_l5 >= 10) & (d.tpa_szn >= 1.0)]


def fit_one(tr, y):
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.isotonic import IsotonicRegression
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    tr = tr.sort_values('date')
    cut = tr.date.iloc[int(len(tr) * .8)]
    a1, a2 = tr[tr.date < cut], tr[tr.date >= cut]
    Fm = [f for f in F if a1[f].nunique() > 1]
    h = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=100, l2_regularization=2.0, random_state=0).fit(a1[Fm], a1[y])
    lr = make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), LogisticRegression(C=0.05, max_iter=400)).fit(a1[Fm], a1[y])
    raw = (h.predict_proba(a2[Fm])[:, 1] + lr.predict_proba(a2[Fm])[:, 1]) / 2
    iso = IsotonicRegression(out_of_bounds='clip', y_min=0.01, y_max=0.99).fit(raw, a2[y])
    return h, lr, iso, Fm


def fit(tr):
    return {n: fit_one(tr, 'hit%d' % n) for n in (2, 3)}


def read(M, X):
    out = {}
    for n, (h, lr, iso, Fm) in M.items():
        raw = (h.predict_proba(X[Fm])[:, 1] + lr.predict_proba(X[Fm])[:, 1]) / 2
        out[n] = iso.predict(raw)
    # 3+ can never be likelier than 2+
    out[3] = np.minimum(out[3], out[2])
    return out


def word(q):
    return "take" if q >= TAKE else "lean" if q >= LEAN else "pass"


# ------------------------------------------------------------------ the walk
def prices():
    """DraftKings' price on each man's 2+ and 3+, by game: the kept season
       (data/nba_dk) and, for the nights since, the ticket's own rows"""
    px = {}
    try:
        d = pd.read_csv(os.path.join(D, "data", "nba_dk", "2026-27.csv.gz"), dtype={"gid": str, "pid": str})
        d = d[(d.mkt == 'tpm') & (d.k == 'r') & d.N.isin([2, 3])]
        for g, p, n, o in zip(d.gid, d.pid, d.N, d.price):
            px[(g, p, int(n))] = float(o)
    except OSError:
        pass
    board = {}
    try:
        T = json.load(open(os.path.join(D, "site", "ticket.json")))
    except (OSError, ValueError):
        T = {}
    for g, e in T.items():
        if not isinstance(e, dict) or e.get("sp") != "nba":
            continue
        for r in e.get("rows") or []:
            if r[0] in ("3PM 2+", "3PM 3+") and len(r) >= 9:
                n = int(r[0][4])
                o = imp(r[3])
                if o is not None:
                    px.setdefault((g, str(r[8]), n), float(str(r[3]).replace("\u2212", "-").replace("+", "")))
                if e.get("done") and r[7] in ("W", "L"):
                    board[(g, str(r[8]), n)] = (r[5], r[6], r[7] == "W")
    return px, board


def band(o):
    return "heavy" if o <= -300 else "light"


def tally(rows):
    """rows: [(word, hit)] -> {word: [won, lost]}"""
    t = {"take": [0, 0], "lean": [0, 0], "pass": [0, 0]}
    for w, h in rows:
        t[w][0 if h else 1] += 1
    return t


def pct(wl):
    n = wl[0] + wl[1]
    return "%d-%d (%s)" % (wl[0], wl[1], ("%.0f%%" % (100.0 * wl[0] / n)) if n else "-")


def walk(since="2026-10-20"):
    t0 = dt.datetime.now()
    pg = table()
    d = eligible(pg[pg.tpm.notna()]).copy()
    days = sorted(x for x in d[d.season == NQ.CUR].date.unique() if x >= since)
    parts = []
    for i, day in enumerate(days):
        tr, te = d[d.date < day], d[d.date == day]
        if len(tr) < 5000 or not len(te):
            continue
        M = fit(tr)
        q = read(M, te)
        parts.append(te[['gid', 'pid', 'date', 'tpm', 'p2x', 'p3x', 'h2_szn', 'h3_szn']].assign(q2=q[2], q3=q[3]))
        if i % 5 == 0:
            el = (dt.datetime.now() - t0).seconds
            print("walk: night %d of %d (%s), %ds, about %ds to go" % (i + 1, len(days), day, el, el * (len(days) - i - 1) // (i + 1)), flush=True)
    W = pd.concat(parts, ignore_index=True)
    os.makedirs(os.path.dirname(STATUS), exist_ok=True)
    W.to_csv(os.path.join(os.path.dirname(STATUS), "walk.csv.gz"), index=False)
    return W


def report(W, cur=None):
    """the walk's record: 2+ and 3+ apart, by word, by price group; the
       general model's blind numbers (cur: its month-by-month replay) and
       the board's own words on the same rungs where either is kept"""
    px, board = prices()
    st = {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "nights": int(W.date.nunique()),
          "from": W.date.min(), "to": W.date.max(), "take": TAKE, "lean": LEAN, "rungs": {}}
    curq = {}
    if cur is not None:
        for p, g, n, q in zip(cur.pid, cur.gid, cur.N, cur.q):
            curq[(str(g), str(p), int(n))] = float(q)
    for n in (2, 3):
        R = []
        for g, p, tpm, q, base in zip(W.gid, W.pid, W.tpm, W['q%d' % n], W['h%d_szn' % n]):
            o = px.get((g, p, n))
            R.append((g, p, 100 * q, tpm >= n, o, curq.get((g, p, n)), board.get((g, p, n)), base))
        ll = lambda P, H: float(-np.mean([math.log(min(.99, max(.01, a))) if h else math.log(1 - min(.99, max(.01, a))) for a, h in zip(P, H)])) if P else None  # noqa: E731
        allr = [(word(q), h) for g, p, q, h, o, c, b, base in R]
        priced = [r for r in R if r[4] is not None]
        o_ = {"all": {k: v for k, v in tally(allr).items()}, "n": len(R),
              "priced": tally([(word(r[2]), r[3]) for r in priced]),
              "heavy": tally([(word(r[2]), r[3]) for r in priced if band(r[4]) == "heavy"]),
              "light": tally([(word(r[2]), r[3]) for r in priced if band(r[4]) == "light"]),
              "logloss": ll([r[2] / 100 for r in R], [r[3] for r in R]),
              "logloss_own_rate": ll([r[7] for r in R if r[7] == r[7]], [r[3] for r in R if r[7] == r[7]])}
        # by the model's number, in fives
        bands = {}
        for r in priced:
            b = int(min(95, r[2] // 5 * 5))
            bands.setdefault(b, {"heavy": [0, 0], "light": [0, 0]})[band(r[4])][0 if r[3] else 1] += 1
        o_["bands"] = {str(b): bands[b] for b in sorted(bands)}
        # beside the general model, on the rungs both read
        both = [r for r in R if r[5] is not None]
        cw = lambda q: "take" if q >= .65 else "lean" if q >= .45 else "pass"  # noqa: E731
        o_["vs_general"] = {"n": len(both), "threes": tally([(word(r[2]), r[3]) for r in both]), "general": tally([(cw(r[5]), r[3]) for r in both]),
                            "threes_light": tally([(word(r[2]), r[3]) for r in both if r[4] is not None and band(r[4]) == "light"]),
                            "general_light": tally([(cw(r[5]), r[3]) for r in both if r[4] is not None and band(r[4]) == "light"]),
                            "logloss_threes": ll([r[2] / 100 for r in both], [r[3] for r in both]),
                            "logloss_general": ll([r[5] for r in both], [r[3] for r in both])}
        bd = [r for r in R if r[6] is not None]
        o_["vs_board"] = {"n": len(bd), "threes": tally([(word(r[2]), r[3]) for r in bd]),
                          "board": tally([(r[6][0] if r[6][0] in ("take", "lean") else "pass", r[3]) for r in bd]),
                          "threes_light": tally([(word(r[2]), r[3]) for r in bd if r[4] is not None and band(r[4]) == "light"]),
                          "board_light": tally([(r[6][0] if r[6][0] in ("take", "lean") else "pass", r[3]) for r in bd if r[4] is not None and band(r[4]) == "light"])}
        st["rungs"][str(n)] = o_
        print("\n== %d+ made threes: %d man-games over %d nights (%s to %s) ==" % (n, len(R), st["nights"], st["from"], st["to"]))
        print("  log loss: the model %.4f, his own season rate %.4f" % (o_["logloss"], o_["logloss_own_rate"] or float('nan')))
        for nm in ("all", "priced", "heavy", "light"):
            t = o_[nm]
            print("  %-7s TAKE %s  LEAN %s  PASS that landed %s" % (nm, pct(t["take"]), pct(t["lean"]), pct(t["pass"])))
        print("  by the model's number (priced rungs): band  heavy W-L | lighter W-L")
        for b, v in o_["bands"].items():
            print("     %2s-%-3d  %-14s | %s" % (b, int(b) + 5, pct(v["heavy"]), pct(v["light"])))
        v = o_["vs_general"]
        if v["n"]:
            print("  beside the general model's blind numbers, the %d rungs both read: log loss %.4f against %.4f" % (v["n"], v["logloss_threes"], v["logloss_general"]))
            for nm, a, b in (("all", "threes", "general"), ("lighter than -300", "threes_light", "general_light")):
                print("     %-18s threes TAKE %s LEAN %s PASS-landed %s | general TAKE %s LEAN %s PASS-landed %s" % (
                    nm, pct(v[a]["take"]), pct(v[a]["lean"]), pct(v[a]["pass"]), pct(v[b]["take"]), pct(v[b]["lean"]), pct(v[b]["pass"])))
        v = o_["vs_board"]
        if v["n"]:
            print("  beside the board's own words, the %d graded rungs still on the ticket:" % v["n"])
            for nm, a, b in (("all", "threes", "board"), ("lighter than -300", "threes_light", "board_light")):
                print("     %-18s threes TAKE %s LEAN %s PASS-landed %s | board TAKE %s LEAN %s PASS-landed %s" % (
                    nm, pct(v[a]["take"]), pct(v[a]["lean"]), pct(v[a]["pass"]), pct(v[b]["take"]), pct(v[b]["lean"]), pct(v[b]["pass"])))
    return st


# ------------------------------------------------------------------- tonight
def tonight_list():
    cards = (NC.jl("site", "nba_cards.json").get("games") or {})
    now = dt.datetime.now(dt.timezone.utc)
    out, ml = [], {}
    for gid, G in cards.items():
        w = G.get("when")
        if not w:
            continue
        t = pd.Timestamp(w)
        if not (now - pd.Timedelta(hours=1) < t < now + pd.Timedelta(days=3)):
            continue
        out.append((str(gid), w, t.tz_convert('US/Eastern').strftime('%Y-%m-%d'), G["away"]["ab"], G["home"]["ab"]))
        m = G.get("ml") or {}
        a, h = (m.get("away") or [None])[0], (m.get("home") or [None])[0]
        if a and h:
            ml[str(gid)] = (a, h)
    return out, ml


def run():
    try:
        on = bool(json.load(open(STATUS)).get("on"))
    except (OSError, ValueError):
        on = False
    ton, ml = tonight_list()
    out = {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "on": on, "take": TAKE, "lean": LEAN, "games": {}}
    if not ton:
        print("nba_threes: no game to come")
        if "--dry" not in sys.argv:
            json.dump(out, open(OUT, "w"), separators=(",", ":"), sort_keys=True)
        return
    news = (NC.jl("data", "nba_news.json").get("men") or {})
    outs_now = {p for p, v in news.items() if v.get("st") == "out"}
    pg = table(ton, outs_now, {p: (v.get("st"), v.get("grp") if v.get("grp") not in (None, "none") else "") for p, v in news.items()}, ml)
    M = fit(eligible(pg[pg.tpm.notna()]))
    te = eligible(pg[pg.gid.isin(['T' + t[0] for t in ton])])
    if len(te):
        q = read(M, te)
        for g, p, a, b in zip(te.gid, te.pid, q[2], q[3]):
            out["games"].setdefault(g[1:], {})[p] = {"2": round(100 * float(a), 1), "3": round(100 * float(b), 1)}
    if "--dry" not in sys.argv:
        json.dump(out, open(OUT, "w"), separators=(",", ":"), sort_keys=True)
    print("nba_threes: %d games, %d men read; the board reads it: %s" % (len(out["games"]), sum(len(v) for v in out["games"].values()), "yes" if on else "no"))


if __name__ == "__main__":
    if "--walk" in sys.argv:
        Wf = os.path.join(os.path.dirname(STATUS), "walk.csv.gz")
        W = pd.read_csv(Wf, dtype={"gid": str, "pid": str}) if "--kept" in sys.argv and os.path.exists(Wf) else walk()
        cur = None
        cp = os.environ.get("NBA_THREES_GENERAL")
        if cp and os.path.exists(cp):
            cur = pd.read_pickle(cp)
        st = report(W, cur)
        try:
            st["on"] = bool(json.load(open(STATUS)).get("on"))
        except (OSError, ValueError):
            st["on"] = False
        json.dump(st, open(STATUS, "w"), indent=1, sort_keys=True)
    else:
        run()
