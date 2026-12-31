"""A finished NBA game keeps its card: the prices it carried and the box score.

   site/nba_cards.json only holds today's and tomorrow's games, so the day
   after a game the page had nothing to draw on its card but the score -- the
   20+ PTS, 2+ 3PM, 10+ REB and 10+ AST rows read as bare icons (Jose,
   Dec 16, 2026: "old NBA finals are blank"). This writes each finished game
   to site/final/nbacard-<id>.json:

     card   the moneyline and every man the card could show, with the
            DraftKings prices he carried (off site/nba_cards.json while it
            still holds the game; nba_cards.py hands a game over here too,
            the moment it drops it)
     box    every man who played: side, name, position, starter, minutes,
            points, threes, rebounds and assists, off ESPN's box score

   The page reads it for a past game: every price that paid turns green, and
   a game with no prices kept shows each side's man with his own numbers.
   A game whose file has both is never asked about again.

       python3 build/nba_final.py          finished games without a full file
       python3 build/nba_final.py --dry    say what it would write
"""
import datetime as dt
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FINAL = os.path.join(D, "site", "final")
CARDS = os.path.join(D, "site", "nba_cards.json")
SEASON = os.path.join(D, "site", "nba.json")
SUM = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event=%s"
DRY = "--dry" in sys.argv
NOW = dt.datetime.now(dt.timezone.utc)
KEEP = ("id", "name", "last", "pos", "inj", "b", "f", "dk", "gp", "pts", "reb", "ast", "tpm", "dd", "t3")
CLUB = ("ab", "name", "full", "color", "rec", "home", "road", "l5")


def path(gid):
    return os.path.join(FINAL, "nbacard-%s.json" % gid)


def load(gid):
    try:
        return json.load(open(path(gid)))
    except (OSError, ValueError):
        return {}


def save(gid, d):
    if DRY:
        return
    os.makedirs(FINAL, exist_ok=True)
    json.dump(d, open(path(gid), "w"), separators=(",", ":"))


def slim(G):
    """what a past card draws: the clubs' colors, the moneyline, the men and their prices"""
    man = lambda p: {k: p[k] for k in KEEP if k in p}
    return {"away": {k: (G.get("away") or {}).get(k) for k in CLUB},
            "home": {k: (G.get("home") or {}).get(k) for k in CLUB},
            "ml": G.get("ml") or {}, "h2h": G.get("h2h") or [], "combo": G.get("combo") or [],
            "players": {s: [man(p) for p in (G.get("players") or {}).get(s, [])] for s in ("away", "home")},
            # the rest of the roster the card swiped through, and who was out
            "bench": {s: [man(p) for p in (G.get("bench") or {}).get(s, [])] for s in ("away", "home")},
            "out": G.get("out") or {}}


def archive(gid, G):
    """nba_cards.py hands a game here as it drops it from its file"""
    d = load(gid)
    if d.get("card") and any(d["card"]["players"].values()):
        return False
    d["card"] = slim(G)
    save(gid, d)
    return True


def context():
    """Each finished game as it stood at the tip, from what the board already
       holds: the clubs' records, home and road splits and last five off
       site/nba.json, and every man's season averages and double-doubles over
       his games before it, off the box scores kept here. A past game's stats
       sheet reads this, and the ticket each man's "t3" (Jose, Dec 16, 2026: DEN @ POR read "-", 0.0 and
       "undefined of undefined"). A double-double is counted on points,
       rebounds and assists, the three the box keeps. Written as "pre"."""
    try:
        days = json.load(open(SEASON)).get("days") or {}
    except (OSError, ValueError):
        return 0
    rows = sorted((r for rs in days.values() for r in rs if r[3] == "post"), key=lambda r: (r[1], r[0]))
    club, men, wrote = {}, {}, 0
    # the ticket's threes, as they stood at the tip, and the club's nickname
    # for its tab, which a game kept without its card does not have
    import nba_box
    log, nick = nba_box.threes_log(nba_box.load(nba_box.CUR)), {}
    for r in rows:
        for T in ((load(str(r[0])).get("card") or {}).get(s) or {} for s in ("away", "home")):
            if T.get("name"):
                nick[T["ab"]] = T["name"]
    wl = lambda a: "%d-%d" % (a[0], a[1])
    for r in rows:
        gid, A, H = str(r[0]), r[5], r[6]
        d = load(gid)
        pre = {}
        for side, T in (("away", A), ("home", H)):
            c = club.setdefault(T[0], {"all": [0, 0], "home": [0, 0], "road": [0, 0], "l5": [], "last": ""})
            # the record ESPN gave the club after its game before this one: a
            # game outside the standings (the Cup final) is then not counted
            pre[side] = {"rec": c["last"] or wl(c["all"]), "home": wl(c["home"]), "road": wl(c["road"]), "l5": c["l5"][-5:]}
            if nick.get(T[0]):
                pre[side]["name"] = nick[T[0]]
        box = d.get("box") or {}
        pre["men"] = {}
        for pid, b in box.items():
            m = men.get(pid)
            if m and m[0]:
                n = float(m[0])
                pre["men"][pid] = {"gp": m[0], "pts": round(m[1] / n, 1), "reb": round(m[2] / n, 1),
                                   "ast": round(m[3] / n, 1), "tpm": round(m[4] / n, 1), "dd": m[5]}
        kept = d.get("card") or {}
        for pid in set(box) | {p["id"] for k in ("players", "bench") for L in (kept.get(k) or {}).values() for p in L}:
            t = nba_box.threes_form(log, pid, r[1], gid)
            if t:
                pre["men"].setdefault(pid, {})["t3"] = t
        if box and d.get("pre") != pre:
            d["pre"] = pre
            save(gid, d)
            wrote += 1
        # then the game itself goes into the running counts
        aw = bool(A[3])
        for side, T, O, won in (("away", A, H, aw), ("home", H, A, not aw)):
            c = club[T[0]]
            c["all"][0 if won else 1] += 1
            c["home" if side == "home" else "road"][0 if won else 1] += 1
            c["l5"].append({"r": "W" if won else "L", "o": O[0], "ha": side})
            c["last"] = T[1] or ""
        for pid, b in box.items():
            if not (b.get("min") or b.get("pts")):
                continue
            m = men.setdefault(pid, [0, 0, 0, 0, 0, 0])
            m[0] += 1; m[1] += b["pts"]; m[2] += b["reb"]; m[3] += b["ast"]; m[4] += b["tpm"]
            m[5] += 1 if sum(1 for k in ("pts", "reb", "ast") if b[k] >= 10) >= 2 else 0
    return wrote


