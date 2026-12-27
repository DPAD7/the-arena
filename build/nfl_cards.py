"""The football card's other men: who stands behind each passer, and
   DraftKings' prices on him.

   The NFL card opens on the two passers and a swipe on a face moves both
   sides on by position: the running backs, the first receivers, the second
   receivers, the tight ends (Jose, Dec 27, 2026). This reads, for every game
   still to kick inside the window, DraftKings per event (never a league-wide
   list; each price keeps its own selection id):

     1185   the head to heads: "X v Y - Passing / Rushing / Receiving Yards
            Moneyline". The moneyline only: a spread or a total is never read
     1003   the anytime touchdown scorers, every man, in DraftKings' own order
     1001   rushing yards, each man's milestone rungs
     1342   receptions and receiving yards, each man's milestone rungs

   (the passing touchdown rungs, 1000, are in PROPS already: fill_week.py
   reads them for the two passers the card names, and the ticket's PTD tab
   draws those.)

   and ESPN, per club: the roster, each man's position and who is out.

   A DraftKings man is tied to his ESPN id inside his own club's roster (the
   selection says which side he is on) by whoname.key(): a suffix, an accent
   or a full stop is not another man. Exactly one man of the roster must
   answer; a name that none or two answer to is looked up in
   data/nfl_people.json {"<DK name>|<club>": "<ESPN id>"}, a recorded fact,
   and where that is silent too he is said loudly at the end and drawn with
   no face. Nothing is guessed. A man ESPN has out is left off.

   The pairs a swipe shows are DraftKings' own head to heads where both men
   play the position; where the book posts none, each club's man with the
   shortest anytime touchdown price at that position. Each man's main line in
   a market is the milestone rung priced nearest even money.

   Written to site/nfl_cards.json, the one file the page reads for this:

     {"at": "...", "games": {"<espn id>": {
        "k":   kickoff,
        "men": {"<key>": {"n": name, "p": "RB", "s": 0 away | 1 home,
                          "atd": [odds, sel], "rush": {"60": [odds, sel]},
                          "rec": {...}, "recy": {...},
                          "ml": {"rush": 60, "rec": 3, "recy": 15}}},
        "atd": [key, ...]                      DraftKings' order
        "h2h": [[kind, away key, home key, [odds, sel], [odds, sel]], ...]
        "sl":  [["RB", away key, home key], ["WR", ..], ["WR", ..], ["TE", ..]]}}}

   A key is the man's ESPN id, or "d<DraftKings id>" for one not tied. A game
   that has kicked off keeps the card it had (its prices are shut, not
   re-read) and leaves the file a day and a half later.

   College runs through the same code when it is asked for (--league ncaaf);
   only the NFL is read by default.

       python3 build/nfl_cards.py            read and write
       python3 build/nfl_cards.py --dry      read and say, write nothing
       python3 build/nfl_cards.py --only 401873154
"""
import datetime as dt
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pagefile
import whoname
from read_dk import ask

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(D, "site", "nfl_cards.json")
PEOPLE = os.path.join(D, "data", "nfl_people.json")
DKEV = os.path.join(D, "site", "dkevents.json")
DRY = "--dry" in sys.argv
ONLY = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
NOW = dt.datetime.now(dt.timezone.utc)
AHEAD = dt.timedelta(days=3)          # a game is read once it is this near
KEEP = dt.timedelta(hours=36)         # and kept this long after it kicks
LEAGUES = {"nfl": ("SCHED", "football/nfl"), "ncaaf": ("CFB", "football/college-football")}
CATS = (1185, 1003, 1001, 1342)
# the milestone markets the card and the ticket draw, by DraftKings' own
# market type name; carries (Rushing Attempts) are never read: he does not
# bet them
LADDER = {"Rushing Yards Milestones": "rush", "Receptions Milestones": "rec", "Receiving Yards Milestones": "recy"}
H2H = (("Passing Yards", "pass"), ("Rushing Yards", "rush"), ("Receiving Yards", "recy"))
GROUP = {"RB": "RB", "FB": "RB", "HB": "RB", "WR": "WR", "TE": "TE", "QB": "QB"}
OUTS = ("out", "injured reserve", "suspension", "physically unable to perform", "non-football injury")


def games(var):
    s = pagefile.read()
    m = re.search(r"var %s = (\[\[.*?\]\]);" % var, s, re.S)
    return json.loads(m.group(1)) if m else []


def american(o):
    try:
        return int(str(o).replace("\u2212", "-").replace("+", ""))
    except ValueError:
        return None


def implied(o):
    n = american(o)
    if n is None or n == 0:
        return None
    return -n / (-n + 100.0) if n < 0 else 100.0 / (n + 100.0)


def odds_of(sel):
    return str(((sel.get("displayOdds") or {}).get("american")) or "").replace("\u2212", "-")


