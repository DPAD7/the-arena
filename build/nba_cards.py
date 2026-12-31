"""The NBA player cards: who stands on each side, and DraftKings' prices on him.

   The NBA page draws each game as the passer card, one player a side
   (Jose, Dec 16, 2026). This reads, for the day's games and the next day's:

     DraftKings, per event (league 42648): the moneyline (487), points (1215),
       threes (1218), rebounds (1216), assists (1217), the combos with the
       double- and triple-double (583) and the head-to-heads (1206) -- each
       price with its own selection id, read off the event, never a
       league-wide list
     ESPN: each club's roster and who is out, each priced man's season line
       and his last ten games, each club's record, home and road splits and
       its last five

   and writes site/nba_cards.json, which the page reads. A man DraftKings
   prices is on the card unless ESPN has him out or doubtful; a side with no
   priced man yet (a game DraftKings has not posted) carries the club's
   leading scorers off ESPN, prices empty until they come. In the last hour
   an unpriced man ESPN lists as injured comes off, and the next man takes
   his place: the pregame wakes (120/60/30) run this again. DraftKings'
   name is tied to ESPN's within his own club by whoname.key() (a suffix, an
   accent or a full stop is not another man); a spelling that still differs
   is a recorded fact in data/nba_people.json {"<DK name>|<club>": "<ESPN id>"}.
   A name his club's roster does not answer to is finished in the same run
   (tie(): the one man of the club with his surname and first initial, else
   ESPN's own search, taken only where ESPN has him on this club) and
   recorded there; one no source can name is said loudly at the end.

   Every man DraftKings prices is kept, drawn or not (Dec 24, 2026): the men
   past the card's five, a man ESPN has out whom the book still prices, a
   man with no season line yet go to data/nba_bench.json, which the page
   never reads. build/nba_men.py joins the two for what keeps prices and
   what makes calls.

   The card's wheel holds the roster (Dec 27, 2026), so each game also
   carries, for the page alone, beside "players" and never inside it (every
   script that reads "players" reads the men it always has, and no man is
   kept or called twice):

     "bench"  {"away": [man, ...], "home": [...]}  every other man DraftKings
              prices, whole, in the order that lines the two clubs up best
              after the starters (bench_order)
     "rest"   {"away": [[id, name, last, pos, status], ...], ...}  everyone
              else on the club, whom the book does not price, by name
     "out"    {"away": [[id, name, last, pos, status], ...], ...}  the men
              ESPN has out or doubtful, by name: one is drawn only where he
              has a leg on him, marked

   A man in "players" or "bench" carries "t3", what the ticket draws of him:
   [games, threes made, tried and minutes a game, [[opponent, made, tried],
   ...]], the five games he played before this one, oldest first, "@" on the
   road, all off data/nba_box/ (threes()).

   Each face's eyes are measured once (mediapipe, where it is installed) and
   kept in data/nba_faces.json, so every picture is framed on its own eyes.

       python3 build/nba_cards.py          read and write
       python3 build/nba_cards.py --dry    read and say, write nothing
"""
import datetime as dt
os_env = __import__("os").environ
os_env.setdefault("GLOG_minloglevel", "3"); os_env.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
import json
import os
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import whoname

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(D, "site", "nba_cards.json")
PEOPLE = os.path.join(D, "data", "nba_people.json")
FACES = os.path.join(D, "data", "nba_faces.json")
# every man DraftKings prices who is not drawn on the card: the men past the
# starting five, a man ESPN has out whom the book still prices, a man with no
# season line yet. Kept beside the card, never in the page's own file, so the
# card draws what it drew; the prices kept, the models and the ticket read
# both through build/nba_men.py (Dec 24, 2026)
BENCH = os.path.join(D, "data", "nba_bench.json")
SEARCH = "https://site.web.api.espn.com/apis/common/v3/search?limit=8&type=player&sport=basketball&league=nba&query="
DRY = "--dry" in sys.argv
ET = ZoneInfo("America/New_York")
NOW = dt.datetime.now(dt.timezone.utc)
NASH = "https://sportsbook-nash.draftkings.com/sites/US-MD-SB/api/sportscontent/dkusmd/v1"
LEAGUE = 42648
CATS = (487, 1215, 1218, 1216, 1217, 583, 1206, 1683)
SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
WEB = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/%s/%s"
MILES = {"Points Milestones": "pts", "Rebounds Milestones": "reb", "Assists Milestones": "ast",
         "Three Pointers Made Milestones": "tpm", "Points + Rebounds + Assists Milestones": "pra",
         "Points + Rebounds Milestones": "pr", "Points + Assists Milestones": "pa",
         "Rebounds + Assists Milestones": "ra", "Double-Double": "dd", "Triple-Double": "td"}
