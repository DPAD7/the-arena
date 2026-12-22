"""The NBA's game-day news, read at the times it is known to move (Jose's
   standing rule: known times, never polling).

   When it runs: the site's clock (clock/clock.js) wakes it at each club's
   injury-report deadlines -- 5 p.m. local the day before a game (not for
   the second game of a back-to-back) and 1 p.m. local on game day (10 a.m.
   for a tip at 5 p.m. local or earlier) -- a quarter hour after each, when
   the league's next report is out (the instants are worked out in
   build/pagefile.py's schedule(), "nbarep@<time>"); and with the pregame
   reads 120, 60 and 30 minutes before each tip (refresh.py PREGAME).

   What it reads, for every NBA game on the cards still to tip:

     the league   the official injury report, its latest PDF
                  (build/nba_inj.py; ak-static.cms.nba.com/referee/injury/)
     ESPN         site.api.espn.com .../basketball/nba/injuries
     DraftKings   its stats hub's game page (dk-statshub-web.isportgenius
                  .com.au/basketball/nba/player-props/<DraftKings event id>):
                  the injury list, each man's status and the injury, and
                  every man's season record on his props ("Over 22.5 Points
                  17-9"), kept as context
     theScore     api.thescore.com/nba/teams/<id>/injuries (public)
     NBA.com      the day's starting lineups (stats.nba.com/js/data/leaders/
                  00_daily_lineups_<YYYYMMDD>.json): Expected, then Confirmed

   Merged per man (by ESPN id, matched within his own club): the league's
   report wins where it lists him; a club whose report is in and names
   everyone it lists leaves a man it does not list available; otherwise the
   newest of the others. A status that moves is logged with the time and the
   source. Written to data/nba_news.json; its signature is the merged status,
   reason group and starters of every man, so a re-read with nothing new is
   nothing.

       python3 build/nba_news.py            read and write (the sweep's job)
       python3 build/nba_news.py --watch    read; on a change rerun nba_props.py,
                                            nba_reads.py, nba_calls.py and ticket.py,
                                            then deploy
       python3 build/nba_news.py --dry      read and print, write nothing
"""
import datetime as dt
import hashlib
import html
import json
import os
import re
import subprocess
import sys
from zoneinfo import ZoneInfo

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
import nba_inj
import whoname

OUT = os.path.join(D, "data", "nba_news.json")
CARDS = os.path.join(D, "site", "nba_cards.json")
PEOPLE = os.path.join(D, "data", "nba_people.json")
HUB = "https://dk-statshub-web.isportgenius.com.au/basketball/nba/player-props/%s"
ESPN_INJ = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
ROSTER = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/%s/roster"
SCORE = "https://api.thescore.com/nba"
LINEUPS = "https://stats.nba.com/js/data/leaders/00_daily_lineups_%s.json"
ET = ZoneInfo("America/New_York")
NOW = dt.datetime.now(dt.timezone.utc)
DRY = "--dry" in sys.argv
RANK = {"out": 5, "doubtful": 4, "questionable": 3, "probable": 2, "available": 1}


def get(u, js=True, **kw):
    from curl_cffi import requests as rq
    for _ in range(3):
        try:
            r = rq.get(u, impersonate="chrome", timeout=30, **kw)
            if r.status_code == 200:
                return r.json() if js else r.text
            if r.status_code in (403, 404):
                return None
        except Exception:
            pass
    return None


def norm(st):
    """every source's word for a status, as one of five"""
    t = (st or "").strip().lower()
    if not t:
        return None
    if t.startswith("out") or "suspen" in t or t == "o" or "inactive" in t:
        return "out"
    if t.startswith("doubt"):
        return "doubtful"
    if t.startswith("quest") or t in ("gtd", "day-to-day", "day to day", "dtd") or "game time" in t:
        return "questionable"
    if t.startswith("prob"):
        return "probable"
    if t.startswith("avail") or t == "active":
        return "available"
    return None


def T(x):
    return dt.datetime.fromisoformat(str(x).replace("Z", "+00:00"))


# ---------------------------------------------------------- the games ---
def games():
    """the NBA games on the cards still to tip, within a day and a half"""
    try:
        G = json.load(open(CARDS)).get("games") or {}
    except (OSError, ValueError):
        return {}
    out = {}
    for gid, g in G.items():
        k = T(g.get("when") or "2000-01-01T00:00Z")
        if NOW - dt.timedelta(minutes=5) < k < NOW + dt.timedelta(hours=36):
            out[gid] = g
    return out


