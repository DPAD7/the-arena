"""Our answer on every market the bout sheet carries, with its blind hit rate.

Jose, Dec 12, 2026: every market on a fight's sheet (ML, KO, SUB, DEC, FINISH,
DBL CHANCE, the rounds) gets our answer -- yes or no on each side -- and the
hit rate that answer has had blind. The markets and how each settles are the
board's own (src/34-app-5.js boutWon): MAN markets are one per man, FIGHT
markets one per bout.

How a chance is built, from three models and four counts, all fit only on
men's decided bouts before the card:
  pA   the winner model (ufc_reads.fit, data/models/ufc_ml.json)
  pD   the distance model (ufc_reads.fit_dist, data/models/ufc_dist.json)
  kA   P(the finish is a KO/TKO rather than a submission | A finishes it): a
       ridge logistic here on the finisher's KO/sub numbers and the other
       man's KO/sub losses (fit_method)
  ud   the share of decisions that are unanimous
  rd   the share of finishes in each round, by scheduled rounds (3 or 5)
  f60  the share of finishes inside the first 60 seconds
  l10  the share of finishes in the last 10 seconds of a round
The winner is taken as independent of how the fight ends: P(A by KO) =
pA * (1 - pD) * kA. That is an assumption, not a finding; the hit rates below
are measured on the answers it gives, so they hold whatever its error.

The answer on a side is YES when its chance is 50% or more, else NO. "won" is
the share of those answers that were right, blind, on 2022-now: each year's
bouts scored by models fit only on the years before (backtest(); kept in
data/models/ufc_market_won.json, read at run time). "method" is the fight's
likeliest way to end (KO/TKO, submission or decision), the ticket's finish.

    python3 build/ufc_markets.py --backtest      refits walk-forward, rewrites the table
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ufc_reads as U   # noqa: E402

WON = os.path.join(U.D, "data", "models", "ufc_market_won.json")
METH = os.path.join(U.D, "data", "models", "ufc_method.json")
MAN = ["ml", "ko", "sub", "dec", "kosub", "finish", "kodec", "subdec", "koonly", "subonly", "deconly", "finishonly",
       "cards", "ud", "sdmd", "rd1only", "rd12", "rd34", "rdlastdec"] + \
      ["%s%d" % (k, n) for k in ("rd", "kord", "subrd") for n in range(1, 6)]
FIGHT = ["dist", "nodist", "anyko", "anysub", "anydec", "anyud", "anysdmd", "first60", "last10"] + \
        ["%s%d" % (k, n) for k in ("anykord", "anysubrd") for n in range(1, 6)]
MCOLS = ["w_ko", "w_sub", "w_kdpm", "w_subpm", "w_tdpm", "w_ctrl", "w_pko", "w_psub", "l_kod", "l_subbed", "l_kdabs",
         "l_pkol", "l_psubl", "wlb"]


def _secs(t):
    try:
        m, s = str(t).split(":")
        return int(m) * 60 + int(s)
    except Exception:
        return -1


def method_feats(T, w, l):
    """the finisher w's KO/sub numbers against the other man l's KO/sub losses; T is
       a frame with side_tab-style columns prefixed A_/B_ (ufc_reads.ordered_tab)"""
    g = lambda s, c: T[s + "_" + c].astype(float)
    return pd.DataFrame(dict(
        w_ko=g(w, "ko_rate"), w_sub=g(w, "sub_rate"), w_kdpm=g(w, "kdpm"), w_subpm=g(w, "subpm"), w_tdpm=g(w, "tdpm"),
        w_ctrl=g(w, "ctrl_share"), w_pko=g(w, "pko_rate"), w_psub=g(w, "psub_rate"),
        l_kod=g(l, "kod_rate"), l_subbed=g(l, "subbed_rate"), l_kdabs=g(l, "kdabs"), l_pkol=g(l, "pkol_rate"),
        l_psubl=g(l, "psubl_rate"), wlb=T["wlb"].astype(float)), index=T.index)[MCOLS]


def tables(h):
    """every UFC Stats bout with its scheduled rounds, how it ended, and both corners' tables"""
    F = h["fights"].drop_duplicates("fight_url")[["fight_url", "scheduled_rounds", "title_bout", "round", "time", "method_detail"]]
    X = h["bouts"].reset_index(drop=True).merge(F, on="fight_url", how="left")
    FA, FB, S = U.dist_tables(h, X)
    return X, FA, FB, S