# a side DraftKings has priced nobody on yet is drawn from ESPN: the club's
# men by his points a game, this many, the way the NFL cards name both
# passers before any odds (Jose, Dec 16, 2026)
ESPN_MEN = 5
FINAL = os.path.join(D, "site", "final")
S = rq.Session()


def get(u, dk=False):
    for i in range(3):
        try:
            r = S.get(u, impersonate="chrome124", timeout=30)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
        except Exception:
            pass
        time.sleep(1 + i)
    return None


def odds(s):
    return str(((s.get("displayOdds") or {}).get("american")) or "").replace("−", "-")


def espn_games():
    out = []
    for k in (0, 1):
        day = (NOW.astimezone(ET) + dt.timedelta(days=k)).strftime("%Y%m%d")
        j = get(SITE + "/scoreboard?dates=" + day) or {}
        for e in j.get("events", []):
            c = (e.get("competitions") or [{}])[0]
            side = {}
            for t in c.get("competitors", []):
                tm = t.get("team", {})
                rec = {r.get("type") or r.get("name"): r.get("summary") for r in t.get("records", [])}
                side[t["homeAway"]] = {"id": tm.get("id"), "ab": tm.get("abbreviation"), "name": tm.get("name"),
                                       "full": tm.get("displayName"), "color": tm.get("color"),
                                       "rec": rec.get("total") or rec.get("overall") or "",
                                       "home": rec.get("home") or rec.get("Home") or "",
                                       "road": rec.get("road") or rec.get("Road") or ""}
            out.append({"id": str(e["id"]), "when": e.get("date"), "state": (e.get("status", {}).get("type") or {}).get("state"),
                        "away": side.get("away"), "home": side.get("home")})
    return out


def last5(tid):
    j = get(SITE + "/teams/%s/schedule" % tid) or {}
    done = [e for e in j.get("events", []) if ((e.get("competitions") or [{}])[0].get("status", {}).get("type") or {}).get("completed")]
    done.sort(key=lambda e: e.get("date", ""))
    out = []
    for e in done[-5:]:
        c = e["competitions"][0]
        me = [x for x in c["competitors"] if str(x["team"]["id"]) == str(tid)]
        op = [x for x in c["competitors"] if str(x["team"]["id"]) != str(tid)]
        if not me or not op:
            continue
        out.append({"r": "W" if me[0].get("winner") else "L", "o": op[0]["team"].get("abbreviation"), "ha": me[0].get("homeAway")})
    return out


def roster(tid):
    j = get(SITE + "/teams/%s/roster" % tid) or {}
    out = []
    for a in j.get("athletes", []):
        inj = [i.get("status") for i in a.get("injuries", []) if i.get("status")]
        out.append({"id": str(a["id"]), "name": a.get("fullName") or a.get("displayName"),
                    "last": a.get("lastName") or (a.get("fullName") or "").split()[-1],
                    "pos": (a.get("position") or {}).get("abbreviation", ""), "inj": inj[0] if inj else ""})
    return out


def season(pid):
    """His season line and his last ten regular-season games."""
    st = get(WEB % (pid, "stats")) or {}
    cats = {c.get("name"): c for c in st.get("categories", [])}
    av = cats.get("averages") or {}
    rows = av.get("statistics") or []
    if not rows:
        return None
    yr = max(r["season"]["year"] for r in rows)
    row = [r for r in rows if r["season"]["year"] == yr][-1]["stats"]
    L = av.get("labels", [])
    g = lambda k: row[L.index(k)] if k in L else "0"
    try:
        p = {"gp": int(float(g("GP"))), "pts": float(g("PTS")), "reb": float(g("REB")), "ast": float(g("AST")),
             "tpm": float(str(g("3PT")).split("-")[0])}
    except ValueError:
        return None
    p["dd"] = 0
    m = cats.get("miscellaneous")
    if m and "DD2" in m.get("labels", []):
        mr = [x for x in m.get("statistics", []) if x["season"]["year"] == yr]
        if mr:
            p["dd"] = int(float(mr[-1]["stats"][m["labels"].index("DD2")]))
    gl = get(WEB % (pid, "gamelog")) or {}
    EV, GL, log = gl.get("events", {}), gl.get("labels", []), []
    for stt in gl.get("seasonTypes", []):
        if "Regular" not in stt.get("displayName", "") and "Postseason" not in stt.get("displayName", ""):
            continue
        for c in stt.get("categories", []):
            if c.get("type") != "event":
                continue
            for e in c.get("events", []):
                ev = EV.get(e["eventId"])
                if not ev:
                    continue
                x = e["stats"]
                gx = lambda k: x[GL.index(k)]
                d = dt.datetime.fromisoformat(ev["gameDate"].replace("Z", "+00:00")).astimezone(ET)
                try:
                    log.append({"t": ev["gameDate"], "d": "%d/%d" % (d.month, d.day), "h": ev.get("atVs") != "@",
                                "o": (ev.get("opponent") or {}).get("abbreviation", ""), "r": ev.get("gameResult", ""),
                                "sc": ev.get("score", ""), "pts": int(gx("PTS")), "reb": int(gx("REB")),
                                "ast": int(gx("AST")), "tpm": int(str(gx("3PT")).split("-")[0])})
                except (ValueError, IndexError):
                    pass
    log.sort(key=lambda r: r["t"], reverse=True)
    p["log"] = [{k: v for k, v in r.items() if k != "t"} for r in log[:10]]
    return p


