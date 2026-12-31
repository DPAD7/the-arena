"""Every NBA box score the prop model learns from, one file a season.

   The prop model (build/nba_props.py) needs each man's game log: minutes,
   points, rebounds, assists and threes, whether he started, and who on his
   club did not play. ESPN's game summary has all of it. This reads every
   regular-season game of 2024-25 and 2025-26 (the ids in data/nba_hist.json)
   and every finished game of this season (site/nba.json), and keeps them in

     data/nba_box/<season>.json   {gid: [date, away, home, away_pts, home_pts,
                                         [[pid, side, pos, starter, min, pts, reb,
                                           ast, tpm, fga, fta, tov, oreb, blk, tpa], ...],
                                         [[pid, side, pos, reason], ...]]}   (did not play;
                                         reason is ESPN's, e.g. "LOWER BACK INJURY"; a man
                                         on the floor for under a minute, whose game ESPN
                                         counts, has two more: threes made and tried)

   tpa (three-point attempts) and the reason are kept since Dec 17, 2026;
   --redo reads this season's games again to fill them in.

   season is the year it ends (2020 ... 2027). A game is read once; a run
   only reads the games finished since the last one.

   Dec 17, 2026: the record goes back to 2019-20 (--past). The older
   seasons' game ids come off ESPN's scoreboard, regular season only, and go
   into data/nba_hist.json beside 2024-25 and 2025-26. The 2020 bubble is
   left out: 2019-20 ends at the stoppage (Mar 11, 2020). The eight seeding
   games each of 22 clubs played in Orlando that summer were on a neutral
   floor after a four-month break, with the playoff seeds mostly set, so
   home, rest, back-to-back and back-from-injury all read wrong there, and
   their minutes were managed for the playoffs. 2020-21 (72 games, few or no
   fans) is kept whole.

       python3 build/nba_box.py            this season's new finals
       python3 build/nba_box.py --all      every past season as well
       python3 build/nba_box.py --past     fetch the 2019-20 to 2023-24 ids, then --all
       python3 build/nba_box.py --again    the last five days read again for the league's
                                           corrections (by itself in the morning sweep)
       python3 build/nba_box.py --redo     re-read for tpa and reasons (this season;
                                           with --all, every season)
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(D, "data", "nba_box")
SUM = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event=%s"
CUR = 2027
HIST = os.path.join(D, "data", "nba_hist.json")
# the thirty clubs: ESPN files the All-Star weekend's games (Rising Stars,
# the All-Star Game, the new tournament) as regular season, and they were in
# 2024-25 and 2025-26's records until Dec 17, 2026
CLUBS = {"ATL", "BKN", "BOS", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GS", "HOU", "IND", "LAC", "LAL", "MEM", "MIA",
         "MIL", "MIN", "NO", "NY", "OKC", "ORL", "PHI", "PHX", "POR", "SA", "SAC", "TOR", "UTAH", "WSH"}
# the older seasons' regular-season dates (2019-20 stops at the stoppage:
# the Orlando bubble is left out, see above)
OLD = {2020: ("2019-10-22", "2020-03-11"), 2021: ("2020-12-22", "2021-05-16"), 2022: ("2021-10-19", "2022-04-10"),
       2023: ("2022-10-18", "2023-04-09"), 2024: ("2023-10-24", "2024-04-14")}


def path(season):
    return os.path.join(DIR, "%d.json" % season)


def load(season):
    try:
        return json.load(open(path(season)))
    except (OSError, ValueError):
        return {}


def num(x):
    try:
        return int(str(x).split("-")[0])
    except (TypeError, ValueError):
        return 0


def att(x):
    try:
        return int(str(x).split("-")[1])
    except (TypeError, ValueError, IndexError):
        return 0


def read(gid):
    from curl_cffi import requests as rq
    j = None
    for _ in range(3):
        try:
            j = rq.get(SUM % gid, impersonate="chrome", timeout=30).json()
            break
        except Exception:
            j = None
    if not j:
        return None
    comp = ((j.get("header") or {}).get("competitions") or [{}])[0]
    if not (((comp.get("status") or {}).get("type") or {}).get("completed")):
        return None
    side_of, score, ab = {}, {}, {}
    for c in comp.get("competitors", []):
        side_of[str((c.get("team") or {}).get("id"))] = c.get("homeAway")
        score[c.get("homeAway")] = num(c.get("score"))
        ab[c.get("homeAway")] = (c.get("team") or {}).get("abbreviation")
    played, out = [], []
    for t in (j.get("boxscore") or {}).get("players", []):
        s = side_of.get(str((t.get("team") or {}).get("id")))
        for st in t.get("statistics", [])[:1]:
            lab = st.get("labels") or []
            for a in st.get("athletes", []):
                ath = a.get("athlete") or {}
                pid = str(ath.get("id"))
                pos = ((ath.get("position") or {}).get("abbreviation") or "")[:1]
                v = dict(zip(lab, a.get("stats") or []))
                m = num(v.get("MIN"))
                if a.get("didNotPlay") or not a.get("stats") or m <= 0:
                    out.append([pid, s, pos, a.get("reason") or ""])
                    # on the floor for under a minute: ESPN counts the game where he has any number but the plus-minus
                    if not a.get("didNotPlay") and any(re.search("[1-9]", str(x)) for k, x in v.items() if k not in ("MIN", "+/-")):
                        out[-1] += [num(v.get("3PT")), att(v.get("3PT"))]
                    continue
                played.append([pid, s, pos, 1 if a.get("starter") else 0, m, num(v.get("PTS")), num(v.get("REB")),
                               num(v.get("AST")), num(v.get("3PT")), att(v.get("FG")), att(v.get("FT")), num(v.get("TO")), num(v.get("OREB")), num(v.get("BLK")), att(v.get("3PT"))])
    if not played:
        return None
    return [comp.get("date") or (j.get("header") or {}).get("date"), ab.get("away"), ab.get("home"),
            score.get("away", 0), score.get("home", 0), played, out]


def again(days=5):
    """The league corrects a box for days after the game (nine lines of threes or minutes moved in December), and
       a game is read once: the morning sweep reads the last few days' games again and takes what changed"""
    import datetime as dt
    have = load(CUR)
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%MZ")
    ids = [g for g in have if have[g][0] >= since]
    with ThreadPoolExecutor(10) as ex:
        got = list(ex.map(read, ids))
    n = 0
    for g, r in zip(ids, got):
        if r and r != have[g]:
            have[g] = r
            n += 1
    if n and "--dry" not in sys.argv:
        json.dump(have, open(path(CUR), "w"), separators=(",", ":"), sort_keys=True)
    print("nba box: %d recent games read again, %d corrected" % (len(ids), n))


