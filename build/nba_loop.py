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
     the word     made inside every price group, each against that group's
                  own bar. A group's calls are ranked by the model's number:
                  the surest 1 in 100 are its TAKE slice, the surest 1 in 10
                  its LEAN slice. A slice only carries its word while the
                  calls that sat in it on the nights already played have hit
                  like the word: a TAKE at least 78 of 100, a LEAN at least 60
                  of 100, and either at least 5 of 100 more than the rest of
                  its group. A market answers for its own slice record, drawn
                  toward the group's while it has few calls. A TAKE slice
                  short of the TAKE bar is a LEAN if it clears that one; a
                  slice that clears neither is PASS, so a group with nothing
                  that hits like a lean has no LEAN that night. (Until Dec 22,
                  2026 TAKE was the top 1 in 100 of every call on one ranking,
                  which gave every TAKE to the heavy group, and LEAN was a
                  group's surest tenth whatever it hit: 12 of 100 among long
                  shots.) Only a rung with a real price is worded; every rung
                  is learned from. Cuts and records move every night.
     the reason   each TAKE and LEAN carries the situations that lifted it,
                  said from his own situation: who guards him, who is out and
                  where that leaves him, home or away, rest; then the season
                  record of the calls that sat in the same setup.

   The price group is context beside the word; the word is earned inside it. HEAVY is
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
TAKE_BAR, LEAN_BAR, CLEAR = 0.78, 0.60, 0.05      # what a slice's own record must show; and by how much over the rest of its group
MIN_SLICE = {"take": 40, "lean": 150}             # calls a group's slice needs before it can carry its word
SHRINK = 50                                       # a market's own slice record counts beside this many calls at the group's rate
NB = 4                        # bands a column is cut into
MIN_EDGE = 3000               # values a column needs before its bands are set
N0 = 300                      # a band's record is trusted as if this many calls said the model was right
Z_MIN, ADJ_CAP, TOP_K = 2.5, 0.06, 3
QB = 2000                     # bins the spread of numbers is kept in
ID = ("date", "gid", "pid", "mkt", "N", "hit", "q", "price", "dk_imp", "name", "club", "opp", "word", "grp", "qa", "lift", "sel", "real", "oid", "tip", "mu_who")
SOON = 75                     # minutes before the tip from which a game's rows are kept for grading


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
    return {"edges": {}, "rec": {}, "base": {}, "lh": {g: [0] * QB for g in GROUPS}, "nights": 0, "last": "",
            "adj": {"on": False, "ll0": 0.0, "ll1": 0.0, "n": 0}, "cuts": {"take": {}, "lean": {}}, "tier": {}, "sl": {}}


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
    px = [p if p == p and p else american(i) if i == i else None for p, i in zip(T.price.values, T.dk_imp.values)]
    T["grp"] = [price_group(p) for p in px]
    # a situation's record is kept by market and price group (a rung with no price by the price its chance asks for),
    # so "calls like this" are calls at this kind of price: by the rung's distance from the line, a -180 combo rung
    # and a -3000 one shared a record (first replay, Dec 22, 2026)
    T["rg"] = T["grp"].fillna("x")
    B = bands(S, T)
    adj, movers = adjust(S, T, B)
    T["qa"] = np.clip(T.q.values + (adj if S["adj"]["on"] else 0.0), 0.001, 0.999)
    T["lift"] = lg(T.qa.values) - lg(T.dk_imp.values)
    ct, cl = S["cuts"]["take"], S["cuts"]["lean"]
    qb = qbin(T.qa.values)
    sel = T.sel.values.astype(bool) if "sel" in T else np.ones(len(T), bool)
    w, sl, ok = np.full(len(T), "pass", object), np.full(len(T), "", object), {}
    for i, (g, m) in enumerate(zip(T.grp.values, T.mkt.values)):
        if not sel[i] or g not in GROUPS:
            continue
        # the slice he sits in among his price group's calls, and whether that slice has earned its word
        sl[i] = "take" if ct.get(g) is not None and qb[i] >= ct[g] else "lean" if cl.get(g) is not None and qb[i] >= cl[g] else "rest"
        if sl[i] == "rest":
            continue
        if (g, m) not in ok:
            ok[(g, m)] = earned(S, g, m)
        w[i] = "take" if sl[i] == "take" and ok[(g, m)][0] else "lean" if ok[(g, m)][1] else "pass"
    T["slice"], T["word"] = sl, w
    return T, B, movers


