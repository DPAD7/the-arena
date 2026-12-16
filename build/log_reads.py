"""Every call the board makes, written down with its price and graded, every sport.

   One row a call in data/reads_log.csv. Since Dec 16, 2026 the rows come from
   site/ticket.json (build/ticket.py): every price on every ticket that got a
   call -- TAKE, LEAN or PASS, NFL, college, NBA and UFC, each market -- at
   the price it carried when the game started, graded from the ticket's own
   result once it is over. A price with no model (NO READ) is not a call and
   is not written.

     sport   NFL | CFB | NBA | UFC
     market  ML | H2H | 1+ PTD | 2+ PTD          (the market alone; an NBA
             prop is its rung, "PTS 25+", "H2H REB", "PTS TOG 44+", DD, TD,
             and its qid the man's ESPN id, or "a|b" for a pair)
     tier    TAKE | LEAN | PASS                  (the call)
     rule    the old rows' tested rule (ML 75%+, 1+ PTD 80/85 ...); before
             Dec 16 only TAKEs were written and the market column held the
             rule, so those rows are moved over as market + tier TAKE + rule
     price   the American odds the call was made at

   The rows written before the ticket are graded the old way, off ESPN's box
   score. --record prints the record by sport, market and tier.

   Usage:  python3 log_reads.py [--dry] [--record]
"""
import csv
import datetime as dt
import json
import os
import re
import sys

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))

LOG = os.path.join(D, "data", "reads_log.csv")
FIELDS = ["date", "kick", "sport", "market", "tier", "rule", "game", "pick", "model", "book", "price", "result", "gid", "kick_utc", "qid"]
NOW = dt.datetime.now(dt.timezone.utc)
DRY = "--dry" in sys.argv


def ET_of(t):
    """US Eastern for the date and the clock: daylight time from the second
       Sunday of March to the first Sunday of November (a fixed -4 wrote
       December's games an hour late)."""
    y = t.year
    mar = dt.datetime(y, 3, 8 + (6 - dt.date(y, 3, 8).weekday()) % 7, 7, tzinfo=dt.timezone.utc)
    nov = dt.datetime(y, 11, 1 + (6 - dt.date(y, 11, 1).weekday()) % 7, 6, tzinfo=dt.timezone.utc)
    return t.astimezone(dt.timezone(dt.timedelta(hours=-4 if mar <= t < nov else -5)))


def T(x):
    return dt.datetime.fromisoformat(x.replace("Z", "+00:00"))


def load(name):
    try:
        return json.load(open(os.path.join(D, "data", name)))
    except Exception:
        return {}


def implied(o):
    try:
        n = int(str(o).replace("−", "-").replace("+", ""))
    except (TypeError, ValueError):
        return None
    return -n / (-n + 100.0) if n < 0 else 100.0 / (n + 100)


def fam(n):
    n = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", (n or "").lower())
    return re.sub(r"[^a-z ]", "", n).split()[-1] if n.split() else ""


def box(sport, gid):
    lg = "nfl" if sport == "NFL" else "college-football"
    try:
        j = rq.get("https://site.api.espn.com/apis/site/v2/sports/football/%s/summary?event=%s" % (lg, gid), impersonate="chrome", timeout=20).json()
    except Exception:
        return None
    comp = (j.get("header") or {}).get("competitions", [{}])[0]
    if not ((comp.get("status") or {}).get("type") or {}).get("completed"):
        return None
    win = next((c["team"]["abbreviation"] for c in comp.get("competitors", []) if c.get("winner")), None)
    qb = {}
    for t in (j.get("boxscore") or {}).get("players", []):
        for st in t.get("statistics", []):
            if st.get("name") != "passing":
                continue
            lab = st.get("labels") or []
            for a in st.get("athletes", []):
                v = dict(zip(lab, a.get("stats") or []))
                aid, nm = str(a["athlete"]["id"]), a["athlete"]["displayName"]
                qb[aid] = qb[nm] = (int(v.get("YDS", 0) or 0), int(v.get("TD", 0) or 0))
    return win, qb


def grade(row, res):
    win, qb = res
    pick, qid, mk = row["pick"], row.get("qid") or "", row["market"]
    if mk.startswith("ML"):
        return "W" if pick == win else "L"
    me = qb.get(qid) or qb.get(pick)
    if mk.startswith("H2H"):
        others = [v for k, v in qb.items() if k.isdigit() and k != qid]
        if not me or not others:
            return ""
        other = max(others, key=lambda v: v[0])
        return "W" if me[0] > other[0] else "P" if me[0] == other[0] else "L"
    if not me:
        return "DNP"
    need = 2 if mk.startswith("2+") else 1
    return "W" if me[1] >= need else "L"


