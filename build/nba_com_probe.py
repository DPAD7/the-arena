"""Can a server read NBA.com on its own? (Dec 22, 2026)

   The play types and tracking numbers live on stats.nba.com, the live game
   files on cdn.nba.com. Both answered 403 to this Mac on Dec 21, 2026. The
   board keeps nothing a server cannot read alone, so this asks from wherever
   it runs, with a browser's ordinary headers, and writes what came back:

     data/nba_com_probe.json   {"at", "from", "reads": [{url, status, bytes, secs, note}]}

       python3 build/nba_com_probe.py
"""
import datetime as dt
import json
import os
import time
import urllib.error
import urllib.request

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
     "Referer": "https://www.nba.com/", "Origin": "https://www.nba.com",
     "x-nba-stats-origin": "stats", "x-nba-stats-token": "true"}
S = "2026-27"
URLS = [
    "https://stats.nba.com/stats/synergyplaytypes?LeagueID=00&PerMode=PerGame&PlayType=PRBallHandler&PlayerOrTeam=P&SeasonType=Regular%20Season&SeasonYear=" + S + "&TypeGrouping=offensive",
    "https://stats.nba.com/stats/leaguedashptstats?College=&Conference=&Country=&DateFrom=&DateTo=&Division=&DraftPick=&DraftYear=&GameScope=&Height=&LastNGames=0&LeagueID=00&Location=&Month=0&OpponentTeamID=0&Outcome=&PORound=0&PerMode=PerGame&PlayerExperience=&PlayerOrTeam=Player&PlayerPosition=&PtMeasureType=Passing&Season=" + S + "&SeasonSegment=&SeasonType=Regular%20Season&StarterBench=&TeamID=0&VsConference=&VsDivision=&Weight=",
    "https://stats.nba.com/stats/leaguedashplayerstats?LastNGames=0&LeagueID=00&MeasureType=Usage&Month=0&OpponentTeamID=0&PORound=0&PaceAdjust=N&PerMode=PerGame&Period=0&PlusMinus=N&Rank=N&Season=" + S + "&SeasonType=Regular%20Season&TeamID=0",
    "https://stats.nba.com/stats/scoreboardv3?GameDate=2026-12-21&LeagueID=00",
    "https://stats.nba.com/stats/boxscorematchupsv3?GameID=0022600411&StartPeriod=0&EndPeriod=0&StartRange=0&EndRange=0&RangeType=0",
    "https://cdn.nba.com/static/json/liveData/playbyplay/playbyplay_0022600411.json",
    "https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json",
    "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json",
    "https://www.nba.com/stats/players/ball-handler",
    "https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-21_05_00PM.pdf",
]


def read(u):
    """As Chrome makes the call, down to the handshake (curl_cffi): NBA.com's
       edge refuses on the connection's fingerprint, not on the headers. On
       this Mac the same headers get 403 from curl and 200 from curl_cffi, and
       a Cloudflare Pages function, which cannot change its handshake, gets
       403 from cdn.nba.com and no answer from stats.nba.com (Dec 22, 2026).
       Without curl_cffi it falls back to urllib, as the first probe ran."""
    t = time.time()
    try:
        from curl_cffi import requests as rq
    except ImportError:
        return read_plain(u)
    try:
        r = rq.get(u, headers={k: v for k, v in H.items() if k != "User-Agent"}, impersonate="chrome", timeout=25)
        b = r.content
        note = "chrome"
        if r.status_code == 200 and b[:1] in (b"{", b"["):
            try:
                j = json.loads(b)
                rs = j.get("resultSets") or j.get("resultSet") or []
                rs = rs[0] if isinstance(rs, list) and rs else rs
                note = "chrome, rows %d" % len(rs.get("rowSet") or []) if isinstance(rs, dict) else "chrome, json"
            except ValueError:
                note = "chrome, not json"
        return {"url": u, "status": r.status_code, "bytes": len(b), "secs": round(time.time() - t, 1), "note": note}
    except Exception as e:
        return {"url": u, "status": 0, "bytes": 0, "secs": round(time.time() - t, 1), "note": ("chrome, %s: %s" % (type(e).__name__, e))[:120]}


def read_plain(u):
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=25) as r:
            b = r.read()
            note = ""
            if b[:1] in (b"{", b"["):
                try:
                    j = json.loads(b)
                    rs = j.get("resultSets") or j.get("resultSet") or []
                    rs = rs[0] if isinstance(rs, list) and rs else rs
                    note = "rows %d" % len(rs.get("rowSet") or []) if isinstance(rs, dict) else "json"
                except ValueError:
                    note = "not json"
            return {"url": u, "status": r.status, "bytes": len(b), "secs": round(time.time() - t, 1), "note": note}
    except urllib.error.HTTPError as e:
        return {"url": u, "status": e.code, "bytes": 0, "secs": round(time.time() - t, 1), "note": str(e.reason)[:80]}
    except Exception as e:
        return {"url": u, "status": 0, "bytes": 0, "secs": round(time.time() - t, 1), "note": ("%s: %s" % (type(e).__name__, e))[:120]}


if __name__ == "__main__":
    out = {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "from": "github" if os.environ.get("GITHUB_ACTIONS") else "local", "reads": [read(u) for u in URLS]}
    for r in out["reads"]:
        print(r["status"], r["bytes"], r["secs"], r["note"], r["url"][:70])
    json.dump(out, open(os.path.join(D, "data", "nba_com_probe.json"), "w"), indent=1)
