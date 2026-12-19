"""The college postseason, drawn: every bowl and every playoff game.

   The college season was drawn once, in September, off ESPN's regular season
   (seasontype 2), which ends with the conference title games and Army-Navy.
   ESPN files the bowls and the College Football Playoff as a season of their
   own (seasontype 3), and nothing ever asked for it, so the board's college
   page stopped at week 15 and the bowls and the playoff never came on (Jose,
   Dec 16, 2026: "where are the college playoffs and bowl games ... we already
   went over this for the conference championships").

   This asks ESPN for the postseason on every sweep and draws any game the
   board does not hold yet as an ordinary college row -- the same card, the
   same prices, the same passers as any week. From there the rest of the
   sweep treats it like every other row: kicks.py moves its kickoff and names
   a "TBD" side once the bracket fills it (advance.py, the moment the feeding
   game is final), starters.py names the passers,
   fill_week.py and cfb_ml.py price it, settle.py settles it.

   The weeks run on from 16, Sunday to Saturday Eastern, a week with no game
   skipped, and each one wears a
   name on the rail (BOWLS 1, CFP SEMIS, CFP TITLE). Each game wears its own
   title on the card -- CFP FIRST ROUND, CFP QUARTERFINAL · ROSE BOWL, GATOR
   BOWL -- held in GAME_TITLES by ESPN id, which any card of any league reads.

       python3 build/cfb_post.py          draw what is new, rename what moved
       python3 build/cfb_post.py --dry    say what would change, write nothing
"""
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pagefile
from kicks import board_club

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = "--dry" in sys.argv
NOW = dt.datetime.now(dt.timezone.utc)
SB = ("https://site.api.espn.com/apis/site/v2/sports/football/college-football"
      "/scoreboard?seasontype=3&groups=80&dates=%d&limit=300")
FIRST_WEEK = 16          # the regular season is fifteen weeks on this board
ET = dt.timezone(dt.timedelta(hours=-5))   # bowl season is all in standard time

try:
    BOWLS = json.load(open(os.path.join(D, "data", "cfb_bowls.json")))
except (OSError, ValueError):
    BOWLS = {}


def season_of(now):
    return now.year if now.month >= 7 else now.year - 1


def bowl_name(s):
    s = (s or "").strip()
    if s in BOWLS:
        return BOWLS[s]
    return re.sub(r"\s+Presented by .*$", "", s, flags=re.I)


def title_of(headline):
    """ESPN's headline, as the card says it."""
    h = (headline or "").strip()
    m = re.match(r"College Football Playoff (First Round|Quarterfinal|Semifinal)"
                 r"(?: Game)?(?: at the (.+))?$", h, re.I)
    if m:
        rnd = "CFP " + m.group(1).upper()
        return rnd + (" · " + bowl_name(m.group(2)).upper() if m.group(2) else "")
    if re.match(r"College Football Playoff National Championship", h, re.I):
        return "CFP NATIONAL CHAMPIONSHIP"
    return bowl_name(h).upper()


def cfp_round(title):
    for k, v in (("SEMIFINAL", "CFP SEMIS"), ("NATIONAL CHAMPIONSHIP", "CFP TITLE"),
                 ("QUARTERFINAL", "CFP QUARTERS"), ("FIRST ROUND", "CFP ROUND 1")):
        if k in title:
            return v
    return None


