"""Every leg on the board, at the two other books Jose bets: Caesars and
   Fanatics. The slip's three buttons hand the same legs to each book's own
   app, so each leg has to be that book's own selection, read per event the
   way the DraftKings reader reads DraftKings (fill_week.py).

   Written to site/books.json, keyed by the DraftKings selection the board
   already holds for the leg, so the page looks a leg up by the id on its
   price button:

     {"at": "...", "czr": {"<dk id>": ["<caesars selection>", "-114"]},
      "fan": {}, "czrev": {"<espn id>": "<caesars event>"}}

   CAESARS. Its web app reads api.americanwagering.com, which answers only
   a browser that has passed AWS's bot check (plain requests get a 403 from
   CloudFront, Dec 16, 2026). So this opens sportsbook.caesars.com in a
   headless Chrome, lets the page earn its token, and asks the API from
   inside the page with the headers the page itself sends. Nobody is logged
   in. Per event: the game lines (Money Line), the Passing tab (each
   passer's "Passing Touchdowns" ladder, 1+ up) and the TD Scorer tab
   (anytime, 2+, 3+). Caesars does not sell the passers' head to head; a VS
   leg has no Caesars price and its button says so. Fights: ufcmma and
   boxing, the bout's own two men.

   The app takes the whole slip from one link:
     https://sportsbook.caesars.com/us/md/bet/betslip?selectionIds=a,b&stake=50
   (/us/<state>/bet/* is in their apple-app-site-association, so iOS opens
   the app; the "betslip" deeplink target reads selectionIds, comma-joined,
   and stake -- from their own web bundle. The web book opened from it
   showed the three legs as one SGP, Dec 16, 2026; it ignored the stake).

   FANATICS takes a whole slip too -- its Share Bet link is an AppsFlyer
   OneLink, deep_link_value=consume-betslip, deep_link_sub1 a JSON list of
   {eventId, marketId, selectionId} -- but Fanatics has no web sportsbook
   (sportsbook.fanatics.com is an Akamai-walled bucket that sends you to
   the app download) and no public feed, so its ids cannot be read without
   the app. Nothing is guessed: "fan" stays empty and the page's Fanatics
   button opens the app instead.

   Names, by the board's rules: a game is tied through the club register
   (and cfb_names.json for college), never by a guess; a passer is one of
   the two men on the card -- in the NFL by whoname.same() against those two
   only, and where a name fits both neither takes it; in college by id
   (person_name or cfb_people.json) or not at all. A fighter is one of the
   bout's two men by whoname.same(). Anything untied is printed by name.

   Usage:  python3 build/books.py          (writes site/books.json)
           python3 build/books.py --dry
"""
import datetime as dt
import json
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pagefile
import whoname

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(D, "site", "books.json")
DB = os.path.join(D, "data", "qbspy.db")
if not os.path.exists(DB):
    DB = os.path.join(D, "data", "register.db")
DRY = "--dry" in sys.argv
NOW = dt.datetime.now(dt.timezone.utc)
HORIZON = NOW + dt.timedelta(days=8)
STATE = "md"
API = "https://api.americanwagering.com/regions/us/locations/%s/brands/czr/sb/" % STATE
HOME = "https://sportsbook.caesars.com/us/%s/bet/americanfootball/" % STATE
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/%s Safari/537.36"


def T(x):
    return dt.datetime.fromisoformat(str(x).replace("Z", "+00:00"))


def rows(s, var):
    m = re.search(r"var %s = (\[\[.*?\]\]);" % var, s, re.S)
    return json.loads(m.group(1)) if m else []


def bare(n):
    return re.sub(r"\s+", " ", str(n or "").strip("| ").strip())


def american(a):
    try:
        a = int(a)
    except (TypeError, ValueError):
        return ""
    return "+%d" % a if a > 0 else str(a)


# ------------------------------------------------------------ Caesars ----

class Caesars:
    """The Caesars web app's own API, asked from inside its own page."""

    def __init__(self, p):
        self.b = None
        for kw in ({"channel": "chrome"}, {}):
            try:
                self.b = p.chromium.launch(args=["--disable-blink-features=AutomationControlled"], **kw)
                break
            except Exception:
                continue
        if not self.b:
            raise RuntimeError("no Chrome")
        ver = self.b.version.split(".")[0] + ".0.0.0"
        # the headless build says HeadlessChrome in its user agent, and AWS
        # turns that away; the same Chrome under its ordinary name is let in
        self.c = self.b.new_context(viewport={"width": 430, "height": 932}, user_agent=UA % ver)
        self.pg = self.c.new_page()
        self.h = {}

        def seen(r):
            if "americanwagering" in r.url and "x-aws-waf-token" in r.headers and not self.h:
                self.h.update({k: v for k, v in r.headers.items() if k.startswith("x-")})
        self.pg.on("request", seen)
        self.pg.goto(HOME, wait_until="domcontentloaded", timeout=60000)
        for _ in range(60):
            if self.h:
                break
            self.pg.wait_for_timeout(500)
        if not self.h:
            raise RuntimeError("Caesars never asked its API (no token)")
        self.asked = self.bad = 0

    def get(self, path):
        self.asked += 1
        st, t = self.pg.evaluate("""async ([u, h]) => { const r = await fetch(u, {headers: h});
                                    return [r.status, await r.text()]; }""", [API + path, self.h])
        if st != 200:
            self.bad += 1
            return None
        try:
            return json.loads(t)
        except ValueError:
            self.bad += 1
            return None

    def close(self):
        self.b.close()


