"""Every NFL man's last five games, for the ticket: what he did in each, and
   what DraftKings priced it at (Dec 31, 2026).

   Three kinds of file, each small and each written only when it changed:

     data/nfl_form/stats.json      a man's season, a game a line, off ESPN's
                                   gamelog, by ESPN id. Read again only when
                                   his club has a new final (and once more
                                   three days on, when the league has made its
                                   corrections).
     data/nfl_lines/<game>.json    a finished game's DraftKings prices as they
                                   stood at kickoff, by ESPN id: {"td": {id:
                                   odds}, "rush" / "rec" / "recy" / "ptd":
                                   {id: {number: odds}}}, and "x", the
                                   touchdowns ESPN's gamelog leaves out and
                                   DraftKings pays: a return, a loose ball,
                                   and ("q<id>") one a passer caught. Written
                                   once.
     site/nfl5/<game>.json         what the ticket draws for a game still to
                                   kick, loaded when its page opens: {"men":
                                   {<nfl_cards.json key>: {"n": games, "v":
                                   {stat: season total}, "g": [[opponent,
                                   {stat: count}, {market: {number: odds}}],
                                   ... five, oldest first]}}}

   Where a kickoff price comes from, in order:
     1. our own: nfl_cards.json keeps a game whole for 36 hours after it
        kicks, as it was last read before the kick, and site/prices/<game>.json
        holds the two passers' touchdowns the same way
     2. a game from before we kept them: BettingPros' archive for the anytime
        touchdown (market 78, book 12), and Action Network's for the ladders
        and any touchdown BettingPros lacks (books 68, 1963 and 1534). All
        four are DraftKings: no other book's price is ever written here.

   A man is tied by id: BettingPros' through DynastyProcess' public id table,
   Action Network's to the one man of that game's box score, or of the two
   clubs' cards, his full name answers to (whoname.key). data/nfl_people.json
   holds the ones that need saying: {"an:<their id>": "<ESPN id>"}. One nobody
   answers to is left out: his bars stand with no price in them.

   Nothing here can hurt a card. A read that fails leaves the file it would
   have written as it was, a run stops itself at LIMIT seconds with what it
   has, and the exit is always clean.

       python3 build/nfl_last5.py            read and write
       python3 build/nfl_last5.py --dry      read and say, write nothing
       python3 build/nfl_last5.py --all      every finished game this season,
                                             with no time limit (the one-off)
"""
import csv
import datetime as dt
import io
import json
import math
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pagefile
import whoname

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARDS = os.path.join(D, "site", "nfl_cards.json")
PEOPLE = os.path.join(D, "data", "nfl_people.json")
STATS = os.path.join(D, "data", "nfl_form", "stats.json")
LINES = os.path.join(D, "data", "nfl_lines")
OUT = os.path.join(D, "site", "nfl5")
DRY = "--dry" in sys.argv
ALL = "--all" in sys.argv
NOW = dt.datetime.now(dt.timezone.utc)
T0 = time.time()
LIMIT = 10 ** 6 if ALL else 150
BACK = dt.timedelta(days=400 if ALL else 12)     # a finished game with no file is looked for this far back
GAMELOG = "https://site.web.api.espn.com/apis/common/v3/sports/football/nfl/athletes/%s/gamelog"
SUMMARY = "https://site.web.api.espn.com/apis/site/v2/sports/football/nfl/summary?event=%s"
BP = "https://api.bettingpros.com/v3/"
BPKEY = {"x-api-key": "CHi8Hy5CEE4khd46XNYL23dCFX96oUdw6qOt1Dnh"}   # BettingPros' own public site key
IDS = "https://raw.githubusercontent.com/dynastyprocess/data/master/files/db_playerids.csv"
AN = "https://api.actionnetwork.com/web/v2/scoreboard/nfl/markets?week=%d&season=%d&seasonType=reg&bookIds=68,1963,1534&customPickTypes=core_bet_type_%s"
ANBOOK = {68: 0, 1963: 1, 1534: 2}
CLUB = {"JAC": "JAX", "WAS": "WSH", "LA": "LAR"}
# Action Network's own names for DraftKings' numbers. It keeps none at 10, 15,
# 30 or 120 yards.
AN_RUSH = {25: 1014, 40: 1015, 50: 1016, 60: 1017, 70: 1018, 80: 1019, 90: 1020, 100: 1021, 110: 1022, 20: 1103}
AN_RECY = {25: 1023, 40: 1024, 50: 1025, 60: 1026, 70: 1027, 80: 1028, 90: 1029, 100: 1030, 110: 1031, 125: 1032, 150: 1033, 75: 1075}
AN_REC = {2: 1038, 3: 1039, 4: 1040, 5: 1041, 6: 1042, 7: 1043, 8: 1044, 9: 1056, 10: 1057}
AN_PTD = {1: 1034, 2: 1035, 3: 1036, 4: 1037}
SLUGS = ([("td", 1, "62_anytime_touchdown_scorer")] +
         [("rush", n, "528_%d_player_rushing_yards_milestones_%d_or_more" % (i, n)) for n, i in AN_RUSH.items()] +
         [("recy", n, "530_%d_player_receiving_yards_milestones_%d_or_more" % (i, n)) for n, i in AN_RECY.items()] +
         [("rec", n, "532_%d_player_receptions_milestones_%d_or_more" % (i, n)) for n, i in AN_REC.items()] +
         [("ptd", n, "524_%d_player_passing_touchdowns_milestones_%d_or_more" % (i, n)) for n, i in AN_PTD.items()] +
         # the man's own over/under line, which is a number of its own (47.5 is 48+)
         [("rush", 0, "12_rushing_yards"), ("rec", 0, "15_receptions"), ("recy", 0, "16_receiving_yards"), ("ptd", 0, "11_passing_tds")])
