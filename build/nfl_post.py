"""The NFL postseason, drawn: wild card through the Super Bowl.

   The NFL season was drawn once off ESPN's regular season (seasontype 2),
   weeks 1 to 18, and nothing ever asked for the playoffs, which ESPN files as
   a season of their own (seasontype 3). The Leagues drop-down showed WILD
   CARD, DIVISIONAL, CONF CHAMPS and SUPER BOWL dimmed because the board held
   no game for any of them -- the same miss as the college bowls (Dec 16,
   2026: every season phase is on the board before the one ahead of it ends).

   This asks ESPN for the playoffs on every sweep, the way cfb_post.py asks
   for the bowls, and draws any game the board does not hold yet as an
   ordinary NFL row: the same card, the same passers, the same prices. From
   there the sweep treats it like any week: kicks.py moves its kickoff and
   names a "TBD" side once ESPN seeds it, starters.py names the passers,
   fill_week.py prices it, settle.py settles it.

   The rounds run on from the regular season: WILD CARD is week 19,
   DIVISIONAL 20, the conference championships 21 and the Super Bowl 22,
   whatever week number ESPN files them under (it files this Super Bowl as
   week 4, last season's as week 5). Each game wears its round as its title
   in GAME_TITLES -- AFC WILD CARD, NFC DIVISIONAL, AFC CHAMPIONSHIP, SUPER
   BOWL LXI.

   A side still open is cut on the diagonal (GAME_FEEDERS) only where the
   NFL's own seeding, read off ESPN's standings, leaves exactly one game that
   can fill it: the divisional round reseeds (the 1 seed meets the lowest
   seed left), so a divisional side waits on one wild card game only once the
   others in its conference leave no other way; a conference final waits on
   the other divisional game of its conference; the Super Bowl on the other
   conference's final. Anything less certain keeps its "?".

       python3 build/nfl_post.py          draw what is new, rename what moved
       python3 build/nfl_post.py --dry    say what would change, write nothing
"""
import datetime as dt
import itertools
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pagefile

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = "--dry" in sys.argv
NOW = dt.datetime.now(dt.timezone.utc)
SB = ("https://site.api.espn.com/apis/site/v2/sports/football/nfl"
      "/scoreboard?seasontype=3&week=%d&dates=%d&limit=50")
STAND = ("https://site.api.espn.com/apis/v2/sports/football/nfl"
         "/standings?season=%d&seasontype=2")
# the board's week for each round: the regular season is eighteen weeks
ROUND_WEEK = {"WILD CARD": 19, "DIVISIONAL": 20, "CHAMPIONSHIP": 21, "SUPER BOWL": 22}


def season_of(now):
    return now.year if now.month >= 7 else now.year - 1


def get(url):
    r = rq.get(url, impersonate="chrome", timeout=30)
    return r.json() if r.status_code == 200 else None


def title_of(headline):
    """ESPN's note, as the card says it: AFC WILD CARD, SUPER BOWL LXI."""
    h = re.sub(r"\s+", " ", (headline or "").strip())
    m = re.match(r"(?:(AFC|NFC) )?(Wild Card|Divisional)(?: Round)?(?: Playoffs?)?$", h, re.I)
    if m:
        return ((m.group(1) + " ") if m.group(1) else "").upper() + m.group(2).upper()
    m = re.match(r"(AFC|NFC) Championship", h, re.I)
    if m:
        return m.group(1).upper() + " CHAMPIONSHIP"
    m = re.match(r"Super Bowl(?: ([LXVI]+))?$", h, re.I)
    if m:
        return "SUPER BOWL" + (" " + m.group(1).upper() if m.group(1) else "")
    return None


def round_of(title):
    for k in ROUND_WEEK:
        if k in (title or ""):
            return k
    return None


def iso_of(when):
    t = dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def club_of(c):
    ab = ((c.get("team") or {}).get("abbreviation") or "").strip()
    return ab if pagefile.named_club(ab) else None


