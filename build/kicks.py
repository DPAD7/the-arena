"""When each drawn game actually kicks off.

   A week is drawn once and its kickoffs are never read again. That is fine
   for the NFL, which knows its times a season ahead, and wrong for college,
   where the networks pick them six to twelve days out. Until then ESPN files
   a game at 04:00Z -- midnight Eastern -- and the board printed that as a
   real slot: thirty-three of week four's games under "SAT 12:00 AM", forty-one
   of week five's (Jose, Sep 22, 2026: "who in the fuck is playing at 12 am").

   The times exist by now. Oklahoma at Georgia had been given 3:30 and Oregon
   at USC 7:30 while the board still read midnight for both. Nothing was
   asking.

   So this asks, for every drawn game still to come, and rewrites the kickoff
   on the page where it has moved. It only ever moves a game that has not
   started: a kickoff in the past is the record of when it happened and is
   left alone.

   The same read names the clubs. ESPN files a title game, a bowl or a
   playoff game before its sides are set, as "TBD", and the season is drawn
   once, so a "TBD" stayed "TBD" on the card after ESPN had named both clubs
   (Dec 4, 2026: every conference title game read Murphy v Murphy). Any row
   with a side that is not a club is asked again, started or not, and takes
   ESPN's club the moment ESPN has one; that side's passer is cleared so
   starters.py names him off the real club, unless the game is already
   final and played_qb.py has the man who actually threw.

       python3 build/kicks.py           every drawn week still ahead
       python3 build/kicks.py --dry     say what would move, write nothing
"""
import datetime as dt
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pagefile

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = "--dry" in sys.argv
NOW = dt.datetime.now(dt.timezone.utc)
# the same reach the rest of the sweep prices
HORIZON_DAYS = 21
SUM = ("https://site.api.espn.com/apis/site/v2/sports/football/%s"
       "/summary?event=%s")


# the board's own college spellings, as recorded: ESPN's summary writes
# Jacksonville State JXST where the board, and everything keyed on it, has
# JVST. A recorded spelling wins; ESPN's abbreviation only when none is held.
try:
    CFB_NAMES = json.load(open(os.path.join(D, "data", "cfb_names.json")))
except (OSError, ValueError):
    CFB_NAMES = {}


def board_club(lg, team):
    ab = (team.get("abbreviation") or "").strip()
    if lg == "college-football":
        for k in ("displayName", "location", "shortDisplayName"):
            hit = CFB_NAMES.get(team.get(k) or "")
            if hit:
                return hit
    return ab


def ask(job):
    lg, gid = job
    try:
        r = rq.get(SUM % (lg, gid), impersonate="chrome", timeout=25)
        if r.status_code != 200:
            return gid, None
        comp = (((r.json() or {}).get("header") or {}).get("competitions") or [{}])[0]
        when = comp.get("date")
    except Exception:
        return gid, None, {}
    clubs = {}
    for c in comp.get("competitors") or []:
        ab = board_club(lg, c.get("team") or {})
        if c.get("homeAway") in ("home", "away") and pagefile.named_club(ab):
            clubs[c["homeAway"]] = ab
    if not when:
        return gid, None, clubs
    # ESPN writes 2026-09-26T19:30Z; the page holds the same shape
    try:
        t = dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
    except ValueError:
        return gid, None, clubs
    return gid, t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), clubs


def main():
    s = pagefile.read()
    moved, asked, named = [], [], []

    for var, lg in (("SCHED", "nfl"), ("CFB", "college-football")):
        m = re.search(r"  var %s = (\[\[.*?\]\]);\n" % var, s, re.S)
        if not m:
            continue
        rows = json.loads(m.group(1))
        want = []
        for g in rows:
            # a side ESPN had not named when the week was drawn: asked again
            # whenever, until ESPN names it
            if not (pagefile.named_club(g[3]) and pagefile.named_club(g[4])):
                want.append((lg, str(g[1])))
                continue
            try:
                kick = dt.datetime.fromisoformat(g[2].replace("Z", "+00:00"))
            except ValueError:
                continue
            # a game that has started is the record of when it started
            if kick <= NOW or kick > NOW + dt.timedelta(days=HORIZON_DAYS):
                continue
            want.append((lg, str(g[1])))
        asked.append((var, len(want)))
        if not want:
            continue
        with ThreadPoolExecutor(8) as ex:
            got = list(ex.map(ask, want))
        fresh = {gid: iso for gid, iso, _ in got if iso}
        sides = {gid: clubs for gid, _, clubs in got}
        for g in rows:
            gid = str(g[1])
            final = os.path.exists(os.path.join(D, "site", "final", "%s.json" % gid))
            # the away club is index 3 and the home club index 4 everywhere
            for at, ha in ((3, "away"), (4, "home")):
                club = (sides.get(gid) or {}).get(ha)
                if club and not pagefile.named_club(g[at]):
                    named.append((var, gid, ha, g[at], club))
                    g[at] = club
                    if not final:
                        # whoever sat under the placeholder is nobody's
                        # starter; starters.py names the real club's man
                        p = 5 if at == 3 else 7
                        g[p], g[p + 1] = "", ""
            try:
                started = dt.datetime.fromisoformat(g[2].replace("Z", "+00:00")) <= NOW
            except ValueError:
                started = True
            iso = fresh.get(gid)
            if iso and iso != g[2] and not started:
                moved.append((var, g[3], g[4], g[2], iso))
                g[2] = iso
        s = (s[:m.start()] +
             "  var %s = %s;\n" % (var, json.dumps(rows, separators=(",", ":"))) +
             s[m.end():])

    print("asked about: " + ", ".join("%s %d" % x for x in asked))
    print("clubs ESPN has named since the draw: %d" % len(named))
    for var, gid, ha, was, club in named[:20]:
        print("   %-5s %s %-4s %s -> %s" % (var, gid, ha, was, club))
    print("kickoffs that moved: %d" % len(moved))
    for var, a, b, was, now in moved[:14]:
        print("   %-5s %-5s v %-5s  %s -> %s" % (var, a, b, was, now))
    if DRY:
        print("(dry run, nothing written)")
        return 0
    if not moved and not named:
        return 0
    if not pagefile.write(s):
        print("page changed under us, nothing written")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
