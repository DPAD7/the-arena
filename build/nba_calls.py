"""The NBA calls for the ticket: TAKE / LEAN / PASS on every player-prop rung
   and on the moneyline, scored on the runner from fitted models kept in the
   repo (data/models/nba_calls.pkl, fitted off-runner by
   shfacts/model/make_runner_models.py, then refit every night by
   build/nba_refit.py (refit.yml) into data/models/nba_fit.pkl).

   Props: the round-10 boosted model on the package the runner can build from
   the repo's own box scores: DK-style splits by rung (season, last 10, last
   season, home/road, opponent, conference, division, streak), the matchup
   grade, minutes and starter context, teammates out, rest, and the box
   model's chance. Each rung is scored at its own number; price is never an
   input. q >= .65 TAKE, q >= .45 LEAN, else PASS.

   Moneyline: the blended (boosted + logistic) team model; the model's side
   is TAKE where the model says 80%+ and DraftKings' own price implies 85%+
   (the NFL rule), LEAN otherwise, the other side PASS. The side and its
   number are the two reads of the game averaged (ml_pair), adding to 100.

   Writes data/nba_calls.json:
     {gid: {"ml": {"away": q, "home": q}, "mlc": {"away": q, "home": q},
            "props": {pid: {mkt: {rung: q}}},
            "h2h": {selection: q}, "tog": {"a|b": {rung: q}}}}
   (the last two from build/nba_more.py, for the markets whose gate passed)
   q in percent. The model's tests never appear on the page.

       python3 build/nba_calls.py
"""
import json
import os
import pickle
import re
import sys
import unicodedata
import datetime as dt

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nba_men

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
S = ["pts", "reb", "ast", "tpm", "pr", "pa", "pra"]
CONFE = ["ATL", "BKN", "BOS", "CHA", "CHI", "CLE", "DET", "IND", "MIA", "MIL", "NY", "ORL", "PHI", "TOR", "WSH"]
DIV = {'ATL': 'SE', 'CHA': 'SE', 'MIA': 'SE', 'ORL': 'SE', 'WSH': 'SE', 'BOS': 'AT', 'BKN': 'AT', 'NY': 'AT', 'PHI': 'AT', 'TOR': 'AT',
       'CHI': 'C', 'CLE': 'C', 'DET': 'C', 'IND': 'C', 'MIL': 'C', 'DEN': 'NW', 'MIN': 'NW', 'OKC': 'NW', 'POR': 'NW', 'UTAH': 'NW',
       'GS': 'P', 'LAC': 'P', 'LAL': 'P', 'PHX': 'P', 'SAC': 'P', 'DAL': 'SW', 'HOU': 'SW', 'MEM': 'SW', 'NO': 'SW', 'SA': 'SW'}
GEN = ['home', 'rest', 'gp', 'st_l5', 'min_l5', 'min_l10', 'min_szn', 'min_prev', 'out_pts', 'out_min']
RUNG_KEYS = {"pts": "pts", "reb": "reb", "ast": "ast", "tpm": "tpm", "pr": "pr", "pa": "pa", "pra": "pra"}


def model_path():
    """the nightly refit's model (data/models/nba_fit.pkl, fetched from the
       nba-model release by the sweep, never committed) when there is one;
       else the seed kept in the repo"""
    p = os.path.join(D, "data", "models", "nba_fit.pkl")
    return p if os.path.exists(p) else os.path.join(D, "data", "models", "nba_calls.pkl")


def jl(*p):
    try:
        return json.load(open(os.path.join(D, *p)))
    except (OSError, ValueError):
        return {}


def imp(o):
    o = float(o)
    return -o / (-o + 100) if o < 0 else 100 / (o + 100)


def box_x(d, m, N):
    """the box model's inputs (shfacts/model/train.py X)"""
    f = pd.DataFrame({'N': N}, index=d.index)
    for c in GEN:
        f[c] = d[c].values
    for k in ['l5', 'l10', 'szn', 'prev']:
        mu = d['%s_%s' % (m, k)].values
        f['mu_' + k] = mu
        f['r_' + k] = N / np.maximum(mu, 0.3)
    sd = d['%s_sd' % m].values
    f['sd'] = sd
    f['z'] = (N - d['%s_szn' % m].values) / np.maximum(sd, 0.5)
    dall = {'pts': ['dall_pts'], 'reb': ['dall_reb'], 'ast': ['dall_ast'], 'tpm': ['dall_tpm'], 'pr': ['dall_pts', 'dall_reb'],
            'pa': ['dall_pts', 'dall_ast'], 'pra': ['dall_pts', 'dall_reb', 'dall_ast']}[m]
    for i, c in enumerate(dall):
        f['dall%d' % i] = d[c].values
    return f