def bracket_feeders(events):
    """Which earlier game each still-open playoff side is waiting on.

       ESPN files a quarterfinal as #1 Georgia v TBD and says nothing of where
       the TBD comes from, but it does carry every side's seed (curatedRank),
       and a seeded bracket is its own map: in a round of G games the two
       lines that meet add up to 2G + 1 -- the 1 seed meets the 8/9 game, the
       winners of the 1 and 4 quarterfinals meet in a semifinal. A line's seed
       is the best seed that can come down it. So a TBD across from a known
       side is fed by the earlier game whose line completes the sum, and a
       game with both sides open takes the last two earlier games once every
       other game of its round has its own. Nothing is guessed: a bracket whose
       seeds do not add up, or a side two games could fill, is left as it is
       and the card keeps its "?" (Jose, Dec 16, 2026: "half one team and
       half the other ... like at a diagonal"). {gid: {"away"|"home": gid}}"""
    rounds = {}
    for e in events:
        comp = (e.get("competitions") or [{}])[0]
        head = " ".join(n.get("headline") or "" for n in comp.get("notes") or [])
        r = cfp_round(title_of(head)) if head.strip() else None
        if not r:
            continue
        sides = {}
        for c in comp.get("competitors") or []:
            t = c.get("team") or {}
            ab = board_club("college-football", t)
            ab = ab if pagefile.named_club(ab) else None
            seed = (c.get("curatedRank") or {}).get("current")
            sides[c.get("homeAway")] = (ab, seed if ab and isinstance(seed, int) and 0 < seed < 99 else None)
        rounds.setdefault(r, []).append({"id": str(e["id"]), "date": e.get("date") or "", "sides": sides})
    order = [r for r in ("CFP ROUND 1", "CFP QUARTERS", "CFP SEMIS", "CFP TITLE") if r in rounds]
    out, line = {}, {}          # line[gid]: the best seed that can come out of that game

    def seed_line(g):
        best = None
        for ha in ("away", "home"):
            ab, sd = g["sides"].get(ha, (None, None))
            v = sd if ab else line.get(out.get(g["id"], {}).get(ha))
            if v is None:
                return None
            best = v if best is None else min(best, v)
        return best

    for i, rnd in enumerate(order):
        games = sorted(rounds[rnd], key=lambda g: g["date"])
        if i:
            prev = sorted(rounds[order[i - 1]], key=lambda g: g["date"])
            want = 2 * len(games) + 1
            clubs_in = lambda g: {g["sides"].get(h, (None,))[0] for h in ("away", "home")} - {None}
            # an earlier game whose winner is already filed here is spoken for
            free = [p for p in prev if not any(clubs_in(p) & clubs_in(g) for g in games)]
            for g in games:
                for ha, other in (("away", "home"), ("home", "away")):
                    ab, _ = g["sides"].get(ha, (None, None))
                    oab, osd = g["sides"].get(other, (None, None))
                    if ab or not oab:
                        continue
                    # the known side's line: the earlier game it came out of, or its own seed (a bye)
                    came = [p for p in prev if oab in clubs_in(p)]
                    ol = line.get(came[0]["id"]) if came else osd
                    if ol is None:
                        continue
                    hit = [p for p in free if line.get(p["id"]) == want - ol]
                    if len(hit) == 1:
                        out.setdefault(g["id"], {})[ha] = hit[0]["id"]
                        free.remove(hit[0])
            open2 = [g for g in games if not any(g["sides"].get(h, (None,))[0] for h in ("away", "home"))]
            if len(open2) == 1 and len(free) == 2:
                a, b = sorted(free, key=lambda p: (line.get(p["id"]) or 99, p["date"]))
                out[open2[0]["id"]] = {"home": a["id"], "away": b["id"]}
        for g in games:
            v = seed_line(g)
            if v is not None:
                line[g["id"]] = v
        if i == 0:
            # the first round has to be a bracket at all: every game's two seeds
            # add up to the same number, or none of this is drawn
            sums = {sum(g["sides"].get(h, (None, 0))[1] or 0 for h in ("away", "home")) for g in games}
            if len(sums) != 1 or any(line.get(g["id"]) is None for g in games):
                return {}
    return out


def week_start(iso):
    """The Sunday, Eastern, of the week a kickoff falls in."""
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ET).date()
    return t - dt.timedelta(days=(t.weekday() + 1) % 7)


