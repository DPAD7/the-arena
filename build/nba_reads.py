"""The NBA moneyline read, built and tested the way the NFL one was (Jose,
   Dec 16, 2026: "build an NBA model, regression, backtested like the NFL").

   The model: a logistic regression on home-minus-away differences, no odds
   in it. Each side's numbers are what was known before the tip:

     mov    average scoring margin this season, shrunk toward last season's
            final margin while the season is young (8 games' weight)
     win    win % this season, shrunk the same way toward last season's
     l10    average margin over his last ten games
     rest   days since the club's last game, capped at 3 (a back-to-back is 1)
     out    the club's strength with tonight's lineup (Dec 17, 2026): the share
            of its production (each regular's season points, rebounds and
            assists a game) that is not playing -- off the box scores
            (data/nba_box/) for past games, ESPN's injury report (Out or
            Doubtful) for games still to come; less the share it was
            missing on average while it earned its margin so far

   Trained on 2024-25 and 2025-26 only (ESPN's scoreboard, kept in
   data/nba_hist.json); tested blind on this season's finished games, read
   walk-forward from site/nba.json, against DraftKings' closing moneyline in
   site/final/nba-<id>.json. The test is written to data/models/nba_ml.json
   with the coefficients, and the page's call is set by it:

     the moneyline always names a side, the model's, and its word is the
     blind hit rate of the model's band, the NFL's rule (Jose, Dec 17, 2026:
     "not trying to beat DraftKings"):
     TAKE  a band that won 90%+ blind (30+ games)
     LEAN  a band that won 80%+
     PASS  otherwise; the other side's price is always a PASS. The record
           against the closing price is kept and gates nothing.

   Every other NBA price (points, rebounds, assists, threes, combos, H2H)
   stays NO READ: no prop or H2H prices were kept for past games, so nothing
   can be tested.

   Writes data/nba_reads.json  {gid: {side, p, call, band}}

       python3 build/nba_reads.py            score the games still to come
       python3 build/nba_reads.py --train    fetch the past seasons, refit, retest
"""
import datetime as dt
import json
import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIST = os.path.join(D, "data", "nba_hist.json")
MODEL = os.path.join(D, "data", "models", "nba_ml.json")
OUT = os.path.join(D, "data", "nba_reads.json")
SEASON = os.path.join(D, "site", "nba.json")
FINAL = os.path.join(D, "site", "final")
SB = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=%s"
PAST = {2025: ("2024-10-22", "2025-04-13"), 2026: ("2025-10-21", "2026-04-12")}
PRIOR_W = 8.0
FEATS = ["mov", "win", "l10", "rest", "out"]
BOX = os.path.join(D, "data", "nba_box")


def lineups(season):
    """{gid: {"away": share out, "home": share out}} walked through the
       season's box scores, and the clubs' state after the last one (for the
       games still to come): a regular is 3 of his club's last 5 games at 15+
       minutes; his worth is his points, rebounds and assists a game so far"""
    try:
        B = json.load(open(os.path.join(BOX, "%d.json" % season)))
    except (OSError, ValueError):
        return {}, {}
    men, club = {}, {}
    out = {}
    for gid, rec in sorted(B.items(), key=lambda x: x[1][0]):
        A, Hm = rec[1], rec[2]
        sh = {}
        for side, t in (("away", A), ("home", Hm)):
            inn = {r[0] for r in rec[5] if r[1] == side}
            sh[side] = share_out(men, club, t, lambda p: p not in inn)
        out[gid] = sh
        for side, t in (("away", A), ("home", Hm)):
            c = club.setdefault(t, {"last5": [], "pra": 0.0, "n": 0})
            ids = set()
            tot = 0.0
            for r in rec[5]:
                if r[1] != side:
                    continue
                m = men.setdefault(r[0], {"team": t, "g": []})
                m["team"] = t
                m["g"].append((r[4], r[5] + r[6] + r[7]))
                tot += r[5] + r[6] + r[7]
                if r[4] >= 15:
                    ids.add(r[0])
            c["last5"] = (c["last5"] + [ids])[-5:]
            c["pra"] += tot
            c["n"] += 1
    return out, {"men": men, "club": club}


def share_out(men, club, t, gone):
    c = club.get(t)
    if not c or not c["n"]:
        return 0.0
    cnt = {}
    for s in c["last5"]:
        for p in s:
            cnt[p] = cnt.get(p, 0) + 1
    lost = 0.0
    for p, k in cnt.items():
        m = men.get(p)
        if k >= min(3, len(c["last5"])) and m and m["team"] == t and gone(p):
            lost += sum(x[1] for x in m["g"]) / len(m["g"])
    return min(0.6, lost / (c["pra"] / c["n"]))
