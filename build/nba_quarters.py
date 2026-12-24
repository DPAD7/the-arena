"""When each NBA man gets his numbers: every game cut in six-minute stretches,
and a profile a man built from them (Jose, Dec 23, 2026: "one thing we missed
was when they hit their shots").

The prop model reads a game as one block, and the tracker's live percent
spread a man's night evenly over 48 minutes. Neither is how a night goes: a
starter sits to open the second and the fourth, a shooter's threes come with
his own unit, and a game that is over by the third takes the fourth away
from the men who decided it. ESPN's play-by-play has every basket, rebound,
assist and substitution with its quarter and clock, so this keeps, for every
finished game,

  data/nba_q/<season>.json.gz   {gid: {"d": date, "a": away, "h": home,
        "mg": [home lead at the end of each of the eight six-minute
               stretches of regulation], "ot": overtimes played,
        "ml": [the moneyline ESPN shows, away and home] or null,
        "p": {pid: [side (0 away, 1 home), started,
                    then nine stretches (Q1a Q1b Q2a ... Q4b, OT) of six:
                    seconds on the floor, points, rebounds, assists,
                    threes made, threes tried]}}}

  seconds on the floor are worked out from the substitutions: the first
  quarter's five are the starters; a later quarter's five are the men who
  did something, or were taken off, before anyone came on for them, filled
  from the five who ended the quarter before. They are then scaled to the
  minutes the box score gives him, so a night's seconds add up to his line.

and from this season's games, data/nba_quarters.json:

  "men"   {pid: {"g": games, "role": "G1" (position, 1 a starter, 0 not),
                 "q": {"min" "tpa" "tpm" "pts" "reb" "ast": [Q1..Q4 a game]},
                 "share": {stat: [the part of his night in each quarter]},
                 "left": {stat: [the part of his night still to come at the
                          end of each six-minute stretch, 0:00 to 48:00]},
                 "q4": {"close": [games, his fourth-quarter minutes, and
                                  his fourth-quarter share of pts reb ast
                                  tpm in them], "mid": ..., "wide": ...},
                                  by the lead after three: 0-9, 10-19, 20+
                 "behind": {stat: [games he was under his own first-half
                                   usual, what he then got after the half,
                                   what he usually gets after the half]}}}
  "roles" the same for each role's men together: what a man with few games
          is drawn toward
  "live"  the tracker's rule for a lopsided game (build/nba_quarters_live.py):
          for each stat and each six-minute mark from the half on, how far a
          starter's rest of the night falls with the lead; "on" names the
          stats the tracker reads it for

A man's own numbers are drawn toward his role's by FLOOR games' worth: at
FLOOR games he is half himself, half his role (the sample floor; a man with
none is all role).

The site reads none of this directly: build/live_pct.py folds each man's
starter flag and the "live" rule into site/livepct.json for the games still to be
settled.

    python3 build/nba_quarters.py            this season's new finals, then the profiles
    python3 build/nba_quarters.py --all      last season's games as well (once)
    python3 build/nba_quarters.py --check    the kept stretches against the box scores
"""
import gzip
import json
import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(D, "data", "nba_q")
BOX = os.path.join(D, "data", "nba_box")
OUT = os.path.join(D, "data", "nba_quarters.json")
SUM = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event=%s"
CUR = 2027
FLOOR = 10          # games' worth of his role a man is drawn toward
NSEG = 9            # eight six-minute stretches and overtime
STATS = ("pts", "reb", "ast", "tpm")
COL = {"sec": 0, "pts": 1, "reb": 2, "ast": 3, "tpm": 4, "tpa": 5}


def path(season):
    return os.path.join(DIR, "%d.json.gz" % season)


def load(season):
    try:
        return json.load(gzip.open(path(season), "rt"))
    except (OSError, ValueError, EOFError):
        return {}


def keep(season, games):
    os.makedirs(DIR, exist_ok=True)
    with gzip.GzipFile(path(season), "w", mtime=0) as f:
        f.write(json.dumps(games, separators=(",", ":"), sort_keys=True).encode())