def build_pg(tonight, outs_now, years=(2026, 2027), status_now=None):
    """the pre-game player table of shfacts/model/feats.py, from data/nba_box,
       plus a projected row for every man tonight (tonight: [(gid, tip, date, away, home)]);
       status_now: {pid: tonight's listing} for who_out()"""
    rows, outs, games, pos = [], [], [], {}
    for y in years:
        b = jl("data", "nba_box", "%d.json" % y)
        for gid, g in b.items():
            tip = g[0]
            away, home = g[1], g[2]
            t = pd.Timestamp(tip, tz='UTC').tz_convert('US/Eastern')
            d = t.strftime('%Y-%m-%d')
            games.append((y, gid, d, tip, away, home))
            for r in g[5]:
                side = r[1]
                team = away if side == 'away' else home
                opp = home if side == 'away' else away
                rows.append((y, gid, d, tip, r[0], team, opp, int(side == 'home'), r[3], r[4], r[5], r[6], r[7], r[8]) + tuple((list(r[9:15]) + [None] * 6)[:6]))
                pos[r[0]] = r[2] or pos.get(r[0]) or 'F'
            for r in (g[6] if len(g) > 6 else []):
                outs.append((gid, r[0], team if False else (away if r[1] == 'away' else home), r[3]))
                pos.setdefault(r[0], r[2] or 'F')
    COLS = 'season gid date tip pid team opp home starter min pts reb ast tpm fga fta tov oreb blk tpa'.split()
    tmp = pd.DataFrame(rows, columns=COLS)
    t27 = tmp[tmp.season == 2027].sort_values('tip')
    have = set(tmp.gid)
    for k, (gid0, tip, date, away, home) in enumerate(tonight):
        if gid0 in have:
            continue
        gid = 'T' + gid0
        games.append((2027, gid, date, tip, away, home))
        for team, opp, h in ((away, home, 0), (home, away, 1)):
            last = t27[t27.team == team].gid.drop_duplicates().tolist()[-10:]
            men = t27[(t27.gid.isin(last)) & (t27.team == team)].pid.unique()
            for p in men:
                if p in outs_now:
                    outs.append((gid, p, team, 'Out'))
                    continue
                rows.append((2027, gid, date, tip, p, team, opp, h) + (None,) * 12)
    df = pd.DataFrame(rows, columns=COLS)
    df[COLS[8:]] = df[COLS[8:]].astype(float)
    df['pr'] = df.pts + df.reb
    df['pa'] = df.pts + df.ast
    df['pra'] = df.pts + df.reb + df.ast
    df['dd'] = ((df[['pts', 'reb', 'ast']] >= 10).sum(axis=1) >= 2).astype(float).where(df.pts.notna())
    df = df.sort_values(['pid', 'tip']).reset_index(drop=True)
    SS = S + ['min']
    df['_k'] = df.pid + '_' + df.season.astype(str)
    for s in SS:
        sh = df.groupby('_k')[s].shift(1)
        gk = sh.groupby(df._k)
        df[s + '_l5'] = gk.rolling(5, 1).mean().reset_index(level=0, drop=True)
        df[s + '_l10'] = gk.rolling(10, 1).mean().reset_index(level=0, drop=True)
        df[s + '_szn'] = gk.expanding().mean().reset_index(level=0, drop=True)
        df[s + '_sd'] = gk.expanding().std().reset_index(level=0, drop=True)
    ps = df.groupby(['pid', 'season'])[SS].mean().reset_index()
    ps['season'] += 1
    df = df.merge(ps.rename(columns={s: s + '_prev' for s in SS}), on=['pid', 'season'], how='left')
    df['gp'] = df.groupby(['pid', 'season']).cumcount()
    _d = df.groupby('_k')['starter'].shift(1)
    df['st_l5'] = _d.groupby(df._k).rolling(5, 1).mean().reset_index(level=0, drop=True)
    df['tipts'] = pd.to_datetime(df.tip, utc=True)
    df['rest'] = (df.groupby(['pid', 'season'])['tipts'].diff().dt.total_seconds() / 86400).clip(upper=7)
    tg = df.groupby(['season', 'gid', 'opp', 'tip'])[['pts', 'reb', 'ast', 'tpm']].sum(min_count=1).reset_index().sort_values('tip').reset_index(drop=True)
    for s in ['pts', 'reb', 'ast', 'tpm']:
        tg['_o'] = tg.opp + tg.season.astype(str)
        _d = tg.groupby('_o')[s].shift(1)
        tg['dall_' + s] = _d.groupby(tg._o).expanding().mean().reset_index(level=0, drop=True)
        lg = tg.groupby('season')[s].transform('mean')
        tg['dall_' + s] = tg['dall_' + s] / lg
    df = df.merge(tg[['season', 'gid', 'opp'] + ['dall_' + s for s in ['pts', 'reb', 'ast', 'tpm']]], on=['season', 'gid', 'opp'], how='left')
    o = pd.DataFrame(outs, columns=['gid', 'pid', 'team', 'reason'])
    sm = df.groupby(['pid', 'season'])[['pts', 'min']].mean().reset_index()
    gs = pd.DataFrame(games, columns='season gid date tip away home'.split())
    o = o.merge(gs[['gid', 'season']], on='gid').merge(sm, on=['pid', 'season'], how='left').fillna(0)
    oo = o.groupby(['gid', 'team'])[['pts', 'min']].sum().reset_index().rename(columns={'pts': 'out_pts', 'min': 'out_min'})
    df = df.merge(oo, on=['gid', 'team'], how='left')
    df[['out_pts', 'out_min']] = df[['out_pts', 'out_min']].fillna(0)
    inj = {}
    for y in years:
        inj.update(jl("data", "nba_inj_hist", "%d.json" % y))
    for gid0, *_ in tonight:
        # tonight's listing: the status, or (status, the report's reason)
        inj['T' + gid0] = {p: [str(st[0] if isinstance(st, (list, tuple)) else st).capitalize(), (st[1] if isinstance(st, (list, tuple)) else "") or ""]
                           for p, st in (status_now or {}).items()}
    df, sat = who_out(df, pd.DataFrame(outs, columns=['gid', 'pid', 'team', 'reason']), gs, inj, pos)
    df = play_types(df, sat)
    df = inj_detail(df, gs, inj)
    return df, gs


# what kind of player a man is, and what kind is missing (Dec 22, 2026).
# NBA.com's play types and tracking cannot be read by a server: from the
# GitHub runner stats.nba.com never answers and cdn.nba.com says 403
# (build/nba_com_probe.py, data/nba_com_probe.json). So the type is worked
# out from the box scores the repo keeps, over the man's last 500 days
# before the game:
#   ty_use   the possessions he uses a minute (shots, free-throw trips, turnovers)
#   ty_3r    the share of his shots that are threes        (the spot-up man)
#   ty_ast   his assists a minute                          (the handler)
#   ty_oreb  his offensive rebounds a minute               (the big at the rim)
#   ty_ftr   his free throws a shot                        (the driver)
#   ty_blk   his blocks a minute
# and, of the men out tonight (who_out's absences):
#   to_use   the possessions a game that went with them
#   to_hand, to_shoot, to_big   their minutes, by type (TYPES below)
#   to_sim   their minutes weighted by how alike each is to this man
#   to_simuse  the same weight on their possessions
#   to_rk_ast, to_rk_use   where this man now stands among the men left,
#            by assists and by possessions a game (0 = first)
TY_OWN = ['ty_use', 'ty_3r', 'ty_ast', 'ty_oreb', 'ty_ftr', 'ty_blk']
TY_OUT = ['to_use', 'to_hand', 'to_shoot', 'to_big', 'to_sim', 'to_simuse', 'to_rk_ast', 'to_rk_use']
TY_RAW = ['fga', 'fta', 'tov', 'ast', 'oreb', 'blk', 'tpa', 'min']
# the spread of each rate across the league's regulars, for the likeness weight
TY_SD = {'ty_use': 0.14, 'ty_3r': 0.20, 'ty_ast': 0.055, 'ty_oreb': 0.03}
TYPES = {'hand': lambda t: t.ty_ast >= 0.15, 'shoot': lambda t: (t.ty_3r >= 0.5) & (t.ty_ast < 0.15),
         'big': lambda t: (t.ty_oreb >= 0.06) & (t.ty_3r < 0.3)}


def ty_rates(x):
    m = x['min'].clip(lower=1)
    f = x.fga.clip(lower=1)
    ok = x['min'] >= 100
    return pd.DataFrame({'ty_use': ((x.fga + 0.44 * x.fta + x.tov) / m).where(ok), 'ty_3r': (x.tpa / f).where(ok & (x.fga >= 30)),
                         'ty_ast': (x.ast / m).where(ok), 'ty_oreb': (x.oreb / m).where(ok), 'ty_ftr': (x.fta / f).where(ok & (x.fga >= 30)),
                         'ty_blk': (x.blk / m).where(ok)}, index=x.index)