def markets(x):
    out = []

    def walk(y):
        if isinstance(y, dict):
            if "selections" in y and "name" in y:
                out.append(y)
            for v in y.values():
                walk(v)
        elif isinstance(y, list):
            for v in y:
                walk(v)
    walk(x)
    return out


def events(cz, sport):
    d = cz.get("v4/sports/%s/tabs" % sport) or {}
    out = []
    for c in d.get("competitions") or []:
        for e in c.get("events") or []:
            e["_comp"] = c.get("name") or ""
            out.append(e)
    return out


def split_name(e):
    n = bare(e.get("name"))
    m = re.match(r"^(.*?)\s+(?:at|@)\s+(.*)$", n)
    if m:
        return bare(m.group(1)), bare(m.group(2))
    m = re.match(r"^(.*?)\s+(?:vs\.?|v)\s+(.*)$", n, re.I)
    return (bare(m.group(1)), bare(m.group(2))) if m else (None, None)


def main():
    s = pagefile.read()
    pr = json.load(open(os.path.join(D, "site", "prices.json")))
    db = sqlite3.connect(DB)
    club = {w: a for w, a in db.execute("select written, abbr from club_name")}
    person = {w: str(p) for w, p in db.execute("select written, person_id from person_name")}
    cfb = json.load(open(os.path.join(D, "data", "cfb_names.json")))
    pins_f = os.path.join(D, "data", "cfb_people.json")
    pins = json.load(open(pins_f)) if os.path.exists(pins_f) else {}

    games = []
    for league, var in (("nfl", "SCHED"), ("ncaaf", "CFB")):
        for g in rows(s, var):
            try:
                if NOW - dt.timedelta(hours=1) < T(g[2]) <= HORIZON:
                    games.append((league, g))
            except (ValueError, IndexError):
                continue
    fights = []
    for f in rows(s, "FIGHTS"):
        try:
            if NOW - dt.timedelta(hours=1) < T(f[2]) <= HORIZON:
                fights.append(f)
        except (ValueError, IndexError):
            continue

    czr, czrev, untied, unmatched = {}, {}, [], []
    held = {}
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        cz = Caesars(p)
        try:
            evs = {"nfl": [], "ncaaf": []}
            for e in events(cz, "americanfootball"):
                k = "nfl" if e["_comp"] == "NFL" else ("ncaaf" if e["_comp"] == "NCAAF" else None)
                if k:
                    evs[k].append(e)
            print("Caesars: %d NFL, %d college events" % (len(evs["nfl"]), len(evs["ncaaf"])))
            if games and not (evs["nfl"] or evs["ncaaf"]):
                print("BOOKS: Caesars returned no football events -- nothing mapped, loudly")

            def abbr(league, name):
                if league == "ncaaf":
                    return cfb.get(name) or club.get(name)
                return club.get(name) or cfb.get(name)

            for league, g in games:
                gid, kick, away, home = str(g[1]), T(g[2]), g[3], g[4]
                hit, flip = None, False
                for e in evs[league]:
                    a, h = split_name(e)
                    if abs((T(e["startTime"]) - kick).total_seconds()) > 6 * 3600:
                        continue
                    ea, eh = abbr(league, a), abbr(league, h)
                    if (ea, eh) == (away, home):
                        hit = e
                        break
                    if (ea, eh) == (home, away):
                        hit, flip = e, True
                        break
                if not hit:
                    near = [bare(e["name"]) for e in evs[league]
                            if abs((T(e["startTime"]) - kick).total_seconds()) <= 6 * 3600]
                    untied.append("%s %s@%s (Caesars at that hour: %s)" % (league, away, home, "; ".join(near) or "none"))
                    continue
                czrev[gid] = hit["id"]
                ms = markets(cz.get("v4/events/%s" % hit["id"]))
                ms += markets(cz.get("v4/events/%s/tabs/Passing" % hit["id"]))
                ms += markets(cz.get("v4/events/%s/tabs/TD%%20Scorer" % hit["id"]))
                names = [g[5], g[7]]
                ids = [str(g[6]), str(g[8])]

                def side(written):
                    w = bare(written)
                    if league == "ncaaf":
                        hit_ = [i for i in (0, 1) if ids[i] and (person.get(w) == ids[i] or pins.get(w) == ids[i])]
                    else:
                        hit_ = [i for i in (0, 1) if names[i] and whoname.same(w, names[i])]
                    return hit_[0] if len(hit_) == 1 else None

                book = {}
                a, h = split_name(hit)
                for m in ms:
                    mn = bare(m["name"])
                    if mn == "Money Line":
                        for x in m["selections"]:
                            sn = bare(x["name"])
                            i = 0 if abbr(league, sn) == away else (1 if abbr(league, sn) == home else None)
                            if i is not None:
                                book[("ml", i, 0)] = x
                        continue
                    pm = re.match(r"^(.*?) - Passing Touchdowns$", mn)
                    if pm:
                        i = side(pm.group(1))
                        if i is None:
                            if names[0] or names[1]:
                                unmatched.append("%s %s: %s" % (league, gid, pm.group(1)))
                            continue
                        for x in m["selections"]:
                            r = re.match(r"^(\d+)\+$", bare(x["name"]))
                            if r:
                                book[("ptd", i, int(r.group(1)) - 1)] = x
                        continue
                    rung = {"Player to Score a Touchdown": 0, "Player to Score 2+ Touchdowns": 1,
                            "Player to Score 3+ Touchdowns": 2}.get(mn)
                    if rung is not None:
                        for x in m["selections"]:
                            i = side(x["name"])
                            if i is not None:
                                book[("atd", i, rung)] = x
                # the board's own legs, each to its Caesars selection
                P = pr.get("PROPS", {}).get(gid) or {}
                legs = []
                ml = (pr.get("SCHED" if league == "nfl" else "CFB", {}) or {}).get(gid) or []
                if len(ml) >= 4:
                    legs += [(("ml", 0, 0), ml[1]), (("ml", 1, 0), ml[3])]
                for kind in ("ptd", "atd"):
                    for i, ladder in enumerate((P.get(kind) or [])[:2]):
                        for k, c in enumerate(ladder or []):
                            if c and len(c) > 1:
                                legs.append(((kind, i, k), c[1]))
                n = 0
                for key, oid in legs:
                    x = book.get(key)
                    if oid and x and x.get("active", True):
                        czr[oid] = [x["id"], american((x.get("price") or {}).get("a"))]
                        n += 1
                held[gid] = "%s %s@%s %d/%d" % (league, away, home, n, len([1 for _, o in legs if o]))

            # the fights: the bout's own two men
            if fights:
                fev = []
                for sp in ("ufcmma", "boxing"):
                    fev += events(cz, sp)
                print("Caesars: %d fight events" % len(fev))
                for f in fights:
                    bout, kick = str(f[1]), T(f[2])
                    ml = (pr.get("FIGHTS") or {}).get(bout) or []
                    if len(ml) < 4 or not (ml[1] or ml[3]):
                        continue
                    hit = None
                    for e in fev:
                        a, h = split_name(e)
                        if abs((T(e["startTime"]) - kick).total_seconds()) > 36 * 3600:
                            continue
                        if {whoname.key(a), whoname.key(h)} == {whoname.key(f[3]), whoname.key(f[5])}:
                            hit = e
                            break
                    if not hit:
                        untied.append("fight %s %s v %s" % (bout, f[3], f[5]))
                        continue
                    czrev[bout] = hit["id"]
                    n = 0
                    for m in markets(cz.get("v4/events/%s" % hit["id"])):
                        if bare(m["name"]) not in ("Fight Winner", "Money Line", "Bout Winner", "Moneyline"):
                            continue
                        for x in m["selections"]:
                            for i, who in ((0, f[3]), (1, f[5])):
                                oid = ml[1 + 2 * i]
                                if oid and whoname.same(bare(x["name"]), who) and x.get("active", True):
                                    czr[oid] = [x["id"], american((x.get("price") or {}).get("a"))]
                                    n += 1
                    held[bout] = "fight %s v %s %d/2" % (f[3], f[5], n)
            print("Caesars: %d asks, %d refused" % (cz.asked, cz.bad))
        finally:
            cz.close()

    for v in held.values():
        print("  " + v)
    for u in untied:
        print("BOOKS untied: " + u)
    for u in sorted(set(unmatched)):
        print("BOOKS passer not one of the card's two: " + u)
    print("Caesars: %d legs mapped across %d games and bouts" % (len(czr), len(czrev)))
    if (games or fights) and not czr:
        print("BOOKS: Caesars mapped nothing -- the old file is kept")
        return
    out = {"at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "state": STATE, "czr": czr, "czrev": czrev, "fan": {}}
    if DRY:
        print(json.dumps(out)[:600])
        return
    # the stamp alone moving is not a change: the run deploys on any file
    # that moved, and a deploy for a timestamp is a wasted one
    try:
        was = json.load(open(OUT))
        if {k: v for k, v in was.items() if k != "at"} == {k: v for k, v in out.items() if k != "at"}:
            print("site/books.json unchanged")
            return
    except (OSError, ValueError):
        pass
    with open(OUT, "w") as fh:
        json.dump(out, fh, separators=(",", ":"), sort_keys=True)
    print("wrote site/books.json")


if __name__ == "__main__":
    main()
