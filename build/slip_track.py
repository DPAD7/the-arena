"""A slip read off his screenshot, tied to the board and put in the wallet.

   site/functions/slip.js has Claude read the screenshot he double tapped and
   starts .github/workflows/slip.yml with the reading's key. This ties every
   leg to its game and to DraftKings' own selection id -- the shape the
   wallet's legs always have (bets-go-in-the-way-the-wallet-builds-them) --
   and posts the bet to /bets (Jose, Oct 17, 2026).

     a moneyline    the board's game by the club, DraftKings' id off the card
     a fight        the bout by the man's surname and the night
     a player prop  DraftKings' own event, the selection by the man and the
                    market, his ESPN id for the face
     anything else  kept with its game and its words, so it still shows

   A name is never matched across sources as a string where an id exists: a
   club is turned into the board's abbreviation through the recorded school
   names, a man is found inside the one game his leg came off.

       python3 build/slip_track.py --key 639278387459988247
       python3 build/slip_track.py --file reading.json --dry
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
import mirror
import voids
from read_dk import ask

SITE = "https://the-arenasports.pages.dev"
BETS = SITE + "/bets?k=arena-001bff8ddf784985"
ET = ZoneInfo("America/New_York")
DRY = "--dry" in sys.argv
LEAGUE = {"nfl": 88808, "ncaaf": 87637}
CATS = (1000, 1001, 1003, 1185, 1342)

NFL = {
    "arizona": "ARI", "cardinals": "ARI", "atlanta": "ATL", "falcons": "ATL", "baltimore": "BAL", "ravens": "BAL",
    "buffalo": "BUF", "bills": "BUF", "carolina": "CAR", "panthers": "CAR", "chicago": "CHI", "bears": "CHI",
    "cincinnati": "CIN", "bengals": "CIN", "cleveland": "CLE", "browns": "CLE", "dallas": "DAL", "cowboys": "DAL",
    "denver": "DEN", "broncos": "DEN", "detroit": "DET", "lions": "DET", "green bay": "GB", "packers": "GB",
    "houston": "HOU", "texans": "HOU", "indianapolis": "IND", "colts": "IND", "jacksonville": "JAX", "jaguars": "JAX",
    "kansas city": "KC", "chiefs": "KC", "la chargers": "LAC", "los angeles chargers": "LAC", "chargers": "LAC",
    "la rams": "LAR", "los angeles rams": "LAR", "rams": "LAR", "las vegas": "LV", "raiders": "LV",
    "miami": "MIA", "dolphins": "MIA", "minnesota": "MIN", "vikings": "MIN", "new england": "NE", "patriots": "NE",
    "new orleans": "NO", "saints": "NO", "ny giants": "NYG", "new york giants": "NYG", "giants": "NYG",
    "ny jets": "NYJ", "new york jets": "NYJ", "jets": "NYJ", "philadelphia": "PHI", "eagles": "PHI",
    "pittsburgh": "PIT", "steelers": "PIT", "seattle": "SEA", "seahawks": "SEA", "san francisco": "SF",
    "49ers": "SF", "tampa bay": "TB", "buccaneers": "TB", "tennessee": "TEN", "titans": "TEN",
    "washington": "WSH", "commanders": "WSH",
}


def fold(s):
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", str(s or "").lower())
    return re.sub(r"[^a-z0-9 ]", "", s).strip()


def last(s):
    w = fold(s).split()
    return w[-1] if w else ""


def when(iso):
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ET)
    return t.strftime("%-I:%M %p")


def minus(o):
    return str(o or "").replace("-", "−")


def order(cands, bet, settled, wide=False):
    """The games a leg could be on, likeliest first. cands: (kickoff, game).
       A leg the slip shows settled, on a slip that gives no date, is on the
       club's last game played; any other is on the game nearest the time the
       bet was placed."""
    placed, now = bet["_placed"], bet.get("_now") or bet["_placed"]
    if settled and not bet.get("_explicit"):
        past = [c for c in cands if c[0] < now and (now - c[0]).total_seconds() < (36 * 3600 if wide else 14 * 86400)]
        return [c[1] for c in sorted(past, key=lambda c: c[0], reverse=True)]
    win = [c for c in cands if -8 * 3600 < (c[0] - placed).total_seconds() < (30 * 3600 if wide else 9 * 86400)]
    return [c[1] for c in sorted(win, key=lambda c: abs((c[0] - placed).total_seconds()))]


class Board:
    def __init__(self):
        a = mirror.arrays()
        self.rows = [(g, "nfl") for g in a["SCHED"]] + [(g, "ncaaf") for g in a["CFB"]]
        self.fights = a["FIGHTS"]
        self.prices = json.load(open(D + "/site/prices.json"))
        self.cfb_names = {fold(k): v for k, v in json.load(open(D + "/data/cfb_names.json")).items()}
        self.cfb_school = json.load(open(D + "/data/cfb_schools.json"))
        self.people = {fold(k): v for k, v in json.load(open(D + "/data/cfb_people.json")).items()}
        self.dkp = json.load(open(D + "/data/dk_people.json"))
        try:
            self.cfb_teams = json.load(open(D + "/data/cfb_teams.json"))
        except (OSError, ValueError):
            self.cfb_teams = {}
        self.nba = Nba()
        self.abbrs = {g[3] for g, _ in self.rows} | {g[4] for g, _ in self.rows}
        self._events = {}

    def clubs(self, text):
        """Every board abbreviation the written club could be."""
        t = fold(text)
        out = set()
        up = str(text or "").strip().upper()
        if up in self.abbrs:
            out.add(up)
        if t in self.cfb_names:
            out.add(self.cfb_names[t])
        for k, v in NFL.items():
            if t == k or t.endswith(" " + k) or t.startswith(k + " "):
                out.add(v)
        return out

    def game(self, clubs, bet, other="", settled=False):
        """The one board game with that club: see order()."""
        both = self.clubs(other) if other else set()
        cands = []
        for g, lg in self.rows:
            if not clubs & {g[3], g[4]}:
                continue
            if both and not both & {g[3], g[4]}:
                continue
            cands.append((dt.datetime.fromisoformat(g[2].replace("Z", "+00:00")), (g, lg)))
        best = order(cands, bet, settled)
        return best[0] if best else (None, None)

    def event(self, lg, g):
        """DraftKings' own event for a board game, by both clubs' names."""
        names = {fold(self.cfb_school.get(g[3], g[3])), fold(self.cfb_school.get(g[4], g[4]))}
        if lg not in self._events:
            d = ask(None, None, "/sportscontent/dkusmd/v1/leagues/%d" % LEAGUE[lg]) or {}
            self._events[lg] = d.get("events") or []
        for e in self._events[lg]:
            ps = {fold(p.get("name")) for p in (e.get("participants") or [])}
            if lg == "ncaaf" and names <= ps:
                return str(e.get("id"))
            if lg == "nfl" and {g[3], g[4]} <= {a for p in ps for a in self.clubs(p)}:
                return str(e.get("id"))
        return None


def prop_sel(board, lg, g, leg):
    """DraftKings' selection for a man's prop, read off his own event."""
    eid = board.event(lg, g)
    if not eid:
        return None, None
    who, mk, line = last(leg.get("who")), fold(leg.get("market")), str(leg.get("line") or "").strip()
    ou = re.match(r"(over|under)\s*([\d.]+)", line, re.I)
    for c in CATS:
        d = ask(None, None, "/sportscontent/dkusmd/v1/events/%s/categories/%s" % (eid, c)) or {}
        mks = {m["id"]: m.get("name") or "" for m in d.get("markets") or []}
        for s in d.get("selections") or []:
            name = fold(mks.get(s.get("marketId"), ""))
            if who not in name.split() or (mk and mk not in name):
                continue
            lab = str(s.get("label") or "").strip()
            if ou:
                if not lab.lower().startswith(ou.group(1).lower()) or float(s.get("points") or -1) != float(ou.group(2)):
                    continue
            elif lab.replace(" ", "") != line.replace(" ", ""):
                continue
            pid = ""
            for p in s.get("participants") or []:
                if (p.get("type") or "") == "Player":
                    pid = (board.dkp.get(str(p.get("id"))) or {}).get("espn", "")
            return s.get("id"), pid
    return None, None


NBA_STATS = (("pra", "PRA", "Points + Rebounds + Assists", r"p(oin)?ts?\s*\+\s*reb\w*\s*\+\s*ast|points.*rebounds.*assists|\bpra\b"),
             ("pr", "PR", "Points + Rebounds", r"points.*rebounds|pts\s*\+\s*reb|\bp\+r\b"),
             ("pa", "PA", "Points + Assists", r"points.*assists|pts\s*\+\s*ast|\bp\+a\b"),
             ("td", "", "Triple-Double", r"triple.?double"),
             ("dd", "", "Double-Double", r"double.?double"),
             ("tpm", "3PM", "Three Pointers Made", r"three|3.?pointers?|3pm|3.?pt"),
             ("pts", "PTS", "Points", r"\bpoints?\b|\bpts\b"),
             ("reb", "REB", "Rebounds", r"rebound|\breb\b"),
             ("ast", "AST", "Assists", r"assist|\bast\b"))
FOOT_WORDS = r"touchdown|\btds?\b|passing|rushing|receiving|yards|interception|field goal|tackle|completions|receptions"
LOGO = {"nfl": "https://a.espncdn.com/i/teamlogos/nfl/500/%s.png", "nba": "https://a.espncdn.com/i/teamlogos/nba/500/%s.png"}
HEAD = "https://a.espncdn.com/i/headshots/%s/players/full/%s.png"


def nba_stat(mk):
    if re.search(FOOT_WORDS, mk, re.I):
        return None
    for k, short, title, rx in NBA_STATS:
        if re.search(rx, mk, re.I):
            return k, short, title
    return None


def count_of(line):
    """"2+" is 2; "Over 1.5" is the same bet, 2 or more. Anything else has no count."""
    line = str(line or "").strip()
    m = re.fullmatch(r"(\d+)\s*\+", line)
    if m:
        return int(m.group(1))
    m = re.fullmatch(r"(?:over|o)\s*(\d+)\.5", line, re.I)
    return int(m.group(1)) + 1 if m else 0


class Nba:
    """The NBA as the board holds it: the season's games (site/nba.json), the
       clubs' recorded names (data/nba_teams.json, ESPN's), and the men and
       DraftKings ids on the cards and the bench (site/nba_cards.json,
       data/nba_bench.json). A man off the cards is found in his own game's
       box score, ESPN's, and nowhere else."""

    def __init__(self):
        def load(path, d):
            try:
                return json.load(open(D + path))
            except (OSError, ValueError):
                return d
        self.teams = load("/data/nba_teams.json", {})
        self.people = load("/data/nba_people.json", {})
        sched = load("/site/nba.json", {})
        self.logos = sched.get("teams") or {}
        self.rows = []
        for day in (sched.get("days") or {}).values():
            for r in day:
                try:
                    self.rows.append((str(r[0]), dt.datetime.fromisoformat(r[1].replace("Z", "+00:00")), r[5][0], r[6][0], r[1]))
                except (IndexError, ValueError, TypeError):
                    pass
        self.cards = (load("/site/nba_cards.json", {}).get("games")) or {}
        self.bench = (load("/data/nba_bench.json", {}).get("games")) or {}
        self._box = {}

    def club(self, text, sure=False):
        """Every club the written name could be. A bare place or a bare tag
           counts only when the slip itself says the leg is the NBA's."""
        t, out = fold(text), set()
        for ab, v in self.teams.items():
            names = {fold(v["full"]), fold(v["name"]), fold(ab + " " + v["name"]), fold(v["place"] + " " + v["name"])}
            # the tags the books write for the club ("GSW", "NYK"), as recorded
            for alt in v.get("also") or []:
                names.add(fold(alt + " " + v["name"]))
                if sure:
                    names.add(fold(alt))
            if sure:
                names |= {fold(v["place"]), fold(ab)}
            if t in names:
                out.add(ab)
        return out

    def games(self, bet, clubs=None, other=None, settled=False):
        cands = []
        for gid, k, a, h, iso in self.rows:
            if clubs is not None and not clubs & {a, h}:
                continue
            if other and not other & {a, h}:
                continue
            cands.append((k, (gid, a, h, iso)))
        return order(cands, bet, settled, wide=clubs is None)

    def men(self, gid, deep=False):
        """id -> name for one game: the cards and the bench, else ESPN's box
           score; deep adds the box score to the cards (a man the cards dropped
           once he was ruled out is still on his club's sheet)."""
        if (gid, deep) in self._box:
            return self._box[(gid, deep)]
        if gid in self._box and not deep:
            return self._box[gid]
        m = {}
        for src in (self.cards.get(gid) or {}).get("players") or {}, self.bench.get(gid) or {}:
            for side in ("away", "home"):
                for p in src.get(side) or []:
                    m[str(p.get("id"))] = p
        if not m or deep:
            try:
                d = rq.get("https://site.web.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event=" + gid,
                           impersonate="chrome", timeout=20).json()
                for t in (d.get("boxscore") or {}).get("players") or []:
                    for st in t.get("statistics") or []:
                        for a in st.get("athletes") or []:
                            x = a.get("athlete") or {}
                            if x.get("id") and str(x["id"]) not in m:
                                m[str(x["id"])] = {"id": str(x["id"]), "name": x.get("displayName") or "", "last": ""}
            except Exception:
                pass
        if deep:
            # and the two clubs' own rosters, ESPN's: a man out tonight is on neither the cards nor the box score
            for ab in next(((r[2], r[3]) for r in self.rows if r[0] == gid), ()):
                try:
                    d = rq.get("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/%s/roster" % self.teams[ab]["id"],
                               impersonate="chrome", timeout=20).json()
                    for x in d.get("athletes") or []:
                        if x.get("id") and str(x["id"]) not in m:
                            m[str(x["id"])] = {"id": str(x["id"]), "name": x.get("displayName") or "", "last": ""}
                except Exception:
                    pass
        self._box[(gid, deep) if deep else gid] = m
        return m

    def sel(self, gid, pid, k, n):
        for src in (self.cards.get(gid) or {}).get("players") or {}, self.bench.get(gid) or {}:
            for side in ("away", "home"):
                for p in src.get(side) or []:
                    if str(p.get("id")) != pid:
                        continue
                    v = (p.get("dk") or {}).get(k)
                    if isinstance(v, list):
                        return v[1] if len(v) > 1 else ""
                    v = (v or {}).get(str(n))
                    if v and len(v) > 1:
                        return v[1]
        return ""