def seeding(season):
    """{ESPN's team id: (conference, playoff seed, ESPN's team record)} off
       ESPN's standings. The seed is ESPN's own playoffSeed, tiebreaks and
       all; nothing here works one out."""
    j = get(STAND % season) or {}
    out = {}
    for ch in j.get("children") or []:
        conf = (ch.get("abbreviation") or "").upper()
        for e in (ch.get("standings") or {}).get("entries") or []:
            st = {s.get("name"): s.get("value") for s in e.get("stats") or []}
            seed = st.get("playoffSeed")
            t = e.get("team") or {}
            out[str(t.get("id"))] = (conf, int(seed) if seed else None, t)
    return out


def standings(season):
    """{club: (conference, playoff seed)} off ESPN's standings."""
    return {t.get("abbreviation"): (conf, seed) for conf, seed, t in seeding(season).values()}


def bracket_feeders(games, seeds):
    """Which earlier game each still-open side is waiting on, by NFL rules.
       games: [{id, round, conf, sides: {away|home: club|None}, winner}]
       {gid: {"away"|"home": gid}}"""
    out = {}
    by = {}
    for g in games:
        by.setdefault(g["round"], []).append(g)
    conf_of = lambda ab: (seeds.get(ab) or (None, None))[0]
    seed_of = lambda ab: (seeds.get(ab) or (None, None))[1]
    clubs = lambda g: {v for v in g["sides"].values() if v}

    def games_of(rnd, conf):
        return [g for g in by.get(rnd, [])
                if g.get("conf") == conf or any(conf_of(c) == conf for c in clubs(g))]

    def one_open(g):
        """(open side, the known club) or None"""
        s = g["sides"]
        if bool(s.get("away")) == bool(s.get("home")):
            return None
        return ("away", s["home"]) if s.get("home") else ("home", s["away"])

    for conf in ("AFC", "NFC"):
        wc = games_of("WILD CARD", conf)
        top = [ab for ab, (c, sd) in seeds.items() if c == conf and sd == 1]
        # the divisional round: the 1 seed and the three wild card winners,
        # reseeded -- the 1 meets the lowest seed left, the other two meet
        if len(wc) == 3 and len(top) == 1 and all(len(clubs(g)) == 2 for g in wc) \
                and all(seed_of(c) for g in wc for c in clubs(g)):
            open_wc = [g for g in wc if not g["winner"]]
            ways = []
            for pick in itertools.product(*[sorted(clubs(g)) for g in open_wc]):
                left = sorted([top[0]] + [g["winner"] for g in wc if g["winner"]] + list(pick), key=seed_of)
                ways.append(({left[0]: left[3], left[3]: left[0], left[1]: left[2], left[2]: left[1]}, set(pick)))
            for g in games_of("DIVISIONAL", conf):
                oo = one_open(g)
                if not oo:
                    continue
                ha, known = oo
                can = {m[known] for m, _ in ways if known in m}
                hit = [w for w in open_wc if clubs(w) == can]
                if len(can) == 2 and len(hit) == 1:
                    out.setdefault(g["id"], {})[ha] = hit[0]["id"]
        # a conference final: the winners of its two divisional games
        div = games_of("DIVISIONAL", conf)
        for g in games_of("CHAMPIONSHIP", conf):
            oo = one_open(g)
            if not oo or len(div) != 2:
                continue
            ha, known = oo
            other = [d for d in div if known not in clubs(d)]
            if len(other) == 1 and not other[0]["winner"]:
                out.setdefault(g["id"], {})[ha] = other[0]["id"]
    # the Super Bowl: the AFC champion and the NFC champion
    for g in by.get("SUPER BOWL", []):
        oo = (lambda s: None if bool(s.get("away")) == bool(s.get("home"))
              else (("away", s["home"]) if s.get("home") else ("home", s["away"])))(g["sides"])
        if not oo:
            continue
        ha, known = oo
        other = [c for c in by.get("CHAMPIONSHIP", []) if c.get("conf") and c["conf"] != conf_of(known)]
        if len(other) == 1 and not other[0]["winner"]:
            out.setdefault(g["id"], {})[ha] = other[0]["id"]
    return out


