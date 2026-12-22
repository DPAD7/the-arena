"""The NBA calls learn night by night (Dec 22, 2026).

   Every night, with nothing asked of anyone, this takes the night that just
   finished, grades every call the model made on it, and works out in which
   situations calls of each kind hit or missed -- every column the model and
   NBA.com's boxes hold is cut into bands and each band keeps its own record,
   so nothing is chosen by hand. That record then does three things for the
   next night's calls:

     the number   a call's chance is moved, a little, by the situations whose
                  calls have hit clearly more or less often than the model said
                  (only while doing so has made the number sharper on the
                  nights already played; the state says whether it is on)
     the word     TAKE is rare and near certain: the calls whose number is in
                  the top 1 in 100 of every call made so far. LEAN is the next
                  tier, made inside every price group: the surest 1 in 10
                  of that group's calls, so a long shot can be a LEAN among
                  long shots. (Ranking a group by how far the model sits over
                  the price was tried on the same nights and hit less often in
                  every group.) Everything else is PASS. Only a rung with a
                  real price is worded; every rung is learned from. The cuts
                  are learned from the nights before and move every night.
     the reason   each TAKE and LEAN carries the situations that lifted it,
                  each with the season record of calls like it.

   The price group is context beside the word and never changes it. HEAVY is
   the board's own (-300 or worse, src/35-app-6.js); the rest complete the set
   in his words: FAVORITE -299 to -201, SHORT FAVORITE -200 to -101, SHORT
   PLUS even to +200, MID +201 to +500, LONG SHOT +501 and up.

   data/nba_loop/state.json.gz    the situational record, the bands' edges, the
                                  spread of numbers the cuts are read from
   data/nba_loop/ledger/<night>.json   that night: how many of each word, what
                                  hit, which situations drove the hits and the
                                  misses, and what moved for the next night
   data/nba_loop/tonight.parquet  tonight's calls as scored, kept until graded

   The season to Dec 21, 2026 was walked through this one night at a time from
   opening night (the model's numbers each month from a fit that saw only the
   nights before it), so the state is the product of every night so far.

       python3 build/nba_loop.py           grade what finished, learn, word tonight
       python3 build/nba_loop.py --dry     say what it would do
"""
import datetime as dt
import gzip
import json
import math
import os
import sys

import numpy as np
import pandas as pd

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(D, "data", "nba_loop")
GROUPS = ("heavy", "favorite", "short favorite", "short plus", "mid", "long shot")
TAKE_SHARE, LEAN_SHARE = 0.01, 0.10
NB = 4                        # bands a column is cut into
MIN_EDGE = 3000               # values a column needs before its bands are set
N0 = 300                      # a band's record is trusted as if this many calls said the model was right
Z_MIN, ADJ_CAP, TOP_K = 2.5, 0.06, 3
QB = 2000                     # bins the spread of numbers is kept in
ID = ("date", "gid", "pid", "mkt", "N", "hit", "q", "price", "dk_imp", "name", "club", "opp", "word", "grp", "qa", "lift", "sel")


def price_group(o):
    """an American price -> its group (None with no price)"""
    try:
        o = int(round(float(str(o).replace("\u2212", "-").replace("+", ""))))
    except (TypeError, ValueError, OverflowError):
        return None
    if o == 0:
        return None
    return "heavy" if o <= -300 else "favorite" if o <= -201 else "short favorite" if o < 100 else "short plus" if o <= 200 else "mid" if o <= 500 else "long shot"


def american(p):
    """a chance -> the American price that asks for it (for a rung with no kept price)"""
    p = min(max(float(p), 1e-4), 1 - 1e-4)
    return int(round(-100 * p / (1 - p))) if p >= 0.5 else int(round(100 * (1 - p) / p))


def lg(p):
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def rung_group(off):
    off = np.asarray(off, float)
    return np.where(np.isnan(off), "x", np.where(off < -1.5, "deep", np.where(off < -0.5, "under", np.where(off < 0.5, "main", "over"))))


def new_state():
    return {"edges": {}, "rec": {}, "qh": [0] * QB, "lh": {g: [0] * QB for g in GROUPS}, "nights": 0, "adj": {"on": False, "ll0": 0.0, "ll1": 0.0, "n": 0},
            "cuts": {"take": None, "lean": {}}, "tier": {}}


def load_state():
    try:
        return json.loads(gzip.open(os.path.join(DIR, "state.json.gz")).read())
    except (OSError, ValueError):
        return new_state()


