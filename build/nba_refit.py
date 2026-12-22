"""The nightly refit of the NBA calls, run on the runner (refit.yml).

   build/nba_calls.py scores tonight's TAKE / LEAN / PASS from fitted models.
   They were fitted by hand on the Mac (shfacts/model/gate_r.py, ml_r.py,
   make_runner_models.py) and frozen. This does the same fit on the runner
   every night, from what the repo holds, so each night's finals are learned
   from with nothing on the Mac:

     data/nba_box/<season>.json   the box scores (nba_box.py, every sweep)
     data/nba_bp/<day>.json       DraftKings' closing player lines (nba_bp_prices.py)
     data/nba_fit/rows_seed.parquet   every rung of every ladder to 12/17
                                  (the Mac's lad_rows_all.pkl, the columns the
                                  runner model reads); nights after it are
                                  rebuilt here from the two files above
     data/nba_fit/ml_seed.parquet     the moneyline rows to 12/18, same way
     data/nba_fit/ladder_models.pkl   prices a rung (the -.5%..99.5% window)
     data/nba_fit/gate_months.json    the month-by-month gate of every month
                                  already closed, so only the open month is
                                  fitted again
     data/models/nba_calls.pkl    the seed model; its box models (fitted once
                                  on 2020-2026, out of sample for this season)
                                  are carried into every refit unchanged

   The settings are the Mac's: gate_r.py / wf.py (200 trees, 31 leaves,
   leaf 200, calibrated on the latest 20%) for the seven props and ml_r.py
   (boosted + logistic blend, leaf 40) for the moneyline. The gate is wf.py's:
   walk forward month by month, TAKE needs 100+ calls, 65%+ and 65%+ in every
   month with 5+ calls; LEAN 100+, 45%+ and 40%+ in every month with 20+.

   The moneyline's call as the board makes it (one a game, the side the two
   reads averaged pick; ml_pairs) is graded and written to the status as
   moneyline_pair, beside the per-row gate that still decides. Head to head and points together
   (build/nba_more.py) are fitted and gated here too (more_fit), each on its
   own: one that fails is left out of the model file and keeps the old rule
   on the ticket, and never holds the rest back.

   The new model is written to data/models/nba_fit.pkl only if every ladder
   passes the gate (the moneyline has its own, and a failed moneyline fit keeps the last one, Dec 22, 2026); otherwise nothing is replaced and the
   status says why.
   data/nba_fit/status.json is the one small file committed.

       python3 build/nba_refit.py            refit, gate, write
       python3 build/nba_refit_due.py        exit 0 if a final is newer than the last fit
"""
import datetime as dt
import json
import os
import pickle
import re
import sys
import time
import unicodedata

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nba_calls as NC  # noqa: E402
import nba_more as NM  # noqa: E402

D = NC.D
FIT = os.path.join(D, "data", "nba_fit")
S = NC.S
F = ['s_szn', 's_l10', 's_ls', 's_home', 's_opp', 's_conf', 's_div', 's_streak', 'grade', 'line', 'off', 'N', 'home', 'p', 'min_l5',
     'min_szn', 'st_l5', 'out_pts', 'rest', 'gp']
RUNGS = {'pts': [6, 8, 10, 12, 15, 18, 20, 25, 30, 35, 40, 45, 50], 'reb': list(range(2, 21)), 'ast': list(range(1, 16)),
         'tpm': list(range(1, 10)), 'pr': list(range(5, 65, 5)), 'pa': list(range(5, 60, 5)), 'pra': list(range(5, 75, 5))}
TF = ['out_pts', 'out_min', 'st5_pts', 'st5_min', 'rot_n', 'rot_pts', 'm_szn', 'w_szn', 'm_l10', 'w_l10', 'm_l3', 'gp', 'm_venue', 'w_venue',
      'rest', 'b2b', 'g7', 'strk', 'm_prev']
MLF = ['home'] + TF + ['o_' + c for c in TF] + ['d_' + c for c in ['m_szn', 'm_l10', 'out_pts', 'st5_pts', 'rest', 'w_venue']]
SEED_PROPS_TO = None  # the last night in the props seed, read from the file
# Who is out (nba_calls.who_out), by market: the sets each ladder kept on Dec 22, 2026. Each set was walked
# forward month by month on its own against the columns above (1,754,601 rungs, Nov 2025 on) and kept
# where the gate still passed, the chances were sharper (log loss) and more calls were right (TAKEs that
# won and PASSes that lost); then the market's kept sets together had to pass the same test, or the
# market kept its best single set (PTS+REB). Not kept: ROLE on PTS+REB and PRA, OPP on REB, LIST on
# PTS, REB, 3PM and PRA.
WHO = {'pts': NC.ROLE + NC.OPP, 'reb': NC.ROLE, 'ast': NC.ROLE + NC.OPP + NC.LIST, 'tpm': NC.ROLE + NC.OPP,
       'pr': NC.OPP, 'pa': NC.ROLE + NC.OPP + NC.LIST, 'pra': NC.OPP}