def play_types(df, sat):
    df = df.sort_values(['pid', 'tipts']).reset_index(drop=True).copy()
    h = df[df.pts.notna()].set_index('tipts')
    pre = h.groupby('pid')[TY_RAW].rolling('500D', closed='left').sum().reset_index()
    post = pre.copy()
    post[TY_RAW] = post[TY_RAW].fillna(0).values + h.reset_index().sort_values(['pid', 'tipts'])[TY_RAW].values
    # tonight's men have no line yet: theirs is the sum as of their last game
    own = pd.merge_asof(df[['pid', 'tipts', 'gid']].sort_values('tipts'), post.sort_values('tipts'), on='tipts', by='pid', allow_exact_matches=False)
    R = pd.concat([own[['pid', 'gid']], ty_rates(own)], axis=1)
    df = df.merge(R, on=['pid', 'gid'], how='left')
    # the men out, by what they do
    a = pd.merge_asof(sat.sort_values('tipts'), post.sort_values('tipts'), on='tipts', by='pid', allow_exact_matches=False)
    a = pd.concat([a[['gid', 'pid', 'team', 'c_min']], ty_rates(a)], axis=1)
    a['use'] = a.c_min * a.ty_use
    A = pd.DataFrame({'to_use': a.groupby(['gid', 'team']).use.sum()})
    for k, f in TYPES.items():
        A['to_' + k] = a[f(a)].groupby(['gid', 'team']).c_min.sum()
    df = df.merge(A.fillna(0.0).reset_index(), on=['gid', 'team'], how='left')
    # how alike each man out is to this one
    pr = df[['gid', 'team', 'pid'] + list(TY_SD)].merge(a[['gid', 'team', 'c_min', 'use'] + list(TY_SD)], on=['gid', 'team'], suffixes=('', '_o'))
    d2 = sum(((pr[c] - pr[c + '_o']) / sd) ** 2 for c, sd in TY_SD.items())
    w = np.exp(-d2 / 2).fillna(0.0)
    pr['to_sim'], pr['to_simuse'] = w * pr.c_min, w * pr.use
    df = df.merge(pr.groupby(['gid', 'pid'])[['to_sim', 'to_simuse']].sum().reset_index(), on=['gid', 'pid'], how='left')
    # where he stands among the men in the game
    df['to_rk_ast'] = (df.ty_ast * df.min_szn).groupby([df.gid, df.team]).rank(ascending=False, method='first') - 1
    df['to_rk_use'] = (df.ty_use * df.min_szn).groupby([df.gid, df.team]).rank(ascending=False, method='first') - 1
    df[TY_OUT[:6]] = df[TY_OUT[:6]].fillna(0.0)
    return df


# the injury, remembered (Dec 22, 2026). The report's reason names the part;
# the box scores say what men did with it (2019-20 to now, men of 10+ minutes
# a game): the first game back after missing three or more is 81-90% of his
# season's minutes (soft tissue 83%, knee and back 84%, illness 88%, ankle
# 90%), the second about 95%, the third his own again; a man listed
# Questionable with a soft-tissue or knee reason who plays gets 94-95%. What
# he does a minute barely moves. So the model is told:
#   i_grp    the part he is listed with tonight (GC; 0 when not listed)
#   i_run    how many of his games in a row he has carried that listing
#   b_n      his games back since he last missed one (1 = the first; 0 = none missed)
#   b_miss, b_days   how many of the club's games, and days, that absence was
#   b_grp    the part that kept him out (his listing while out, else at his return)
#   min_l1r  his minutes last game against his season's
GC = {"soft": 1, "ankle": 2, "knee": 3, "back": 4, "illness": 5, "rest": 6, "other": 7}
INJ = ['i_grp', 'i_run', 'b_n', 'b_miss', 'b_days', 'b_grp', 'min_l1r']


def inj_detail(df, gs, inj):
    import nba_inj
    df = df.sort_values(['pid', 'tipts']).reset_index(drop=True).copy()
    L = pd.DataFrame([(gid, p, v[0], (GC.get(v[1]) or GC.get(nba_inj.group(v[1]), 0)) if (v[1] or "").strip() else 0)
                      for gid, m in inj.items() for p, v in m.items() if v], columns=['gid', 'pid', 'l_st', 'l_grp'])
    L = L.drop_duplicates(['gid', 'pid'])
    df = df.merge(L, on=['gid', 'pid'], how='left')
    listed = df.l_st.isin(["Probable", "Questionable", "Doubtful"])
    df['i_grp'] = np.where(listed, df.l_grp.fillna(0), 0.0)
    k = df.pid + '_' + df.season.astype(str)
    run = (df.i_grp != df.groupby(k).i_grp.shift(1)).astype(int).groupby(k).cumsum()
    df['i_run'] = np.where(df.i_grp > 0, df.groupby([k, run]).cumcount() + 1, 0.0)
    # the club's game number, to count the games he missed
    tg = pd.concat([gs.assign(team=gs.away), gs.assign(team=gs.home)])[['gid', 'season', 'team', 'tip']]
    tg['tt'] = pd.to_datetime(tg.tip, utc=True)
    tg = tg.sort_values('tt')
    tg['tgn'] = tg.groupby(['team', 'season']).cumcount()
    df = df.merge(tg[['gid', 'team', 'tgn']], on=['gid', 'team'], how='left')
    pk = df.pid + '_' + df.season.astype(str) + '_' + df.team
    miss = (df.tgn - df.groupby(pk).tgn.shift(1) - 1).clip(lower=0).fillna(0)
    days = (df.tipts - df.groupby(pk).tipts.shift(1)).dt.total_seconds() / 86400
    ret = miss >= 1
    rid = ret.astype(int).groupby(pk).cumsum()
    has = rid > 0
    df['b_n'] = np.where(has, (df.groupby([pk, rid]).cumcount() + 1).clip(upper=10), 0.0)
    df['b_miss'] = np.where(has, miss.where(ret).groupby(pk).ffill(), 0.0)
    df['b_days'] = np.where(has, days.where(ret).groupby(pk).ffill(), 0.0)
    A = L[L.l_grp > 0].merge(tg[['gid', 'team', 'season', 'tgn']], on='gid')
    r = df[ret][['pid', 'season', 'team', 'tgn', 'gid']].rename(columns={'tgn': 'r_tgn', 'gid': 'r_gid'})
    r['lo'] = r.r_tgn - miss[ret].values - 1
    A = A.merge(r, on=['pid', 'season', 'team'])
    A = A[(A.tgn >= A.lo) & (A.tgn <= A.r_tgn)].sort_values('tgn').drop_duplicates(['pid', 'r_gid'], keep='last')
    df = df.merge(A[['pid', 'r_gid', 'l_grp']].rename(columns={'r_gid': 'gid', 'l_grp': '_bg'}), on=['pid', 'gid'], how='left')
    bg = df._bg.where(ret.values, np.nan)
    bg = bg.where(~(ret.values & bg.isna()), 0.0)
    df['b_grp'] = np.where(has, bg.groupby(pk).ffill(), 0.0)
    df['min_l1r'] = (df.groupby(k)['min'].shift(1) / df.min_szn).clip(upper=3)
    return df.drop(columns=['_bg', 'l_st', 'l_grp', 'tgn'])


