"""Every leg on the board, at the three other books Jose bets: Caesars,
   Fanatics and theScore Bet. The slip's four buttons hand the same legs to each book's own
   app, so each leg has to be that book's own selection, read per event the
   way the DraftKings reader reads DraftKings (fill_week.py).

   Written to site/books.json, keyed by the DraftKings selection the board
   already holds for the leg, so the page looks a leg up by the id on its
   price button:

     {"at": "...", "czr": {"<dk id>": ["<caesars selection>", "-114"]},
      "fan": {}, "scr": {}, "czrev": {"<espn id>": "<caesars event>"}}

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

   FANATICS has no web sportsbook (sportsbook.fanatics.com is an Akamai-
   walled bucket) and no public feed of its own, but Oddschecker US prices
   it (bookmaker FNP) and each price carries Fanatics' own ids,
   {"eventId","marketId","selectionId"}. The row is joined to the board by
   DraftKings' id on the same row (see oddschecker()), so no name is read.
   "fan" holds [[event, market, selection], odds] per DK id. The app takes
   the whole slip from a OneLink:
     https://fanatics.onelink.me/5kut/13o0f2is?deep_link_value=
       {"bets":[{"eventId":n,"marketId":n,"selectionId":n}, ...]}
   several bets in one link (a parlay). Verified on his iPhone Dec 19, 2026:
   Oddschecker's extra promocode and destination "/acquisition" leave the
   slip empty, so they are not sent. Oddschecker's
   Caesars ids (K8) fill any leg the Caesars reader below missed, and stand
   in for it whole if the headless browser fails. BettingPros' book links
   (bettingpros() below) fill every leg both of those miss -- from GitHub's
   runners, which Oddschecker and Caesars turn away, it is the one that
   answers.

   THESCORE BET is read off its own web page (ScoreBet below), and its link
   fills the whole slip too.

   Names, by the board's rules: a game is tied through the club register
   (and cfb_names.json for college), never by a guess; a passer is one of
   the two men on the card -- in the NFL by whoname.same() against those two
   only, and where a name fits both neither takes it; in college by id
   (person_name or cfb_people.json) or not at all. A fighter is one of the
   bout's two men by whoname.same(). Anything untied is printed by name.

   THE NBA (Dec 16, 2026): Caesars' NBA events, tied to the card by id (the
   Oddschecker row carrying DraftKings' event and Caesars' together), else by
   the two clubs at that hour; the moneyline and each man's ladders (points,
   rebounds, assists, threes, PRA, P+R, P+A, R+A, double, triple) to the
   cards' DraftKings ids, the man tied within his club as nba_cards.py ties
   him. Fanatics through Oddschecker's NBA grids as above. Every NBA price
   either book posts is handed to nba_prices.py, which keeps it before tip.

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
NBA_RAW = {"czr": {}, "scr": {}, "oc": []}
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


# --------------------------------------------------------- Oddschecker ----
# Oddschecker US prices every book on one grid per market, and each price
# carries that book's own selection id -- the same ids its clickout hands
# to the book's app. DraftKings' (bookmaker DQ) is "<DK outcome id>*<DK
# event>", the very id on the board's price button, so a row is joined to
# a leg by that id and by nothing written. Read with Maryland's headers.
OC = "https://www.oddschecker.com"
OC_H = {"Accept": "application/json", "repub": "US", "country-code": "US", "subdivision-code": STATE.upper()}
OC_LEAGUES = ("/us/football/nfl", "/us/football/college-football", "/us/boxing-mma/ufc-mma", "/us/boxing-mma/boxing",
              "/us/basketball/nba")
OC_NBA = "/us/basketball/nba/"
OC_MARKETS = {"Moneyline", "Anytime Touchdown Scorer", "Player To Score 2 or More Touchdowns",
              "Player To Score 3 or More Touchdowns", "Player Passing Touchdowns Milestones"}
# the NBA: the moneyline and every player market Oddschecker grids (the
# milestones -- points, rebounds, assists, threes, steals, blocks -- the
# double- and triple-double, and the over/unders), so the whole list at
# Fanatics is kept for the archive, not only the legs the board prices
OC_NBA_EXTRA = ("Player ",)


def board_ids(pr):
    out = set()

    def walk(y):
        if isinstance(y, dict):
            for v in y.values():
                walk(v)
        elif isinstance(y, list):
            for v in y:
                walk(v)
        elif isinstance(y, str) and len(y) > 6 and y[:1] == "0" and not y.startswith("0."):
            out.add(y)
    for k in ("SCHED", "CFB", "FIGHTS", "PROPS", "FPROPS"):
        walk(pr.get(k) or {})
    return out


def oddschecker(ids, extra=()):
    """{dk id: [[event, market, selection], odds]} for Fanatics and
       {dk id: [selection, odds]} for Caesars, from every event in the window,
       and every NBA row as it stands on the grid (nba_rows below)."""
    import html
    import urllib.parse
    from concurrent.futures import ThreadPoolExecutor
    from curl_cffi import requests as R
    geo = {"ocGeo": urllib.parse.quote(json.dumps({"locationForIp": {"countryCode": "US", "subdivisionCode": STATE.upper()}}))}

    def page(path):
        try:
            r = R.get(OC + path, impersonate="chrome", cookies=geo, timeout=40)
            return html.unescape(r.text) if r.status_code == 200 else ""
        except Exception as e:
            print("oddschecker %s: %s" % (path, e))
            return ""
    paths = set()
    for lg in OC_LEAGUES:
        t = page(lg)
        for st, path in re.findall(r'"startTime":"([^"]+)","endTime":"[^"]*","urlPath":"(%s/[^"]+)"' % re.escape(lg), t):
            try:
                if NOW - dt.timedelta(hours=1) < T(st) <= HORIZON:
                    paths.add(path)
            except ValueError:
                pass
    # the league page lists only its first dozen or so games: the rest are
    # asked for at their own address (an address, not a tie -- a row still
    # joins the board only by DraftKings' id on it)
    paths |= set(extra)
    with ThreadPoolExecutor(6) as ex:
        pages = list(ex.map(page, sorted(paths)))
    mids, mname = set(), {}
    for path, t in zip(sorted(paths), pages):
        nba = path.startswith(OC_NBA)
        for mid, name in re.findall(r'"ocMarketId":\[0,(\d+)\],"ocBetTypeId":\[0,\d+\],"marketName":\[0,"[^"]*"\],"marketDisplayName":\[0,"([^"]*)"\]', t):
            if name in OC_MARKETS or (nba and name.startswith(OC_NBA_EXTRA)):
                mids.add(mid)
                if nba:
                    mname[mid] = name

    def grid(mid):
        try:
            r = R.get(OC + "/api/cx/sports-catalogue/v1/grid/" + mid, impersonate="chrome", headers=OC_H, timeout=40)
            return r.json() if r.status_code == 200 else {}
        except Exception:
            return {}
    with ThreadPoolExecutor(6) as ex:
        grids = list(ex.map(grid, sorted(mids)))
    fan, czr, nba_rows = {}, {}, []
    for mid, g in zip(sorted(mids), grids):
        for b in g.get("bets") or []:
            od = {o.get("bookmakerCode"): o for o in b.get("odds") or [] if o.get("status", "ACTIVE") == "ACTIVE"}
            dk = (od.get("DQ") or {}).get("selectionId") or ""
            oid = dk.rsplit("*", 1)[0]
            if mid in mname:
                # an NBA row whole: which game it is comes from DraftKings'
                # event (the DQ id's tail) or Caesars' (K8's head), never a name
                k8 = (od.get("K8") or {}).get("selectionId") or ""
                nba_rows.append({"m": mname[mid], "n": bare(b.get("name")),
                                 "ln": ((b.get("line") or {}).get("absolute") or ""),
                                 "dkev": dk.rsplit("*", 1)[1] if "*" in dk else "", "dk": oid,
                                 "czev": k8.split("*")[0] if k8.count("*") == 2 else "",
                                 "fan": american((od.get("FNP") or {}).get("american")),
                                 "czr": american((od.get("K8") or {}).get("american")),
                                 "dq": american((od.get("DQ") or {}).get("american"))})
            if oid not in ids:
                continue
            f = od.get("FNP")
            if f:
                try:
                    j = json.loads(urllib.parse.unquote(f["selectionId"]))
                    fan[oid] = [[str(j["eventId"]), str(j["marketId"]), str(j["selectionId"])], american(f.get("american"))]
                except (ValueError, KeyError, TypeError):
                    pass
            c = od.get("K8")
            if c and c.get("selectionId", "").count("*") == 2:
                czr[oid] = [c["selectionId"].split("*")[2], american(c.get("american"))]
    print("Oddschecker: %d events, %d markets, %d Fanatics legs, %d Caesars legs, %d NBA rows"
          % (len(paths), len(mids), len(fan), len(czr), len(nba_rows)))
    return fan, czr, nba_rows


# -------------------------------------------------------- BettingPros ----
# Oddschecker and Caesars' own API turn away datacenter addresses (403 to
# GitHub's runners and to a Cloudflare function, Dec 18, 2026); BettingPros
# answers them. Each of its offers carries, per book, the very link that
# book's "bet now" opens: DraftKings' holds the board's own selection id
# (outcomes=<id>), Caesars' the selectionIds, Fanatics' the event, market and
# selection. A book's line is the same line as DraftKings' when the hash after
# the book's prefix ("12_<h>", "13_<h>", "14_<h>") is the same. So a leg is
# joined to the board by DraftKings' id, never by a name. Checked against
# Oddschecker the same evening: Fanatics 128 of 128 legs the same ids; Caesars
# 130 of 139, the nine others the passer's Over n.5 where Oddschecker has the
# n+1 rung, the same bet at the same price. It fills what the two above miss.
BP = "https://api.bettingpros.com/v3/"
BP_H = {"x-api-key": "CHi8Hy5CEE4khd46XNYL23dCFX96oUdw6qOt1Dnh", "User-Agent": "Mozilla/5.0"}   # its own public site key
# Every market the board prices, and what each book calls the same bet:
# data/book_markets.json. DraftKings' "Passing TDs 2+" is Over 1.5 at the
# others, "Points 25+" Over 24.5; so beyond the id join above, each book's
# own line is joined to the board's leg through that map, by the game (DK's
# event in the link, else both clubs at the hour) and the man within it
# (Dec 19, 2026: Darnold 2+ had no Fanatics or Caesars button though both
# priced his Over 1.5).
BOOK_MAP = json.load(open(os.path.join(D, "data", "book_markets.json")))
BP_SPORTS = {}
for _lg, _m in BOOK_MAP.items():
    if _lg.startswith("_"):
        continue
    _ids = sorted({b["id"] for v in _m["markets"].values() for b in v.get("bp") or []})
    if _ids:
        BP_SPORTS[_m["bp_sport"]] = (_m["days"], ":".join(map(str, _ids)))


def bp_fetch():
    """Every BettingPros event in the window and every offer in the markets
       the map names: (events by id, offers)."""
    import time
    from concurrent.futures import ThreadPoolExecutor
    from curl_cffi import requests as R

    def get(path):
        for i in range(4):
            try:
                r = R.get(BP + path, headers=BP_H, timeout=40)
                if r.status_code == 200:
                    return r.json()
                if r.status_code not in (429, 500, 502, 503, 504):
                    print("bettingpros %s: %d" % (path[:60], r.status_code))
                    return {}
            except Exception as e:
                print("bettingpros %s: %s" % (path[:60], e))
            time.sleep(3 * (i + 1))
        return {}
    et = (NOW - dt.timedelta(hours=5)).date()
    asks = [(sp, et + dt.timedelta(d)) for sp, (days, _) in BP_SPORTS.items() for d in range(days)]
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(lambda a: (a[0], get("events?sport=%s&date=%s" % a)), asks))
    evs, byid = {}, {}
    for sp, j in got:
        for e in j.get("events") or []:
            evs.setdefault(sp, set()).add(e["id"])
            byid[e["id"]] = e

    def offers(job):
        sp, chunk = job
        out, page = [], 1
        while True:
            j = get("offers?sport=%s&market_id=%s&event_id=%s&location=%s&limit=50&page=%d"
                    % (sp, BP_SPORTS[sp][1], ":".join(map(str, chunk)), STATE.upper(), page))
            out += j.get("offers") or []
            if page >= ((j.get("_pagination") or {}).get("total_pages") or 1):
                return out
            page += 1
    jobs = [(sp, sorted(e)[i:i + 10]) for sp, e in evs.items() for i in range(0, len(e), 10)]
    with ThreadPoolExecutor(4) as ex:
        offs = [o for batch in ex.map(offers, jobs) for o in batch]
    return byid, offs


def bp_leg(bk, line):
    """One book's line as the slip hands it: Caesars' selection, Fanatics'
       [event, market, selection]; None if the link holds neither."""
    import urllib.parse
    link = line.get("link") or ""
    if bk == 13:
        q = re.search(r"selectionIds=([^&]+)", link)
        return q.group(1) if q else None
    q = re.search(r"deep_link_sub1=([^&]+)", link)
    if not q:
        return None
    try:
        lg = json.loads(urllib.parse.unquote(q.group(1)))["legs"][0]
        return [str(lg["eventId"]), str(lg["marketId"]), str(lg["selectionId"])]
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def bettingpros(ids, board=None, got=None):
    """{dk id: [[event, market, selection], odds]} for Fanatics and
       {dk id: [selection, odds]} for Caesars, off BettingPros' book links:
       first by DraftKings' own id on the same line, then every other leg
       through data/book_markets.json (bp_map below) when a board is given."""
    import urllib.parse
    byid, offs = got or bp_fetch()
    fan, czr = {}, {}
    for o in offs:
        for s in o.get("selections") or []:
            bk = {b.get("id"): b.get("lines") or [] for b in s.get("books") or []}
            for l in bk.get(12) or []:
                m = re.search(r"outcomes=([^&]+)", l.get("link") or "")
                if not m:
                    continue
                oid = urllib.parse.unquote(m.group(1))
                if oid not in ids:
                    continue
                h = (l.get("id") or "").split("_", 1)[-1]
                for x in bk.get(13) or []:
                    q = bp_leg(13, x)
                    if q and x.get("active", True) and (x.get("id") or "").split("_", 1)[-1] == h:
                        czr[oid] = [q, american(x.get("cost"))]
                for x in bk.get(14) or []:
                    q = bp_leg(14, x)
                    if q and x.get("active", True) and (x.get("id") or "").split("_", 1)[-1] == h:
                        fan[oid] = [q, american(x.get("cost"))]
    n_id = (len(fan), len(czr))
    if board is not None:
        bp_map(byid, offs, board, fan, czr)
    print("BettingPros: %d events, %d offers, %d Fanatics legs, %d Caesars legs (%d and %d by DraftKings' id)"
          % (len(byid), len(offs), len(fan), len(czr), n_id[0], n_id[1]))
    return fan, czr


class BoardGame:
    """One game or bout on the board, for the map join: its DraftKings legs
       keyed (board market, side, rung) and how a written man is tied to a
       side -- within this game's own two sides only."""

    def __init__(self, league, when, legs, tie, clubs=None, men=None, gid=None, pids=None):
        self.league, self.when, self.legs, self.tie = league, when, legs, tie
        self.clubs, self.men = clubs, men      # (away, home) abbreviations; a bout's two men
        self.gid, self.pids = gid, pids


