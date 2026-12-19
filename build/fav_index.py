"""Every club and every rostered man, in one file the Add sheet searches.

   The Add favorites sheet asked ESPN from the phone for its clubs and its
   men, and on his iPhone "Texas" came back "Nothing found" (Dec 19, 2026).
   The phone should ask nobody: this reads ESPN's clubs and rosters here and
   writes site/favindex.json, and the sheet searches that file as he types.

       clubs   [sport, ESPN id, name, short name, the board's abbreviation,
                ESPN's abbreviation where it is a different one]
       men     sport -> club's ESPN id -> [ESPN id, name, position]
               (a fighter has no club: "ufc" -> "" -> [id, name, weight class])

   NFL and NBA: every club and its whole roster. College: the FBS clubs
   (ESPN's group 80) and their rosters. UFC: every man on a UFC card in the
   last three years or on one still to come, men's bouts only, with the class
   of his latest bout.

   A written name is not an identifier, so everything is keyed by ESPN's id
   and two men of one name stay two rows; the sheet shows club and position.

   A roster that cannot be read keeps what the file already held for that
   club, so a bad night at ESPN never empties the search. The file carries
   the time it was read ("at"); a run inside a day of that does nothing, so
   three sweeps a day cost one read (--force reads anyway).

   (Jose, Dec 19, 2026: "all team names and rosters for the sports we have
   should populate")
"""
import datetime
import json
import os
import ssl
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(D, "site", "favindex.json")
FRESH = 24 * 3600
UA = {"User-Agent": "Mozilla/5.0"}
SITE = "https://site.api.espn.com/apis/site/v2/sports/"
CORE = "https://sports.core.api.espn.com/v2/sports/"
PATH = {"nfl": "football/nfl", "cfb": "football/college-football", "nba": "basketball/nba"}

try:
    import certifi
    CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:                      # the runner's own bundle is good
    CTX = ssl.create_default_context()


def get(url, tries=3):
    err = None
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            return json.load(urllib.request.urlopen(req, context=CTX, timeout=40))
        except Exception as e:           # noqa: BLE001 -- asked again, then given up on
            err = e
    print("fav_index: could not read %s (%s)" % (url, err))
    return None


def club_ids(lg):
    """The ids of a league's clubs. College is ESPN's FBS group; its plain
       team list is every school in the country, cut off at the limit."""
    if lg == "cfb":
        yr = datetime.date.today().year
        for y in (yr, yr - 1):
            j = get(CORE + "football/leagues/college-football/seasons/%d/types/2/groups/80/teams?limit=400" % y)
            ids = [r["$ref"].split("/teams/")[1].split("?")[0] for r in (j or {}).get("items", [])]
            if len(ids) > 100:
                return ids
        return []
    j = get(SITE + PATH[lg] + "/teams?limit=100") or {}
    ts = (((j.get("sports") or [{}])[0].get("leagues") or [{}])[0]).get("teams") or []
    return [str(x["team"]["id"]) for x in ts]


def roster(lg, cid):
    """(club row, [man rows]) or None when ESPN did not answer."""
    j = get(SITE + PATH[lg] + "/teams/%s/roster" % cid)
    t = (j or {}).get("team")
    if not t or not t.get("displayName"):
        return None
    men, seen = [], set()
    groups = j.get("athletes") or []
    flat = []
    for g in groups:
        flat.extend(g["items"] if isinstance(g, dict) and "items" in g else [g])
    for a in flat:
        pid, name = str(a.get("id") or ""), a.get("displayName") or a.get("fullName") or ""
        if not pid.isdigit() or not name or pid in seen:
            continue
        seen.add(pid)
        men.append([pid, name, (a.get("position") or {}).get("abbreviation") or ""])
    men.sort(key=lambda m: m[1])
    ab = t.get("abbreviation") or ""
    return [lg, str(t["id"]), t["displayName"], t.get("shortDisplayName") or t.get("location") or "", ab, ""], men