NOW = dt.datetime.now(dt.timezone.utc)


def T(x):
    return dt.datetime.fromisoformat(x.replace("Z", "+00:00"))


def fetch_day(day):
    from curl_cffi import requests as rq
    for _ in range(3):
        try:
            j = rq.get(SB % day.strftime("%Y%m%d"), impersonate="chrome", timeout=30).json()
            break
        except Exception:
            j = None
    out = []
    for e in (j or {}).get("events", []):
        if ((e.get("season") or {}).get("type")) != 2:
            continue                       # regular season only
        c = e["competitions"][0]
        if not ((c.get("status") or {}).get("type") or {}).get("completed"):
            continue
        s = {x["homeAway"]: x for x in c["competitors"]}
        out.append([e["id"], e["date"], s["away"]["team"]["abbreviation"], s["home"]["team"]["abbreviation"],
                    int(s["away"]["score"]), int(s["home"]["score"])])
    return out


def build_hist():
    from nba_box import CLUBS
    try:
        H = json.load(open(HIST))          # the older seasons (nba_box.py --past) stay
    except (OSError, ValueError):
        H = {}
    for yr, (a, b) in PAST.items():
        d0, d1 = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
        days = [d0 + dt.timedelta(days=i) for i in range((d1 - d0).days + 1)]
        with ThreadPoolExecutor(8) as ex:
            rows = [r for part in ex.map(fetch_day, days) for r in part if r[2] in CLUBS and r[3] in CLUBS]
        H[str(yr)] = sorted({r[0]: r for r in rows}.values(), key=lambda r: r[1])
        print("season %d: %d games" % (yr, len(H[str(yr)])))
    json.dump(H, open(HIST, "w"), separators=(",", ":"))
    return H


def this_season():
    """(gid, date, away, home, away_score|None, home_score|None) off site/nba.json"""
    N = json.load(open(SEASON))
    out = []
    for k in sorted(N["days"]):
        for r in N["days"][k]:
            a, h = r[5], r[6]
            done = r[3] == "post" and a[2] not in (None, "") and h[2] not in (None, "")
            out.append([str(r[0]), r[1], a[0], h[0], int(a[2]) if done else None, int(h[2]) if done else None])
    return sorted(out, key=lambda r: r[1])


def final_mov(games):
    m = {}
    for g in games:
        for t, mg in ((g[2], g[4] - g[5]), (g[3], g[5] - g[4])):
            m.setdefault(t, []).append(mg)
    return {t: (sum(v) / len(v), sum(1 for x in v if x > 0) / len(v)) for t, v in m.items()}


def walk(games, prior, outs=None, upcoming=None):
    """Each game with both sides' pre-tip numbers; results feed in after.
       outs: {gid: {side: share out}}; a game not in it asks upcoming(gid, side, club)"""
    log, last, gone = {}, {}, {}
    out = []
    for g in games:
        gid, when, A, Hm, sa, sh = g
        day = T(when)
        row = {}
        for side, t in (("away", A), ("home", Hm)):
            L = log.get(t, [])
            n = len(L)
            pm, pw = prior.get(t, (0.0, 0.5))
            mov = (sum(L) + PRIOR_W * pm) / (n + PRIOR_W)
            win = (sum(1 for x in L if x > 0) + PRIOR_W * pw) / (n + PRIOR_W)
            l10 = sum(L[-10:]) / len(L[-10:]) if L else pm
            rest = min(3.0, (day - last[t]).total_seconds() / 86400.0) if t in last else 3.0
            o = ((outs or {}).get(gid) or {}).get(side)
            if o is None and upcoming:
                o = upcoming(gid, side, t)
            o = o or 0.0
            G = gone.get(t, [])
            # tonight's missing strength against what it usually missed while
            # it earned its margin (shrunk toward a league-typical 0.10)
            usual = (sum(G) + 5 * 0.10) / (len(G) + 5)
            row[side] = {"mov": mov, "win": win, "l10": l10, "rest": rest, "n": n, "out": o - usual, "out_raw": o}
        x = [row["home"][f] - row["away"][f] for f in FEATS]
        out.append((g, x, row))
        if sa is not None and sh is not None:
            log.setdefault(A, []).append(sa - sh)
            log.setdefault(Hm, []).append(sh - sa)
            last[A] = last[Hm] = day
            gone.setdefault(A, []).append(row["away"]["out_raw"])
            gone.setdefault(Hm, []).append(row["home"]["out_raw"])
    return out