def face(pid, faces):
    if pid in faces:
        return faces[pid]
    try:
        import cv2
        import mediapipe as mp
        import numpy as np
    except Exception:
        return None
    r = S.get("https://a.espncdn.com/i/headshots/nba/players/full/%s.png" % pid, impersonate="chrome124", timeout=30)
    if r.status_code != 200:
        return None
    im = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_UNCHANGED)
    if im is None:
        return None
    if im.ndim == 3 and im.shape[2] == 4:
        a = im[:, :, 3:4] / 255.0
        rgb = (im[:, :, :3] * a + 128 * (1 - a)).astype(np.uint8)
    else:
        rgb = im[:, :, :3]
    fd = mp.solutions.face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.4)
    res = fd.process(cv2.cvtColor(rgb, cv2.COLOR_BGR2RGB))
    if not res.detections:
        return None
    d = max(res.detections, key=lambda d: d.score[0])
    kp = d.location_data.relative_keypoints
    f = {"ey": round((kp[0].y + kp[1].y) / 2, 4), "ex": round((kp[0].x + kp[1].x) / 2, 4), "ed": round(abs(kp[0].x - kp[1].x), 4)}
    faces[pid] = f
    return f


def ppg():
    """Points a game for every man, off the season's box scores the board
       keeps (site/final/nbacard-*.json): what orders a club's men when
       DraftKings has priced none of them. No request is made for it."""
    tot = {}
    for f in os.listdir(FINAL) if os.path.isdir(FINAL) else []:
        if not f.startswith("nbacard-"):
            continue
        try:
            box = json.load(open(os.path.join(FINAL, f))).get("box") or {}
        except (OSError, ValueError):
            continue
        for pid, b in box.items():
            if b.get("min") or b.get("pts"):
                t = tot.setdefault(pid, [0, 0])
                t[0] += 1; t[1] += b.get("pts") or 0
    return {pid: t[1] / float(t[0]) for pid, t in tot.items() if t[0]}


def benched(man, t0):
    """Not on the card: ESPN has him out or doubtful, or it is the last hour
       before the tip, DraftKings prices nothing on him and ESPN lists him
       with any injury at all."""
    if man.get("inj") in ("Out", "Doubtful"):
        return True
    return not man.get("dk") and bool(man.get("inj")) and (t0 - NOW) <= dt.timedelta(minutes=60)


def off_card(man, mk, off):
    """a priced man the card does not draw: who he is and DraftKings' prices on him ("off": no call is made on
       him while ESPN has him out or doubtful; his prices are kept all the same)"""
    p = {k: man.get(k, "") for k in ("id", "name", "last", "pos", "inj")}
    p["dk"] = mk
    if off:
        p["off"] = 1
    return p


def even(o):
    """how far a price sits from even money"""
    try:
        n = int(str(o).replace("\u2212", "-"))
    except ValueError:
        return 9.0
    return abs((-n / (-n + 100.0) if n < 0 else 100.0 / (n + 100.0)) - 0.5)


def level(p):
    """What a man is worth on the floor as DraftKings has it: the points rung
       priced nearest even money, else his season average."""
    lad = (p.get("dk") or {}).get("pts") or {}
    return float(min(lad, key=lambda n: (even(lad[n][0]), int(n)))) if lad else float(p.get("pts") or 0)


