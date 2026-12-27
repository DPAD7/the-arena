"""The football card's other men: who stands behind each passer, and
   DraftKings' prices on him.

   The NFL card opens on the two passers and a swipe on a face moves both
   sides on by position: the running backs, the receivers, the tight ends
   (Jose, Dec 27, 2026). This reads, for every game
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

   The swipe goes through the whole room (Jose, Dec 27, 2026): every back,
   then every receiver, then every tight end the book prices in the game.
   DraftKings' own head to heads pair first, the rest in price order, the
   shortest anytime touchdown first; the club with fewer men at a position
   has an empty side (null) at its end. Each man's main line in a market is
   the milestone rung priced nearest even money.

   Written to site/nfl_cards.json, the one file the page reads for this:

     {"at": "...", "games": {"<espn id>": {
        "k":   kickoff,
        "men": {"<key>": {"n": name, "p": "RB", "s": 0 away | 1 home,
                          "i": "Questionable" | "Doubtful" | "Out" (only when
                               ESPN's roster says so; an Out man has no price),
                          "atd": [odds, sel], "rush": {"60": [odds, sel]},
                          "rec": {...}, "recy": {...},
                          "ml": {"rush": 60, "rec": 3, "recy": 15}}},
        "atd": [key, ...]                      DraftKings' order
        "h2h": [[kind, away key, home key, [odds, sel], [odds, sel]], ...]
        "sl":  [["RB", away key | null, home key | null], ...]}}}

   A key is the man's ESPN id, "d<DraftKings id>" for one not tied, or
   "dst0" / "dst1" for a club's defense and special teams (position DST). A game
   that has kicked off keeps the card it had (its prices are shut, not
   re-read); a day and a half later only its swipe is kept -- the men and
   their pairs, no prices -- and after eight days it leaves the file. A game this
   never read before the kick (the first run, a day with no passes) is read
   once while it is on for its men and pairs alone: a price of the live book
   is not the board's, so none is kept, and the ticket stays as it was.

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
from slip_track import NFL

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(D, "site", "nfl_cards.json")
PEOPLE = os.path.join(D, "data", "nfl_people.json")
DKEV = os.path.join(D, "site", "dkevents.json")
DRY = "--dry" in sys.argv
ONLY = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
NOW = dt.datetime.now(dt.timezone.utc)
AHEAD = dt.timedelta(days=8)          # a game is read once it is this near: fill_week.py's own reach
WHOLE = dt.timedelta(hours=36)        # kept whole this long after it kicks,
KEEP = dt.timedelta(days=8)           # and as its swipe alone (the men, no prices) until it is this old
LATE = dt.timedelta(hours=5)          # a game never read before it kicked is still read this long after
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


ROSTERS = {}


def roster(sport, ab):
    """One club's men off ESPN: {whoname key: [man, ...]}, and each man's
       position and whether he is out. Read once a run. Not site/wire.json:
       it keeps a headline's "out" for weeks after the man is back (Tuten and
       Pickens, Dec 27, 2026, both playing and both out on the wire)."""
    if (sport, ab) not in ROSTERS:
        ROSTERS[(sport, ab)] = read_roster(sport, ab)
    return ROSTERS[(sport, ab)]


def read_roster(sport, ab):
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
            said = str(((p.get("injuries") or [{}])[0].get("status")) or "")
            inj = said.lower()
            man = {"id": pid, "inj": said if inj in ("questionable", "doubtful") else "", "name": p.get("displayName") or p.get("fullName") or "",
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


def read_game(dkid, row, sport, people, live=False, had=None):
    """One game's card off DraftKings, or None when the book has nothing."""
    away, home = row[3], row[4]
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(lambda c: ask(None, None, "/sportscontent/dkusmd/v1/events/%s/categories/%d" % (dkid, c)) or {}, CATS))
    cat = dict(zip(CATS, got))
    ros = {0: roster(sport, away), 1: roster(sport, home)}
    ab = {0: away, 1: home}
    men, untied, outs, gone = {}, [], [], {}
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
            gone[e["id"]] = {"n": name, "p": e["pos"], "s": side, "i": "Out"}
            seen[dk] = None
            return None
        key = e["id"] if e else "d" + dk
        if not e:
            untied.append("%s|%s" % (name, ab[side]))
        men[key] = {"n": name, "p": e["pos"] if e else "", "s": side}
        if e and e["inj"]:
            men[key]["i"] = e["inj"]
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
            # a club's defense and special teams, listed among the men with no
            # man on it: a row of the ticket, never a face on the card
            dst = re.match(r"(.+?)\s+(\w+)\s+D/ST\s*$", s.get("label") or "") if not k and not s.get("participants") else None
            if dst:
                # by the nickname: the letters are DraftKings' own ("NY Giants")
                sd = {away: 0, home: 1}.get(NFL.get(dst.group(2).lower()))
                if sd is not None:
                    k = "dst%d" % sd
                    men.setdefault(k, {"n": "%s %s D/ST" % (ab[sd], dst.group(2)), "p": "DST", "s": sd})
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
    if live:
        # the book's live lists carry no anytime scorers and no head to heads
        # worth keeping: the men stand by the yards they are lined at
        line = lambda k: men[k]["ml"].get("rush" if GROUP.get(men[k]["p"]) == "RB" else "recy", 0)
        order, h2h = sorted((k for k in men if men[k].get("ml")), key=lambda k: -line(k)), []
    if not order and not h2h:
        return None, untied, outs
    # the pairs a swipe shows
    grp = lambda k: GROUP.get(men[k]["p"])
    used, slides = set(), []

    def worth(k):
        """shortest anytime price first; a man with none behind those with
           one, by the yards he is lined at"""
        ml = men[k].get("ml") or {}
        return (0, -(implied(men[k]["atd"][0]) or 0)) if men[k].get("atd") else (1, -(ml.get("rush" if grp(k) == "RB" else "recy") or 0))

    # every man the book prices at the position, both clubs, side by side:
    # its own head to heads first, then each club's men in price order. The
    # club with fewer has an empty side (null) at the end, never a man twice
    for pos, kind in (("RB", "rush"), ("WR", "recy"), ("TE", "recy")):
        for h in h2h:
            if h[0] == kind and grp(h[1]) == pos and grp(h[2]) == pos and h[1] not in used and h[2] not in used:
                slides.append([pos, h[1], h[2]]); used.update(h[1:3])
        rest = [sorted((k for k in men if men[k]["s"] == sd and grp(k) == pos and k not in used), key=worth) for sd in (0, 1)]
        for i in range(max(map(len, rest))):
            slides.append([pos] + [c[i] if i < len(c) else None for c in rest])
    # a man ruled out is on no pair and in no list, and the next man has his
    # place; his name alone is kept, marked Out, so a leg already placed on
    # him still has a man to stand on
    for k, p in ((had or {}).get("men") or {}).items():
        e = ((ros.get(p["s"]) or {}).get("men") or {}).get(k)
        if k not in men and e and e["out"]:
            gone[k] = {"n": p["n"], "p": e["pos"], "s": p["s"], "i": "Out"}
    men.update((k, p) for k, p in gone.items() if k not in men)
    g = {"k": row[2], "men": men, "atd": order, "h2h": h2h, "sl": slides}
    return (swipe_only(g) if live else g), untied, outs