def nba_tie(board, bet, leg, out):
    """An NBA leg, tied to its game; None when it is not the NBA's or is no
       one game's and no one man's."""
    # "over": the slip shows the game finished, though not how the leg came out
    nba, done = board.nba, leg.get("status") in ("won", "lost") or bool(leg.get("over"))
    who, mk, hint = str(leg.get("who") or ""), str(leg.get("market") or ""), fold(leg.get("league"))
    if hint and hint != "nba":
        return None
    sides = [x for x in re.split(r"\s+(?:vs\.?|v|@|at)\s+", str(leg.get("game") or ""), flags=re.I) if x.strip()]
    side_clubs = [nba.club(x, True) for x in sides]
    if re.fullmatch(r"\s*money\s*line\s*", mk, re.I):
        clubs = nba.club(who, hint == "nba")
        if len(clubs) != 1:
            return None
        ab = next(iter(clubs))
        other = set().union(*[c for c in side_clubs if c and ab not in c]) if side_clubs else set()
        gs = nba.games(bet, clubs, other, done) or nba.games(bet, clubs, None, done)
        if not gs:
            return None
        gid, a, h, iso = gs[0]
        s = 0 if ab == a else 1
        card = (nba.cards.get(gid) or {}).get("ml") or {}
        sel = (card.get("away" if s == 0 else "home") or ["", ""])[1] if card else ""
        full = nba.teams[ab]["full"]
        out.update(_kick=iso, g=gid, evn=a + " @ " + h, market=full + " Money Line", pick=ab + " ML", _show=(full, "ML", LOGO["nba"] % ab.lower()))
        if sel:
            out.update(sel=sel, label=ab + " ML")
        else:
            out.update(sel="nba:%s:%s" % (gid, ab), label=ab + " ‖ ML", lgx="nba", away=a, home=h, side=s, kick=iso,
                       img=LOGO["nba"] % ab.lower())
        return out
    if re.fullmatch(r"\s*half\s*-?time\s*/\s*full\s*-?time\s*", mk, re.I):
        # "San Antonio Spurs / San Antonio Spurs": who leads at the half, who wins
        two = [nba.club(x, hint == "nba") for x in who.split("/")]
        if len(two) != 2 or any(len(x) != 1 for x in two):
            return None
        hb, ab = (next(iter(x)) for x in two)
        other = set().union(*[c for c in side_clubs if c and ab not in c]) if side_clubs else set()
        gs = nba.games(bet, two[1], other, done) or nba.games(bet, two[1], None, done)
        if not gs or hb not in gs[0][1:3]:
            return None
        gid, a, h, iso = gs[0]
        nick = lambda x: x + " " + nba.teams[x]["full"].split()[-1]
        out.update(_kick=iso, g=gid, evn=a + " @ " + h, market="Half Time / Full Time", pick=nick(hb) + "/" + nick(ab),
                   label="%s/%s HT/FT" % (hb, ab), sel="nba:%s:htft:%s-%s" % (gid, hb, ab), _show=(nba.teams[ab]["full"], "HT/FT", LOGO["nba"] % ab.lower()))
        return out
    if re.search(r"\b(?:to )?win both halves\b", mk, re.I):
        one = nba.club(who, hint == "nba")
        if len(one) != 1:
            return None
        ab = next(iter(one))
        other = set().union(*[c for c in side_clubs if c and ab not in c]) if side_clubs else set()
        gs = nba.games(bet, one, other, done) or nba.games(bet, one, None, done)
        if not gs:
            return None
        gid, a, h, iso = gs[0]
        out.update(_kick=iso, g=gid, evn=a + " @ " + h, market="Win Both Halves", pick=ab, label=ab + " BOTH HALVES",
                   sel="nba:%s:halves:%s" % (gid, ab), _show=(nba.teams[ab]["full"], "Both Halves", LOGO["nba"] % ab.lower()))
        return out
    st = nba_stat(mk)
    if not st:
        return None
    k, short, title = st
    n = 3 if k == "td" else 2 if k == "dd" else count_of(leg.get("line"))
    clubs = set().union(*side_clubs) if side_clubs else set()
    # with no game on the slip, only the bet's own night is looked through
    two = [c for c in side_clubs if c]
    if len(two) == 2:
        # the slip names both clubs: only a game between the two
        gs = nba.games(bet, two[0], two[1], done)
    else:
        gs = nba.games(bet, clubs, None, done) if clubs else nba.games(bet, None, None, done)
    hits = []
    for gid, a, h, iso in gs:
        men = nba.men(gid)
        fit = [p for p in men.values() if fold(p.get("name")) == fold(who)]
        if not fit:
            # a spelling the book writes its own way, as recorded (data/nba_people.json)
            ids = {nba.people.get("%s|%s" % (who.strip(), ab)) for ab in (a, h)} - {None}
            fit = [men[i] for i in ids if i in men]
        if not fit:
            men = nba.men(gid, deep=True)
            fit = [p for p in men.values() if fold(p.get("name")) == fold(who)]
        if len(fit) == 1:
            hits.append((gid, a, h, fit[0]))
        if hits and clubs:
            break
    # his club's next game; a second game he is also in is a later night's
    if not hits or (not clubs and len({x[3]["id"] for x in hits}) > 1):
        return None
    gid, a, h, p = hits[0]
    out["_kick"] = next(r[4] for r in nba.rows if r[0] == gid)
    pid = str(p["id"])
    last_nm = p.get("last") or " ".join(str(p.get("name") or who).split()[1:]) or who
    out.update(g=gid, evn=a + " @ " + h, market=(p.get("name") or who) + " " + title, pid=pid)
    words = {"tpm": "threes", "pts": "points", "reb": "rebounds", "ast": "assists"}.get(k, title.lower())
    if not n:
        # a line the tracker has no count for (an under, a whole number): its game and its man, its own words
        line = str(leg.get("line") or "").strip()
        out.update(sel="nba:%s:%s:%s" % (gid, pid, hashlib.md5((line + mk).encode()).hexdigest()[:8]),
                   pick=line or who, label=(last_nm + " " + line + " " + (short or title)).strip(),
                   _show=(p.get("name") or who, (line + " " + words).strip(), HEAD % ("nba", pid)))
        return out
    lab = last_nm + (" %d+ %s" % (n, short) if short else " " + title.upper())
    out.update(sel=nba.sel(gid, pid, k, n) or "nba:%s:%s:%s%d" % (gid, pid, k, n), pick="%d+" % n if short else title, label=lab,
               _show=(p.get("name") or who, ("%d+ %s" % (n, words)) if short else title, HEAD % ("nba", pid)))
    return out


