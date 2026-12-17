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
                                         reason is ESPN's, e.g. "LOWER BACK INJURY")

   tpa (three-point attempts) and the reason are kept since Dec 17, 2026;
   --redo reads this season's games again to fill them in.

   season is the year it ends (2025, 2026, 2027). A game is read once; a run
   only reads the games finished since the last one.

       python3 build/nba_box.py            this season's new finals
       python3 build/nba_box.py --all      the two past seasons as well
       python3 build/nba_box.py --redo     this season again, for tpa and reasons
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(D, "data", "nba_box")
SUM = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event=%s"
CUR = 2027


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
                    continue
                played.append([pid, s, pos, 1 if a.get("starter") else 0, m, num(v.get("PTS")), num(v.get("REB")),
                               num(v.get("AST")), num(v.get("3PT")), att(v.get("FG")), att(v.get("FT")), num(v.get("TO")), num(v.get("OREB")), num(v.get("BLK")), att(v.get("3PT"))])
    if not played:
        return None
    return [comp.get("date") or (j.get("header") or {}).get("date"), ab.get("away"), ab.get("home"),
            score.get("away", 0), score.get("home", 0), played, out]


def fill(season, ids):
    have = load(season)
    redo = "--redo" in sys.argv and season == CUR
    need = [g for g in ids if g not in have or (redo and len(have[g][5][0]) < 15)]
    if not need:
        return have, 0
    with ThreadPoolExecutor(10) as ex:
        got = list(ex.map(read, need))
    n = 0
    for g, r in zip(need, got):
        if r:
            have[g] = r
            n += 1
    if "--dry" not in sys.argv:
        os.makedirs(DIR, exist_ok=True)
        json.dump(have, open(path(season), "w"), separators=(",", ":"), sort_keys=True)
    return have, n


def current_ids():
    N = json.load(open(os.path.join(D, "site", "nba.json")))
    return [str(r[0]) for k in sorted(N["days"]) for r in N["days"][k] if r[3] == "post"]


def main():
    if "--all" in sys.argv:
        H = json.load(open(os.path.join(D, "data", "nba_hist.json")))
        for yr in ("2025", "2026"):
            have, n = fill(int(yr), [g[0] for g in H[yr]])
            print("nba box %s: %d games (%d read now)" % (yr, len(have), n))
    have, n = fill(CUR, current_ids())
    print("nba box %d: %d games (%d read now)" % (CUR, len(have), n))


if __name__ == "__main__":
    main()
