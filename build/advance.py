"""A finished bracket game puts its winner on the next round's card.

   A playoff row is drawn with "TBD" on a side the bracket has not filled, and
   kicks.py names that side at a full sweep, off ESPN's game summary -- which
   goes on saying TBD for a good while after the feeding game is over. Iowa
   beat Tennessee on Dec 19, 2026, the game settled, and the quarterfinal
   still read "TBD at ND" until the next sweep hours later.

   ESPN's core record knows sooner, two ways, and this reads both for every
   row that still has an open side, in any league:

       1. the next game's own competitors: the core record names the club
          before the summary does
       2. the bracket itself: each game carries tournamentMatchup.id and
          .winnerAdvancesTo, so a finished game's winner (ESPN's own winner
          flag) belongs to the row whose matchup id that is. The side is the
          one open side; with both open it is the side GAME_FEEDERS holds
          for that feeder, and with neither answer it is left alone
       3. the board's own bracket: the NFL's core record carries no
          tournamentMatchup (asked for every 2025 playoff game, Dec 19, 2026),
          so there a side GAME_FEEDERS holds takes the winner of the game it
          names. nfl_post.py writes that map only where the NFL's reseeding
          leaves one game that can fill the side

   Nothing is decided from memory or by a name: a club is ESPN's team record
   put through the board's recorded spellings (kicks.board_club), and the
   passer is left blank for starters.py, which runs next and names him by id
   off the club's last start. A side this fills comes off GAME_FEEDERS so the
   card stops drawing it as two halves.

   A winner ESPN has made final that neither way can place yet is "owed".
   --wait asks again every two minutes, three times, rather than guess.

       python3 build/advance.py            write
       python3 build/advance.py --wait     and ask again while one is owed
       python3 build/advance.py --dry      say what would change, write nothing
"""
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pagefile
from kicks import board_club

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = "--dry" in sys.argv
WAIT = "--wait" in sys.argv
TRIES, PAUSE = 3, 120
CORE = ("https://sports.core.api.espn.com/v2/sports/football/leagues/%s"
        "/events/%s/competitions/%s?lang=en")
TEAMS = {}


def get(u):
    for _ in range(2):
        try:
            r = rq.get(u.replace("http://", "https://"), impersonate="chrome", timeout=25)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
    return None


def club_of(lg, ref):
    """The board's club for one of ESPN's team records, or None for a placeholder."""
    if not ref:
        return None
    if ref not in TEAMS:
        t = get(ref)
        ab = board_club(lg, t) if t else ""
        TEAMS[ref] = ab if pagefile.named_club(ab) else None
    return TEAMS[ref]


def game(job):
    """One game as the core record has it: its bracket slot and its sides."""
    lg, gid = job
    d = get(CORE % (lg, gid, gid))
    if not d:
        return gid, None
    tm = d.get("tournamentMatchup") or {}
    sides = {}
    for c in d.get("competitors") or []:
        if c.get("homeAway") in ("home", "away"):
            sides[c["homeAway"]] = {"ref": (c.get("team") or {}).get("$ref"), "winner": c.get("winner") is True}
    return gid, {"slot": str(tm.get("id") or ""), "to": str(tm.get("winnerAdvancesTo") or ""), "sides": sides}