NFL_KINDS = (("rush", "RUSH YDS", "Rushing Yards", r"(alt\s+)?rush(ing)?\s+y(ar)?ds"),
             ("recy", "REC YDS", "Receiving Yards", r"(alt\s+)?rec(eiving)?\s+y(ar)?ds"),
             ("rec", "REC", "Receptions", r"(alt\s+)?(total\s+)?receptions(\s+made)?"),
             ("atd", "ATD", "Anytime Touchdown Scorer", r"(anytime\s+)?(touchdown|td)\s+scorer|anytime\s+(touchdown|td)"),
             ("pass", "PASS YDS", "Passing Yards", r"(alt\s+)?pass(ing)?\s+y(ar)?ds"))


def nfl_men(g):
    """The men of one NFL game as the board's own card file holds them
       (site/nfl_cards.json), and every other man of the two clubs off
       site/favindex.json: {id: name}, and the card."""
    def load(path, d):
        try:
            return json.load(open(D + path))
        except (OSError, ValueError):
            return d
    card = (load("/site/nfl_cards.json", {}).get("games") or {}).get(str(g[1])) or {}
    men = {k: p["n"] for k, p in (card.get("men") or {}).items() if k.isdigit()}
    fav = load("/site/favindex.json", {})
    ids = {c[4]: str(c[1]) for c in fav.get("clubs") or [] if c[0] == "nfl"}      # ESPN's club number by its letters
    for ab in (g[3], g[4]):
        for m in ((fav.get("men") or {}).get("nfl") or {}).get(ids.get(ab)) or []:
            men.setdefault(str(m[0]), m[1])
    return men, card


