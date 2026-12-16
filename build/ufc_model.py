"""The UFC model, rebuilt and held against the closing line (Jose, Dec 16,
   2026: the old read was 46-41, "one that's way better"). The bar is the
   close, not 50%: a read that only finds the favorite is the market with
   extra steps.

   What it reads, for every men's bout, from what was known the morning of
   the fight (data/ufc_hist/bouts.parquet and extra.parquet, both built by
   build/ufc_reads.py with nothing after the bout in them):

     each man   age, reach, height, UFC rating (Elo), strikes landed and
                absorbed a minute, accuracy, takedowns and takedown defense,
                control, knockdowns landed and taken, submission attempts,
                round 1 and late-round margins, UFC minutes and fights, form,
                layoff, pro record and how his wins and losses came (KO, SUB,
                decision), how often he has been stopped
     added here the quality of the men he has fought (their rating going in),
                how busy he has been (UFC fights in the last two years), a
                move up or down in weight, a five-round or title bout, the
                weight itself
     the market the closing moneyline (bestfightodds.com, built by
                build/ufc_market.py into data/ufc_hist/market.parquet), its
                vig taken out; and, for the methods, the closing price of
                each man by KO/TKO, by submission and by decision

   The fitted method, one for each question:

     who wins   a logistic regression on the stats, symmetric in the two men
                (the stats read), then a second logistic regression that
                weighs the stats read against the closing line's own chance
                (the blend). The blend is what is used; it is fitted only on
                bouts before the ones it reads.
     how        a multinomial logistic regression for the way the winner wins
                (KO/TKO, SUB, decision), given who wins: P(A by KO) =
                P(A wins) x P(KO | A wins). Then pooled with the method
                prices' own six-way chance (geometric pool, weight fitted on
                the years before the test).

   The test is blind and walk-forward: every quarter from 2016 is read by a
   fit on the bouts before that quarter only. The cut-offs (which variant,
   the pool weight) are chosen on 2021-2023; 2024 to now is the test, read
   once. Against the closing line: log loss and Brier, the hit rate by how
   sure the read is, and a one-unit flat bet at the close by band -- the old
   stats model (build/ufc_reads.py) on the same bouts beside it.

   data/models/ufc_model.json keeps the fit (plain coefficients, run with
   numpy) and the test, and says, market by market, whether a TAKE is
   allowed: only where the test beat the close AND made money on 100+ bets.

       python3 build/ufc_model.py --train     backtest, choose, fit, write the model
       python3 build/ufc_model.py             read the next card (data/ufc_hist/card_rows.parquet)
"""
import datetime as dt
import json
import math
import os
import sys

import numpy as np
import pandas as pd

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
HIST = os.path.join(D, "data", "ufc_hist")
MODEL = os.path.join(D, "data", "models", "ufc_model.json")
READS = os.path.join(D, "data", "ufc_model_reads.json")
CARD = os.path.join(HIST, "card_rows.parquet")
NOW = dt.datetime.now(dt.timezone.utc)

WF_FROM = "2016-01-01"          # the first quarter read blind
VAL = ("2021-01-01", "2024-01-01")
TEST = "2024-01-01"
RESID_C = (0.001, 0.002, 0.005, 0.01)     # how far the stats may move the close (L2, sklearn C); chosen on 2021-23
RESID_BIG = 20.0                # the close's log-odds scaled up so its own weight is barely penalized
MIN_TAKE_N = 100                # bets a band needs before it may say TAKE
EDGES = (0.02, 0.04, 0.07, 0.10)   # the read this far over the price's own %, the TAKE search
LEAN_EDGE = 0.03                # a method LEAN: the read 3+ points over the price
LL_MARGIN = 0.002               # how much lower the moneyline's log loss must be to count as beating the close

WLB = {"Flyweight": 125, "Bantamweight": 135, "Featherweight": 145, "Lightweight": 155, "Welterweight": 170,
       "Middleweight": 185, "Light Heavyweight": 205, "Heavyweight": 265}
METH = ("ko", "sub", "dec")


def logit(p):
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def sig(x):
    return 1 / (1 + np.exp(-np.asarray(x, float)))


def prob(o):
    o = float(o)
    return 100.0 / (o + 100) if o > 0 else -o / (-o + 100.0)


def payout(o):
    o = float(o)
    return o / 100.0 if o > 0 else 100.0 / -o


def mclass(m):
    m = str(m)
    return "ko" if "KO" in m else "sub" if m == "SUB" else "dec" if "DEC" in m else None


# ------------------------------------------------------------- the table
def load():
    B = pd.read_parquet(os.path.join(HIST, "bouts.parquet"))
    E = pd.read_parquet(os.path.join(HIST, "extra.parquet")).drop_duplicates("fight_url")
    F = pd.read_parquet(os.path.join(HIST, "fights.parquet"))[["fight_url", "scheduled_rounds", "title_bout"]]
    X = B.merge(E, on="fight_url", how="left").merge(F, on="fight_url", how="left")
    mp = os.path.join(HIST, "market.parquet")
    if os.path.exists(mp):
        M = pd.read_parquet(mp).drop(columns=["date", "a", "b"], errors="ignore").drop_duplicates("fight_url")
        X = X.merge(M, on="fight_url", how="left")
    X["date"] = pd.to_datetime(X["date"])
    return X.sort_values("date", kind="mergesort").reset_index(drop=True)