def roster(sport, ab):
    """One club's men off ESPN: {whoname key: [man, ...]}, and each man's
       position and whether he is out."""
    for _ in range(3):
        try:
            r = rq.get("https://site.api.espn.com/apis/site/v2/sports/%s/teams/%s/roster" % (sport, ab.lower()),
                       impersonate="chrome124", timeout=30)
            if r.status_code == 200:
                d = r.json()
                break
        except Exception:
            pass
    else:
        return None
    if str(((d.get("team") or {}).get("abbreviation")) or "").upper() != ab.upper():
        return None
    by, men = {}, {}
    groups = d.get("athletes") or []
    if groups and "items" not in groups[0]:
        groups = [{"position": "", "items": groups}]          # college: one flat list
    for g in groups:
        for p in g.get("items") or []:
            pid = str(p.get("id") or "")
            if not pid.isdigit():
                continue
            inj = str(((p.get("injuries") or [{}])[0].get("status")) or "").lower()
            man = {"id": pid, "name": p.get("displayName") or p.get("fullName") or "",
                   "pos": str(((p.get("position") or {}).get("abbreviation")) or "").upper(),
                   "out": g.get("position") == "injuredReserveOrOut" or g.get("position") == "suspended" or inj in OUTS}
            men[pid] = man
            by.setdefault(whoname.key(man["name"]), []).append(man)
    return {"by": by, "men": men}


def tie(name, ab, ros, people):
    """His ESPN man, or None: the recorded fact first, then the one man of
       his club's roster the name answers to."""
    pid = people.get("%s|%s" % (name, ab))
    if pid and ros and pid in ros["men"]:
        return ros["men"][pid]
    hit = (ros or {}).get("by", {}).get(whoname.key(name)) or []
    return hit[0] if len(hit) == 1 else None


def read_game(eid, dkid, row, sport, people):
    """One game's card off DraftKings, or None when the book has nothing."""
    away, home = row[3], row[4]
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(lambda c: ask(None, None, "/sportscontent/dkusmd/v1/events/%s/categories/%d" % (dkid, c)) or {}, CATS))
    cat = dict(zip(CATS, got))
    ros = {0: roster(sport, away), 1: roster(sport, home)}
    ab = {0: away, 1: home}
    men, untied, outs = {}, [], []
    seen = {}                                   # DraftKings id -> key (or None once he is out)

    def man_of(sel):
        """The key of the man a selection is on, making him on first sight."""
        ps = [p for p in sel.get("participants") or [] if p.get("type") == "Player"]
        if len(ps) != 1:
            return None
        p = ps[0]
        side = {"AwayPlayer": 0, "HomePlayer": 1}.get(p.get("venueRole"))
        dk = str(p.get("id") or "")
        if side is None or not dk:
            return None
        if dk in seen:
            return seen[dk]
        name = whoname.TAG.sub("", p.get("name") or "").strip()
        e = tie(p.get("name") or "", ab[side], ros[side], people) or tie(name, ab[side], ros[side], people)
        if e and e["out"]:
            outs.append("%s %s" % (ab[side], name))
            seen[dk] = None
            return None
        key = e["id"] if e else "d" + dk
        if not e:
            untied.append("%s|%s" % (name, ab[side]))
        men[key] = {"n": name, "p": e["pos"] if e else "", "s": side}
        seen[dk] = key
        return key

    def sels(d, mid):
        return sorted((s for s in d.get("selections") or [] if s.get("marketId") == mid), key=lambda s: s.get("sortOrder") or 0)

    # the anytime touchdown scorers, in DraftKings' order
    order = []
    d = cat[1003]
    for m in d.get("markets") or []:
        if ((m.get("marketType") or {}).get("name")) != "Anytime Touchdown Scorer":
            continue
        for s in sels(d, m["id"]):
            k, o = man_of(s), odds_of(s)
            if k and o and "atd" not in men[k]:
                men[k]["atd"] = [o, s["id"]]
                order.append(k)
    # the milestone rungs
    for c in (1001, 1342):
        d = cat[c]
        for m in sorted(d.get("markets") or [], key=lambda m: m.get("sortOrder") or 0):
            kind = LADDER.get((m.get("marketType") or {}).get("name"))
            if not kind:
                continue
            for s in sels(d, m["id"]):
                k, o, v = man_of(s), odds_of(s), s.get("milestoneValue")
                if k and o and v is not None:
                    men[k].setdefault(kind, {})[str(int(v))] = [o, s["id"]]
    # each man's main line: the rung nearest even money (the lower of a tie)
    for k, p in men.items():
        for kind in ("rush", "rec", "recy"):
            lad = p.get(kind)
            if not lad:
                continue
            best = min(lad, key=lambda v: (abs((implied(lad[v][0]) or 9) - 0.5), int(v)))
            p.setdefault("ml", {})[kind] = int(best)
    # the head to heads: the moneyline only, never a spread or a total
    h2h = []
    d = cat[1185]
    for m in sorted(d.get("markets") or [], key=lambda m: m.get("sortOrder") or 0):
        nm, ty = m.get("name") or "", (m.get("marketType") or {}).get("name") or ""
        if not nm.endswith("Moneyline") or not ty.endswith(" ML"):
            continue
        kind = next((k for w, k in H2H if w in ty), None)
        ss = sels(d, m["id"])
        if not kind or len(ss) != 2:
            continue
        pair = {}
        for s in ss:
            k = man_of(s)
            if k and odds_of(s):
                pair[men[k]["s"]] = (k, [odds_of(s), s["id"]])
        if len(pair) == 2:
            h2h.append([kind, pair[0][0], pair[1][0], pair[0][1], pair[1][1]])
    if not order and not h2h:
        return None, untied, outs
    # the pairs a swipe shows
    grp = lambda k: GROUP.get(men[k]["p"])
    used, slides = set(), []

    def book(pos, kind, most):
        out = []
        for h in h2h:
            if h[0] == kind and grp(h[1]) == pos and grp(h[2]) == pos and h[1] not in used and h[2] not in used and len(out) < most:
                out.append([pos, h[1], h[2]]); used.update(h[1:3])
        return out

    def short(pos, side):
        """the club's men at the position, shortest anytime price first"""
        c = [k for k in order if men[k]["s"] == side and grp(k) == pos and k not in used and not k.startswith("d")]
        return sorted(c, key=lambda k: -(implied(men[k]["atd"][0]) or 0))

    for pos, kind, most in (("RB", "rush", 1), ("WR", "recy", 2), ("TE", "recy", 1)):
        got = book(pos, kind, most)
        while len(got) < most:
            a, h = short(pos, 0), short(pos, 1)
            if not a or not h:
                break
            got.append([pos, a[0], h[0]]); used.update((a[0], h[0]))
        slides += got
    return {"k": row[2], "men": men, "atd": order, "h2h": h2h, "sl": slides}, untied, outs