def main():
    season = season_of(NOW)
    events, seen = [], set()
    for wk in range(1, 6):
        j = get(SB % (wk, season))
        if j is None:
            print("nfl_post: ESPN did not answer for week %d; nothing written" % wk)
            return 0
        for e in j.get("events") or []:
            if str(e["id"]) not in seen:
                seen.add(str(e["id"]))
                events.append(e)
    events.sort(key=lambda e: e.get("date") or "")
    if not events:
        print("nfl_post: no postseason filed yet for %d" % season)
        return 0
    seeds = standings(season)

    s = pagefile.read()
    m = re.search(r"  var SCHED = (\[\[.*?\]\]);\n", s, re.S)
    rows = json.loads(m.group(1))
    have = {str(g[1]): g for g in rows}

    # each club's last start: the passer a new card draws until starters.py
    # (or DraftKings) says otherwise
    last = {}
    for g in sorted(rows, key=lambda g: g[2]):
        if not os.path.exists(os.path.join(D, "site", "final", "%s.json" % g[1])):
            continue
        for i, club in ((5, g[3]), (7, g[4])):
            if g[i + 1] and pagefile.named_club(club):
                last[club] = (g[i], str(g[i + 1]))

    titles, added, games = {}, [], []
    for e in events:
        gid = str(e["id"])
        comp = (e.get("competitions") or [{}])[0]
        head = " ".join(n.get("headline") or "" for n in comp.get("notes") or []).strip()
        t = title_of(head) or title_of(e.get("name") or "")
        rnd = round_of(t)
        if not rnd:
            print("nfl_post: %s reads %r, not a round; left off" % (gid, head))
            continue
        titles[gid] = t
        sides, winner = {}, None
        for c in comp.get("competitors") or []:
            sides[c.get("homeAway")] = club_of(c)
            if c.get("winner") and club_of(c):
                winner = club_of(c)
        mc = re.match(r"(AFC|NFC) ", t)
        games.append({"id": gid, "round": rnd, "conf": mc.group(1) if mc else None,
                      "sides": sides, "winner": winner})
        if gid in have:
            continue
        away, home = sides.get("away") or "TBD", sides.get("home") or "TBD"
        aq = last.get(away, ("", ""))
        hq = last.get(home, ("", ""))
        row = [ROUND_WEEK[rnd], gid, iso_of(e["date"]), away, home,
               aq[0], aq[1], hq[0], hq[1], "", "", "", ""]
        rows.append(row)
        added.append(row)

    print("postseason: %d games on ESPN, %d new on the board" % (len(events), len(added)))
    for g in added:
        print("   W%d %s %s %-4s v %-4s %-20s %-20s %s"
              % (g[0], g[1], g[2], g[3], g[4], g[5] or "-", g[7] or "-", titles.get(g[1], "")))

    new = s[:m.start()] + "  var SCHED = %s;\n" % json.dumps(rows, separators=(",", ":"), ensure_ascii=False) + s[m.end():]
    feeders = bracket_feeders(games, seeds)
    tbd = {str(g[1]): {"away": not pagefile.named_club(g[3]), "home": not pagefile.named_club(g[4])} for g in rows}
    feeders = {gid: {ha: f for ha, f in fs.items() if tbd.get(gid, {}).get(ha)} for gid, fs in feeders.items()}
    feeders = {gid: fs for gid, fs in feeders.items() if fs}
    for gid, fs in sorted(feeders.items()):
        print("   waits: %s %s" % (gid, ", ".join("%s <- %s" % kv for kv in sorted(fs.items()))))
    ours = {str(g[1]) for g in rows}
    for var, val in (("GAME_TITLES", titles), ("GAME_FEEDERS", feeders)):
        hit = re.search(r"  var %s = \{.*?\};\n" % var, new)
        old = json.loads(hit.group(0).split(" = ", 1)[1].rstrip(";\n")) if hit else {}
        if var == "GAME_TITLES":
            # titles only grow: a game ESPN drops keeps the name it was drawn with
            val = dict(old, **val)
        else:
            # the college bracket's waits are cfb_post.py's; only the NFL's are ours
            val = dict({k: v for k, v in old.items() if k not in ours}, **val)
        line = "  var %s = %s;\n" % (var, json.dumps(val, separators=(",", ":"), sort_keys=True, ensure_ascii=False))
        if hit:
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