def history_feats(X):
    """per side: the rating of the men he has fought, how busy he has been,
       a move in weight -- from the bouts before this one in the table"""
    rows = []
    for i, r in enumerate(X.itertuples(index=False)):
        for s, o in (("a", "b"), ("b", "a")):
            rows.append((getattr(r, s + "_url"), r.date, i, s, getattr(r, o + "_elo"), WLB.get(str(r.wc), np.nan)))
    L = pd.DataFrame(rows, columns=["u", "date", "i", "s", "opp_elo", "lb"]).sort_values(["u", "date", "i"], kind="mergesort")
    out = {}
    for u, g in L.groupby("u", sort=False):
        dates = g.date.values
        oe = g.opp_elo.values.astype(float)
        lb = g.lb.values.astype(float)
        last_lb = np.nan
        for k in range(len(g)):
            prev = slice(max(0, k - 5), k)
            pe = oe[prev]
            pe = pe[~np.isnan(pe)]
            d = dates[k]
            busy = int(((dates[:k] > d - np.timedelta64(730, "D")) & (dates[:k] < d)).sum())
            cur = lb[k]
            move = (cur - last_lb) if not (np.isnan(cur) or np.isnan(last_lb)) else 0.0
            out[(g.i.values[k], g.s.values[k])] = (pe.mean() if len(pe) else np.nan, busy, move)
            if not np.isnan(cur):
                last_lb = cur
    for s in "ab":
        v = [out.get((i, s), (np.nan, 0, 0.0)) for i in range(len(X))]
        X[s + "_oppq"] = [x[0] for x in v]
        X[s + "_busy"] = [x[1] for x in v]
        X[s + "_move"] = [x[2] for x in v]
    X["lb"] = X.wc.map(lambda w: WLB.get(str(w), np.nan))
    X["five"] = (pd.to_numeric(X.get("scheduled_rounds"), errors="coerce").fillna(3) >= 5).astype(float)
    return X


def side(X, s):
    """one man's numbers, smoothed where a count is small"""
    nan = pd.Series(np.nan, index=X.index)
    f = lambda c: pd.to_numeric(X[s + "_" + c], errors="coerce").astype(float) if (s + "_" + c) in X else nan
    w = f("pkow").fillna(0) + f("psubw").fillna(0) + f("pdecw").fillna(0)
    l = f("pkol").fillna(0) + f("psubl").fillna(0) + f("pdecl").fillna(0)
    sm = lambda k, n, prior, m=4.0: (k + prior * m) / (n + m)
    return pd.DataFrame({
        "age": f("age"), "reach": f("reach"), "height": f("height"), "elo": f("elo"),
        "slpm": f("slpm"), "sapm": f("sapm"), "acc": f("acc"), "tdpm": f("tdpm"), "tddef": f("tddef"),
        "ctrl": f("ctrl_share"), "kdpm": f("kdpm"), "kdabs": f("kdabs"), "subpm": f("subpm"),
        "r1": f("r1"), "late": f("late"), "mins": np.log1p(f("ufc_mins").fillna(0)), "n": f("n").fillna(0),
        "streak": f("streak"), "l3": f("l3"), "last_loss": f("last_loss"), "layoff": f("layoff").clip(upper=1500),
        "pro_pct": sm(f("pw").fillna(0), f("pw").fillna(0) + f("pl").fillna(0), 0.75),
        "pro_n": np.log1p(f("pn").fillna(0)), "pstreak": f("pstreak"),
        "ko_w": sm(f("pkow").fillna(0), w, 0.40), "sub_w": sm(f("psubw").fillna(0), w, 0.22), "dec_w": sm(f("pdecw").fillna(0), w, 0.38),
        "ko_l": sm(f("pkol").fillna(0), l, 0.33), "sub_l": sm(f("psubl").fillna(0), l, 0.25), "dec_l": sm(f("pdecl").fillna(0), l, 0.42),
        "stopped": (f("pkod").fillna(f("been_kod")) + f("psubbed").fillna(f("been_subbed"))).clip(upper=8),
        "kod": f("pkod").fillna(f("been_kod")).clip(upper=6),
        "udec": sm(f("u_dec").fillna(0), f("u_n").fillna(0), 0.45), "umins": f("u_mins_mean"),
        "oppq": f("oppq"), "busy": f("busy"), "move": f("move"), "debut": (f("n").fillna(0) == 0).astype(float),
    }, index=X.index)


WIN_COLS = ["age", "reach", "height", "elo", "slpm", "sapm", "acc", "tdpm", "tddef", "ctrl", "kdpm", "kdabs", "subpm", "r1", "late",
            "mins", "n", "streak", "l3", "last_loss", "layoff", "pro_pct", "pro_n", "pstreak", "ko_w", "sub_w", "stopped", "kod",
            "oppq", "busy", "move", "debut"]