# The injury remembered and the play types (nba_calls.inj_detail, play_types), the same test on top of WHO
# (Dec 22, 2026; "before" is the market with its WHO set, right = TAKEs and LEANs that won + PASSes that lost):
#   PTS      + the types out             log loss 0.30444 -> 0.30419, right 239,711 -> 239,796
#   PTS+REB  + injury + the types out    0.25092 -> 0.25010, 212,549 -> 212,946
#   PTS+AST  + his own type              0.26787 -> 0.26771, 150,908 -> 150,985
#   PRA      + his own type + types out  0.23921 -> 0.23889, 201,605 -> 201,632
# Not kept (the gate passed but the chances were no sharper, or fewer calls were right): the injury columns
# on PTS, REB, AST, 3PM, PTS+AST and PRA; any type column on REB, AST and 3PM.
XTRA = {'pts': NC.TY_OUT, 'pr': NC.INJ + NC.TY_OUT, 'pa': NC.TY_OWN, 'pra': NC.TY_OWN + NC.TY_OUT}
for _m, _x in XTRA.items():
    WHO[_m] = WHO[_m] + _x
# The lean of the main line (nba_calls.LEAN: pm and dk_imp), by market: kept Dec 22, 2026 where the blind walk
# (Nov 2025 on, both seasons) still passed the gate, the number got sharper (log loss) and more calls were
# right. See lean_rows and cal_fit.
LEANS = {m: NC.LEAN for m in S}
T0 = time.time()


def say(*a):
    print("[%4ds]" % (time.time() - T0), *a, flush=True)