def board_games(pr, games, fights, cards, person, pins, people):
    """{("dk", DraftKings event) or ("bout", id): BoardGame} for every game
       and bout in the window."""
    try:
        dk2g = json.load(open(os.path.join(D, "site", "dkevents.json")))
    except (OSError, ValueError):
        dk2g = {}
    g2dk = {}
    for ev, gid in dk2g.items():
        g2dk.setdefault(str(gid), str(ev))
    out = {}
    for league, g in games:
        gid = str(g[1])
        names, pids = [g[5], g[7]], [str(g[6]), str(g[8])]
        legs = {}
        ml = (pr.get("SCHED" if league == "nfl" else "CFB", {}) or {}).get(gid) or []
        if len(ml) >= 4:
            legs[("ml", 0, None)], legs[("ml", 1, None)] = ml[1], ml[3]
        P = (pr.get("PROPS") or {}).get(gid) or {}
        for kind in ("ptd", "atd"):
            for i, ladder in enumerate((P.get(kind) or [])[:2]):
                for k, c in enumerate(ladder or []):
                    if c and len(c) > 1 and c[1]:
                        legs[(kind, i, k + 1)] = c[1]
        for i, c in enumerate((P.get("h2h") or [])[:2]):
            if c and len(c) > 1 and c[1]:
                legs[("h2h", i, None)] = c[1]

        def tie(written, league=league, names=names, pids=pids):
            w = bare(written)
            if league == "ncaaf":
                hit = [i for i in (0, 1) if pids[i] and (person.get(w) == pids[i] or pins.get(w) == pids[i])]
            else:
                hit = [i for i in (0, 1) if names[i] and whoname.same(w, names[i])]
            return hit[0] if len(hit) == 1 else None
        key = ("dk", g2dk[gid]) if gid in g2dk else ("game", gid)
        out[key] = BoardGame(league, T(g[2]), legs, tie, clubs=(g[3], g[4]), gid=gid, pids=pids)
    for gid, g in cards.items():
        legs = {}
        for i, side in enumerate(("away", "home")):
            c = (g.get("ml") or {}).get(side)
            if c and len(c) > 1 and c[1]:
                legs[("ml", i, None)] = c[1]
            for p in (g.get("players") or {}).get(side) or []:
                for k, v in (p.get("dk") or {}).items():
                    if isinstance(v, dict):
                        for n, c in v.items():
                            if c and len(c) > 1 and c[1]:
                                legs[(k, p["id"], int(n))] = c[1]
                    elif isinstance(v, list) and len(v) > 1 and v[1]:
                        legs[(k, p["id"], None)] = v[1]
        G = NbaGame(gid, g, people)

        def tie(written, G=G):
            p = G.man(written)
            return p["id"] if p else None
        key = ("dk", str(g["dk"])) if g.get("dk") else ("game", gid)
        out[key] = BoardGame("nba", T(g["when"]), legs, tie, clubs=(g["away"]["ab"], g["home"]["ab"]), gid=gid)
    for f in fights:
        bout = str(f[1])
        legs = {}
        ml = (pr.get("FIGHTS") or {}).get(bout) or []
        if len(ml) >= 4:
            legs[("ml", 0, None)], legs[("ml", 1, None)] = ml[1], ml[3]
        for k, v in ((pr.get("FPROPS") or {}).get(bout) or {}).items():
            if isinstance(v, list):
                for i, c in enumerate(v[:2]):
                    if isinstance(c, list) and len(c) > 1 and c[1]:
                        legs[(k, i, None)] = c[1]

        def tie(written, men=(f[3], f[5])):
            hit = [i for i in (0, 1) if men[i] and whoname.same(bare(written), men[i])]
            return hit[0] if len(hit) == 1 else None
        out[("bout", bout)] = BoardGame("ufc", T(f[2]), {k: v for k, v in legs.items() if v}, tie, men=(f[3], f[5]), gid=bout)
    return out


