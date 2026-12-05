"""The closing price, for a game the sweep did not read before it kicked.

   fill_week.py asks DraftKings for a game only while it is still to kick. A
   game that kicks before a sweep reaches it -- the Friday title games of
   Dec 4, 2026, whose rows were fixed after three of them had started -- was
   left with every cell a dash, and "they kicked before DraftKings could be
   read" is not an answer (Jose, Dec 4, 2026).

   This fills only the slots that are still empty, never over a price the
   board holds, for every football game on the page from 36 hours back to
   the next 8 days, in this order:

   1. The board's own last read. site/prices/<id>.json is written from
      prices.json on every write and is never pruned, so a game the merge
      or a later run dropped from prices.json still has the numbers the
      board read before kickoff (NDSU v UNM, Dec 4, 2026: lost from
      prices.json by a sweep's merge, still whole in its own file).
   2. BettingPros' public odds feed, book 12 = DraftKings. Each line keeps
      the price it stood at when the book stopped taking it, so a game that
      has kicked still reads its DraftKings close: moneyline, anytime
      touchdown, and passing touchdowns where DraftKings posted them. It is
      free and answers a plain request (the key is the one bettingpros.com
      serves its own pages with).

   A BettingPros game is tied to a card by the clock and by the card's two
   passers, never by how a club is written: it must start within 45 minutes
   of the card's kick and name both passers (whoname.key: suffix, accent and
   full stop taken out). A side is the passer's own club as BettingPros
   files him, so a neutral site that lists the clubs the other way round
   still lands each price on the right man.

   Writes site/prices.json (through prices.write, which splits the per-event
   files). No oid comes with a BettingPros price: the cell shows the price,
   and the slip opens DraftKings without a preselected leg.

   Usage:  python3 close_prices.py          (writes)
           python3 close_prices.py --dry
"""
import datetime as dt
import json
import os
import re
import sys

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
import pagefile
import prices as pricefile
import whoname

DRY = "--dry" in sys.argv
NOW = dt.datetime.now(dt.timezone.utc)
BACK = dt.timedelta(hours=36)
AHEAD = dt.timedelta(days=8)
BP = "https://api.bettingpros.com/v3"
BPKEY = {"x-api-key": "CHi8Hy5CEE4khd46XNYL23dCFX96oUdw6qOt1Dnh"}
DK = 12
# BettingPros' market ids per sport: moneyline, anytime touchdown, passing touchdowns
MARKETS = {"NFL": {"ml": 1, "atd": 78, "ptd": 102},
           "NCAAF": {"ml": 198, "atd": 446, "ptd": 441}}
SHELF = {"SCHED": "NFL", "CFB": "NCAAF"}
ML_AT = {"SCHED": 9, "CFB": 10}


def T(x):
    return dt.datetime.fromisoformat(str(x).replace("Z", "+00:00").replace(" ", "T"))


def money(n):
    n = int(n)
    return ("+%d" % n) if n > 0 else str(n)


def get(path, **q):
    for _ in range(3):
        try:
            r = rq.get(BP + path, params=q, headers=BPKEY, impersonate="chrome", timeout=25)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
    return {}


def offers(sport, market, event):
    out, page = [], 1
    while True:
        d = get("/offers", sport=sport, market_id=market, event_id=event, limit=50, page=page)
        out += d.get("offers") or []
        pg = d.get("_pagination") or {}
        if page >= (pg.get("total_pages") or 0):
            return out
        page += 1


def dk_lines(sel):
    """DraftKings' lines on one selection: [(cost, line, main)]"""
    return [(l.get("cost"), l.get("line"), l.get("main")) for b in sel.get("books") or []
            if b.get("id") == DK for l in b.get("lines") or [] if l.get("cost") is not None]


def who(o, sel):
    """The man a selection is on, and the club BettingPros files him with."""
    pid = sel.get("participant")
    for p in o.get("participants") or []:
        if str(p.get("id")) == str(pid):
            return p.get("name") or sel.get("label"), ((p.get("player") or {}).get("team") or "")
    return sel.get("label"), ""


def side_of(name, passers):
    """0 or 1 when the name is exactly one of the card's two passers."""
    hit = [i for i, p in enumerate(passers) if p and whoname.same(p, name)]
    return hit[0] if len(hit) == 1 else None


def empty(v):
    return not v or not v[0]


def read_event(sport, ev, passers):
    """What BettingPros holds of DraftKings' close for one game."""
    mk = MARKETS[sport]
    got = {"atd": [None, None], "ptd": [[None] * 3, [None] * 3], "clubs": [None, None], "ml": {}}
    for o in offers(sport, mk["atd"], ev):
        for s in o.get("selections") or []:
            name, club = who(o, s)
            i = side_of(name, passers)
            if i is None:
                continue
            ln = [x for x in dk_lines(s) if x[1] in (1, 1.0, None)] or dk_lines(s)
            if ln:
                got["atd"][i] = money(ln[0][0])
            got["clubs"][i] = got["clubs"][i] or club
    for o in offers(sport, mk["ptd"], ev):
        p = (o.get("participants") or [{}])[0]
        i = side_of(p.get("name"), passers)
        if i is None:
            continue
        got["clubs"][i] = got["clubs"][i] or ((p.get("player") or {}).get("team") or "")
        for s in o.get("selections") or []:
            if (s.get("selection") or "").lower() != "over":
                continue
            for cost, line, _ in dk_lines(s):
                r = {0.5: 0, 1.5: 1, 2.5: 2}.get(float(line or 0))
                if r is not None:
                    got["ptd"][i][r] = money(cost)
    for o in offers(sport, mk["ml"], ev):
        for s in o.get("selections") or []:
            ln = dk_lines(s)
            if ln:
                got["ml"][str(s.get("participant"))] = money(ln[0][0])
    return got