def lg(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def impl(o):
    o = np.asarray(o, float)
    return np.where(o < 0, -o / (-o + 100), 100 / (o + 100))


def norm(n):
    n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.\'`-]", " ", n)
    n = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", " ", n)
    return " ".join(n.split())


# --------------------------------------------------------------- the nights
def box_through():
    """the newest night with a box score, and how many games the box holds"""
    b = NC.jl("data", "nba_box", "2027.json")
    days = [NC.pd.Timestamp(g[0], tz='UTC').tz_convert('US/Eastern').strftime('%Y-%m-%d') for g in b.values()]
    return (max(days) if days else ""), len(b)


# ------------------------------------------------------------ the prop rows
def grades(pgh, pos):
    """splits.py: the pre-game positional rank of the opponent (rk_*), per season and position"""
    x = pgh[pgh['min'] >= 15].copy()
    x['pos'] = [pos.get((g, p), 'F') for g, p in zip(x.gid, x.pid)]
    for s in S:
        x[s + '36'] = x[s] / x['min'] * 36
    tg = x.groupby(['season', 'opp', 'pos', 'gid', 'tip'])[[s + '36' for s in S]].mean().reset_index().sort_values('tip').reset_index(drop=True)
    tg['k'] = tg.opp + tg.pos + tg.season.astype(str)
    for s in S:
        sh = tg.groupby('k')[s + '36'].shift(1)
        tg['pre_' + s] = sh.groupby(tg.k).expanding().mean().reset_index(level=0, drop=True)
    tg['n'] = tg.groupby('k').cumcount()
    tg['d'] = tg.tip.str[:10]
    for s in S:
        tg['rk_' + s] = np.nan
        for (season, p), g in tg.groupby(['season', 'pos']):
            piv = g.pivot_table(index='d', columns='opp', values='pre_' + s, aggfunc='last').ffill()
            rk = piv.rank(axis=1, ascending=False)
            tg.loc[g.index, 'rk_' + s] = [rk.at[d, o] if n >= 5 else np.nan for d, o, n in zip(g.d, g.opp, g.n)]
    return tg[['gid', 'opp', 'pos'] + ['rk_' + s for s in S]]


YEARS = tuple(range(2020, 2028))   # feats.py: the splits against an opponent reach back to 2019-20


def new_prop_rows(pg, since, seed_gids):
    """every rung of every DraftKings main line on a night after `since` that has its box score"""
    full = pg.copy()
    pgh = pg[pg.pts.notna()].sort_values('tip').reset_index(drop=True)
    pos = {}
    for y in YEARS:
        for gid, g in NC.jl("data", "nba_box", "%d.json" % y).items():
            for r in g[5]:
                pos[(gid, r[0])] = r[2] or 'F'
    pgh['pos'] = [pos.get((g, p), 'F') for g, p in zip(pgh.gid, pgh.pid)]
    pgh['oconf'] = np.where(pgh.opp.isin(NC.CONFE), 'E', 'W')
    pgh['odiv'] = pgh.opp.map(NC.DIV)
    # the main lines (bp.py)
    names = NC.jl("data", "nba_bp", "names.json")
    key = {}
    pk = pgh[pgh.season >= 2026][['date', 'pid', 'gid']].copy()
    pk['nm'] = pk.pid.map(lambda p: norm(names.get(p, '')))
    cnt = pk.groupby(['date', 'nm']).size()
    for d, nm, pid, gid in zip(pk.date, pk.nm, pk.pid, pk.gid):
        key[(d, nm)] = [pid, gid] if cnt[(d, nm)] == 1 else None
    rows = []
    for f in sorted(os.listdir(os.path.join(D, "data", "nba_bp"))):
        if not re.match(r"20\d\d-\d\d-\d\d\.json$", f) or f[:10] <= since:
            continue
        j = NC.jl("data", "nba_bp", f)
        for m, lst in (j.get('dk') or {}).items():
            if m not in S:
                continue
            for ev, bpid, name, club, line, ov, un, upd in lst:
                k = key.get((j['date'], norm(name)))
                if k and ov is not None and un is not None:
                    rows.append((j['date'], m, k[0], k[1], line, ov, un))
    if not rows:
        return pd.DataFrame(), 0
    bp = pd.DataFrame(rows, columns='date mkt pid gid line over under'.split())
    bp = bp[~bp.gid.isin(seed_gids)]
    bp['over'] = bp.over.astype(float)
    bp = bp[bp.over >= -200]            # splits.py: his -200..cap window on the main line
    d = bp.merge(pgh[['pid', 'gid', 'season', 'tip', 'home', 'opp', 'oconf', 'odiv', 'pos'] + S], on=['pid', 'gid'])
    d = d.merge(grades(pgh, pos), on=['gid', 'opp', 'pos'], how='left')
    d = d[d.season == 2027].reset_index(drop=True)   # box models B: out of sample for this season only
    if not len(d):
        return pd.DataFrame(), 0
    po, pu = impl(d.over), impl(d.under)
    d['pm'] = po / (po + pu)
    # rungs, priced by the ladder model, kept in the model's window
    lm = pickle.load(open(os.path.join(FIT, "ladder_models.pkl"), "rb"))
    R = []
    for r in d.itertuples():
        for N in sorted(set(RUNGS[r.mkt]) | {int(np.floor(r.line)) + 1}):
            R.append((r.Index, float(N)))
    R = pd.DataFrame(R, columns=['bi', 'N']).join(d[['mkt', 'line', 'pm']], on='bi')
    R['off'] = R.N - (R.line + 0.5)
    R['offs'] = R.off / np.sqrt(R.line + 1)
    R['dk_imp'] = np.nan
    for m in S:
        ix = R.mkt == m
        if ix.any():
            R.loc[ix, 'dk_imp'] = 1 / (1 + np.exp(-(lg(R.loc[ix, 'pm'].values) + lm[m].predict(R.loc[ix, ['off', 'offs', 'line', 'pm']]))))
    R = R[(R.dk_imp <= 0.995) & (R.dk_imp >= 0.005)]
    # pre-game splits at each rung (lad_rows.py)
    L = {p: dict(tip=g.tip.values, season=g.season.values, home=g.home.values, opp=g.opp.values, oconf=g.oconf.values, odiv=g.odiv.values,
                 **{m: g[m].values for m in S}) for p, g in pgh.groupby('pid')}

    def rate(mask, ok, minn):
        return np.full(ok.shape[1], np.nan) if mask.sum() < minn else ok[mask].mean(0)
    out = []
    for bi, grp in R.groupby('bi'):
        r = d.loc[bi]
        m = r.mkt
        Ns = grp.N.values
        g = L[r.pid]
        i = np.searchsorted(g['tip'], r.tip)
        if i < 5:
            continue
        v = g[m][:i]
        ok = (v[:, None] >= Ns[None, :]).astype(float)
        cur = g['season'][:i] == r.season
        st = []
        for k in range(len(Ns)):
            nz = np.where(ok[::-1, k] == 0)[0]
            st.append(nz[0] if len(nz) else len(v))
        blk = dict(s_szn=rate(cur, ok, 5), s_l10=ok[-10:].mean(0), s_ls=rate(g['season'][:i] == r.season - 1, ok, 10),
                   s_home=rate(cur & (g['home'][:i] == r.home), ok, 5), s_opp=rate(g['opp'][:i] == r.opp, ok, 3),
                   s_conf=rate(cur & (g['oconf'][:i] == r.oconf), ok, 5), s_div=rate(cur & (g['odiv'][:i] == r.odiv), ok, 3),
                   s_streak=np.array(st, float), N=Ns, off=Ns - (r.line + 0.5), hit=(r[m] >= Ns).astype(float))
        df = pd.DataFrame(blk)
        for k2, v2 in dict(pid=r.pid, gid=r.gid, date=r.date, mkt=m, line=r.line, home=r.home, grade=r['rk_' + m]).items():
            df[k2] = v2
        out.append(df)
    if not out:
        return pd.DataFrame(), 0
    X = pd.concat(out, ignore_index=True)
    # the box model's chance at each rung (models B), and the context columns
    M = pickle.load(open(os.path.join(D, "data", "models", "nba_calls.pkl"), "rb"))["props"]
    pgf = full.set_index(['pid', 'gid'])
    X['p'] = np.nan
    for m in S:
        ix = X.index[X.mkt == m]
        if len(ix):
            ctx = pgf.loc[list(zip(X.loc[ix, 'pid'], X.loc[ix, 'gid']))].reset_index()
            X.loc[ix, 'p'] = M[m]['box'].predict_proba(NC.box_x(ctx, m, X.loc[ix, 'N'].values))[:, 1]
    ctxc = ['min_l5', 'min_szn', 'st_l5', 'out_pts', 'rest', 'gp']
    X = X.merge(full[['pid', 'gid'] + ctxc], on=['pid', 'gid'], how='left')
    for f in F + ['hit']:
        X[f] = X[f].astype('float32')
    return X[F + ['hit', 'date', 'mkt', 'pid', 'gid']], X.gid.nunique()


# ------------------------------------------------------------------ the lean
def lean_rows(rows, pg):
    """pm and dk_imp for every rung (Dec 22, 2026). pm: which way DraftKings leans the man's main line, the
       over's share of the two prices with the hold taken out (data/nba_bp, the closing line both seasons).
       dk_imp: what the line and its lean say of this rung, through the ladder model that already prices the
       rungs (its miss against a season of real ladders, data/nba_dk: 0.8 of a point). Tonight both come off
       the card's own ladder (nba_calls.mainline, prop_rows)."""
    pgh = pg[pg.pts.notna()]
    names = NC.jl("data", "nba_bp", "names.json")
    pk = pgh[pgh.season >= 2026][['date', 'pid', 'gid']].copy()
    pk['nm'] = pk.pid.map(lambda p: norm(names.get(p, '')))
    cnt = pk.groupby(['date', 'nm']).size()
    key = {(d, nm): (pid, gid) for d, nm, pid, gid in zip(pk.date, pk.nm, pk.pid, pk.gid) if cnt[(d, nm)] == 1}
    t = []
    for f in sorted(os.listdir(os.path.join(D, "data", "nba_bp"))):
        if not re.match(r"20\d\d-\d\d-\d\d\.json$", f):
            continue
        j = NC.jl("data", "nba_bp", f)
        for m, lst in (j.get('dk') or {}).items():
            if m not in S:
                continue
            for ev, bpid, name, club, line, ov, un, upd in lst:
                k = key.get((j['date'], norm(name)))
                if k and ov is not None and un is not None:
                    t.append((m, k[0], k[1], float(line), float(ov), float(un)))
    t = pd.DataFrame(t, columns='mkt pid gid line over under'.split()).drop_duplicates(['mkt', 'pid', 'gid', 'line'])
    po, pu = impl(t.over), impl(t.under)
    t['pm'] = (po / (po + pu)).astype('float32')
    rows = rows.assign(line=rows.line.astype(float)).merge(t[['mkt', 'pid', 'gid', 'line', 'pm']], on=['mkt', 'pid', 'gid', 'line'], how='left')
    lm = pickle.load(open(os.path.join(FIT, "ladder_models.pkl"), "rb"))
    rows['dk_imp'] = np.nan
    x = rows[['off', 'line', 'pm']].assign(offs=rows.off / np.sqrt(rows.line + 1))[['off', 'offs', 'line', 'pm']]
    for m in S:
        ix = (rows.mkt == m) & rows.pm.notna()
        if ix.any():
            rows.loc[ix, 'dk_imp'] = 1 / (1 + np.exp(-(lg(rows.loc[ix, 'pm'].values) + lm[m].predict(x[ix]))))
    rows = rows[rows.pm.notna()].reset_index(drop=True)
    rows['dk_imp'] = rows.dk_imp.astype('float32')
    return rows


# --------------------------------------------------------- the moneyline rows
def new_ml_rows(pg, seed_gids, since):
    g = NC.team_table(pg)
    S_ = g[['gid', 'team', 'opp', 'season', 'date', 'home', 'win'] + NC.ML_TF]
    X = S_.merge(S_[['gid', 'team'] + NC.ML_TF].rename(columns={'team': 'opp', **{c: 'o_' + c for c in NC.ML_TF}}), on=['gid', 'opp'])
    for c in ['m_szn', 'm_l10', 'out_pts', 'st5_pts', 'rest', 'w_venue']:
        X['d_' + c] = X[c] - X['o_' + c]
    X = X[~X.gid.isin(seed_gids) & (X.date > since) & X.win.notna() & (X.gp >= 3) & (X.o_gp >= 3)].copy()
    X['price'] = np.nan
    return X[['gid', 'team', 'opp', 'season', 'date', 'win', 'price'] + MLF]


# ---------------------------------------------------------------- the models
call = lambda q: np.where(q >= .65, 'TAKE', np.where(q >= .45, 'LEAN', 'PASS'))  # noqa: E731


class Ens:
    """ml_r.py's blend: boosted + logistic"""
    def __init__(s, leaf):
        s.h = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.04, max_leaf_nodes=31, min_samples_leaf=leaf, l2_regularization=2.0, random_state=0)
        s.l = make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), LogisticRegression(C=0.05, max_iter=400))

    def fit(s, X, y):
        s.h.fit(X, y)
        s.l.fit(X, y)
        return s

    def predict_proba(s, X):
        p = (s.h.predict_proba(X)[:, 1] + s.l.predict_proba(X)[:, 1]) / 2
        return np.c_[1 - p, p]


