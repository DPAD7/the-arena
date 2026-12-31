"""Each man's count in a live NBA game, off NBA.com's own play-by-play (Dec 31, 2026).

   The alert for a made three waited on ESPN's summary, 29 to 46 seconds after
   the shot; NBA.com's play-by-play names the shooter in 5 to 15. dk_live.py
   runs this beside its DraftKings loop, on a thread of its own, so a slow
   answer never holds DraftKings' reading up.

   Nothing is asked on a timer. DraftKings' score moving in a game the clock
   wants (one with a man on an open ticket, named in the clock's answer to
   each post) starts a look, every three seconds until NBA.com's score reads
   the same, for 45 seconds at most, and once more twenty seconds on for an
   assist or a call put right. Three bad answers in a row and NBA.com is left
   alone for five minutes: the clock then runs on ESPN alone, as before.

   The counts are the play-by-play's, added up. Over the 494 games kept in
   data/nba_com they agree with NBA.com's own box on every man's points and
   threes, and on all but 5 rebounds and 2 assists.

   A man goes out under his ESPN id (data/nba_match/ids.json, recorded facts),
   and one not in it under his whole name, never his surname.
"""
import collections
import datetime as dt
import json
import os
import re
import threading
import time

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CDN = "https://cdn.nba.com/static/json/"
AB = {"WAS": "WSH", "GSW": "GS", "NYK": "NY", "NOP": "NO", "SAS": "SA", "UTA": "UTAH"}   # as in nba_sql.py, which needs pandas
STEP, GIVE_UP, LATE, REST = 3, 45, 20, 300


def get(path):
    r = rq.get(CDN + path, headers={"Referer": "https://www.nba.com/"}, impersonate="chrome", timeout=6)
    if r.status_code != 200:
        raise IOError("NBA.com answered %d" % r.status_code)
    return r.json()


def tally(actions):
    """{NBA.com id: [points, rebounds, assists, steals, blocks, threes made, threes tried]}"""
    men = collections.defaultdict(lambda: [0] * 7)
    for a in actions:
        p, t, made = a.get("personId") or 0, a.get("actionType"), a.get("shotResult") == "Made"
        if not p:
            continue
        if t in ("2pt", "3pt", "freethrow"):
            if made:
                men[p][0] += {"2pt": 2, "3pt": 3, "freethrow": 1}[t]
            if t == "3pt":
                men[p][6] += 1
                men[p][5] += made
            if made and t != "freethrow" and a.get("assistPersonId"):
                men[a["assistPersonId"]][2] += 1
        elif t in ("rebound", "steal", "block"):
            men[p][{"rebound": 1, "steal": 3, "block": 4}[t]] += 1
    return dict(men)


def reading(actions):
    """The game as this file has it: the men, the score away first, the moment and the file's own age."""
    if not actions:
        return None
    z = actions[-1]
    m = re.match(r"PT(\d+)M([\d.]+)S", z.get("clock") or "")
    try:
        sc = [int(z.get("scoreAway") or 0), int(z.get("scoreHome") or 0)]
    except ValueError:
        return None
    return {"men": tally(actions), "sc": sc, "per": int(z.get("period") or 1),
            "clk": int(m.group(1)) * 60 + int(float(m.group(2))) if m else 0,
            "edited": max(a.get("edited") or "" for a in actions)}