def bp_map(byid, offs, board, fan, czr, report=None):
    """Each Fanatics and Caesars line BettingPros carries, to the board's leg
       for the same bet: market by data/book_markets.json, game by DraftKings'
       event in the link (else both clubs at the hour; a bout by both men),
       the man within that game's two sides. Fills only what the id join
       left empty."""
    spec = {}
    for lg, m in BOOK_MAP.items():
        if lg.startswith("_"):
            continue
        for key, v in m["markets"].items():
            for b in v.get("bp") or []:
                spec.setdefault((m["bp_sport"], b["id"]), []).append((lg, key, b))
    # BettingPros' event to the board's game
    ev_dk = {}
    for o in offs:
        for s in o.get("selections") or []:
            for b in s.get("books") or []:
                if b.get("id") == 12:
                    for l in b.get("lines") or []:
                        m = re.search(r"draftkings\.com/event/(\d+)", l.get("link") or "")
                        if m:
                            ev_dk.setdefault(o["event_id"], m.group(1))
    men_of = {}
    for o in offs:
        for p in o.get("participants") or []:
            if p.get("player"):
                men_of.setdefault(o["event_id"], {})[str(p["id"])] = p.get("name")
    tied = {}

    def game_of(eid):
        if eid in tied:
            return tied[eid]
        e = byid.get(eid) or {}
        G = board.get(("dk", ev_dk.get(eid)))
        if not G and e:
            try:
                at = T(e["scheduled"].replace(" ", "T") + "Z")
            except (KeyError, ValueError, AttributeError):
                at = None
            for G_ in board.values():
                if at is None or abs((G_.when - at).total_seconds()) > (36 if G_.men else 6) * 3600:
                    continue
                if G_.clubs and (e.get("visitor"), e.get("home")) == tuple(G_.clubs):
                    G = G_
                    break
                if G_.men:
                    names = [n for n in (men_of.get(eid) or {}).values()]
                    if len(names) >= 2 and all(G_.tie(n) is not None for n in names) and \
                            {G_.tie(n) for n in names} == {0, 1}:
                        G = G_
                        break
        tied[eid] = G
        return G
    n = 0
    for o in offs:
        e = byid.get(o.get("event_id")) or {}
        for lg, key, b in spec.get((e.get("sport"), o.get("market_id")), []):
            G = game_of(o["event_id"])
            if not G or G.league != lg:
                continue
            parts = {str(p.get("id")): p.get("name") for p in o.get("participants") or []}
            owner = (o.get("participants") or [{}])[0].get("name") if o.get("player_id") else None
            for s in o.get("selections") or []:
                sel = (s.get("selection") or "").lower()
                pick = b["pick"]
                side = rung = None
                mk = key
                if pick == "side":
                    who = str(s.get("participant") or "")
                    if G.men:
                        side = G.tie(parts.get(who) or s.get("label"))
                    elif who and who == e.get("visitor"):
                        side = 0
                    elif who and who == e.get("home"):
                        side = 1
                elif pick in ("over", "yes"):
                    if pick == "yes" and sel != "yes" or pick == "over" and sel != "over" or not owner:
                        continue
                    side = G.tie(owner)
                elif pick == "name":
                    side, rung = G.tie(parts.get(str(s.get("participant"))) or s.get("label")), b.get("rung")
                elif pick == "method":
                    mk = (b.get("sel") or {}).get(sel)
                    if not mk:
                        continue
                    side = G.tie(parts.get(str(s.get("participant"))) or "")
                elif pick == "fight":
                    mk = (b.get("sel") or {}).get(sel)
                    if not mk:
                        continue
                    side = 0
                if side is None:
                    if report is not None and pick in ("over", "yes"):
                        report.append("%s %s: %s" % (lg, key, owner))
                    continue
                for bkid, out in ((13, czr), (14, fan)):
                    for l in next((x.get("lines") or [] for x in s.get("books") or [] if x.get("id") == bkid), []):
                        if not l.get("active", True) or l.get("is_off"):
                            continue
                        r = rung
                        if pick == "over":
                            try:
                                ln = float(l.get("line"))
                            except (TypeError, ValueError):
                                continue
                            if ln * 2 % 2 != 1:
                                continue        # a whole line can push: not the rung's bet
                            r = int(ln + 0.5)
                        oid = G.legs.get((mk, side, r))
                        q = bp_leg(bkid, l) if oid else None
                        if q and oid not in out:
                            out[oid] = [q, american(l.get("cost"))]
                            n += 1
    return n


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