def box(season):
    try:
        return json.load(open(os.path.join(BOX, "%d.json" % season)))
    except (OSError, ValueError):
        return {}


def fetch(gid):
    """ESPN's summary of one game. curl, so it reads the same on the runner
       and on a Mac whose Python has no certificates."""
    for _ in range(3):
        try:
            b = subprocess.run(["curl", "-s", "--compressed", "--max-time", "40", SUM % gid], capture_output=True, timeout=60).stdout
            j = json.loads(b)
            if j.get("plays"):
                return j
        except (ValueError, OSError, subprocess.SubprocessError):
            pass
    return None


def secs(clock):
    cs = str(clock or "").split(":")
    try:
        return int(cs[0]) * 60 + float(cs[1]) if len(cs) > 1 else float(cs[0])
    except ValueError:
        return 0.0


def cut(j, boxrow=None):
    """One summary -> the game's record (see the top). boxrow: the box score
       already kept for it (nba_box.py), whose minutes the seconds are scaled
       to."""
    comp = ((j.get("header") or {}).get("competitions") or [{}])[0]
    if not (((comp.get("status") or {}).get("type") or {}).get("completed")):
        return None
    side_of, ab = {}, {}
    for c in comp.get("competitors", []):
        s = 1 if c.get("homeAway") == "home" else 0
        side_of[str((c.get("team") or {}).get("id"))] = s
        ab[s] = (c.get("team") or {}).get("abbreviation")
    men, start = {}, {0: set(), 1: set()}
    for t in (j.get("boxscore") or {}).get("players", []):
        s = side_of.get(str((t.get("team") or {}).get("id")))
        for st in t.get("statistics", [])[:1]:
            for a in st.get("athletes", []):
                pid = str((a.get("athlete") or {}).get("id"))
                if a.get("didNotPlay") or not a.get("stats"):
                    continue
                men[pid] = s
                if a.get("starter"):
                    start[s].add(pid)
    if not men or len(side_of) != 2:
        return None
    rec = {p: [[0.0, 0, 0, 0, 0, 0] for _ in range(NSEG)] for p in men}
    plays = j.get("plays") or []
    # the stretch a play falls in: a quarter's first six minutes or its last
    def seg(n, left):
        return 8 if n > 4 else (n - 1) * 2 + (0 if left > 360 else 1)
    mg, ot = [None] * 8, 0
    by_per = {}
    for pl in plays:
        n = (pl.get("period") or {}).get("number") or 0
        if not n:
            continue
        left = secs((pl.get("clock") or {}).get("displayValue"))
        by_per.setdefault(n, []).append((left, pl))
        ot = max(ot, n - 4)
        k = seg(n, left)
        if k < 8 and pl.get("homeScore") is not None:
            mg[k] = int(pl.get("homeScore") or 0) - int(pl.get("awayScore") or 0)
        P = [str((x.get("athlete") or {}).get("id") or "") for x in pl.get("participants") or []]
        a0 = P[0] if P else ""
        tx, ty = str(pl.get("text") or ""), str((pl.get("type") or {}).get("text") or "")
        if a0 not in rec or ty == "Substitution":
            continue
        r = rec[a0][k]
        ft = "free throw" in tx.lower() or ty.startswith("Free Throw")
        made = bool(pl.get("scoringPlay"))
        made3 = made and int(pl.get("scoreValue") or 0) == 3 and not ft
        if made:
            r[COL["pts"]] += int(pl.get("scoreValue") or 0)
        if made3 or (not ft and (pl.get("pointsAttempted") == 3 or "three point" in tx.lower())):
            r[COL["tpa"]] += 1
            if made3:
                r[COL["tpm"]] += 1
        if "Rebound" in ty:
            r[COL["reb"]] += 1
        if made and len(P) > 1 and P[1] in rec and "assists)" in tx:
            rec[P[1]][k][COL["ast"]] += 1
    for i in range(8):          # a stretch with no play keeps the lead before it
        if mg[i] is None:
            mg[i] = mg[i - 1] if i and mg[i - 1] is not None else 0
    # who is on the floor, a quarter at a time
    on_end = {0: set(start[0]), 1: set(start[1])}
    for n in sorted(by_per):
        L = 720.0 if n <= 4 else 300.0
        evs = by_per[n]
        five = {0: set(), 1: set()}
        if n == 1:
            five = {0: set(start[0]), 1: set(start[1])}
        else:
            came = set()
            for left, pl in evs:
                P = [str((x.get("athlete") or {}).get("id") or "") for x in pl.get("participants") or []]
                ty = str((pl.get("type") or {}).get("text") or "")
                if ty == "Substitution":
                    if len(P) > 1:
                        if P[1] in men and P[1] not in came:
                            five[men[P[1]]].add(P[1])
                        came.add(P[0])
                        came.add(P[1])
                    continue
                if "Technical" in ty or "Ejection" in ty or "Timeout" in ty or "Challenge" in ty or "Review" in ty:
                    continue
                for p in P[:2] if "Jumpball" not in ty else P[:3]:
                    if p in men and p not in came:
                        five[men[p]].add(p)
                        came.add(p)
            for s in (0, 1):
                for p in sorted(on_end[s]):
                    if len(five[s]) >= 5:
                        break
                    if p not in came:
                        five[s].add(p)
        on = {p: L for s in (0, 1) for p in five[s]}      # the clock he came on at
        cur = {0: set(five[0]), 1: set(five[1])}

        def credit(p, t0, t1):
            # on the floor from t0 down to t1 (seconds left in the quarter)
            if p not in rec or t0 <= t1:
                return
            if n > 4:
                rec[p][8][0] += t0 - t1
                return
            b = (n - 1) * 2
            hi = max(0.0, t0 - max(t1, 360.0))
            lo = max(0.0, min(t0, 360.0) - t1)
            rec[p][b][0] += hi
            rec[p][b + 1][0] += lo
        for left, pl in evs:
            if str((pl.get("type") or {}).get("text") or "") != "Substitution":
                continue
            P = [str((x.get("athlete") or {}).get("id") or "") for x in pl.get("participants") or []]
            if len(P) < 2:
                continue
            i, o = P[0], P[1]
            if o in on:
                credit(o, on.pop(o), left)
            if o in men:
                cur[men[o]].discard(o)
            if i in men:
                on[i] = left
                cur[men[i]].add(i)
        for p, t0 in on.items():
            credit(p, t0, 0.0)
        on_end = cur
    # scale to the box score's minutes
    bm = {str(r[0]): r[4] for r in (boxrow[5] if boxrow else [])}
    out = {}
    for p, sg in rec.items():
        tot = sum(x[0] for x in sg)
        want = bm.get(p)
        f = (want * 60.0 / tot) if want and tot > 0 else 1.0
        flat = [men[p], 1 if p in start[men[p]] else 0]
        for x in sg:
            flat += [int(round(min(x[0] * f, 360.0 if x is not sg[8] else 1e9))), x[1], x[2], x[3], x[4], x[5]]
        out[p] = flat
    # the moneyline ESPN shows for it (DraftKings', as it closed), away then home
    pc = ((j.get("pickcenter") or [{}]) or [{}])[0]
    ml = [(pc.get("awayTeamOdds") or {}).get("moneyLine"), (pc.get("homeTeamOdds") or {}).get("moneyLine")]
    return {"d": str(comp.get("date") or "")[:10], "a": ab.get(0), "h": ab.get(1), "mg": mg, "ot": ot, "p": out,
            "ml": ml if None not in ml else None}