def get(u):
    for i in range(3):
        try:
            r = rq.get(u, impersonate="chrome124", timeout=30)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        time.sleep(1 + i)
    return None


def box(gid):
    """the box score, or None while the game is not over"""
    j = get(SUM % gid)
    if not j:
        return None
    comp = ((j.get("header") or {}).get("competitions") or [{}])[0]
    st = ((comp.get("status") or {}).get("type")) or {}
    if not (st.get("state") == "post" or st.get("completed")):
        return None
    ha = {str((c.get("team") or {}).get("id")): c.get("homeAway") for c in comp.get("competitors") or []}
    out, colors = {}, {}
    for t in (j.get("boxscore") or {}).get("players") or []:
        tm = t.get("team") or {}
        side = ha.get(str(tm.get("id")))
        if side not in ("away", "home"):
            continue
        colors[side] = {"ab": tm.get("abbreviation"), "color": tm.get("color")}
        for blk in t.get("statistics") or []:
            L = blk.get("labels") or blk.get("names") or []
            for a in blk.get("athletes") or []:
                s = a.get("stats") or []
                if not s or a.get("didNotPlay"):
                    continue
                g = lambda n: s[L.index(n)] if n in L and L.index(n) < len(s) else "0"
                num = lambda n: int(float(g(n))) if str(g(n)).replace(".", "", 1).isdigit() else 0
                ath = a.get("athlete") or {}
                nm = ath.get("displayName") or ""
                out[str(ath.get("id"))] = {
                    "s": side, "n": nm, "p": (ath.get("position") or {}).get("abbreviation") or "",
                    "st": 1 if a.get("starter") else 0, "min": num("MIN"),
                    "pts": num("PTS"), "reb": num("REB"), "ast": num("AST"),
                    "tpm": int(str(g("3PT")).split("-")[0] or 0) if str(g("3PT")).split("-")[0].isdigit() else 0}
                # the attempts half of "2-6": the page writes a three as made/attempted (nbCount)
                # and a kept file without it fell back to the made number alone (Dec 22, 2026)
                att = str(g("3PT")).split("-")[1:2]
                if att and att[0].isdigit():
                    out[str(ath.get("id"))]["tpa"] = int(att[0])
            break
    return {"box": out, "clubs": colors} if out else None


def main():
    cards = {}
    try:
        cards = json.load(open(CARDS)).get("games") or {}
    except (OSError, ValueError):
        pass
    post = set()
    try:
        for rs in (json.load(open(SEASON)).get("days") or {}).values():
            post.update(r[0] for r in rs if r[3] == "post")
    except (OSError, ValueError):
        pass
    # a game on the card file that tipped more than two hours ago may be over
    # though the season file has not said so yet
    for g, G in cards.items():
        try:
            if NOW - dt.datetime.fromisoformat(G["when"].replace("Z", "+00:00")) > dt.timedelta(hours=2):
                post.add(g)
        except (KeyError, ValueError, AttributeError):
            pass
    owed = []
    for g in sorted(post):
        d = load(g)
        if "box" not in d or (g in cards and not (d.get("card") and any(d["card"]["players"].values()))
                              and any((cards[g].get("players") or {}).values())):
            owed.append(g)
    with ThreadPoolExecutor(8) as ex:
        got = dict(zip(owed, ex.map(lambda g: box(g) if "box" not in load(g) else {}, owed)))
    wrote = priced = 0
    for g in owed:
        d, b = load(g), got[g]
        if b is None:
            continue          # not over yet, or ESPN did not answer: next run
        if b:
            d["box"] = b["box"]
            d["clubs"] = b["clubs"]
        if g in cards and any((cards[g].get("players") or {}).values()):
            d["card"] = slim(cards[g])
        if d.get("card") and any(d["card"]["players"].values()):
            priced += 1
        save(g, d)
        wrote += 1
    print("nba_final: %d finished games, %d written now (%d with the card's prices, the rest box score only)%s" % (
        len(post), wrote, priced, " -- dry run, nothing written" if DRY else ""))
    print("nba_final: %d games given their standing at the tip" % context())


if __name__ == "__main__":
    main()
