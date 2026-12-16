"""The NBA season on the board: every game, played and to come, with its
   DraftKings moneyline.

   The NBA page reads the day's games straight off ESPN's scoreboard, which
   carries DraftKings' moneyline only while a game is still to tip -- a
   finished game comes back with no price at all. So this keeps the season
   in one file the page reads, site/nba.json, and each finished game in its
   own settled file, site/final/nba-<id>.json (the shape settle.py writes:
   the status and the score under header.competitions, plus "odds" with
   DraftKings' opening and closing moneyline off ESPN's per-event odds, which
   keep both after the game). Jose, Dec 16, 2026: "every game this season on
   the board with its DraftKings moneyline, and the full schedule ahead".

   ESPN answers a whole month in one read (scoreboard?dates=YYYYMM), so a
   sweep is one read per month still being played and nothing for a month
   whose every game is settled. A finished game is asked about once: its
   settled file is the cache. The Play-In and the playoffs come on as ESPN
   files them, in the months they are played.

       python3 build/nba.py          read what is open, settle what finished
       python3 build/nba.py --dry    say what would change, write nothing
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = "--dry" in sys.argv
OUT = os.path.join(D, "site", "nba.json")
FINAL = os.path.join(D, "site", "final")
ET = ZoneInfo("America/New_York")
NOW = dt.datetime.now(dt.timezone.utc)
SB = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=%s&limit=1000"
ODDS = ("https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events/%s"
        "/competitions/%s/odds?lang=en&region=us")
DK = "100"          # ESPN's provider id for DraftKings
GIVE_UP = dt.timedelta(hours=48)   # a final with no DraftKings line by then is settled without one


def get(u):
    for i in range(3):
        try:
            r = rq.get(u, impersonate="chrome124", timeout=30)
            if r.status_code == 200:
                return r.json()
        except Exception:
            time.sleep(1 + i)
    return None


def T(x):
    return dt.datetime.fromisoformat(x.replace("Z", "+00:00"))


def months():
    """the season's months, October to June"""
    y = NOW.year if NOW.month >= 7 else NOW.year - 1
    return ["%d%02d" % (y, m) for m in (10, 11, 12)] + ["%d%02d" % (y + 1, m) for m in range(1, 7)]


def am(v):
    """+217 / -264 / +100 as DraftKings prints it"""
    t = str(v if v is not None else "").strip().upper()
    if t in ("EVEN", "EV"):
        return "+100"
    return t if re.match(r"^[+\-]\d+$", t) else ""


def live_side(c, ha):
    """the scoreboard's DraftKings price and selection id for one side"""
    o = next((x for x in c.get("odds") or [] if str((x.get("provider") or {}).get("id")) == DK), None)
    m = ((o or {}).get("moneyline") or {}).get(ha) or {}
    now = m.get("close") or m.get("open") or {}
    href = urllib.parse.unquote((now.get("link") or {}).get("href") or "")
    oid = re.search(r"outcomes=([0-9A-Za-z_]+)", href)
    return am(now.get("odds")), oid.group(1) if oid else ""


def row(e, old):
    c = (e.get("competitions") or [{}])[0]
    st = (c.get("status") or e.get("status") or {}).get("type") or {}
    state = st.get("state") or "pre"
    prev = {s: (old[5 + i] if old else None) for i, s in enumerate(("away", "home"))}
    sides = []
    for ha in ("away", "home"):
        t = next((x for x in c.get("competitors") or [] if x.get("homeAway") == ha), {})
        tm = t.get("team") or {}
        rec = next((r.get("summary") for r in t.get("records") or [] if r.get("type") == "total"), "") or ""
        ml, oid = live_side(c, ha)
        if not ml and prev[ha]:
            ml = prev[ha][4]       # DraftKings takes the line down at the tip: keep the last one read
        if state != "pre":
            oid = ""               # nothing left to bet
        sides.append([tm.get("abbreviation") or "", rec, t.get("score") if state != "pre" else None,
                      1 if t.get("winner") else 0, ml, oid])
    nat = next((b for b in c.get("broadcasts") or [] if b.get("market") == "national"), None)
    return [str(e["id"]), e.get("date") or "", (e.get("season") or {}).get("type") or 2, state,
            st.get("shortDetail") or "", sides[0], sides[1], (nat or {}).get("names", [""])[0]]


def dk_odds(gid):
    j = get(ODDS % (gid, gid))
    if not j:
        return None
    it = next((x for x in j.get("items") or [] if str((x.get("provider") or {}).get("id")) == DK), None)
    if not it:
        return {}
    out = {"book": "DraftKings", "spread": it.get("details") or "", "total": it.get("overUnder")}
    for s, k in (("away", "awayTeamOdds"), ("home", "homeTeamOdds")):
        t = it.get(k) or {}
        op = am(((t.get("open") or {}).get("moneyLine") or {}).get("american"))
        cl = am(((t.get("close") or {}).get("moneyLine") or {}).get("american")) or am(t.get("moneyLine"))
        out[s] = {"open": op, "close": cl}
    if not out["away"]["close"] and not out["home"]["close"]:
        return {}
    return out


