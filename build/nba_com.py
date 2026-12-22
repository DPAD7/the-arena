"""NBA.com's own record of each finished game, kept raw (Dec 22, 2026).

   Who guarded whom and for how many possessions and points, the tracking,
   hustle and defensive boxes, every shot with its spot on the floor, and each
   man's height, weight, position and years in the league. The NBA model is
   to learn from the league's own data which situations matter, so nothing is
   picked over here: every box NBA.com draws for a game is kept whole.

   Where it can be read from, tested Dec 22, 2026 (data/nba_com_probe.json):

     www.nba.com   answers the GitHub runner. Its game page is drawn on the
                   server, so the page itself carries the box score of the
                   type asked for -- box-score?type=matchups and nine others.
     cdn.nba.com   answers the runner when the call is made with Chrome's
                   handshake (curl_cffi); plain urllib gets 403.
     stats.nba.com answers no server: the runner times out with either
                   handshake, and so does a Cloudflare Pages function (a
                   relay at /nbacom was shipped, tested and taken out the
                   same day: 403 from cdn.nba.com, no answer from stats). It
                   answers a home connection. The league-wide tracking
                   tables live only there (STATS below); each run asks once,
                   waits eight seconds, and keeps them if it ever answers.

   What a run keeps, under data/nba_com/<date>/ (the Eastern day):

     <gameId>.json.gz   {"gameId", "read", "complete",
                         "box": {type: the page's game object, for each of TYPES},
                         "playbyplay": cdn.nba.com's play-by-play (every action,
                                       shots with x, y and distance),
                         "boxscore":   cdn.nba.com's box score}
                        and "blueprint": {"pregame", "postgame"}, Inside the
                        Game's two reports for the game
     pre_<gameId>.json.gz  the pregame blueprint as it stood before the tip
     players.json.gz    NBA.com's player index that night: height, weight,
                        position, college, country, draft, first and last year
     rosters.json.gz    {teamId: roster} for the day's clubs, off each club's
                        page: birth date, age, years of experience
     stats.json.gz      {name: stats.nba.com's raw answer} -- only where
                        stats.nba.com answers
     index.json         every read: what, status, seconds, bytes

   A game is read once. One whose matchup or tracking box is still empty (the
   league fills them a while after the horn) is kept as it is, marked not
   complete, and read again by the next run inside the window.

       python3 build/nba_com.py                 yesterday's and today's finals
       python3 build/nba_com.py 2026-12-21      that day's
       python3 build/nba_com.py --stats-only 2026-12-21
       python3 build/nba_com.py --games-only 2026-10-20 2026-10-21 ...
                                 the backfill: those days' games and nothing
                                 else (NBA_COM_BUDGET=seconds lifts the clock)
"""
import datetime as dt
import gzip
import json
import os
import re
import sys
import time
import urllib.parse
from zoneinfo import ZoneInfo

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get("NBA_COM_OUT") or os.path.join(D, "data", "nba_com")      # the env: a rehearsal elsewhere
ET = ZoneInfo("America/New_York")
DRY = "--dry" in sys.argv
PACE = 0.8                 # seconds between reads
BUDGET = int(os.environ.get("NBA_COM_BUDGET") or 6 * 60)   # a run stops asking after this long; the next one goes on
T0 = time.time()

SCHEDULE = "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json"
PAGE = "https://www.nba.com/game/%s/box-score?type=%s"
PBP = "https://cdn.nba.com/static/json/liveData/playbyplay/playbyplay_%s.json"
BOX = "https://cdn.nba.com/static/json/liveData/boxscore/boxscore_%s.json"
PLAYERS = "https://cdn.nba.com/static/json/staticData/playerIndex.json"
TEAM = "https://www.nba.com/team/%s"
# Inside the Game's blueprint (Dec 22, 2026): one report a game before it and one after, drawn on the server,
# so the page carries the whole report (props.pageProps.report): starters, injuries, the keys to the game, the
# men to watch with their leverage, each club's top sets, and after the horn every shot with its difficulty,
# the gravity and leverage spotlights and the defining moments
BLUE = "https://www.nba.com/inside-the-game/blueprint/%s/%s"
# every box NBA.com's game page draws
TYPES = ("traditional", "advanced", "misc", "scoring", "usage", "fourfactors",
         "tracking", "hustle", "defense", "matchups")