LADDERS = ("ptd", "rush", "rec", "recy")
# a man's game as it is kept: the order of the numbers in a line of stats.json
KEYS = ("ptd", "pyd", "car", "rush", "rec", "recy", "tgt", "td")


def left():
    return LIMIT - (time.time() - T0)


def get(url, headers=None, tries=3):
    for i in range(tries):
        if left() < 5:
            return None
        try:
            r = rq.get(url, headers=headers or {}, impersonate="chrome124", timeout=30)
            if r.status_code == 200:
                return r
            if r.status_code in (403, 404):
                return None
        except Exception:
            pass
        time.sleep(1.5 * (i + 1))
    return None


def getj(url, headers=None):
    r = get(url, headers)
    try:
        return r.json() if r else None
    except ValueError:
        return None


def load(path, other):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return other


def save(path, body):
    """Written whole or not at all, and only when it changed."""
    try:
        if open(path).read() == body:
            return False
    except OSError:
        pass
    if not DRY:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path + ".tmp", "w").write(body)
        os.replace(path + ".tmp", path)
    return True


def dumps(o):
    return json.dumps(o, separators=(",", ":"), ensure_ascii=False, sort_keys=True)


def T(x):
    return dt.datetime.fromisoformat(str(x).replace("Z", "+00:00").replace(".000+", "+").replace(" ", "T"))


def odds(o):
    """The price as the board writes it down: +120, -110."""
    try:
        n = int(str(o).replace("\u2212", "-").replace("+", ""))
    except ValueError:
        return None
    return None if abs(n) < 100 else ("+%d" % n if n > 0 else str(n))


# ---------------------------------------------------------- the season ----
def season():
    """The NFL's rows with two clubs named: [week, id, kick, away, home, passers]"""
    s = pagefile.read()
    rows = json.loads(re.search(r"var SCHED = (\[\[.*?\]\]);", s, re.S).group(1))
    return [{"wk": g[0], "id": str(g[1]), "k": T(g[2]), "ab": (g[3], g[4]), "q": (str(g[6]), str(g[8]))}
            for g in rows if g[3] != "TBD" and g[4] != "TBD"]


def done(g):
    return g["k"] < NOW and os.path.exists(os.path.join(D, "site", "final", g["id"] + ".json"))


def year(when):
    return when.year if when.month >= 3 else when.year - 1