def nfl_tie(g, who, mk, line, bet, clubs=lambda t: set()):
    """A back's, a receiver's or a tight end's leg, and two men head to head,
       written the way the card's own prices write them (nfMeta in
       src/33-app-4.js): the market and pick the clock settles by, his ESPN
       id, and DraftKings' id for the price where the board holds it. None
       when the market is no such thing or the man is not exactly one man of
       the game."""
    men, card = nfl_men(g)

    def man(name):
        fit = [k for k, n in men.items() if fold(n) == fold(name)]
        if not fit:      # "B. Thomas", or a shorter first name: one man only
            w = fold(name).split()
            fit = [k for k, n in men.items() if len(w) > 1 and fold(n).split()[1:] == w[1:] and fold(n)[:1] == w[0][:1]]
        return fit[0] if len(fit) == 1 else None

    def kind(text):
        return next((k for k in NFL_KINDS if re.fullmatch(k[3], text.strip(), re.I)), None)

    dk = lambda k: "dk-" + hashlib.md5((bet["id"] + str(g[1]) + k).encode()).hexdigest()[:12]
    head = lambda pid: HEAD % ("nfl", pid)
    vs = re.fullmatch(r"(?:(.+?)\s+vs?\.?\s+(.+?)\s*[-\u2013:]\s*)?(?:(?:player\s+)?(?:h2h|head.to.head|match.?up)\s*[-\u2013:]?\s*)?(.+?)(?:\s+(moneyline|money line|ml|h2h|head.to.head))?", mk.strip(), re.I)
    if vs and (vs.group(1) or vs.group(4) or re.search(r"h2h|head.to.head|match.?up", mk, re.I)):
        k = kind(re.sub(r"^most\s+", "", vs.group(3), flags=re.I))
        if not k or k[0] == "atd" or re.search(r"spread|total", mk, re.I):
            return None
        row = None
        if vs.group(1):
            a, b = man(vs.group(1)), man(vs.group(2))
            me = man(who) or man(line)
            him = b if me == a else a if me == b else None
        else:
            me = man(who)
            row = next((h for h in card.get("h2h") or [] if h[0] == k[0] and me in h[1:3]), None)
            him = (row[2] if row[1] == me else row[1]) if row else None
        if not me or not him:
            return None
        row = row or next((h for h in card.get("h2h") or [] if h[0] == k[0] and {me, him} == set(h[1:3])), None)
        s = (card.get("men") or {}).get(me, {}).get("s")
        two = (men[me], men[him]) if s == 1 else (men[him], men[me])
        if s is None and vs.group(1):
            two = (men[a], men[b])
        sel = (row[3] if row[1] == me else row[4])[1] if row else ""
        return dict(sel=sel or dk(me + him + k[0]), pid=me, opp=him, market="%s v %s - %s Moneyline" % (two + (k[2],)), pick=men[me],
                    label="%s %s H2H" % (surname(men[me]), k[1]), _show=(men[me], "out-gains " + men[him] if k[0] != "rec" else "out-catches " + men[him], head(me)))
    k = kind(mk)
    # a club's defense and special teams to score
    dst = re.fullmatch(r"(.+?)\s*(?:\bD\s*/?\s*ST\b|\bdefen[sc]e\b.*)", who.strip(), re.I)
    if dst and k and k[0] == "atd":
        ab = clubs(dst.group(1)) & {g[3], g[4]}
        if len(ab) != 1:
            return None
        ab = ab.pop()
        p = (card.get("men") or {}).get("dst%d" % (0 if ab == g[3] else 1)) or {}
        return dict(sel=(p.get("atd") or ["", ""])[1] or dk(ab + "dst"), market=(p.get("n") or ab + " D/ST") + " " + k[2], pick="1+",
                    label=ab + " D/ST ATD", _show=(p.get("n") or who, "Anytime TD", LOGO["nfl"] % ab.lower()))
    m = re.fullmatch(r"(\d+)\s*\+", line)
    n = int(m.group(1)) if m else 1 if k and k[0] == "atd" else 0
    pid = man(who) if k and k[0] != "pass" and n else None
    if not pid or (k[0] == "atd" and pid in (str(g[6]), str(g[8]))):          # the card's passers keep their own way
        return None
    p = (card.get("men") or {}).get(pid) or {}
    slot = (p.get("atd") if n == 1 else None) if k[0] == "atd" else (p.get(k[0]) or {}).get(str(n))
    what = "ATD" if k[0] == "atd" and n == 1 else "%d+ %s" % (n, k[1])
    return dict(sel=(slot or ["", ""])[1] or dk("%s%s%d" % (pid, k[0], n)), pid=pid, market=men[pid] + " " + k[2], pick="%d+" % n,
                label=surname(men[pid]) + " " + what, _show=(men[pid], "Anytime TD" if what == "ATD" else "%d+ %s" % (n, k[2].lower()), head(pid)))


# a leg on the game itself, no man's: the market as the board writes it, and
# what the leg is called. The clock (gameLeg in clock/watch.js) and the page
# count it by the same written name
GAME_LEGS = ((r"(?:alt(?:ernat(?:iv)?e)?\s+)?total field goals(?: made)?", "Total Field Goals", "FG"),
             (r"(?:alt(?:ernat(?:iv)?e)?\s+)?total (?:touchdowns|tds)(?: scored)?", "Total Touchdowns", "TD"))


def game_leg(board, bet, leg):
    """An over or an under on the whole game's count, tied to the one game
       between the two clubs the slip names; None for any other leg. A game
       that is not found leaves it loose, never tied to one club's next game."""
    mk = re.sub(r"\s+\d+(?:\.\d+)?\s*$", "", str(leg.get("market") or "").strip())
    row = next((r for r in GAME_LEGS if re.fullmatch(r[0], mk, re.I)), None)
    m = next((x for x in (re.fullmatch(r"\s*(over|under|o|u)\s*(\d+(?:\.\d+)?)\s*", str(leg.get(k) or ""), re.I) for k in ("line", "who")) if x), None)
    if not row or not m:
        return None
    pick = ("Over " if m.group(1)[0] in "oO" else "Under ") + m.group(2)
    typ, grp = str(bet.get("type") or "").upper(), str(leg.get("group") or "").strip()
    out = {"market": row[1], "odds": minus(leg.get("odds")), "status": leg.get("status") or "open",
           "sgp": grp if typ.startswith("SGP+") or typ.startswith("SGPX") else "1" if typ.startswith("SGP") else "",
           "pick": pick, "label": pick.upper() + " " + row[2], "_show": (pick, row[1], "")}
    sides = [board.clubs(x) for x in re.split(r"\s+(?:vs\.?|v|@|at)\s+", str(leg.get("game") or ""), flags=re.I) if x.strip()]
    hint = {"cfb": "ncaaf"}.get(fold(leg.get("league")), fold(leg.get("league")))
    cands = []
    for g, lg in board.rows if len(sides) == 2 else []:
        if hint in ("nfl", "ncaaf") and hint != lg:
            continue
        if (g[3] in sides[0] and g[4] in sides[1]) or (g[4] in sides[0] and g[3] in sides[1]):
            cands.append((dt.datetime.fromisoformat(g[2].replace("Z", "+00:00")), (g, lg)))
    best = order(cands, bet, leg.get("status") in ("won", "lost") or bool(leg.get("over")))
    gid = str(best[0][0][1]) if best else ""
    out["sel"] = "dk-" + hashlib.md5((bet["id"] + gid + row[1] + pick).encode()).hexdigest()[:12]
    if best:
        g = best[0][0]
        out.update(_kick=g[2], g=gid, evn=g[3] + " @ " + g[4])
    else:
        out["_loose"] = True
    return out


def margin_leg(board, bet, leg):
    """A club to win by so many ("Notre Dame Fighting Irish by less than 13",
       Winning Margin): written "ND by 1-12" or "UGA by 13+", the way marginLeg
       in clock/watch.js and the page read it. None for any other leg."""
    if not re.fullmatch(r"(?:game\s+)?winning margin", str(leg.get("market") or "").strip(), re.I):
        return None
    said = " ".join(str(leg.get(k) or "") for k in ("who", "line")).strip()
    m = re.match(r"(.+?)\s+(?:to win\s+)?by\s+(?:(less than)\s+(\d+)|(\d+)\s*(?:or more|\+)|(\d+)\s*(?:-|\u2013|to)\s*(\d+))", said, re.I)
    sides = [board.clubs(x) for x in re.split(r"\s+(?:vs\.?|v|@|at)\s+", str(leg.get("game") or ""), flags=re.I) if x.strip()]
    if not m or len(sides) != 2:
        return None
    want = "1-%d" % (int(m.group(3)) - 1) if m.group(2) else m.group(4) + "+" if m.group(4) else "%s-%s" % (m.group(5), m.group(6))
    hint, mine = {"cfb": "ncaaf"}.get(fold(leg.get("league")), fold(leg.get("league"))), board.clubs(m.group(1))
    cands = [(dt.datetime.fromisoformat(g[2].replace("Z", "+00:00")), (g, lg)) for g, lg in board.rows
             if not (hint in ("nfl", "ncaaf") and hint != lg) and len(mine & {g[3], g[4]}) == 1
             and ((g[3] in sides[0] and g[4] in sides[1]) or (g[4] in sides[0] and g[3] in sides[1]))]
    best = order(cands, bet, leg.get("status") in ("won", "lost") or bool(leg.get("over")))
    if not best:
        return None
    g = best[0][0]
    ab = (mine & {g[3], g[4]}).pop()
    typ, grp = str(bet.get("type") or "").upper(), str(leg.get("group") or "").strip()
    return {"market": "Winning Margin", "odds": minus(leg.get("odds")), "status": leg.get("status") or "open",
            "sgp": grp if typ.startswith("SGP+") or typ.startswith("SGPX") else "1" if typ.startswith("SGP") else "",
            "pick": ab + " by " + want, "label": ab + " BY " + want, "_show": (ab + " by " + want, "Winning Margin", ""),
            "sel": "dk-" + hashlib.md5((bet["id"] + str(g[1]) + "margin" + ab + want).encode()).hexdigest()[:12],
            "_kick": g[2], "g": str(g[1]), "evn": g[3] + " @ " + g[4]}