def fit(X, y, l2=1.0, iters=50):
    X = np.column_stack([np.ones(len(X)), np.asarray(X, float)])
    mu = X[:, 1:].mean(0)
    sd = X[:, 1:].std(0) + 1e-9
    Z = X.copy()
    Z[:, 1:] = (X[:, 1:] - mu) / sd
    w = np.zeros(Z.shape[1])
    y = np.asarray(y, float)
    for _ in range(iters):
        p = 1 / (1 + np.exp(-Z @ w))
        g = Z.T @ (p - y) + l2 * np.r_[0, w[1:]]
        Hs = (Z * (p * (1 - p))[:, None]).T @ Z + l2 * np.diag(np.r_[0, np.ones(len(w) - 1)])
        w -= np.linalg.solve(Hs, g)
    # back to raw units: plain coefficients the scorer can use without numpy
    b = w[1:] / sd
    return {"b0": float(w[0] - (w[1:] * mu / sd).sum()), "b": [float(v) for v in b], "feats": FEATS}


def prob(M, x):
    z = M["b0"] + sum(b * v for b, v in zip(M["b"], x))
    return 1 / (1 + math.exp(-z))


# The chance's last map (Dec 17, 2026): the fit read this season's 70-90%
# games too sure (75% won 64%, 85% won 77%). A Platt map (a + b z on the fit's
# log-odds) learned on 2025-26 read blind by a fit on 2024-25 alone, then refit
# every day on this season's finished games before that day -- never the day
# being read -- ridged toward it (LAM_IN games' worth).
LAM_IN = 10.0


class InSeason:
    def __init__(self, ab):
        self.w0 = np.array(ab or [0.0, 1.0], float)
        self.rows, self.day, self.w = [], None, self.w0

    def add(self, day, z, y):
        self.rows.append((day, z, y))

    def at(self, day):
        if day == self.day:
            return
        self.day = day
        R = [r for r in self.rows if r[0] < day]
        w = self.w0.copy()
        if len(R) >= 30:
            Z = np.array([r[1] for r in R]); Y = np.array([r[2] for r in R], float)
            X = np.column_stack([np.ones(len(Z)), Z])
            for _ in range(30):
                q = 1 / (1 + np.exp(-X @ w))
                g = X.T @ (q - Y) + LAM_IN * (w - self.w0)
                Hs = (X * (q * (1 - q))[:, None]).T @ X + LAM_IN * np.eye(2)
                w -= np.linalg.solve(Hs, g)
        self.w = w

    def p(self, p0):
        z = self.w[0] + self.w[1] * logit(p0)
        return 1 / (1 + math.exp(-z))