def win_feats(X):
    A, B = side(X, "a"), side(X, "b")
    F = pd.DataFrame({c: A[c] - B[c] for c in WIN_COLS}, index=X.index)
    # the matchups the old read found: a striker's output against the other's
    # defense, takedowns against takedown defense, power against a chin
    F["td_vs_def"] = A.tdpm * (1 - B.tddef) - B.tdpm * (1 - A.tddef)
    F["ko_vs_chin"] = A.kdpm.fillna(0) * B.kod - B.kdpm.fillna(0) * A.kod
    F["fin_vs_dur"] = (A.ko_w + A.sub_w) * B.stopped - (B.ko_w + B.sub_w) * A.stopped
    F["strike_diff"] = (A.slpm - A.sapm) - (B.slpm - B.sapm)
    return F


def scale(F, sd=None):
    """standardized without a shift: a diff of zero stays zero (symmetric, no intercept)"""
    if sd is None:
        sd = F.std().replace(0, 1).values
    return F.values / sd, sd


def men(X):
    return ~X.wc.astype(str).str.contains("Women").values


def decided(X):
    return X.winner.isin(["red", "blue"]).values & X.train.astype(bool).values


# the na flags are signed: a missing stat on A's side is not the same as on B's,
# so each flag is A-missing minus B-missing (built here, not in prep)
def na_flags(X):
    out = {}
    for c in ("slpm", "tddef", "r1", "late", "oppq", "elo", "age", "reach", "umins"):
        a = pd.to_numeric(X["a_" + {"umins": "u_mins_mean", "oppq": "oppq"}.get(c, c)], errors="coerce").isna().astype(float)
        b = pd.to_numeric(X["b_" + {"umins": "u_mins_mean", "oppq": "oppq"}.get(c, c)], errors="coerce").isna().astype(float)
        out[c + "_miss"] = a - b
    return pd.DataFrame(out, index=X.index)


def win_matrix(X):
    F = win_feats(X)
    F = pd.concat([F.fillna(0.0), na_flags(X)], axis=1)
    return F


def fit_lr(Z, y, C, sym=True, w=None):
    from sklearn.linear_model import LogisticRegression
    if sym:
        Z2, y2 = np.vstack([Z, -Z]), np.concatenate([y, 1 - y])
        w2 = None if w is None else np.concatenate([w, w])
        m = LogisticRegression(C=C, fit_intercept=False, max_iter=4000).fit(Z2, y2, sample_weight=w2)
    else:
        m = LogisticRegression(C=C, max_iter=4000).fit(Z, y, sample_weight=w)
    return m


def quarters(start, end):
    q = pd.date_range(pd.Timestamp(start), pd.Timestamp(end) + pd.offsets.QuarterBegin(1), freq="QS")
    return list(zip(q[:-1], q[1:]))


# ------------------------------------------------------------- method model
def meth_rows(X, pw):
    """one row per bout from the winner's side (for training) or from each side
       (for reading): the winner's weapons against the loser's leaks"""
    A, B = side(X, "a"), side(X, "b")

    def rows(W, L, p):
        return pd.DataFrame({
            "w_ko": W.ko_w, "w_sub": W.sub_w, "w_dec": W.dec_w, "l_kol": L.ko_l, "l_subl": L.sub_l, "l_decl": L.dec_l,
            "w_kd": W.kdpm.fillna(0), "l_kdabs": L.kdabs.fillna(0), "l_kod": L.kod, "w_subpm": W.subpm.fillna(0),
            "w_td": W.tdpm.fillna(0), "l_tddef": L.tddef.fillna(0.6), "w_slpm": W.slpm.fillna(3.5), "l_sapm": L.sapm.fillna(3.5),
            "w_udec": W.udec, "l_udec": L.udec, "w_umins": W.umins.fillna(10), "l_umins": L.umins.fillna(10),
            "w_age": W.age.fillna(30), "l_age": L.age.fillna(30), "lb": X.lb.fillna(170), "five": X.five,
            "lp": logit(p), "debut_l": L.debut, "debut_w": W.debut,
        }, index=X.index)
    return rows(A, B, pw), rows(B, A, 1 - pw)


def fit_meth(R, y, C=0.3):
    from sklearn.linear_model import LogisticRegression
    mu, sd = R.mean().values, R.std().replace(0, 1).values
    m = LogisticRegression(C=C, max_iter=4000).fit((R.values - mu) / sd, y)
    return dict(coef=m.coef_.tolist(), icpt=m.intercept_.tolist(), classes=[str(c) for c in m.classes_], mu=mu.tolist(), sd=sd.tolist(),
                cols=list(R.columns))


def meth_p(Mm, R):
    Z = (R[Mm["cols"]].values - np.array(Mm["mu"])) / np.array(Mm["sd"])
    s = Z @ np.array(Mm["coef"]).T + np.array(Mm["icpt"])
    s = np.exp(s - s.max(1, keepdims=True))
    P = s / s.sum(1, keepdims=True)
    order = [Mm["classes"].index(k) for k in METH]
    return P[:, order]


# ------------------------------------------------------------- scoring helpers
def ll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def brier(p, y):
    return float(np.mean((p - y) ** 2))


def bands_table(pick_p, won, price, close_p, edges=(0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 1.01)):
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (pick_p >= lo) & (pick_p < hi)
        n = int(m.sum())
        if not n:
            continue
        units = float(np.sum(np.where(won[m] == 1, [payout(o) for o in price[m]], -1.0)))
        out.append(dict(band="%d-%d" % (round(100 * lo), min(100, round(100 * hi))), n=n, won=int(won[m].sum()),
                        hit=round(100 * won[m].mean(), 1), close_said=round(100 * close_p[m].mean(), 1),
                        model_said=round(100 * pick_p[m].mean(), 1), units=round(units, 1), roi=round(100 * units / n, 1)))
    return out