# ------------------------------------------------------- theScore Bet ----
# theScore Bet (live in Maryland; the book that was ESPN BET) is on no
# Oddschecker grid, in any state (Dec 31, 2026), so it is read where it posts
# its own prices: sportsbook.thescore.bet, open to a visitor who is not logged
# in and to a headless Chrome under its own name. The page asks its API
# (stored queries, by the hash in its own script) with a guest token it is
# given on load; this opens the page, lets it get its token, and asks the same
# queries from inside it. A game's tabs list headings ("Total Passing
# Touchdowns"); each heading opens to its markets, each selection with its id
# and price. data/book_markets.json ("scr") says which headings and markets are
# the board's legs.
#
# A game is tied by id where BettingPros carries DraftKings' event and
# theScore's on one offer, else by the two clubs (or the two men) at the hour.
# A man is tied within the game's own two sides only, as everywhere here.
#
# "scr" holds [[selection, numerator, denominator], odds] per DK id. The whole
# slip goes in one link, which their own web page reads (useEffect on
# location.search in its script: one BetslipAddMarketSelection per index):
#   https://sportsbook.thescore.bet/?market_selection_id[0]=..&odds_numerator[0]=..
#     &odds_denominator[0]=..&market_selection_id[1]=..
# Opened Dec 31, 2026 with an NFL moneyline, two passers' 2+ and an NBA
# moneyline: "Betslip, 4 Selections", each at its price. Every path on that
# host opens the app on an iPhone (their apple-app-site-association: "/*").
SCR = "https://sportsbook.thescore.bet"
SCR_COMP = {"nfl": "/sport/football/organization/united-states/competition/nfl",
            "ncaaf": "/sport/football/organization/united-states/competition/ncaaf",
            "nba": "/sport/basketball/organization/united-states/competition/nba"}
SCR_FIGHTS = ("/sport/mma/organization/ufc/", "/sport/boxing/")


def every(x, kind):
    """Every object of one __typename (or a tuple of them) in an answer."""
    kind = (kind,) if isinstance(kind, str) else kind
    out = []

    def walk(y):
        if isinstance(y, dict):
            if y.get("__typename") in kind:
                out.append(y)
            for v in y.values():
                walk(v)
        elif isinstance(y, list):
            for v in y:
                walk(v)
    walk(x)
    return out