# --------------------------------------------------- what a man has done ---
def gamelog(pid):
    """His season off ESPN: [[game, "@DAL", ptd, pyd, ...], ...] oldest first;
       None when ESPN did not answer."""
    d = getj(GAMELOG % pid)
    if d is None:
        return None
    names, ev, out = d.get("names") or [], d.get("events") or {}, {}
    if not isinstance(ev, dict):
        return []
    for t in d.get("seasonTypes") or []:
        nm = t.get("displayName") or ""
        if not nm.startswith(str(year(NOW))) or not re.search("Regular|Post", nm):
            continue
        for c in t.get("categories") or []:
            for x in c.get("events") or []:
                e = ev.get(str(x.get("eventId")))
                if not e or not e.get("gameResult"):
                    continue
                z = dict(zip(names, x.get("stats") or []))

                def n(k):
                    try:
                        return int(float(str(z.get(k, 0)).replace(",", "")))
                    except ValueError:
                        return 0
                out[str(x["eventId"])] = [e.get("gameDate") or "", ("@" if e.get("atVs") == "@" else "") + str((e.get("opponent") or {}).get("abbreviation") or ""),
                                          n("passingTouchdowns"), n("passingYards"), n("rushingAttempts"), n("rushingYards"),
                                          n("receptions"), n("receivingYards"), n("receivingTargets"), n("rushingTouchdowns") + n("receivingTouchdowns")]
    return [[k] + v[1:] for k, v in sorted(out.items(), key=lambda kv: kv[1][0])]


def read_stats(cards, sched):
    """stats.json brought up to date for every man on a card still to kick."""
    S = load(STATS, {})
    last = {}
    for g in sched:
        if done(g):
            for ab in g["ab"]:
                if ab not in last or last[ab]["k"] < g["k"]:
                    last[ab] = g
    byid = {g["id"]: g for g in sched}
    want = {}
    for eid, c in cards.items():
        g = byid.get(eid)
        if not g or g["k"] <= NOW:
            continue
        for k, p in c["men"].items():
            if k.isdigit() and p.get("i") != "Out":
                l = last.get(g["ab"][p["s"]])
                mark = "%s|%d" % (l["id"], NOW > l["k"] + dt.timedelta(hours=72)) if l else ""
                if (S.get(k) or {}).get("at") != mark:
                    want[k] = (mark, l)
    fail = 0
    with ThreadPoolExecutor(8) as ex:
        for k, got in zip(want, ex.map(gamelog, list(want))):
            if got is None:
                fail += 1
                continue
            mark, l = want[k]
            # ESPN has not written the game up yet: asked again next time
            fresh = not l or any(x[0] == l["id"] for x in got) or NOW > l["k"] + dt.timedelta(hours=20)
            S[k] = {"at": mark if fresh else (S.get(k) or {}).get("at", ""), "g": got}
    if want:
        save(STATS, "{\n" + ",\n".join('"%s":%s' % (k, dumps(S[k])) for k in sorted(S, key=int)) + "\n}\n")
    print("nfl_last5: %d men's games read off ESPN, %d did not answer, %d on file" % (len(want) - fail, fail, len(S)))
    return S


# ------------------------------------------- what DraftKings had him at ---
def box(eid):
    """The game's men off its box score, {id: name}, and the touchdowns ESPN's
       gamelog does not carry ("x"): a kick or a punt back, an interception, a
       fumble. The same count the live card makes (otherTd in the page)."""
    d = getj(SUMMARY % eid)
    if not d:
        return None, None
    men, st = {}, {}
    for t in (d.get("boxscore") or {}).get("players") or []:
        for c in t.get("statistics") or []:
            i = (c.get("labels") or []).index("TD") if "TD" in (c.get("labels") or []) else None
            for a in c.get("athletes") or []:
                pid = str((a.get("athlete") or {}).get("id") or "")
                men[pid] = (a.get("athlete") or {}).get("displayName") or ""
                if i is not None and i < len(a.get("stats") or []):
                    try:
                        st.setdefault(pid, {})[c.get("name")] = int(a["stats"][i])
                    except ValueError:
                        pass
    if not men:
        return None, None
    loose = {}
    for p in d.get("scoringPlays") or []:
        t = str(p.get("text") or "")
        if "SAFETY" in t:
            continue
        for m in re.finditer(r"(?:-?\d+\s+Yds?\s+)?(?:Fumble (?:Recovery|Return)|Return of Blocked)\b", t, re.I):
            before = " " + whoname.key(re.sub(r"\b(Jr|Sr|II|III|IV)\b\.?", "", t[:m.start()]))
            for pid, nm in men.items():
                if before.endswith(" " + whoname.key(nm)):
                    loose[pid] = loose.get(pid, 0) + 1
                    break
    x = {}
    for pid in men:
        s = st.get(pid) or {}
        n = max(s.get("defensive", 0), sum(s.get(k, 0) for k in ("kickReturns", "puntReturns", "interceptions")) + loose.get(pid, 0))
        if n:
            x[pid] = n
    # ESPN's log of a passer has no receiving columns, so a touchdown he
    # caught is written down here
    for pid, s in st.items():
        if "passing" in s and s.get("receiving"):
            x["q" + pid] = s["receiving"]
    return men, x