def edge_table(p, won, price, mkt_p, edges=(0.0, 0.02, 0.03, 0.04, 0.07, 0.10, 1.0)):
    """bets where the read is over the price's own %, by how far"""
    gap = p - np.array([prob(o) for o in price])
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (gap >= lo) & (gap < hi)
        n = int(m.sum())
        if not n:
            continue
        units = float(np.sum(np.where(won[m] == 1, [payout(o) for o in price[m]], -1.0)))
        out.append(dict(edge="%d-%d" % (round(100 * lo), round(100 * hi)), n=n, won=int(won[m].sum()), hit=round(100 * won[m].mean(), 1),
                        price_said=round(100 * np.mean([prob(o) for o in price[m]]), 1), model_said=round(100 * p[m].mean(), 1),
                        units=round(units, 1), roi=round(100 * units / n, 1)))
    return out


# ------------------------------------------------------------- the backtest
def old_preds(X, qs):
    """build/ufc_reads.py's stats model (gradient-boosted trees on its own
       features, no odds), refit each quarter the same way, for the same bouts"""
    from sklearn.ensemble import HistGradientBoostingClassifier
    import ufc_reads as UR
    FE = UR.feat(X)
    F = FE.copy()
    for c in FE.columns:
        F[c + "_na"] = F[c].isna().astype(int)
        F[c] = F[c].fillna(0)
    y = X.a_won.values
    out = np.full(len(X), np.nan)
    base = men(X) & decided(X)
    for q0, q1 in qs:
        tr = base & (X.date < q0).values
        te = ((X.date >= q0) & (X.date < q1)).values
        if not te.any():
            continue
        G = F.loc[:, F[tr].std() > 0]
        mu, sd = G[tr].mean(), G[tr].std()
        Z = ((G - mu) / sd).values
        m = HistGradientBoostingClassifier(**UR.GBM).fit(np.vstack([Z[tr], -Z[tr]]), np.concatenate([y[tr], 1 - y[tr]]))
        out[te] = (m.predict_proba(Z[te])[:, 1] + 1 - m.predict_proba(-Z[te])[:, 1]) / 2
    return out


def stats_preds(W, X, qs, C):
    y = X.a_won.values
    out = np.full(len(X), np.nan)
    base = men(X) & decided(X)
    for q0, q1 in qs:
        tr = base & (X.date < q0).values
        te = ((X.date >= q0) & (X.date < q1)).values
        if not te.any():
            continue
        Z, sd = scale(W[tr])
        m = fit_lr(Z, y[tr], C)
        out[te] = m.predict_proba(W[te].values / sd)[:, 1]
    return out


def resid_preds(W, X, qs, C, big=RESID_BIG):
    """the close as the base, the stats allowed to move it: one regression on
       the close's log-odds (barely penalized) and the stats (penalized at C)"""
    y = X.a_won.values
    lc = logit(X.pa_close.values)
    ok = np.isfinite(lc) & men(X) & decided(X)
    out = np.full(len(X), np.nan)
    for q0, q1 in qs:
        tr = ok & (X.date < q0).values
        te = np.isfinite(lc) & ((X.date >= q0) & (X.date < q1)).values
        if not te.any():
            continue
        Z, sd = scale(W[tr])
        m = fit_lr(np.column_stack([big * lc[tr], Z]), y[tr], C)
        out[te] = m.predict_proba(np.column_stack([big * lc[te], W[te].values / sd]))[:, 1]
    return out


def blend_preds(X, ps, qs, cols=("close", "stats"), start="2018-01-01"):
    """the stats read weighed against the close, fitted on earlier out-of-sample reads"""
    y = X.a_won.values
    K = {"close": logit(X.pa_close.values), "stats": logit(ps), "open": logit(X.pa_open.values)}
    Z = np.column_stack([K[c] for c in cols])
    ok = np.isfinite(Z).all(1) & np.isfinite(ps) & men(X) & decided(X)
    out = np.full(len(X), np.nan)
    coefs = {}
    for q0, q1 in qs:
        if q0 < pd.Timestamp(start):
            continue
        tr = ok & (X.date < q0).values
        te = np.isfinite(Z).all(1) & ((X.date >= q0) & (X.date < q1)).values
        if not te.any() or tr.sum() < 300:
            continue
        m = fit_lr(Z[tr], y[tr], 10.0)
        out[te] = m.predict_proba(Z[te])[:, 1]
        coefs[str(q0.date())] = [round(float(c), 3) for c in m.coef_[0]]
    return out, coefs


def summary(name, p, y, mask):
    m = mask & np.isfinite(p)
    return dict(read=name, n=int(m.sum()), logloss=round(ll(p[m], y[m]), 4), brier=round(brier(p[m], y[m]), 4),
                hit=round(100 * float(np.mean((p[m] >= 0.5) == (y[m] == 1))), 1))