class ScoreBet:
    """theScore Bet's own web page and the queries it asks."""

    def __init__(self, p):
        self.b = None
        for kw in ({"channel": "chrome"}, {}):
            try:
                self.b = p.chromium.launch(**kw)
                break
            except Exception:
                continue
        if not self.b:
            raise RuntimeError("no Chrome")
        self.pg = self.b.new_page()
        self.h, self.api = {}, None

        def seen(r):
            if "/graphql/persisted_queries/" in r.url and "x-anonymous-authorization" in r.headers and not self.h:
                self.api = r.url.split("persisted_queries/")[0] + "persisted_queries/"
                self.h.update({k: v for k, v in r.headers.items()
                               if k.startswith(("x-", "apollographql-")) and not k.startswith("x-datadog")})
                self.h.update({"accept": "application/json", "content-type": "application/json"})
        self.pg.on("request", seen)
        r = self.pg.goto(SCR + SCR_COMP["nfl"], wait_until="domcontentloaded", timeout=60000)
        for _ in range(60):
            if self.h:
                break
            self.pg.wait_for_timeout(500)
        if not self.h:
            raise RuntimeError("theScore Bet's page never asked its API (%s)" % (r.status if r else "no answer"))
        # the hash of each stored query, off the page's own script
        self.sha = self.pg.evaluate("""async () => { const o = {};
            for (const u of [...document.scripts].map(s => s.src).filter(u => u.includes("/_next/static/chunks/"))) {
              const t = await (await fetch(u)).text();
              for (const m of t.matchAll(/"?(\\w+)"?:"([0-9a-f]{64})"/g)) o[m[1]] = m[2]; }
            return o; }""")
        for op in ("SportsMenu", "CompetitionPage", "CompetitionPageSectionLinesTabNode", "EventPage", "EventSection", "EventDrawerContent"):
            if op not in self.sha:
                raise RuntimeError("theScore Bet's page no longer asks %s" % op)
        self.asked = self.bad = 0

    def ask(self, asks):
        """[(query, variables)] -> [data or None], six at a time."""
        got = self.pg.evaluate("""async ([api, h, asks]) => { const out = []; let n = 0;
            const one = async () => { while (n < asks.length) { const i = n++, [op, sha, v] = asks[i];
              try { const r = await fetch(api + sha + "?" + new URLSearchParams({operationName: op, variables: JSON.stringify(v),
                      extensions: JSON.stringify({persistedQuery: {version: 1, sha256Hash: sha}})}), {headers: h});
                    out[i] = r.status === 200 ? await r.json() : null; } catch (e) { out[i] = null; } } };
            await Promise.all([1, 2, 3, 4, 5, 6].map(one)); return out; }""",
                               [self.api, self.h, [[op, self.sha[op], v] for op, v in asks]])
        self.asked += len(asks)
        out = [(g or {}).get("data") if isinstance(g, dict) else None for g in got]
        self.bad += sum(1 for g in out if not g)
        return out

    def events(self, comps):
        """Every event on these competitions' boards: {id: {name, start, url, comp}}."""
        pages = self.ask([("CompetitionPage", {"canonicalUrl": c}) for c in comps])
        asks, of = [], []
        for c, d in zip(comps, pages):
            for s in ((d or {}).get("page") or {}).get("pageChildren") or []:
                if s.get("archetype") == "COMPETITION_LINES":
                    asks.append(("CompetitionPageSectionLinesTabNode", {"sectionId": s["id"], "selectedFilterId": "", "oddsFormat": "AMERICAN",
                                                                        "includeRichEvent": False, "isCombatSportsRedesignEnabled": True}))
                    of.append(c)
        out = {}
        for c, d in zip(of, self.ask(asks)):
            for e in every(d, ("StandardEvent",)):
                url = (e.get("deepLink") or {}).get("webUrl")
                if url and e.get("startTime") and e.get("name"):
                    out[e["id"].split(":", 1)[1]] = {"name": bare(e["name"]), "start": T(e["startTime"]), "url": url, "comp": c}
        return out

    def markets(self, want):
        """{event: (url, tabs, drawers)} -> {event: [market, ...]}: each event's
           page, its tabs, and the headings the board has legs under."""
        evs = list(want)
        pages = self.ask([("EventPage", {"canonicalUrl": want[e][0], "includeRichEvent": False, "includeStandardizedBoxscore": False,
                                         "isCfpRankingEnabled": False, "isCombatSportsRedesignEnabled": True}) for e in evs])
        asks, of = [], []
        for e, d in zip(evs, pages):
            for s in ((d or {}).get("page") or {}).get("pageChildren") or []:
                if s.get("slug") in want[e][1] and s.get("hasContent", True):
                    asks.append(("EventSection", {"includeFeaturedCarousel": False, "includeQuickBetDetails": False,
                                                  "sectionId": s["id"], "selectedMarketId": None}))
                    of.append((e, s["slug"]))
        opens, whose, seen = [], [], set()
        for (e, slug), d in zip(of, self.ask(asks)):
            for w in every(d, "Drawer"):
                if w.get("labelText") in want[e][2] and w.get("groupId") and (e, w["labelText"]) not in seen:
                    seen.add((e, w["labelText"]))
                    opens.append(("EventDrawerContent", {"isSubscription": False, "pageType": "EVENT", "oddsFormat": "AMERICAN",
                                                         "eventDrawerInput": {"groupId": w["groupId"], "sectionSlug": slug, "eventId": e}}))
                    whose.append(e)
        out = {e: [] for e in evs}
        for e, d in zip(whose, self.ask(opens)):
            out[e] += every(d, "Market")
        return out

    def close(self):
        self.b.close()


def scr_cell(x):
    """A selection as the slip hands it, [[id, numerator, denominator], odds];
       None when it is not for sale."""
    o = x.get("odds") or {}
    if x.get("status") != "OPEN" or not o.get("numeratorLong") or not o.get("denominatorLong"):
        return None
    am = "+100" if str(o.get("formattedOdds")).lower() == "even" else american(str(o.get("formattedOdds") or "").replace("\u2212", "-"))
    return [[x["rawId"], str(o["numeratorLong"]), str(o["denominatorLong"])], am] if am else None