def outcomes(X):
    m = X.method.astype(str)
    o = pd.DataFrame(index=X.index)
    o["ko"] = m.isin(["KO/TKO", "DQ"])
    o["sub"] = m.eq("SUB")
    o["dec"] = m.str.contains("DEC")
    o["ud"] = m.eq("U-DEC")
    o["sdmd"] = m.isin(["S-DEC", "M-DEC"])
    o["rn"] = pd.to_numeric(X["round"], errors="coerce").fillna(0).astype(int)
    o["secs"] = X["time"].map(_secs)
    o["nr"] = pd.to_numeric(X.scheduled_rounds, errors="coerce").fillna(3).astype(int)
    return o


def fit_method(X, FA, FB, tr):
    """the KO-or-submission logistic and the four counts, on training rows tr"""
    from sklearn.linear_model import LogisticRegression
    o = outcomes(X)
    fin = tr & (o.ko | o["sub"]).values & X.winner.isin(["red", "blue"]).values
    aw = (X.winner == "red").values
    Ma = method_feats(FA, "A", "B")
    Mb = method_feats(FA, "B", "A")
    W = pd.DataFrame(np.where(aw[:, None], Ma.values, Mb.values), columns=MCOLS, index=X.index)
    Wt = W[fin].values
    med = np.nanmedian(Wt, 0)
    Wf = np.where(np.isnan(Wt), med, Wt)
    mu, sd = Wf.mean(0), Wf.std(0) + 1e-9
    y = o.ko[fin].values.astype(int)
    lr = LogisticRegression(C=0.1, max_iter=2000).fit((Wf - mu) / sd, y)
    dec = tr & o.dec.values
    fin_all = tr & (o.ko | o["sub"]).values
    rd = {}
    for nr in (3, 5):
        q = o[fin_all & (o.nr == nr).values]
        rd[str(nr)] = [float((q.rn == n).mean()) if len(q) else 0.0 for n in range(1, 6)]
    q = o[fin_all]
    return dict(med=med.tolist(), mu=mu.tolist(), sd=sd.tolist(), coef=lr.coef_[0].tolist(), icpt=float(lr.intercept_[0]),
                ud=float(o.ud[dec].mean()), rd=rd, f60=float(((q.rn == 1) & (q.secs >= 0) & (q.secs <= 60)).mean()),
                l10=float((q.secs >= 290).mean()), n_fin=int(fin.sum()))


def k_ko(MM, FA):
    """P(KO | A finishes), P(KO | B finishes) for each row of FA (ordered_tab from A's corner)"""
    def one(w, l):
        Q = method_feats(FA, w, l).values
        z = (np.where(np.isnan(Q), np.array(MM["med"]), Q) - np.array(MM["mu"])) / np.array(MM["sd"])
        return 1 / (1 + np.exp(-(z @ np.array(MM["coef"]) + MM["icpt"])))
    return one("A", "B"), one("B", "A")