def rosters(G):
    """{club ab: {name key: ESPN id}} for every club playing, off ESPN's roster
       and the spellings already recorded (data/nba_people.json)"""
    out = {}
    for g in G.values():
        for side in ("away", "home"):
            t = g.get(side) or {}
            if not t.get("ab") or t["ab"] in out:
                continue
            ks = {}
            for a in (get(ROSTER % t.get("id")) or {}).get("athletes", []):
                ks[whoname.key(a.get("fullName") or a.get("displayName"))] = str(a["id"])
            for p in (g.get("players") or {}).get(side, []):
                ks.setdefault(whoname.key(p.get("name")), str(p["id"]))
            out[t["ab"]] = ks
    try:
        for k, pid in json.load(open(PEOPLE)).items():
            name, _, ab = k.rpartition("|")
            if ab in out:
                out[ab].setdefault(whoname.key(name), str(pid))
    except (OSError, ValueError):
        pass
    return out


def tie(R, ab, name, untied):
    pid = (R.get(ab) or {}).get(whoname.key(name))
    if not pid:
        untied.append("%s|%s" % (name, ab))
    return pid


# ---------------------------------------------------------- the sources ---
def official(G, R, untied):
    """the league's latest report: {pid: (status, reason, at)}, and the clubs
       whose every listed man was tied (they may leave a man available)"""
    now = NOW.astimezone(ET)
    t = now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0)
    blob, stamp = None, None
    for i in range(16):                     # the last four hours, quarter by quarter
        x = t - dt.timedelta(minutes=15 * i)
        h12 = x.hour % 12 or 12
        ap = "AM" if x.hour < 12 else "PM"
        for s in ("%s_%02d_%02d%s" % (x.date().isoformat(), h12, x.minute, ap),) + \
                 (("%s_%02d%s" % (x.date().isoformat(), h12, ap),) if x.minute == 0 else ()):
            blob = nba_inj.fetch(s)
            if blob:
                stamp = s
                break
        if blob:
            break
    if not blob:
        return {}, set(), None
    try:
        rows = nba_inj.parse(blob)
    except Exception:
        return {}, set(), stamp
    want = {}
    for gid, g in G.items():
        want[(g["away"]["ab"], g["home"]["ab"])] = gid
    out, listed, bad = {}, set(), set()
    for r in rows:
        m = r.get("matchup") or ""
        if "@" not in m:
            continue
        a, h = (nba_inj.esp(v) for v in m.split("@", 1))
        if (a, h) not in want:
            continue
        team = r.get("team") or ""
        ab = h if (G[want[(a, h)]]["home"].get("name") or "~") in team else a
        st = norm(r.get("status"))
        if not st:
            continue
        listed.add(ab)
        pid = tie(R, ab, nba_inj.first_last(r["name"]), untied)
        if not pid:
            bad.add(ab)
            continue
        out[pid] = (st, r.get("reason") or "", stamp)
    return out, listed - bad, stamp


def espn(R, G, untied):
    j = get(ESPN_INJ) or {}
    clubs = {g[s]["ab"] for g in G.values() for s in ("away", "home")}
    out = {}
    for t in j.get("injuries", []):
        for i in t.get("injuries", []):
            a = i.get("athlete") or {}
            pid = None
            for l in a.get("links") or []:
                m = re.search(r"/id/(\d+)", l.get("href") or "")
                if m:
                    pid = m.group(1)
                    break
            if not pid:
                continue
            d = i.get("details") or {}
            what = " ".join(x for x in ((d.get("side") if d.get("side") not in (None, "Not Specified") else ""), d.get("type") or "", d.get("detail") or "") if x)
            st = norm(i.get("status")) or norm((d.get("fantasyStatus") or {}).get("description"))
            if st:
                out[pid] = (st, what, i.get("date"))
    return out