def scorebet(p, board, abbr, cards, bp_offs):
    """{dk id: [[selection, numerator, denominator], odds]} off theScore Bet's
       own page, and the NBA's rows for the archive, {game: [[man, kind, rung,
       odds], ...]}."""
    if not board:
        return {}, {}
    # BettingPros' offers that carry DraftKings' event and theScore's: a tie by id
    by_id = {}
    for o in bp_offs or []:
        dk, sc = None, None
        for s in o.get("selections") or []:
            for b in s.get("books") or []:
                for l in b.get("lines") or []:
                    if b.get("id") == 12:
                        m = re.search(r"draftkings\.com/event/(\d+)", l.get("link") or "")
                        dk = m.group(1) if m else dk
                    elif b.get("id") == 33:
                        m = re.search(r"/event/([0-9a-f-]{36})", l.get("link") or "")
                        sc = m.group(1) if m else sc
        if dk and sc:
            by_id[("dk", dk)] = sc
    sb = ScoreBet(p)
    try:
        leagues = {G.league for G in board.values()}
        comps = [SCR_COMP[lg] for lg in ("nfl", "ncaaf", "nba") if lg in leagues]
        if "ufc" in leagues:
            menu = json.dumps(sb.ask([("SportsMenu", {})])[0] or {})
            comps += sorted({u.split("/event/")[0] for u in re.findall(r'"webUrl": "([^"]+)"', menu) if u.startswith(SCR_FIGHTS)})
        evs = sb.events(comps)
        print("theScore Bet: %d events" % len(evs))

        def club(G, key, written):
            """0 away, 1 home on the card, None for neither."""
            if G.men:
                return G.tie(written)
            if G.league == "nba":
                g = cards[G.gid]
                hit = [i for i, s in enumerate(("away", "home")) if whoname.same(written, g[s].get("full"))]
            else:
                a = abbr(G.league, written)
                hit = [i for i in (0, 1) if a and a == G.clubs[i]]
            return hit[0] if len(hit) == 1 else None

        try:
            spelled = json.load(open(os.path.join(D, "data", "nfl_people.json")))
        except (OSError, ValueError):
            spelled = {}

        def man(G, written):
            """A man to his side, or an NFL spelling on record ("<written>|<club>": id)."""
            i = G.tie(written)
            if i is None and G.league == "nfl":
                hit = [j for j in (0, 1) if G.pids[j] and str(spelled.get("%s|%s" % (bare(written), G.clubs[j]))) == G.pids[j]]
                i = hit[0] if len(hit) == 1 else None
            return i

        def lg_of(e):
            return next((lg for lg, c in SCR_COMP.items() if c == e["comp"]), "ufc")
        want, tied, untied = {}, {}, []
        for key, G in board.items():
            m = BOOK_MAP[G.league]
            heads = {d for v in m["markets"].values() for d in (v.get("scr") or {}).get("drawer") or []}
            hit = by_id.get(key)
            if hit not in evs:
                hit = None
                near = {i: e for i, e in evs.items() if lg_of(e) == G.league
                        and abs((e["start"] - G.when).total_seconds()) <= (36 if G.men else 6) * 3600}
                for i, e in near.items():
                    two = re.split(r"\s+(?:@|vs\.?)\s+", e["name"])
                    if len(two) == 2 and {club(G, key, two[0]), club(G, key, two[1])} == {0, 1}:
                        hit = i
                        break
                if not hit:
                    untied.append("%s %s (theScore Bet at that hour: %s)" % (G.league, "@".join(G.clubs) if G.clubs else " v ".join(map(str, G.men)),
                                                                            "; ".join(e["name"] for e in near.values()) or "none"))
                    continue
            want[hit] = (evs[hit]["url"], set(m["scr_tabs"]), heads)
            tied[hit] = (key, G)
        got = sb.markets(want)
        scr, raw, per, odd, strange = {}, {}, {}, set(), set()
        for ev, ms in got.items():
            key, G = tied[ev]
            spec = [(k, v["scr"]) for k, v in BOOK_MAP[G.league]["markets"].items() if v.get("scr")]
            rows = raw.setdefault(G.gid, []) if G.league == "nba" else []
            ms.sort(key=lambda m: m.get("type") == "TOTAL")      # the ladders first, then the over/unders for what they lack
            for m in ms:
                if m.get("status") != "OPEN":
                    continue
                name = bare(m.get("name"))
                for k, sp in spec:
                    who = None
                    if sp["market"].startswith("<man>"):
                        tail = sp["market"][5:]
                        if not name.endswith(tail):
                            continue
                        who = bare(name[:-len(tail)])
                    elif name != sp["market"]:
                        continue
                    sels = [(x, scr_cell(x)) for x in m.get("selections") or []]
                    cells = []
                    if sp["pick"] in ("side", "men"):
                        # a third way (a draw) is another bet than the board's two
                        if len(sels) != 2:
                            continue
                        f = (lambda w: club(G, key, w)) if sp["pick"] == "side" else (lambda w: man(G, w))
                        at = [f((x.get("participant") or {}).get("fullName") if sp["pick"] == "side" and x.get("participant")
                                else bare((x.get("name") or {}).get("fullName"))) for x, _ in sels]
                        if set(at) != {0, 1}:
                            odd.add("%s %s" % (name, [(x.get("name") or {}).get("fullName") for x, _ in sels]))
                            continue
                        cells = [(i, None, c) for i, (_, c) in zip(at, sels)]
                        if k == "ml":
                            rows += [["", "ml", ("away", "home")[i], c[1]] for i, _, c in cells if c]
                    else:
                        i = man(G, who)
                        if i is None and k == "ptd":
                            strange.add("%s %s: %s" % (G.league, "@".join(G.clubs), who))
                        for x, c in sels:
                            sn = bare((x.get("name") or {}).get("cleanName"))
                            r = None
                            if sp["pick"] == "yes":
                                if sn != "Yes":
                                    continue
                            elif m.get("type") == "TOTAL":
                                ln = (x.get("points") or {}).get("decimalPoints")
                                if x.get("type") != "OVER" or ln is None or float(ln) * 2 % 2 != 1:
                                    continue        # a whole line can push: not the rung's bet
                                r = int(float(ln) + 0.5)
                            else:
                                q = re.match(r"^(\d+)\+$", sn)
                                if not q:
                                    continue
                                r = int(q.group(1))
                            if c:
                                if [1 for w in rows if w[:3] == [i or "?" + who, k, str(r or "")]]:
                                    continue
                                rows.append([i or "?" + who, k, str(r or ""), c[1]])
                                if i is not None:
                                    cells.append((i, r, c))
                    for i, r, c in cells:
                        oid = G.legs.get((k, i, r))
                        if oid and c and oid not in scr:
                            scr[oid] = c
                            per[G.league] = per.get(G.league, 0) + 1
        for u in untied:
            print("BOOKS untied: " + u)
        for u in sorted(odd):
            print("BOOKS theScore Bet, sides not the card's two: " + u)
        for u in sorted(strange):
            print("BOOKS theScore Bet, passer not one of the card's two: " + u)
        print("theScore Bet: %d legs mapped across %d games and bouts (%s), %d asks, %d refused"
              % (len(scr), len(tied), ", ".join("%s %d" % x for x in sorted(per.items())) or "none", sb.asked, sb.bad))
        return scr, raw
    finally:
        sb.close()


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