class Live:
    def __init__(self, cards, ids=None, get=get, now=time.time):
        self.cards = cards            # {ESPN game: (away, home, tip)}
        self.get, self.now = get, now
        if ids is None:
            try:
                ids = json.load(open(os.path.join(D, "data", "nba_match", "ids.json")))
            except (OSError, ValueError):
                ids = {}
        n = collections.Counter(int(v) for v in ids.values())
        self.espn = {int(v): str(k) for k, v in ids.items() if n[int(v)] == 1}
        self.want, self.sc, self.due = {}, {}, {}      # {game: his men}, DraftKings' score, the looks owed
        self.nba, self.asked, self.roster = {}, 0, {}  # {ESPN game: NBA.com's}, when the lists were asked, {game: {id: name}}
        self.edited, self.out, self.told = {}, {}, {}
        self.bad, self.rest = 0, 0
        self.lock, self.wake = threading.Lock(), threading.Event()

    # ---- the DraftKings loop's side ----
    def score(self, gid, sc):
        with self.lock:
            moved = gid in self.sc and self.sc[gid] != sc
            self.sc[gid] = sc
            if moved and gid in self.want:
                self.due[gid] = {"since": self.now(), "next": self.now()}

    def wants(self, want):
        """{game: [ESPN ids]} off the clock's answer; "*" is a leg with no id. A game or a man new to it is read once."""
        if not isinstance(want, dict):
            return
        with self.lock:
            for gid, men in want.items():
                if set(men) - self.want.get(gid, set()) and gid not in self.due:
                    self.due[gid] = {"since": self.now(), "next": self.now()}
            self.want = {g: set(m) for g, m in want.items()}
            self.due = {g: x for g, x in self.due.items() if g in self.want}

    def pending(self):
        """What the clock has not been told, and whether a man on a ticket is in it."""
        with self.lock:
            new = {g: x for g, x in self.out.items() if self.told.get(g) != x}
            fast = False
            for g, x in new.items():
                was, men = (self.told.get(g) or {}).get("men") or {}, self.want.get(g) or set()
                for k in set(was) | set(x["men"]):
                    if (k in men or "*" in men) and (was.get(k) or [0] * 6)[:6] != (x["men"].get(k) or [0] * 6)[:6]:
                        fast = True
            return new, fast

    def said(self, sent):
        with self.lock:
            self.told.update(sent)

    # ---- the thread's side ----
    def find(self, gid):
        """NBA.com's id for a card: the two clubs and the tip, off today's list, else the season's."""
        if gid in self.nba:
            return self.nba[gid]
        if self.now() - self.asked < REST:
            return None
        self.asked = self.now()
        rows = (self.get("liveData/scoreboard/todaysScoreboard_00.json").get("scoreboard") or {}).get("games") or []
        self.tie(rows, "gameTimeUTC")
        if gid not in self.nba:
            days = (self.get("staticData/scheduleLeagueV2.json").get("leagueSchedule") or {}).get("gameDates") or []
            self.tie([g for x in days for g in x.get("games") or []], "gameDateTimeUTC")
        return self.nba.get(gid)

    def tie(self, rows, when):
        code = lambda t: AB.get((t or {}).get("teamTricode"), (t or {}).get("teamTricode"))
        at = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        for r in rows:
            for gid, (away, home, tip) in self.cards.items():
                try:
                    if (code(r.get("awayTeam")), code(r.get("homeTeam"))) == (away, home) and abs((at(r[when]) - at(tip)).total_seconds()) < 6 * 3600:
                        self.nba[gid] = str(r["gameId"])
                except (KeyError, ValueError, TypeError):
                    continue

    def names(self, gid, nid):
        if gid not in self.roster:
            self.roster[gid] = {}
            g = self.get("liveData/boxscore/boxscore_%s.json" % nid).get("game") or {}
            for t in ("awayTeam", "homeTeam"):
                for p in (g.get(t) or {}).get("players") or []:
                    self.roster[gid][p.get("personId")] = ("%s %s" % (p.get("firstName") or "", p.get("familyName") or "")).strip()
        return self.roster[gid]

    def look(self, gid):
        """One read of one game. True once NBA.com has the score DraftKings has."""
        nid = self.find(gid)
        if not nid:
            return False
        r = reading((self.get("liveData/playbyplay/playbyplay_%s.json" % nid).get("game") or {}).get("actions"))
        # an older copy than the one in hand says nothing: its counts would read as a basket taken away
        if not r or r["edited"] < self.edited.get(gid, ""):
            return False
        self.edited[gid] = r["edited"]
        men, by_name = {}, {}
        for p, c in r["men"].items():
            if p in self.espn:
                men[self.espn[p]] = c
            else:
                try:
                    name = self.names(gid, nid).get(p)
                except Exception:
                    name = None
                if name:
                    by_name[name] = c
        with self.lock:
            self.out[gid] = {"at": int(self.now() * 1000), "per": r["per"], "clk": r["clk"], "men": men, "names": by_name}
            return r["sc"] == self.sc.get(gid)

    def turn(self):
        """Every look that is due now."""
        with self.lock:
            now = self.now()
            due = [g for g, x in self.due.items() if x["next"] <= now] if now >= self.rest else []
        for gid in due:
            try:
                same = self.look(gid)
                self.bad = 0
            except Exception as ex:
                same = False
                self.bad += 1
                if self.bad >= 3:
                    self.bad, self.rest = 0, self.now() + REST
                    print("NBA.com is not answering (%s): ESPN alone for five minutes" % str(ex)[:80])
            with self.lock:
                x, now = self.due.get(gid), self.now()
                if not x:
                    continue
                if x.get("late") or (not same and now - x["since"] > GIVE_UP):
                    del self.due[gid]
                elif same:
                    self.due[gid] = {"since": x["since"], "next": now + LATE, "late": True}
                else:
                    x["next"] = now + STEP
        if self.pending()[1]:
            self.wake.set()

    def run(self):
        while True:
            try:
                self.turn()
            except Exception as ex:
                print("nba_live:", type(ex).__name__)
            time.sleep(1)

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        return self