# who is out, not just how much (Dec 22, 2026). Three sets of columns, each
# tested on its own against the ladders' gate (build/nba_refit.py WHO):
#   ROLE  what the men out do: the assists, rebounds, threes and starts
#         missing, the minutes missing at guard, forward and center and at
#         this man's own position, the biggest single scorer and passer out,
#         and how much of it is new (a man who played one of the club's last
#         two games: the others' recent form already shows the rest)
#   OPP   the same for the club he plays against
#   LIST  the league's report as listed, between in and out: every listed
#         man's points and minutes weighted by how often that listing sat
#         (SIT), the points listed Questionable or Doubtful, and this man's
#         own listing
# A man who sat by coach's decision is not an absence here.
# how often a listing sat that night, 2019-20 to 2024-25 (data/nba_inj_hist against the box):
# Out 3,224 of 3,365, Doubtful 280 of 314, Questionable 1,635 of 6,060, Probable 235 of 3,355
SIT = {"Out": 0.96, "Doubtful": 0.89, "Questionable": 0.27, "Probable": 0.07}
OWN = {"Probable": 1, "Questionable": 2, "Doubtful": 3}
ROLE = ['o_ast', 'o_reb', 'o_tpm', 'o_st', 'o_min_G', 'o_min_F', 'o_min_C', 'o_min_same', 'o_max_pts', 'o_max_ast', 'n_pts', 'n_ast', 'n_reb', 'n_min']
OPP = ['x_out_pts', 'x_out_min', 'x_o_reb', 'x_o_ast', 'x_o_st', 'x_o_min_G', 'x_o_min_F', 'x_o_min_C', 'x_n_pts', 'x_n_min']
LIST = ['e_pts', 'e_min', 'q_pts', 'x_e_pts', 'x_q_pts', 'own_st']


def who_out(df, o, gs, inj, pos):
    """ROLE, OPP and LIST for every line of the player table"""
    P3 = lambda p: (str(pos.get(p) or 'F')[-1:] if str(pos.get(p) or 'F')[-1:] in 'GFC' else 'F')
    hist = df[df.pts.notna()].sort_values('tipts')
    k = hist.pid + '_' + hist.season.astype(str)
    aft = hist[['pid', 'season', 'tipts']].rename(columns={'season': 'c_season', 'tipts': 'c_last'})
    aft['tipts'] = hist.tipts
    for s in ('pts', 'reb', 'ast', 'tpm', 'min', 'starter'):
        aft['c_' + s] = hist.groupby(k)[s].expanding().mean().reset_index(level=0, drop=True)
    g = gs[['gid', 'season', 'tip']].copy()
    g['tipts'] = pd.to_datetime(g.tip, utc=True)
    # each club's game before last, to say whether an absence is new
    tg = pd.concat([gs.assign(team=gs.away), gs.assign(team=gs.home)])[['gid', 'season', 'team', 'tip']]
    tg['tipts'] = pd.to_datetime(tg.tip, utc=True)
    tg = tg.sort_values('tipts')
    tg['prev2'] = tg.groupby(['team', 'season']).tipts.shift(2)
    tg['prev1'] = tg.groupby(['team', 'season']).tipts.shift(1)
    tg['prev2'] = tg.prev2.fillna(tg.prev1)
    # the men to weigh: who did not play, and who the report lists. The box's own did-not-play list misses
    # most men left off the bench, so an absence is also any man of the club's rotation (10+ minutes a game
    # this season, his last game for this club and inside 60 days) with no line in this game
    o = o[~o.reason.fillna('').str.upper().str.contains("COACH")][['gid', 'pid', 'team']].drop_duplicates(['gid', 'pid'])
    men = hist[['pid', 'team', 'season']].drop_duplicates()
    R_ = tg[['gid', 'team', 'season', 'tipts']].merge(men, on=['team', 'season'])
    R_ = R_.merge(df[['gid', 'pid']].assign(here=1), on=['gid', 'pid'], how='left')
    R_ = R_[R_.here.isna()].sort_values('tipts')
    last = hist[['pid', 'tipts', 'team', 'season']].rename(columns={'team': 'l_team', 'season': 'l_season'}).assign(l_tip=hist.tipts)
    R_ = pd.merge_asof(R_, last.sort_values('tipts'), on='tipts', by='pid', allow_exact_matches=False)
    R_ = pd.merge_asof(R_, aft.sort_values('tipts')[['pid', 'tipts', 'c_min']], on='tipts', by='pid', allow_exact_matches=False)
    R_ = R_[(R_.l_team == R_.team) & (R_.l_season == R_.season) & (R_.c_min >= 10) & ((R_.tipts - R_.l_tip) <= pd.Timedelta(days=60))]
    o = pd.concat([o, R_[['gid', 'pid', 'team']]]).drop_duplicates(['gid', 'pid']).assign(sat=1.0)
    lst = pd.DataFrame([(gid, p, v[0]) for gid, m in inj.items() for p, v in m.items() if v and v[0] in SIT], columns=['gid', 'pid', 'st'])
    lst = lst.merge(pd.concat([df[['gid', 'pid', 'team']], o[['gid', 'pid', 'team']]]).drop_duplicates(['gid', 'pid']), on=['gid', 'pid'])
    C = o.merge(lst, on=['gid', 'pid', 'team'], how='outer')
    C['sat'] = C.sat.fillna(0.0)
    C = C.merge(g[['gid', 'season', 'tipts']], on='gid').sort_values('tipts')
    C = pd.merge_asof(C, aft.sort_values('tipts'), on='tipts', by='pid', allow_exact_matches=False)
    C = C[C.c_pts.notna()].merge(tg[['gid', 'team', 'prev2']], on=['gid', 'team'], how='left')
    C['new'] = ((C.c_season == C.season) & C.prev2.notna() & (C.c_last >= C.prev2)).astype(float)
    C['p3'] = C.pid.map(P3)
    C['w'] = C.st.map(SIT).fillna(0.0)
    C['unsure'] = C.st.isin(["Questionable", "Doubtful"]).astype(float)
    S = C[C.sat == 1]
    A = pd.DataFrame(index=pd.MultiIndex.from_frame(pd.concat([df[['gid', 'team']], C[['gid', 'team']]]).drop_duplicates()))
    grp = lambda X, col, how='sum': getattr(X.groupby(['gid', 'team'])[col], how)()
    A['o_ast'], A['o_reb'], A['o_tpm'], A['o_st'] = grp(S, 'c_ast'), grp(S, 'c_reb'), grp(S, 'c_tpm'), grp(S, 'c_starter')
    for p3 in 'GFC':
        A['o_min_' + p3] = grp(S[S.p3 == p3], 'c_min')
    A['o_max_pts'], A['o_max_ast'] = grp(S, 'c_pts', 'max'), grp(S, 'c_ast', 'max')
    N = S[S.new == 1]
    A['n_pts'], A['n_ast'], A['n_reb'], A['n_min'] = grp(N, 'c_pts'), grp(N, 'c_ast'), grp(N, 'c_reb'), grp(N, 'c_min')
    E = C[C.w > 0]
    A['e_pts'] = (E.c_pts * E.w).groupby([E.gid, E.team]).sum()
    A['e_min'] = (E.c_min * E.w).groupby([E.gid, E.team]).sum()
    A['q_pts'] = grp(C[C.unsure == 1], 'c_pts')
    A = A.fillna(0.0).reset_index()
    df = df.merge(A, on=['gid', 'team'], how='left')
    X = A.rename(columns={'team': 'opp', **{c: 'x_' + c for c in A.columns if c not in ('gid', 'team')}})
    df = df.merge(X[['gid', 'opp', 'x_o_reb', 'x_o_ast', 'x_o_st', 'x_o_min_G', 'x_o_min_F', 'x_o_min_C', 'x_n_pts', 'x_n_min', 'x_e_pts', 'x_q_pts']], on=['gid', 'opp'], how='left')
    xo = df.groupby(['gid', 'team'])[['out_pts', 'out_min']].max().reset_index().rename(columns={'team': 'opp', 'out_pts': 'x_out_pts', 'out_min': 'x_out_min'})
    df = df.merge(xo, on=['gid', 'opp'], how='left')
    p3 = df.pid.map(P3)
    df['o_min_same'] = np.where(p3 == 'G', df.o_min_G, np.where(p3 == 'C', df.o_min_C, df.o_min_F))
    own = lst.assign(own_st=lst.st.map(OWN).fillna(0.0))[['gid', 'pid', 'own_st']]
    df = df.merge(own, on=['gid', 'pid'], how='left')
    df[ROLE + OPP + LIST] = df[ROLE + OPP + LIST].fillna(0.0)
    return df, S[['gid', 'pid', 'team', 'tipts', 'c_min']]