# --------------------------------------------------------------- NBA ----
# Caesars' player markets, "<man> - <kind>", each rung "25+"; the over/
# unders ("<man> - Total Points", a line and Over/Under) and the game-wide
# ones (double-double, triple-double, top scorer, most rebounds ...) are
# read too, for the archive. Tabs past the event's own (Popular) hold the
# rest: steals, blocks, the combos, the first quarter.
NBA_CARDS = os.path.join(D, "site", "nba_cards.json")
NBA_PEOPLE = os.path.join(D, "data", "nba_people.json")
CZ_NBA_TABS = ("Points", "Rebounds", "Assists", "3pt", "Combos", "Defense")
CZ_NBA_KIND = {"Points": "pts", "Rebounds": "reb", "Assists": "ast", "Threes Made": "tpm",
               "Points + Assists + Rebounds": "pra", "Points + Rebounds": "pr", "Points + Assists": "pa",
               "Rebounds + Assists": "ra", "Steals": "stl", "Blocks": "blk", "Blocks + Steals": "bs"}
CZ_NBA_YES = {"Player to Score a Double Double": "dd", "Player to Score a Triple Double": "td"}


def nba_cards():
    try:
        return json.load(open(NBA_CARDS)).get("games") or {}
    except (OSError, ValueError):
        return {}


def nba_ids(cards):
    """Every DraftKings selection on the NBA cards."""
    out = set()

    def walk(y):
        if isinstance(y, dict):
            for v in y.values():
                walk(v)
        elif isinstance(y, list):
            for v in y:
                walk(v)
        elif isinstance(y, str) and len(y) > 6 and y[:1] == "0" and not y.startswith("0."):
            out.add(y)
    for g in cards.values():
        walk(g.get("ml"))
        walk(g.get("h2h"))
        walk(g.get("combo"))
        for side in ("away", "home"):
            for p in (g.get("players") or {}).get(side) or []:
                walk(p.get("dk"))
    return out


class NbaGame:
    """One NBA game's two sides, for tying a book's written man to ESPN's id:
       within his own club, by whoname.key() or a recorded spelling in
       data/nba_people.json ("<written>|<club>": "<ESPN id>"); where a key
       fits two men, neither takes it."""

    def __init__(self, gid, g, people):
        self.gid, self.g, self.people = gid, g, people
        self.by = {}
        for side in ("away", "home"):
            for p in (g.get("players") or {}).get(side) or []:
                self.by.setdefault((side, whoname.key(p["name"])), []).append(p)
        self.pid = {p["id"]: p for side in ("away", "home") for p in (g.get("players") or {}).get(side) or []}

    def side_of(self, club):
        """Caesars' club name ("Boston Celtics") to the card's side, by ESPN's
           own full name for the same club -- the game is already tied by id."""
        k = whoname.key(club)
        for side in ("away", "home"):
            if k and k == whoname.key(self.g[side].get("full")):
                return side
        return None

    def man(self, written, side=None):
        w = bare(written)
        sides = (side,) if side else ("away", "home")
        hit = []
        for s_ in sides:
            pin = self.people.get("%s|%s" % (w, self.g[s_]["ab"]))
            if pin and str(pin) in self.pid:
                return self.pid[str(pin)]
            hit += self.by.get((s_, whoname.key(w)), [])
        return hit[0] if len(hit) == 1 else None


def nba_tie(cards, cz_evs, oc_rows):
    """{espn game: caesars event}: by id first -- the Oddschecker row that
       carries DraftKings' event (the card's own) and Caesars' on the same
       line -- then by the two clubs' full names at the same hour."""
    dk2g = {str(g.get("dk")): gid for gid, g in cards.items() if g.get("dk")}
    out = {}
    for r in oc_rows:
        gid = dk2g.get(r["dkev"])
        if gid and r["czev"]:
            out.setdefault(gid, r["czev"])
    ids = {e["id"] for e in cz_evs}
    out = {k: v for k, v in out.items() if v in ids}
    for gid, g in cards.items():
        if gid in out:
            continue
        kick = T(g["when"])
        for e in cz_evs:
            a, h = split_name(e)
            if abs((T(e["startTime"]) - kick).total_seconds()) <= 6 * 3600 and \
                    whoname.same(a, g["away"].get("full")) and whoname.same(h, g["home"].get("full")):
                out[gid] = e["id"]
                break
    return out


def nba_caesars(cz, cards, people, oc_rows, czr, czrev, held, untied):
    """The NBA at Caesars: each board leg to its Caesars selection (czr),
       and every player price Caesars posts, per game (returned)."""
    evs = [e for e in events(cz, "basketball") if e.get("_comp") == "NBA"]
    print("Caesars: %d NBA events" % len(evs))
    tie = nba_tie(cards, evs, oc_rows)
    raw = {}
    for gid, g in cards.items():
        try:
            if T(g["when"]) <= NOW - dt.timedelta(hours=1) or T(g["when"]) > HORIZON:
                continue
        except (KeyError, ValueError):
            continue
        ev = tie.get(gid)
        if not ev:
            untied.append("nba %s %s@%s (Caesars has not posted it)" % (gid, g["away"]["ab"], g["home"]["ab"]))
            continue
        czrev[gid] = ev
        G = NbaGame(gid, g, people)
        ms = markets(cz.get("v4/events/%s" % ev))
        for tab in CZ_NBA_TABS:
            ms += markets(cz.get("v4/events/%s/tabs/%s" % (ev, tab)))
        seen, rows, legs, n = set(), [], [], 0
        for m in ms:
            if m.get("id") in seen:
                continue
            seen.add(m.get("id"))
            mn = bare(m["name"])
            sels = [x for x in m.get("selections") or [] if x.get("active", True)]
            if mn == "Money Line":
                for x in sels:
                    side = x.get("type") if x.get("type") in ("away", "home") else None
                    if side:
                        rows.append(["", "ml", side, american((x.get("price") or {}).get("a"))])
                        oid = ((g.get("ml") or {}).get(side) or [None, None])[1]
                        legs.append((oid, x))
                continue
            if " - " in mn:
                who, kind = mn.split(" - ", 1)
                side = G.side_of((m.get("metadata") or {}).get("teamName") or "")
                p = G.man(who, side)
                key = p["id"] if p else "?" + who
                k = CZ_NBA_KIND.get(kind)
                for x in sels:
                    sn = bare(x["name"])
                    am = american((x.get("price") or {}).get("a"))
                    r = re.match(r"^(\d+)\+$", sn)
                    if k and r:
                        rows.append([key, k, r.group(1), am])
                        if p:
                            legs.append((((p.get("dk") or {}).get(k) or {}).get(r.group(1), [None, None])[1], x))
                    else:
                        # over/under and the first quarter: kept as Caesars writes it
                        ln = m.get("line")
                        rows.append([key, kind + (" " + str(ln) if ln is not None else ""), sn, am])
                continue
            yes = CZ_NBA_YES.get(mn)
            if not yes and not mn.startswith(("Top Scorer", "Most ")):
                continue        # the game's own lines (spread, total, dunks ...): not a player's price
            for x in sels:
                sn = bare(x["name"])
                side = x.get("type") if x.get("type") in ("away", "home") else None
                p = G.man(sn, side)
                key = p["id"] if p else "?" + sn
                am = american((x.get("price") or {}).get("a"))
                rows.append([key, yes or mn, "", am])
                if yes and p:
                    legs.append((((p.get("dk") or {}).get(yes) or [None, None])[1], x))
        for oid, x in legs:
            if oid and x.get("active", True):
                czr[oid] = [x["id"], american((x.get("price") or {}).get("a"))]
                n += 1
        raw[gid] = rows
        held[gid] = "nba %s@%s %d legs, %d prices" % (g["away"]["ab"], g["home"]["ab"], n, len(rows))
    return raw


