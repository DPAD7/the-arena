"""The NBA markets beside the seven ladders, on the same model recipe as
   build/nba_calls.py: head to head (Most Points / Rebounds / Assists /
   Three Pointers) and two men's points together. Until Dec 22, 2026 these
   went by the old rule in build/ticket.py (the simulated chance, 80%+ to
   LEAN, and PASS under -300), which called 39 of some 1,900 head-to-head
   sides in five nights.

   Each is a boosted model on what the repo's own box scores say before the
   game (the table build/nba_calls.py build_pg() makes); price is never an
   input.

     h2h   one row per ordered pair of men and stat: each man's form (last
           5, last 10, season, last season, spread), his minutes and starts,
           the points out beside him, his rest, the defense he faces, and
           how often his season's games beat the other man's. A pair is
           scored both ways round and averaged, so its two chances add to
           100; a tie is a push and counts for neither side.
     tog   one row per pair and rung: the two men's points added, and how
           often their season's games add up to the rung.

   The rows are built here for the nightly fit (build/nba_refit.py) and for
   tonight's scoring (build/nba_calls.py) alike. A market is live only while
   its own month-by-month gate passes (nba_refit.py more_fit: the ladders'
   gate); one that fails keeps the old rule. Nothing about the tests goes on
   the page.

   NEED: the games this season both men must have played before a pair is
   read. Three Pointers and points together failed the gate on October's
   first weeks at five games and pass at ten (Jose's call, Dec 22, 2026);
   a pair short of it keeps the old rule.

   Tested and not moved (Dec 22, 2026): the double-double and the
   triple-double failed the gate and stay on the old rule.
"""
import re

import numpy as np
import pandas as pd

H2H = ["pts", "reb", "ast", "tpm"]
KIND = [("Points + Rebounds + Assists", None), ("Three Pointers", "tpm"), ("Points", "pts"), ("Rebounds", "reb"), ("Assists", "ast")]
# the pairs DraftKings posts, measured on the 830 kept on settled cards
# (Dec 16-21, 2026): the 95th percentile of the gap between the two men's
# season averages, and the lowest average and minutes it paired
GAP = {"pts": 10.2, "reb": 3.6, "ast": 3.3, "tpm": 1.7}
LOW = {"pts": 8.5, "reb": 3.5, "ast": 2.0, "tpm": 1.2}
MIN_L10 = 14.0
TOP = 5          # a club's men by minutes that the fit pairs off
MIN_GP = 5       # games this season a man needs to be in the fit at all
NEED = {"pts": 5, "reb": 5, "ast": 5, "tpm": 10, "tog": 10}
PF = ['l5', 'l10', 'szn', 'prev', 'sd']
CTX = ['min_l5', 'min_szn', 'st_l5', 'out_pts', 'rest', 'gp', 'home']
F_H2H = (['a_' + k for k in PF] + ['b_' + k for k in PF] + ['a_' + c for c in CTX] + ['b_' + c for c in CTX[:-1]] +
         ['a_dall', 'b_dall', 'd_l5', 'd_l10', 'd_szn', 'e_w', 'e_t', 'e10_w', 'e_n'])
F_TOG = (['s_l5', 's_l10', 's_szn', 's_prev', 'sdc', 'N', 'off', 'z', 'e_szn', 'e_l10', 'e_n'] +
         ['a_' + c for c in CTX] + ['b_' + c for c in CTX[:-1]] + ['a_dall', 'b_dall', 'a_szn', 'b_szn'])


def kind(t):
    """DraftKings' market name -> the stat this module reads, or None (the same order of tests as nba_props.h2h_kind)"""
    if re.search(r"spread", t or "", re.I):
        return None
    for name, k in KIND:
        if ("Most %s H2H" % name) in (t or ""):
            return k
    return None


class Row:
    """one line of the player table, read by name without building a Series (a fit reads half a million of them)"""
    __slots__ = ('c', 'i')

    def __init__(s, c, i):
        s.c, s.i = c, i

    def __getitem__(s, k):
        return s.c[k][s.i]

    def __getattr__(s, k):
        return s.c[k][s.i]


def rows_of(df):
    """a table's lines as Rows, in its own order (to_numpy: a pandas 3 text
       column is an Arrow array, and reading one a cell at a time is 100x slower)"""
    c = {k: (df[k].to_numpy(float) if pd.api.types.is_numeric_dtype(df[k]) else df[k].to_numpy(object)) for k in df.columns}
    return [Row(c, i) for i in range(len(df))]


def sides_of(rows):
    """{game: {club: [his Rows]}}"""
    out = {}
    for r in rows:
        out.setdefault(r.gid, {}).setdefault(r.team, []).append(r)
    return out


def h2h_pairs(A, B, s):
    """the pairs a fit learns from: each club's men by minutes, close enough at the stat for DraftKings to pair"""
    top = lambda T: [r for r in sorted((r for r in T if r.min_l10 >= MIN_L10), key=lambda r: -r.min_l10)[:TOP] if r[s + '_szn'] >= LOW[s]]
    return [(a, b) for a in top(A) for b in top(B) if abs(a[s + '_szn'] - b[s + '_szn']) <= GAP[s]]


def logs_of(pg):
    """each man's finished games in order: what the empirical rates read"""
    h = pg[pg.pts.notna()].sort_values('tip')
    out = {}
    for p, g in h.groupby('pid'):
        d = {s: g[s].to_numpy(float) for s in H2H}
        d.update(tip=g.tip.to_numpy(object), season=g.season.to_numpy())
        out[p] = d
    return out