def slice_rate(S, s, g, m=None):
    """how often the calls in a group's slice have hit: the market's own record beside SHRINK calls at the group's rate"""
    G = S["sl"].get("%s|%s" % (s, g))
    if not G or G[0] < MIN_SLICE[s]:
        return None
    if m is None:
        return G[1] / G[0]
    M = S["sl"].get("%s|%s|%s" % (s, g, m)) or [0, 0]
    return (M[1] + SHRINK * G[1] / G[0]) / (M[0] + SHRINK)


def earned(S, g, m=None):
    """(the TAKE slice of this group hits like a TAKE, its LEAN slice like a LEAN), on the nights so far"""
    r = S["sl"].get("rest|%s" % g)
    if not r or not r[0]:
        return False, False
    r0 = r[1] / r[0]
    t, ln = slice_rate(S, "take", g, m), slice_rate(S, "lean", g, m)
    return bool(t is not None and t >= max(TAKE_BAR, r0 + CLEAR)), bool(ln is not None and ln >= max(LEAN_BAR, r0 + CLEAR))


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
    # every call of the market at that kind of rung, the yardstick a situation is held against; and the words' own record
    for k, g in pd.DataFrame({"k": pd.Series(mk).str.cat(pd.Series(rg), sep="|"), "h": hit}).groupby("k"):
        x = S["base"].setdefault(k, [0, 0])
        x[0] += int(len(g))
        x[1] += int(g.h.sum())
    for (w, m, gr), g in T[T.word != "pass"].groupby(["word", "mkt", "grp"]):
        x = S["tier"].setdefault("%s|%s|%s" % (w, m, gr), [0, 0])
        x[0] += int(len(g))
        x[1] += int(g.hit.sum())
    # has moving the number made it sharper, on the nights so far? (each night scored before it was learned from)
    a = S["adj"]
    qa = np.clip(T.q.values + T["_adj"].values, 0.001, 0.999)
    ll = lambda p: float(-(hit * np.log(np.clip(p, 1e-4, 1)) + (1 - hit) * np.log(np.clip(1 - p, 1e-4, 1))).sum())  # noqa: E731
    a["ll0"], a["ll1"], a["n"] = round(a["ll0"] + ll(q), 2), round(a["ll1"] + ll(qa), 2), a["n"] + len(T)
    a["on"] = bool(a["n"] >= 20000 and a["ll1"] < a["ll0"] - 0.0002 * a["n"])
    sel = T.sel.values.astype(bool) if "sel" in T else np.ones(len(T), bool)
    qb = qbin(T.qa.values)
    # each slice's own record, whatever word it carried: by group, and by market inside the group. The LEAN slice
    # is the whole surest tenth, the TAKE slice included.
    for i, (g, m, s) in enumerate(zip(T.grp.values, T.mkt.values, T["slice"].values)):
        if sel[i] and g in S["lh"]:
            S["lh"][g][qb[i]] += 1
            for k in ((("take|%s" % g, "take|%s|%s" % (g, m)) if s == "take" else ()) + (("lean|%s" % g, "lean|%s|%s" % (g, m)) if s in ("take", "lean") else ("rest|%s" % g,))):
                x = S["sl"].setdefault(k, [0, 0])
                x[0] += 1
                x[1] += int(hit[i])
    S["cuts"]["take"] = {g: cut_from(h, TAKE_SHARE) for g, h in S["lh"].items()}
    S["cuts"]["lean"] = {g: cut_from(h, LEAN_SHARE) for g, h in S["lh"].items()}
    S["nights"] += 1
    S["last"] = max(S.get("last") or "", str(T.date.max()))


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
    L["cuts"] = {k + "_from": {g: None if c is None else round(c / QB * 100, 2) for g, c in S["cuts"][k].items()} for k in ("take", "lean")}
    # each group's slices after this night: their records, and whether each has earned its word for the next
    L["slices"] = {g: {"take": S["sl"].get("take|" + g), "lean": S["sl"].get("lean|" + g), "rest": S["sl"].get("rest|" + g), "earned": list(earned(S, g))} for g in GROUPS}
    L["moved"] = {"earned_was": before, "number_moved_by_situations": bool(S["adj"]["on"])}
    return L


def step(S, T, night):
    """one night, in order: worded from what was known, graded, learned from. Returns (the worded rows, its ledger)."""
    before = {g: list(earned(S, g)) for g in GROUPS}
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