MK = {"ML": "ML", "H2H": "H2H", "PTD1": "1+ PTD", "PTD2": "2+ PTD", "RTD1": "1+ RTD", "KO": "KO", "SUB": "SUB", "DEC": "DEC"}
SP = {"nfl": "NFL", "cfb": "CFB", "nba": "NBA", "ufc": "UFC"}


def migrate(r):
    """an old row: its market held the rule, and every one was a TAKE"""
    if r.get("tier"):
        return r
    mk = r.get("market") or ""
    m = re.match(r"^(ML|H2H|1\+ PTD|2\+ PTD)\s*(.*)$", mk)
    if m:
        r["market"], r["rule"] = m.group(1), m.group(2)
    r["tier"] = "TAKE"
    return r


def ticket_rows():
    """every call on a ticket whose game has started, with its price"""
    try:
        TK = json.load(open(os.path.join(D, "site", "ticket.json")))
    except (OSError, ValueError):
        return []
    out = []
    for gid, e in TK.items():
        k = T(e["kick"])
        if k > NOW:
            continue                       # frozen at the start, written then
        et = ET_of(k)
        game = "%s at %s" % (e.get("away"), e.get("home")) if e["sp"] != "ufc" else " vs ".join(e.get("sides") or [])
        for r in e["rows"]:
            m, side, who, odds, _oid, call, p, res = r[:8]
            if call not in ("take", "lean", "pass") or not odds:
                continue
            # an NBA prop's PASS is not written: there are thousands a night
            # (every rung of every man), and every one of them is graded
            # against the price by build/nba_props_grade.py instead
            if e["sp"] == "nba" and len(r) > 8 and call == "pass":
                continue
            out.append({"date": et.strftime("%Y-%m-%d"), "kick": et.strftime("%-I:%M %p"), "sport": SP[e["sp"]], "market": MK.get(m, m),
                        "tier": call.upper(), "rule": "", "game": game, "pick": who, "model": "" if p is None else p, "book": "",
                        "price": odds, "result": res or "", "gid": gid, "kick_utc": e["kick"],
                        "qid": str(r[8]) if len(r) > 8 else (e.get("qid") or {}).get(side, "") if m != "ML" else ""})
            b = implied(odds)
            out[-1]["book"] = round(100 * b, 1) if b else ""
    return out


def record(rows):
    agg = {}
    for r in rows:
        if r.get("result") not in ("W", "L"):
            continue
        k = (r["sport"], r["market"], r.get("tier") or "TAKE")
        a = agg.setdefault(k, [0, 0, 0.0, 0])
        a[0 if r["result"] == "W" else 1] += 1
        o = r.get("price")
        if o:
            n = int(str(o).replace("\u2212", "-").replace("+", ""))
            a[2] += (100.0 / -n if n < 0 else n / 100.0) if r["result"] == "W" else -1.0
            a[3] += 1
    for k in sorted(agg):
        w, l, u, n = agg[k]
        print("%-4s %-7s %-5s %4d-%-4d %5.1f%%%s" % (k[0], k[1], k[2], w, l, 100.0 * w / (w + l),
              ("   %+.1f units on %d priced" % (u, n)) if n else ""))


def main():
    rows = []
    if os.path.exists(LOG):
        rows = [migrate(r) for r in csv.DictReader(open(LOG))]
    if "--record" in sys.argv:
        record(rows)
        return
    key = lambda r: (r.get("gid") or r["game"], r["market"], r.get("tier", ""), r["pick"])
    have = {key(r): r for r in rows}
    added = upd = 0
    for r in ticket_rows():
        if key(r) not in have:
            rows.append(r)
            have[key(r)] = r
            added += 1
        elif r["result"] and not have[key(r)].get("result"):
            have[key(r)]["result"] = r["result"]
            upd += 1
    # the rows from before the ticket: graded off the box score
    graded, cache = 0, {}
    for r in rows:
        if r.get("result") or r.get("rule") == "" or not r.get("gid") or not r.get("kick_utc") or T(r["kick_utc"]) > NOW - dt.timedelta(hours=3):
            continue
        g = (r["sport"], r["gid"])
        if g not in cache:
            cache[g] = box(*g)
        if cache[g]:
            r["result"] = grade(r, cache[g])
            graded += 1 if r["result"] else 0
    print("reads log: %d new calls, %d results from the ticket, %d old reads graded, %d rows" % (added, upd, graded, len(rows)))
    if not DRY:
        w = csv.DictWriter(open(LOG, "w", newline=""), fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