def mk_prop(leaf):
    return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=leaf, l2_regularization=1.0, random_state=0)


def cal_fit(raw, hit, off, imp=None):
    """a ladder's calibrator (nba_calls.cal_q): the whole-ladder isotonic, and two numbers for each group of
       rungs by where they sit against the main line, fitted where the held-out fifth has 500+ of them.
       With the rung's lean (imp) the last step weighs the model's number and the lean together ("ab2":
       three numbers for the whole ladder and for each group with 500+)."""
    hit = np.asarray(hit, float)
    cal = {"iso": IsotonicRegression(out_of_bounds='clip').fit(raw, hit), "edge": list(NC.CAL_EDGE), "ab": {}}
    g = np.searchsorted(NC.CAL_EDGE, np.asarray(off, float), side='left')
    x = np.clip(raw, 1e-4, 1 - 1e-4)
    x = np.log(x / (1 - x)).reshape(-1, 1)
    for k in range(len(NC.CAL_EDGE) + 1):
        w = g == k
        if w.sum() >= 500 and hit[w].min() != hit[w].max():
            lr = LogisticRegression(C=1e6).fit(x[w], hit[w])
            cal["ab"][k] = [float(lr.coef_[0][0]), float(lr.intercept_[0])]
    if imp is not None and np.isfinite(np.asarray(imp, float)).all():
        z = np.c_[x[:, 0], lg(np.asarray(imp, float))]
        three = lambda w: (lambda lr: [float(lr.coef_[0][0]), float(lr.coef_[0][1]), float(lr.intercept_[0])])(LogisticRegression(C=1e6, max_iter=500).fit(z[w], hit[w]))  # noqa: E731
        cal["ab2"] = {"pool": three(np.ones(len(hit), bool))}
        for k in range(len(NC.CAL_EDGE) + 1):
            w = g == k
            if w.sum() >= 500 and hit[w].min() != hit[w].max():
                cal["ab2"][k] = three(w)
    return cal