def market_p(pA, pD, kA, kB, nr, MM):
    """every market's chance: MAN -> [A, B], FIGHT -> [p]"""
    pB = 1 - pA
    fin = 1 - pD
    rd = MM["rd"]["5" if nr == 5 else "3"][:nr]
    tot = sum(rd) or 1.0
    rd = [x / tot for x in rd] + [0.0] * (5 - nr)
    ud = MM["ud"]
    out = {}
    for side, p, k in ((0, pA, kA), (1, pB, kB)):
        ko, sub, dec = p * fin * k, p * fin * (1 - k), p * pD
        v = dict(ml=p, ko=ko, sub=sub, dec=dec, kosub=ko + sub, finish=ko + sub, kodec=ko + dec, subdec=sub + dec,
                 koonly=ko, subonly=sub, deconly=dec, finishonly=ko + sub, cards=dec, ud=dec * ud, sdmd=dec * (1 - ud),
                 rd1only=(ko + sub) * rd[0], rd12=(ko + sub) * (rd[0] + rd[1]), rd34=(ko + sub) * (rd[2] + rd[3]),
                 rdlastdec=dec + (ko + sub) * rd[nr - 1])
        for n in range(1, 6):
            v["rd%d" % n] = (ko + sub) * rd[n - 1]
            v["kord%d" % n] = ko * rd[n - 1]
            v["subrd%d" % n] = sub * rd[n - 1]
        for key, x in v.items():
            out.setdefault(key, [None, None])[side] = float(x)
    kof = fin * (pA * kA + pB * kB)
    subf = fin - kof
    f = dict(dist=pD, nodist=fin, anyko=kof, anysub=subf, anydec=pD, anyud=pD * ud, anysdmd=pD * (1 - ud),
             first60=fin * MM["f60"], last10=fin * MM["l10"])
    for n in range(1, 6):
        f["anykord%d" % n] = kof * rd[n - 1]
        f["anysubrd%d" % n] = subf * rd[n - 1]
    for key, x in f.items():
        out[key] = [float(x)]
    m = max((("KO/TKO", kof), ("submission", subf), ("decision", pD)), key=lambda t: t[1])
    out["method"] = m
    return out


def settle(o, a_won):
    """what each market paid on a finished bout: MAN -> [A, B], FIGHT -> [x]"""
    ko, sub, dec, ud, sdmd, rn, secs, nr = o.ko, o["sub"], o.dec, o.ud, o.sdmd, o.rn, o.secs, o.nr
    fin = ko or sub
    out = {}
    for side, w in ((0, a_won), (1, not a_won)):
        v = dict(ml=w, ko=w and ko, sub=w and sub, dec=w and dec, kosub=w and fin, finish=w and fin, kodec=w and (ko or dec),
                 subdec=w and (sub or dec), koonly=w and ko, subonly=w and sub, deconly=w and dec, finishonly=w and fin,
                 cards=w and dec, ud=w and ud, sdmd=w and sdmd, rd1only=w and fin and rn == 1,
                 rd12=w and fin and 0 < rn <= 2, rd34=w and fin and rn in (3, 4), rdlastdec=w and (dec or (fin and rn == nr)))
        for n in range(1, 6):
            v["rd%d" % n] = w and fin and rn == n
            v["kord%d" % n] = w and ko and rn == n
            v["subrd%d" % n] = w and sub and rn == n
        for key, x in v.items():
            out.setdefault(key, [None, None])[side] = bool(x)
    f = dict(dist=dec, nodist=fin, anyko=ko, anysub=sub, anydec=dec, anyud=ud, anysdmd=sdmd,
             first60=fin and rn == 1 and 0 <= secs <= 60, last10=fin and secs >= 290)
    for n in range(1, 6):
        f["anykord%d" % n] = ko and rn == n
        f["anysubrd%d" % n] = sub and rn == n
    for key, x in f.items():
        out[key] = [bool(x)]
    out["method"] = "KO/TKO" if ko else "submission" if sub else "decision" if dec else None
    return out


BANDS = list(range(30, 100, 5))       # the method (three ways) runs from 34%; yes/no answers from 50%


def band_of(c):
    return max(b for b in BANDS if 100 * c >= b - 1e-9)


def won_of(W, key, p):
    """the blind hit rate of our answer on this market at this chance: its 5-point
       band, widened downward until it holds 30 answers; (won %, answers) or (None, 0)"""
    t = W.get(key)
    if not t:
        return None, 0
    c = p if key == "method" else max(p, 1 - p)
    b = band_of(c)
    hit = n = 0
    for bb in sorted((x for x in BANDS if x <= b), reverse=True):
        hit += t.get(str(bb), [0, 0])[0]
        n += t.get(str(bb), [0, 0])[1]
        if n >= 30:
            break
    return (int(round(100.0 * hit / n)), n) if n else (None, 0)