def before(L, r):
    """his games before this one: (index bound, this-season mask)"""
    i = int(np.searchsorted(L['tip'], r.tip))
    return i, L['season'][:i] == r.season


def h2h_row(ra, rb, La, Lb, s):
    """A against B at stat s, from A's side"""
    ia, ca = before(La, ra)
    ib, cb = before(Lb, rb)
    a, b = La[s][:ia][ca], Lb[s][:ib][cb]
    f = {}
    for k in PF:
        f['a_' + k] = ra['%s_%s' % (s, k)]
        f['b_' + k] = rb['%s_%s' % (s, k)]
    for c in CTX:
        f['a_' + c] = ra[c]
        if c != 'home':
            f['b_' + c] = rb[c]
    f['a_dall'], f['b_dall'] = ra['dall_' + s], rb['dall_' + s]
    for k in ('l5', 'l10', 'szn'):
        f['d_' + k] = f['a_' + k] - f['b_' + k]
    if len(a) >= 3 and len(b) >= 3:
        f['e_w'] = float((a[:, None] > b[None, :]).mean())
        f['e_t'] = float((a[:, None] == b[None, :]).mean())
        f['e10_w'] = float((a[-10:, None] > b[None, -10:]).mean())
    else:
        f['e_w'] = f['e_t'] = f['e10_w'] = np.nan
    f['e_n'] = min(len(a), len(b))
    return f


def tog_pairs(A, B):
    """each club's three leading scorers, one from each"""
    top = lambda T: sorted((r for r in T if r.min_l10 >= 18 and r.pts_szn >= 10), key=lambda r: -r.pts_szn)[:3]
    return [(a, b) for a in top(A) for b in top(B)]


def tog_rungs(s):
    """the rungs DraftKings hangs on a pair: every two points from a little under the two averages to well over"""
    lo = int(np.floor((s - 8) / 2) * 2)
    return list(range(max(lo, 10), int(s + 26), 2))


def tog_rows(ra, rb, La, Lb, Ns):
    """the two men's points together at each rung (arrays over the rungs, the rest one value); A is the higher scorer"""
    if np.nan_to_num(rb.pts_szn) > np.nan_to_num(ra.pts_szn):
        ra, rb, La, Lb = rb, ra, Lb, La
    ia, ca = before(La, ra)
    ib, cb = before(Lb, rb)
    a, b = La['pts'][:ia][ca], Lb['pts'][:ib][cb]
    Ns = np.asarray(Ns, float)
    f = {'N': Ns}
    for k in ('l5', 'l10', 'szn', 'prev'):
        f['s_' + k] = ra['pts_' + k] + rb['pts_' + k]
    f['sdc'] = float(np.sqrt(np.nan_to_num(ra.pts_sd) ** 2 + np.nan_to_num(rb.pts_sd) ** 2))
    f['off'] = Ns - f['s_szn']
    f['z'] = f['off'] / max(f['sdc'], 1.0)
    if len(a) >= 3 and len(b) >= 3:
        tot = np.sort((a[:, None] + b[None, :]).ravel())
        f['e_szn'] = 1 - np.searchsorted(tot, Ns, side='left') / len(tot)
        t10 = np.sort((a[-10:, None] + b[None, -10:]).ravel())
        f['e_l10'] = 1 - np.searchsorted(t10, Ns, side='left') / len(t10)
    else:
        f['e_szn'] = f['e_l10'] = np.full(len(Ns), np.nan)
    f['e_n'] = min(len(a), len(b))
    for c in CTX:
        f['a_' + c] = ra[c]
        if c != 'home':
            f['b_' + c] = rb[c]
    f['a_dall'], f['b_dall'] = ra.dall_pts, rb.dall_pts
    f['a_szn'], f['b_szn'] = ra.pts_szn, rb.pts_szn
    return f


def stack(blocks):
    """rung blocks as one table"""
    if not blocks:
        return pd.DataFrame()
    n = [len(b['N']) for b in blocks]
    return pd.DataFrame({k: np.concatenate([np.asarray(b[k]) if np.ndim(b[k]) else np.repeat(b[k], m) for b, m in zip(blocks, n)]) for k in blocks[0]})


def train_rows(pg, since=2025):
    """what the fit learns from, off the finished games of the seasons from
       `since`: (every head-to-head pair, both ways round and next to each
       other -- A's row, then B's; every points-together pair at each rung)"""
    h = pg[(pg.season >= since) & pg.pts.notna() & (pg.gp >= MIN_GP)]
    L = logs_of(pg)
    hh, tg = [], []
    for gid, T in sides_of(rows_of(h)).items():
        if len(T) != 2:
            continue
        A, B = T.values()
        for s in H2H:
            for ra, rb in h2h_pairs(A, B, s):
                for x, y in ((ra, rb), (rb, ra)):
                    f = h2h_row(x, y, L[x.pid], L[y.pid], s)
                    f.update(gid=gid, date=x.date, mkt=s, a=x.pid, b=y.pid, win=float(x[s] > y[s]), push=float(x[s] == y[s]))
                    hh.append(f)
        for ra, rb in tog_pairs(A, B):
            f = tog_rows(ra, rb, L[ra.pid], L[rb.pid], tog_rungs(ra.pts_szn + rb.pts_szn))
            f.update(gid=gid, date=ra.date, hit=(ra.pts + rb.pts >= f['N']).astype(float))
            tg.append(f)
    return pd.DataFrame(hh), stack(tg)


def sym(model, X, Fm):
    """a pair's chance from both ways round: X holds A's rows, then B's, in the same order"""
    p = model.predict_proba(X[Fm].astype(float))[:, 1]
    n = len(p) // 2
    return (p[:n] + 1 - p[n:]) / 2