def bench_order(five, rest, h2h):
    """The bench, each club's in the order that makes the same step on both
       sides an even pair: DraftKings' own head to heads first, the closest
       priced first, then the men left by their points line. Where one club
       draws fewer starters, its first bench men stand across from the other
       club's last starters. five, rest: {"away": [...], "home": [...]}."""
    by = {}
    for h in h2h:
        if h.get("pid"):
            by.setdefault(h["m"], []).append(h)
    pair = {}
    for two in by.values():
        if len(two) == 2:
            k = frozenset(h["pid"] for h in two)
            pair[k] = min(pair.get(k, 9.0), sum(even(h["odds"]) for h in two))
    cost = lambda a, b: (0, pair[frozenset((a["id"], b["id"]))]) if frozenset((a["id"], b["id"])) in pair else (1, abs(level(a) - level(b)))
    left = {s: sorted(rest[s], key=lambda p: -level(p)) for s in ("away", "home")}
    out = {"away": [], "home": []}
    na, nh = len(five["away"]), len(five["home"])
    short, long = ("away", "home") if na < nh else ("home", "away")
    for st in five[long][min(na, nh):]:
        if left[short]:
            m = min(left[short], key=lambda p: cost(p, st))
            left[short].remove(m); out[short].append(m)
    # the pairs the book itself makes, the evenest first
    made = []
    for a, b in sorted(((a, b) for a in left["away"] for b in left["home"] if cost(a, b)[0] == 0), key=lambda x: cost(*x)):
        if a in left["away"] and b in left["home"]:
            left["away"].remove(a); left["home"].remove(b); made.append((a, b))
    # and the rest: both in points order, the longer bench leaving out whoever
    # is hardest to match
    A, B = left["away"], left["home"]
    flip = len(A) > len(B)
    S, T = (B, A) if flip else (A, B)
    best = {(0, j): (0.0, []) for j in range(len(T) + 1)}
    for i in range(1, len(S) + 1):
        for j in range(i, len(T) + 1):
            c, way = best[(i - 1, j - 1)]
            take = (c + abs(level(S[i - 1]) - level(T[j - 1])), way + [(S[i - 1], T[j - 1])])
            best[(i, j)] = min(take, best[(i, j - 1)], key=lambda x: x[0]) if j > i else take
    way = best[(len(S), len(T))][1]
    made += [(t, s) if flip else (s, t) for s, t in way]
    made.sort(key=lambda x: -(level(x[0]) + level(x[1])))
    used = {t["id"] for _, t in way}
    for a, b in made:
        out["away"].append(a); out["home"].append(b)
    out["away" if flip else "home"] += [t for t in T if t["id"] not in used]
    return out


def roster_of(G, rest, ros):
    """Who the page's wheel holds past the starters: G["bench"], G["rest"] and G["out"]"""
    five = {s: [p for p in G["players"][s] if not p.get("b")] for s in ("away", "home")}
    have = {p["id"] for s in five for p in five[s]}
    G["bench"] = bench_order(five, {s: [p for p in rest[s] if p["id"] not in have] for s in ("away", "home")}, G.get("h2h") or [])
    G["out"] = {s: [[m["id"], m["name"], m["last"], m["pos"], m["inj"]] for m in ros.get(G[s]["id"], [])
                    if m["inj"] in ("Out", "Doubtful") and m["id"] not in have and m["id"] not in {p["id"] for p in G["bench"][s]}]
                for s in ("away", "home")}
    held = lambda s: have | {p["id"] for p in G["players"][s] + G["bench"][s]} | {o[0] for o in G["out"][s]}
    G["rest"] = {s: [[m["id"], m["name"], m["last"], m["pos"], m["inj"]] for m in ros.get(G[s]["id"], []) if m["id"] not in held(s)]
                 for s in ("away", "home")}


def whole_bench(B, faces):
    """the kept bench with each man's season line and face, for a game drawn
       before the page carried its bench"""
    men = [(s, p) for s in ("away", "home") for p in B.get(s) or [] if not p.get("off") and not str(p["id"]).startswith("?")]
    with ThreadPoolExecutor(8) as ex:
        lines = list(ex.map(lambda x: season(x[1]["id"]), men))
    out = {"away": [], "home": []}
    for (s, p), sl in zip(men, lines):
        q = dict(p, **(sl or {}))
        q["dk"] = p.get("dk") or {}
        f = face(p["id"], faces)
        if f:
            q["f"] = f
        out[s].append(q)
    return out


