"""The whole UFC year on the board: every event ESPN lists for 2026, and
   every card it has set after that (through the end of next year).

   Cards and bouts come from ESPN's UFC scoreboard (the Contender Series is
   on it too): event, date, both men and their ids, the weight class. A bout
   already on the board keeps its DraftKings moneyline; a bout that has been
   fought takes ESPN's stored closing line (ESPN BET) as a plain, unbuttoned
   price. A finished event is written to site/final/mma-{event id}.json so
   the page reads its results without asking ESPN again.

   Usage:  python3 mma_year.py --dry
           python3 mma_year.py
"""
import datetime as dt
import email.utils
import pagefile
import json
import os
import re
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = "--dry" in sys.argv
NOW = dt.datetime.now(dt.timezone.utc)
YEAR = "2026"
# ESPN sets cards months ahead -- the January and February 2027 cards were
# listed in mid-December with their bouts -- and the Leagues drop-down lists
# every one of them. Read only through December 31, 2026, they sat there dim
# and would not open (Jose, Dec 16, 2026: why are they greyed out). It is a
# running schedule, not a one-time fill: every sweep reads on a year at a
# time until a year after this one holds nothing, so a card is drawn the day
# ESPN sets it, a changed bout is redrawn, and a cancelled card or bout drops
# off with the next sweep -- the rows are rebuilt from ESPN's list each run.
# The cards live in the page's FIGHTS and FIGHTCARDS: no file per card.
AHEAD = 3                 # how many years past this one it will look, at most
# ESPN holds a slot on a card with a placeholder man until the bout is
# signed: "TBA" against "Opponent TBA". That is no bout, so it is not drawn.
TBA = re.compile(r"^\s*(opponent\s+)?(tba|tbd)\s*$", re.I)


def get(u):
    for _ in range(3):
        try:
            r = rq.get(u, impersonate="chrome124", timeout=60)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
    return None


_FMT = {}


def fmt(eid, cid):
    """How many rounds the bout was scheduled for, off ESPN's own record of
       it: a five-round stoppage drawn on a three-round rail puts the finish
       in the wrong round (audit, Sep 28, 2026)."""
    key = (str(eid), str(cid))
    if key not in _FMT:
        try:
            from curl_cffi import requests as rq
            d = rq.get("https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc/events/%s/competitions/%s" % key,
                       impersonate="chrome", timeout=20).json()
            _FMT[key] = d.get("format")
        except Exception:
            _FMT[key] = None
    return _FMT[key]


def sane(f, cid):
    """A UFC bout is three rounds or five. ESPN has written four on a
       three-round bout (Black v Amaya, Lui v Sulangrangbo), and the rail drew
       R1-R4; any other count takes the book's, failing that three
       (audit, Oct 18, 2026)."""
    reg = (f or {}).get("regulation") or {}
    if not f or reg.get("periods") in (3, 5):
        return f
    try:
        n = ((json.load(open(D + "/site/prices.json")).get("FPROPS") or {}).get(str(cid)) or {}).get("rounds")
    except (OSError, ValueError):
        n = None
    f = json.loads(json.dumps(f))
    f.setdefault("regulation", {})["periods"] = n if n in (3, 5) else 3
    return f


def T(x):
    return dt.datetime.fromisoformat(x.replace("Z", "+00:00"))


def week_of(sched, iso):
    """The NFL week a date falls in: the week whose games end last before it,
       plus one; anything before week one's games is week one."""
    t = T(iso)
    ends = {}
    for g in sched:
        ends[g[0]] = max(ends.get(g[0], T(g[2])), T(g[2]))
    wk = 1
    for w in sorted(ends):
        if t > ends[w] + dt.timedelta(hours=6):
            wk = w + 1
    return min(wk, max(ends))


def closing(event_id, bout_id, left_id, right_id):
    o = get("https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc/events/%s/competitions/%s/odds" % (event_id, bout_id))
    for it in (o or {}).get("items") or []:
        out = {}
        for side in ("awayAthleteOdds", "homeAthleteOdds"):
            a = it.get(side) or {}
            ref = (a.get("athlete") or {}).get("$ref") or ""
            aid = ref.rsplit("/", 1)[-1].split("?")[0]
            ml = a.get("moneyLine")
            if aid and ml is not None:
                out[aid] = ("+%d" % ml) if ml > 0 else str(ml)
        if out.get(left_id) and out.get(right_id):
            return out[left_id], out[right_id]
    return None