def own_lines(c, g):
    """Our own prices as the game kicked, off a card nfl_cards.py still holds whole."""
    L = {"td": {}, "ptd": {}, "rush": {}, "rec": {}, "recy": {}}
    for k, p in c["men"].items():
        if not k.isdigit():
            continue
        if (p.get("atd") or [None])[0]:
            L["td"][k] = odds(p["atd"][0])
        for m in ("rush", "rec", "recy"):
            for n, s in (p.get(m) or {}).items():
                if s and s[0]:
                    L[m].setdefault(k, {})[n] = odds(s[0])
    pr = load(os.path.join(D, "site", "prices", g["id"] + ".json"), {}).get("props") or {}
    for i in (0, 1):
        for n, s in enumerate((pr.get("ptd") or [[], []])[i] or [], 1):
            if s and s[0] and g["q"][i].isdigit():
                L["ptd"].setdefault(g["q"][i], {})[str(n)] = odds(s[0])
        a = ((pr.get("atd") or [[], []])[i] or [None])[0]
        if a and a[0] and g["q"][i].isdigit():
            L["td"].setdefault(g["q"][i], odds(a[0]))
    return L


BPIDS = {}


def bp_ids():
    if not BPIDS:
        r = get(IDS)
        for row in csv.DictReader(io.StringIO(r.content.decode() if r else "")):
            try:
                BPIDS[str(int(float(row["fantasypros_id"])))] = str(int(float(row["espn_id"])))
            except (KeyError, ValueError):
                pass
    return BPIDS


def bp_events(wk, yr):
    d = getj(BP + "events?sport=NFL&week=%d&season=%d" % (wk, yr), BPKEY)
    return (d or {}).get("events") or []


def bp_td(ev, g, names):
    """{ESPN id: DraftKings' anytime touchdown price at the kick} for one game."""
    out, pg, ids = {}, 1, bp_ids()
    while pg:
        d = getj(BP + "offers?sport=NFL&market_id=78&event_id=%s&location=MD&limit=50&page=%d" % (ev["id"], pg), BPKEY)
        if d is None:
            return None
        for o in d.get("offers") or []:
            P = {str(p.get("id")): p for p in o.get("participants") or []}
            for sel in o.get("selections") or []:
                if str(sel.get("selection") or sel.get("label") or "yes").lower() in ("no", "under"):
                    continue
                fp = str(sel.get("participant") or (list(P) if len(P) == 1 else [""])[0])
                pid = ids.get(fp) or one(names, (P.get(fp) or {}).get("name"))
                if not pid:
                    continue
                for b in sel.get("books") or []:
                    if b.get("id") != 12:
                        continue
                    # the line as the book closed it; one moved after the kick is a live price
                    ln = [l for l in b.get("lines") or [] if l.get("cost") and (not l.get("updated") or
                          T(l["updated"]).replace(tzinfo=dt.timezone.utc) <= g["k"] + dt.timedelta(minutes=15))]
                    if ln:
                        c = max(ln, key=lambda l: l.get("updated") or "")["cost"]
                        if c > -1000:
                            out[pid] = odds(c)
        pg = pg + 1 if pg < int((d.get("_pagination") or {}).get("total_pages") or 1) else 0
    return out