def main():
    league = sys.argv[sys.argv.index("--league") + 1] if "--league" in sys.argv else "nfl"
    var, sport = LEAGUES[league]
    try:
        old = json.load(open(OUT))
    except (OSError, ValueError):
        old = {}
    try:
        people = json.load(open(PEOPLE))
    except (OSError, ValueError):
        people = {}
    try:
        dk_of = {v: k for k, v in json.load(open(DKEV)).items()}
    except (OSError, ValueError):
        dk_of = {}
    rows = {str(g[1]): g for g in games(var)}
    out, untied, outs, read, kept = {}, [], [], 0, 0
    # what the file holds for the other league, and for a game that has kicked
    for eid, g in (old.get("games") or {}).items():
        try:
            kick = dt.datetime.fromisoformat(str(g.get("k")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if eid not in rows and NOW - kick < KEEP:
            out[eid] = g
        elif eid in rows and kick <= NOW < kick + KEEP:
            out[eid] = g; kept += 1
    for eid, row in rows.items():
        if ONLY and eid != ONLY:
            if eid in (old.get("games") or {}) and eid not in out:
                out[eid] = old["games"][eid]
            continue
        try:
            kick = dt.datetime.fromisoformat(str(row[2]).replace("Z", "+00:00"))
        except ValueError:
            continue
        if not (NOW < kick <= NOW + AHEAD) or eid not in dk_of:
            continue
        g, un, ou = read_game(eid, dk_of[eid], row, sport, people)
        untied += un; outs += ou
        if g:
            out[eid] = g; read += 1
        elif eid in (old.get("games") or {}):
            out[eid] = old["games"][eid]          # the book answered nothing this once: what was held stays
    n_men = sum(len(g["men"]) for g in out.values())
    print("nfl_cards: %d game(s) read, %d kept past kickoff, %d in the file, %d men" % (read, kept, len(out), n_men))
    for eid in sorted(out):
        g = out[eid]
        print("   %s  %s" % (eid, "  ".join("%s %s/%s" % (s[0], g["men"][s[1]]["n"].split(" ")[-1], g["men"][s[2]]["n"].split(" ")[-1]) for s in g["sl"])))
    if outs:
        print("   out, left off: " + ", ".join(sorted(set(outs))))
    if untied:
        print("NFL_CARDS: %d man/men not tied to one ESPN id (drawn with no face, on no swipe): %s" % (len(set(untied)), ", ".join(sorted(set(untied)))))
        print("   write each into data/nfl_people.json as \"<DK name>|<club>\": \"<ESPN id>\"")
    if DRY:
        return
    body = json.dumps({"at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "games": out}, separators=(",", ":"), ensure_ascii=False)
    try:
        was = json.load(open(OUT)).get("games")
    except (OSError, ValueError):
        was = None
    if was == out:
        return                                   # nothing moved: the file and its stamp stay
    tmp = OUT + ".tmp"
    open(tmp, "w").write(body)
    os.replace(tmp, OUT)


if __name__ == "__main__":
    main()