H = {"Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
     "Referer": "https://www.nba.com/", "Origin": "https://www.nba.com",
     "x-nba-stats-origin": "stats", "x-nba-stats-token": "true"}
READS = []


def get(u, what, timeout=30, tries=2):
    """One read, as Chrome makes it. Returns the body or None."""
    from curl_cffi import requests as rq
    stats = "stats.nba.com" in u
    for n in range(tries):
        t = time.time()
        try:
            r = rq.get(u, headers=H if stats or "cdn.nba.com" in u else None, impersonate="chrome", timeout=timeout)
            code, body = r.status_code, r.content
        except Exception:
            code, body = 0, b""
        READS.append({"what": what, "status": code, "secs": round(time.time() - t, 1), "bytes": len(body)})
        time.sleep(PACE)
        if code == 200 and body:
            return body
        if code in (403, 404) or stats:
            break               # a refusal is an answer; stats.nba.com is asked once
    return None


def page_props(u, what):
    b = get(u, what)
    m = re.search(rb'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', b or b"", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))["props"]["pageProps"]
    except (ValueError, KeyError):
        return None


def keep(path, obj):
    if DRY:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # mtime 0: the same answer is the same bytes, so git sees no change
    with open(path, "wb") as f:
        with gzip.GzipFile(fileobj=f, mode="wb", mtime=0) as z:
            z.write(json.dumps(obj, separators=(",", ":")).encode())


def kept(path):
    try:
        return json.loads(gzip.open(path).read())
    except (OSError, ValueError, EOFError):
        return None


def out_of_time():
    return time.time() - T0 > BUDGET


# ------------------------------------------------------------- the games ---
def finals(days):
    """{day: [(gameId, 'AWY@HOM', away team id, home team id)]} for the NBA's
       own finished games on those Eastern days."""
    b = get(SCHEDULE, "schedule")
    out = {d: [] for d in days}
    if not b:
        return None
    for gd in json.loads(b)["leagueSchedule"]["gameDates"]:
        try:
            day = dt.datetime.strptime(gd["gameDate"][:10], "%m/%d/%Y").date()
        except ValueError:
            continue
        if day not in out:
            continue
        for g in gd["games"]:
            if g.get("gameStatus") == 3:
                a, h = g["awayTeam"], g["homeTeam"]
                out[day].append((g["gameId"], "%s@%s" % (a.get("teamTricode"), h.get("teamTricode")),
                                 a.get("teamId"), h.get("teamId")))
    return out


def filled(game):
    """A box with men in it. NBA.com's page now and then answers 200 with the
       box empty -- two of ten games' matchup, tracking or defense boxes on
       the runner's first pull, Dec 22, 2026 -- and the league fills the
       tracking boxes a while after the horn."""
    men = ((game or {}).get("homeTeam") or {}).get("players", []) + ((game or {}).get("awayTeam") or {}).get("players", [])
    return any(p.get("statistics") or p.get("matchups") for p in men)


def whole(box):
    return all(filled(box.get(t)) for t in TYPES)


def blueprint(gid, kind, name):
    pp = page_props(BLUE % (gid, kind), "%s blueprint %s" % (name, kind))
    r = (pp or {}).get("report")
    return r if isinstance(r, dict) and r else None


def read_blueprint(path, rec, gid, name):
    """the two reports beside a game already kept: asked for until each has answered once ("" = asked, none there)"""
    bp = dict(rec.get("blueprint") or {})
    got = 0
    for kind in ("pregame", "postgame"):
        if kind in bp or out_of_time():
            continue
        r = blueprint(gid, kind, name)
        tried = (rec.get("blueprint_tries") or 0) + 1
        if r or tried >= 3:
            bp[kind] = r or ""
            got += bool(r)
        rec["blueprint_tries"] = tried
    rec["blueprint"] = bp
    keep(path, rec)
    return got


