"""The NBA's official injury report, read: who is listed, how, and why.

   The league posts the report as a PDF at

     https://ak-static.cms.nba.com/referee/injury/Injury-Report_<YYYY-MM-DD>_<HH>_<MM><AM|PM>.pdf

   (Eastern time; every 15 minutes in 2026-27. Before Dec 2025 the name was
   _<HH><AM|PM>.pdf, on the hour.) The rules (nba.com/players/injury-report,
   read Dec 17, 2026): by 5 p.m. local time the day before a game a club
   lists every man whose availability is in doubt, with a status and a
   specific reason; on game day it files again between 11 a.m. and 1 p.m.
   local (8-10 a.m. for a tip at 5 p.m. or earlier); for the second game of a
   back-to-back, by 1 p.m. local on game day.

   parse(pdf bytes)   [{date, matchup, team, name, status, reason}]
   group(reason)      the injury's group, the ones the model learns from:
                      soft (hamstring, calf, groin, quad, thigh, adductor),
                      ankle (ankle, foot, toe, heel, Achilles, plantar),
                      knee, back (back, lumbar, spine, neck), illness, rest,
                      other (any other injury), none (G League, personal,
                      not with the club, suspension: not an injury)

   The history (--hist): one report a game day, the 5 p.m. ET one (1 p.m.
   for a day whose first tip is before 6 p.m. ET), every regular-season day
   since 2019-20, joined to the box scores' ESPN ids, so the model can learn
   what a Questionable, Doubtful or Probable man who played did:

     data/nba_inj_hist/<season>.json   {gid: {espn id: [status, reason]}}

       python3 build/nba_inj.py --hist [season ...]
       python3 build/nba_inj.py <pdf url or file>        print one report
"""
import datetime as dt
import io
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
HDIR = os.path.join(D, "data", "nba_inj_hist")
URL = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_%s.pdf"
ET = ZoneInfo("America/New_York")
# the league's three-letter codes where ESPN writes its own
TRI = {"GSW": "GS", "NYK": "NY", "SAS": "SA", "NOP": "NO", "UTA": "UTAH", "WAS": "WSH"}
STATUSES = ("Out", "Doubtful", "Questionable", "Probable", "Available")

GROUPS = [
    ("none", r"g league|two-way|on assignment|personal|not with team|suspen|league suspension|trade|conditioning|return to competition"),
    ("illness", r"illness|sick|flu|virus|viral|covid|health and safety|protocol|gastro|stomach|migraine|headache|cold\b|non-covid"),
    ("soft", r"hamstring|calf|groin|quad|thigh|adductor|abductor|soleus|hip flexor|leg muscle"),
    ("ankle", r"ankle|foot|toe|heel|achilles|plantar|metatarsal|fibula|tibia"),
    ("knee", r"knee|patell|acl\b|mcl\b|meniscus"),
    ("back", r"back|lumbar|spine|spinal|neck|cervical|thoracic|sacr"),
    # rest last: "Left Knee Injury Management" is the knee, plain "Rest" is rest
    ("rest", r"\brest\b|load management|injury management|schedule"),
]
GROUP_NAMES = ["soft", "ankle", "knee", "back", "illness", "rest"]


def group(reason):
    """the injury's group off any source's wording (the official report's
       "Injury/Illness - Left Hamstring; Strain", ESPN's "hamstring", a box
       score's "LEFT HAMSTRING STRAIN", the hub's "Hamstring")"""
    t = (reason or "").lower()
    if not t.strip():
        return "other"
    t = t.replace("injury/illness", "")
    for name, rx in GROUPS:
        if re.search(rx, t):
            return name
    return "other"


def esp(tri):
    return TRI.get(tri, tri)


# --------------------------------------------------------------- parse ---
def parse(blob):
    """every listed man on a report PDF, in its own order"""
    import pdfplumber
    out = []
    date = matchup = team = None
    cols = None
    with pdfplumber.open(io.BytesIO(blob)) as pdf:
        for page in pdf.pages:
            ws = page.extract_words(x_tolerance=1)
            # the columns, off the header row (since 2023-24 only the first
            # page has one: the rest keep its columns)
            hx = {}
            for w in ws:
                t = w["text"]
                if t in ("Game", "Matchup", "Team", "Player", "Current", "Reason", "Previous") and w["top"] < 140:
                    hx.setdefault(t, []).append(w["x0"])
            if "Player" in hx and "Current" in hx and "Reason" in hx:
                xp, xs, xr = min(hx["Player"]), min(hx["Current"]), min(hx["Reason"])
                cols = (xp, xs, xr, min(hx.get("Matchup") or [xp - 225]), min(hx.get("Team") or [xp - 160]),
                        min(hx.get("Previous") or [1e9]))
                hdr = max(w["top"] for w in ws if w["text"] in ("Player", "Current", "Reason") and w["top"] < 140)
            elif cols:
                hdr = max([w["top"] for w in ws if w["text"] in ("Report:",) and w["top"] < 80] or [60])
            else:
                continue
            xp, xs, xr, xm, xt, xv = cols      # xv: 2019-20 to 2020-21's last column, the status before
            lines = {}
            for w in ws:
                if w["top"] <= hdr + 2 or w["text"].startswith("Page") or w["x0"] >= xv - 2:
                    continue
                lines.setdefault(round(w["top"]), []).append(w)
            rows, reasons = [], []
            for top in sorted(lines):
                L = sorted(lines[top], key=lambda w: w["x0"])
                col = {"d": [], "m": [], "t": [], "p": [], "s": [], "r": []}
                for w in L:
                    x = w["x0"]
                    k = "r" if x >= xr - 2 else "s" if x >= xs - 2 else "p" if x >= xp - 2 else "t" if x >= xt - 2 else "m" if x >= xm - 2 else "d"
                    col[k].append(w["text"])
                if col["d"]:
                    dd = [x for x in col["d"] if re.match(r"\d\d/\d\d/\d{4}", x)]
                    if dd:
                        date = dd[0]
                if col["m"]:
                    mm = [x for x in col["m"] if "@" in x]
                    if mm:
                        matchup = mm[0]
                if col["t"]:
                    team = " ".join(col["t"])
                if col["p"] and col["s"]:
                    rows.append({"top": top, "date": date, "matchup": matchup, "team": team,
                                 "name": " ".join(col["p"]), "status": " ".join(col["s"]), "r": []})
                    if col["r"]:
                        rows[-1]["r"].append((top, " ".join(col["r"])))
                elif col["r"]:
                    reasons.append((top, " ".join(col["r"])))
                elif col["t"] and "NOT YET SUBMITTED" in " ".join(col["p"] + col["s"] + col["r"]).upper():
                    pass
            # a reason that wraps sits on the lines just above and below its man
            for top, txt in reasons:
                if not rows:
                    continue
                best = min(rows, key=lambda r: abs(r["top"] - top))
                if abs(best["top"] - top) <= 14:
                    best["r"].append((top, txt))
            for r in rows:
                r["reason"] = re.sub(r"\s+", " ", " ".join(t for _, t in sorted(r.pop("r")))).strip()
                del r["top"]
                st = r["status"].split()[0] if r["status"] else ""
                r["status"] = st if st in STATUSES else r["status"]
                out.append(r)
    return out