def split_fit(tr, Fs, y, mk, leaf, by=None):
    """wf.fit: fitted on the earlier 80% of nights, calibrated on the latest 20% (by='off': rung group by rung group)"""
    tr = tr.sort_values('date')
    cut = tr.date.iloc[int(len(tr) * .8)]
    a1, a2 = tr[tr.date < cut], tr[tr.date >= cut]
    Fm = [f for f in Fs if a1[f].nunique() > 1]
    c = mk(leaf).fit(a1[Fm].astype(float), a1[y])
    r2 = c.predict_proba(a2[Fm].astype(float))[:, 1]
    iso = cal_fit(r2, a2[y].values, a2[by].values, a2.dk_imp.values if 'dk_imp' in Fs else None) if by else IsotonicRegression(out_of_bounds='clip').fit(r2, a2[y])
    return c, iso, Fm


def walk_month(D_, Fs, y, mk, leaf, m, minrows, by=None):
    """wf.walk for one month: a model fitted only on the nights before it"""
    tr = D_[D_.date < m + '-01']
    te = D_[D_.month == m]
    if len(tr) < minrows or not len(te):
        return None
    c, iso, Fm = split_fit(tr, Fs, y, mk, leaf, by)
    q = NC.cal_q(iso, c.predict_proba(te[Fm].astype(float))[:, 1], te[by].values if by else None, te.dk_imp.values if 'dk_imp' in Fs else None)
    W = pd.DataFrame(dict(month=m, call=call(q), hit=te[y].values, date=te.date.values, q=q))
    if 'N' in te and 'pid' in te:      # the ladders: which rung of whose, so the replay can be held against its price
        W['pid'], W['gid'], W['N'] = te.pid.values, te.gid.values, te.N.values
    return W


# The replay (Dec 22, 2026): what the model as it is now would have said on every night of the gate's
# months, each month scored by a fit that saw only the nights before it. build/nba_learn.py learns its
# TAKE and LEAN lines from this beside the live nights. data/nba_replay/<YYYY-MM>.json:
#   {market: {night: {band of the model's percent, by fives: [won, lost]}}}
# A closed month is written once; it is walked again only when a market's columns change (its key).
REPLAY = os.path.join(NC.D, "data", "nba_replay")


def replay_load(m):
    try:
        return json.load(open(os.path.join(REPLAY, "%s.json" % m)))
    except (OSError, ValueError):
        return {}


# The replay at its price (Dec 22, 2026). data/nba_dk/<season>.csv.gz holds DraftKings' real price of every
# rung it listed, night by night (Action Network's ladders and main lines and BettingPros' main lines, Oct 20
# to Dec 21, 2026). Beside each night's counts by the model's percent the replay keeps the same rungs split
# by what DraftKings asked, under "$px": {market key: {night: {percent band: {price band: [won, lost, units]}}}}.
# It is a breakdown of the hit record for build/nba_learn.py to print. No word and no line reads it.
PX_FROM = '2026-10'            # the first month with kept prices
_DK = {}


def dk_prices():
    if not _DK:
        _DK[None] = None
        dd = os.path.join(NC.D, "data", "nba_dk")
        for f in sorted(os.listdir(dd)) if os.path.isdir(dd) else []:
            if f.endswith(".csv.gz"):
                t = pd.read_csv(os.path.join(dd, f), dtype=str)
                t = t[t.k == 'r']
                _DK.update({(g, p, m, int(n)): int(x) for g, p, m, n, x in zip(t.gid, t.pid, t.mkt, t.N, t.price)})
    return _DK


def price_band(o):
    """his groups (heavy split in two): -300 or worse (the board's HEAVY), -299 to -201, -200 to -101, even to +200, +201 to +500, longer"""
    return 'h2' if o <= -300 else 'h1' if o < -200 else 'fav' if o < 100 else 'short' if o <= 200 else 'mid' if o <= 500 else 'long'


