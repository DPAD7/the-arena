"""DraftKings' closing NBA player prices, every game, off BettingPros.

   The prop read (build/nba_props.py) can only be held against prices kept
   since Dec 16, 2026 (data/nba_prices/), which is one night. BettingPros
   keeps every book's last line on every finished game, so this reads
   DraftKings' (book 12) closing main line on each player market for every
   date of this season, and 2025-26 for a refit check, into

     data/nba_bp/<YYYY-MM-DD>.json   {"events": {bp event id: {"t", "away", "home", "status"}},
                                       "dk": {market: [[event, bp man id, name, club, line,
                                                        over, under, updated], ...]}}

   (the date is the ET game date; over and under are American odds, under
   is blank for the double-double, which DraftKings posts as yes only).

   Markets: pts reb ast tpm blk pr pa ra pra (over/under on the main line)
   and dd. BettingPros carries no triple-double and no alt ladder (20+,
   2+ threes): only DraftKings' main line, so that is what is graded.

   A date is written once every game on it is closed, and never read again,
   so a run only asks about the dates since the last one. A sweep reads the
   days since the last kept one; --all walks both seasons from the start.
   Polite: one request at a time, a pause between them.

   ESPN names for the men in the box scores (data/nba_box/) go to
   data/nba_bp/names.json the same way (one ask per man, once ever), so the
   grader can tie a BettingPros man to the ESPN id within the one game.

       python3 build/nba_bp_prices.py          this season, the days not yet kept
       python3 build/nba_bp_prices.py --all    this season and 2025-26, every day
"""
import datetime as dt
import glob
import json
import os
import sys
import time

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(D, "data", "nba_bp")
NAMES = os.path.join(DIR, "names.json")
BP = "https://api.bettingpros.com/v3/"
HDR = {"x-api-key": "CHi8Hy5CEE4khd46XNYL23dCFX96oUdw6qOt1Dnh",   # BettingPros' own public site key
       "User-Agent": "Mozilla/5.0"}
DK = 12
MARKETS = {"pts": 156, "reb": 157, "ast": 151, "tpm": 162, "blk": 152, "dd": 136,
           "pa": 335, "pr": 336, "ra": 337, "pra": 338}
SEASONS = {2027: ("2026-10-20", None), 2026: ("2025-10-21", "2026-04-12")}
PAUSE = 0.35

try:
    from curl_cffi import requests as _rq     # what the sweep installs
except ImportError:
    import requests as _rq
S = _rq.Session()


def get(url):
    for i in range(5):
        try:
            r = S.get(url, headers=HDR, timeout=40)
            if r.status_code == 200:
                time.sleep(PAUSE)
                return r.json()
            if r.status_code == 429:
                time.sleep(20 * (i + 1))
                continue
        except Exception:
            pass
        time.sleep(3 * (i + 1))
    return None


def path(day):
    return os.path.join(DIR, "%s.json" % day)


def offers(market, ids):
    out, page = [], 1
    while True:
        j = get(BP + "offers?sport=NBA&market_id=%d&event_id=%s&location=MD&limit=50&page=%d" % (market, ":".join(map(str, ids)), page))
        if j is None:
            return None
        out += j.get("offers") or []
        if page >= ((j.get("_pagination") or {}).get("total_pages") or 1):
            return out
        page += 1


def dk_line(sel):
    for b in sel.get("books") or []:
        if b.get("id") == DK:
            ls = [l for l in b.get("lines") or [] if l.get("main")] or b.get("lines") or []
            if ls:
                return ls[0]
    return None


def day(d):
    """one ET date's games and DraftKings' last line on each player market;
       None where a game is not over yet or a read failed"""
    j = get(BP + "events?sport=NBA&date=%s" % d)
    if j is None:
        return None
    ev = {}
    for e in j.get("events") or []:
        if e.get("season_type") not in (None, "REG", "PST"):
            continue
        ev[str(e["id"])] = {"t": e.get("scheduled"), "away": e.get("visitor"), "home": e.get("home"), "status": e.get("status")}
    if any(v["status"] not in ("closed", "complete", "postponed", "cancelled") for v in ev.values()):
        return None
    out = {"date": d, "events": ev, "dk": {}}
    ids = [k for k, v in ev.items() if v["status"] in ("closed", "complete")]
    if not ids:
        return out
    for mk, mid in MARKETS.items():
        o = offers(mid, ids)
        if o is None:
            return None
        rows = []
        for x in o:
            p = (x.get("participants") or [{}])[0]
            side = {}
            for s in x.get("selections") or []:
                l = dk_line(s)
                if l and l.get("cost") is not None:
                    side[s.get("selection")] = l
            a = side.get("over") or side.get("yes")
            if not a:
                continue
            u = side.get("under") or side.get("no")
            if u and u.get("line") != a.get("line"):
                u = None
            rows.append([x.get("event_id"), x.get("player_id"), p.get("name"), (p.get("player") or {}).get("team"),
                         a.get("line"), a.get("cost"), u.get("cost") if u else None, a.get("updated")])
        out["dk"][mk] = rows
    return out


def names():
    """ESPN's name for every man in the box scores, once each"""
    have = {}
    try:
        have = json.load(open(NAMES))
    except (OSError, ValueError):
        pass
    ids = set()
    for f in glob.glob(os.path.join(D, "data", "nba_box", "*.json")):
        for g in json.load(open(f)).values():
            ids |= {r[0] for r in g[5]} | {r[0] for r in g[6]}
    new = 0
    for pid in sorted(ids - set(have)):
        try:
            r = S.get("https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/athletes/%s?lang=en" % pid,
                      headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
            if r.status_code == 200 and r.json().get("displayName"):
                have[pid] = r.json()["displayName"]
                new += 1
        except Exception:
            pass
        time.sleep(0.1)
    if new:
        json.dump(have, open(NAMES, "w"), indent=0, sort_keys=True)
    return new


def main():
    os.makedirs(DIR, exist_ok=True)
    from zoneinfo import ZoneInfo
    yday = (dt.datetime.now(ZoneInfo("America/New_York")) - dt.timedelta(days=1)).date()
    seasons = (2027, 2026) if "--all" in sys.argv else (2027,)
    kept = skipped = 0
    for yr in seasons:
        a, b = SEASONS[yr]
        d, end = dt.date.fromisoformat(a), min(yday, dt.date.fromisoformat(b)) if b else yday
        while d <= end:
            s = d.isoformat()
            if not os.path.exists(path(s)):
                x = day(s)
                if x is None:
                    skipped += 1
                else:
                    json.dump(x, open(path(s), "w"), separators=(",", ":"))
                    kept += 1
                    if "--all" in sys.argv:
                        print(s, len(x["events"]), "games", sum(len(v) for v in x["dk"].values()), "prices", flush=True)
            d += dt.timedelta(days=1)
    n = names()
    print("nba bp prices: %d days kept now, %d not ready, %d names added" % (kept, skipped, n))


if __name__ == "__main__":
    main()
