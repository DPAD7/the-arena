"""The prices the rushing touchdown read is held against (build/rush_td.py,
   Dec 16, 2026): every quarterback's anytime touchdown price the books closed
   at, NFL 2020 on, off BettingPros' public archive (market 78, the same feed
   as data/ptd_odds.json and close_prices.py).

   One row a passer a game in data/rtd_hist/nfl_prices.parquet:

     game_id    nflverse's game id
     gsis       nflverse's player id, tied from BettingPros' own player id
                (FantasyPros') through DynastyProcess' public id table, never
                by the written name
     book       12 DraftKings, else 10 FanDuel, else 0 their consensus
     cost       the last price that book posted before kickoff (American)
     open       the first price posted (any book)

   A QB's anytime touchdown is a rushing touchdown in practice (a passer
   catches one a season or two); the test grades it as the book does, any
   touchdown he scores.

   College has no archive: BettingPros holds no college anytime touchdown
   prices, so the college read is held only against the board's own prices
   of this season (site/prices/<id>.json, kept from Dec 2026).

       python3 build/rush_td_market.py [--season 2026]
"""
import io
import json
import math
import os
import sys
import time

import pandas as pd

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(D, "data", "rtd_hist", "nfl_prices.parquet")
BP = "https://api.bettingpros.com/v3/"
BPKEY = {"x-api-key": "CHi8Hy5CEE4khd46XNYL23dCFX96oUdw6qOt1Dnh"}   # BettingPros' own public site key
IDS = "https://raw.githubusercontent.com/dynastyprocess/data/master/files/db_playerids.csv"
GAMES = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
BPT = {"LAR": "LA", "JAC": "JAX", "WSH": "WAS"}
FIRST = 2020
BOOKS = (12, 10, 0)

try:
    from curl_cffi import requests as _rq
    S = _rq.Session(impersonate="chrome")
except Exception:
    import requests as _rq
    S = _rq.Session()


def get(url, headers=None):
    for i in range(4):
        try:
            r = S.get(url, headers=headers or {}, timeout=60)
            if r.status_code == 200:
                return r
        except Exception:
            pass
        time.sleep(2 * (i + 1))
    return None


def events(season):
    out = []
    for wk in range(1, 23):
        r = get(BP + "events?sport=NFL&week=%d&season=%d" % (wk, season), BPKEY)
        ev = (r.json() if r else {}).get("events") or []
        out += ev
    return out


def offers(ids):
    r = get(BP + "offers?sport=NFL&market_id=78&event_id=%s&location=MD&limit=50" % ",".join(str(i) for i in ids), BPKEY)
    return (r.json() if r else {}).get("offers") or []


def _lo(o):
    p = (-o / (-o + 100.0)) if o < 0 else 100.0 / (o + 100)
    return math.log(p / (1 - p))


def sane(r):
    """a price that is a pregame price: early 2021 holds DraftKings prices read
       in play (Josh Allen +125 at the open, +7500 at the "close"), and the
       consensus posts settled markets at -9900 / +4900. A close more than 1.2
       in log-odds from its own open, or shorter than -1000, is not a pregame
       price and is left out."""
    if r.cost <= -1000:
        return False
    if r.open == r.open and r.open is not None and abs(_lo(r.cost) - _lo(r.open)) > 1.2:
        return False
    return True


def main():
    seasons = [int(sys.argv[sys.argv.index("--season") + 1])] if "--season" in sys.argv else None
    G = pd.read_csv(io.BytesIO(get(GAMES).content), low_memory=False)
    G = G[G.season >= FIRST]
    I = pd.read_csv(io.BytesIO(get(IDS).content), usecols=["fantasypros_id", "gsis_id", "position"], dtype=str)
    fp2g = {str(int(float(f))): g for f, g in zip(I.fantasypros_id, I.gsis_id) if f == f and g == g}
    try:
        old = pd.read_parquet(OUT)
    except Exception:
        old = pd.DataFrame()
    todo = seasons or list(range(FIRST, int(G.season.max()) + 1))
    rows, miss = [], 0
    for s in todo:
        ev = events(s)
        gs = G[G.season == s]
        key = {}
        for r in gs.itertuples():
            key[(r.home_team, r.away_team)] = key.get((r.home_team, r.away_team), []) + [(r.gameday, r.game_id)]
        emap = {}
        for e in ev:
            h, v = BPT.get(e["home"], e["home"]), BPT.get(e["visitor"], e["visitor"])
            c = key.get((h, v)) or []
            day = (e.get("scheduled") or "")[:10]
            # the same two clubs twice in a season: the nearer date
            best = min(c, key=lambda x: abs(pd.Timestamp(x[0]) - pd.Timestamp(day)).days) if c else None
            if best and abs(pd.Timestamp(best[0]) - pd.Timestamp(day)).days <= 3:
                emap[e["id"]] = best[1]
        ids = sorted(emap)
        n0 = len(rows)
        for i in range(0, len(ids), 8):
            for o in offers(ids[i:i + 8]):
                gid = emap.get(o.get("event_id"))
                qbs = {p["id"]: p for p in o.get("participants", []) if (p.get("player") or {}).get("position") == "QB"}
                for sel in o.get("selections", []):
                    p = qbs.get(sel.get("participant"))
                    if not p:
                        continue
                    g = fp2g.get(str(p["id"]))
                    if not g:
                        miss += 1
                        continue
                    bk = {b["id"]: b for b in sel.get("books", [])}
                    for b in BOOKS:
                        ln = [l for l in (bk.get(b) or {}).get("lines", []) if l.get("cost") is not None]
                        if ln:
                            l = max(ln, key=lambda l: l.get("updated") or "")
                            op = (sel.get("opening_line") or {}).get("cost")
                            rows.append(dict(game_id=gid, season=s, gsis=g, name=p.get("name"), book=b, cost=int(l["cost"]),
                                             open=None if op is None else int(op), updated=l.get("updated")))
                            break
        print("%d: %d events tied to games, %d QB prices" % (s, len(emap), len(rows) - n0), flush=True)
    new = pd.DataFrame(rows)
    # a price moved more than 15 minutes after the kickoff is a live price: out
    kick = {r.game_id: pd.Timestamp(r.gameday + " " + str(r.gametime)).tz_localize("America/New_York").tz_convert("UTC")
            for r in G.itertuples() if r.gametime == r.gametime}
    if len(new):
        late = [pd.Timestamp(u).tz_localize("UTC") > kick[g] + pd.Timedelta(minutes=15) if (u and g in kick) else False
                for u, g in zip(new.updated, new.game_id)]
        new = new[~pd.Series(late, index=new.index)]
        new = new[new.apply(sane, axis=1)]
    if len(old) and seasons:
        new = pd.concat([old[~old.season.isin(seasons)], new], ignore_index=True)
    new = new.drop_duplicates(["game_id", "gsis"], keep="last").sort_values(["season", "game_id", "gsis"]).reset_index(drop=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    new.to_parquet(OUT, compression="zstd", index=False)
    print("rush_td_market: %d QB prices (%s), %d unmatched ids" % (len(new), new.groupby("season").size().to_dict(), miss))


if __name__ == "__main__":
    main()