def iso_of(when):
    t = dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def main():
    season = season_of(NOW)
    r = rq.get(SB % season, impersonate="chrome", timeout=30)
    if r.status_code != 200:
        print("cfb_post: ESPN answered %d; nothing written" % r.status_code)
        return 0
    events = sorted((r.json() or {}).get("events") or [], key=lambda e: e.get("date") or "")
    if not events:
        print("cfb_post: no postseason filed yet for %d" % season)
        return 0

    s = pagefile.read()
    m = re.search(r"  var CFB = (\[\[.*?\]\]);\n", s, re.S)
    rows = json.loads(m.group(1))
    have = {str(g[1]): g for g in rows}

    # each club's last start: the passer a new card draws until starters.py
    # (or DraftKings) says otherwise -- the same word starters.py reads
    last = {}
    for g in sorted(rows, key=lambda g: g[2]):
        if not os.path.exists(os.path.join(D, "site", "final", "%s.json" % g[1])):
            continue
        for i, club in ((5, g[3]), (7, g[4])):
            if g[i + 1] and pagefile.named_club(club):
                last[club] = (g[i], str(g[i + 1]))

    # the weeks that hold a game, counted on from 16 with no empty ones
    # between: the semifinals are the week after the last bowls on the rail,
    # not two numbers on
    order = sorted({week_start(iso_of(e["date"])) for e in events if e.get("date")})
    wkof = {d: FIRST_WEEK + i for i, d in enumerate(order)}
    feeders = bracket_feeders(events)
    titles, added = {}, []
    for e in events:
        gid = str(e["id"])
        comp = (e.get("competitions") or [{}])[0]
        head = " ".join(n.get("headline") or "" for n in comp.get("notes") or []).strip()
        if head:
            titles[gid] = title_of(head)
        if gid in have:
            continue
        side = {}
        for c in comp.get("competitors") or []:
            side[c.get("homeAway")] = board_club("college-football", c.get("team") or {})
        away, home = side.get("away") or "TBD", side.get("home") or "TBD"
        when = iso_of(e["date"])
        wk = wkof[week_start(when)]
        aq = last.get(away, ("", "")) if pagefile.named_club(away) else ("", "")
        hq = last.get(home, ("", "")) if pagefile.named_club(home) else ("", "")
        row = [wk, gid, when, away, home, aq[0], aq[1], hq[0], hq[1], 0,
               "", "", "", "", "", ""]
        rows.append(row)
        added.append(row)

    # the rail's name for each postseason week: a week of playoff games only
    # says which round; any week with a bowl in it is a bowl week, counted
    post = {}
    for g in rows:
        if g[0] >= FIRST_WEEK:
            post.setdefault(g[0], []).append(titles.get(str(g[1]), ""))
    names, n = {}, 0
    for wk in sorted(post):
        rounds = {cfp_round(t) for t in post[wk]}
        if None in rounds or len(rounds) != 1:
            n += 1
            names[str(wk)] = "BOWLS %d" % n
        else:
            names[str(wk)] = rounds.pop()

    print("postseason: %d games on ESPN, %d new on the board" % (len(events), len(added)))
    for g in added:
        print("   W%d %s %s %-4s v %-4s %-20s %-20s %s"
              % (g[0], g[1], g[2], g[3], g[4], g[5] or "-", g[7] or "-", titles.get(g[1], "")))
    print("weeks: " + ", ".join("W%s %s" % kv for kv in sorted(names.items())))

    new = s[:m.start()] + "  var CFB = %s;\n" % json.dumps(rows, separators=(",", ":")) + s[m.end():]
    # a side ESPN has since filled is no longer waiting on anyone
    tbd = {str(g[1]): {"away": not pagefile.named_club(g[3]), "home": not pagefile.named_club(g[4])} for g in rows}
    feeders = {gid: {ha: f for ha, f in fs.items() if tbd.get(gid, {}).get(ha)} for gid, fs in feeders.items()}
    feeders = {gid: fs for gid, fs in feeders.items() if fs}
    for gid, fs in sorted(feeders.items()):
        print("   waits: %s %s" % (gid, ", ".join("%s <- %s" % kv for kv in sorted(fs.items()))))
    for var, val in (("GAME_TITLES", titles), ("CFB_WEEKNAMES", names), ("GAME_FEEDERS", feeders)):
        line = "  var %s = %s;\n" % (var, json.dumps(val, separators=(",", ":"), sort_keys=True, ensure_ascii=False))
        hit = re.search(r"  var %s = \{.*?\};\n" % var, new)
        if hit:
            # titles only grow: a game ESPN drops keeps the name it was drawn with
            if var == "GAME_TITLES":
                val = dict(json.loads(hit.group(0).split(" = ", 1)[1].rstrip(";\n")), **val)
                line = "  var %s = %s;\n" % (var, json.dumps(val, separators=(",", ":"), sort_keys=True, ensure_ascii=False))
            # the NFL bracket's waits are nfl_post.py's; only the college's are ours
            if var == "GAME_FEEDERS":
                ours = {str(g[1]) for g in rows}
                old = json.loads(hit.group(0).split(" = ", 1)[1].rstrip(";\n"))
                val = dict({k: v for k, v in old.items() if k not in ours}, **val)
                line = "  var %s = %s;\n" % (var, json.dumps(val, separators=(",", ":"), sort_keys=True, ensure_ascii=False))
            new = new[:hit.start()] + line + new[hit.end():]
        else:
            at = new.index("  var CFB = ")
            new = new[:at] + line + new[at:]
    if new == s:
        print("nothing changed")
        return 0
    if DRY:
        print("(dry run, nothing written)")
        return 0
    if not pagefile.write(new):
        print("page changed under us, nothing written")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