def swipe_only(g):
    """What the card's swipe needs once its prices no longer show: every
       man's name, club, position and mark, and the pairs."""
    return {"k": g["k"], "men": {k: {x: p[x] for x in ("n", "p", "s", "i") if x in p} for k, p in g["men"].items()}, "sl": g["sl"]}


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
            out[eid] = g if NOW - kick < WHOLE or "atd" not in g else swipe_only(g)
            kept += 1
    for eid, row in rows.items():
        if ONLY and eid != ONLY:
            if eid in (old.get("games") or {}) and eid not in out:
                out[eid] = old["games"][eid]
            continue
        try:
            kick = dt.datetime.fromisoformat(str(row[2]).replace("Z", "+00:00"))
        except ValueError:
            continue
        live = kick <= NOW < kick + LATE and eid not in out
        if not (live or NOW < kick <= NOW + AHEAD) or eid not in dk_of:
            continue
        g, un, ou = read_game(dk_of[eid], row, sport, people, live, (old.get("games") or {}).get(eid))
        untied += un; outs += ou
        if g:
            out[eid] = g; read += 1
        elif eid in (old.get("games") or {}):
            out[eid] = old["games"][eid]          # the book answered nothing this once: what was held stays
    n_men = sum(len(g["men"]) for g in out.values())
    print("nfl_cards: %d game(s) read, %d kept past kickoff, %d in the file, %d men" % (read, kept, len(out), n_men))
    for eid in sorted(out):
        g = out[eid]
        print("   %s  %s" % (eid, "  ".join("%s %s" % (s[0], "/".join(whoname.key(g["men"][k]["n"]).split(" ")[-1] if k else "-" for k in s[1:3])) for s in g["sl"])))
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