# The model's number, made honest rung by rung (Dec 22, 2026). One calibration for a whole ladder was right
# on the whole (a 60 hit 63) and wrong by where the rung sits against DraftKings' main line: across the
# walk-forward season a rung AT the line that the model called 60-75 hit 52-56, a rung just over it called
# 45-60 hit 39-47, and rungs well under it hit 5-15 points more than said. So a ladder's calibrator is now
# {"iso": the whole-ladder one, "edge": CAL_EDGE, "ab": {group: [a, b]}}: for each group of rungs (well
# under, under, at, just over, well over the line) the chance is 1 / (1 + exp(-(a * logit(raw) + b))),
# fitted on the same held-out fifth; a group with too few rows there keeps the whole-ladder one.
# build/nba_refit.py cal_fit() makes it; an older model's bare calibrator still reads.
# The rung one under the man's main line is its own group (Dec 22, 2026). It sat with the rung two under,
# and its TAKEs said 72.6 and hit 69.0 over both seasons (16,069-7,204, rebounds and assists); on its own
# they say 70.8 and hit 70.0, the calls that were overstated moving down to LEAN.
CAL_EDGE = [-3.0, -1.5, -0.5, 0.5, 3.0]
# what a one-way ladder price at the main rung carries over the main line's own lean with the hold taken
# out (3,748 man-markets on the board's ladders against the closing two-way line, Dec 16-21, 2026; sd .0085)
LEAN_HOLD = 0.0326
LEAN = ['pm', 'dk_imp']        # which way DraftKings leans his main line, and what that says of each rung


def _lg(p):
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def cal_q(cal, raw, off=None, imp=None):
    """the model's number, calibrated. With "ab2" (the lean kept, Dec 22, 2026) the last step reads the
       model's number and the rung's own lean together, rung group by rung group."""
    raw = np.asarray(raw, float)
    if not isinstance(cal, dict):
        return cal.predict(raw)
    q = cal["iso"].predict(raw)
    if off is None:
        return q
    g = np.searchsorted(cal["edge"], np.asarray(off, float), side='left')
    x = _lg(raw)
    if cal.get("ab2") and imp is not None:
        z = _lg(imp)
        a, b, c = cal["ab2"]["pool"]
        q = 1 / (1 + np.exp(-(a * x + b * z + c)))
        for k, v in cal["ab2"].items():
            if k == "pool":
                continue
            w = g == int(k)
            if w.any():
                a, b, c = v
                q[w] = 1 / (1 + np.exp(-(a * x[w] + b * z[w] + c)))
        return q
    for k, (a, b) in (cal.get("ab") or {}).items():
        w = g == int(k)
        if w.any():
            q[w] = 1 / (1 + np.exp(-(a * x[w] + b)))
    return q


def mainline(pts):
    """DraftKings' main line and which way it leans, off the ladder on the card: (line, pm).

       The ladder carries the main line's over as one of its rungs, and it is the rung priced nearest
       even. On Dec 16-21, 2026 (3,748 man-markets, the board's ladders against the closing two-way line)
       that rung was the real main line 81.4% of the time; the curve fitted through the whole ladder
       (fitline, the rule until Dec 22, 2026) landed within half a point of it 31.8% of the time, so the
       model, which learned from the real line, was being handed another number. pm is that rung's
       chance with the hold taken out (LEAN_HOLD). A ladder with no rung near even keeps the fitted line
       and has no lean."""
    N0, p0 = min(pts, key=lambda x: abs(x[1] - LEAN_HOLD - 0.5))
    if abs(p0 - LEAN_HOLD - 0.5) <= 0.12:
        return N0 - 0.5, float(p0 - LEAN_HOLD)
    return fitline(pts), np.nan


def fitline(pts):
    pts = sorted(pts)
    N = np.array([p[0] for p in pts], float)
    q = np.log(np.clip([p[1] for p in pts], 1e-4, 1 - 1e-4) / (1 - np.clip([p[1] for p in pts], 1e-4, 1 - 1e-4)))
    if len(N) < 2:
        return N[0] - 0.5 if q[0] < 0 else N[0] + 0.5
    a, b = np.polyfit(N, q, 1)
    return float(-b / a) - 0.5


def rate(mask, ok, minn):
    return np.full(ok.shape[1], np.nan) if mask.sum() < minn else ok[mask].mean(0)