def club_leg(board, bet, leg):
    """One club's leg that is neither its moneyline nor its margin: to win both
       halves ("Win Both Halves", pick "UGA") and its catches ("Team
       Receptions", pick "UGA 20+"), the way halvesLeg and gameLeg in
       clock/watch.js and the page read them. None for any other leg, and for
       a man's: the slip must write the club itself."""
    mk, who = str(leg.get("market") or "").strip(), str(leg.get("who") or "").strip()
    halves = re.search(r"\b(?:to )?win both halves\b", mk, re.I)
    rec = re.search(r"\breceptions$", mk, re.I) and not re.search(r"longest|half|quarter", mk, re.I)
    sides = [board.clubs(x) for x in re.split(r"\s+(?:vs\.?|v|@|at)\s+", str(leg.get("game") or ""), flags=re.I) if x.strip()]
    if not (halves or rec) or leg.get("team") or len(sides) != 2:
        return None
    full = {fold(v.get("name")) for v in json.load(open(D + "/data/clubs.json")).values()}
    if not (who.upper() in board.abbrs or fold(who) in board.cfb_names or fold(who) in NFL or fold(who) in full):
        return None
    line = re.fullmatch(r"(\d+)\s*\+|(over|under|o|u)\s*(\d+(?:\.\d+)?)", str(leg.get("line") or "").strip(), re.I)
    if rec and not line:
        return None
    hint, mine = {"cfb": "ncaaf"}.get(fold(leg.get("league")), fold(leg.get("league"))), board.clubs(who)
    cands = [(dt.datetime.fromisoformat(g[2].replace("Z", "+00:00")), (g, lg)) for g, lg in board.rows
             if not (hint in ("nfl", "ncaaf") and hint != lg) and len(mine & {g[3], g[4]}) == 1
             and ((g[3] in sides[0] and g[4] in sides[1]) or (g[4] in sides[0] and g[3] in sides[1]))]
    best = order(cands, bet, leg.get("status") in ("won", "lost") or bool(leg.get("over")))
    if not best:
        return None
    g = best[0][0]
    ab = (mine & {g[3], g[4]}).pop()
    n = "" if halves else line.group(1) + "+" if line.group(1) else ("Over " if line.group(2)[0] in "oO" else "Under ") + line.group(3)
    market = "Win Both Halves" if halves else "Team Receptions"
    typ, grp = str(bet.get("type") or "").upper(), str(leg.get("group") or "").strip()
    return {"market": market, "odds": minus(leg.get("odds")), "status": leg.get("status") or "open",
            "sgp": grp if typ.startswith("SGP+") or typ.startswith("SGPX") else "1" if typ.startswith("SGP") else "",
            "pick": (ab + " " + n).strip(), "label": ab + " BOTH HALVES" if halves else ab + " " + n.upper() + " REC",
            "_show": (who, "Both Halves" if halves else n + " receptions", ""),
            "sel": "dk-" + hashlib.md5((bet["id"] + str(g[1]) + market + ab + n).encode()).hexdigest()[:12],
            "_kick": g[2], "g": str(g[1]), "evn": g[3] + " @ " + g[4]}


def surname(name):
    """What the card writes under his face: the name less its first word and a suffix."""
    w = re.sub(r"\s+(jr|sr|ii|iii|iv|v)\.?$", "", name.strip(), flags=re.I).split()
    return " ".join(w[1:]) or name


