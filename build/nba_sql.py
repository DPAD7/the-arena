"""Everything pulled from NBA.com in one SQLite file (Dec 22, 2026).

   So that nothing goes back to NBA.com to look something up: the nightly
   loop, the reasons under a call and any question asked in chat read
   data/nba_com.db, built here from the raw files on disk. It is rebuilt whole
   each time (a season is about a minute), so it is not in the repo: the
   runner builds it in the run that needs it, from data/nba_com/.

   Read from:
     data/nba_com/<date>/<gameId>.json.gz   every box NBA.com draws, the
                                            play-by-play, the live box score
     data/nba_com/<date>/players.json.gz, rosters.json.gz, stats.json.gz
     and, where they exist (his Mac's one-time pull, outside the repo; name
     the folders in NBA_COM_EXTRA, separated by ":"):
       games_<season>/<gameId>.json.gz      a season's boxes off stats.nba.com
       stats/<date>/<table>.json.gz         the league's by-date tables: shots
                                            by defender distance, dribbles,
                                            touch time and shot clock, what a
                                            defender allows, and the rest

   Tables (every statistic NBA.com names is a column, under its own name):
     games            one row a game: date, season, the clubs, the score, and
                      espn_id, the board's id for the same game
     box_<type>       one row a man a game for each box: traditional,
                      advanced, misc, scoring, usage, fourfactors, tracking,
                      hustle, defense. min_s is his minutes in seconds
     team_<type>      the club's line in the same box
     matchups         one row a pair a game: off_id the man with the ball,
                      def_id the man guarding him, possessions, points, shots
     pbp              every action of every game; shots carry x, y, the
                      distance and whether it went in
     shots            (a view) the field goals in pbp
     live_box         cdn.nba.com's box score: starter, status, the plain line
     players          NBA.com's player index (the latest night kept)
     rosters          each club's roster as read, by night
     st_<table>       a league table by date: st_shots_player, st_shots_allowed
                      and st_ptdefend carry "cut" (which split) and "date"
     bp_pregame_*, bp_postgame_*   Inside the Game's blueprint, each module a
                      table (bp_postgame_shot_difficulty_... holds every shot
                      with its expected make rate and its defender);
                      bp_asof_* is the pregame report as kept before the tip
     itg_*            Inside the Game's own tables: itg_gravity_leaders,
                      itg_leverage_leaders, itg_shotquality_shots,
                      itg_zonedefense_*, itg_handlescore_*, itg_ballscreens_*,
                      itg_shotlog_shots (every shot of a day with its
                      difficulty), itg_alerts_*, itg_defensiveboxscore_*
     ids              ESPN's id for a man (the board's) beside NBA.com's

       python3 build/nba_sql.py                      build data/nba_com.db
       python3 build/nba_sql.py "select ..."         ask it
   e.g. a man's shots with a defender 4 to 6 feet off, by date:
       python3 build/nba_sql.py "select date, FGM, FGA, FG3M, FG3A from st_shots_player
                                 where PLAYER_NAME='LaMelo Ball' and cut='4_6_Feet_Open' order by date"
"""
import glob
import gzip
import json
import os
import re
import sqlite3
import sys

import pandas as pd

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(D, "data", "nba_com")
DB = os.path.join(D, "data", "nba_com.db")
ST_PREFIX = ("shots_player", "shots_allowed", "shots_team", "ptdefend", "on_off")


def jz(f):
    try:
        return json.load(gzip.open(f))
    except (OSError, ValueError, EOFError):
        return None


def secs(v):
    """'35:53' or 'PT35M53.00S' -> seconds"""
    if v is None or v == "":
        return None
    m = re.match(r"PT(\d+)M([\d.]+)S", str(v)) or re.match(r"(\d+):(\d+)", str(v))
    return int(m.group(1)) * 60 + float(m.group(2)) if m else None


def scal(d):
    return {k: (int(v) if isinstance(v, bool) else v) for k, v in (d or {}).items() if not isinstance(v, (dict, list))}


def season_of(gid):
    y = 2000 + int(str(gid)[3:5])
    return "%d-%02d" % (y, (y + 1) % 100)