def scorebet_read(board, abbr, cards, bp_offs):
    """scorebet() in a browser of its own; empty, and said, if it fails."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            return scorebet(p, board, abbr, cards, bp_offs)
    except Exception as e:
        print("BOOKS: theScore Bet reader failed: %r" % e)
        return {}, {}


# One book's refresh from the Leagues page (site/functions/bookask.js ->
# .github/workflows/books.yml): only that book, only the slip's legs it is
# missing, through the same reader and market map, laid over the books.json
# the site holds. Nothing else in the file moves.
ASK_BOOK = sys.argv[sys.argv.index("--book") + 1] if "--book" in sys.argv else None
ASK_LEGS = [x for x in (sys.argv[sys.argv.index("--legs") + 1] if "--legs" in sys.argv else "").split(",") if x]


def ask_one(pr, games, fights, cards, person, pins, people, abbr):
    if ASK_BOOK not in ("fan", "czr", "scr"):
        print("books --book: fan, czr or scr, not %r" % ASK_BOOK)
        return
    try:
        out = json.load(open(OUT))
    except (OSError, ValueError):
        out = {"czr": {}, "czrev": {}, "fan": {}, "scr": {}, "state": STATE}
    want = [x for x in ASK_LEGS if x not in (out.get(ASK_BOOK) or {})]
    if not want:
        print("books --book %s: every leg asked for is already held" % ASK_BOOK)
        return
    board = board_games(pr, games, fights, cards, person, pins, people)
    if ASK_BOOK == "scr":
        # only the games those legs are in
        board = {k: G for k, G in board.items() if set(G.legs.values()) & set(want)}
        got = scorebet_read(board, abbr, cards, None)[0]
    else:
        bp_fan, bp_czr = bettingpros(set(want), board)
        got = {"fan": bp_fan, "czr": bp_czr}[ASK_BOOK]
    found = {x: got[x] for x in want if x in got}
    if len(found) < len(want) and ASK_BOOK != "scr":
        # Oddschecker answers some runners and not others: asked, never relied on
        try:
            oc_fan, oc_czr, _ = oddschecker(set(want))
            oc = {"fan": oc_fan, "czr": oc_czr}[ASK_BOOK]
            for x in want:
                if x not in found and x in oc:
                    found[x] = oc[x]
        except Exception as e:
            print("books --book: Oddschecker failed: %r" % e)
    for x in want:
        print("  %s %s %s" % (ASK_BOOK, "found" if x in found else "still missing", x))
    if not found or DRY:
        return
    out.setdefault(ASK_BOOK, {}).update(found)
    out["at"] = NOW.strftime("%Y-%m-%dT%H:%MZ")
    with open(OUT, "w") as fh:
        json.dump(out, fh, separators=(",", ":"), sort_keys=True)
    print("wrote site/books.json: %d of %d legs found at %s" % (len(found), len(want), ASK_BOOK))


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
    # every man DraftKings prices, the card's five and the rest, so the other books' prices on a man off
    # the card are tied and kept too (build/nba_men.py; Dec 24, 2026)
    import nba_men
    cards = {gid: g for gid, g in nba_men.with_bench(nba_cards()).items()
             if NOW - dt.timedelta(hours=1) < T(g["when"]) <= HORIZON}
    try:
        people = json.load(open(NBA_PEOPLE))
    except (OSError, ValueError):
        people = {}

    def abbr(league, name):
        if league == "ncaaf":
            return cfb.get(name) or club.get(name)
        return club.get(name) or cfb.get(name)
    if ASK_BOOK:
        return ask_one(pr, games, fights, cards, person, pins, people, abbr)
    slug = lambda n: re.sub(r"[^a-z0-9]+", "-", whoname.key(n)).strip("-")
    fan, oc_czr, oc_nba = oddschecker(board_ids(pr) | nba_ids(cards),
                                      [OC_NBA + "%s-at-%s" % (slug(g["away"]["full"]), slug(g["home"]["full"])) for g in cards.values()])
    global NBA_RAW
    NBA_RAW = {"czr": {}, "scr": {}, "oc": oc_nba}
    try:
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
                if cards:
                    NBA_RAW["czr"] = nba_caesars(cz, cards, people, oc_nba, czr, czrev, held, untied)
                print("Caesars: %d asks, %d refused" % (cz.asked, cz.bad))
            finally:
                cz.close()
    except Exception as e:  # the Oddschecker legs still go out
        print("BOOKS: Caesars reader failed: %r" % e)
    for k, v in oc_czr.items():
        czr.setdefault(k, v)
    board, bp_got = board_games(pr, games, fights, cards, person, pins, people), None
    try:
        bp_got = bp_fetch()
        bp_fan, bp_czr = bettingpros(board_ids(pr) | nba_ids(cards), board, bp_got)
    except Exception as e:
        print("BOOKS: BettingPros reader failed: %r" % e)
        bp_fan, bp_czr = {}, {}
    for k, v in bp_czr.items():
        czr.setdefault(k, v)
    for k, v in bp_fan.items():
        fan.setdefault(k, v)
    scr, NBA_RAW["scr"] = scorebet_read(board, abbr, cards, (bp_got or (None, None))[1])

    for v in held.values():
        print("  " + v)
    for u in untied:
        print("BOOKS untied: " + u)
    for u in sorted(set(unmatched)):
        print("BOOKS passer not one of the card's two: " + u)
    print("Caesars: %d legs mapped across %d games and bouts" % (len(czr), len(czrev)))
    print("Fanatics: %d legs mapped" % len(fan))
    # every NBA player price at the four books, kept before tip for the
    # backtests (build/nba_prices.py: data/nba_prices/<game>.json)
    if cards and not DRY:
        try:
            import nba_prices
            nba_prices.keep(cards, NBA_RAW, people, NbaGame, NOW)
        except Exception as e:
            print("BOOKS: NBA prices not kept: %r" % e)
    if (games or fights or cards) and not czr and not fan and not scr:
        print("BOOKS: nothing mapped at any book -- the old file is kept")
        return
    out = {"at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "state": STATE, "czr": czr, "czrev": czrev, "fan": fan, "scr": scr}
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