def read_pregame(day):
    """tonight's games before they tip: the blueprint's pregame report as it stood then, kept once in
       <date>/pre_<gameId>.json.gz. NBA.com writes the same report again after the game (its dataAsOf moves
       to the next morning), so only this copy is what was known before the tip."""
    b = get(SCHEDULE, "schedule")
    if not b:
        return 0
    n = 0
    for gd in json.loads(b)["leagueSchedule"]["gameDates"]:
        try:
            if dt.datetime.strptime(gd["gameDate"][:10], "%m/%d/%Y").date() != day:
                continue
        except ValueError:
            continue
        for g in gd["games"]:
            path = os.path.join(OUT, day.isoformat(), "pre_%s.json.gz" % g["gameId"])
            if g.get("gameStatus") != 1 or os.path.exists(path) or out_of_time():
                continue
            r = blueprint(g["gameId"], "pregame", "%s@%s" % (g["awayTeam"].get("teamTricode"), g["homeTeam"].get("teamTricode")))
            if r:
                keep(path, {"gameId": g["gameId"], "read": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "report": r})
                n += 1
    return n


def read_game(day, gid, name):
    path = os.path.join(OUT, day.isoformat(), gid + ".json.gz")
    old = kept(path)
    if old and old.get("complete"):
        bp = old.get("blueprint") or {}
        if "pregame" in bp and "postgame" in bp:
            return "kept"
        return "blueprint +%d" % read_blueprint(path, old, gid, name)
    # a box already kept with men in it is not asked for again
    box = {t: g for t, g in ((old or {}).get("box") or {}).items() if filled(g)}
    for t in TYPES:
        for _try in range(3):
            if filled(box.get(t)) or out_of_time():
                break
            pp = page_props(PAGE % (gid, t), "%s %s box" % (name, t))
            if not pp:
                continue
            # a type the page does not know is answered with the traditional box
            want = '"resource":"%s"' % t
            if want not in ((pp.get("boxscoreParams") or {}).get("initialBoxscoreCacheKey") or ""):
                break
            if filled(pp.get("game")) or t not in box:
                box[t] = pp.get("game")
    def cdn(u, what, key):
        if (old or {}).get(key):
            return old[key]
        b = get(u, what)
        try:
            return json.loads(b).get("game") if b else None
        except ValueError:
            return None
    pbp = cdn(PBP % gid, name + " play-by-play", "playbyplay")
    bs = cdn(BOX % gid, name + " cdn box", "boxscore")
    if not box and not pbp:
        return "no answer"
    rec = {"gameId": gid, "game": name, "read": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "complete": bool(whole(box) and pbp and bs), "box": box, "playbyplay": pbp, "boxscore": bs}
    if (old or {}).get("blueprint"):
        rec["blueprint"] = old["blueprint"]
    keep(path, rec)
    if rec["complete"]:
        read_blueprint(path, rec, gid, name)
    empty = [t for t in TYPES if not filled(box.get(t))]
    return "whole" if rec["complete"] else "partial (empty: %s)" % ", ".join(
        empty + ([] if pbp else ["play-by-play"]) + ([] if bs else ["cdn box"]))


def read_men(day, teams):
    """The player index (height, weight, position, college, country, draft,
       first and last year) and each of the day's clubs' rosters (birth date,
       age, years of experience, how he was acquired), as of that night."""
    ddir = os.path.join(OUT, day.isoformat())
    said = []
    f = os.path.join(ddir, "players.json.gz")
    if not os.path.exists(f):
        b = get(PLAYERS, "players")
        try:
            j = json.loads(b) if b else None
        except ValueError:
            j = None
        if j:
            keep(f, j)
        said.append("index" if j else "no index")
    f = os.path.join(ddir, "rosters.json.gz")
    have = kept(f) or {}
    n = len(have)
    for t in teams:
        if str(t) in have or out_of_time():
            continue
        pp = page_props(TEAM % t, "roster %s" % t)
        ro = ((pp or {}).get("team") or {}).get("roster")
        if ro:
            have[str(t)] = ro
    if len(have) > n:
        keep(f, have)
    said.append("%d of %d rosters" % (len(have), len(teams)))
    return ", ".join(said)


# ------------------------------------------------- stats.nba.com, if ever ---
def season_of(day):
    y = day.year if day.month >= 9 else day.year - 1
    return "%d-%02d" % (y, (y + 1) % 100)