def main():
    s = pagefile.read()
    book = pricefile.read()
    ours = os.path.join(D, "site", "prices")
    games = []
    for var in ("SCHED", "CFB"):
        m = re.search(r"var %s = (\[\[.*?\]\]);" % var, s, re.S)
        for g in json.loads(m.group(1)) if m else []:
            try:
                k = T(g[2])
            except Exception:
                continue
            if NOW - BACK <= k <= NOW + AHEAD:
                games.append((var, g, k))
    from_file, from_bp, lacking = [], [], []
    events = {}
    for var, g, kick in games:
        eid = str(g[1])
        passers = [g[5], g[7]]
        had_ml = book[var].get(eid)
        had_pr = book["PROPS"].get(eid) or {}
        # 1. the board's own last read, from the game's own file
        f = os.path.join(ours, "%s.json" % eid)
        if (not had_ml or not had_pr) and os.path.exists(f):
            try:
                one = json.load(open(f))
            except ValueError:
                one = {}
            took = False
            if not had_ml and one.get("ml") and one["ml"][0]:
                book[var][eid] = had_ml = one["ml"]
                took = True
            if not had_pr and one.get("props"):
                book["PROPS"][eid] = had_pr = one["props"]
                took = True
            if took:
                from_file.append("%s@%s" % (g[3], g[4]))
        # the row's own moneyline (cfb_ml.py writes ESPN's DraftKings close
        # into it) outranks BettingPros: one close, not two
        a = ML_AT[var]
        if (not had_ml or not had_ml[0]) and len(g) > a + 2 and g[a] and g[a + 2]:
            book[var][eid] = had_ml = [g[a], g[a + 1] or "", g[a + 2], g[a + 3] if len(g) > a + 3 else ""]
            from_file.append("%s@%s ml" % (g[3], g[4]))
        # 2. what is still empty, from BettingPros: only a game that has
        #    kicked or kicks within three hours -- before that, fill_week.py
        #    reads DraftKings itself, with the ids the slip needs
        if kick > NOW + dt.timedelta(hours=3):
            continue
        ptd = had_pr.get("ptd") or [[], []]
        atd = had_pr.get("atd") or [[], []]
        want_ml = not had_ml or not had_ml[0] or not had_ml[2]
        want_pr = any(not (atd[i] if i < len(atd) else None) or empty((atd[i] or [None])[0]) or
                      not (ptd[i] if i < len(ptd) else None) or empty((ptd[i] or [None])[0])
                      for i in (0, 1) if passers[i])
        if not (want_ml or want_pr):
            continue
        sport = SHELF[var]
        day = kick.astimezone(dt.timezone(dt.timedelta(hours=-5))).date().isoformat()
        if (sport, day) not in events:
            events[(sport, day)] = get("/events", sport=sport, date=day).get("events") or []
        cands = [e for e in events[(sport, day)]
                 if abs((T(e["scheduled"]).replace(tzinfo=dt.timezone.utc) - kick).total_seconds()) <= 45 * 60]
        hit = None
        for e in cands:
            got = read_event(sport, e["id"], passers)
            named = [i for i in (0, 1) if passers[i] and got["clubs"][i] is not None]
            if len(named) == len([p for p in passers if p]):
                hit = (e, got)
                break
        if not hit:
            lacking.append("%s@%s" % (g[3], g[4]))
            continue
        e, got = hit
        n = 0
        pr = json.loads(json.dumps(had_pr)) if had_pr else {}
        for key, vals in (("atd", [[got["atd"][0]], [got["atd"][1]]]), ("ptd", got["ptd"])):
            cur = pr.get(key) or [[], []]
            while len(cur) < 2:
                cur.append([])
            for i in (0, 1):
                side = list(cur[i] or [])
                for r, price in enumerate(vals[i]):
                    if not price:
                        continue
                    while len(side) <= r:
                        side.append(None)
                    if empty(side[r]):
                        side[r] = [price, ""]
                        n += 1
                # a rung after an empty one is not a ladder: trim the tail
                while side and side[-1] is None:
                    side.pop()
                cur[i] = side
            pr[key] = cur
        if n:
            book["PROPS"][eid] = pr
        if want_ml and got["ml"]:
            # the side is the passer's club as BettingPros files him
            clubs = got["clubs"]
            vis, home = str(e.get("visitor")), str(e.get("home"))
            if clubs[0] == home or clubs[1] == vis:
                order = [home, vis]
            else:
                order = [vis, home]
            row = list(had_ml) if had_ml else ["", "", "", ""]
            for i in (0, 1):
                v = got["ml"].get(order[i])
                if v and not row[i * 2]:
                    row[i * 2], row[i * 2 + 1] = v, ""
                    n += 1
            book[var][eid] = row
        if n:
            from_bp.append("%s@%s (%d)" % (g[3], g[4], n))
    print("from the board's own file: %d %s" % (len(from_file), ", ".join(from_file)))
    print("DraftKings' close off BettingPros: %d %s" % (len(from_bp), ", ".join(from_bp)))
    if lacking:
        print("no BettingPros game names both passers: %s" % ", ".join(lacking))
    if DRY:
        print("dry run -- nothing written")
        return
    if from_file or from_bp:
        pricefile.write(book)


if __name__ == "__main__":
    main()