def plain(x):
    """letters only, accents dropped (Cháirez -> chairez), so the two sources' spellings meet"""
    x = unicodedata.normalize("NFKD", str(x or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", x.lower())


def tokens(x):
    """the same, but as a sorted bag of words: 'Rangbo Sulang' and 'Sulang Rangbo' agree"""
    x = unicodedata.normalize("NFKD", str(x or "")).encode("ascii", "ignore").decode().lower()
    return "".join(sorted(re.findall(r"[a-z]+", x)))


_SCORE = None
_HOW = {}
_IDS = {}


BFO = None


def bfo_line(row):
    """[left, right] from the archive's record of this bout, the first book
       in bfo_odds.BOOK_ORDER that priced both men, or None."""
    global BFO
    if BFO is None:
        f = D + "/data/bfo_odds.json"
        BFO = json.load(open(f)) if os.path.exists(f) else {}
    rec = BFO.get(str(row[1]))
    if not rec:
        return None
    import bfo_odds
    ln = bfo_odds.line_of({"names": rec["names"], "ml": rec["ml"], "props": {}}, rec["flip"])
    return [ln[0], ln[1]] if ln else None


def score_lines(iso):
    """theScore's stored moneylines for every bout it lists, keyed by the two
       men's names written plainly -- fetched once, every event, every fight."""
    global _SCORE
    if _SCORE is None:
        _SCORE = {}
        events = get("https://api.thescore.com/mma/events") or []
        for e in events:
            for f in get("https://api.thescore.com/mma/events/%s/fights" % e["id"]) or []:
                o = f.get("odds") or {}
                a, h = f.get("away_fighter") or {}, f.get("home_fighter") or {}
                if a.get("full_name") and h.get("full_name"):
                    v = f.get("victory") or {}
                    # a third key: the event's day and the two surnames, for "Jose Daniel Medina" v "Daniel Medina"
                    day = (f.get("start_datetime") or e.get("start_datetime") or "")[5:16]
                    sur = lambda n: plain(str(n).split()[-1]) if str(n).split() else ""
                    for key in ((plain(a["full_name"]), plain(h["full_name"])), (tokens(a["full_name"]), tokens(h["full_name"])),
                                (day + "|" + sur(a["full_name"]), sur(h["full_name"]))):
                        _IDS[key] = (str(a.get("id") or ""), str(h.get("id") or ""), plain(a["full_name"]))
                        if o.get("away") and o.get("home"):
                            _SCORE[key] = (o["away"], o["home"])
                        if v.get("type"):
                            _HOW[key] = {"type": v.get("type"), "round": v.get("round"), "time": v.get("time"), "scorecard": f.get("scorecard") or ""}
        print("theScore: %d events, %d bouts with lines" % (len(events), len(_SCORE)))
    return _SCORE


CORE = "https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc/events/%s/competitions/%s/status"
CORE_TYPE = {"dq": "DQ", "ko": "KO", "tko": "TKO", "submission": "Submission", "sub": "Submission",
             "decision-unanimous": "Decision - Unanimous", "decision-split": "Decision - Split",
             "decision-majority": "Decision - Majority", "decision": "Decision", "draw": "Draw",
             "no-contest": "No Contest", "nc": "No Contest"}


def core_how(eid, c):
    """How a bout ended, from ESPN's core feed, when theScore has no line for
       it and the summary's details are empty: Osmanli v Akylbek Uulu ended by
       DQ at 2:19 of the first, and the card drew no finish at all (Jose,
       Sep 27, 2026: "why do I need to keep telling you about things like
       this")."""
    try:
        st = get(CORE % (eid, c["id"])) or {}
    except Exception:
        return None
    res = st.get("result") or {}
    name = str(res.get("name") or "").lower()
    if not name or not ((st.get("type") or {}).get("completed")):
        return None
    kind = CORE_TYPE.get(name) or res.get("displayName") or name.upper()
    return {"type": kind, "round": st.get("period") or "", "time": st.get("displayClock") or "", "scorecard": ""}


def main():
    s = pagefile.read()
    sched = json.loads(re.search(r"var SCHED = (\[\[.*?\]\]);", s, re.S).group(1))
    m_f = re.search(r"var FIGHTS = (\[\[.*?\]\]);", s, re.S)
    m_c = re.search(r"var FIGHTCARDS = (\[\[.*?\]\]);", s, re.S)
    old = {f[1]: f for f in json.loads(m_f.group(1))}
    # one read a year: ESPN refuses a range that crosses a new year (400)
    events = []
    for y in range(int(YEAR), NOW.year + AHEAD + 1):
        sb = get("https://site.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard?dates=%d0101-%d1231&limit=1000" % (y, y))
        if sb is None and y <= NOW.year + 1:
            # a year that did not answer is not a year with no cards: writing
            # without it would drop every card in it
            raise SystemExit("ESPN's %d scoreboard did not answer -- nothing written" % y)
        got = (sb or {}).get("events") or []
        events += got
        if not got and y > NOW.year:
            break
    cards, fights, finals, past = [], [], {}, []
    for e in sorted(events, key=lambda e: e["date"]):
        eid = str(e["id"])
        comps = e.get("competitions") or []
        if not comps:
            continue
        cards.append([week_of(sched, e["date"]), eid, e["date"], e.get("name") or e.get("shortName") or ""])
        # any, not all. A card was only written down once every bout on it had
        # finished, so a knockout at seven fifteen reached our own record at
        # midnight with the main event -- and the board showed nothing settled
        # all night (Jose, Sep 22, 2026: "whenever the KO happens it settles
        # there"). The file is rewritten each time another bout ends, so a card
        # fills in through the night. Bouts still to come carry their own
        # status and are drawn as such.
        done = any((((c.get("status") or {}).get("type") or {}).get("state") == "post") for c in comps)
        if done:
            finals[eid] = {"events": [{"id": eid, "name": e.get("name"), "date": e["date"],
                                       "competitions": [{"id": str(c["id"]), "status": c.get("status"), "format": sane(c.get("format") or fmt(eid, c["id"]), c["id"]), "details": [d for d in (c.get("details") or []) if str(((d.get("type") or {}).get("text") or "")).startswith("Unofficial Winner")],
                                                         "competitors": [{"id": x.get("id"), "winner": x.get("winner"), "athlete": {"displayName": (x.get("athlete") or {}).get("displayName")}} for x in c.get("competitors") or []]}
                                                        for c in comps]}]}
        for c in comps:
            xs = c.get("competitors") or []
            if len(xs) != 2:
                continue
            l, r = xs[0], xs[1]
            if any(TBA.match((x.get("athlete") or {}).get("displayName") or "TBA") for x in xs):
                continue
            lid, rid = str(l.get("id") or ""), str(r.get("id") or "")
            row = [eid, str(c["id"]), c.get("date") or e["date"],
                   (l.get("athlete") or {}).get("displayName") or "", lid,
                   (r.get("athlete") or {}).get("displayName") or "", rid,
                   ((c.get("type") or {}).get("abbreviation") or ""), "", "", "", ""]
            prev = old.get(str(c["id"]))
            if prev and len(prev) >= 12 and prev[9]:
                row[8:12] = prev[8:12]          # DraftKings' moneyline and ids stay
                # the names as the board already writes them, so the pricers' name match holds
                row[3], row[5] = prev[3], prev[5]
            elif T(row[2]) < NOW and prev and len(prev) >= 12 and prev[8]:
                # a fought bout whose closing line is already held keeps it:
                # 466 of 485 past bouts were priced again every run (Oct 12, 2026)
                row[8], row[10] = prev[8], prev[10]
            elif T(row[2]) < NOW:
                past.append((row, eid))
            fights.append(row)
    # closing lines for what has been fought, in parallel
    def cl(item):
        row, eid = item
        c = None
        if True:
            # theScore holds every closing line; both names must match plainly, in either order
            lines = score_lines(row[2])
            l, r = plain(row[3]), plain(row[5])
            bl, br = tokens(row[3]), tokens(row[5])
            if (l, r) in lines:
                c = lines[(l, r)]
            elif (r, l) in lines:
                c = lines[(r, l)][::-1]
            elif (bl, br) in lines:
                c = lines[(bl, br)]
            elif (br, bl) in lines:
                c = lines[(br, bl)][::-1]
        if not c:
            # a bout theScore never priced takes ESPN's stored closing line
            c = closing(eid, row[1], row[4], row[6])
        if not c:
            # and failing ESPN, the line bestfightodds' archive kept
            # (build/bfo_odds.py, data/bfo_odds.json; Sep 30, 2026)
            c = bfo_line(row)
        if c:
            row[8], row[10] = c
        return bool(c)
    score_lines("")                              # built once, before the threads share it
    with ThreadPoolExecutor(4) as ex:
        got = sum(1 for ok in ex.map(cl, past) if ok)
    unmatched = [row[3] + " v " + row[5] for row, _ in past if not row[8]]
    if unmatched:
        print("no line found for %d: %s" % (len(unmatched), "; ".join(unmatched[:8])))
    # theScore's ids for the pictures, on every bout, by the names in either order
    score_lines("")
    pictured = 0
    for row in fights:
        l, r = plain(row[3]), plain(row[5]); bl, br = tokens(row[3]), tokens(row[5])
        hit = _IDS.get((l, r)) or _IDS.get((bl, br)) or _IDS.get((r, l)) or _IDS.get((br, bl))
        if hit:
            while len(row) < 14:
                row.append("")
            # theScore's away man is whoever its first name names; keep our left/right
            row[12], row[13] = (hit[0], hit[1]) if hit[2] in (l, bl) else (hit[1], hit[0])
            pictured += 1
    print("theScore pictures tied on %d bouts" % pictured)
    print("events %d (%d finished) | bouts %d | kept DraftKings lines %d | closing lines %d of %d past"
          % (len(cards), len(finals), len(fights), sum(1 for f in fights if f[9]), got, len(past)))
    if DRY:
        return
    s = s[:m_c.start(1)] + json.dumps(cards, separators=(",", ":")) + s[m_c.end(1):]
    m_f = re.search(r"var FIGHTS = (\[\[.*?\]\]);", s, re.S)
    s = s[:m_f.start(1)] + json.dumps(fights, separators=(",", ":")) + s[m_f.end(1):]
    if not pagefile.write(s):
        print("the page changed while this run was reading -- nothing written")
        return
    pagefile.deployable(s)
    os.makedirs(D + "/site/final", exist_ok=True)
    # how each finished bout ended, from theScore, by the two names in either order
    for eid, j in finals.items():
        for c in j["events"][0]["competitions"]:
            names = [plain((x.get("athlete") or {}).get("displayName")) for x in c["competitors"]]
            bags = [tokens((x.get("athlete") or {}).get("displayName")) for x in c["competitors"]]
            if len(names) == 2:
                how = (_HOW.get((names[0], names[1])) or _HOW.get((names[1], names[0])) or
                       _HOW.get((bags[0], bags[1])) or _HOW.get((bags[1], bags[0])))
                if not how:
                    ds = [plain(str((x.get("athlete") or {}).get("displayName") or "").split()[-1]) for x in c["competitors"]]
                    day = email.utils.format_datetime(T(j["events"][0]["date"]))[5:16]
                    how = _HOW.get((day + "|" + ds[0], ds[1])) or _HOW.get((day + "|" + ds[1], ds[0]))
                if not how:
                    how = core_how(eid, c)
                if how:
                    c["how"] = how
        json.dump(j, open(D + "/site/final/mma-%s.json" % eid, "w"), separators=(",", ":"))
    print("methods from theScore: %d of %d finished bouts" % (
        sum(1 for j in finals.values() for c in j["events"][0]["competitions"] if c.get("how")),
        sum(len(j["events"][0]["competitions"]) for j in finals.values())))
    print("written")


if __name__ == "__main__":
    main()