def save_state(S):
    os.makedirs(DIR, exist_ok=True)
    with open(os.path.join(DIR, "state.json.gz"), "wb") as f:
        with gzip.GzipFile(fileobj=f, mode="wb", mtime=0) as z:
            z.write(json.dumps(S, separators=(",", ":"), sort_keys=True).encode())


def columns(T):
    return [c for c in T.columns if c not in ID and c != "rg" and not c.startswith("_") and pd.api.types.is_numeric_dtype(T[c])]


def bands(S, T, learn=False):
    """each column's band for each row: {column: array of band numbers, -1 where the column is empty}"""
    out = {}
    for c in columns(T):
        v = T[c].values.astype(float)
        e = S["edges"].get(c)
        if e is None:
            if not learn:
                continue
            pool = S.setdefault("_pool", {}).setdefault(c, [])
            pool.extend(float(x) for x in v[~np.isnan(v)][:4000])
            if len(pool) < MIN_EDGE:
                continue
            u = np.unique(pool)
            e = [float(x) for x in (u[:-1] + u[1:]) / 2] if len(u) <= 6 else sorted({float(x) for x in np.quantile(pool, [i / NB for i in range(1, NB)])})
            S["edges"][c] = e
            del S["_pool"][c]
        b = np.searchsorted(np.asarray(e, float), v, side="right").astype(int) if len(e) else np.zeros(len(v), int)
        b[np.isnan(v)] = -1
        out[c] = b
    return out


def adjust(S, T, B):
    """the situations that have moved calls like each row: (the change to its chance, [(z, column, band), ...])"""
    n = len(T)
    best = [[] for _ in range(n)]
    mk, rg = T.mkt.values, T.rg.values
    rec = S["rec"]
    for c, b in B.items():
        keys = pd.Series(mk).str.cat([pd.Series(rg), pd.Series(b).astype(str)], sep="|").values
        for k in set(keys):
            r = rec.get(c + "|" + k)
            if not r or r[0] < 150:
                continue
            cnt, hits, sq, var = r
            z = (hits - sq) / math.sqrt(max(var, 1e-6))
            if abs(z) < Z_MIN:
                continue
            d = (hits - sq) / (cnt + N0)
            for i in np.where(keys == k)[0]:
                if not k.endswith("|-1"):
                    best[i].append((z, d, c, int(k.rsplit("|", 1)[1])))
    adj = np.zeros(n)
    for i, lst in enumerate(best):
        if lst:
            lst.sort(key=lambda x: -abs(x[0]))
            keep = lst[:TOP_K]
            best[i] = keep
            adj[i] = float(np.clip(sum(x[1] for x in keep) / max(len(keep), 1) * min(len(keep), 2), -ADJ_CAP, ADJ_CAP))
    return adj, best


def cut_from(h, share):
    """the bin edge above which `share` of a spread sits (None with too little)"""
    tot = sum(h)
    if tot < 500:
        return None
    need, run = tot * share, 0
    for i in range(QB - 1, -1, -1):
        run += h[i]
        if run >= need:
            return i
    return 0


def qbin(q):
    return np.clip((np.asarray(q, float) * QB).astype(int), 0, QB - 1)


def word(S, T):
    """tonight's rows worded from the state as it stands: adds rg, grp, qa, lift, word, and each row's movers"""
    T = T.copy()
    T["rg"] = rung_group(T["off"].values if "off" in T else np.full(len(T), np.nan))
    px = [p if p == p and p else american(i) if i == i else None for p, i in zip(T.price.values, T.dk_imp.values)]
    T["grp"] = [price_group(p) for p in px]
    B = bands(S, T)
    adj, movers = adjust(S, T, B)
    T["qa"] = np.clip(T.q.values + (adj if S["adj"]["on"] else 0.0), 0.001, 0.999)
    T["lift"] = lg(T.qa.values) - lg(T.dk_imp.values)
    ct, cl = S["cuts"]["take"], S["cuts"]["lean"]
    qb = qbin(T.qa.values)
    sel = T.sel.values.astype(bool) if "sel" in T else np.ones(len(T), bool)
    w = np.full(len(T), "pass", object)
    for i, g in enumerate(T.grp.values):
        if not sel[i]:
            continue
        if ct is not None and qb[i] >= ct:
            w[i] = "take"
        elif cl.get(g) is not None and qb[i] >= cl[g]:
            w[i] = "lean"
    T["word"] = w
    return T, B, movers