def fill(season, say=None):
    B = box(season)
    have = load(season)
    need = [g for g in sorted(B) if g not in have]
    n = 0
    for i in range(0, len(need), 40):
        part = need[i:i + 40]
        with ThreadPoolExecutor(8) as ex:
            got = list(ex.map(fetch, part))
        for g, j in zip(part, got):
            r = cut(j, B[g]) if j else None
            if r:
                r["d"] = str(B[g][0])[:10] or r["d"]
                have[g] = r
                n += 1
        keep(season, have)
        if say:
            say(season, min(i + 40, len(need)), len(need))
    return have, n


# ------------------------------------------------------------ the profiles
def segs(row):
    """a man's kept row -> nine stretches of six"""
    return [row[2 + 6 * i: 8 + 6 * i] for i in range(NSEG)]


def lead_band(m):
    m = abs(m)
    return "close" if m < 10 else "mid" if m < 20 else "wide"


def tally(games, posof):
    """Each man's sums over his games, and each role's. A game adds, per man:
       per stretch the six counts; by the lead after three, his fourth; and
       his halves."""
    men = {}
    for gid in sorted(games, key=lambda g: (games[g]["d"], g)):
        G = games[gid]
        band = lead_band(G["mg"][5])
        for pid, row in G["p"].items():
            m = men.setdefault(pid, {"g": 0, "st": 0, "seg": [[0.0] * 6 for _ in range(NSEG)],
                                     "q4": {b: [0] + [0.0] * 10 for b in ("close", "mid", "wide")}, "half": []})
            sg = segs(row)
            m["g"] += 1
            m["st"] += row[1]
            for i in range(NSEG):
                for c in range(6):
                    m["seg"][i][c] += sg[i][c]
            q4 = [sg[6][c] + sg[7][c] for c in range(6)]
            tot = [sum(sg[i][c] for i in range(NSEG)) for c in range(6)]
            b = m["q4"][band]
            b[0] += 1
            b[1] += q4[0]
            for k, s in enumerate(STATS):
                b[2 + k] += q4[COL[s]]
                b[6 + k] += tot[COL[s]]
            m["half"].append([[sum(sg[i][COL[s]] for i in range(4)) for s in STATS],
                              [sum(sg[i][COL[s]] for i in range(4, NSEG)) for s in STATS]])
    for pid, m in men.items():
        m["role"] = (posof.get(pid) or "F") + ("1" if m["st"] * 2 > m["g"] else "0")
    return men