# ------------------------------------------------------------ the reason ---
# A reason is a situation the call sits in whose calls (same market, same kind of rung) have hit clearly more
# often than that market's calls as a whole, said in plain words with the man's own numbers; then the season
# record of the calls that sat in it. Never the price, never his own hit rate on the number (his standing
# rule: a hit rate is not a reason). A column with no plain sentence here is learned from and never quoted.
STAT = {"pts": "points", "reb": "rebounds", "ast": "assists", "tpm": "threes", "pr": "points and rebounds", "pa": "points and assists",
        "pra": "points, rebounds and assists"}


def _n(v, d=0):
    return ("%.*f" % (d, v)).rstrip("0").rstrip(".") if d else "%d" % round(v)


SAY = {
    "min_l5": lambda v, r: "he is playing %s minutes a night over his last five" % _n(v),
    "min_szn": lambda v, r: "he averages %s minutes a night this season" % _n(v),
    "st_l5": lambda v, r: "he has started %s of his last five" % ("all" if v >= 0.99 else _n(v * 5)) if v >= 0.59 else None,
    "out_pts": lambda v, r: "%s has %s points a game sitting out" % (r.get("club") or "his club", _n(v)) if v >= 8 else None,
    "o_st": lambda v, r: "%s is without %s of its starters" % (r.get("club") or "his club", _n(v)) if v >= 0.95 else None,
    "o_min_same": lambda v, r: "%s minutes a game at his position are sitting out" % _n(v) if v >= 12 else None,
    "o_ast": lambda v, r: "the men out for %s take %s assists a game with them" % (r.get("club") or "his club", _n(v)) if v >= 4 else None,
    "o_reb": lambda v, r: "the men out for %s take %s rebounds a game with them" % (r.get("club") or "his club", _n(v)) if v >= 6 else None,
    "o_tpm": lambda v, r: "the men out for %s take %s threes a game with them" % (r.get("club") or "his club", _n(v, 1)) if v >= 2 else None,
    "x_out_pts": lambda v, r: "%s is missing %s points a game" % (r.get("opp") or "the opponent", _n(v)) if v >= 8 else None,
    "x_out_min": lambda v, r: "%s is missing %s minutes a game of its rotation" % (r.get("opp") or "the opponent", _n(v)) if v >= 20 else None,
    "x_o_st": lambda v, r: "%s is without %s of its starters" % (r.get("opp") or "the opponent", _n(v)) if v >= 0.95 else None,
    "x_o_reb": lambda v, r: "%s is missing %s rebounds a game" % (r.get("opp") or "the opponent", _n(v)) if v >= 6 else None,
    "rest": lambda v, r: "he has had %s days off" % _n(v - 1) if v >= 3 else None,
    "home": lambda v, r: "he is at home" if v >= 0.5 else "he is on the road",
    "grade": lambda v, r: "%s gives up more %s to his position than nearly any club" % (r.get("opp") or "the opponent", STAT.get(r.get("mkt"), "of it")) if v <= 5 else None,
    "min_l1r": lambda v, r: "his minutes jumped last game" if v >= 1.2 else None,
    "ty_3r": lambda v, r: "%s of every 10 shots he takes are threes" % _n(v * 10) if v >= 0.45 else None,
    "ml_out_pts": lambda v, r: "%s has %s points a game sitting out" % (r.get("club"), _n(v)) if v >= 8 else "%s is close to full strength" % r.get("club"),
    "ml_o_out_pts": lambda v, r: "%s is missing %s points a game" % (r.get("opp"), _n(v)) if v >= 8 else None,
    "ml_o_b2b": lambda v, r: "%s played last night" % r.get("opp") if v >= 0.5 else None,
    "ml_m_l10": lambda v, r: "%s has outscored its last ten opponents by %s a game" % (r.get("club"), _n(v, 1)) if v >= 2 else None,
    "ml_o_m_l10": lambda v, r: "%s has been outscored by %s a game over its last ten" % (r.get("opp"), _n(-v, 1)) if v <= -2 else None,
    "ml_strk": lambda v, r: "%s has won %s of its last five" % (r.get("club"), _n(v)) if v >= 3 else None,
    "ml_home": lambda v, r: "%s is at home" % r.get("club") if v >= 0.5 else None,
}