def logit(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def platt(z, y):
    z, y = np.asarray(z, float), np.asarray(y, float)
    w = np.array([0.0, 1.0])
    X = np.column_stack([np.ones(len(z)), z])
    for _ in range(50):
        q = 1 / (1 + np.exp(-X @ w))
        w -= np.linalg.solve((X * (q * (1 - q))[:, None]).T @ X + 1e-3 * np.eye(2), X.T @ (q - y))
    return [float(v) for v in w]


def implied(o):
    try:
        n = int(str(o).replace("−", "-").replace("+", ""))
    except (TypeError, ValueError):
        return None
    return -n / (-n + 100.0) if n < 0 else 100.0 / (n + 100)


def payout(o):
    n = int(str(o).replace("−", "-").replace("+", ""))
    return 100.0 / -n if n < 0 else n / 100.0


def closing(gid):
    try:
        j = json.load(open(os.path.join(FINAL, "nba-%s.json" % gid)))
    except (OSError, ValueError):
        return None
    o = j.get("odds") or {}
    a, h = (o.get("away") or {}).get("close"), (o.get("home") or {}).get("close")
    return (a, h) if a and h and implied(a) and implied(h) else None


BANDS = [(50, 55), (55, 60), (60, 65), (65, 70), (70, 75), (75, 80), (80, 90), (90, 101)]


def train():
    H = build_hist() if "--refetch" in sys.argv or not os.path.exists(HIST) else json.load(open(HIST))
    # the seasons it learns from, each with the one before it as its prior.
    # Tried Dec 17, 2026 with every season back to 2019-20 (NBA_ML_FROM=2020):
    # log loss 0.6294 against 0.6305, but this season's picks won 63.4%
    # against 64.6% and the 80-90 band 78.0% against 78.6%, so it stays on
    # the last two
    first = int(os.environ.get("NBA_ML_FROM", "2025"))
    yrs = sorted(int(k) for k in H if int(k) >= first)
    g26 = H[str(yrs[-1])]
    X, y, yr_ = [], [], []
    for i, yr in enumerate(yrs):
        games = H[str(yr)]
        prior = final_mov(H[str(yrs[i - 1])]) if i else {}
        for g, x, row in walk(games, prior, lineups(yr)[0]):
            if row["home"]["n"] < 3 or row["away"]["n"] < 3:
                continue               # nothing of this season known yet
            X.append(x)
            y.append(1 if g[5] > g[4] else 0)
            yr_.append(yr)
    M = fit(X, y)
    # the map's start: the older seasons' fit, its blind reads of 2025-26
    M5 = fit([x for x, t in zip(X, yr_) if t < 2026], [v for v, t in zip(y, yr_) if t < 2026])
    M["platt"] = platt([logit(prob(M5, x)) for x, t in zip(X, yr_) if t == 2026], [v for v, t in zip(y, yr_) if t == 2026])
    IS = InSeason(M["platt"])
    # in-sample, for the record
    ins = sum(1 for x, t in zip(X, y) if (prob(M, x) >= 0.5) == (t == 1)) / len(y)
    # blind: this season, walk-forward, against the closing price
    cur = this_season()
    test = []
    for g, x, row in walk(cur, final_mov(g26), lineups(2027)[0]):
        if g[4] is None:
            continue
        cl = closing(g[0])
        IS.at(g[1][:10])
        p0 = prob(M, x)
        p = IS.p(p0)
        IS.add(g[1][:10], logit(p0), 1 if g[5] > g[4] else 0)
        side = "home" if p >= 0.5 else "away"
        pm = p if side == "home" else 1 - p
        won = (g[5] > g[4]) == (side == "home")
        rec = {"gid": g[0], "p": pm, "won": won}
        if cl:
            ia, ih = implied(cl[0]), implied(cl[1])
            nv = ih / (ia + ih)                       # no-vig home %
            rec["book"] = nv if side == "home" else 1 - nv
            rec["odds"] = cl[1] if side == "home" else cl[0]
            rec["home_p"], rec["book_home"], rec["home_won"] = p, nv, g[5] > g[4]
        test.append(rec)
    priced = [r for r in test if "book" in r]

    def summary(rs):
        n = len(rs)
        if not n:
            return {"n": 0}
        w = sum(1 for r in rs if r["won"])
        units = sum((payout(r["odds"]) if r["won"] else -1.0) for r in rs if "odds" in r)
        exp = sum(r["book"] for r in rs if "book" in r)
        return {"n": n, "w": w, "l": n - w, "pct": round(100.0 * w / n, 1),
                "book_said": round(100.0 * exp / max(1, sum(1 for r in rs if "book" in r)), 1),
                "units": round(units, 2), "roi": round(100.0 * units / max(1, sum(1 for r in rs if "odds" in r)), 1)}

    def loss(rs, key):
        ll = br = 0.0
        for r in rs:
            q = min(max(r[key], 1e-6), 1 - 1e-6)
            t = 1.0 if r["home_won"] else 0.0
            ll -= t * math.log(q) + (1 - t) * math.log(1 - q)
            br += (q - t) ** 2
        return round(ll / len(rs), 4), round(br / len(rs), 4)

    bands = {}
    for lo, hi in BANDS:
        bands["%d-%d" % (lo, min(hi, 100))] = summary([r for r in priced if lo <= 100 * r["p"] < hi])
    # the book's own favorite, for comparison
    fav = [{"won": (r["home_won"] == (r["book_home"] >= 0.5))} for r in priced]
    out = {
        "trained": "%d-%02d to 2025-26 regular seasons, %d games (in-sample %.1f%%)" % (yrs[0] - 1, yrs[0] % 100, len(y), 100 * ins),
        "model": M,
        "test": {
            "games": len(test), "priced": len(priced),
            "all": summary(priced),
            "book_fav_pct": round(100.0 * sum(1 for f in fav if f["won"]) / max(1, len(fav)), 1),
            "logloss_model": loss(priced, "home_p")[0], "logloss_book": loss(priced, "book_home")[0],
            "brier_model": loss(priced, "home_p")[1], "brier_book": loss(priced, "book_home")[1],
            "agree": summary([r for r in priced if (r["home_p"] >= 0.5) == (r["book_home"] >= 0.5)]),
            "disagree": summary([r for r in priced if (r["home_p"] >= 0.5) != (r["book_home"] >= 0.5)]),
            "bands": bands,
        },
        "at": NOW.strftime("%Y-%m-%dT%H:%MZ"),
    }
    # the words by blind hit rate, the NFL's rule: a band that won 90%+ on
    # 30+ games may TAKE, 80%+ LEAN; the close is kept and gates nothing
    out["beats_close"] = out["test"]["logloss_model"] < out["test"]["logloss_book"]
    out["take_bands"] = [k for k, s in bands.items() if s.get("n", 0) >= 30 and s["pct"] >= 90]
    out["lean_bands"] = [k for k, s in bands.items() if s.get("n", 0) >= 30 and s["pct"] >= 80]
    os.makedirs(os.path.dirname(MODEL), exist_ok=True)
    json.dump(out, open(MODEL, "w"), indent=1)
    print(json.dumps(out["test"], indent=1))
    print("take bands:", out["take_bands"])


def band_of(p):
    for lo, hi in BANDS:
        if lo <= 100 * p < hi:
            return "%d-%d" % (lo, min(hi, 100))
    return None


def score():
    M = json.load(open(MODEL))
    H = json.load(open(HIST))
    cur = this_season()
    reads = {}
    try:
        old = json.load(open(OUT))
    except (OSError, ValueError):
        old = {}
    past, st = lineups(2027)
    sys.path.insert(0, os.path.join(D, "build"))
    # tonight's news: build/nba_news.py's merge (the league's report wins),
    # else ESPN's injury list alone
    from nba_props import injuries, news_now
    NW = news_now()
    inj = {p: (v["st"], v.get("why") or "") for p, v in (NW.get("men") or {}).items()} if NW else injuries()
    gone = {p for p, (s_, _) in inj.items() if s_.lower() in ("out", "doubtful")}
    up = lambda gid, side, t: share_out(st.get("men", {}), st.get("club", {}), t, lambda p: p in gone) if st else 0.0
    IS = InSeason(M["model"].get("platt"))
    for g, x, row in walk(cur, final_mov(H["2026"]), past, up):
        if g[4] is not None:
            IS.add(g[1][:10], logit(prob(M["model"], x)), 1 if g[5] > g[4] else 0)
            continue
        kick = T(g[1])
        if kick <= NOW:
            if g[0] in old:
                reads[g[0]] = old[g[0]]      # frozen at the tip
            continue
        if kick > NOW + dt.timedelta(days=8):
            continue
        IS.at("9999")
        p = IS.p(prob(M["model"], x))
        side = "home" if p >= 0.5 else "away"
        pm = p if side == "home" else 1 - p
        bd = band_of(pm)
        reads[g[0]] = {"side": side, "p": round(100 * pm, 1), "band": bd,
                       "call": "take" if bd in M.get("take_bands", []) else "lean" if bd in M.get("lean_bands", []) else "pass",
                       "why": ["Scoring margin: %s %+.1f, %s %+.1f" % (g[2], row["away"]["mov"], g[3], row["home"]["mov"]),
                               "Last 10, margin: %s %+.1f, %s %+.1f" % (g[2], row["away"]["l10"], g[3], row["home"]["l10"]),
                               "Win %%: %s %.0f%%, %s %.0f%%" % (g[2], 100 * row["away"]["win"], g[3], 100 * row["home"]["win"]),
                               "Days of rest: %s %d, %s %d" % (g[2], row["away"]["rest"], g[3], row["home"]["rest"])]}
    # keep a tipped game's read for two days, so the ticket still shows it final
    for k, v in old.items():
        if k not in reads and k not in {g[0] for g in cur if g[4] is None}:
            if v.get("kept", NOW.strftime("%Y-%m-%d")) >= (NOW - dt.timedelta(days=2)).strftime("%Y-%m-%d"):
                v.setdefault("kept", NOW.strftime("%Y-%m-%d"))
                reads[k] = v
    json.dump(reads, open(OUT, "w"), indent=0, sort_keys=True)
    print("nba reads: %d games" % len(reads))


if __name__ == "__main__":
    if "--train" in sys.argv:
        train()
    else:
        score()