def first_last(name):
    """"Butler III, Jimmy" -> "Jimmy Butler III" """
    if "," in name:
        a, b = name.split(",", 1)
        return (b.strip() + " " + a.strip()).strip()
    return name.strip()


def fetch(stamp):
    """one report's bytes, or None (the league answers 403 for a time it has none)"""
    from curl_cffi import requests as rq
    for _ in range(3):
        try:
            r = rq.get(URL % stamp, impersonate="chrome", timeout=40)
            if r.status_code == 200 and r.content[:4] == b"%PDF":
                return r.content
            if r.status_code in (403, 404):
                return None
        except Exception:
            pass
    return None


def stamps(day, hour):
    """both ways the league has named a report on the hour"""
    h12 = hour % 12 or 12
    ap = "AM" if hour < 12 else "PM"
    return ["%s_%02d_00%s" % (day, h12, ap), "%s_%02d%s" % (day, h12, ap)]


# -------------------------------------------------------------- history ---
def names():
    """ESPN's display name for every man in the box scores (nba_bp_prices' cache)"""
    try:
        return json.load(open(os.path.join(D, "data", "nba_bp", "names.json")))
    except (OSError, ValueError):
        return {}


def hist(season):
    import nba_box
    import whoname
    B = nba_box.load(season)
    if not B:
        return 0
    NM = names()
    byday = {}
    for gid, rec in B.items():
        t = dt.datetime.fromisoformat(rec[0].replace("Z", "+00:00")).astimezone(ET)
        byday.setdefault(t.date().isoformat(), []).append((gid, rec, t))
    path = os.path.join(HDIR, "%d.json" % season)
    try:
        have = json.load(open(path))
    except (OSError, ValueError):
        have = {}
    todo = sorted(d for d, gs in byday.items() if not all(g in have for g, _, _ in gs))

    def one(day):
        first = min(t for _, _, t in byday[day])
        hour = 13 if first.hour < 18 else 17
        for h in (hour, hour - 1, hour + 1):
            for s in stamps(day, h):
                b = fetch(s)
                if b:
                    try:
                        return day, parse(b)
                    except Exception:
                        return day, None
        return day, None

    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(one, todo))
    miss = 0
    for day, rows in got:
        if rows is None:
            miss += 1
            for gid, _, _ in byday[day]:
                have.setdefault(gid, None)
            continue
        for gid, rec, _ in byday[day]:
            A, H = rec[1], rec[2]
            ids = {}
            for r in rec[5]:
                ids.setdefault(r[1], set()).add(r[0])
            for r in rec[6]:
                ids.setdefault(r[1], set()).add(r[0])
            keyed = {}
            for side in ("away", "home"):
                for pid in ids.get(side, ()):
                    k = whoname.key(NM.get(pid, ""))
                    if k:
                        keyed.setdefault((side, k), []).append(pid)
            g = {}
            for x in rows:
                m = x.get("matchup") or ""
                if "@" not in m:
                    continue
                a, h = (esp(v) for v in m.split("@", 1))
                if (a, h) != (A, H):
                    continue
                k = whoname.key(first_last(x["name"]))
                for side in ("away", "home"):
                    p = keyed.get((side, k))
                    if p and len(p) == 1:
                        g[p[0]] = [x["status"], x["reason"]]
            have[gid] = g
    os.makedirs(HDIR, exist_ok=True)
    json.dump(have, open(path, "w"), separators=(",", ":"), sort_keys=True)
    n = sum(1 for v in have.values() if v)
    print("nba inj %d: %d games with a report (%d days had none)" % (season, n, miss))
    return n


def load_hist(season):
    try:
        return json.load(open(os.path.join(HDIR, "%d.json" % season)))
    except (OSError, ValueError):
        return {}


if __name__ == "__main__":
    if "--hist" in sys.argv:
        ss = [int(a) for a in sys.argv[1:] if a.isdigit()] or list(range(2020, 2028))
        for s in ss:
            hist(s)
    else:
        a = sys.argv[1]
        b = open(a, "rb").read() if os.path.exists(a) else fetch(a)
        for r in parse(b):
            print(r["matchup"], "|", r["team"], "|", first_last(r["name"]), "|", r["status"], "|", r["reason"], "|", group(r["reason"]))
