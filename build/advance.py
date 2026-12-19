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

       4. the NFL's own rule (nfl_sides, below): the bracket is no secret.
          Seeds 1 to 7 come off ESPN's standings, the 1 seed hosts the lowest
          seed left and the other two meet, the higher seed hosts every game
          up to the Super Bowl, and the Super Bowl's home side alternates by
          its number. A side is named the moment the results so far leave
          one club that can stand there, which can be before its round ends.
          ESPN's word outranks it: where the two disagree nothing is written

   A winner ESPN has made final that neither way can place yet is "owed".
   --wait asks again every two minutes, three times, rather than guess.

       python3 build/advance.py            write
       python3 build/advance.py --wait     and ask again while one is owed
       python3 build/advance.py --dry      say what would change, write nothing
"""
import datetime as dt
import itertools
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pagefile
from kicks import board_club
import nfl_post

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
            sides[c["homeAway"]] = {"ref": (c.get("team") or {}).get("$ref"), "id": str(c.get("id") or ""),
                                    "winner": c.get("winner") is True}
    return gid, {"slot": str(tm.get("id") or ""), "to": str(tm.get("winnerAdvancesTo") or ""), "sides": sides}


SIDES = (("away", 3), ("home", 4))
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def roman(s):
    v = [ROMAN[c] for c in s]
    return sum(-a if a < b else a for a, b in zip(v, v[1:] + [0]))


def nfl_sides(rows, titles, core):
    """The NFL bracket by its own rule: ([(row, side, club, why)], [held or
       loud lines]).

       Every club is ESPN's team id. The seeds are ESPN's playoffSeed, and a
       conference is worked only once its three wild card games, as ESPN
       named them, are those seeds' own pairings (2 v 7, 3 v 6, 4 v 5, the
       higher seed at home): that is the check that the standings are final.
       A winner is ESPN's winner flag on the final. Every way the unplayed
       games can still go is run through the rule, and a side is named only
       where all of them put the same club on it.

       Which divisional card is the 1 seed's is ESPN's to say: it is read
       off a club already on one of the two cards, and held until then. The
       wild card cards themselves are ESPN's too (the slots are its own)."""
    rnd = lambda g: nfl_post.round_of(titles.get(str(g[1])))
    post = [g for g in rows if rnd(g)]
    if not any(pagefile.named_club(g[at]) for g in post if rnd(g) == "WILD CARD" for at in (3, 4)):
        return [], []
    when = dt.datetime.fromisoformat(min(g[2] for g in post).replace("Z", "+00:00"))
    try:
        table = {i: x for i, x in nfl_post.seeding(nfl_post.season_of(when)).items() if x[1]}
    except Exception:
        table = {}
    if not table:
        return [], ["held: ESPN's standings did not answer, so the NFL rule named nothing"]
    seed = lambda i: table[i][1]
    club = {i: board_club("nfl", x[2]) for i, x in table.items()}
    ident = {ab: i for i, ab in club.items()}
    if len(ident) != len(club):
        return [], ["LOUD: two clubs in ESPN's standings share a code; the NFL rule named nothing"]

    def on_row(g):
        return {ha: ident.get(g[at]) if pagefile.named_club(g[at]) else None for ha, at in SIDES}

    def on_espn(g):
        sides = (core.get(str(g[1])) or {}).get("sides") or {}
        return {ha: (lambda i: i if i in table else None)((sides.get(ha) or {}).get("id")) for ha, _ in SIDES}

    def conf_of(g):
        m = re.match(r"(AFC|NFC) ", titles.get(str(g[1])) or "")
        if m:
            return m.group(1)
        cs = {table[i][0] for i in list(on_row(g).values()) + list(on_espn(g).values()) if i}
        return cs.pop() if len(cs) == 1 else None

    def won(g):
        """ESPN's winner of a final, by id; None while there is none; False if
           ESPN's club on that side is not the row's."""
        flag = [ha for ha, x in ((core.get(str(g[1])) or {}).get("sides") or {}).items() if x["winner"]]
        if len(flag) != 1:
            return None
        e, r = on_espn(g)[flag[0]], on_row(g)[flag[0]]
        return False if e and r and e != r else (e or r)

    want, said, champs = [], [], {}
    for conf in ("AFC", "NFC"):
        def of(r, n):
            mine = [g for g in post if rnd(g) == r and conf_of(g) in (conf, None)]
            return mine if len(mine) == n else None

        wc = of("WILD CARD", 3)
        top = [i for i, x in table.items() if x[0] == conf and x[1] == 1]
        if not wc or len(top) != 1:
            if any(conf_of(g) == conf for g in post if rnd(g) == "WILD CARD"):
                said.append("held: the %s's three wild card games are not all named yet" % conf)
            continue
        fits = []
        for g in wc:
            r, e = on_row(g), on_espn(g)
            fits.append(r["home"] if r["away"] and r["home"] and all(e[ha] in (None, r[ha]) for ha in r)
                        and table[r["away"]][0] == table[r["home"]][0] == conf
                        and seed(r["away"]) + seed(r["home"]) == 9 else None)
        if None in fits or sorted(seed(i) for i in fits) != [2, 3, 4]:
            if all(pagefile.named_club(g[at]) for g in wc for at in (3, 4)):
                said.append("LOUD: the %s wild card games are not ESPN's seeds 2 v 7, 3 v 6, 4 v 5 with the "
                            "higher seed at home; the NFL rule named nothing there" % conf)
            continue
        # the conference's two divisional cards; where ESPN's title does not
        # say whose a card is, only the cards a club has already told apart
        div, ch = of("DIVISIONAL", 2), of("CHAMPIONSHIP", 1)
        both = bool(div)
        div = div or [g for g in post if rnd(g) == "DIVISIONAL" and conf_of(g) == conf][:2]
        res = [won(g) for g in wc]
        dres = [won(g) for g in div]
        cres = won(ch[0]) if ch else None
        if False in res + dres + [cres]:
            said.append("LOUD: a finished %s game's winner on ESPN is not the club on the board's row; "
                        "the NFL rule named nothing there" % conf)
            continue
        dwon = {w for w in dres if w}
        if cres:
            champs[conf] = cres
        # every way the unplayed games can still go: (the 1 seed's game, the
        # other divisional game, the conference final), each (home, away)
        ways = []
        for pick in itertools.product(*[[w] if w else [on_row(g)["away"], on_row(g)["home"]]
                                        for g, w in zip(wc, res)]):
            four = sorted([top[0]] + list(pick), key=seed)
            m1, m2 = (four[0], four[3]), (four[1], four[2])
            for w1 in [i for i in m1 if i in dwon] or m1:
                for w2 in [i for i in m2 if i in dwon] or m2:
                    ways.append((m1, m2, tuple(sorted((w1, w2), key=seed))))
        sure = lambda k, n: (lambda s: s.pop() if len(s) == 1 else None)({w[k][n] for w in ways})
        if True:
            # which card is the 1 seed's: by a club ESPN or the board already
            # has on one of them that can only be in one of the two games
            mark = {}
            for g in div:
                for i in {x for x in list(on_row(g).values()) + list(on_espn(g).values()) if x}:
                    k = {k for w in ways for k in (0, 1) if i in w[k]}
                    if len(k) == 1:
                        mark.setdefault(str(g[1]), set()).update(k)
            if both and len(mark) == 1 and all(len(k) == 1 for k in mark.values()):
                other = [g for g in div if str(g[1]) not in mark][0]
                mark[str(other[1])] = {1 - min(list(mark.values())[0])}
            ks = [mark.get(str(g[1])) for g in div]
            if any(k and len(k) != 1 for k in ks) or (len(ks) == 2 and ks[0] and ks[0] == ks[1]):
                said.append("LOUD: the clubs on the %s divisional cards do not sort into the 1 seed's game "
                            "and the other; the NFL rule named nothing there" % conf)
                ks = []
            for k in (0, 1):
                g = [g for g, x in zip(div, ks) if x == {k}]
                for n, ha in ((0, "home"), (1, "away")):
                    if not sure(k, n):
                        continue
                    if g:
                        want.append((g[0], ha, sure(k, n), "the 1 seed hosts the lowest seed left" if k == 0
                                     else "the other two winners, the higher seed at home"))
                    elif not any(sure(k, n) in on_row(r).values() for r in post if rnd(r) == "DIVISIONAL"):
                        said.append("held: %s is in the %s divisional game %s, and ESPN has not said which "
                                    "card that is" % (club[sure(k, n)], conf,
                                                      "the 1 seed hosts" if k == 0 else "without the 1 seed"))
        if ch:
            for n, ha in ((0, "home"), (1, "away")):
                if sure(2, n) and (sure(2, n) in dwon or len(dwon) == 2):
                    want.append((ch[0], ha, sure(2, n), "divisional winner, the higher seed at home"))
    # the Super Bowl: its home side alternates, the AFC champion's in an
    # even-numbered game (ESPN's own home side in all of LIII to LX)
    sb = [g for g in post if rnd(g) == "SUPER BOWL"]
    m = re.search(r"SUPER BOWL ([IVXLC]+)$", titles.get(str(sb[0][1])) or "") if len(sb) == 1 else None
    if champs and not m:
        said.append("held: the Super Bowl row carries no number, so its home side is not known")
    for conf, i in sorted(champs.items()) if m else ():
        ha = "home" if (roman(m.group(1)) % 2 == 0) == (conf == "AFC") else "away"
        want.append((sb[0], ha, i, "%s champion, %s in Super Bowl %s" % (conf, ha, m.group(1))))

    out = []
    for g, ha, i, why in want:
        at = dict(SIDES)[ha]
        e = on_espn(g)[ha]
        if e and e != i:
            said.append("LOUD: %s %s is %s by the NFL rule and %s on ESPN; not written"
                        % (g[1], ha, club[i], club[e]))
        elif pagefile.named_club(g[at]):
            if g[at] != club[i]:
                said.append("LOUD: %s %s reads %s and the NFL rule says %s; left as it is"
                            % (g[1], ha, g[at], club[i]))
        elif club[i] in (g[3], g[4]) or i in on_espn(g).values():
            said.append("LOUD: %s has %s on the other side from the NFL rule's; not written" % (g[1], club[i]))
        else:
            out.append((g, ha, club[i], "NFL rule: " + why))
    return out, said