def replay_keep(name, m, W):
    J = replay_load(m)
    b = (np.clip(W.q.values * 100, 0, 99.9) // 5 * 5).astype(int)
    t = pd.DataFrame(dict(d=W.date.values, b=b, h=W.hit.values.astype(int))).groupby(['d', 'b']).h.agg(['sum', 'size'])
    out = {}
    for (d, bb), r in t.iterrows():
        out.setdefault(d, {})[str(int(bb))] = [int(r['sum']), int(r['size'] - r['sum'])]
    px, priced = {}, m >= PX_FROM and 'pid' in W and len(dk_prices()) > 1
    if priced:
        P, mk = dk_prices(), name.split('+')[0]
        for d, bb, h, pid, gid, N in zip(W.date.values, b, W.hit.values, W.pid.values, W.gid.values, W.N.values):
            o = P.get((str(gid), str(pid), mk, int(N)))
            if o is None or o == 0:
                continue
            x = px.setdefault(d, {}).setdefault(str(int(bb)), {}).setdefault(price_band(o), [0, 0, 0.0])
            x[0 if h else 1] += 1
            x[2] = round(x[2] + ((o / 100.0 if o > 0 else 100.0 / -o) if h else -1.0), 2)
    if J.get(name) != out or (priced and (J.get('$px') or {}).get(name) != px):
        allpx = {k: v for k, v in (J.get('$px') or {}).items() if k.split('+')[0] != name.split('+')[0]}
        J = {k: v for k, v in J.items() if k.split('+')[0] != name.split('+')[0] and k != '$px'}   # one key a market: the columns it has now
        J[name] = out
        if priced:
            allpx[name] = px
        if allpx:
            J['$px'] = allpx
        os.makedirs(REPLAY, exist_ok=True)
        json.dump(J, open(os.path.join(REPLAY, "%s.json" % m), "w"), separators=(",", ":"), sort_keys=True)


def months_to(day):
    return [m for m in pd.period_range('2025-11', day[:7], freq='M').astype(str) if int(m[5:]) not in (5, 6, 7, 8, 9)]


def aggregate(W):
    return W.groupby(['month', 'call']).agg(n=('hit', 'size'), h=('hit', 'sum'), maxdate=('date', 'max')).reset_index()


def gate(name, agg):
    """wf.gate, from the per-month counts"""
    rows, ok_all = {}, True
    for k, (minm, floor, lo) in {'TAKE': (5, .65, .65), 'LEAN': (20, .40, .45)}.items():
        s = agg[agg.call == k]
        n, h = int(s.n.sum()), float(s.h.sum())
        bym = s[s.n >= minm]
        bad = bym[bym.h / bym.n < floor]
        ok = n >= 100 and h / max(n, 1) >= lo and not len(bad)
        rows[k] = dict(ok=bool(ok), n=n, hit=round(h / n, 3) if n else None,
                       worst=(lambda b: "%s %.0f%% (%d)" % (b.loc[(b.h / b.n).idxmin(), 'month'], 100 * (b.h / b.n).min(), b.loc[(b.h / b.n).idxmin(), 'n']) if len(b) else '-')(s[s.n >= 5]),
                       bad_months=list(bad.month))
        ok_all &= ok
    return ok_all, rows


def gated(name, D_, Fs, y, mk, leaf, minrows, seedagg, day, closed, by=None, replay=False):
    """month-by-month gate of one market; closed months come from the kept counts when the data in them has not moved"""
    D_ = D_[D_[y].notna()].copy()
    D_['month'] = D_.date.str[:7]
    parts = []
    for m in months_to(day):
        te = D_[D_.month == m]
        if not len(te):
            continue
        kept = [r for r in seedagg.get(name, []) if r['month'] == m]
        if kept and max(r['maxdate'] for r in kept) == te.date.max() and m in closed and (not replay or (
                name in replay_load(m) and (m < PX_FROM or name in (replay_load(m).get('$px') or {}) or len(dk_prices()) < 2))):
            parts.append(pd.DataFrame(kept))
            continue
        W = walk_month(D_, Fs, y, mk, leaf, m, minrows, by)
        if W is not None:
            if replay:
                replay_keep(name, m, W)
            a = aggregate(W)
            parts.append(a)
            say(name, m, 'walked', len(W))
    agg = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=['month', 'call', 'n', 'h', 'maxdate'])
    return agg


def ml_pairs(D_, day):
    """the moneyline gate on what the board calls (Dec 22, 2026): one call a
       game, the side build/nba_calls.py ml_pair() picks from the two reads
       averaged, TAKE where that number is 65+ and LEAN under it (the per-row
       gate grades each club's stepped number on its own, which is not a call
       the board makes)."""
    D_ = D_.copy()
    D_['month'] = D_.date.str[:7]
    out = []
    for m in months_to(day):
        tr, te = D_[D_.date < m + '-01'].sort_values('date'), D_[D_.month == m]
        if len(tr) < 300 or not len(te):
            continue
        a1 = tr[tr.date < tr.date.iloc[int(len(tr) * .8)]]
        Fm = [f for f in MLF if a1[f].nunique() > 1]
        e = Ens(40).fit(a1[Fm].astype(float), a1.win)
        te = te.assign(raw=e.predict_proba(te[Fm].astype(float))[:, 1])
        h, a = te[te.home == 1].set_index('gid'), te[te.home == 0].set_index('gid')
        g = h.join(a[['raw']], rsuffix='_a', how='inner')
        q = (g.raw + 1 - g.raw_a) / 2
        fav = np.where(q >= .5, q, 1 - q)
        out.append(pd.DataFrame(dict(month=m, call=np.where(fav >= .65, 'TAKE', 'LEAN'), hit=np.where(q >= .5, g.win, 1 - g.win), date=g.date.values)))
    return aggregate(pd.concat(out)) if out else pd.DataFrame(columns=['month', 'call', 'n', 'h', 'maxdate'])