def _who(r):
    try:
        return json.loads(r.get("mu_who") or "{}")
    except (TypeError, ValueError):
        return {}


def _outs(r):
    v = r.get("out_pts")
    return "%s points a game" % _n(v) if v == v and v is not None and v >= 8 else "men"


def _more(v):
    return "%s in 100 more" % _n(100 * v)


# who guards him (build/nba_match.py, from NBA.com's matchup record)
SAY.update({
    "mu_top_soft": lambda v, r: ("%s, the man likeliest to guard him, gives up %s points per 100 possessions (the league gives up %s)" % (
        _who(r)["name"], _n(_who(r)["per100"]), _n(_who(r)["lg100"])) if v >= 0.02 and _who(r).get("name") and _who(r).get("poss", 0) >= 300 else None),
    "mu_soft_pts": lambda v, r: "the men likely to guard him give up %s points than the league does" % _more(v) if v >= 0.03 else None,
    "mu_soft_tpm": lambda v, r: "the men likely to guard him give up %s made threes than the league does" % _more(v) if v >= 0.04 else None,
    "mu_soft_tpa": lambda v, r: "the men likely to guard him give up %s three-point tries than the league does" % _more(v) if v >= 0.04 else None,
    "mu_soft_ast": lambda v, r: "the men likely to guard him give up %s assists than the league does" % _more(v) if v >= 0.04 else None,
    "mu_h_pts": lambda v, r: ("he has %s points on %s possessions against the men likely to guard him" % (_n(_who(r)["hg_pts"]), _n(_who(r)["hg_poss"]))
                              if v > 0 and _who(r).get("hg_poss", 0) >= 15 else None),
})
# his shots (Inside the Game's shot difficulty, through build/nba_match.py)
SAY.update({
    "sq_over": lambda v, r: "over his last ten games he has made %s more of every 100 shots than shots that hard usually go in" % _n(100 * v) if v >= 0.03 else None,
    "sq_q": lambda v, r: "the shots he has been getting are ones the league makes %s of 100 times" % _n(100 * v) if v >= 0.50 else None,
    "sq_n": lambda v, r: "he is taking %s shots a game over his last ten" % _n(v) if v >= 14 else None,
})
# where the men out leave him (build/nba_calls.py's to_ columns: 0 = first among the men left)
SAY.update({
    "to_rk_use": lambda v, r: ("with %s out, no one left on %s has the ball more than he does" % (_outs(r), r.get("club") or "his club")
                               if v < 0.5 and (r.get("to_use") or 0) >= 8 else None),
    "to_rk_ast": lambda v, r: ("with %s out, he is the lead passer among the men left" % _outs(r)
                               if v < 0.5 and (r.get("to_use") or 0) >= 8 and r.get("mkt") in ("ast", "pa", "pra") else None),
    "to_use": lambda v, r: "the men out for %s leave %s possessions a game to the men left" % (r.get("club") or "his club", _n(v)) if v >= 12 else None,
})
# Inside the Game (NBA.com's tracking pages, through the database): his shots, what the opponent's defense
# allows by the same measures, the Blueprint's pregame report. Each is said only on the side that helps an over.
_ten = lambda v: _n(10 * v, 1)       # noqa: E731
SAY.update({
    "sq_over10": lambda v, r: "over his last ten games he has made %s more of every 100 shots than shots that hard usually go in" % _n(100 * v) if v >= 0.03 else None,
    "sq_n10": lambda v, r: "he is taking %s shots a game over his last ten" % _n(v) if v >= 12 else None,
    "sq3_over": lambda v, r: "he has made %s more of every 100 threes than threes that hard usually go in" % _n(100 * v) if v >= 0.04 and r.get("mkt") == "tpm" else None,
    "xsq_q": lambda v, r: "%s gives up easy looks: the shots its opponents get go in %s of 100 times around the league" % (r.get("opp") or "the opponent", _n(100 * v)) if v >= 0.493 else None,
    "xsq_over": lambda v, r: "%s's opponents have made %s more of every 100 shots than shots that hard usually go in" % (r.get("opp") or "the opponent", _n(100 * v, 1)) if v >= 0.005 else None,
    "xsq3_share": lambda v, r: "%s of every 100 shots %s allows are threes" % (_n(100 * v), r.get("opp") or "the opponent") if v >= 0.455 and r.get("mkt") == "tpm" else None,
    "db_pts": lambda v, r: "he scores %s points for every 10 minutes a defender is matched to him" % _ten(v) if v >= 1.17 else None,
    "db_ast": lambda v, r: "he has %s assists for every 10 minutes a defender is matched to him" % _ten(v) if v >= 0.32 and r.get("mkt") in ("ast", "pa", "pra") else None,
    "xdb_pts": lambda v, r: "%s's defenders give up %s points for every 10 minutes they are matched to a man" % (r.get("opp") or "the opponent", _ten(v)) if v >= 1.068 else None,
    "xdb_fg": lambda v, r: "men guarded by %s make %s of 100 shots" % (r.get("opp") or "the opponent", _n(100 * v)) if v >= 0.477 else None,
    "xdb_ast": lambda v, r: "%s's defenders give up %s assists for every 10 minutes matched to a man" % (r.get("opp") or "the opponent", _ten(v)) if v >= 0.271 and r.get("mkt") in ("ast", "pa", "pra") else None,
    "bp_start": lambda v, r: "the NBA's pregame report lists him as a starter" if v >= 0.5 else None,
    "bp_watch": lambda v, r: "the NBA's pregame report names him a player to watch" if v >= 0.5 else None,
    "xbp_sets": lambda v, r: None,
    "snap_grav": lambda v, r: "defenses bend toward him more than toward three men in four (gravity %s)" % _n(v, 1) if v >= 4.75 else None,
    "snap_lev_create": lambda v, r: "he is among the league's top creators by NBA.com's leverage measure" if v >= 0.185 else None,
    "snap_x_zone": lambda v, r: "%s sits in a zone on %s of every 100 possessions" % (r.get("opp") or "the opponent", _n(100 * v)) if v >= 0.06 else None,
    "snap_x_bs_ppp": lambda v, r: "%s gives up %s points per 100 ball screens, among the most in the league" % (r.get("opp") or "the opponent", _n(100 * v)) if v >= 1.179 else None,
    "snap_bh_poss": lambda v, r: "he has run %s ball screens' worth of possessions as the handler this season" % format(int(v), ",") if v >= 662 else None,
})
FAMILY = {"sq_over10": "sq", "sq_n10": "sqn", "sq3_over": "sq", "xsq_q": "xsq", "xsq_over": "xsq", "xsq3_share": "xsq", "db_pts": "db", "db_ast": "db",
          "xdb_pts": "mu", "xdb_fg": "mu", "xdb_ast": "mua", "bp_start": "min", "bp_watch": "bp", "snap_grav": "grav", "snap_lev_create": "grav",
          "snap_x_zone": "xdef", "snap_x_bs_ppp": "xdef", "snap_bh_poss": "role", "to_rk_use": "role", "to_rk_ast": "role", "to_use": "out", "sq_over": "sq", "sq_q": "sq", "sq_n": "sqn", "mu_top_soft": "mu", "mu_soft_pts": "mu", "mu_soft_tpm": "mu3", "mu_soft_tpa": "mu3", "mu_soft_ast": "mua", "mu_h_pts": "muh",
          "min_l5": "min", "min_szn": "min", "min_l1r": "min", "out_pts": "out", "o_st": "out", "o_min_same": "out", "o_ast": "out", "o_reb": "out", "o_tpm": "out",
          "x_out_pts": "xout", "x_out_min": "xout", "x_o_st": "xout", "x_o_reb": "xout", "ml_m_l10": "form", "ml_strk": "form"}