def ml_bets(X, p, mask):
    """the read's side of every bout, at the close, by how sure the read is"""
    y = X.a_won.values
    m = mask & np.isfinite(p) & X.a_close.notna().values & X.b_close.notna().values
    pick_a = p >= 0.5
    pp = np.where(pick_a, p, 1 - p)[m]
    won = np.where(pick_a, y == 1, y == 0)[m].astype(int)
    price = np.where(pick_a, X.a_close.astype(float), X.b_close.astype(float))[m]
    cp = np.where(pick_a, X.pa_close, 1 - X.pa_close)[m]
    return bands_table(pp, won, price, cp)


def ml_value(X, p, mask):
    """either side, wherever the read is over the closing price's own %"""
    y = X.a_won.values
    m = mask & np.isfinite(p) & X.a_close.notna().values & X.b_close.notna().values
    P = np.concatenate([p[m], 1 - p[m]])
    won = np.concatenate([(y[m] == 1), (y[m] == 0)]).astype(int)
    price = np.concatenate([X.a_close.astype(float).values[m], X.b_close.astype(float).values[m]])
    cp = np.concatenate([X.pa_close.values[m], 1 - X.pa_close.values[m]])
    return edge_table(P, won, price, cp)


def six_market(X):
    """the method prices' six-way chance, vig out; NaN where a price is missing"""
    cols = ["%s_%s" % (s, k) for s in "ab" for k in METH]
    if not all(c in X for c in cols):
        return np.full((len(X), 6), np.nan)
    V = np.column_stack([X[c].astype(float).map(lambda o: prob(o) if pd.notna(o) else np.nan).values for c in cols])
    return V / V.sum(1, keepdims=True)


def six_truth(X):
    k = X.method.map(mclass)
    out = np.full(len(X), -1)
    for j, (s, m) in enumerate([(s, m) for s in "ab" for m in METH]):
        out[((X.winner == ("red" if s == "a" else "blue")) & (k == m)).values] = j
    return out


def meth_preds(X, pml, qs):
    """six-way: P(A by KO) = P(A wins) x P(KO | A wins), refit each quarter on the winners before it"""
    lp = np.where(np.isfinite(X.pa_close.values), X.pa_close.values, pml)
    lp = np.where(np.isfinite(lp), lp, 0.5)
    Ra, Rb = meth_rows(X, lp)
    k = X.method.map(mclass).values
    aw = (X.winner == "red").values
    ok = men(X) & decided(X) & pd.notna(k)
    Rw = pd.DataFrame(np.where(aw[:, None], Ra.values, Rb.values), columns=Ra.columns, index=Ra.index)
    out = np.full((len(X), 6), np.nan)
    last = None
    for q0, q1 in qs:
        tr = ok & (X.date < q0).values
        te = ((X.date >= q0) & (X.date < q1)).values & np.isfinite(pml)
        if not te.any():
            continue
        Mm = fit_meth(Rw[tr], k[tr])
        last = Mm
        PA, PB = meth_p(Mm, Ra[te]), meth_p(Mm, Rb[te])
        pa = pml[te][:, None]
        out[te] = np.hstack([pa * PA, (1 - pa) * PB])
    return out, last


def pool(Pm, Q, w):
    L = (1 - w) * np.log(np.clip(Pm, 1e-6, 1)) + w * np.log(np.clip(Q, 1e-6, 1))
    E = np.exp(L - L.max(1, keepdims=True))
    return E / E.sum(1, keepdims=True)


def six_ll(P, t):
    m = (t >= 0) & np.isfinite(P).all(1)
    return float(-np.mean(np.log(np.clip(P[m, t[m]], 1e-6, 1)))), int(m.sum())


def meth_tables(X, P, Q, mask):
    """per market (KO, SUB, DEC, and goes the distance): the read and the price
       against what happened, and a one-unit bet wherever the read is over the price"""
    t = six_truth(X)
    out = {}
    cols = ["%s_%s" % (s, k) for s in "ab" for k in METH]
    m = mask & (t >= 0) & np.isfinite(P).all(1) & np.isfinite(Q).all(1)
    for j, kname in enumerate(METH):
        idx = [j, 3 + j]
        p = np.concatenate([P[m, i] for i in idx])
        q = np.concatenate([Q[m, i] for i in idx])
        y = np.concatenate([(t[m] == i).astype(int) for i in idx])
        price = np.concatenate([X[cols[i]].astype(float).values[m] for i in idx])
        out[kname] = dict(n=int(len(y)), hit=round(100 * y.mean(), 1),
                          model=dict(logloss=round(ll(p, y), 4), brier=round(brier(p, y), 4)),
                          close=dict(logloss=round(ll(q, y), 4), brier=round(brier(q, y), 4)),
                          value=edge_table(p, y, price, q))
    if "dist" in X:
        dm = m & X["dist"].notna().values & X["nodist"].notna().values
        pd_ = P[dm][:, [2, 5]].sum(1)
        qa = X["dist"].astype(float).values[dm]
        qb = X["nodist"].astype(float).values[dm]
        qd = np.array([prob(a) / (prob(a) + prob(b)) for a, b in zip(qa, qb)])
        y = np.isin(t[dm], [2, 5]).astype(int)
        p2 = np.concatenate([pd_, 1 - pd_])
        y2 = np.concatenate([y, 1 - y])
        pr2 = np.concatenate([qa, qb])
        out["dist"] = dict(n=int(dm.sum()), hit=round(100 * y.mean(), 1),
                           model=dict(logloss=round(ll(pd_, y), 4), brier=round(brier(pd_, y), 4)),
                           close=dict(logloss=round(ll(qd, y), 4), brier=round(brier(qd, y), 4)),
                           value=edge_table(p2, y2, pr2, None))
    return out