# a league whose bracket follows a fixed rule the board can work for itself
RULES = {"nfl": nfl_sides}


def one_pass():
    """(what was filled, what is owed). Writes the page unless --dry."""
    s = pagefile.read()
    fm = re.search(r"  var GAME_FEEDERS = (\{.*?\});\n", s)
    feeders = json.loads(fm.group(1)) if fm else {}
    tm = re.search(r"  var GAME_TITLES = (\{.*?\});\n", s)
    titled = json.loads(tm.group(1)) if tm else {}
    filled, owed, said = [], [], []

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
        ask = {str(g[1]) for g in opened} | {str(g[1]) for g in rows if str(g[1]) in titled and g[2] <= last}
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

        def place(g, ha, club, why):
            gid = str(g[1])
            at = 3 if ha == "away" else 4
            filled.append((var, gid, ha, g[at], club, why))
            g[at] = club
            p = 5 if at == 3 else 7
            g[p], g[p + 1] = "", ""       # starters.py names the real club's man
            if gid in feeders:
                feeders[gid].pop(ha, None)
                if not feeders[gid]:
                    feeders.pop(gid)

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

            put = lambda ha, club, why: place(g, ha, club, why)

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
        # 4. the league's own rule, for whatever is still open
        if lg in RULES:
            more, lines = RULES[lg](rows, titled, core)
            said += lines
            for g, ha, club, why in more:
                place(g, ha, club, why)
        s = (s[:m.start()] + "  var %s = %s;\n" % (var, json.dumps(rows, separators=(",", ":"))) + s[m.end():])

    if filled and fm:
        fm = re.search(r"  var GAME_FEEDERS = (\{.*?\});\n", s)
        s = (s[:fm.start()] + "  var GAME_FEEDERS = %s;\n"
             % json.dumps(feeders, separators=(",", ":"), sort_keys=True) + s[fm.end():])
    for var, gid, ha, was, club, why in filled:
        print("   %-5s %s %-4s %s -> %s (%s)" % (var, gid, ha, was, club, why))
    for line in said:
        print("   " + line)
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