def left_curve(seg, col, role_left=None, games=0, k=FLOOR):
    """the part of the night still to come at each six-minute mark (nine
       numbers, 1 at the tip, 0 at the horn; overtime counts with the last
       stretch), drawn toward the role's by k games"""
    v = [seg[i][col] for i in range(8)]
    v[7] += seg[8][col]
    tot = sum(v)
    out = [1.0]
    run = 0.0
    for i in range(8):
        run += v[i]
        out.append(1 - run / tot if tot else (role_left[i + 1] if role_left else 1 - (i + 1) / 8))
    if role_left and tot:
        w = games / (games + k) if games else 0.0
        out = [w * a + (1 - w) * b for a, b in zip(out, role_left)]
    elif role_left:
        out = list(role_left)
    return out


def role_tables(men):
    R = {}
    for pid, m in men.items():
        r = R.setdefault(m["role"], {"g": 0, "n": 0, "seg": [[0.0] * 6 for _ in range(NSEG)],
                                     "q4": {b: [0] + [0.0] * 10 for b in ("close", "mid", "wide")}})
        r["g"] += m["g"]
        r["n"] += 1
        for i in range(NSEG):
            for c in range(6):
                r["seg"][i][c] += m["seg"][i][c]
        for b in r["q4"]:
            for i in range(11):
                r["q4"][b][i] += m["q4"][b][i]
    return R


def q4_line(b):
    """[games, fourth-quarter minutes a game, the fourth's share of pts reb ast tpm]"""
    g = b[0]
    return [g, round(b[1] / 60.0 / g, 1) if g else None] + [round(b[2 + k] / b[6 + k], 3) if b[6 + k] else None for k in range(4)]