def flat(name):
    """whoname.key with its spaces out: A.J. is AJ."""
    return whoname.key(name).replace(" ", "")


def one(names, name):
    """The one man the full name answers to, or None."""
    hit = names.get(flat(name)) or set()
    return next(iter(hit)) if len(hit) == 1 else None


def an_week(wk, yr):
    """Action Network's DraftKings prices for a week:
       [(market, number, their man's id, his name, their game, odds, rank)], and
       their games {id: (kick, clubs)}; None when it did not answer."""
    rows, games, bad = [], {}, 0

    def ask(s):
        return s, getj(AN % (wk, yr, s[2]), {"accept": "application/json"})
    with ThreadPoolExecutor(6) as ex:
        for (m, n, _), d in ex.map(ask, SLUGS):
            if d is None:
                bad += 1
                continue
            pl = d.get("players") or {}
            pl = {p["id"]: p for p in (pl if isinstance(pl, list) else pl.values())}
            for g in d.get("games") or []:
                games[g["id"]] = (T(g["start_time"]), {CLUB.get(t.get("abbr"), t.get("abbr")) for t in (g.get("away_team") or {}, g.get("home_team") or {})})
            for b, y in (d.get("markets") or {}).items():
                for lines in ((y or {}).get("event") or {}).values():
                    for l in lines:
                        if l.get("is_live") or l.get("odds") is None or int(b) not in ANBOOK or (not n and l.get("side") != "over"):
                            continue
                        num = n or int(math.floor(float(l["value"])) + 1)
                        rows.append((m, num, str(l.get("player_id")), (pl.get(l.get("player_id")) or {}).get("full_name") or "",
                                     l.get("event_id") or l.get("game_id"), l["odds"], ANBOOK[int(b)] + (0 if n else 5)))
    if bad:
        print("nfl_last5: Action Network left %d of %d week %d lists unanswered" % (bad, len(SLUGS), wk))
    return (rows, games) if not bad else None


def read_lines(cards, sched, people):
    """A file for every finished game that has none."""
    todo = [g for g in sched if done(g) and g["k"] > NOW - BACK and not os.path.exists(os.path.join(LINES, g["id"] + ".json"))]
    # our own first; what is left goes to the archives, a week at a time
    weeks, made, short = {}, 0, set()
    for g in todo:
        c = cards.get(g["id"]) or {}
        men, x = box(g["id"])
        if men is None:
            continue
        if c.get("atd"):
            L = own_lines(c, g)
            L.update(x=x, src="own")
            made += save(os.path.join(LINES, g["id"] + ".json"), dumps(L))
        else:
            weeks.setdefault(g["wk"], []).append((g, men, x))
    now = {}                                       # every man on a card now, by club: (name, id)
    for eid, c in cards.items():
        g = next((g for g in sched if g["id"] == eid), None)
        for k, p in c["men"].items():
            if g and k.isdigit():
                now.setdefault(g["ab"][p["s"]], []).append((p["n"], k))
    tied = {k[3:]: v for k, v in people.items() if k.startswith("an:")}
    lost, rungs = {}, 0
    for wk in sorted(weeks, reverse=True):
        if left() < 60 or wk > 18:                 # the archive files the regular season only
            continue
        yr = year(weeks[wk][0][0]["k"])
        a, ev = an_week(wk, yr), bp_events(wk, yr)
        if a is None:
            continue                               # whole or not at all: a later run asks again
        rows, games = a
        for g, men, x in weeks[wk]:
            names = {}
            for pid, nm in list(men.items()) + [(k, n) for n, k in now.get(g["ab"][0], []) + now.get(g["ab"][1], [])]:
                names.setdefault(flat(nm), set()).add(pid)
            e = next((e for e in ev if {CLUB.get(e[s], e[s]) for s in ("home", "visitor")} == set(g["ab"])), None)
            td = bp_td(e, g, names) if e else {}
            if td is None:
                continue
            L, rank = {"td": td, "ptd": {}, "rush": {}, "rec": {}, "recy": {}}, {}
            mine = {i for i, (k, abs_) in games.items() if abs_ == set(g["ab"]) and abs(k - g["k"]) < dt.timedelta(hours=30)}
            if not mine:
                print("nfl_last5: Action Network has no game for %s @ %s; asked again next time" % g["ab"])
                continue
            for m, n, aid, nm, gid, o, r in rows:
                if gid not in mine or not odds(o):
                    continue
                pid = tied.get(aid) or one(names, nm)
                if not pid:
                    lost.setdefault((aid, nm), set()).add(g["id"])
                    continue
                tied[aid] = pid
                if m == "td":
                    if pid not in td and o > -1000:
                        td[pid] = odds(o); short.add((g["id"], pid))
                elif rank.get((pid, m, n), 99) > r:
                    rank[(pid, m, n)] = r
                    L[m].setdefault(pid, {})[str(n)] = odds(o)
            L.update(x=x, src="archive")
            rungs += sum(len(v) for m in LADDERS for v in L[m].values())
            made += save(os.path.join(LINES, g["id"] + ".json"), dumps(L))
    lost = {k: v for k, v in lost.items() if k[0] not in tied}
    print("nfl_last5: %d finished games' prices kept of %d with none; off the archives, %d ladder prices and %d touchdown prices BettingPros lacks" % (made, len(todo), rungs, len(short)))
    if ALL and lost:
        print("   no ESPN man for: " + ", ".join("%s %s (%d)" % (a, n, len(v)) for (a, n), v in sorted(lost.items(), key=lambda kv: -len(kv[1]))))