def prop_rows(pg, tonight_pg, ladders, M):
    """one feature row per (man, market, rung) tonight"""
    hist = pg[pg.pts.notna()].sort_values('tip')
    hist = hist.assign(oconf=np.where(hist.opp.isin(CONFE), 'E', 'W'), odiv=hist.opp.map(DIV))
    logs = {p: g for p, g in hist.groupby('pid')}
    pos = {}
    for y in (2026, 2027):
        for gid, g in jl("data", "nba_box", "%d.json" % y).items():
            for r in g[5]:
                pos[r[0]] = r[2] or 'F'
    x = hist[(hist.season == 2027) & (hist['min'] >= 15)].copy()
    x['pos'] = x.pid.map(lambda p: pos.get(p, 'F'))
    for s in S:
        x[s] = x[s] / x['min'] * 36
    al = x.groupby(['opp', 'pos'])[S].mean()
    RK = {s: al[s].groupby(level='pos').rank(ascending=False) for s in S}
    tn = tonight_pg.set_index('pid')
    out = []
    for (pid, m), lad in ladders.items():
        if pid not in tn.index or pid not in logs or m not in M:
            continue
        r = tn.loc[pid]
        if isinstance(r, pd.DataFrame):
            r = r.iloc[0]
        g = logs[pid]
        i = int(np.searchsorted(g.tip.values, r.tip))
        if i < 5:
            continue
        Ns = np.array(sorted(lad), float)
        line, pm = mainline([(n, p) for n, p in lad.items()])
        v = g[m].values[:i]
        ok = (v[:, None] >= Ns[None, :]).astype(float)
        cur = g.season.values[:i] == r.season
        st = []
        for k in range(len(Ns)):
            nz = np.where(ok[::-1, k] == 0)[0]
            st.append(nz[0] if len(nz) else len(v))
        opp = r.opp
        oc = 'E' if opp in CONFE else 'W'
        df = pd.DataFrame(dict(
            s_szn=rate(cur, ok, 5), s_l10=ok[-10:].mean(0), s_ls=rate(g.season.values[:i] == r.season - 1, ok, 10),
            s_home=rate(cur & (g.home.values[:i] == r.home), ok, 5), s_opp=rate(g.opp.values[:i] == opp, ok, 3),
            s_conf=rate(cur & (g.oconf.values[:i] == oc), ok, 5), s_div=rate(cur & (g.odiv.values[:i] == DIV.get(opp)), ok, 3),
            s_streak=np.array(st, float), N=Ns, off=Ns - (line + 0.5)))
        df['line'] = line
        df['pm'] = pm
        df['dk_imp'] = np.array([lad[int(n)] for n in Ns], float)       # the rung's own price, as a chance
        df['home'] = r.home
        df['grade'] = RK[m].get((opp, pos.get(pid, 'F')), np.nan)
        for c in ['min_l5', 'min_szn', 'st_l5', 'out_pts', 'rest', 'gp'] + ROLE + OPP + LIST + TY_OWN + TY_OUT + INJ:
            df[c] = r[c]
        ctx = pd.DataFrame([r] * len(Ns)).reset_index(drop=True)
        ctx.index = df.index
        df['p'] = M[m]['box'].predict_proba(box_x(ctx, m, Ns))[:, 1]
        df['pid'] = pid
        df['mkt'] = m
        out.append(df)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def team_table(pg):
    """the team-game table of shfacts/model/ml.py, the box-only columns"""
    g = pg.groupby(['gid', 'team']).agg(season=('season', 'first'), date=('date', 'first'), tip=('tip', 'first'), opp=('opp', 'first'),
                                        home=('home', 'first'), pts=('pts', lambda x: x.sum(min_count=1)), out_pts=('out_pts', 'max'),
                                        out_min=('out_min', 'max')).reset_index()
    top5 = pg.sort_values('min_l5', ascending=False).groupby(['gid', 'team']).head(5).groupby(['gid', 'team']).agg(st5_pts=('pts_szn', 'sum'), st5_min=('min_l5', 'sum'))
    dep = pg[pg.min_l5 >= 10].groupby(['gid', 'team']).agg(rot_n=('pid', 'size'), rot_pts=('pts_szn', 'sum'))
    g = g.join(top5, on=['gid', 'team']).join(dep, on=['gid', 'team'])
    o = g[['gid', 'team', 'pts']].rename(columns={'team': 'opp', 'pts': 'opts'})
    g = g.merge(o, on=['gid', 'opp'], how='left')
    g['mar'] = g.pts - g.opts
    g['win'] = (g.mar > 0).astype(float)
    g.loc[g.pts.isna(), ['mar', 'win']] = np.nan
    g = g.sort_values('tip').reset_index(drop=True)
    k = g.team + g.season.astype(str)
    g['m_szn'] = g.groupby(k).mar.transform(lambda x: x.shift(1).expanding().mean())
    g['w_szn'] = g.groupby(k).win.transform(lambda x: x.shift(1).expanding().mean())
    g['m_l10'] = g.groupby(k).mar.transform(lambda x: x.shift(1).rolling(10, min_periods=3).mean())
    g['w_l10'] = g.groupby(k).win.transform(lambda x: x.shift(1).rolling(10, min_periods=3).mean())
    g['m_l3'] = g.groupby(k).mar.transform(lambda x: x.shift(1).rolling(3, min_periods=1).mean())
    g['gp'] = g.groupby(k).cumcount()
    kh = k + g.home.astype(str)
    g['m_venue'] = g.groupby(kh).mar.transform(lambda x: x.shift(1).expanding().mean())
    g['w_venue'] = g.groupby(kh).win.transform(lambda x: x.shift(1).expanding().mean())
    t = pd.to_datetime(g.tip, utc=True)
    g['rest'] = (t - t.groupby(k).shift(1)).dt.total_seconds() / 86400
    g['b2b'] = (g.rest < 1.6).astype(float)
    g['g7'] = [((t[(k == kk)] > (tt - pd.Timedelta(days=7))) & (t[(k == kk)] < tt)).sum() for kk, tt in zip(k, t)]
    g['strk'] = g.groupby(k).win.transform(lambda x: x.shift(1).rolling(5, min_periods=1).sum())
    g['m_prev'] = g.team.map(g[g.season == 2026].groupby('team').mar.mean())
    return g


ML_TF = ['out_pts', 'out_min', 'st5_pts', 'st5_min', 'rot_n', 'rot_pts', 'm_szn', 'w_szn', 'm_l10', 'w_l10', 'm_l3', 'gp', 'm_venue', 'w_venue',
         'rest', 'b2b', 'g7', 'strk', 'm_prev']


def ml_rows(g, tonight_gids):
    S_ = g[['gid', 'team', 'opp', 'season', 'date', 'home'] + ML_TF]
    X = S_.merge(S_[['gid', 'team'] + ML_TF].rename(columns={'team': 'opp', **{c: 'o_' + c for c in ML_TF}}), on=['gid', 'opp'])
    for c in ['m_szn', 'm_l10', 'out_pts', 'st5_pts', 'rest', 'w_venue']:
        X['d_' + c] = X[c] - X['o_' + c]
    return X[X.gid.isin(tonight_gids)]


def ml_pair(raw):
    """one game's two chances from the model's two reads of it (the home
       row and the away row, each scored on its own). The calibration step
       is a staircase fitted on a few hundred games: it flattened most
       games onto the same step (57.8 / 42.2 on eight of eleven, Dec 21,
       2026) and put both clubs on one step in 143 of 1,109 walked games,
       where the old tie rule (the road club) won 64 and the model's own
       uncalibrated order 77. So the side and the number come from the two
       reads before that step, averaged, and they add to 100. The stepped
       numbers stay beside them ("mlc") for the TAKE test only."""
    if len(raw) != 2:
        return {w: round(100 * q, 1) for w, q in raw.items()}
    h = (raw["home"] + 1 - raw["away"]) / 2
    h = round(100 * h, 1)
    return {"away": round(100 - h, 1), "home": h}