def stats_calls(day, teams):
    """Every league-wide table on stats.nba.com that describes how a
       possession or a matchup went, cut to the one day where the table takes
       dates (each man plays once, so a day's row is his game). Play types
       take no dates: those are the season to that night, and the night's own
       numbers are the difference from the night before. All of these
       answered a home connection on Dec 22, 2026."""
    s, d = season_of(day), day.strftime("%m/%d/%Y")
    base = {"College": "", "Conference": "", "Country": "", "DateFrom": d, "DateTo": d, "Division": "",
            "DraftPick": "", "DraftYear": "", "GameScope": "", "GameSegment": "", "Height": "", "LastNGames": 0,
            "LeagueID": "00", "Location": "", "Month": 0, "OpponentTeamID": 0, "Outcome": "", "PORound": 0,
            "PaceAdjust": "N", "PerMode": "Totals", "Period": 0, "PlayerExperience": "", "PlayerPosition": "",
            "PlusMinus": "N", "Rank": "N", "Season": s, "SeasonSegment": "", "SeasonType": "Regular Season",
            "ShotClockRange": "", "StarterBench": "", "TeamID": 0, "VsConference": "", "VsDivision": "", "Weight": ""}

    def q(**k):
        x = dict(base)
        x.update(k)
        return x
    calls = []
    # tracking: drives, touches, passing, rebounding chances, speed and distance
    for m in ("Drives", "Defense", "CatchShoot", "PullUpShot", "Passing", "Possessions", "Rebounding",
              "Efficiency", "SpeedDistance", "ElbowTouch", "PostTouch", "PaintTouch"):
        for who in ("Player", "Team"):
            calls.append(("ptstats %s %s" % (m, who), "leaguedashptstats", q(PlayerOrTeam=who, PtMeasureType=m)))
    # what each defender allowed, by where the shot was
    for c in ("Overall", "3 Pointers", "2 Pointers", "Less Than 6Ft", "Less Than 10Ft", "Greater Than 15Ft"):
        calls.append(("ptdefend " + c, "leaguedashptdefend", q(DefenseCategory=c)))
    # shots by closest defender, dribbles, touch time, shot clock and kind:
    # the shooter's, his club's, and the ones his club allowed
    cuts = [("CloseDefDistRange", ("0-2 Feet - Very Tight", "2-4 Feet - Tight", "4-6 Feet - Open", "6+ Feet - Wide Open")),
            ("DribbleRange", ("0 Dribbles", "1 Dribble", "2 Dribbles", "3-6 Dribbles", "7+ Dribbles")),
            ("TouchTimeRange", ("Touch < 2 Seconds", "Touch 2-6 Seconds", "Touch 6+ Seconds")),
            ("ShotClockRange", ("24-22", "22-18 Very Early", "18-15 Early", "15-7 Average", "7-4 Late", "4-0 Very Late")),
            ("GeneralRange", ("Overall", "Catch and Shoot", "Pullups", "Less Than 10 ft"))]
    for ep, tag in (("leaguedashplayerptshot", "shots player"), ("leaguedashteamptshot", "shots team"),
                    ("leaguedashoppptshot", "shots allowed")):
        for key, vals in cuts:
            for v in vals:
                x = q(CloseDefDistRange="", DribbleRange="", TouchTimeRange="", GeneralRange="", ShotDistRange="")
                x[key] = v
                calls.append(("%s %s" % (tag, v), ep, x))
    calls.append(("hustle player", "leaguehustlestatsplayer", q()))
    calls.append(("hustle team", "leaguehustlestatsteam", q()))
    for m in ("Base", "Advanced", "Misc", "Scoring", "Usage", "Defense"):
        calls.append(("players " + m, "leaguedashplayerstats", q(MeasureType=m)))
    for m in ("Base", "Advanced", "Misc", "Scoring", "Four Factors", "Opponent", "Defense"):
        calls.append(("teams " + m, "leaguedashteamstats", q(MeasureType=m)))
    calls.append(("shot zones player", "leaguedashplayershotlocations", q(MeasureType="Base", DistanceRange="By Zone")))
    calls.append(("shot zones team", "leaguedashteamshotlocations", q(MeasureType="Base", DistanceRange="By Zone")))
    for n in (5, 2):
        for m in ("Base", "Advanced"):
            calls.append(("lineups %d %s" % (n, m), "leaguedashlineups", q(GroupQuantity=n, MeasureType=m)))
    for t in teams:
        calls.append(("on-off %s" % t, "teamplayeronoffdetails", q(TeamID=t, MeasureType="Base")))
    # play types, on offense and on defense, by man and by club
    for pt in ("Isolation", "Transition", "PRBallHandler", "PRRollman", "Postup", "Spotup", "Handoff", "Cut",
               "OffScreen", "OffRebound", "Misc"):
        for side in ("offensive", "defensive"):
            for who in ("P", "T"):
                calls.append(("playtype %s %s %s" % (pt, side, who), "synergyplaytypes",
                              {"LeagueID": "00", "PerMode": "Totals", "PlayType": pt, "PlayerOrTeam": who,
                               "SeasonType": "Regular Season", "SeasonYear": s, "TypeGrouping": side}))
    # the men: age, height, weight, college, country, draft
    calls.append(("bios", "leaguedashplayerbiostats", {"LeagueID": "00", "PerMode": "Totals", "Season": s,
                                                       "SeasonType": "Regular Season"}))
    return calls