SAY_MORE = []                 # (column test, sayer) added by the matchup columns (build/nba_match.py)


def sayer(c):
    f = SAY.get(c)
    if f:
        return f
    for test, g in SAY_MORE:
        if test(c):
            return lambda v, r, c=c, g=g: g(c, v, r)
    return None


# said when nothing in his situation has a record of its own to quote: the plain facts of it, in his order --
# who guards him, who is out and where that leaves him, where and on what rest, then his minutes
FACTS = ("mu_top_soft", "mu_soft_pts", "to_rk_use", "out_pts", "o_min_same", "x_out_pts", "rest", "home", "min_l5", "st_l5",
         "ml_out_pts", "ml_o_out_pts", "ml_m_l10", "ml_home", "ml_strk")
FIRST = {"mu": 1.0, "mu3": 1.0, "mua": 1.0, "muh": 1.0, "out": 1.0, "role": 1.0, "xout": 0.5, "xsq": 0.5, "xdef": 0.5, "sq": 0.5, "db": 0.5}     # his order, between equals


def reasons(S, T, B, words=("take", "lean"), top=2):
    """{row number: the excerpt} for the rows worded TAKE or LEAN: his situation, then the record of calls in it"""
    out = {}
    rec, base, tier = S["rec"], S.get("base") or {}, S.get("tier") or {}
    mk, rg, wd = T.mkt.values, T.rg.values, T.word.values
    cols = [c for c in B if sayer(c)]
    num = lambda x: format(int(round(x)), ",")       # noqa: E731
    allm = {}
    for k, v in tier.items():
        w, _m, g = k.split("|")
        x = allm.setdefault((w, g), [0, 0])
        x[0] += v[0]
        x[1] += v[1]
    for i in np.where(np.isin(wd, words))[0]:
        b0 = base.get("%s|%s" % (mk[i], rg[i]))
        row = T.iloc[i].to_dict()
        found, cold = [], set()
        if b0 and b0[0] >= 300:
            p0 = b0[1] / b0[0]
            for c in cols:
                b = B[c][i]
                if b < 0:
                    continue
                r = rec.get("%s|%s|%s|%d" % (c, mk[i], rg[i], b))
                if not r or r[0] < 150:
                    continue
                d = r[1] / r[0] - p0
                z = d / math.sqrt(max(p0 * (1 - p0), 1e-4) / r[0])
                if z <= -1.5:
                    cold.add(c)                      # calls in this situation have hit less: never said as a reason
                if z < 1.0 or d < 0.01:
                    continue
                v = row.get(c)
                t = sayer(c)(float(v), row) if v == v and v is not None else None
                if t:
                    strong = z >= Z_MIN and d >= 0.03                # clearly more often, and by three calls in a hundred
                    found.append((strong, z + FIRST.get(FAMILY.get(c, c), 0.0), c, t, r))
        found.sort(key=lambda x: (-x[0], -x[1]))
        said, fams = [], set()
        for strong, z, c, t, r in found:
            f = FAMILY.get(c, c)
            if f in fams:
                continue
            fams.add(f)
            said.append((t, r))
            if len(said) == top:
                break
        if said:
            # the record is the first situation's own: calls of this market, at this kind of price, in that same setup
            r = said[0][1]
            tail = "Calls like this have hit %s of %s this season." % (num(r[1]), num(r[0]))
        else:
            for c in FACTS:
                v = row.get(c)
                if c in cold or v is None or v != v or FAMILY.get(c, c) in fams:
                    continue
                t = SAY[c](float(v), row)
                if t:
                    fams.add(FAMILY.get(c, c))
                    said.append((t, None))
                    if len(said) == top:
                        break
            tr = tier.get("%s|%s|%s" % (wd[i], mk[i], rg[i]))
            if not tr or tr[0] < 30:                 # a market with few of its own yet: the word's record in this group, every market
                tr = allm.get((wd[i], rg[i]))
            tail = "Calls like this have hit %s of %s this season." % (num(tr[1]), num(tr[0])) if tr and tr[0] >= 30 else ""        # one wording
        if not said:
            continue                                 # a record alone is not a reason
        t = " and ".join(x[0] for x in said)
        out[i] = (t[0].upper() + t[1:] + ". " + tail).strip()
    return out