def word(q, lo=45, hi=65):
    return "take" if q >= hi else "lean" if q >= lo else "pass"


def run():
    cards = (jl("site", "nba_cards.json").get("games") or {})
    news = (jl("data", "nba_news.json").get("men") or {})
    outs_now = {p for p, v in news.items() if v.get("st") == "out"}
    now = dt.datetime.now(dt.timezone.utc)
    tonight = []
    for gid, G in cards.items():
        w = G.get("when")
        if not w:
            continue
        t = pd.Timestamp(w)
        if not (now - pd.Timedelta(hours=1) < t < now + pd.Timedelta(days=3)):
            continue
        date = t.tz_convert('US/Eastern').strftime('%Y-%m-%d')
        tonight.append((str(gid), w, date, G["away"]["ab"], G["home"]["ab"]))
    if not tonight:
        print("nba_calls: no game to come")
        return {}
    M = pickle.load(open(model_path(), "rb"))
    # each man's listing with the part it names (the news' own group; inj_detail reads either that or the report's words)
    pg, gs = build_pg(tonight, outs_now, status_now={p: (v.get("st"), v.get("grp") if v.get("grp") not in (None, "none") else "") for p, v in news.items()})
    tpg = pg[pg.gid.isin(['T' + t[0] for t in tonight])]
    # every rung on the card, by man and market
    lads, owner = {}, {}
    for gid, *_ in tonight:
        for side in ("away", "home"):
            for pl in nba_men.called(gid, cards[gid], side):     # the card's five and every other priced man
                for k in S:
                    dk = (pl.get("dk") or {}).get(k) or {}
                    lad = {int(v): imp(s[0]) for v, s in dk.items() if s and s[0]}
                    if lad:
                        lads[(str(pl["id"]), k)] = lad
                        owner[str(pl["id"])] = gid
    R = prop_rows(pg, tpg, lads, M["props"])
    out = {gid: {"ml": {}, "props": {}} for gid, *_ in tonight}
    if len(R):
        for m in S:
            r = R[R.mkt == m]
            if not len(r):
                continue
            c, iso, Fm = M["props"][m]["model"]
            q = cal_q(iso, c.predict_proba(r[Fm].astype(float))[:, 1], r.off.values, r.dk_imp.values)
            R.loc[r.index, 'q'] = q
            for pid, n, qq in zip(r.pid, r.N, q):
                out[owner[pid]]["props"].setdefault(pid, {}).setdefault(m, {})[str(int(n))] = round(100 * float(qq), 1)
    # moneyline
    g = team_table(pg)
    X = ml_rows(g, ['T' + t[0] for t in tonight])
    X = X.assign(game=X.gid.str[1:])
    mh = M["ml"]
    Fm = mh["feats"]
    mlx = {}
    for gid, grp in X.groupby("game"):
        raw, cal = {}, {}
        for _, r in grp.iterrows():
            if r.gp < 3 or r.o_gp < 3:
                continue
            x = pd.DataFrame([r]).reindex(columns=Fm).astype(float)
            q = float(((mh["hgb"].predict_proba(x)[:, 1] + mh["lr"].predict_proba(x)[:, 1]) / 2)[0])
            w = "home" if r.home == 1 else "away"
            raw[w] = q
            cal[w] = round(100 * float(mh["iso"].predict([q])[0]), 1)
            mlx[(gid, w)] = {"ml_" + f: float(r[f]) for f in Fm}
        out[gid]["ml"] = ml_pair(raw)
        if len(cal) == 2:
            out[gid]["mlc"] = cal
    more = M.get("more")
    if more is None:
        try:
            more = pickle.load(open(os.path.join(D, "data", "models", "nba_more.pkl"), "rb"))
        except OSError:
            more = None
    if more:
        score_more(out, cards, tonight, pg, tpg, more)
    try:
        loop_keep(R, out, cards, tonight, owner, mlx)
    except Exception as e:      # the loop's copy never stops the calls
        print("nba_calls: the loop's rows not kept:", type(e).__name__, str(e)[:160])
    # which model made these: its fit, how many columns each ladder reads, and whether the pairs came with it
    stamp = {"fit": M.get("fit"), "cols": {m: len(M["props"][m]["model"][2]) for m in S if m in M["props"]},
             "cal": sorted(m for m in S if isinstance(M["props"].get(m, {}).get("model", [0, 0])[1], dict)), "pairs": bool(M.get("more"))}
    return {"at": now.strftime("%Y-%m-%dT%H:%MZ"), "model": stamp, "games": out}


def american(o):
    try:
        return int(str(o).replace("\u2212", "-").replace("+", ""))
    except (TypeError, ValueError):
        return None