def fighters():
    """Every man on a UFC card from three years back to the cards still to
       come: id -> [id, name, class of his latest bout]."""
    out, when = {}, {}
    yr = datetime.date.today().year
    for y in range(yr - 3, yr + 2):
        j = get(SITE + "mma/ufc/scoreboard?dates=%d&limit=1000" % y)
        for e in (j or {}).get("events", []):
            for c in e.get("competitions", []):
                cls = ((c.get("type") or {}).get("abbreviation") or (c.get("type") or {}).get("text") or "").strip()
                if "women" in cls.lower() or cls.lower().startswith("w "):
                    continue             # the board holds men's fights only
                d = c.get("date") or e.get("date") or ""
                for k in c.get("competitors", []):
                    pid = str(k.get("id") or "")
                    name = (k.get("athlete") or {}).get("displayName") or ""
                    if not pid.isdigit() or not name or name.upper() == "TBA":
                        continue
                    if "catch" in cls.lower():
                        cls = ""         # no class of its own: his other bouts say
                    had = (out.get(pid) or ["", "", ""])[2]
                    if pid not in out or d >= when[pid]:
                        out[pid] = [pid, name, cls or had]
                        when[pid] = d
                    elif not had:
                        out[pid][2] = cls
    return sorted(out.values(), key=lambda m: m[1])


def main():
    try:
        old = json.load(open(OUT))
    except (OSError, ValueError):
        old = {}
    if old.get("at") and "--force" not in sys.argv:
        age = (datetime.datetime.now(datetime.timezone.utc)
               - datetime.datetime.fromisoformat(old["at"])).total_seconds()
        if age < FRESH:
            print("fav_index: read %.1f hours ago, left alone" % (age / 3600))
            return
    try:
        board = json.load(open(os.path.join(D, "site", "cfb_names.json")))
    except (OSError, ValueError):
        board = {}
    old_clubs = {(c[0], c[1]): c for c in old.get("clubs", [])}
    old_men = old.get("men", {})
    clubs, men = [], {}
    for lg in ("nfl", "cfb", "nba"):
        ids = club_ids(lg) or [c[1] for c in old.get("clubs", []) if c[0] == lg]
        with ThreadPoolExecutor(6) as ex:
            got = list(ex.map(lambda cid: roster(lg, cid), ids))
        men[lg] = {}
        for cid, r in zip(ids, got):
            if r is None:                # kept as it was
                if (lg, cid) in old_clubs:
                    clubs.append(old_clubs[(lg, cid)])
                    men[lg][cid] = (old_men.get(lg) or {}).get(cid, [])
                continue
            c, ms = r
            if lg == "cfb":              # the abbreviation the board writes
                mine = board.get(c[2]) or board.get(c[3])
                if mine and mine != c[4]:
                    c[5], c[4] = c[4], mine
            ms = ms or (old_men.get(lg) or {}).get(c[1], [])
            if not ms:                   # an all-star side: no club of anyone's
                continue
            clubs.append(c)
            men[lg][c[1]] = ms
    fs = fighters()
    was = (old_men.get("ufc") or {}).get("", [])
    if len(fs) < 0.8 * len(was):         # a year did not answer: add, never drop
        have = {m[0] for m in fs}
        fs = sorted(fs + [m for m in was if m[0] not in have], key=lambda m: m[1])
    men["ufc"] = {"": fs}
    clubs.sort(key=lambda c: (("nfl", "cfb", "nba").index(c[0]), c[2]))
    n_men = sum(len(v) for lg in men for v in men[lg].values())
    if len(clubs) < 150 or n_men < 5000:
        sys.exit("fav_index: only %d clubs and %d men read, nothing written" % (len(clubs), n_men))
    doc = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "clubs": clubs, "men": men}
    tmp = OUT + ".tmp"
    with open(tmp, "w") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    print("fav_index: %d clubs, %d men, %d bytes" % (len(clubs), n_men, os.path.getsize(OUT)))


if __name__ == "__main__":
    main()