def one_pass():
    """(what was filled, what is owed). Writes the page unless --dry."""
    s = pagefile.read()
    fm = re.search(r"  var GAME_FEEDERS = (\{.*?\});\n", s)
    feeders = json.loads(fm.group(1)) if fm else {}
    tm = re.search(r"  var GAME_TITLES = (\{.*?\});\n", s)
    titled = set(json.loads(tm.group(1))) if tm else set()
    filled, owed = [], []

    for var, lg in (("SCHED", "nfl"), ("CFB", "college-football")):
        m = re.search(r"  var %s = (\[\[.*?\]\]);\n" % var, s, re.S)
        if not m:
            continue
        rows = json.loads(m.group(1))
        opened = [g for g in rows if not (pagefile.named_club(g[3]) and pagefile.named_club(g[4]))]
        if not opened:
            continue
        # the open rows, and every postseason game that kicked off before the
        # last of them: one of those is the game each open side waits on
        last = max(g[2] for g in opened)
        ask = {str(g[1]) for g in opened} | {str(g[1]) for g in rows if str(g[1]) in titled and g[2] < last}
        with ThreadPoolExecutor(8) as ex:
            core = dict(ex.map(game, [(lg, gid) for gid in sorted(ask)]))
        by = {str(g[1]): g for g in rows}

        def winner(gid):
            """The club that won a game ESPN has finished, as its own row names it."""
            c, g = core.get(gid), by.get(gid)
            if not c or not g:
                return None
            won = [ha for ha, x in c["sides"].items() if x["winner"]]
            if len(won) != 1:
                return None
            club = g[3] if won[0] == "away" else g[4]
            return club if pagefile.named_club(club) else None

        for g in opened:
            gid = str(g[1])
            c = core.get(gid)
            if not c:
                continue
            # the games whose winner comes here, by ESPN's bracket; the board's
            # own map (GAME_FEEDERS) where ESPN's record carries no bracket
            into = {f for f, x in core.items() if x and c["slot"] and x["to"] == c["slot"] and f != gid}
            waits = feeders.get(gid) or {}
            still = lambda: [ha for ha, at in (("away", 3), ("home", 4)) if not pagefile.named_club(g[at])]

            def put(ha, club, why):
                at = 3 if ha == "away" else 4
                filled.append((var, gid, ha, g[at], club, why))
                g[at] = club
                p = 5 if at == 3 else 7
                g[p], g[p + 1] = "", ""       # starters.py names the real club's man
                if gid in feeders:
                    feeders[gid].pop(ha, None)
                    if not feeders[gid]:
                        feeders.pop(gid)

            # 1. ESPN's own word on this game's sides
            for ha in still():
                club = club_of(lg, (c["sides"].get(ha) or {}).get("ref"))
                if not club or club in (g[3], g[4]):
                    continue
                # never a club whose own game into this slot is not won yet
                came = [f for f in into | set(waits.values()) if f in by and club in (by[f][3], by[f][4])]
                if any(winner(f) != club for f in came):
                    continue
                # nor, where no bracket ties the two games, a club with an
                # earlier bracket game on the board that is not over yet
                if any(str(r[1]) in titled and str(r[1]) != gid and r[2] < g[2]
                       and club in (r[3], r[4]) and not winner(str(r[1])) for r in rows):
                    continue
                put(ha, club, "ESPN names the side")
            # 2. the bracket: a finished feeder's winner
            for f in sorted(into):
                club = winner(f)
                if not club or club in (g[3], g[4]):
                    continue
                open_now = still()
                held = [ha for ha, w in waits.items() if str(w) == f and ha in open_now]
                ha = open_now[0] if len(open_now) == 1 else (held[0] if len(held) == 1 else None)
                if ha:
                    put(ha, club, "won %s" % f)
                else:
                    owed.append((gid, f, club))
            # a side the board's map says waits on a game that is over, and
            # nothing above could name. Where ESPN's record carries no bracket
            # at all (the NFL: no tournamentMatchup on any playoff game) the
            # map is the bracket: it holds a side only where one game can
            # fill it, so that game's winner, by ESPN's own flag, is the side
            for ha, f in list((feeders.get(gid) or {}).items()):
                f = str(f)
                if ha not in still() or f in into:
                    continue
                club = winner(f)
                if club and club not in (g[3], g[4]):
                    put(ha, club, "won %s, by the board's bracket" % f)
                elif club or os.path.exists(os.path.join(D, "site", "final", "%s.json" % f)):
                    owed.append((gid, f, club or "?"))
        s = (s[:m.start()] + "  var %s = %s;\n" % (var, json.dumps(rows, separators=(",", ":"))) + s[m.end():])

    if filled and fm:
        fm = re.search(r"  var GAME_FEEDERS = (\{.*?\});\n", s)
        s = (s[:fm.start()] + "  var GAME_FEEDERS = %s;\n"
             % json.dumps(feeders, separators=(",", ":"), sort_keys=True) + s[fm.end():])
    for var, gid, ha, was, club, why in filled:
        print("   %-5s %s %-4s %s -> %s (%s)" % (var, gid, ha, was, club, why))
    for gid, f, club in owed:
        print("   owed: %s waits on %s, won by %s, and no side could be named" % (gid, f, club))
    if filled and not DRY and not pagefile.write(s):
        print("page changed under us, nothing written")
        return [], owed
    return filled, owed


def main():
    total = 0
    for n in range(TRIES + 1):
        filled, owed = one_pass()
        total += len(filled)
        if not owed or not WAIT or DRY or n == TRIES:
            break
        print("advance: %d owed, asking again in %ds" % (len(owed), PAUSE))
        time.sleep(PAUSE)
    print("advance: %d sides named, %d owed%s" % (total, len(owed), " (dry run)" if DRY else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