def hub(G, R, untied):
    """the DraftKings stats hub's game page: its injury list, and each man's
       season record on his props (context only)"""
    inj, recs = {}, {}
    for gid, g in G.items():
        ev = g.get("dk")
        if not ev:
            continue
        t = get(HUB % ev, js=False)
        if not t:
            continue
        upd = re.search(r"Last Updated:\s*<span>([^<]+)</span>", t)
        for blk in re.split(r'class="injury-team injury', t)[1:]:
            tm = re.search(r'teams/([a-z0-9-]+)', blk)
            if not tm:
                continue
            slug = tm.group(1)
            side = "home" if (g["home"].get("name") or "~").lower().replace(" ", "-") in slug else "away"
            ab = g[side]["ab"]
            for li in re.findall(r'injury-player-list">(.*?)</li>', blk, re.S):
                nm = re.search(r'injury-player[^"]*"[^>]*>\s*<span>([^<]+)</span>', li)
                st = re.search(r'injury-type">.*?<span>([^<]+)</span>', li, re.S)
                ty = re.search(r'injury-dnp"><span>([^<]*)</span>', li)
                if not nm or not st:
                    continue
                pid = tie(R, ab, html.unescape(nm.group(1)), untied)
                if pid and norm(st.group(1)):
                    inj[pid] = (norm(st.group(1)), html.unescape(ty.group(1)) if ty else "", (upd.group(1).strip() if upd else ""))
        # season records: "Over 22.5 Points" 17-9, per man
        for card in re.findall(r'<li>\s*<div class="player-score-card">(.*?)</ul>|<li>\s*<div class="player-score-card">(.*?)</li>\s*</ul>', t, re.S):
            pass
        for m in re.finditer(r'player-score-card">(.*?)(?=player-score-card">|players-score-card|</ul>)', t, re.S):
            c = m.group(1)
            nm = re.search(r'consistency-sheet-player-details/[^"]+">([^<]+)</span>', c)
            if not nm:
                continue
            side = "home" if (g["home"].get("full") or "~").lower().replace(" ", "_") in c.lower() else "away"
            pid = tie(R, g[side]["ab"], html.unescape(nm.group(1)), [])
            if not pid:
                continue
            for dt_, dd in re.findall(r"<dt>([^<]+)</dt>\s*<dd>([^<]+)</dd>", c):
                w = re.match(r"\s*(\d+)-(\d+)\s*$", dd)
                if w:
                    recs.setdefault(pid, {})[dt_.strip()] = [int(w.group(1)), int(w.group(1)) + int(w.group(2))]
    return inj, recs


def thescore(G, R, untied):
    teams = get(SCORE + "/teams") or []
    want = {}
    for g in G.values():
        for s in ("away", "home"):
            want[(g[s].get("name") or "").lower()] = g[s]["ab"]
    out = {}
    for t in teams:
        ab = want.get((t.get("name") or "").lower())
        if not ab:
            continue
        for i in get(SCORE + "/teams/%s/injuries" % t["id"]) or []:
            p = i.get("player") or {}
            st = norm(i.get("status"))
            pid = tie(R, ab, p.get("full_name"), untied)
            if pid and st:
                upd = i.get("updated_at")
                try:
                    upd = dt.datetime.strptime(upd, "%a, %d %b %Y %H:%M:%S %z").strftime("%Y-%m-%dT%H:%MZ")
                except (TypeError, ValueError):
                    pass
                out[pid] = (st, " ".join(x for x in (i.get("side"), i.get("note"), i.get("detail")) if x), upd)
    return out


def starters(G, R, untied):
    """NBA.com's starting fives for the days the games are on: {pid: "Confirmed"|"Expected"}"""
    days = {T(g["when"]).astimezone(ET).strftime("%Y%m%d") for g in G.values()}
    clubs = {g[s]["ab"] for g in G.values() for s in ("away", "home")}
    out = {}
    for d in sorted(days):
        j = get(LINEUPS % d, headers={"Referer": "https://www.nba.com/"}) or {}
        for g in j.get("games") or []:
            for side in ("homeTeam", "awayTeam"):
                t = g.get(side) or {}
                ab = nba_inj.esp(t.get("teamAbbreviation") or "")
                if ab not in clubs:
                    continue
                for p in t.get("players") or []:
                    if not p.get("position"):
                        continue                 # the bench is listed with no position
                    pid = tie(R, ab, p.get("playerName"), untied)
                    if pid:
                        out[pid] = p.get("lineupStatus") or "Expected"
    return out