def more_fit(pg, day):
    """head to head and points together (build/nba_more.py): each market's
       month-by-month gate and, where it passes, its model fitted on every
       night to date. A pair counts in the gate only where both men have the
       games NM.NEED asks, the way the board reads it."""
    hh, tg = NM.train_rows(pg)
    say('more rows: h2h', len(hh), 'together', len(tg))
    months = months_to(day)
    out = {"h2h": {}, "tog": None, "gate": {}}
    hh['month'] = hh.date.str[:7]
    for s in NM.H2H:
        D_ = hh[hh.mkt == s]
        parts = []
        for m in months:
            tr, te = D_[(D_.date < m + '-01') & (D_.push == 0)], D_[D_.month == m]
            if len(tr) < 2300 or not len(te):
                continue
            Fm = [f for f in NM.F_H2H if tr[f].nunique() > 1]
            c = mk_prop(200).fit(tr[Fm].astype(float), tr.win)
            A, B = te.iloc[0::2], te.iloc[1::2]
            q = NM.sym(c, pd.concat([A, B]), Fm)
            keep = (A.push.values == 0) & (np.minimum(A.a_gp.values, A.b_gp.values) >= NM.NEED[s])
            parts.append(pd.DataFrame(dict(month=m, call=np.where(np.maximum(q, 1 - q) >= .65, 'TAKE', 'LEAN'),
                                           hit=np.where(q >= .5, A.win.values, B.win.values), date=A.date.values))[keep])
        ok, v = gate('h2h_' + s, aggregate(pd.concat(parts)) if parts else pd.DataFrame(columns=['month', 'call', 'n', 'h', 'maxdate']))
        out["gate"]['h2h_' + s] = v
        say('h2h', s, 'gate', 'PASS' if ok else 'FAIL', {k: (x['hit'], x['n']) for k, x in v.items()})
        if ok:
            tr = D_[D_.push == 0]
            Fm = [f for f in NM.F_H2H if tr[f].nunique() > 1]
            out["h2h"][s] = (mk_prop(200).fit(tr[Fm].astype(float), tr.win), Fm)
    tg['month'] = tg.date.str[:7]
    parts = []
    for m in months:
        tr = tg[tg.date < m + '-01']
        te = tg[(tg.month == m) & (np.minimum(tg.a_gp, tg.b_gp) >= NM.NEED["tog"])]
        if len(tr) < 2300 or not len(te):
            continue
        c, iso, Fm = split_fit(tr, NM.F_TOG, 'hit', mk_prop, 200)
        q = iso.predict(c.predict_proba(te[Fm].astype(float))[:, 1])
        W = pd.DataFrame(dict(month=m, call=call(q), hit=te.hit.values, date=te.date.values))
        parts.append(W[W.call != 'PASS'])
    ok, v = gate('tog', aggregate(pd.concat(parts)) if parts else pd.DataFrame(columns=['month', 'call', 'n', 'h', 'maxdate']))
    out["gate"]['tog'] = v
    say('together gate', 'PASS' if ok else 'FAIL', {k: (x['hit'], x['n']) for k, x in v.items()})
    if ok:
        out["tog"] = split_fit(tg, NM.F_TOG, 'hit', mk_prop, 200)
    return out