def tie(board, bet, leg):
    placed = bet["_placed"]
    who, mk = str(leg.get("who") or ""), str(leg.get("market") or "")
    typ = str(bet.get("type") or "").upper()
    grp = str(leg.get("group") or "").strip()
    out = {"market": "", "odds": minus(leg.get("odds")), "status": leg.get("status") or "open",
           "sgp": grp if typ.startswith("SGP+") or typ.startswith("SGPX") else "1" if typ.startswith("SGP") else ""}
    hint = fold(leg.get("league"))
    gl = game_leg(board, bet, leg) or margin_leg(board, bet, leg) or club_leg(board, bet, leg)
    if gl:
        return gl
    n0 = nba_tie(board, bet, leg, dict(out))
    if n0:
        return n0
    game_txt = str(leg.get("game") or "")
    sides = re.split(r"\s+(?:vs\.?|@|at)\s+", game_txt, flags=re.I)
    other = ""
    # a fight: the bout by the man's whole name (his surname when that is all
    # the slip writes), the night of the bet; two bouts that fit are no bout
    bouts = []
    for f in board.fights if hint not in ("nba", "nfl", "ncaaf", "cfb") and not nba_stat(mk) and not re.search(FOOT_WORDS, mk, re.I) else []:
        k = dt.datetime.fromisoformat(f[2].replace("Z", "+00:00"))
        if not -8 * 3600 < (k - placed).total_seconds() < 9 * 86400:
            continue
        one = len(fold(who).split()) == 1
        fits = lambda nm: fold(nm) == fold(who) or (one and last(nm) == last(who))
        s = 0 if fits(f[3]) else 1 if fits(f[5]) else -1
        if s >= 0:
            bouts.append((f, s))
    if len(bouts) == 1:
        f, s = bouts[0]
        name = (f[3] if s == 0 else f[5]).split()[-1].upper()
        if re.search(r"money\s*line|to win", mk, re.I):
            out.update(sel=(f[9] if s == 0 else f[11]) or "dk-ml-%s-%d" % (f[1], s), label=name + " ‖ ML")
        else:
            out.update(sel="dk-" + hashlib.md5((bet["id"] + who + mk + str(leg.get("line"))).encode()).hexdigest()[:12],
                       label=name + " ‖ " + (leg.get("line") or mk).upper(), market=mk + " " + who)
        fid = str(f[4] if s == 0 else f[6])
        pic = "faces/box/" + fid[4:] + ".jpg" if fid.startswith("box:") else HEAD % ("mma", fid) if fid.isdigit() else ""
        out.update(_kick=f[2], pick=out["label"] + " · " + when(f[2]), g=str(f[1]), evn=f[3] + " vs " + f[5],
                   _show=(f[3] if s == 0 else f[5], "ML" if out["label"].endswith("ML") else (leg.get("line") or mk), pic))
        return out
    # football: the club, from the man's tag or the club itself
    is_ml = bool(re.fullmatch(r"\s*money\s*line\s*", mk, re.I)) and not leg.get("team")
    clubs = set() if hint == "nba" or nba_stat(mk) else board.clubs(leg.get("team") or who)
    if not clubs and not is_ml and hint != "nba" and not nba_stat(mk):
        for side in sides:
            clubs |= board.clubs(side)
        # a passer the slip names with no club: the one game he is the passer in
        if not clubs:
            mine = {g[3] if fold(who) == fold(g[5]) else g[4] for g, lg in board.rows if fold(who) in (fold(g[5]), fold(g[7]))
                    and abs((dt.datetime.fromisoformat(g[2].replace("Z", "+00:00")) - placed).total_seconds()) < 14 * 86400}
            if len(mine) == 1:
                clubs = mine
    for side in sides:
        if not board.clubs(side) & clubs:
            other = side
    # the opponent as written only breaks a tie: DraftKings' "IND" is Indiana
    # on a college slip and the Colts on the board (Oct 17, 2026)
    done = leg.get("status") in ("won", "lost") or bool(leg.get("over"))
    g, lg = board.game(clubs, bet, other, done)
    if not g:
        g, lg = board.game(clubs, bet, "", done)
    line = str(leg.get("line") or "").strip()
    if not g:
        out.update(sel="dk-" + hashlib.md5((bet["id"] + who + mk + line).encode()).hexdigest()[:12],
                   label=(who + " " + (line or mk)).strip(), pick=(line or who), market=who + " " + mk,
                   _show=(who, (line + " " + mk).strip(), ""), _loose=True)
        return out
    out.update(_kick=g[2], g=str(g[1]), evn=g[3] + " @ " + g[4])
    t = when(g[2])
    esp = "nfl" if lg == "nfl" else "college-football"
    if is_ml:
        ab = (clubs & {g[3], g[4]}).pop()
        s = 0 if ab == g[3] else 1
        row = (board.prices.get("SCHED" if lg == "nfl" else "CFB") or {}).get(str(g[1])) or []
        sel = row[1 + 2 * s] if len(row) > 1 + 2 * s else ""
        if not sel:
            i = (10 if lg == "nfl" else 11) + 2 * s
            sel = g[i] if len(g) > i and str(g[i]).startswith("0ML") else ""
        logo = LOGO["nfl"] % ab.lower() if lg == "nfl" else (board.cfb_teams.get(ab) or {}).get("logo", "")
        out.update(sel=sel or "dk-ml-%s-%s" % (g[1], ab), label=ab + " ML", pick=ab + " ML · " + t, _show=(who, "ML", logo))
        return out
    # the books' words for the same market, written DraftKings' way
    mk = re.sub(r"^\s*alt\s+", "", mk, flags=re.I)
    mk = re.sub(r"\bpass(ing)?\s+tds?\b", "Passing Touchdowns", mk, flags=re.I)
    mk = re.sub(r"\brush(ing)?\s+tds?\b", "Rushing Touchdowns", mk, flags=re.I)
    leg = dict(leg, market=mk)
    if lg == "nfl":
        nf = nfl_tie(g, who, mk, line, bet, board.clubs)
        if nf:
            out.update(nf)
            return out
    # a passer's N+ passing touchdowns is the card's own price where the card
    # has one: DraftKings posts the same words under a second market, and a
    # leg tied to that one wore no box or tag (Cousins 2+, Dec 26, 2026)
    sel, pid = None, None
    rung = re.match(r"(\d+)\+$", line)
    side = 0 if fold(who) == fold(g[5]) else 1 if fold(who) == fold(g[7]) else -1
    if rung and side >= 0 and re.fullmatch(r"\s*passing touchdowns\s*", mk, re.I):
        try:
            slot = board.prices["PROPS"][str(g[1])]["ptd"][side][int(rung.group(1)) - 1]
            sel, pid = slot[1], str(g[6 + 2 * side])
        except (KeyError, IndexError, TypeError):
            sel, pid = None, None
    if not sel:
        try:
            sel, pid = prop_sel(board, lg, g, leg)
        except Exception:
            sel, pid = None, None
    if not pid:
        pid = board.people.get(fold(who), "")
    if not pid:
        pid = g[6] if fold(who) == fold(g[5]) else g[8] if fold(who) == fold(g[7]) else ""
    # a touchdown scorer is a count of one: the wallet, the tracker and the
    # clock all read "1+" off the pick, and the board writes it "Chase ATD"
    # (Dec 26, 2026: a leg picked by the man's name could never be settled)
    if re.search(r"anytime (touchdown|td)|touchdown scorer", mk, re.I) and not re.search(r"\b(first|1st|last)\b", mk, re.I):
        n = re.match(r"(\d+)\+", line)
        n = n.group(1) if n else "1"
        # his id off the two clubs' own rosters; two who share the name is no one
        if not pid and lg == "nfl":
            try:
                men = json.load(open(D + "/site/favindex.json"))["men"]["nfl"]
                ids = {str(m[0]) for club in men.values() for m in club if fold(m[1]) == fold(who)}
                pid = ids.pop() if len(ids) == 1 else ""
            except (OSError, ValueError, KeyError, TypeError):
                pid = ""
        out.update(sel=sel or "dk-" + hashlib.md5((bet["id"] + who + mk + line).encode()).hexdigest()[:12],
                   market=who + " Anytime Touchdown Scorer", pick=n + "+", label=last(who).title() + (" ATD" if n == "1" else " " + n + "+ TD"),
                   _show=(who, "Anytime TD" if n == "1" else n + "+ TDs", HEAD % (esp, pid) if pid else ""))
        if pid:
            out["pid"] = str(pid)
        return out
    short = "PTD" if re.search(r"passing touchdown", mk, re.I) else "RTD" if re.search(r"rushing touchdown", mk, re.I) else mk
    out.update(sel=sel or "dk-" + hashlib.md5((bet["id"] + who + mk + line).encode()).hexdigest()[:12],
               market=who + " " + mk, pick=line or who, label=(last(who).title() + " " + line + " " + short).strip(),
               _show=(who, (line + " " + {"PTD": "pass TDs", "RTD": "rush TDs"}.get(short, mk)).strip(), HEAD % (esp, pid) if pid else ""))
    if pid:
        out["pid"] = str(pid)
    return out


def inside(raw, names):
    """The recorded names whose words stand in the read text, whole and in
       order ("EE KIRK COUSINS" holds Kirk Cousins). No near spelling counts.
       A name inside a longer one that also fits gives way to it."""
    toks = fold(raw).split()
    hits = {}
    for nm in names:
        t = fold(nm).split()
        if t and any(toks[i:i + len(t)] == t for i in range(len(toks) - len(t) + 1)):
            hits[" ".join(t)] = nm
    return [nm for k, nm in hits.items() if not any(k != o and (" " + k + " ") in (" " + o + " ") for o in hits)]


def recorded(board, bet, leg):
    """The leg's man or club as the record writes it, found inside what the
       reader made of the slip: among the clubs and the men of the leg's own
       game when the slip names it, else of the bet's night. Two that fit is
       no one, and the leg keeps its read words."""
    who = str(leg.get("who") or "")
    if not who.strip():
        return
    nba, names = board.nba, []
    hint = fold(leg.get("league"))
    sides = [x for x in re.split(r"\s+(?:vs\.?|v|@|at)\s+", str(leg.get("game") or ""), flags=re.I) if x.strip()]
    done = leg.get("status") in ("won", "lost") or bool(leg.get("over"))
    if hint in ("", "nba"):
        two = [c for c in (nba.club(x, True) for x in sides) if c]
        gs = nba.games(bet, two[0], two[1], done) if len(two) == 2 else nba.games(bet, two[0], None, done) if two else \
            nba.games(bet, None, None, done) if hint == "nba" or nba_stat(str(leg.get("market") or "")) else []
        for gid, a, h, iso in gs[:1] if two else gs:
            mine = [p.get("name") or "" for p in nba.men(gid).values()]
            if two and not inside(who, mine):
                mine = [p.get("name") or "" for p in nba.men(gid, deep=True).values()]
            names += mine
            names += [nba.teams[ab]["full"] for ab in (a, h) if ab in nba.teams]
    if hint != "nba":
        clubs = set()
        for x in sides:
            clubs |= board.clubs(x)
        for g, lg in board.rows:
            if clubs & {g[3], g[4]}:
                names += [str(g[5] or ""), str(g[7] or "")]
        try:
            men = json.load(open(D + "/site/favindex.json"))["men"]["nfl"]
            for ab in clubs:
                names += [str(m[1]) for m in men.get(ab) or []]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    names = [n for n in names if n and n.strip()]
    if fold(who) in {fold(n) for n in names}:
        return
    hits = inside(who, names)
    if len({fold(h) for h in hits}) == 1:
        leg["who"] = hits[0]


def dec(o):
    try:
        n = int(str(o).replace("\u2212", "-"))
    except (TypeError, ValueError):
        return 0
    return 0 if not n else 1 + n / 100 if n > 0 else 1 + 100 / -n