# ------------------------------------------------------------ the merge ---
def merge(G, R, off, clean, es, hb, sc):
    """one status per man: the league's report first; a club whose report is
       in leaves a man it does not list available; then the newest other"""
    club_of = {}
    for ab, ks in R.items():
        for pid in ks.values():
            club_of[pid] = ab
    men = {}
    every = set(off) | set(es) | set(hb) | set(sc)
    for pid in every:
        ab = club_of.get(pid)
        srcs = {"nba": off.get(pid), "espn": es.get(pid), "dk": hb.get(pid), "score": sc.get(pid)}
        if off.get(pid):
            st, why, at = off[pid]
            src = "nba"
        elif ab in clean:
            st, why, at, src = "available", "", None, "nba"
        else:
            # the newest dated of ESPN and theScore; the hub's word where neither has him
            dated = [(v[2] or "", k, v) for k, v in srcs.items() if v and k in ("espn", "score")]
            if dated:
                _, src, (st, why, at) = max(dated)
            elif hb.get(pid):
                st, why, at = hb[pid]
                src = "dk"
            else:
                continue
        # the injury's kind: the league's words, else any source's
        kinds = [why] + [v[1] for v in srcs.values() if v]
        grp = next((nba_inj.group(x) for x in kinds if x and nba_inj.group(x) not in ("other",)), nba_inj.group(why))
        men[pid] = {"st": st, "why": why, "grp": grp, "src": src, "club": ab,
                    "all": {k: v[0] for k, v in srcs.items() if v}}
        # every source's own words, for the grade (the league's report almost never gives one)
        said = {k: v[1] for k, v in srcs.items() if v and v[1]}
        if said:
            men[pid]["said"] = said
    return men


# ------------------------------------------------- the injury, remembered ---
# data/nba_inj_men.json: one record a man, carried from day to day (Dec 22,
# 2026): {pid: {"club", "grp" (nba_inj.group), "part" ("Left Hamstring"),
# "kind" ("Strain"), "grade" (1-3, or null: once a source says it, it stays
# for that injury), "st", "first" and "last" (the days he was first and last
# listed with it), "days" (how many days listed), "back" (the day he came off
# the report or was listed available), "was" (his injuries before this one)}}.
# A man 45 days off the report is dropped. Nothing here is drawn.
MEN = os.path.join(D, "data", "nba_inj_men.json")
GRADE = re.compile(r"\bgrade[\s-]*(1|2|3|one|two|three|iii|ii|i)\b", re.I)
GNUM = {"1": 1, "2": 2, "3": 3, "one": 1, "two": 2, "three": 3, "i": 1, "ii": 2, "iii": 3}
SIDES = r"(?:left|right|bilateral|low(?:er)?|upper|mid)"


def grade_of(texts):
    for t in texts:
        m = GRADE.search(t or "")
        if m:
            return GNUM[m.group(1).lower()]
    return None


def part_of(why):
    """("Left Hamstring", "Strain") from the league's "Injury/Illness - Left Hamstring; Strain" """
    w = re.sub(r"^\s*injury/illness\s*-\s*", "", why or "", flags=re.I).strip()
    if not w or nba_inj.group(why) in ("none",):
        return "", ""
    if ";" in w:
        a, b = w.split(";", 1)
        return a.strip(), b.strip()
    m = re.match(r"((?:%s\s+)*\S+)\s*(.*)$" % SIDES, w, re.I)
    return (m.group(1).strip(), m.group(2).strip()) if m else (w, "")


def remember(J, was=None):
    try:
        R = json.load(open(MEN)) if was is None else was
    except (OSError, ValueError):
        R = {}
    day = NOW.astimezone(ET).strftime("%Y-%m-%d")
    clubs = {v.get("club") for v in J["men"].values()}
    for pid, v in J["men"].items():
        r = R.get(pid)
        hurt = v["st"] in ("out", "doubtful", "questionable", "probable") and v.get("grp") not in (None, "none")
        if not hurt:
            if r and not r.get("back") and v["st"] == "available":
                r["back"], r["st"] = day, "available"
            continue
        texts = [v.get("why") or ""] + list((v.get("said") or {}).values())
        part, kind = part_of(v.get("why") or "")
        if not part:
            part, kind = next(((a, b) for a, b in map(part_of, texts[1:]) if a), ("", ""))
        if r and (r.get("grp") != v["grp"] or (r.get("back") and r["back"] < day)):
            # another injury, or the same part again after he was back: the old one is history
            old = {k: r.get(k) for k in ("grp", "part", "kind", "grade", "first", "last", "days", "back")}
            r = {"was": ([old] + (r.get("was") or []))[:3]}
        if not r or "first" not in r:
            r = dict(r or {}, first=day, days=0, grade=None)
        if r.get("last") != day:
            r["days"] += 1
        r.update(club=v.get("club"), grp=v["grp"], st=v["st"], last=day, back=None)
        r["part"], r["kind"] = part or r.get("part") or "", kind or r.get("kind") or ""
        r["grade"] = grade_of(texts) or r.get("grade")
        R[pid] = r
    for pid, r in list(R.items()):
        # off the report of a club that filed: he is back
        if pid not in J["men"] and r.get("club") in clubs and not r.get("back"):
            r["back"], r["st"] = day, "available"
        if (r.get("back") or r.get("last") or day) < (NOW - dt.timedelta(days=45)).astimezone(ET).strftime("%Y-%m-%d"):
            del R[pid]
    return R