def tie(written, T, ros, people):
    """A DraftKings name no man of his club answers to by whoname.key(), finished here and now: the one man of
       the club with his surname and his first initial, else ESPN's own search for the written name, taken only
       where ESPN has that man on this club. What is found is recorded in data/nba_people.json as a fact, so the
       next run reads it there. None where neither names one man."""
    k = whoname.key(written).split()
    if not k:
        return None
    men = ros.get(T["id"], [])
    hit = [m for m in men if (whoname.key(m["name"]).split() or [""])[-1] == k[-1] and whoname.key(m["name"])[:1] == k[0][:1]]
    if len(hit) != 1:
        hit = []
        j = get(SEARCH + urllib.parse.quote(written))
        for it in (j or {}).get("items", []):
            clubs = {str(((r.get("core") or {}).get("id"))) for r in it.get("teamRelationships") or []}
            kk = whoname.key(it.get("displayName")).split()
            if str(T["id"]) in clubs and kk and kk[-1] == k[-1] and kk[0][:1] == k[0][:1]:
                hit.append({"id": str(it["id"]), "name": it.get("displayName"), "last": (it.get("displayName") or "").split()[-1],
                            "pos": (it.get("position") or "") if isinstance(it.get("position"), str) else "", "inj": ""})
        if len(hit) != 1:
            return None
        if not any(m["id"] == hit[0]["id"] for m in men):
            ros.setdefault(T["id"], []).append(hit[0])
        else:
            hit = [m for m in men if m["id"] == hit[0]["id"]]
    people["%s|%s" % (written, T["ab"])] = hit[0]["id"]
    print("nba_cards: tied %s (%s) to %s, ESPN %s -- recorded in data/nba_people.json" % (written, T["ab"], hit[0]["name"], hit[0]["id"]))
    return hit[0]


def espn_side(G, s, T, ros, pts, old, faces, t0):
    """A side with no priced man: the club's leading scorers off ESPN, each
       with his season line, an empty price for every row until DraftKings
       posts. A man already drawn this way is not read again."""
    had = {p["id"]: p for p in ((old or {}).get("players") or {}).get(s, []) if not p.get("dk")}
    pick = [m for m in ros.get(T["id"], []) if not benched(m, t0) and m["id"] in pts]
    pick.sort(key=lambda m: -pts[m["id"]])
    pick = pick[:ESPN_MEN]
    fresh = [m for m in pick if m["id"] not in had]
    with ThreadPoolExecutor(8) as ex:
        lines = dict(zip([m["id"] for m in fresh], ex.map(lambda m: season(m["id"]), fresh)))
    for m in pick:
        sl = lines.get(m["id"])
        if m["id"] in had:
            p = dict(had[m["id"]], inj=m["inj"])
        elif sl:
            p = dict(m, **sl)
        else:
            continue
        p["dk"] = {}
        f = face(m["id"], faces)
        if f:
            p["f"] = f
        G["players"][s].append(p)


def checked_in(gid, G, faces, ros):
    """A game under way: every man ESPN's box score has checked in joins his
       side, starters first and the bench after, each with his season line and
       whatever prices he was drawn with (none for a man DraftKings never
       priced). A man who did not play is not added."""
    j = get(SITE + "/summary?event=" + gid) or {}
    ab = {G["away"]["ab"]: "away", G["home"]["ab"]: "home"}
    box = {}
    for t in (j.get("boxscore") or {}).get("players", []):
        s = ab.get((t.get("team") or {}).get("abbreviation"))
        if not s:
            continue
        for st in t.get("statistics", [])[:1]:
            for a in st.get("athletes", []):
                st0 = bool(a.get("starter"))
                try:
                    mins = float((a.get("stats") or ["0"])[0] or 0)
                except ValueError:
                    mins = 0
                # the bench shows once he has checked in: minutes on the box
                if a.get("didNotPlay") or not (st0 or mins > 0):
                    continue
                box.setdefault(s, []).append((str(a["athlete"]["id"]), st0, a["athlete"]))
    for s, men in box.items():
        on = {m[0] for m in men}
        G["players"][s] = [p for p in G["players"][s] if p["id"] in on]
        rid = {m["id"]: m for m in ros.get(G[s]["id"], [])}
        for p in G["players"][s]:
            if p["id"] in rid:
                p.update({k: rid[p["id"]][k] for k in ("name", "last", "pos")})
        have = {p["id"] for p in G["players"][s]}
        fresh = [m for m in men if m[0] not in have]
        with ThreadPoolExecutor(8) as ex:
            lines = dict(zip([m[0] for m in fresh], ex.map(lambda m: season(m[0]), fresh)))
        for pid, _, a in fresh:
            sl = lines.get(pid)
            if not sl:
                continue
            man = [m for m in ros.get(G[s]["id"], []) if m["id"] == pid]
            if not man:
                continue                 # his club's roster names him, never the box line
            p = dict(man[0], inj="", **sl)
            p["dk"] = {}
            p["b"] = 1                   # off the bench: the page keeps the starters ahead of him
            f = face(pid, faces)
            if f:
                p["f"] = f
            G["players"][s].append(p)
        five = {pid for pid, st, _ in men if st}
        G["players"][s].sort(key=lambda p: p["id"] not in five)  # stable: the bench keeps its order
        for p in G["players"][s]:
            if p["id"] in five:
                p.pop("b", None)