# ---------------------------------------------------- what the page reads ---
def write_site(cards, sched, S):
    byid, lines, n, gaps, bars = {g["id"]: g for g in sched}, {}, 0, 0, 0

    def L(eid):
        if eid not in lines:
            lines[eid] = load(os.path.join(LINES, eid + ".json"), {})
        return lines[eid]
    for eid, c in cards.items():
        g = byid.get(eid)
        if not g or g["k"] <= NOW:
            continue                               # a game that has kicked keeps the file it had
        men = {}
        for k, p in c["men"].items():
            G = (S.get(k) or {}).get("g") or []
            if not G:
                continue
            tot, five = [0] * len(KEYS), []
            for i, x in enumerate(G):
                l = L(x[0])
                v = dict(zip(KEYS, x[2:]))
                v["td"] += (l.get("x") or {}).get(k, 0) + ((l.get("x") or {}).get("q" + k, 0) if p.get("p") == "QB" else 0)
                tot = [a + v[q] for a, q in zip(tot, KEYS)]
                if i < len(G) - 5:
                    continue
                o = {"td": {"1": l["td"][k]}} if (l.get("td") or {}).get(k) else {}
                for m in LADDERS:
                    if (l.get(m) or {}).get(k):
                        o[m] = l[m][k]
                bars += 1; gaps += "td" not in o
                five.append([x[1], {q: v[q] for q in ("td",) + (("ptd",) if p.get("p") == "QB" else ()) + ("rush", "rec", "recy")}, o])
            men[k] = {"n": len(G), "v": dict(zip(KEYS, tot)), "g": five}
        if men:
            n += save(os.path.join(OUT, eid + ".json"), dumps({"men": men}))
    # a game the cards have let go of takes its file with it
    for f in os.listdir(OUT) if os.path.isdir(OUT) else []:
        if f.endswith(".json") and f[:-5] not in cards and cards and not DRY:
            os.remove(os.path.join(OUT, f))
    print("nfl_last5: %d game files changed, %d bars, %d with no touchdown price" % (n, bars, gaps))


def main():
    cards = load(CARDS, {}).get("games") or {}
    people = load(PEOPLE, {})
    sched = season()
    ids = {g["id"] for g in sched}
    cards = {k: v for k, v in cards.items() if k in ids}
    # the lines before the stats: a new final's prices are in the bars the same run
    for step in (lambda: read_lines(cards, sched, people), lambda: write_site(cards, sched, read_stats(cards, sched))):
        try:
            step()
        except Exception as e:
            print("nfl_last5: stopped (%s: %s); what was on file stays" % (type(e).__name__, str(e)[:120]))


if __name__ == "__main__":
    main()