def over(tab, e):
    """the bets in a value table with the read at least e over the price, added up"""
    rows = [r for r in tab if int(r["edge"].split("-")[0]) >= round(100 * e)]
    n = sum(r["n"] for r in rows)
    u = sum(r["units"] for r in rows)
    w = sum(r["won"] for r in rows)
    return dict(n=n, won=w, units=round(u, 1), roi=round(100 * u / n, 1) if n else None)


def call_policy(R):
    """what the ticket may say, market by market, from the test alone.
       Moneyline: TAKE only where the read beat the close by a real margin
       (LL_MARGIN of log loss) and its bets at an edge made money on
       MIN_TAKE_N+. A method is read at all only where the read beat the
       method prices' close AND its bets at the LEAN edge made money both on
       2021-23 and since 2024; TAKE there at the first edge in EDGES (no
       lower than the LEAN edge) that made money in both, on MIN_TAKE_N+
       bets since 2024"""
    out = {}
    t = {x["read"]: x for x in R["ml"]["test"]}
    new = next(x for k, x in t.items() if k.startswith("new: "))
    beat = new["logloss"] < t["close"]["logloss"] - LL_MARGIN
    take = None
    for e in EDGES:
        o = over(R["ml"]["value"]["new"], e)
        if beat and o["n"] >= MIN_TAKE_N and o["units"] > 0:
            take = dict(edge=e, **o)
            break
    out["ml"] = dict(beat_close=beat, n=new["n"], ll=new["logloss"], ll_close=t["close"]["logloss"], take=take)
    for k in METH:
        x = (R["meth"]["pooled"] or {}).get(k) or {}
        xv = (R["meth"].get("pooled_val") or {}).get(k) or {}
        lt, lv = (over(x["value"], LEAN_EDGE) if x else None), (over(xv["value"], LEAN_EDGE) if xv else None)
        beat_k = bool(x) and x["n"] >= 400 and x["model"]["logloss"] < x["close"]["logloss"] - 1e-4
        paid = bool(lt and lv and lt["n"] and lv["n"] and lt["units"] > 0 and lv["units"] > 0)
        holds = beat_k and paid
        take = None
        if holds:
            for e in EDGES:
                if e < LEAN_EDGE:
                    continue
                o, ov = over(x["value"], e), over(xv["value"], e)
                if o["n"] >= MIN_TAKE_N and o["units"] > 0 and ov["units"] > 0:
                    take = dict(edge=e, val=ov, **o)
                    break
        out[k] = dict(holds=holds, beat_close=beat_k, paid=paid, n=x.get("n", 0), ll=(x.get("model") or {}).get("logloss"),
                      ll_close=(x.get("close") or {}).get("logloss"), take=take, lean_edge=LEAN_EDGE, at_lean=lt, at_lean_val=lv)
    return out