def settled(e, odds):
    c = (e.get("competitions") or [{}])[0]
    return {"header": {"competitions": [{
        "id": str(e["id"]), "date": e.get("date"), "status": c.get("status") or e.get("status"),
        "competitors": [{"id": x.get("id"), "homeAway": x.get("homeAway"), "winner": x.get("winner"),
                         "score": x.get("score"),
                         "linescores": [{"displayValue": str(int(q["value"])) if isinstance(q.get("value"), (int, float))
                                         else q.get("displayValue")} for q in x.get("linescores") or []],
                         "team": {"id": (x.get("team") or {}).get("id"),
                                  "abbreviation": (x.get("team") or {}).get("abbreviation")}}
                        for x in c.get("competitors") or []]}]},
        "odds": odds or None}


def main():
    try:
        store = json.load(open(OUT))
    except (OSError, ValueError):
        store = {}
    days = store.get("days") or {}
    done = set(store.get("done") or [])
    teams = store.get("teams") or {}
    old = {r[0]: r for rs in days.values() for r in rs}
    want = [m for m in months() if m not in done]
    got = {}
    with ThreadPoolExecutor(6) as ex:
        for m, j in zip(want, ex.map(lambda m: get(SB % m), want)):
            if j is None:
                print("nba: ESPN did not answer for %s, kept what we had" % m)
                continue
            got[m] = [e for e in j.get("events") or [] if (e.get("season") or {}).get("type") in (2, 3, 5)]
    events = {}
    for m, evs in got.items():
        for e in evs:
            events[str(e["id"])] = e
            for x in (e.get("competitions") or [{}])[0].get("competitors") or []:
                tm = x.get("team") or {}
                if tm.get("abbreviation") and tm.get("logo"):
                    teams[tm["abbreviation"]] = tm["logo"]
    # a finished game with no settled file asks ESPN for DraftKings' line once
    owed = [g for g, e in events.items()
            if ((e.get("status") or {}).get("type") or {}).get("state") == "post"
            and not os.path.exists(os.path.join(FINAL, "nba-%s.json" % g))]
    with ThreadPoolExecutor(8) as ex:
        lines = dict(zip(owed, ex.map(dk_odds, owed)))
    wrote = missing = 0
    for g in owed:
        e, o = events[g], lines[g]
        if not o:
            # none yet: ESPN can be slow to close a line; after two days the
            # last price the board read stands in, or the game settles bare
            if NOW - T(e["date"]) < GIVE_UP or o is None:
                continue
            r = old.get(g)
            if r and (r[5][4] or r[6][4]):
                o = {"book": "DraftKings", "away": {"open": "", "close": r[5][4]},
                     "home": {"open": "", "close": r[6][4]}, "from": "board"}
            else:
                missing += 1
        if not DRY:
            json.dump(settled(e, o), open(os.path.join(FINAL, "nba-%s.json" % g), "w"), separators=(",", ":"))
        wrote += 1
    # the rows the page reads
    for m, evs in got.items():
        for e in evs:
            g = str(e["id"])
            r = row(e, old.get(g))
            f = os.path.join(FINAL, "nba-%s.json" % g)
            if r[3] == "post" and os.path.exists(f):
                o = (json.load(open(f)).get("odds") or {})
                r[5][4] = (o.get("away") or {}).get("close") or r[5][4]
                r[6][4] = (o.get("home") or {}).get("close") or r[6][4]
            old[g] = r
        # a game ESPN moved out of the month (postponed) leaves with it
        ids = {str(e["id"]) for e in evs}
        for g in [g for g, r in old.items() if r[1] and month_of(r[1]) == m and g not in ids]:
            del old[g]
        if evs and all(((e.get("status") or {}).get("type") or {}).get("state") == "post"
                       and os.path.exists(os.path.join(FINAL, "nba-%s.json" % e["id"])) for e in evs) \
                and m < NOW.astimezone(ET).strftime("%Y%m"):
            done.add(m)
    days = {}
    for r in sorted(old.values(), key=lambda r: (r[1], r[0])):
        days.setdefault(T(r[1]).astimezone(ET).strftime("%Y%m%d"), []).append(r)
    post = [r for r in old.values() if r[3] == "post"]
    priced = [r for r in post if r[5][4] and r[6][4]]
    new = {"season": int(months()[-1][:4]), "teams": dict(sorted(teams.items())), "done": sorted(done), "days": days}
    print("nba: %d games, %d final (%d with both DraftKings prices), %d to come with a price; settled %d now%s" % (
        len(old), len(post), len(priced), sum(1 for r in old.values() if r[3] == "pre" and r[5][4]), wrote,
        (", %d with no line anywhere" % missing) if missing else ""))
    unpriced = [r for r in post if not (r[5][4] and r[6][4])]
    for r in unpriced[:10]:
        print("   no DraftKings line: %s %s @ %s" % (r[1][:10], r[5][0], r[6][0]))
    if DRY:
        print("(dry run, nothing written)")
        return
    keep = {k: v for k, v in store.items() if k != "at"}
    if keep != new:
        new["at"] = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
        json.dump(new, open(OUT, "w"), separators=(",", ":"))


def month_of(iso):
    return T(iso).astimezone(ET).strftime("%Y%m")


if __name__ == "__main__":
    main()
