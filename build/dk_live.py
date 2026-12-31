"""DraftKings' own live game state, handed to the clock every few seconds.

   ESPN's game page ran two and a half minutes behind DraftKings' tracker on
   Oct 17, 2026 (NW at MSU: DraftKings 1:03 left, ESPN 3:29), and an alert
   read off ESPN said "OSU in the red zone" after the drive was over (Jose:
   "we're a full 30 seconds behind... DraftKings has a timer right?").
   DraftKings answers only a Chrome-shaped handshake, which neither the site
   nor the clock can make, so this runs on GitHub (.github/workflows/dklive.yml),
   started by the clock when football is on, and reads DraftKings' league
   lists -- one request a league -- every few seconds. Each game whose score,
   clock, down or ball moved is posted to /push {dklive}, signed, and the
   clock uses it for the alerts and sends it to any open page.

   It stops on its own when nothing is on or due inside half an hour, or
   before GitHub's six-hour limit; the clock starts it again if needed.

       python3 build/dk_live.py            run
       python3 build/dk_live.py --once     one read, printed
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
from read_dk import ask
from slip_track import Board
import slip_track
import whoname
import dk_kicks
import nba_live

SITE = "https://the-arenasports.pages.dev/push"
LEAGUES = {"nfl": 88808, "ncaaf": 87637, "nba": 42648}
NBA_HOURS = 3.5      # a tip is on, or about to be, for this long


def nba_games():
    """DraftKings' event id for each NBA game on the cards, to ESPN's id and
       its tip (site/nba_cards.json, where each game carries "dk")."""
    try:
        games = json.load(open(os.path.join(D, "site", "nba_cards.json"))).get("games") or {}
    except (OSError, ValueError):
        return {}
    return {str(g.get("dk")): (str(gid), g.get("when") or "") for gid, g in games.items() if g.get("dk")}


def nba_clubs():
    """{ESPN id: (away, home, tip)} for each NBA game on the cards."""
    try:
        games = json.load(open(os.path.join(D, "site", "nba_cards.json"))).get("games") or {}
    except (OSError, ValueError):
        return {}
    return {str(gid): ((g.get("away") or {}).get("ab"), (g.get("home") or {}).get("ab"), g.get("when") or "") for gid, g in games.items()}


def nba_state(games, e):
    """One DraftKings NBA event as the board reads a game: the score, the
       clock ("5:55 - 4th", the football shape), and each quarter's points,
       away first (Jose, Dec 23, 2026: "the DK clock")."""
    if (e.get("status") or "") not in ("STARTED", "SUSPENDED"):
        return None, None
    hit = games.get(str(e.get("id")))
    by_role = {(p.get("venueRole") or "").lower(): p for p in e.get("participants") or []}
    away, home = by_role.get("away"), by_role.get("home")
    if not hit or not away or not home:
        return None, None
    first = sorted(e.get("participants") or [], key=lambda p: p.get("sortOrder") or 0)[0]

    def pair(c):
        try:
            a, b = int(c.get("firstTeamScore") or 0), int(c.get("secondTeamScore") or 0)
        except (TypeError, ValueError):
            a, b = 0, 0
        return [a, b] if first is away else [b, a]
    card = e.get("eventScorecard") or {}
    live = e.get("liveGameState") or {}
    secs, per = live.get("gameTime"), period(live.get("period"))
    clock = ("%d:%02d - %s" % (secs // 60, secs % 60, per)) if isinstance(secs, int) and per not in ("Half",) else per
    qs = [pair(c) for c in sorted(card.get("scorecards") or [], key=lambda c: c.get("intervalNumber") or 0)
          if isinstance(c.get("intervalNumber"), int) and c.get("intervalNumber") < 100]
    return hit[0], {"sc": pair(card.get("mainScorecard") or {}), "clock": clock, "qs": qs,
                    "running": bool(live.get("isClockRunning")), "nba": 1}


def nba_due(games):
    now = dt.datetime.now(dt.timezone.utc)
    for gid, when in games.values():
        try:
            k = dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
        except ValueError:
            continue
        if -NBA_HOURS * 3600 < (now - k).total_seconds() < QUIET:
            return True
    return False
EVERY = 3            # seconds between reads
QUIET = 30 * 60      # nothing on or due this long: stop
LIMIT = 5.6 * 3600   # GitHub stops a job at six hours
ONCE = "--once" in sys.argv
ORD = {"1": "1st", "2": "2nd", "3": "3rd", "4": "4th"}


def period(p):
    p = str(p or "")
    for k, v in (("1st", "1st"), ("2nd", "2nd"), ("3rd", "3rd"), ("4th", "4th"), ("overtime", "OT"), ("half", "Half")):
        if k in p.lower():
            return v
    return p


def state_of(board, e):
    """One DraftKings event as the clock reads a game, keyed by ESPN's id."""
    if (e.get("status") or "") not in ("STARTED", "SUSPENDED"):
        return None, None
    by_role = {(p.get("venueRole") or "").lower(): p for p in e.get("participants") or []}
    away, home = by_role.get("away"), by_role.get("home")
    if not away or not home:
        return None, None
    ca, ch = board.clubs(away.get("name")), board.clubs(home.get("name"))
    best = None
    for g, lg in board.rows:
        if g[3] in ca and g[4] in ch:
            k = dt.datetime.fromisoformat(g[2].replace("Z", "+00:00"))
            gap = abs((dt.datetime.now(dt.timezone.utc) - k).total_seconds())
            if gap < 8 * 3600 and (best is None or gap < best[0]):
                best = (gap, g)
    if not best:
        return None, None
    g = best[1]
    sc = (e.get("eventScorecard") or {}).get("mainScorecard") or {}
    first = sorted(e.get("participants") or [], key=lambda p: p.get("sortOrder") or 0)[0]
    a, b = int(sc.get("firstTeamScore") or 0), int(sc.get("secondTeamScore") or 0)
    score = [a, b] if first is away else [b, a]
    live = e.get("liveGameState") or {}
    secs = live.get("gameTime")
    per = period(live.get("period"))
    clock = ("%d:%02d - %s" % (secs // 60, secs % 60, per)) if isinstance(secs, int) and per not in ("Half",) else per
    ld = sc.get("liveScoreData") or {}
    short = ld.get("shortName") or ""
    poss = ""
    for p, ab in ((away, g[3]), (home, g[4])):
        if short and ((p.get("metadata") or {}).get("shortName") or "") == short:
            poss = ab
    down, togo, yl = ld.get("americanFootballCurrentDown"), ld.get("americanFootballYardsToGo"), ld.get("americanFootballYardLine")
    try:
        to_goal = int(yl)
    except (TypeError, ValueError):
        to_goal = None
    out = {"sc": score, "clock": clock, "poss": poss,
           "down": ("%s & %s" % (ORD.get(str(down), str(down)), togo)) if down and togo else "",
           "toGoal": to_goal, "rz": bool(poss and to_goal is not None and 0 < to_goal <= 20),
           "running": bool(live.get("isClockRunning"))}
    return str(g[1]), out


HOLD = 9             # seconds a down and spot must stand when they do not follow
SETTLED = {}         # gid -> {"at": the reading shown, "new": the one waiting, "t": since when, "sc": score}


def follows(a, b):
    """Whether reading b is the next play after a: (poss, down, togo, toGoal).
    DraftKings' man types the spot and the down as he sees them and puts them
    right after: NYJ read 1st & 10 at the 31, 2nd & 49, 2nd & 10 and 1st & 25
    in 38 seconds (Dec 27, 2026: "look at the down and distance")."""
    if not a or not b or a[0] != b[0] or None in a[1:] or None in b[1:]:
        return False
    gain = a[3] - b[3]
    if b[1] == a[1] and abs(gain) <= 3 and (b[2] == a[2] or abs(b[2] - (a[2] - gain)) <= 1):
        return bool(gain)            # the same down put right by a yard or two
    if not -12 <= gain <= 25:
        return False
    first = b[1] == 1 and b[2] == min(10, b[3])
    if gain >= a[2]:
        return first
    return b[1] == a[1] + 1 and abs(b[2] - (a[2] - gain)) <= 1


def settle(gid, st, now=None):
    """The down, the spot and the ball as they stand once the play is sorted
    out; the score and the clock go through untouched."""
    now = now or time.time()
    m = re.match(r"(\d)\w* & (\d+)$", st.get("down") or "")
    raw = (st.get("poss"), int(m.group(1)) if m else None, int(m.group(2)) if m else None, st.get("toGoal"))
    h = SETTLED.setdefault(gid, {"at": None, "new": None, "t": 0, "sc": st["sc"], "dead": None})
    if st["sc"] != h["sc"]:
        # a score: the down it came on says nothing until there is a new one
        h["sc"], h["dead"] = st["sc"], raw[1:3]
    up = bool(h["dead"]) and raw[1:3] != h["dead"]
    if up:
        h["dead"] = None
    if raw != h["at"]:
        if raw != h["new"]:
            h["new"], h["t"] = raw, now
        if h["at"] is None or raw[1] is None or h["dead"] or up or follows(h["at"], raw) or \
                now - h["t"] >= (HOLD if (raw[2] or 0) <= 35 else 30):
            h["at"], h["new"] = raw, None
    else:
        h["new"] = None
    poss, dn, togo, yl = h["at"]
    return dict(st, poss=poss, toGoal=yl, rz=bool(poss and yl is not None and 0 < yl <= 20),
                down="" if h["dead"] or not dn else "%s & %s" % (ORD.get(str(dn), str(dn)), togo))


def box_of(gid, lg):
    """ESPN's box score for one game, trimmed to what a card reads: each
    passer's, runner's, catcher's and kicker's line. Asked only when DraftKings shows a
    play happened -- the page never asks ESPN itself while DraftKings is on
    (Jose, Oct 18, 2026: "we have 3 clocks")."""
    url = "https://site.api.espn.com/apis/site/v2/sports/football/%s/summary?event=%s" % (
        "college-football" if lg == "ncaaf" else "nfl", gid)
    try:
        d = rq.get(url, impersonate="chrome", timeout=10).json()
    except Exception:
        return None
    out, tds = [], other_tds(d)
    for t in (d.get("boxscore") or {}).get("players") or []:
        cats = []
        for c in t.get("statistics") or []:
            if c.get("name") not in ("passing", "rushing", "receiving", "kicking"):
                continue
            cats.append({"name": c["name"], "labels": c.get("labels") or [],
                         "athletes": [{"athlete": {"id": str((a.get("athlete") or {}).get("id")),
                                                   "displayName": (a.get("athlete") or {}).get("displayName"),
                                                   "jersey": (a.get("athlete") or {}).get("jersey")},
                                       "stats": a.get("stats") or []} for a in c.get("athletes") or []]})
        mine = [x for x in tds if x[0] == str((t.get("team") or {}).get("id"))]
        cats.append({"name": "other", "labels": ["TD"], "athletes": [{"athlete": {"id": x[1], "displayName": x[2]}, "stats": [str(x[3])]} for x in mine]})
        out.append({"team": {"id": str((t.get("team") or {}).get("id")), "abbreviation": (t.get("team") or {}).get("abbreviation")},
                    "statistics": cats})
    # and the win-chance line, play by play, for the card's graph
    wp = [{"homeWinPercentage": round(w.get("homeWinPercentage") or 0, 3), "playId": w.get("playId")}
          for w in d.get("winprobability") or []]
    return {"players": out, "wp": wp, "lp": last_passers(d, out)} if out else None


FUMBLE_TD = re.compile(r"(?:-?\d+\s+Yds?\s+)?(?:Fumble (?:Recovery|Return)|Return of Blocked)\b", re.I)


def other_tds(d):
    """[club id, ESPN id, name, count] for each man who scored any way but a
    run or a catch: a kick or a punt back, an interception, a fumble. ESPN's
    defensive TD column repeats some of those and not others, so the larger
    of the two is his count; an offensive man's fumble recovery is in no
    column at all, only in the scoring play's words. The page counts the same
    way (otherTd in src/34-app-5.js)."""
    fold = lambda x: re.sub(r"[^a-z ]", "", re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", str(x or "").lower())).strip()
    men = {}
    for t in (d.get("boxscore") or {}).get("players") or []:
        for c in t.get("statistics") or []:
            i = (c.get("labels") or []).index("TD") if "TD" in (c.get("labels") or []) else -1
            for a in c.get("athletes") or []:
                p = a.get("athlete") or {}
                m = men.setdefault(str(p.get("id")), [str((t.get("team") or {}).get("id")), p.get("displayName") or "", {}])
                try:
                    m[2][c.get("name")] = int((a.get("stats") or [])[i]) if i >= 0 else 0
                except (ValueError, IndexError):
                    pass
    words = []
    for p in d.get("scoringPlays") or []:
        x = p.get("text") or ""
        words += [fold(x[:m.start()]) for m in FUMBLE_TD.finditer(x)] if "SAFETY" not in x else []
    out = []
    for pid, (tid, name, n) in men.items():
        k = fold(name)
        back = n.get("kickReturns", 0) + n.get("puntReturns", 0) + n.get("interceptions", 0) + sum(1 for w in words if k and (" " + w).endswith(" " + k))
        n = max(n.get("defensive", 0), back)
        if n:
            out.append([tid, pid, name, n])
    return out


PASSER = re.compile(r"(?:^|\)\s*)([A-Z][A-Za-z'\-]*)\.\s?([A-Z][A-Za-z'\-]+(?:\s(?:Jr|Sr|II|III|IV)\.?)?)\s+(?:pass|sacked|scrambles)\b")


def last_passers(d, box):
    """Who threw each club's last pass, by ESPN id: a man on the bench reads
       0% on his touchdown leg, whatever his price said (Jose, Nov 29, 2026:
       Burrow 2+ with one, two minutes left, and the leg sat blank)."""
    fold = lambda x: re.sub(r"[^a-z]", "", re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", str(x or "").lower()))
    passers = {}
    for t in box:
        for c in t["statistics"]:
            if c["name"] == "passing":
                passers[t["team"]["id"]] = [a["athlete"] for a in c["athletes"]]
    out = {}
    drives = list((d.get("drives") or {}).get("previous") or [])
    if (d.get("drives") or {}).get("current"):
        drives.append(d["drives"]["current"])
    for dr in drives:
        tid = str((dr.get("team") or {}).get("id") or "")
        for pl in dr.get("plays") or []:
            m = PASSER.search(pl.get("text") or "")
            if not m or tid not in passers:
                continue
            ini, sur = m.group(1)[0].lower(), fold(m.group(2))
            hit = [a for a in passers[tid] if fold((a.get("displayName") or "").split(" ", 1)[-1]) == sur
                   and (a.get("displayName") or " ")[0].lower() == ini]
            if len(hit) == 1:
                out[tid] = hit[0]["id"]
    return out


# ---- the live price of each prop leg on his open slips ----
# DraftKings re-lists a prop once a game is on, under new ids, so a leg is
# found again by its man and its rung inside its own event, never by the id it
# was placed with, and never by a name across games (Jose, Nov 29, 2026: "the
# same % on the prop legs"). What DraftKings no longer lists is left out, and
# the page works the chance out itself.
legs_at, LEGS = 0, []


def open_legs(board):
    """His open prop legs, re-read from the wallet once a minute: one GET a
    minute while this runs, against the 100,000 a day."""
    global legs_at, LEGS
    if time.time() - legs_at < 60:
        return LEGS
    legs_at = time.time()
    try:
        sent = rq.get(slip_track.BETS, impersonate="chrome", timeout=10).json().get("sent") or []
    except Exception:
        return LEGS
    props = board.prices.get("PROPS") or {}
    rows = {str(g[1]): g for g, lg in board.rows}
    out = []
    for bet in sent:
        if str(bet.get("status") or "").lower() != "open":
            continue
        for lg in bet.get("legs") or []:
            if str(lg.get("status") or "").lower() not in ("", "open") or not lg.get("g"):
                continue
            gid, sel = str(lg["g"]), lg.get("sel") or ""
            key = sel or "p:%s:%s:%s" % (lg.get("g") or "", lg.get("market") or lg.get("label") or "", lg.get("pick") or "")
            hit = None
            # a rung off the board's own ladder: the man is the passer on that side
            for kind in ("ptd", "atd"):
                for s, side in enumerate((props.get(gid) or {}).get(kind) or []):
                    for i, c in enumerate(side or []):
                        if sel and c and c[1] == sel and gid in rows:
                            g = rows[gid]
                            hit = {"kind": kind, "n": i + 1, "name": g[5 + 2 * s], "espn": str(g[6 + 2 * s])}
            if not hit:
                m = re.match(r"^(.+?)\s+(anytime touchdown scorer|anytime td scorer|passing touchdowns)$", str(lg.get("market") or ""), re.I)
                n = re.match(r"^(\d+)\+", str(lg.get("pick") or "").strip())
                if m:
                    hit = {"kind": "ptd" if "passing" in m.group(2).lower() else "atd",
                           "n": int(n.group(1)) if n else 1, "name": m.group(1), "espn": str(lg.get("pid") or "")}
            if hit:
                hit.update(key=key, g=gid)
                out.append(hit)
    LEGS = out
    return out


ATD_RUNG = {"anytime td scorer": 1, "2+ tds": 2, "3+ tds": 3}
prices_at = {}


def live_prices(board, eid, gid, legs):
    """{leg key: American price} for this game's legs that DraftKings lists now."""
    mine = [x for x in legs if x["g"] == gid]
    if not mine:
        return None
    was = prices_at.get(eid)
    if was and time.time() - was[0] < 15:
        return was[1]
    px = {}
    for cat, kind in ((1000, "ptd"), (1003, "atd")):
        want = [x for x in mine if x["kind"] == kind]
        if not want:
            continue
        d = ask(None, None, "/sportscontent/dkusmd/v1/events/%s/categories/%d" % (eid, cat)) or {}
        mks = {m["id"]: (m.get("name") or "") for m in d.get("markets") or []}
        for s in d.get("selections") or []:
            name = mks.get(s.get("marketId"), "")
            odds = str((s.get("displayOdds") or {}).get("american") or "").replace("\u2212", "-")
            if not odds:
                continue
            man = [p for p in s.get("participants") or [] if (p.get("type") or "") == "Player"]
            dk_espn = str((board.dkp.get(str(man[0].get("id"))) or {}).get("espn") or "") if man else ""
            for x in want:
                if kind == "ptd":
                    if not name.endswith(" Passing Touchdowns"):
                        continue
                    who = name[: -len(" Passing Touchdowns")]
                    rung = s.get("milestoneValue") or (re.match(r"^(\d+)\+$", str(s.get("label") or "").strip()) or [None, None])[1]
                else:
                    rung = ATD_RUNG.get(name.lower())
                    who = (man[0].get("name") if man else "") or s.get("label") or ""
                if not rung or int(rung) != x["n"]:
                    continue
                if (dk_espn and x["espn"] and dk_espn == x["espn"]) or whoname.same(who, x["name"]):
                    px[x["key"]] = odds
    prices_at[eid] = (time.time(), px)
    return px


def due_soon(board):
    now = dt.datetime.now(dt.timezone.utc)
    for g, lg in board.rows:
        k = dt.datetime.fromisoformat(g[2].replace("Z", "+00:00"))
        if -5 * 3600 < (now - k).total_seconds() < QUIET:
            return True
    return False


def main():
    board = Board()
    secret = os.environ.get("ASK_SECRET", "")
    sent, t0, quiet_since, gone = {}, time.time(), None, {}
    kicks, kicked_at, said_at = {}, 0, {}
    posted_at, boxes, raws, again = 0, {}, {}, {}
    nba = nba_games()
    # his men's counts off NBA.com, when DraftKings' score moves (nba_live.py)
    hoops = nba_live.Live(nba_clubs())
    if not ONCE:
        hoops.start()
    while time.time() - t0 < LIMIT:
        moved, on, seen = {}, False, set()
        for lg, lid in LEAGUES.items():
            d = ask(None, None, "/sportscontent/dkusmd/v1/leagues/%d" % lid) or {}
            for e in d.get("events") or []:
                # the NBA: the score, the clock and the quarters, nothing more
                if lg == "nba":
                    gid, st = nba_state(nba, e)
                    if gid:
                        on = True
                        seen.add(gid)
                        hoops.score(gid, st["sc"])
                        if sent.get(gid) != st or time.time() - said_at.get(gid, 0) > 30:
                            moved[gid] = st
                    continue
                gid, st = state_of(board, e)
                if not gid:
                    continue
                on = True
                seen.add(gid)
                # a game that sits still (a timeout, a review) is said again
                # every half minute, so nobody takes its quiet for a lost line
                # a play happened (score, down, ball or possession moved): the
                # box score comes along, read once here for every screen
                # and once more twenty seconds on: ESPN writes a play down after
                # DraftKings shows it, so the line read at once was a play short
                raw = tuple(str(st.get(k)) for k in ("sc", "down", "toGoal", "poss"))
                fresh = raws.get(gid) != raw
                if fresh:
                    raws[gid], again[gid] = raw, time.time() + 20
                st = settle(gid, st)
                late = again.get(gid) and time.time() >= again[gid]
                if late:
                    again[gid] = 0
                if fresh or late or not boxes.get(gid):
                    bx = box_of(gid, lg)
                    if bx:
                        boxes[gid] = bx
                if boxes.get(gid):
                    st = dict(st, box=boxes[gid]["players"], wp=boxes[gid]["wp"], lp=boxes[gid].get("lp") or {})
                # his prop legs' live prices; {} is DraftKings listing none of them
                try:
                    px = live_prices(board, str(e.get("id")), gid, open_legs(board))
                except Exception as ex:
                    px = None
                    print("prices failed:", ex)
                if px is not None:
                    st = dict(st, px=px)
                # (thirty seconds, as said above: at sixty, plus the ten-second
                # batching below, a quiet game's reading on an open page was
                # often more than a minute old -- Oct 18, 2026)
                if sent.get(gid) != st or time.time() - said_at.get(gid, 0) > 30:
                    moved[gid] = st
        # a finished game leaves DraftKings' list instead of saying final: gone
        # for two reads out of the 4th or overtime, it is over, with the score
        # it left on (Jose, Oct 17, 2026: "why do I still see time on the clock")
        for gid, st in list(sent.items()):
            if gid in seen or st.get("final"):
                gone.pop(gid, None)
                continue
            gone[gid] = gone.get(gid, 0) + 1
            if gone[gid] >= 2 and re.search(r"4th|OT", st.get("clock") or ""):
                moved[gid] = dict(st, final=True, clock="Final", rz=False, down="", running=False)
        # every minute, DraftKings' start for every game and bout: a game that
        # kicks off late keeps its prices until it is really on (dk_kicks.py)
        new_kicks = {}
        if time.time() - kicked_at > 60:
            kicked_at = time.time()
            try:
                now_k = dk_kicks.football(board)
                now_k.update(dk_kicks.bouts(board))
                new_kicks = {k: v for k, v in now_k.items() if kicks.get(k) != v}
                kicks.update(new_kicks)
            except Exception as ex:
                print("kicks failed:", ex)
        if ONCE:
            print(json.dumps(moved, indent=1))
            return
        # one post every ten seconds at most, carrying everything that moved:
        # each post is a request against the free 100,000 a day (Oct 18, 2026)
        # what waits is read again on the next look, never kept: a held reading
        # DraftKings had already put right went out after it (Dec 27, 2026)
        # a man on a ticket whose count moved goes at once; the rest of NBA.com's
        # counts ride on the next post
        hoop, fast = hoops.pending()
        if moved and not new_kicks and not fast and time.time() - posted_at < 10:
            moved = {}
        if moved or new_kicks or fast:
            posted_at = time.time()
            try:
                body = {"at": int(time.time() * 1000), "games": moved, "kicks": new_kicks}
                if hoop:
                    body.update(hoop=hoop, fast=fast)
                r = rq.post(SITE, json={"dklive": body},
                            headers={"x-ask-secret": secret}, impersonate="chrome", timeout=10)
                sent.update(moved)
                said_at.update({g: time.time() for g in moved})
                if r.status_code == 200:
                    hoops.said(hoop)
                    hoops.wants(r.json().get("want"))
            except Exception as ex:
                print("post failed:", ex)
        if on or due_soon(board) or nba_due(nba):
            quiet_since = None
        else:
            quiet_since = quiet_since or time.time()
            if time.time() - quiet_since > QUIET:
                print("nothing on: done")
                return
        hoops.wake.wait(EVERY)
        hoops.wake.clear()


if __name__ == "__main__":
    main()