def loop_keep(R, out, cards, tonight, owner, mlx):
    """tonight's calls exactly as scored, for the nightly loop (build/nba_loop.py): one row a priced call with
       its number (q, a chance), its price and the price's id, and every column the model read, so the loop
       can grade it after the horn and keep the record of every situation it sat in. Rungs of a ladder, the
       moneyline's side, each man of a head to head and each rung of the points together. Written to
       data/nba_loop/now.parquet, which is not kept in the repo: the loop keeps a game's rows once it is
       about to tip."""
    info = {gid: (w, date, a, h) for gid, w, date, a, h in tonight}
    rows = []
    px, who = {}, {}
    for gid in info:
        for side in ("away", "home"):
            for pl in nba_men.called(gid, cards[gid], side):
                pid = str(pl["id"])
                # a man is scored in one game (owner); his club plays again inside the three days, on the other
                # side of the card, and that card must not name his side (Dec 22, 2026: a home man's reason
                # named the visitors as his club)
                if pid in who and owner.get(pid) != gid:
                    continue
                who[pid] = (pl.get("name") or "", side)
                for k in S:
                    for v, s in ((pl.get("dk") or {}).get(k) or {}).items():
                        if s and s[0]:
                            px[(pid, k, int(v))] = (american(s[0]), s[1] if len(s) > 1 else "")
    L = None
    if len(R) and 'q' in R:
        L = R[R.q.notna()].copy()
        L['gid'] = L.pid.map(owner)
        L['price'] = [(px.get((p, m, int(n))) or (None, ""))[0] for p, m, n in zip(L.pid, L.mkt, L.N)]
        L['oid'] = [(px.get((p, m, int(n))) or (None, ""))[1] for p, m, n in zip(L.pid, L.mkt, L.N)]
        L['name'] = [who.get(p, ("", ""))[0] for p in L.pid]
        side = [who.get(p, ("", "away"))[1] for p in L.pid]
        L['club'] = [info[g][2 if sd == "away" else 3] for g, sd in zip(L.gid, side)]
        L['opp'] = [info[g][3 if sd == "away" else 2] for g, sd in zip(L.gid, side)]
        # who guards him (build/nba_match.py, off NBA.com's matchup record in data/nba_com.db)
        try:
            MU = json.load(open(os.path.join(D, "data", "nba_match", "now.json")))
        except (OSError, ValueError):
            MU = {}
        for c in sorted({k for v in MU.values() for k in v}):
            L[c] = [(MU.get(p) or {}).get(c) for p in L.pid]
            if c != "mu_who":
                L[c] = pd.to_numeric(L[c], errors="coerce")
    try:
        days = json.load(open(os.path.join(D, "site", "nba.json"))).get("days") or {}
    except (OSError, ValueError):
        days = {}
    mlp = {str(r[0]): {"away": (r[5][4], r[5][5]), "home": (r[6][4], r[6][5])} for d in days.values() for r in d}
    for gid, G in out.items():
        w, date, a, h = info[gid]
        mq = G.get("ml") or {}
        if len(mq) == 2 and gid in mlp:
            ms = "home" if mq["home"] > mq["away"] else "away"
            o, oid = mlp[gid][ms]
            if american(o) is not None:
                rows.append(dict({"gid": gid, "mkt": "ml", "pid": a if ms == "away" else h, "N": 0.0, "q": mq[ms] / 100.0, "price": american(o), "oid": oid,
                                  "dk_imp": imp(o), "name": a if ms == "away" else h, "club": a if ms == "away" else h, "opp": h if ms == "away" else a,
                                  "home": float(ms == "home")}, **mlx.get((gid, ms), {})))
        HQ = G.get("h2h") or {}
        pairs = {}
        for x in cards[gid].get("h2h") or []:
            pairs.setdefault(x["m"], []).append(x)
        for two in pairs.values():
            if len(two) != 2:
                continue
            for i, x in enumerate(two):
                q, k = HQ.get(x["sel"]), re.sub(r"^Most | H2H.*$", "", x.get("type") or "").strip().lower()
                k = {"points": "pts", "rebounds": "reb", "assists": "ast", "three pointers": "tpm", "threes": "tpm", "blocks": "blk"}.get(k)
                if q is None or k is None or american(x.get("odds")) is None:
                    continue
                rows.append({"gid": gid, "mkt": "h2h_" + k, "pid": "%s|%s" % (x["pid"], two[1 - i]["pid"]), "N": 0.0, "q": q / 100.0, "price": american(x["odds"]),
                             "oid": x["sel"], "dk_imp": imp(x["odds"]), "name": who.get(str(x["pid"]), ("", ""))[0]})
        for cb in cards[gid].get("combo") or []:
            tq = (G.get("tog") or {}).get("%s|%s" % (cb.get("a"), cb.get("b"))) or {}
            for v, s in (cb.get("ln") or {}).items():
                if tq.get(str(v)) is None or not s or american(s[0]) is None:
                    continue
                rows.append({"gid": gid, "mkt": "tog", "pid": "%s|%s" % (cb["a"], cb["b"]), "N": float(v), "q": tq[str(v)] / 100.0, "price": american(s[0]),
                             "oid": s[1] if len(s) > 1 else "", "dk_imp": imp(s[0]),
                             "name": "%s + %s" % (who.get(str(cb["a"]), ("", ""))[0], who.get(str(cb["b"]), ("", ""))[0])})
    T = pd.concat([x for x in (L, pd.DataFrame(rows) if rows else None) if x is not None and len(x)], ignore_index=True) if (rows or L is not None) else pd.DataFrame()
    if not len(T):
        return
    T['date'] = [info[g][1] for g in T.gid]
    T['tip'] = [info[g][0] for g in T.gid]
    T = T[T.price.notna()]
    for c in T.columns:
        if T[c].dtype == 'float64':
            T[c] = T[c].astype('float32')
    os.makedirs(os.path.join(D, "data", "nba_loop"), exist_ok=True)
    T.to_parquet(os.path.join(D, "data", "nba_loop", "now.parquet"), index=False)


def score_more(out, cards, tonight, pg, tpg, more):
    """head to head and points together (build/nba_more.py), for the markets
       whose gate passed at the last fit: {"h2h": {selection: q}} with a
       pair's two numbers adding to 100, {"tog": {"a|b": {rung: q}}}. A pair
       with a man out, unseen, or short of NM.NEED games gets no number and
       keeps the old rule on the ticket."""
    import nba_more as NM
    L = NM.logs_of(pg)
    T = {(r.gid, r.pid): r for r in NM.rows_of(tpg)}

    def man(gid, pid, need):
        r = T.get(('T' + gid, str(pid)))
        return r if r is not None and str(pid) in L and r.gp >= need else None
    A, B, who = {}, {}, {}
    tog = more.get("tog")
    for gid, *_ in tonight:
        G = cards[gid]
        pairs = {}
        for h in G.get("h2h") or []:
            pairs.setdefault(h["m"], []).append(h)
        for two in pairs.values():
            k = NM.kind(two[0].get("type")) if len(two) == 2 else None
            if k not in (more.get("h2h") or {}):
                continue
            ra, rb = man(gid, two[0]["pid"], NM.NEED[k]), man(gid, two[1]["pid"], NM.NEED[k])
            if ra is None or rb is None:
                continue
            A.setdefault(k, []).append(NM.h2h_row(ra, rb, L[ra.pid], L[rb.pid], k))
            B.setdefault(k, []).append(NM.h2h_row(rb, ra, L[rb.pid], L[ra.pid], k))
            who.setdefault(k, []).append((gid, two[0]["sel"], two[1]["sel"]))
        for cb in (G.get("combo") or []) if tog else []:
            if cb.get("k") != "pts" or not cb.get("ln"):
                continue
            ra, rb = man(gid, cb["a"], NM.NEED["tog"]), man(gid, cb["b"], NM.NEED["tog"])
            if ra is None or rb is None:
                continue
            Ns = sorted(int(v) for v in cb["ln"])
            c, iso, Fm = tog
            q = iso.predict(c.predict_proba(NM.stack([NM.tog_rows(ra, rb, L[ra.pid], L[rb.pid], Ns)])[Fm].astype(float))[:, 1])
            out[gid].setdefault("tog", {})["%s|%s" % (cb["a"], cb["b"])] = {str(n): round(100 * float(x), 1) for n, x in zip(Ns, q)}
    for k, rows in A.items():
        c, Fm = more["h2h"][k]
        q = NM.sym(c, pd.DataFrame(rows + B[k]), Fm)
        for (gid, sa, sb), x in zip(who[k], q):
            x = round(100 * float(x), 1)
            out[gid].setdefault("h2h", {}).update({sa: x, sb: round(100 - x, 1)})


if __name__ == "__main__":
    res = run()
    if res:
        json.dump(res, open(os.path.join(D, "data", "nba_calls.json"), "w"), separators=(",", ":"))
        n = sum(len(v["props"]) for v in res["games"].values())
        print("nba_calls: %d games, %d men, ml %d, h2h sides %d, together pairs %d" % (
            len(res["games"]), n, sum(1 for v in res["games"].values() if v["ml"]),
            sum(len(v.get("h2h") or {}) for v in res["games"].values()), sum(len(v.get("tog") or {}) for v in res["games"].values())))