def train():
    X = history_feats(load())
    for c in ("pa_close", "pa_open", "a_close", "b_close"):
        if c not in X:
            X[c] = np.nan
    X["pa_close"] = X.pa_close.astype(float)
    X["pa_open"] = X.pa_open.astype(float)
    y = X.a_won.values.astype(float)
    W = win_matrix(X)
    qs = quarters(WF_FROM, X.date.max())
    base = men(X) & decided(X)
    val = base & (X.date >= VAL[0]).values & (X.date < VAL[1]).values
    test = base & (X.date >= TEST).values
    mk = np.isfinite(X.pa_close.values)
    R = {}

    # 1. the stats read's strength, chosen on 2021-23 (with the close there, so the comparison is like for like)
    cands = {}
    for C in (0.01, 0.02, 0.05, 0.1, 0.3):
        p = stats_preds(W, X, qs, C)
        cands[C] = p
        print("stats C=%-5s val %s" % (C, summary("s", p, y, val & mk)))
    C = min(cands, key=lambda c: summary("s", cands[c], y, val & mk)["logloss"])
    ps = cands[C]
    po = old_preds(X, qs)
    # 2. the market-based reads; the one with the lowest 2021-23 log loss is the model
    pclose = X.pa_close.values
    pb, cb = blend_preds(X, ps, qs, ("close", "stats"))
    pb2, _ = blend_preds(X, ps, qs, ("close", "stats", "open"))
    prc, _ = blend_preds(X, ps, qs, ("close",))
    pbo, _ = blend_preds(X, po, qs, ("close", "stats"))
    cand = {"close recalibrated": ("recal", None, prc), "blend": ("blend", ("close", "stats"), pb),
            "blend+open": ("blend", ("close", "stats", "open"), pb2)}
    for c in RESID_C:
        cand["close + stats (C=%s)" % c] = ("resid", c, resid_preds(W, X, qs, c))
    vm = val & mk & np.isfinite(pb2)
    v = [summary("close", pclose, y, vm), summary("stats only", ps, y, vm), summary("old ufc_reads", po, y, vm)] + \
        [summary(k, c[2], y, vm) for k, c in cand.items()]
    for k in v:
        print("val", k)
    final_name = min(cand, key=lambda k: summary(k, cand[k][2], y, vm)["logloss"])
    kind, arg, pf = cand[final_name]
    print("chosen on 2021-23:", final_name)
    # 3. the test, once
    tm = test & mk & np.isfinite(pf) & np.isfinite(po) & np.isfinite(ps)
    R["ml"] = dict(C=C, read=final_name, kind=kind,
                   test=[summary(k, p, y, tm) for k, p in (("close", pclose), ("new: " + final_name, pf), ("new stats only", ps),
                                                           ("old ufc_reads", po), ("old + close blend", pbo))],
                   val=v,
                   bands=dict(new=ml_bets(X, pf, tm), stats=ml_bets(X, ps, tm), old=ml_bets(X, po, tm), close=ml_bets(X, pclose, tm)),
                   value=dict(new=ml_value(X, pf, tm), stats=ml_value(X, ps, tm), old=ml_value(X, po, tm)),
                   by_year={str(yr): [summary(k, p, y, tm & (X.date.dt.year == yr).values) for k, p in
                                      (("close", pclose), ("new", pf), ("old ufc_reads", po))] for yr in sorted(set(X.date.dt.year[tm]))})
    for k in R["ml"]["test"]:
        print("TEST", k)
    # 4. the methods: the read's own, the prices', the pool; the pool's weight on 2021-23
    pml = np.where(np.isfinite(pf), pf, ps)
    Pm, Mm = meth_preds(X, pml, qs)
    Q = six_market(X)
    t = six_truth(X)
    qv = val & np.isfinite(Q).all(1) & np.isfinite(Pm).all(1)
    ws = {w: six_ll(pool(Pm[qv], Q[qv], w), t[qv])[0] for w in np.round(np.arange(0, 1.01, 0.1), 1)}
    wbest = float(min(ws, key=ws.get)) if qv.sum() > 200 else 1.0
    print("method pool weight on the prices, 2021-23:", {k: round(v, 4) for k, v in ws.items()}, "->", wbest, "(n %d)" % qv.sum())
    Pp = np.full_like(Pm, np.nan)
    okq = np.isfinite(Q).all(1) & np.isfinite(Pm).all(1)
    Pp[okq] = pool(Pm[okq], Q[okq], wbest)
    qt = test & okq
    R["meth"] = dict(pool_w=wbest, val_curve={str(k): round(v, 4) for k, v in ws.items()}, n_val=int(qv.sum()),
                     six=dict(n=int(qt.sum()), model=round(six_ll(Pm[qt], t[qt])[0], 4), close=round(six_ll(Q[qt], t[qt])[0], 4),
                              pool=round(six_ll(Pp[qt], t[qt])[0], 4)),
                     model_alone=meth_tables(X, Pm, Q, qt), pooled=meth_tables(X, Pp, Q, qt),
                     pooled_val=meth_tables(X, Pp, Q, val & okq))
    # what is fitted for the card: everything up to now
    allm = base
    Z, sd = scale(W[allm])
    m = fit_lr(Z, y[allm], C)
    okb = allm & mk
    if kind == "resid":
        Zb, sdb = scale(W[okb])
        rm = fit_lr(np.column_stack([RESID_BIG * logit(X.pa_close.values[okb]), Zb]), y[okb], arg)
        mkt = dict(kind="resid", close=float(rm.coef_[0][0]) * RESID_BIG, coef=rm.coef_[0][1:].tolist(), sd=sdb.tolist())
    elif kind == "recal":
        rm = fit_lr(logit(X.pa_close.values[okb])[:, None], y[okb], 10.0)
        mkt = dict(kind="recal", close=float(rm.coef_[0][0]))
    else:
        okb = okb & np.isfinite(ps)
        cols = list(arg)
        K = {"close": logit(X.pa_close.values), "stats": logit(ps), "open": logit(X.pa_open.values)}
        okb = okb & np.isfinite(np.column_stack([K[c] for c in cols])).all(1)
        rm = fit_lr(np.column_stack([K[c][okb] for c in cols]), y[okb], 10.0)
        mkt = dict(kind="blend", cols=cols, coef=rm.coef_[0].tolist())
    lp = np.where(np.isfinite(X.pa_close.values), X.pa_close.values, pml)
    Ra, Rb = meth_rows(X, np.where(np.isfinite(lp), lp, 0.5))
    k = X.method.map(mclass).values
    aw = (X.winner == "red").values
    okm = allm & pd.notna(k)
    Mfull = fit_meth(pd.DataFrame(np.where(aw[:, None], Ra.values, Rb.values), columns=Ra.columns, index=Ra.index)[okm], k[okm])
    out = dict(at=NOW.date().isoformat(), trained_to=str(X.date[allm].max().date()), n_train=int(allm.sum()),
               win=dict(cols=list(W.columns), sd=sd.tolist(), coef=m.coef_[0].tolist(), C=C),
               market=mkt,
               meth=Mfull, pool_w=wbest, test=R, calls=call_policy(R))
    json.dump(out, open(MODEL, "w"), indent=1, default=float)
    print("wrote", os.path.relpath(MODEL, D))
    return out, X, dict(pf=pf, ps=ps, po=po, Pm=Pm, Pp=Pp, Q=Q)