def result_sets(j):
    """stats.nba.com's tables, each with plain column names. A table with two rows of headers (shots by zone:
       the zone over FGM / FGA / FG_PCT) gets ZONE_FGM and so on."""
    rs = (j or {}).get("resultSets") or (j or {}).get("resultSet") or []
    out = []
    for r in ([rs] if isinstance(rs, dict) else rs):
        h = r.get("headers") or []
        if h and isinstance(h[0], dict):
            top, cols = h[0], h[-1].get("columnNames") or []
            skip, span, names = top.get("columnsToSkip") or 0, top.get("columnSpan") or 1, top.get("columnNames") or []
            h = [c if i < skip or not names else "%s_%s" % (re.sub(r"\W+", "_", str(names[min((i - skip) // span, len(names) - 1)])).strip("_"), c)
                 for i, c in enumerate(cols)]
            r = dict(r, headers=h)
        out.append(r)
    return out


KEEP = ("gameId", "teamId", "teamTricode", "personId", "playerId", "moduleType", "dataAsOf", "teamAbbreviation", "clusterId", "name")


def tabulate(obj, table, ctx, add, depth=0):
    """Any nested answer as tables, nothing picked: every list of objects becomes a table named by where it
       sits (table_key_key), each row the object's own plain fields plus those of the objects above it (the game,
       the date, the club, the man). Used for Inside the Game, whose reports are modules inside modules."""
    if depth > 7:
        return
    if isinstance(obj, list):
        rows = [x for x in obj if isinstance(x, dict)]
        for x in rows:
            mine = dict(ctx, **{k: v for k, v in scal(x).items()})
            # an object inside the row with no list of its own (the shooter, the defender) is part of the row
            flat = [k for k, v in x.items() if isinstance(v, dict) and "video" not in k.lower() and not any(isinstance(u, list) for u in v.values())]
            for k in flat:
                for a, u in x[k].items():
                    if isinstance(u, dict):
                        mine.update({"%s_%s_%s" % (k, a, b): w for b, w in scal(u).items()})
                    else:
                        mine["%s_%s" % (k, a)] = int(u) if isinstance(u, bool) else u
            if len(mine) > len(ctx):
                add(table, mine)
            for k, v in x.items():
                if isinstance(v, (dict, list)) and k not in flat and "video" not in k.lower():
                    tabulate(v, "%s_%s" % (table, k), {c: u for c, u in mine.items() if c in ctx or c in KEEP}, add, depth + 1)
    elif isinstance(obj, dict):
        mine = dict(ctx)
        for k, v in scal(obj).items():
            if k in KEEP:
                mine[k] = v
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                side = {"homeTeam": 1, "awayTeam": 0}.get(k)
                tabulate(v, table if side is not None else "%s_%s" % (table, k), dict(mine, home=side) if side is not None else mine, add, depth + 1)


def tname(t):
    return re.sub(r"_+", "_", re.sub(r"\W+", "_", t)).strip("_").lower()[:60]


# NBA.com's club codes where the board's (ESPN's) differ
AB = {"WAS": "WSH", "GSW": "GS", "NYK": "NY", "NOP": "NO", "SAS": "SA", "UTA": "UTAH"}


def board_games():
    """the board's own games (data/nba_box/): {(away, home, away pts, home pts): [(ESPN id, the Eastern day)]},
       to tie an NBA.com game to the board's and to date a game whose file carries no date"""
    import datetime as dt
    from zoneinfo import ZoneInfo
    out = {}
    for f in sorted(glob.glob(os.path.join(D, "data", "nba_box", "20*.json"))):
        try:
            B = json.load(open(f))
        except (OSError, ValueError):
            continue
        for gid, x in B.items():
            try:
                day = dt.datetime.fromisoformat(x[0].replace("Z", "+00:00")).astimezone(ZoneInfo("America/New_York")).date().isoformat()
            except (ValueError, AttributeError):
                continue
            out.setdefault((x[1], x[2], x[3], x[4]), []).append((str(gid), day))
    return out


def game_files():
    """every game file on disk, the repo's own last so it wins a game both hold"""
    extra = [p for p in (os.environ.get("NBA_COM_EXTRA") or "").split(":") if p]
    out = []
    for e in extra:
        for f in sorted(glob.glob(os.path.join(e, "games_*", "*.json.gz"))):
            out.append((None, f))
    for f in sorted(glob.glob(os.path.join(SRC, "*", "00*.json.gz"))):
        out.append((os.path.basename(os.path.dirname(f)), f))
    return out, extra


def build(db=DB, say=print):
    T = {}                                  # table -> list of rows
    add = lambda t, r: T.setdefault(t, []).append(r)   # noqa: E731
    files, extra = game_files()
    seen = {}
    for day, f in files:
        seen[os.path.basename(f)] = (day, f)
    n = 0
    BG = board_games()
    for day, f in seen.values():
        j = jz(f)
        if not j or not j.get("box"):
            continue
        gid = str(j.get("gameId") or os.path.basename(f)[:10])
        g0 = next((g for g in j["box"].values() if g and g.get("homeTeam")), None)
        if not g0:
            continue
        H, A = g0["homeTeam"], g0["awayTeam"]
        tb = (j["box"].get("traditional") or {})
        pts = lambda side: (((tb.get(side) or {}).get("statistics") or {}).get("points"))   # noqa: E731
        hs, as_ = H.get("score") if H.get("score") is not None else pts("homeTeam"), A.get("score") if A.get("score") is not None else pts("awayTeam")
        tie = BG.get((AB.get(A.get("teamTricode"), A.get("teamTricode")), AB.get(H.get("teamTricode"), H.get("teamTricode")), as_, hs)) or []
        if day:
            tie = [t for t in tie if t[1] == day] or tie
        date = day or (tie[0][1] if len(tie) == 1 else str(g0.get("gameEt") or g0.get("gameTimeUTC") or "")[:10])
        add("games", {"gameId": gid, "date": date, "season": season_of(gid), "espn_id": tie[0][0] if len(tie) == 1 else None,
                      "home_id": H.get("teamId"), "away_id": A.get("teamId"),
                      "home": H.get("teamTricode"), "away": A.get("teamTricode"), "home_score": hs, "away_score": as_,
                      "complete": int(bool(j.get("complete", True))), "file": os.path.relpath(f, D) if f.startswith(D) else f})
        n += 1
        for ty, g in j["box"].items():
            if not g or not g.get("homeTeam"):
                continue
            for side, o in (("homeTeam", "awayTeam"), ("awayTeam", "homeTeam")):
                tm, op = g[side], g[o]
                base = {"gameId": gid, "date": date, "team_id": tm.get("teamId"), "team": tm.get("teamTricode"), "opp": op.get("teamTricode"), "home": int(side == "homeTeam")}
                if ty != "matchups" and tm.get("statistics"):
                    add("team_" + ty, dict(base, **scal(tm["statistics"])))
                for p in tm.get("players") or []:
                    who = {"personId": p.get("personId"), "name": ("%s %s" % (p.get("firstName") or "", p.get("familyName") or "")).strip(),
                           "position": p.get("position"), "comment": p.get("comment")}
                    if ty == "matchups":
                        # the outer man has the ball; each man under him guarded him
                        for m in p.get("matchups") or []:
                            s = scal(m.get("statistics"))
                            s.pop("matchupMinutes", None)
                            add("matchups", {"gameId": gid, "date": date, "off_id": p.get("personId"), "off_name": who["name"], "off_team": tm.get("teamTricode"),
                                             "def_id": m.get("personId"), "def_name": ("%s %s" % (m.get("firstName") or "", m.get("familyName") or "")).strip(),
                                             "def_team": op.get("teamTricode"), "off_home": base["home"], **s})
                        continue
                    s = scal(p.get("statistics"))
                    if "minutes" in s:
                        s["min_s"] = secs(s.pop("minutes"))
                    add("box_" + ty, dict(base, **who, **s))
        for a in ((j.get("playbyplay") or {}).get("actions") or []):
            r = scal(a)
            r["qualifiers"] = ",".join(a.get("qualifiers") or [])
            r["clock_s"] = secs(r.get("clock"))
            add("pbp", dict({"gameId": gid, "date": date}, **r))
        for kind, rep_ in (j.get("blueprint") or {}).items():
            if rep_:
                tabulate(rep_, "bp_" + kind, {"gameId": gid, "date": date}, lambda t, r: add(tname(t), r))
        b = j.get("boxscore") or {}
        for side in ("homeTeam", "awayTeam"):
            tm = b.get(side) or {}
            for p in tm.get("players") or []:
                s = scal(p.get("statistics"))
                if "minutes" in s:
                    s["min_s"] = secs(s.pop("minutes"))
                add("live_box", dict({"gameId": gid, "date": date, "team_id": tm.get("teamId"), "team": tm.get("teamTricode"), "home": int(side == "homeTeam")},
                                     **{k: v for k, v in scal(p).items() if k not in ("nameI", "firstName", "familyName", "order")}, **s))
    # the player index (the latest night that kept one), the rosters, the league tables
    pf = sorted(glob.glob(os.path.join(SRC, "*", "players.json.gz")))
    if pf:
        for rs in result_sets(jz(pf[-1])):
            for row in rs.get("rowSet") or []:
                add("players", dict(zip(rs["headers"], row), asof=os.path.basename(os.path.dirname(pf[-1]))))
    for f in sorted(glob.glob(os.path.join(SRC, "*", "rosters.json.gz"))):
        day = os.path.basename(os.path.dirname(f))
        for tid, ros in (jz(f) or {}).items():
            for p in (ros if isinstance(ros, list) else (ros or {}).get("players") or (ros or {}).get("roster") or []):
                if isinstance(p, dict):
                    add("rosters", dict({"date": day, "team_id": tid}, **scal(p)))
    for f in sorted(glob.glob(os.path.join(SRC, "*", "stats.json.gz"))):
        day = os.path.basename(os.path.dirname(f))
        for name, raw in (jz(f) or {}).items():
            for rs in result_sets(raw):
                for row in rs.get("rowSet") or []:
                    nm = re.sub(r"\W+", "_", name).strip("_").lower()
                    pre = next((p for p in ST_PREFIX if nm.startswith(p + "_")), None)
                    add("st_" + (pre or nm), dict(zip(rs["headers"], row), date=day, cut=nm[len(pre) + 1:] if pre else ""))
    for e in extra:
        for f in sorted(glob.glob(os.path.join(e, "stats", "*", "*.json.gz"))):
            day, name = os.path.basename(os.path.dirname(f)), os.path.basename(f)[:-8]
            pre = next((p for p in ST_PREFIX if name.lower().startswith(p + "_")), None)
            tab, cut = (pre, name[len(pre) + 1:]) if pre else (name, "")
            for rs in result_sets(jz(f)):
                for row in rs.get("rowSet") or []:
                    add("st_" + re.sub(r"\W+", "_", tab).strip("_").lower(), dict(zip(rs["headers"], row), date=day, cut=cut))
    # the pregame blueprint as it stood before the tip (the copy in the game file is rewritten after the horn)
    for f in sorted(glob.glob(os.path.join(SRC, "*", "pre_*.json.gz"))):
        j = jz(f) or {}
        tabulate(j.get("report") or {}, "bp_asof", {"gameId": j.get("gameId"), "date": os.path.basename(os.path.dirname(f)), "read": j.get("read")},
                 lambda t, r: add(tname(t), r))
    # Inside the Game's own tables (gravity, leverage, shot difficulty, zone defense, handle score, ball screens,
    # the shot log, the alerts, the defensive matchups): stats.nba.com answers a home connection only, so these
    # are in the database where his Mac's pull is (NBA_COM_EXTRA/itg/raw/<date>/<name>.json.gz) and each night's
    # snapshot the nightly pull keeps (data/nba_com/<date>/itg.json.gz: {name: answer})
    def itg(name, raw, day):
        m = re.match(r"(.*?)_(00\d{8})$", name)
        tabulate(raw, "itg_" + (m.group(1) if m else name), {"date": day, **({"gameId": m.group(2)} if m else {})}, lambda t, r: add(tname(t), r))
    for e in extra:
        for f in sorted(glob.glob(os.path.join(e, "itg", "raw", "*", "*.json.gz"))):
            itg(os.path.basename(f)[:-8], jz(f), os.path.basename(os.path.dirname(f)))
    for f in sorted(glob.glob(os.path.join(SRC, "*", "itg.json.gz"))):
        for name, raw in (jz(f) or {}).items():
            itg(name, raw, os.path.basename(os.path.dirname(f)))
    # ESPN's id beside NBA.com's (build/nba_match.py keeps the map)
    try:
        for pid, nid in json.load(open(os.path.join(D, "data", "nba_match", "ids.json"))).items():
            add("ids", {"espn_id": str(pid), "personId": int(nid)})
    except (OSError, ValueError):
        pass
    tmp = db + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    for t, rows in T.items():
        df = pd.DataFrame(rows)
        for c in df.columns:
            if df[c].dtype == object:
                df[c] = df[c].map(lambda v: json.dumps(v) if isinstance(v, (list, dict)) else v)
        df.to_sql(t, con, index=False, chunksize=20000)
    cur = con.cursor()
    ix = {"games": ["gameId", "date"], "matchups": ["gameId", "off_id", "def_id", "date"], "pbp": ["gameId", "personId"], "live_box": ["gameId", "personId"]}
    for t in T:
        cols = ix.get(t) or (["gameId", "personId", "date"] if t.startswith("box_") else ["date"] if t.startswith("st_") else [])
        have = {r[1] for r in cur.execute("pragma table_info(%s)" % t)}
        for c in cols:
            if c in have:
                cur.execute("create index ix_%s_%s on %s(%s)" % (t, c, t, c))
    if "pbp" in T:
        cur.execute("create view shots as select * from pbp where isFieldGoal = 1")
    con.commit()
    con.close()
    os.replace(tmp, db)
    say("nba_sql: %d games, %s -> %s (%d MB)" % (n, ", ".join("%s %d" % (t, len(r)) for t, r in sorted(T.items())), os.path.relpath(db, D), os.path.getsize(db) // 1000000))
    return db


def connect(build_if_missing=True):
    if build_if_missing and not os.path.exists(DB):
        build()
    return sqlite3.connect(DB)


if __name__ == "__main__":
    q = [a for a in sys.argv[1:] if not a.startswith("--")]
    if q:
        print(pd.read_sql(q[0], connect()).to_string(index=False))
    else:
        build()