def read_stats(day, teams):
    path = os.path.join(OUT, day.isoformat(), "stats.json.gz")
    have = kept(path) or {}
    calls = [c for c in stats_calls(day, teams) if c[0] not in have]
    if not calls:
        return "kept"
    got = 0
    for i, (name, ep, q) in enumerate(calls):
        if out_of_time():
            break
        u = "https://stats.nba.com/stats/%s?%s" % (ep, urllib.parse.urlencode(q, quote_via=urllib.parse.quote))
        b = get(u, "stats " + name, timeout=8 if not got else 30)
        if not b:
            if not got:
                return "stats.nba.com did not answer"      # asked once; no server is answered
            continue
        try:
            have[name] = json.loads(b)
            got += 1
        except ValueError:
            continue
    if got:
        keep(path, have)
    return "%d of %d tables" % (got, len(calls))


# ------------------------------------------------------------------ main ---
def main():
    args = [a for a in sys.argv[1:] if re.match(r"\d{4}-\d\d-\d\d$", a)]
    today = dt.datetime.now(ET).date()
    days = [dt.date.fromisoformat(a) for a in args] or [today - dt.timedelta(days=1), today]
    games = finals(days)
    if games is None:
        print("nba.com: the schedule did not answer")
        return 0
    if not args and "--stats-only" not in sys.argv:
        n = read_pregame(today)
        if n:
            print("nba.com %s: %d pregame blueprints kept" % (today, n))
    for day in days:
        mine = games[day]
        if not mine:
            continue
        ddir = os.path.join(OUT, day.isoformat())
        said = {}
        if "--games-only" in sys.argv:
            # the season backfill (Dec 22, 2026): the games alone. The player
            # index and the rosters are as of the night they are read, so a
            # past day is not given today's.
            for gid, name, _a, _h in mine:
                said[name] = "out of time" if out_of_time() else read_game(day, gid, name)
        elif "--stats-only" not in sys.argv:
            for gid, name, _a, _h in mine:
                said[name] = "out of time" if out_of_time() else read_game(day, gid, name)
            new = [n for n, w in said.items() if w != "kept"]
            teams = sorted({t for g in mine for t in g[2:]})
            if new or not os.path.exists(os.path.join(ddir, "rosters.json.gz")):
                said["men"] = read_men(day, teams)
                said["stats"] = read_stats(day, teams)
        else:
            said["stats"] = read_stats(day, sorted({t for g in mine for t in g[2:]}))
        fresh = {k: v for k, v in said.items() if v != "kept"}
        if fresh and not DRY:
            f = os.path.join(ddir, "index.json")
            try:
                idx = json.load(open(f))
            except (OSError, ValueError):
                idx = {"day": day.isoformat(), "runs": []}
            idx["runs"].append({"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                                "from": "github" if os.environ.get("GITHUB_ACTIONS") else "local",
                                "said": said, "reads": READS[:]})
            os.makedirs(ddir, exist_ok=True)
            json.dump(idx, open(f, "w"), indent=1)
        del READS[:]
        print("nba.com %s: %d finals%s" % (day, len(mine), " -- " + ", ".join(
            "%s %s" % (k, v) for k, v in fresh.items()) if fresh else ", all kept"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