def answer(P, W, nr):
    """the sheet's answers from market_p's chances: per market, per side,
       dict(ans 'yes'/'no', p %, won %, n)"""
    out = {}
    for key, v in P.items():
        if key == "method":
            continue
        if key[-1].isdigit() and int(key[-1]) > nr:
            continue
        row = []
        for p in v:
            won, n = won_of(W, key, p)
            row.append(dict(ans="yes" if p >= 0.5 else "no", p=int(round(100 * p)), won=won, n=n))
        out[key] = row
    return out


def load_won():
    try:
        return json.load(open(WON))
    except Exception:
        return {}


# ---------------------------------------------------------------- the blind test
def backtest(first=2022, last=None, keep=None):
    """each year's men's bouts from `first`, scored by models fit before 1 Jan of
       that year; the hit table to WON and every scored bout to `keep` (a parquet,
       for the rank backtest in the scratchpad)"""
    import tempfile
    h = U.load_hist()
    X, FA, FB, S = tables(h)
    O = outcomes(X)
    last = last or int(str(X.date.max())[:4])
    rows = []
    tmp = tempfile.mkdtemp()
    for y in range(first, last + 1):
        before = "%d-01-01" % y
        M = U.fit(h, before, os.path.join(tmp, "ml.json"))
        DM = U.fit_dist(h, before, os.path.join(tmp, "dist.json"))
        tr = U.train_mask(X, before)
        MM = fit_method(X, FA, FB, tr)
        te = ((X.date >= before) & (X.date < "%d-01-01" % (y + 1))).values & ~U.women(X) & X.winner.isin(["red", "blue"]).values
        idx = np.flatnonzero(te)
        Z, _ = U.zmat(M, X.iloc[idx])
        pA = U.sym_p(M, Z)
        pD, _ = U.dist_p(DM, FA.iloc[idx], FB.iloc[idx], S.iloc[idx])
        kA, kB = k_ko(MM, FA.iloc[idx])
        for j, i in enumerate(idx):
            o = O.iloc[i]
            if not (o.ko or o["sub"] or o.dec):
                continue
            P = market_p(pA[j], pD[j], kA[j], kB[j], int(o.nr), MM)
            R = settle(o, X.a_won.iat[i] == 1)
            rows.append(dict(i=int(i), date=str(X.date.iat[i])[:10], event=X.event.iat[i], a=X.a.iat[i], b=X.b.iat[i],
                             wc=X.wc.iat[i], nr=int(o.nr), P=P, R=R))
        print("  %d: %d bouts scored" % (y, len(idx)))
    W = {}
    for r in rows:
        for key, v in r["P"].items():
            if key == "method":
                c, pick = v[1], v[0]
                b = str(band_of(c))
                t = W.setdefault("method", {}).setdefault(b, [0, 0])
                t[0] += int(r["R"]["method"] == pick)
                t[1] += 1
                continue
            if key[-1].isdigit() and int(key[-1]) > r["nr"]:
                continue
            for p, hit in zip(v, r["R"][key]):
                b = str(band_of(max(p, 1 - p)))
                t = W.setdefault(key, {}).setdefault(b, [0, 0])
                t[0] += int((p >= 0.5) == bool(hit))
                t[1] += 1
    W["_note"] = "blind %d-%d, men's decided bouts, walk-forward by year; [right, answers] per 5-point band of max(p, 1-p)" % (first, last)
    json.dump(W, open(WON, "w"), indent=0, separators=(",", ":"))
    if keep:
        pd.to_pickle(rows, keep)
    print("market table -> %s (%d bouts)" % (os.path.relpath(WON, U.D), len(rows)))
    return W, rows


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--backtest" in a:
        backtest(keep=a[a.index("--keep") + 1] if "--keep" in a else None)