def gate(bet, pairs):
    """Does what was matched agree with what the slip itself says it holds:
       its own "N Leg" and each same-game group's count. pairs: (tied leg, read
       leg, untied?). Returns (block, notes, said): notes in a few plain words."""
    notes, block = [], False
    head, groups = bet.get("head") or None, bet.get("groups") or []
    full = True
    for g in groups:
        mine = [l for l, raw, loose in pairs if str(raw.get("group") or "") == str(g.get("id"))]
        want = int(g.get("n") or 0)
        if want and len(mine) != want:
            full = False
            game = next((l["evn"] for l in mine if l.get("evn")), "") or str(g.get("game") or "")
            if game or mine:
                block = True
                notes.append("%d of %d legs%s" % (len(mine), want, ": " + game if game else ""))
    for l, raw, loose in pairs:
        if loose:
            block = True
            notes.append("Not matched: " + str(raw.get("who") or "")[:40])
    n, said = len(pairs), 0
    # the slip's price is every group's price times every lone leg's: a second witness to the count
    proof = False
    if head and dec(head.get("odds")) and full and n > 1:
        prod, sure = 1.0, True
        for g in groups:
            d = dec(g.get("odds"))
            sure, prod = sure and bool(d), prod * (d or 1)
        for l, raw, loose in pairs:
            if not str(raw.get("group") or ""):
                d = dec(l.get("odds"))
                sure, prod = sure and bool(d), prod * (d or 1)
        proof = sure and abs(prod - dec(head["odds"])) / dec(head["odds"]) < 0.015
    unread = [str(x)[:120] for x in bet.get("notes") or []]
    if head:
        hn = int(head.get("n") or 0)
        if hn == n:
            said = n
        elif proof and (not hn or str(hn) in str(n)):
            said = n          # the count was misread ("1 Leg" for 11): the price says every leg is here
        elif hn:
            said, block = hn, True
            notes.insert(0, "%d of %d legs" % (n, hn))
        elif not unread:
            said = n          # no count to check against: the legs decide (his call, Dec 26, 2026)
    elif not unread:
        # the top of the slip is not in the pictures: the legs decide, and
        # what was not read stays empty (his call, Dec 26, 2026)
        said = n
    if head and not int(head.get("n") or 0) and bet.get("edited") and full and not any(p[2] for p in pairs):
        # a count that could not be read, on a slip he has put right by hand: his legs stand
        said, block = n, False
        notes = [x for x in notes if x != "Leg count not read"]
    if unread and not said:
        block = True
        notes += unread
    if not bet.get("unplaced"):
        # a placed bet is kept with its price, its wager and its payout, as the slip writes them
        d, w, p = dec(bet.get("odds")), money(bet.get("wager")), money(bet.get("topay"))
        if not (d and w and p):
            block = True
            notes.insert(0, "Top of slip needed")
        elif min(abs(w * d - p), abs(w * (d - 1) - p)) > max(0.05, 0.03 * p):
            # the slip's own numbers: wager times price is the payout (a free stake is not paid back)
            block = True
            notes.insert(0, "Odds, wager and payout do not agree")
    return block, notes[:8], said


def choices(board, bet, legs):
    """The games of the bet's night, each with its clubs and its men as the
       record writes them: what a leg picked by hand is picked from."""
    out, placed = [], bet["_placed"]
    grp = {}
    for l in legs:
        if l.get("sgp") and l.get("evn"):
            grp.setdefault(l["evn"], str(l["sgp"]))
    nba = board.nba
    for gid, a, h, iso in nba.games(bet, None, None, False):
        evn = a + " @ " + h
        out.append({"lg": "NBA", "evn": evn, "game": a + " at " + h, "group": grp.get(evn, ""), "kick": iso,
                    "clubs": [nba.teams[x]["full"] for x in (a, h) if x in nba.teams],
                    "men": sorted({p.get("name") or "" for p in nba.men(gid).values()} - {""})})
    try:
        full = {k.upper(): v.get("name") for k, v in json.load(open(D + "/data/clubs.json")).items()}
        men = json.load(open(D + "/site/favindex.json"))["men"]["nfl"]
    except (OSError, ValueError, KeyError, TypeError):
        full, men = {}, {}
    for g, lg in board.rows:
        k = dt.datetime.fromisoformat(g[2].replace("Z", "+00:00"))
        if lg != "nfl" or not -8 * 3600 < (k - placed).total_seconds() < 30 * 3600:
            continue
        evn = g[3] + " @ " + g[4]
        names = {str(g[5] or ""), str(g[7] or "")} | {str(m[1]) for ab in (g[3], g[4]) for m in men.get(ab) or []}
        out.append({"lg": "NFL", "evn": evn, "game": g[3] + " at " + g[4], "group": grp.get(evn, ""), "kick": g[2],
                    "clubs": [full.get(x) or x for x in (g[3], g[4])], "men": sorted(names - {""})})
    return sorted(out, key=lambda x: x["kick"])


def money(x):
    """An amount as the slip shows it; nothing when it shows none."""
    try:
        v = round(float(str(x).replace("$", "").replace(",", "")), 2)
        return v if v > 0 else None
    except (ValueError, TypeError):
        return None