def profile(m, R):
    """one man's (or one role's) profile from his sums; R: his role's sums to draw toward, None for a role"""
    g = m["g"] or 1
    seg = m["seg"]
    quarter = lambda c: [(seg[2 * q][c] + seg[2 * q + 1][c]) / g for q in range(4)]
    o = {"g": m["g"], "q": {"min": [round(x / 60.0, 1) for x in quarter(0)]}}
    for s in ("tpa", "tpm", "pts", "reb", "ast"):
        o["q"][s] = [round(x, 2) for x in quarter(COL[s])]
    o["share"], o["left"] = {}, {}
    for s in ("min",) + STATS + ("tpa",):
        c = COL["sec" if s == "min" else s]
        rl = left_curve(R["seg"], c) if R else None
        lf = left_curve(seg, c, rl, m["g"])
        o["left"][s] = [round(x, 3) for x in lf]
        o["share"][s] = [round(lf[2 * q] - lf[2 * q + 2], 3) for q in range(4)]
    o["q4"] = {b: q4_line(m["q4"][b]) for b in ("close", "mid", "wide")}
    if "half" in m:
        o["behind"] = {}
        H = m["half"]
        for k, s in enumerate(STATS):
            if len(H) < 2:
                continue
            u1 = sum(h[0][k] for h in H) / len(H)
            u2 = sum(h[1][k] for h in H) / len(H)
            low = [h for h in H if h[0][k] < u1]
            o["behind"][s] = [len(low), round(sum(h[1][k] for h in low) / len(low), 2) if low else None, round(u2, 2)]
    return o


def profiles(games, posof):
    men = tally(games, posof)
    R = role_tables(men)
    out = {"men": {}, "roles": {}}
    for r, m in sorted(R.items()):
        out["roles"][r] = dict(profile(m, None), men=m["n"])
    for pid, m in sorted(men.items()):
        out["men"][pid] = dict(profile(m, R[m["role"]]), role=m["role"])
    return out


def positions(seasons):
    pos = {}
    for y in seasons:
        for g in box(y).values():
            for r in g[5]:
                pos[str(r[0])] = r[2] or "F"
    return pos


def check(season):
    """the kept stretches against the box scores: how often a man's points,
       rebounds, assists and threes add up to his line"""
    B, Q = box(season), load(season)
    n, ok, secd = 0, [0, 0, 0, 0], []
    for gid, G in Q.items():
        bx = {str(r[0]): r for r in B.get(gid, [0, 0, 0, 0, 0, []])[5]}
        for pid, row in G["p"].items():
            if pid not in bx:
                continue
            sg = segs(row)
            n += 1
            for k, (s, bi) in enumerate((("pts", 5), ("reb", 6), ("ast", 7), ("tpm", 8))):
                ok[k] += sum(x[COL[s]] for x in sg) == bx[pid][bi]
    return n, ok


def main():
    import datetime as dt
    t0 = dt.datetime.now()
    if "--dry" in sys.argv:
        print("nba quarters: would read %d new finals" % len([g for g in box(CUR) if g not in load(CUR)]))
        return
    seasons = [CUR - 1, CUR] if "--all" in sys.argv else [CUR]
    if "--check" in sys.argv:
        for y in (CUR - 1, CUR):
            n, ok = check(y)
            print("nba quarters %d: %d man-games; whole line matches: pts %.1f%% reb %.1f%% ast %.1f%% tpm %.1f%%" % (
                (y, n) + tuple(100.0 * x / max(1, n) for x in ok)))
        return
    for y in seasons:
        have, n = fill(y, lambda s, a, b: print("nba quarters %d: %d of %d read (%ds)" % (s, a, b, (dt.datetime.now() - t0).seconds), flush=True))
        print("nba quarters %d: %d games (%d read now)" % (y, len(have), n))
    cur = load(CUR)
    if not cur:
        return
    out = profiles(cur, positions((CUR - 1, CUR)))
    out["at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    out["games"] = len(cur)
    out["floor"] = FLOOR
    try:
        import nba_quarters_live
        out["live"] = nba_quarters_live.fit(load(CUR - 1), cur, box(CUR - 1), box(CUR))
    except Exception as e:      # the profiles stand without the rule; the tracker keeps its last
        print("nba quarters: live rule not fitted (%s)" % e)
        try:
            out["live"] = json.load(open(OUT)).get("live")
        except (OSError, ValueError):
            pass
    json.dump(out, open(OUT, "w"), separators=(",", ":"), sort_keys=True)
    print("nba quarters: %d men, %d games, roles %s" % (len(out["men"]), len(cur), " ".join("%s:%d" % (r, v["men"]) for r, v in out["roles"].items())))


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    main()