# ------------------------------------------------------------- the card
def american_p(o):
    try:
        return prob(int(str(o).replace("\u2212", "-").replace("+", "")))
    except (TypeError, ValueError):
        return None


def slot_price(v):
    """a price slot from site/prices.json: ["+250", sel] or None"""
    return v[0] if isinstance(v, list) and v and v[0] else None


def read_card(rows, M, P):
    """every men's bout on the card: the win chance and the six ways it ends,
       in the board's order of the two men"""
    B = load()
    rows = rows.copy()
    rows["date"] = pd.to_datetime(rows["date"])
    X = history_feats(pd.concat([B, rows], ignore_index=True, sort=False))
    X = X.iloc[len(B):].reset_index(drop=True)
    W = win_matrix(X).reindex(columns=M["win"]["cols"]).fillna(0.0)
    ps = sig((W.values / np.array(M["win"]["sd"])) @ np.array(M["win"]["coef"]))
    FI, FP = P.get("FIGHTS") or {}, P.get("FPROPS") or {}
    out = {}
    pa_mkt = np.full(len(X), np.nan)
    for i, r in X.iterrows():
        ml = FI.get(str(r["bid"])) or []
        L, R_ = (american_p(ml[0]) if len(ml) > 0 else None), (american_p(ml[2]) if len(ml) > 2 else None)
        if L and R_:
            pl = L / (L + R_)
            pa_mkt[i] = (1 - pl) if r["flip"] else pl
    mk = M["market"]
    lc = logit(pa_mkt)
    if mk["kind"] == "resid":
        pm = sig(mk["close"] * lc + (W.values / np.array(mk["sd"])) @ np.array(mk["coef"]))
    elif mk["kind"] == "recal":
        pm = sig(mk["close"] * lc)
    else:
        K = {"close": lc, "stats": logit(ps), "open": lc}
        pm = sig(sum(c * K[k] for k, c in zip(mk["cols"], mk["coef"])))
    pf = np.where(np.isfinite(pa_mkt), pm, ps)
    lp = np.where(np.isfinite(pa_mkt), pa_mkt, pf)
    Ra, Rb = meth_rows(X, lp)
    PA, PB = meth_p(M["meth"], Ra), meth_p(M["meth"], Rb)
    six = np.hstack([pf[:, None] * PA, (1 - pf[:, None]) * PB])
    for i, r in X.iterrows():
        bid = str(r["bid"])
        fp = FP.get(bid) or {}
        # the prices' own six-way chance, when DraftKings has all six (board order -> a/b)
        q = []
        for s_ in ("a", "b"):
            j = (1 if r["flip"] else 0) if s_ == "a" else (0 if r["flip"] else 1)
            for k in METH:
                q.append(american_p(slot_price((fp.get(k) or [None, None])[j])))
        p6 = six[i]
        pooled = False
        if all(q):
            Q = np.array(q) / sum(q)
            p6 = pool(p6[None, :], Q[None, :], M["pool_w"])[0]
            pooled = True
        a, b = p6[:3], p6[3:]
        L, Rt = (b, a) if r["flip"] else (a, b)
        pl = (1 - pf[i]) if r["flip"] else pf[i]
        pc = lambda v: round(100 * float(v), 1)
        out[bid] = dict(sides=[r["left"], r["right"]], p=[pc(pl), pc(1 - pl)],
                        priced=bool(np.isfinite(pa_mkt[i])), stats=pc((1 - ps[i]) if r["flip"] else ps[i]),
                        ko=[pc(L[0]), pc(Rt[0])], sub=[pc(L[1]), pc(Rt[1])], dec=[pc(L[2]), pc(Rt[2])],
                        dist=pc(a[2] + b[2]), pooled=pooled)
    return out


def main():
    if not os.path.exists(CARD):
        print("ufc_model: no card rows (build/ufc_reads.py writes them)")
        return 0
    M = json.load(open(MODEL))
    rows = pd.read_parquet(CARD)
    try:
        P = json.load(open(os.path.join(D, "site", "prices.json")))
    except (OSError, ValueError):
        P = {}
    R = read_card(rows, M, P)
    card = str(rows["card"].iloc[0]) if len(rows) else ""
    old = {}
    try:
        old = json.load(open(READS))
    except (OSError, ValueError):
        pass
    out = dict(at=NOW.isoformat(timespec="minutes"), card=card, model=M["at"], bouts=R)
    for bid, v in sorted(R.items(), key=lambda t: -max(t[1]["p"])):
        print("  %-22s %5.1f%%  v %-22s %s | KO %s SUB %s DEC %s" % (v["sides"][0], v["p"][0], v["sides"][1],
              "priced" if v["priced"] else "stats only", v["ko"], v["sub"], v["dec"]))
    if "--dry" not in sys.argv:
        json.dump(out, open(READS, "w"), separators=(",", ":"))
    print("ufc_model: %s, %d bouts read (%d against a price)" % (card, len(R), sum(v["priced"] for v in R.values())))
    return 0


if __name__ == "__main__":
    if "--train" in sys.argv:
        train()
    else:
        sys.exit(main())