def read():
    G = games()
    if not G:
        return {"at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "games": [], "men": {}, "start": {}, "rec": {}, "untied": [], "report": None}
    R = rosters(G)
    untied = []
    off, clean, stamp = official(G, R, untied)
    es = espn(R, G, untied)
    hb, recs = hub(G, R, untied)
    sc = thescore(G, R, untied)
    st = starters(G, R, untied)
    clubs = {g[s]["ab"] for g in G.values() for s in ("away", "home")}
    men = {p: v for p, v in merge(G, R, off, clean, es, hb, sc).items() if v.get("club") in clubs}
    return {"at": NOW.strftime("%Y-%m-%dT%H:%MZ"), "games": sorted(G), "report": stamp, "men": men, "start": st,
            "rec": recs, "untied": sorted(set(untied)),
            "n": {"nba": len(off), "espn": len(es), "dk": len(hb), "score": len(sc), "start": len(st)}}


def sign(J):
    core = {p: [v["st"], v["grp"]] for p, v in J["men"].items()}
    return hashlib.sha1(json.dumps([core, J.get("start") or {}], sort_keys=True).encode()).hexdigest()


def main():
    try:
        was = json.load(open(OUT))
    except (OSError, ValueError):
        was = {}
    J = read()
    J["sig"] = sign(J)
    # every status that moved, with when and who said so
    log = list(was.get("log") or [])[-400:]
    old = was.get("men") or {}
    for pid, v in J["men"].items():
        o = (old.get(pid) or {}).get("st")
        if o != v["st"]:
            log.append([J["at"], pid, o, v["st"], v["src"], v["why"]])
    for pid, v in old.items():
        if pid not in J["men"] and v.get("club") in {g for x in J["men"].values() for g in [x.get("club")]}:
            log.append([J["at"], pid, v.get("st"), None, "off the report", ""])
    J["log"] = log
    print("nba news: %d men listed (league %s, ESPN %s, DK hub %s, theScore %s), %d starters, report %s%s" % (
        len(J["men"]), *(J.get("n", {}).get(k, 0) for k in ("nba", "espn", "dk", "score")), len(J["start"]),
        J.get("report"), ("; untied: " + ", ".join(J["untied"][:6])) if J["untied"] else ""))
    moved = J["sig"] != was.get("sig")
    if DRY:
        print(json.dumps({p: v for p, v in list(J["men"].items())[:12]}, indent=0)[:3000])
        return 0
    # the per-man record moves with the day even when no status does
    R = remember(J)
    try:
        same = json.load(open(MEN)) == R
    except (OSError, ValueError):
        same = False
    if not same:
        json.dump(R, open(MEN, "w"), indent=0, sort_keys=True)
    if not moved:
        # nothing new: the file keeps its last time, so the commit is quiet
        print("nba news: nothing new")
        return 0
    json.dump(J, open(OUT, "w"), indent=0, sort_keys=True)
    print("nba news: changed")
    if "--watch" in sys.argv:
        rerun()
    return 0


def rerun():
    """a status moved between sweeps: the reads built on it, then one deploy"""
    import pagefile
    env = dict(os.environ, ARENA_NO_DEPLOY="1")
    # nba_calls.py too (Dec 22, 2026): the ladders, the moneyline and the pairs are called from its file, and a
    # man ruled out at a report deadline moved nothing on them until the next full pass
    for job in ("nba_props.py", "nba_reads.py", "nba_calls.py", "ticket.py"):
        r = subprocess.run([sys.executable, os.path.join(D, "build", job)], capture_output=True, text=True, cwd=D, env=env)
        for line in (r.stdout + r.stderr).strip().splitlines()[-2:]:
            print("   %s: %s" % (job[:-3], line))
    if os.environ.get("ARENA_NO_DEPLOY"):
        return
    pagefile.deployable(pagefile.read())
    dep = subprocess.run(["npx", "wrangler", "pages", "deploy", ".", "--project-name=the-arenasports", "--branch=main"],
                         cwd=os.path.join(D, "site"), capture_output=True, text=True, timeout=300)
    print("nba news: deployed" if dep.returncode == 0 else "nba news: DEPLOY FAILED")


if __name__ == "__main__":
    sys.exit(main())