def fill(season, ids):
    have = load(season)
    redo = "--redo" in sys.argv and (season == CUR or "--all" in sys.argv)
    need = [g for g in ids if g not in have or (redo and len(have[g][5][0]) < 15)]
    if not need:
        return have, 0
    with ThreadPoolExecutor(10) as ex:
        got = list(ex.map(read, need))
    n = 0
    for g, r in zip(need, got):
        if r and r[1] in CLUBS and r[2] in CLUBS:
            have[g] = r
            n += 1
    if "--dry" not in sys.argv:
        os.makedirs(DIR, exist_ok=True)
        json.dump(have, open(path(season), "w"), separators=(",", ":"), sort_keys=True)
    return have, n


def threes_log(B):
    """{man: [[date, gid, "@OPP" or "OPP", made, tried, minutes], ...]}, oldest first: his threes game by game,
       off the kept box scores. What the ticket's bars and averages are made of (threes_form)"""
    log = {}
    for gid, g in B.items():
        for r in g[5]:
            log.setdefault(r[0], []).append([g[0], gid, "@" + g[2] if r[1] == "away" else g[1], r[8], r[14] if len(r) > 14 else 0, r[4]])
        for r in g[6] if len(g) > 6 else []:
            if len(r) > 5:
                log.setdefault(r[0], []).append([g[0], gid, "@" + g[2] if r[1] == "away" else g[1], r[4], r[5], 0])
    for v in log.values():
        v.sort()
    return log


def threes_form(log, pid, when, gid=None):
    """A man as he stood before a game: [games, threes made, tried and minutes a game, [[opponent, made, tried], ...]],
       the last being his five latest games, oldest first. None where he had not played. The game itself and
       anything after it are never in it, so a past game reads as it did at the tip (Dec 31, 2026)"""
    L = [x for x in log.get(str(pid), []) if x[0] < when and x[1] != gid]
    if not L:
        return None
    n = len(L)
    avg = lambda i, d: round(sum(x[i] for x in L) / n + 1e-9, d)
    return [n, avg(3, 1), avg(4, 1), int(avg(5, 0)), [[x[2], x[3], x[4]] for x in L[-5:]]]


def current_ids():
    N = json.load(open(os.path.join(D, "site", "nba.json")))
    return [str(r[0]) for k in sorted(N["days"]) for r in N["days"][k] if r[3] == "post"]


def past_ids():
    """the 2019-20 to 2023-24 game ids off ESPN's scoreboard, into nba_hist.json"""
    import datetime as dt
    from nba_reads import fetch_day
    H = json.load(open(HIST))
    for yr, (a, b) in OLD.items():
        d0, d1 = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
        days = [d0 + dt.timedelta(days=i) for i in range((d1 - d0).days + 1)]
        with ThreadPoolExecutor(8) as ex:
            rows = [r for part in ex.map(fetch_day, days) for r in part]
        rows = [r for r in rows if r[1][:10] <= b and r[2] in CLUBS and r[3] in CLUBS]
        H[str(yr)] = sorted({r[0]: r for r in rows}.values(), key=lambda r: r[1])
        print("nba hist %d: %d games" % (yr, len(H[str(yr)])))
    if "--dry" not in sys.argv:
        json.dump(H, open(HIST, "w"), separators=(",", ":"))
    return H


def main():
    if "--past" in sys.argv:
        past_ids()
        sys.argv.append("--all")
    if "--all" in sys.argv:
        H = json.load(open(HIST))
        for yr in sorted(H):
            have, n = fill(int(yr), [g[0] for g in H[yr]])
            print("nba box %s: %d games (%d read now)" % (yr, len(have), n))
    import datetime as dt
    from zoneinfo import ZoneInfo
    if "--again" in sys.argv or 8 <= dt.datetime.now(ZoneInfo("America/New_York")).hour < 11:
        again()
    have, n = fill(CUR, current_ids())
    print("nba box %d: %d games (%d read now)" % (CUR, len(have), n))


if __name__ == "__main__":
    main()