def placed_of(bet, now):
    """When the slip says it was placed: "Today 7:50pm", "12/13/26 11:42pm", an ISO time; now when it says nothing."""
    try:
        t = dt.datetime.fromisoformat(str(bet.get("placed") or ""))
        bet["_explicit"] = True
        return t.replace(tzinfo=ET) if t.tzinfo is None else t
    except ValueError:
        pass
    txt = re.sub(r"^\s*placed:?\s*", "", str(bet.get("placed_text") or bet.get("placed") or ""), flags=re.I).strip()
    m = re.search(r"(\d{1,2}):(\d{2})\s*([ap])\.?m", txt, re.I)
    if not m:
        return now
    hh = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0)
    day = None
    if re.search(r"today", txt, re.I):
        day = now.date()
    elif re.search(r"yesterday", txt, re.I):
        day = now.date() - dt.timedelta(days=1)
    else:
        d = re.search(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", txt)
        if d:
            y = int(d.group(3)) if d.group(3) else now.year
            day = dt.date(y + 2000 if y < 100 else y, int(d.group(1)), int(d.group(2)))
        else:
            d = re.search(r"([A-Za-z]{3})[a-z]*\.? (\d{1,2})(?:,? (\d{4}))?", txt)
            mon = d and "jan feb mar apr may jun jul aug sep oct nov dec".split().index(d.group(1).lower()) + 1 \
                if d and d.group(1).lower() in "jan feb mar apr may jun jul aug sep oct nov dec".split() else None
            if mon:
                day = dt.date(int(d.group(3)) if d.group(3) else now.year, mon, int(d.group(2)))
    if not day:
        return now
    bet["_explicit"] = not re.search(r"today|yesterday", txt, re.I)
    return dt.datetime(day.year, day.month, day.day, hh, int(m.group(2)), tzinfo=ET)


REAL_ID = re.compile(r"^board-(?:fan-|dk)\d{12,}$")


def book_of(i):
    m = re.match(r"board-(fan|dk|[a-z]+)", str(i or ""))
    return m.group(1) if m else ""


def same_legs(a, b):
    """Two bets with the same legs: each leg's game and its label, one for one."""
    key = lambda l: (str(l.get("g") or ""), re.sub(r"\s*‖\s*", " ", str(l.get("label") or "")).strip().upper())
    every = lambda x: (x.get("legs") or []) + (x.get("voidLegs") or [])
    return sorted(map(key, every(a))) == sorted(map(key, every(b)))


def take_voids(was, sent):
    """The book's word on void legs, laid over the bet already on the board:
       each leg the slip shows void leaves it, and the slip's price and payout
       are the book's own for what is left, so they replace ours. True when
       anything moved."""
    key = lambda l: (str(l.get("g") or ""), re.sub(r"\s*‖\s*", " ", str(l.get("label") or "")).strip().upper())
    gone = {key(l) for l in sent.get("voidLegs") or []}
    moved = False
    for l in was.get("legs") or []:
        if key(l) in gone:
            l["status"], moved = "void", True
    if not gone:
        return False
    real = {f: sent.get(f) for f in ("odds", "topay") if sent.get(f)}
    if not moved and not was.get("worked"):
        return False
    if real.get("odds") and real.get("topay"):
        was.setdefault("odds0", was.get("odds") or "")
        was.setdefault("topay0", was.get("topay"))
        voids.settle(was, book=True)
        was.update(real)
        was.pop("worked", None)
        return True
    voids.settle(was)
    return moved


def twin(sent, stored):
    """The bet already on the board that this slip is, if any: the same bet id,
       or -- for a stored bet that never had a real id -- the same type and
       the same legs in the same games, exactly."""
    for b in stored:
        if b.get("id") == sent["id"]:
            return b
    for b in stored:
        if REAL_ID.match(str(b.get("id") or "")) or book_of(b.get("id")) != book_of(sent["id"]):
            continue
        if str(b.get("type") or "").lower() == sent["type"].lower() and same_legs(b, sent):
            return b
    return None


def build(board, bet, now):
    placed = placed_of(bet, now)
    bet["_placed"], bet["_now"] = placed, now
    book = "fan" if re.search(r"fanatics", str(bet.get("book") or ""), re.I) else \
           "dk" if re.search(r"draft", str(bet.get("book") or "DraftKings"), re.I) else \
           (re.sub(r"[^a-z]", "", str(bet.get("book")).lower())[:3] or "dk")
    digits = re.sub(r"\D", "", str(bet.get("bet_id") or ""))
    if not bet.get("id"):
        if len(digits) >= 8:
            bet["id"] = "board-dk" + digits if book == "dk" else "board-%s-%s" % (book, digits)
        else:
            seed = json.dumps([[l.get("who"), l.get("market"), l.get("line"), l.get("odds")] for l in bet.get("legs") or []]) + str(bet.get("odds"))
            bet["id"] = "board-%s-%s-%s" % (book, placed.strftime("%Y%m%d"), hashlib.md5(seed.encode()).hexdigest()[:6])
    raws = [dict(lg) for lg in bet.get("legs") or []]
    for lg in raws:
        lg["_read"] = lg.get("who")
        recorded(board, bet, lg)
    legs = [tie(board, bet, lg) for lg in raws]
    # one man, one market, one line in one game is one leg, however many
    # screens it was read off: judged here, once each leg is matched
    seen, pairs, src = {}, [], {}
    for i, (l, raw) in enumerate(zip(legs, raws)):
        k = l.get("sel")
        if k and k in seen:
            if not seen[k].get("odds") and l.get("odds"):
                seen[k]["odds"] = l["odds"]
            src[k].append(i)
            continue
        seen[k] = l
        src[k] = [i]
        pairs.append((l, raw))
    bet["_src"] = [src[l.get("sel")] for l, raw in pairs]
    legs, raws = [p[0] for p in pairs], [p[1] for p in pairs]
    bet["_gate"] = gate(bet, [(l, raw, bool(l.get("_loose"))) for l, raw in pairs])
    show, kicks = [], []
    for l, raw in zip(legs, raws):
        if l.get("_kick"):
            kicks.append(dt.datetime.fromisoformat(l["_kick"].replace("Z", "+00:00")))
        l.pop("_kick", None)
        nm, sub, img = l.pop("_show", (raw.get("who") or "", raw.get("market") or "", ""))
        loose = bool(l.pop("_loose", False))
        show.append({"name": nm, "sub": sub + (" · " + l["evn"] if l.get("evn") else ""), "img": img, "odds": l.get("odds") or "", "loose": loose})
        if l.get("status") not in ("won", "lost", "void"):
            l["status"] = "open"
    # a slip that shows no time at all goes on the day its first game was played
    if kicks and not str(bet.get("placed") or bet.get("placed_text") or "").strip() and min(kicks) < now:
        placed = min(kicks) - dt.timedelta(minutes=1)
    typ = str(bet.get("type") or "")
    typ = "Single" if len(legs) < 2 else "SGP+" if re.match(r"sgp\s*(\+|x)", typ, re.I) else "SGP" if typ.upper().startswith("SGP") else "Parlay"
    res = str(bet.get("result") or "").lower()
    live = [l for l in legs if l["status"] != "void"]
    status = "lost" if res == "lost" or any(l["status"] == "lost" for l in legs) else \
             "won" if res == "won" or (live and all(l["status"] == "won" for l in live)) else "open"
    sent = {"id": bet["id"], "type": typ, "odds": minus(bet.get("odds")), "was": minus(bet.get("was") or bet.get("odds")),
            "wager": money(bet.get("wager")), "topay": money(bet.get("topay")), "boost": bet.get("boost") or "",
            "boosted": bool(bet.get("boost")), "placed": placed.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "status": status, "from": "board", "legs": legs}
    if status != "open":
        sent["settledAt"] = int(now.timestamp() * 1000)
    # the slip's own price and payout are for what is left on it
    voids.settle(sent, book=True)
    return sent, show, {"fan": "Fanatics", "dk": "DraftKings"}.get(book, str(bet.get("book") or ""))


def main():
    hold = "--hold" in sys.argv
    key = sys.argv[sys.argv.index("--key") + 1] if "--key" in sys.argv else ""
    secret = {"x-ask-secret": os.environ.get("ASK_SECRET", "")}

    def answer(result):
        if hold and not DRY:
            r = rq.post(SITE + "/slip", json={"tied": key, "result": result}, headers=secret, impersonate="chrome", timeout=30)
            print("answered", r.status_code)
    try:
        if "--file" in sys.argv:
            reading = json.load(open(sys.argv[sys.argv.index("--file") + 1]))
        else:
            r = rq.get(SITE + "/slip?key=" + key, headers=secret, impersonate="chrome", timeout=30)
            r.raise_for_status()
            reading = r.json()
        board = Board()
        now = dt.datetime.fromtimestamp((reading.get("at") or 0) / 1000, ET) if reading.get("at") else dt.datetime.now(ET)
        stored = None
        if hold or "--stored" in sys.argv:
            if "--stored" in sys.argv:
                stored = json.load(open(sys.argv[sys.argv.index("--stored") + 1]))
            else:
                stored = rq.get(BETS, impersonate="chrome", timeout=30).json()
            stored = stored.get("sent") or []
        out = []
        for bet in reading.get("bets") or []:
            sent, show, book = build(board, bet, now)
            print(json.dumps(sent, ensure_ascii=False, indent=1))
            loose = [l["label"] for l in sent["legs"] if str(l.get("sel", "")).startswith("dk-")]
            if loose:
                print("kept by its words, no DraftKings id: " + ", ".join(loose))
            if stored is None:
                if not DRY:
                    r = rq.post(BETS, json={"unsent": sent["id"], "sent": sent}, impersonate="chrome", timeout=30)
                    print("posted", sent["id"], r.status_code, r.text[:80])
                continue
            # the two-step way: nothing is written here. A bet already on the
            # board is never added again; where the stored one has no wager,
            # payout or odds and the slip shows it, only that is filled in.
            block, notes, said = bet.get("_gate") or (False, [], 0)
            item = {"book": book, "show": show, "have": False, "fill": [], "block": bool(block), "said": said,
                    "notes": notes, "unplaced": bool(bet.get("unplaced")), "src": bet.get("_src") or []}
            if block:
                try:
                    item["pick"] = choices(board, bet, sent["legs"])
                except Exception:
                    item["pick"] = []
            was = twin(sent, stored)
            if was:
                item["have"] = True
                merged = json.loads(json.dumps(was))
                if take_voids(merged, sent):
                    item["fill"].append("void")
                for f in ("wager", "topay", "odds"):
                    if not was.get(f) and sent.get(f):
                        merged[f] = sent[f]
                        item["fill"].append(f)
                sent = merged
            item["bet"] = sent
            out.append(item)
        if stored is not None:
            print(json.dumps([{k: v for k, v in i.items() if k != "bet"} for i in out], ensure_ascii=False, indent=1))
            answer({"bets": out})
    except Exception as e:
        answer({"error": "Could not read that slip"})
        raise


if __name__ == "__main__":
    main()