# ------------------------------------------------------------- each night ---
def results():
    """every finished game this season off the box scores: {gid: (away, home, away pts, home pts, {pid: line})}"""
    import nba_box
    out = {}
    for gid, x in nba_box.load(nba_box.CUR).items():
        got = {str(r[0]): {"pts": r[5], "reb": r[6], "ast": r[7], "tpm": r[8], "blk": r[13] if len(r) > 13 else 0} for r in x[5] if (r[4] or 0) > 0}
        out[str(gid)] = (x[1], x[2], x[3], x[4], got)
    return out


PARTS = {"pr": ("pts", "reb"), "pa": ("pts", "ast"), "ra": ("reb", "ast"), "pra": ("pts", "reb", "ast")}


def grade(T, RES):
    """did each call hit (1.0 / 0.0; empty where the man did not play, the pair tied or the game is not in)"""
    def val(g, pid, k):
        m = g.get(str(pid))
        if m is None:
            return None
        return sum(m[x] for x in PARTS[k]) if k in PARTS else m.get(k)
    hit = []
    for gid, pid, m, n in zip(T.gid.values, T.pid.values, T.mkt.values, T.N.values):
        r = RES.get(str(gid))
        h = None
        if r is not None:
            if m == "ml":
                if r[2] != r[3]:
                    h = float((pid == r[0]) == (r[2] > r[3]))
            elif m.startswith("h2h_"):
                a, b = str(pid).split("|")
                x, y = val(r[4], a, m[4:]), val(r[4], b, m[4:])
                h = None if x is None or y is None or x == y else float(x > y)
            elif m == "tog":
                a, b = str(pid).split("|")
                x, y = val(r[4], a, "pts"), val(r[4], b, "pts")
                h = None if x is None or y is None else float(x + y >= n)
            else:
                x = val(r[4], pid, m)
                h = None if x is None else float(x >= n)
        hit.append(np.nan if h is None else h)
    return np.array(hit, float)