def threes(games):
    """Each man's threes for the ticket: his averages and his last five games
       before this one, as "t3" (nba_box.threes_form). The box store is brought
       up to the last final first, so no bar is a game behind (Dec 31, 2026)"""
    import nba_box
    try:
        B, _ = nba_box.fill(nba_box.CUR, nba_box.current_ids())
    except Exception as e:
        print("nba_cards: the box store was not brought up to date (%s)" % e)
        B = nba_box.load(nba_box.CUR)
    log = nba_box.threes_log(B)
    for gid, G in games.items():
        for part in ("players", "bench"):
            for men in (G.get(part) or {}).values():
                for p in men:
                    t = nba_box.threes_form(log, p["id"], G["when"], gid)
                    if t:
                        p["t3"] = t
                    else:
                        p.pop("t3", None)


def main():
    people = json.load(open(PEOPLE)) if os.path.exists(PEOPLE) else {}
    faces = json.load(open(FACES)) if os.path.exists(FACES) else {}
    games = [g for g in espn_games() if g["away"] and g["home"]]
    lg = get(NASH + "/leagues/%d" % LEAGUE) or {}
    dkev = lg.get("events", [])
    if not dkev:
        print("nba_cards: DraftKings answered with no NBA events -- nothing priced")
    try:
        oldb = json.load(open(BENCH)).get("games") or {}
    except (OSError, ValueError):
        oldb = {}
    bench, npeople = {}, len(people)
    old = {}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT)).get("games", {})
        except Exception:
            old = {}
    out, untied = {}, []
    pts = ppg()
    NEWS = os.path.join(D, "data", "nba_news.json")
    try:
        start = set(str(k) for k in (json.load(open(NEWS)).get("start") or {}))
    except (OSError, ValueError):
        start = set()
    teams = {}
    for g in games:
        for s in ("away", "home"):
            teams[g[s]["id"]] = None
    with ThreadPoolExecutor(8) as ex:
        l5 = dict(zip(teams, ex.map(last5, teams)))
        ros = dict(zip(teams, ex.map(roster, teams)))
    for g in games:
        # a game under way or over keeps what it was drawn with
        if g["state"] != "pre" and g["id"] in old:
            out[g["id"]] = old[g["id"]]
            if g["id"] in oldb:
                bench[g["id"]] = oldb[g["id"]]
            if "rest" not in out[g["id"]]:
                roster_of(out[g["id"]], whole_bench(oldb.get(g["id"]) or {}, faces), ros)
            if g["state"] == "in":
                checked_in(g["id"], out[g["id"]], faces, ros)
            continue
        A, H = g["away"], g["home"]
        t0 = dt.datetime.fromisoformat(g["when"].replace("Z", "+00:00"))
        ev = None
        for e in dkev:
            nm = {(p.get("metadata") or {}).get("rosettaTeamName", "").lower(): p.get("venueRole") for p in e.get("participants", [])}
            try:
                t1 = dt.datetime.fromisoformat(e["startEventDate"][:19] + "+00:00")
            except Exception:
                continue
            if nm.get(A["name"].lower()) == "Away" and nm.get(H["name"].lower()) == "Home" and abs((t1 - t0).total_seconds()) < 12 * 3600:
                ev = e
                break
        G = {"dk": ev["id"] if ev else "", "when": g["when"],
             "away": dict(A, l5=l5.get(A["id"], [])), "home": dict(H, l5=l5.get(H["id"], [])),
             "ml": {}, "h2h": [], "players": {"away": [], "home": []}}
        out[g["id"]] = G
        if not ev:
            for s, T in (("away", A), ("home", H)):
                espn_side(G, s, T, ros, pts, old.get(g["id"]), faces, t0)
            print("  %s @ %s: no DraftKings event yet -- drawn from ESPN, men %d/%d" % (
                A["ab"], H["ab"], len(G["players"]["away"]), len(G["players"]["home"])))
            roster_of(G, {"away": [], "home": []}, ros)
            continue
        cat = {}
        with ThreadPoolExecutor(7) as ex:
            for c, d in zip(CATS, ex.map(lambda c: get(NASH + "/events/%s/categories/%d" % (ev["id"], c)), CATS)):
                cat[c] = d or {}
        idx = {}
        for s, T in (("away", A), ("home", H)):
            for p in ros.get(T["id"], []):
                idx.setdefault((s, whoname.key(p["name"])), []).append(p)

        seen = {}

        def who(part):
            s = {"AwayPlayer": "away", "HomePlayer": "home"}.get(part.get("venueRole"))
            if not s:
                return None, None
            if (s, part["name"]) not in seen:
                seen[(s, part["name"])] = who1(s, part["name"])
            return s, seen[(s, part["name"])]

        def who1(s, written):
            T = A if s == "away" else H
            pin = people.get("%s|%s" % (written, T["ab"]))
            if pin:
                hit = [p for p in ros.get(T["id"], []) if p["id"] == str(pin)]
                if hit:
                    return hit[0]
            else:
                hit = idx.get((s, whoname.key(written)), [])
                if len(hit) == 1:
                    return hit[0]
            # a name his club's roster does not answer to is finished in this run (tie), never left as an item;
            # one no source can name is kept under his written name, prices and all, and said at the end
            m = tie(written, T, ros, people)
            if m:
                return m
            untied.append("%s (%s)" % (written, T["ab"]))
            return {"id": "?" + written, "name": written, "last": written.split()[-1], "pos": "", "inj": "", "untied": 1}

        dk, comb, men = {}, [], {}
        for c, d in cat.items():
            ms = {m["id"]: m for m in d.get("markets", [])}
            for s in d.get("selections", []):
                m = ms.get(s.get("marketId"))
                if not m:
                    continue
                mt = (m.get("marketType") or {}).get("name", "")
                am = odds(s)
                if not am:
                    continue
                if c == 487 and m.get("name") == "Moneyline":
                    side = "away" if s.get("outcomeType") == "Away" or str(s.get("label", "")).startswith(A["ab"]) else "home"
                    for part in s.get("participants", []):
                        if part.get("venueRole") in ("Away", "Home"):
                            side = part["venueRole"].lower()
                    G["ml"][side] = [am, s["id"]]
                    continue
                if "1st" in m.get("name", "") or "Quarter" in m.get("name", ""):
                    continue
                # two men's points together: "A & B - Combined Total Points",
                # each line "40+"; both names tied in their clubs or no row
                if mt == "Combined Total Points in Game":
                    two = m.get("name", "").split(" - ")[0].split(" & ")
                    lab = str(s.get("label", "")).rstrip("+")
                    if len(two) == 2 and lab.isdigit():
                        comb.append((two, lab, [am, s["id"]]))
                    continue
                k = MILES.get(mt)
                parts = s.get("participants") or []
                if k and parts:
                    side, p = who(parts[0])
                    if not p:
                        continue
                    men[(side, p["id"])] = p
                    o = dk.setdefault((side, p["id"]), {})
                    if k in ("dd", "td"):
                        if str(s.get("label", "")).lower() in ("yes", "") or "yes" in str(s.get("label", "")).lower():
                            o[k] = [am, s["id"]]
                    elif s.get("milestoneValue") is not None:
                        o.setdefault(k, {})[str(int(s["milestoneValue"]))] = [am, s["id"]]
                elif mt.endswith("H2H ML") and parts:  # no spreads (Jose, Dec 16, 2026)
                    side, p = who(parts[0])
                    G["h2h"].append({"m": m["id"], "type": mt, "pid": p["id"] if p and not p.get("untied") else None, "odds": am,
                                     "line": s.get("points"), "sel": s["id"]})
        # the combined points, tied the way a priced man is
        byname = {}
        for (s, k), L in idx.items():
            if len(L) == 1:
                byname.setdefault(k, []).append(L[0]["id"])
        cm = {}
        for two, lab, slot in comb:
            ids = [byname.get(whoname.key(n), []) for n in two]
            if all(len(x) == 1 for x in ids):
                cm.setdefault((ids[0][0], ids[1][0]), {})[lab] = slot
        G["combo"] = [{"k": "pts", "a": a, "b": b, "ln": ln} for (a, b), ln in cm.items()]
        want = [(s, pid) for (s, pid) in dk if not pid.startswith("?")]
        with ThreadPoolExecutor(8) as ex:
            lines = dict(zip(want, ex.map(lambda w: season(w[1]), want)))
        B = bench[g["id"]] = {"away": [], "home": []}
        for (s, pid), mk in dk.items():
            man = men[(s, pid)]
            # off the card, and his prices kept: ESPN has him out or doubtful (no call while it does), no source
            # names him, or ESPN has no season line for him yet
            if man.get("untied") or benched(dict(man, dk=mk), t0):
                # a man NBA.com has in tonight's starting five is not out, whatever ESPN's list still says
                B[s].append(off_card(man, mk, man.get("untied") or pid not in start))
                continue
            sl = lines.get((s, pid))
            if not sl:
                B[s].append(off_card(man, mk, False))
                continue
            p = dict(man, **sl)
            p["dk"] = mk
            f = face(pid, faces)
            if f:
                p["f"] = f
            G["players"][s].append(p)
        rest = {"away": [], "home": []}
        for s in ("away", "home"):
            # the man with the most of DraftKings' markets on him first, his
            # points ladder reaching highest breaking a tie
            G["players"][s].sort(key=lambda p: (-len(p["dk"]), -max([int(x) for x in p["dk"].get("pts", {})] or [0]), -p["pts"]))
            # before the tip, the starting five only: NBA.com's lineup when it
            # is posted, else the five DraftKings prices most; the bench joins
            # once he checks in (checked_in) (Jose, Dec 18, 2026)
            five = [p for p in G["players"][s] if p["id"] in start]
            five = five or G["players"][s][:ESPN_MEN]
            # every other priced man is kept off the card, in DraftKings' order
            rest[s] = [p for p in G["players"][s] if p not in five]
            # (a man with no season line yet is on the card's roster all the same)
            rest[s] += [dict(p) for p in B[s] if not p.get("off") and not str(p["id"]).startswith("?")]
            B[s] = [off_card(p, p["dk"], False) for p in G["players"][s] if p not in five] + B[s]
            G["players"][s] = five
            # DraftKings up with nobody priced on this side yet: ESPN's men
            if not G["players"][s]:
                espn_side(G, s, A if s == "away" else H, ros, pts, old.get(g["id"]), faces, t0)
        roster_of(G, rest, ros)
        print("  %s @ %s  dk %s  ML %s/%s  men %d/%d  off the card %d/%d  %s v %s" % (
            A["ab"], H["ab"], ev["id"], (G["ml"].get("away") or ["-"])[0], (G["ml"].get("home") or ["-"])[0],
            len(G["players"]["away"]), len(G["players"]["home"]), len(B["away"]), len(B["home"]),
            (G["players"]["away"] or [{"last": "-"}])[0]["last"], (G["players"]["home"] or [{"last": "-"}])[0]["last"]))
    if untied:
        print("nba_cards: UNTIED -- %d DraftKings names with no ESPN man in their club: %s" %
              (len(set(untied)), ", ".join(sorted(set(untied)))))
    if DRY:
        print("dry run -- nothing written")
        return
    # a game leaving this file keeps its card: nba_final.py writes the prices
    # it carried to site/final/nbacard-<id>.json, so a past day still draws
    # them (Jose, Dec 16, 2026: "old NBA finals are blank")
    import nba_final
    kept = [g for g, G in old.items() if g not in out and nba_final.archive(g, G)]
    if kept:
        print("nba_cards: %d finished games kept in site/final/nbacard-*.json" % len(kept))
    # each man's last ten games are not sent: a held face opens his own page
    # now, and they were a sixth of what every device loads. The roster took
    # their room (Dec 27, 2026)
    for G in out.values():
        for part in ("players", "bench"):
            for men in (G.get(part) or {}).values():
                for p in men:
                    p.pop("log", None)
    threes(out)
    json.dump({"at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "games": out}, open(OUT, "w"), separators=(",", ":"))
    json.dump({"at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "games": {g: b for g, b in bench.items() if g in out}}, open(BENCH, "w"), separators=(",", ":"))
    if len(people) != npeople:
        json.dump(people, open(PEOPLE, "w"), indent=1, sort_keys=True)
    json.dump(faces, open(FACES, "w"), indent=0, sort_keys=True)
    print("site/nba_cards.json: %d games" % len(out))


if __name__ == "__main__":
    main()