def learn(S, T, B):
    """a graded night goes into the record, and the cuts are read again"""
    hit, q = T.hit.values.astype(float), T.q.values.astype(float)
    mk, rg = T.mkt.values, T.rg.values
    for c, b in B.items():
        g = pd.DataFrame({"k": pd.Series(mk).str.cat([pd.Series(rg), pd.Series(b).astype(str)], sep="|"), "h": hit, "q": q, "v": q * (1 - q)}).groupby("k").agg(n=("h", "size"), h=("h", "sum"), q=("q", "sum"), v=("v", "sum"))
        for k, r in g.iterrows():
            x = S["rec"].setdefault(c + "|" + k, [0, 0.0, 0.0, 0.0])
            x[0] += int(r.n)
            x[1] = round(x[1] + float(r.h), 3)
            x[2] = round(x[2] + float(r.q), 3)
            x[3] = round(x[3] + float(r.v), 3)
    # has moving the number made it sharper, on the nights so far? (each night scored before it was learned from)
    a = S["adj"]
    qa = np.clip(T.q.values + T["_adj"].values, 0.001, 0.999)
    ll = lambda p: float(-(hit * np.log(np.clip(p, 1e-4, 1)) + (1 - hit) * np.log(np.clip(1 - p, 1e-4, 1))).sum())  # noqa: E731
    a["ll0"], a["ll1"], a["n"] = round(a["ll0"] + ll(q), 2), round(a["ll1"] + ll(qa), 2), a["n"] + len(T)
    a["on"] = bool(a["n"] >= 20000 and a["ll1"] < a["ll0"] - 0.0002 * a["n"])
    sel = T.sel.values.astype(bool) if "sel" in T else np.ones(len(T), bool)
    qb = qbin(T.qa.values)
    for i, g in enumerate(T.grp.values):
        if sel[i]:
            S["qh"][qb[i]] += 1
            if g in S["lh"]:
                S["lh"][g][qb[i]] += 1
    S["cuts"]["take"] = cut_from(S["qh"], TAKE_SHARE)
    S["cuts"]["lean"] = {g: cut_from(h, LEAN_SHARE) for g, h in S["lh"].items()}
    S["nights"] += 1


def wl(x):
    return [int(x.hit.sum()), int(len(x) - x.hit.sum())]


def ledger(S, T, movers, night, before):
    """the night as data: the words, what hit, what drove it, what moved"""
    L = {"night": night, "calls": int(len(T)), "games": int(T.gid.nunique()), "words": {}, "by_group": {}, "by_market": {}}
    for w in ("take", "lean", "pass"):
        x = T[T.word == w]
        L["words"][w] = wl(x)
        L["by_group"][w] = {g: wl(y) for g, y in x.groupby("grp")}
        L["by_market"][w] = {m: wl(y) for m, y in x.groupby("mkt")}
    L["said"] = {w: round(float(T[T.word == w].qa.mean() * 100), 1) if (T.word == w).any() else None for w in ("take", "lean")}
    # the situations the night's TAKEs and LEANs leaned on, split by how they came out
    drove = {}
    for i in np.where(T.word.values != "pass")[0]:
        for z, d, c, b in movers[i]:
            if z > 0:
                x = drove.setdefault("%s|%d" % (c, b), [0, 0])
                x[0 if T.hit.values[i] else 1] += 1
    top = sorted(drove.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:12]
    L["drove"] = [{"s": k, "hit": v[0], "miss": v[1]} for k, v in top]
    L["cuts"] = {"take_from": None if S["cuts"]["take"] is None else round(S["cuts"]["take"] / QB * 100, 2),
                 "lean_from": {g: None if c is None else round(c / QB * 100, 2) for g, c in S["cuts"]["lean"].items()}}
    L["moved"] = {"take_from_was": before.get("take"), "number_moved_by_situations": bool(S["adj"]["on"])}
    return L


def step(S, T, night):
    """one night, in order: worded from what was known, graded, learned from. Returns (the worded rows, its ledger)."""
    before = {"take": None if S["cuts"]["take"] is None else round(S["cuts"]["take"] / QB * 100, 2)}
    T["rg"] = rung_group(T["off"].values if "off" in T else np.full(len(T), np.nan))
    bands(S, T, learn=True)                      # a column seen often enough gets its bands, from the nights so far
    W, B, movers = word(S, T)
    adj, _ = adjust(S, W, B)
    W["_adj"] = adj
    G = W[W.hit.notna()]
    keep = G.index.values
    learn(S, G, {c: b[np.isin(W.index.values, keep)] for c, b in B.items()})
    L = ledger(S, G, [movers[i] for i in np.where(np.isin(W.index.values, keep))[0]], night, before)
    return W, L


def keep_ledger(L):
    os.makedirs(os.path.join(DIR, "ledger"), exist_ok=True)
    json.dump(L, open(os.path.join(DIR, "ledger", "%s.json" % L["night"]), "w"), separators=(",", ":"), sort_keys=True)