def run():
    st = {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")}
    day, ngames = box_through()
    seed = pd.read_parquet(os.path.join(FIT, "rows_seed.parquet"))
    seed['mkt'] = seed.mkt.astype(str)
    since = seed.date.max()
    say('box through', day, ngames, 'games; props seed through', since, len(seed), 'rows')
    # the league's report for the nights since the last fit (build/nba_inj.py hist): who was listed, how and
    # with what, beside each box score. It was filled by hand through Dec 17, 2026 and then stood still
    try:
        import nba_inj
        nba_inj.hist(YEARS[-1])
    except Exception as e:
        say('report history not read:', type(e).__name__, str(e)[:120])
    pg, _ = NC.build_pg([], set(), years=YEARS)
    say('player table', len(pg))
    new, ng = new_prop_rows(pg, since, set(seed.gid))
    say('new prop rows', len(new), 'from', ng, 'games')
    rows = pd.concat([seed[F + ['hit', 'date', 'mkt', 'pid', 'gid']], new], ignore_index=True) if len(new) else seed
    # who is out (nba_calls.who_out), for the markets that kept a set (WHO)
    XW = sorted({c for v in WHO.values() for c in v})
    if XW:
        rows = rows.merge(pg[['pid', 'gid'] + XW].astype({c: 'float32' for c in XW}), on=['pid', 'gid'], how='left')
    rows = lean_rows(rows, pg)
    say('rows with the main line\'s lean', len(rows))
    # The moneyline learns from every season the box scores hold, 2019-20 on (Dec 22, 2026), not only from
    # Nov 24, 2025 (the seed, which began where the kept prices do; no price is a column). Walked forward
    # from Nov 2025, the paired call's TAKEs went 649-186 (78 of 100, said 76) against 488-157 (76, said 77)
    # on the seed's nights, and this season 159-56 (74) against 156-78 (67, said 77).
    mlrows = new_ml_rows(pg, set(), '2019-01-01')
    say('ml rows', len(mlrows), 'from', mlrows.date.min())
    last = max(rows.date.max(), mlrows.date.max())
    st.update(through=last, games=ngames, rows=int(len(rows)), new_games=int(ng))
    seedagg = json.load(open(os.path.join(FIT, "gate_months.json")))
    thisday = last
    closed = {m for m in months_to(thisday) if m < thisday[:7]}   # an earlier month: only its counts are kept
    aggs, verdict, ok_all = {}, {}, True     # ok_all: the seven ladders; the moneyline stands or falls beside them (ok_ml)
    models = {}
    for m in S:
        d = rows[rows.mkt == m].reset_index(drop=True)
        Fw = F + WHO.get(m, []) + LEANS.get(m, [])
        # its closed months are counted again under the new columns, and under the rung-group calibration ('+cal';
        # '+cal2': the rung one under the main line on its own)
        key = m + ('+who' if WHO.get(m) else '') + ('+ty' if XTRA.get(m) else '') + ('+lean' if LEANS.get(m) else '') + '+cal2'
        agg = gated(key, d, Fw, 'hit', mk_prop, 200, 2300, seedagg, thisday, closed, by='off', replay=True)
        aggs[key] = agg
        ok, v = gate(m, agg)
        verdict[m] = v
        ok_all &= ok
        say(m, 'gate', 'PASS' if ok else 'FAIL', {k: (x['hit'], x['n']) for k, x in v.items()})
        models[m] = split_fit(d, Fw, 'hit', mk_prop, 200, by='off')
    # the moneyline
    ml = mlrows[mlrows.win.notna()].sort_values('date').reset_index(drop=True)
    # the call the board makes, one a game (ml_pairs), graded beside the old per-row gate and written to
    # the status as moneyline_pair. It does not decide yet: on Dec 22, 2026 it failed on one closed month
    # (January 2026, 73 of 114 TAKEs, 64.0% against 65%), which would have stopped every later refit.
    pok, pv = gate('moneyline_pair', ml_pairs(ml, thisday))
    verdict['moneyline_pair'] = pv
    say('moneyline, paired pick', 'PASS' if pok else 'FAIL', {k: (x['hit'], x['n']) for k, x in pv.items()})
    agg = gated('moneyline+hist', ml, MLF, 'win', lambda leaf: Ens(leaf), 40, 300, seedagg, thisday, closed)
    aggs['moneyline+hist'] = agg
    ok, v = gate('moneyline', agg)
    verdict['moneyline'] = v
    ok_ml = bool(ok)
    say('moneyline gate', 'PASS' if ok else 'FAIL', {k: (x['hit'], x['n']) for k, x in v.items()})
    H = ml[ml.date <= thisday]
    cut = H.date.iloc[int(len(H) * .8)]
    a1, a2 = H[H.date < cut], H[H.date >= cut]
    Fm = [f for f in MLF if a1[f].nunique() > 1]
    e = Ens(40).fit(a1[Fm].astype(float), a1.win)
    iso = IsotonicRegression(out_of_bounds='clip').fit(e.predict_proba(a2[Fm].astype(float))[:, 1], a2.win)
    mlmodel = dict(hgb=e.h, lr=e.l, iso=iso, feats=Fm)
    # the markets beside the ladders: each on its own gate, none of them holds the ladders' model back
    more = more_fit(pg, thisday)
    verdict.update(more["gate"])
    st['more'] = sorted(['h2h_' + s for s in more["h2h"]] + (['tog'] if more["tog"] else []))
    st['gate'] = verdict
    st['passed'] = bool(ok_all)
    st['passed_moneyline'] = ok_ml
    # the closed months' counts are kept; the open month is always fitted again
    keep = {}
    for k, a in aggs.items():
        keep[k] = [r for r in a.to_dict('records') if r['month'] in closed]
        keep[k] = [dict(month=r['month'], call=r['call'], n=int(r['n']), h=float(r['h']), maxdate=r['maxdate']) for r in keep[k]]
    return st, ok_all, models, (mlmodel if ok_ml else None), keep, more


def main():
    st, ok, models, mlmodel, keep, more = run()
    out = os.path.join(D, "data", "models", "nba_fit.pkl")
    if ok:
        old = pickle.load(open(os.path.join(D, "data", "models", "nba_calls.pkl"), "rb"))
        P = {m: {'model': models[m], 'box': old['props'][m]['box']} for m in S}
        # The moneyline does not hold the ladders back (Dec 22, 2026: all seven ladders passed with the main
        # line's lean and the moneyline failed one month, so nothing was replaced). A moneyline fit that fails
        # its own gate is left out and the last one that passed stays.
        st['model'] = 'replaced: fitted through %s' % st['through']
        if mlmodel is None:
            try:
                mlmodel = pickle.load(open(out, 'rb'))['ml']
            except (OSError, KeyError, pickle.UnpicklingError, EOFError):
                mlmodel = old['ml']
            st['model'] += '; the moneyline kept (its new fit failed its gate)'
        pickle.dump({'props': P, 'ml': mlmodel, 'more': more, 'fit': {'through': st['through'], 'at': st['at']}}, open(out, 'wb'), protocol=4)
        say('model written', os.path.getsize(out) // 1000, 'KB')
    else:
        st['model'] = 'kept: the new fit failed the gate'
        say('gate failed: the model is not replaced')
    json.dump(st, open(os.path.join(FIT, "status.json"), "w"), indent=1)
    # the closed months' counts, only when a month has closed since the file was written
    old = json.load(open(os.path.join(FIT, "gate_months.json")))
    if any(len(keep[k]) != len(old.get(k, [])) for k in keep):
        json.dump(keep, open(os.path.join(FIT, "gate_months.json"), "w"), separators=(',', ':'))
    sys.exit(0 if ok else 3)


if __name__ == "__main__":
    main()