def main():
    dry = "--dry" in sys.argv
    sys.path.insert(0, os.path.join(D, "build"))
    S = load_state()
    now = dt.datetime.now(dt.timezone.utc)
    pend = os.path.join(DIR, "pending")
    os.makedirs(pend, exist_ok=True)
    try:
        N = pd.read_parquet(os.path.join(DIR, "now.parquet"))
    except (OSError, ValueError):
        N = pd.DataFrame()
    # 1. a game about to tip: its rows as last scored are kept until the night is graded
    kept = 0
    if len(N):
        N["sel"] = True
        tips = pd.to_datetime(N.tip, utc=True)
        for gid, g in N[(tips > now) & (tips <= now + dt.timedelta(minutes=SOON))].groupby("gid"):
            kept += 1
            if not dry:
                g.dropna(axis=1, how="all").to_parquet(os.path.join(pend, "%s.parquet" % gid), index=False)
    # 2. every night that is over, oldest first: graded, learned from, written to the ledger
    P = []
    for f in sorted(os.listdir(pend)):
        if f.endswith(".parquet"):
            P.append(pd.read_parquet(os.path.join(pend, f)).assign(_f=f))
    learned = []
    if P:
        P = pd.concat(P, ignore_index=True)
        RES = results()
        today = (now - dt.timedelta(hours=10)).strftime("%Y-%m-%d")
        for night, t in P.groupby("date", sort=True):
            gids = set(t.gid)
            old = night < (now - dt.timedelta(hours=58)).strftime("%Y-%m-%d")
            if night >= today or (not gids <= set(RES) and not old):
                break                                   # nights are learned in order: a later one waits for this one
            files = sorted(set(t._f))
            t = t.drop(columns="_f").reset_index(drop=True)
            if night > (S.get("last") or ""):
                t["hit"] = grade(t, RES)
                if t.hit.notna().any():
                    W, L = step(S, t, night)
                    learned.append(L)
                    if not dry:
                        keep_ledger(L)
            if not dry:
                for f in files:
                    os.remove(os.path.join(pend, f))
    # 3. tonight, worded from everything learned so far
    out = {"at": now.strftime("%Y-%m-%dT%H:%MZ"), "nights": S["nights"], "through": S.get("last"), "games": {}}
    n = {"take": 0, "lean": 0, "pass": 0}
    if len(N) and S["cuts"]["lean"]:
        T = N[pd.to_datetime(N.tip, utc=True) > now].reset_index(drop=True)
        if len(T):
            W, B, _ = word(S, T)
            why = reasons(S, W, B)
            for i, (gid, oid, w, g) in enumerate(zip(W.gid.values, W.oid.values, W.word.values, W.grp.values)):
                n[w] += 1
                G = out["games"].setdefault(str(gid), {})
                if w != "pass" and oid:
                    G[oid] = [w, g, why.get(i, "")]
    if not dry:
        if learned:
            save_state(S)
        json.dump(out, open(os.path.join(DIR, "words.json"), "w"), separators=(",", ":"), sort_keys=True)
    print("nba_loop: %d games kept for grading, %d nights learned (%s), through %s; tonight TAKE %d, LEAN %d, PASS %d, with a reason %d" % (
        kept, len(learned), ", ".join("%s TAKE %d-%d LEAN %d-%d" % (L["night"], *L["words"]["take"], *L["words"]["lean"]) for L in learned) or "none",
        S.get("last") or "never", n["take"], n["lean"], n["pass"], sum(1 for G in out["games"].values() for v in G.values() if v[2])))


if __name__ == "__main__":
    main()
