"""The news, read for the passers before the injury wire has it.

   ESPN's NFL news feed tags every story with the ESPN ids of the men in it,
   so nothing here is matched by name: a headline counts for a passer only
   when he is the first man it is tagged with, and he is on a club's chart in
   site/depth.json or named on the page.

       site.api.espn.com/apis/site/v2/sports/football/nfl/news

   Two kinds of headline are acted on, the same day they run (Jose, Sep 28,
   2026: "I keep having to tell you this person's out"):

     out        "Mayfield (thumb) out at least three weeks", ruled out, on IR,
                doubtful -- held in data/wire_held.json, which wire.py lays
                over ESPN's own injury entry until that entry is newer
     starts     "Keenum to start", named the starter -- held in
                data/qb_named.json against the club's next game, which
                starters.py puts on the card ahead of the chart

   The insiders are read too: Adam Schefter, Ian Rapoport and Pete Thamel's
   own ESPN pages carry their latest posts, and a post counts for a passer
   when exactly one passer on the charts or the cards is named in it, whole
   name, suffixes and accents aside (Jose, Sep 29, 2026, the three pages).
   Their pages are drawn in a browser -- a plain fetch is turned away.

   A held mark whose return date has passed is let go.

       python3 build/news.py
"""
import datetime as dt
import json
import os
import re
import sys

from curl_cffi import requests as rq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pagefile

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEED = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/news?limit=100"
HELD = os.path.join(D, "data", "wire_held.json")
# the marks read off a headline, which can be read again
NEWS_SRC = ("ESPN news", "Adam Schefter", "Ian Rapoport", "Pete Thamel", "Mike Garafolo", "insider")
NAMED = os.path.join(D, "data", "qb_named.json")
DEPTH = os.path.join(D, "site", "depth.json")
NOW = dt.datetime.now(dt.timezone.utc)

# a headline that says he will not play; the ones that say he will are read
# first and win, so "won't miss" and "cleared" never mark a man out
NOT_OUT = re.compile(r"breaks? out|broke out|breakout|won'?t miss|not expected to miss|avoids|cleared|return(s|ing)? |set to return|"
                     r"no long-term|could play|expected to play|will play|practic", re.I)
# back in the lineup: read before IR, since "activated from IR" names it
ACTIVE = re.compile(r"\bactivat|\bwill play\b|\bset to play|cleared to play|expected to play|\bto play (thursday|friday|saturday|sunday|monday|tonight)", re.I)
IR = re.compile(r"\b(IR|injured reserve)\b", re.I)
OUT = re.compile(r"\)\s+out\b|\bout (for|at least|indefinitely|with|vs\.?|against|this|until|through|\d)|ruled out|will miss|to miss|expected to miss|sidelined|season-ending|"
                 r"torn|to sit|won'?t play|inactive", re.I)
DOUBT = re.compile(r"\bdoubtful\b", re.I)
# hurt and not ruled out: "has shoulder sprain, uncertain", "can't count on
# him being ready" (Iowa's Hank Brown, Oct 6-8, 2026)
QUEST = re.compile(r"\buncertain\b|can'?t count on|\bquestionable\b|game-time decision|day-to-day|\bsprain|\bbanged up|\blimited in practice", re.I)
START = re.compile(r"\b((?<!able )to start(?! (throwing|practicing|practice|working|running|rehab|the season on|on IR))|will start|set to start|slated to start|gets the start|in line to start|expected to start|"
                   r"named (the )?starter|start(s|ing)? at QB|to make (his )?(\w+ )?(career |nfl )?start)\b", re.I)
# "not ruled out", "don't plan to put him on IR" and "whether he will play"
# say nothing has happened yet
NOT_YET = re.compile(r"not ruled out|don'?t plan|no plans? to|not expected to|noncommittal|whether|unsure|if he", re.I)
ANY = (NOT_OUT, ACTIVE, IR, OUT, DOUBT, QUEST, START)
# where one clause of a headline ends and the next begins
JOIN = re.compile(r"(\s*[,;]\s*|\s+(?:with|as|after|while|but|and|including|plus|over|replacing)\s+)", re.I)
# a man named in a clause by his position, when he is not tagged: "activate RB Jonathon Brooks"
POS = re.compile(r"\b(QB|RB|WR|TE|OT|OG|OL|LT|RT|LG|RG|DE|DT|DL|LB|OLB|ILB|EDGE|CB|S|K|P)\s+[A-Z]")


def his_part(head, name, others=(), wide=()):
    """The words of a headline that are about this man, or "".

    A headline is cut into sentences, and each sentence into clauses at the
    commas and joining words. A clause belongs to the man it names, and a
    clause that names nobody to the man named before it. "Cardinals QB Kedon
    Slovis to make 1st career start with Carson Beck ruled out" marked Slovis
    out, because the whole sentence named him (Dec 4, 2026); the "ruled out"
    belongs to Beck's clause. A list shares its verb: in "Parker Washington,
    Bhayshul Tuten out" both men are out, so a clause of his with no verb of
    its own reads on through the clauses after it joined by a comma or "and"
    until one has one. A question ("How is X affected by Y heading to IR?")
    reports nothing."""
    sur = (fold(name) or [""])[-1]
    if not sur:
        return ""
    oth = {(fold(o) or [""])[-1] for o in others} - {sur, ""}
    # the men not tagged in the story count only by their whole name: a
    # passer called Body made "upper-body injury" another man's clause
    wide = [" %s " % " ".join(fold(o)) for o in wide if (fold(o) or [""])[-1] != sur and len(fold(o)) >= 2]
    # clauses: a cut at a comma or joining word stands only where the words
    # after it name a man; "out with MCL sprain" stays one clause
    groups = []  # [owner, joiner, text]
    owner = None
    for sent in re.split(r"[\n;]+|(?<=[.!?])(?<!Jr\.)(?<!Sr\.)\s+", head or ""):
        if sent.strip().endswith("?"):
            owner = None
            continue
        bits = JOIN.split(sent)
        pieces = [(bits[0], ";")] + [(bits[i + 1], bits[i].strip().lower()) for i in range(1, len(bits) - 1, 2)]
        for n, (txt, j) in enumerate(pieces):
            w = set(fold(txt))
            ws = " %s " % " ".join(fold(txt))
            who = "me" if sur in w else "other" if (w & oth or any(o in ws for o in wide) or (POS.search(txt) and n)) else None
            if who or not groups or n == 0 and not groups:
                owner = who or owner
                groups.append([owner, j, txt])
            else:
                groups[-1][2] += (" " + j + " " if j not in (",", ";") else j + " ") + txt
    out = []
    for i, (who, j, txt) in enumerate(groups):
        if who != "me":
            continue
        out.append(txt)
        # a list: his clause has no verb of its own, so read on through the
        # next clauses joined by a comma or "and" until one has one
        if not any(r.search(txt) for r in ANY):
            for k in range(i + 1, len(groups)):
                if groups[k][1] not in (",", "and") or groups[k][0] == "me":
                    break
                if any(r.search(groups[k][2]) for r in ANY):
                    out.append(groups[k][2])
                    break
    return " ".join(x.strip() for x in out)


def read_status(part, active=True):
    """The mark a man's own words give him: Active, Injured Reserve, Out,
    Doubtful, Questionable, "start", or None. His clause is read a comma at
    a time and the first that says something is the mark: "QB Maddux Madsen
    out vs. Rams, Boise State targets return next week" is out this week.
    Back in the lineup anywhere in it wins."""
    if part and active and ACTIVE.search(part) and not NOT_YET.search(part):
        return "Active"
    for bit in re.split(r"\s*,\s*", part or ""):
        st = _read_one(bit, active)
        if st:
            return st
    return None


def _read_one(part, active=True):
    if not part or NOT_YET.search(part):
        return None
    if active and ACTIVE.search(part):
        return "Active"
    if NOT_OUT.search(part):
        return None
    if IR.search(part):
        return "Injured Reserve"
    if OUT.search(part):
        return "Out"
    if DOUBT.search(part):
        return "Doubtful"
    if QUEST.search(part):
        return "Questionable"
    # "unsure whether he will be able to start" is not a naming
    if START.search(part) and not re.search(r"may not|might not|not sure|hopeful|able to start", part, re.I):
        return "start"
    return None


def load(path):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return {}


INSIDERS = ("adam-schefter", "ian-rapoport", "pete-thamel")
X_HANDLES = (("Adam Schefter", "AdamSchefter"), ("Ian Rapoport", "RapSheet"),
             ("Mike Garafolo", "MikeGarafolo"), ("Pete Thamel", "PeteThamel"))


def insiders():
    """The insiders' latest posts, off their ESPN pages: [{headline, published, byline}]."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []
    got = []
    try:
        with sync_playwright() as p:
            b = None
            for kw in ({"channel": "chrome"}, {}):
                try:
                    b = p.chromium.launch(**kw)
                    break
                except Exception:
                    continue
            if not b:
                return []
            pg = b.new_page()
            for who in INSIDERS:
                try:
                    pg.goto("https://www.espn.com/contributor/" + who, wait_until="domcontentloaded", timeout=45000)
                    pg.wait_for_timeout(3000)
                    html = pg.content()
                    i = html.find('"feed":[')
                    if i < 0:
                        continue
                    feed, _ = json.JSONDecoder().raw_decode(html[i + 7:])
                    got += [x for x in feed if isinstance(x, dict) and x.get("headline")]
                except Exception:
                    continue
            # and their own X pages, which carry every post the moment it is
            # made: ESPN's copy stopped at 5:55 PM while Schefter posted the
            # Bears' quarterback "direction" at 7:31 (Jose, Sep 30, 2026: "you
            # missed one from 42 mins ago"). X draws a profile's latest posts
            # for a browser with no login
            # X shows a headless browser nothing: it is asked as a desktop Chrome
            pg = b.new_page(viewport={"width": 600, "height": 1400}, user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/128.0 Safari/537.36"))
            # X shows GitHub's runners nothing, and asking cost the sweep
            # minutes it did not have (Oct 1, 2026): there the ESPN copy stands
            for who, handle in (() if os.environ.get("GITHUB_ACTIONS") else X_HANDLES):
                try:
                    pg.goto("https://x.com/" + handle, wait_until="domcontentloaded", timeout=45000)
                    pg.wait_for_selector("article", timeout=30000)
                    pg.wait_for_timeout(1500)
                    for a in pg.query_selector_all("article"):
                        # logged out, X draws a plain post: no clock on it, so
                        # the time is read off the post's own number
                        ids = [re.search(r"/%s/status/(\d+)" % handle, l.get_attribute("href") or "", re.I)
                               for l in a.query_selector_all('a[href*="/status/"]')]
                        ids = [m.group(1) for m in ids if m]
                        lines = a.inner_text().split("\n")
                        if not ids or len(lines) < 4 or lines[1].lower() != "@" + handle.lower():
                            continue
                        text = []
                        for l in lines[3:]:
                            if re.fullmatch(r"[\d.,]+[KM]?", l.strip()) or l.strip() == lines[0]:
                                break
                            text.append(l)
                        when = dt.datetime.fromtimestamp(((int(ids[0]) >> 22) + 1288834974657) / 1000, dt.timezone.utc)
                        if text:
                            got.append({"headline": " ".join(x.strip() for x in text if x.strip()),
                                        "published": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                        "byline": who, "source": "x"})
                except Exception:
                    continue
            b.close()
    except Exception:
        pass
    return got


FINALS = None


def played_since(pid, club, since):
    """Is there a final game after `since` that he played in, or one his club
    played more than a week after it? Read off site/final/, once a run."""
    global FINALS
    if FINALS is None:
        FINALS = []
        fdir = os.path.join(D, "site", "final")
        for f in os.listdir(fdir) if os.path.isdir(fdir) else []:
            try:
                txt = open(os.path.join(fdir, f)).read()
                c = (json.loads(txt).get("header") or {}).get("competitions", [{}])[0]
            except (OSError, ValueError, IndexError):
                continue
            clubs = {(x.get("team") or {}).get("abbreviation") for x in c.get("competitors") or []}
            FINALS.append((c.get("date") or "", clubs, txt))
    week = ""
    try:
        week = (dt.datetime.fromisoformat(since.replace("Z", "+00:00")) + dt.timedelta(days=7)).strftime("%Y-%m-%dT%H:%MZ")
    except ValueError:
        pass
    for when, clubs, txt in FINALS:
        if when <= since:
            continue
        if '"%s"' % pid in txt or (club and club in clubs and week and when > week):
            return True
    return False


PLAYED = None


def played_after(pid, since):
    """Did he take a snap in a game final after `since`? Read off the box
    score's own players in site/final/, never the raw text: a final's summary
    lists the injured men too, so his id in it is not him on the field."""
    global PLAYED
    if PLAYED is None:
        PLAYED = {}
        fdir = os.path.join(D, "site", "final")
        for f in os.listdir(fdir) if os.path.isdir(fdir) else []:
            try:
                j = json.load(open(os.path.join(fdir, f)))
                when = ((j.get("header") or {}).get("competitions") or [{}])[0].get("date") or ""
            except (OSError, ValueError, IndexError, AttributeError):
                continue
            for t in (j.get("boxscore") or {}).get("players") or []:
                for st in t.get("statistics") or []:
                    for a in st.get("athletes") or []:
                        aid = str((a.get("athlete") or {}).get("id") or "")
                        if aid and when > PLAYED.get(aid, ""):
                            PLAYED[aid] = when
    return PLAYED.get(str(pid), "") > (since or "")


def club_played_after(club, since):
    """Has his club played a game final after `since`?"""
    played_since("", "", "")          # loads FINALS
    return any(when > (since or "") and club in clubs for when, clubs, _ in FINALS or [])


def fold(n):
    import unicodedata
    n = unicodedata.normalize("NFD", n or "")
    n = "".join(c for c in n if not unicodedata.combining(c))
    n = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", " ", n, flags=re.I)
    return re.sub(r"[^a-z ]+", " ", n.lower()).split()


def main():
    try:
        r = rq.get(FEED, impersonate="chrome", timeout=30)
        arts = (r.json() or {}).get("articles") or [] if r.status_code == 200 else []
    except Exception:
        arts = []
    if not arts:
        print("news: the feed did not answer; nothing changed")
        return

    depth = load(DEPTH)
    club_of = {}
    for club, room in depth.items():
        for q in room.get("qbs") or []:
            club_of[str(q["id"])] = (club, q.get("name") or "")
    s = pagefile.read()
    m = re.search(r"  var SCHED = (\[\[.*?\]\]);", s, re.S)
    sched = json.loads(m.group(1)) if m else []
    for g in sched:
        for i, ci in ((5, 3), (7, 4)):
            if g[i + 1]:
                club_of.setdefault(str(g[i + 1]), (g[ci], g[i]))

    # the college cards' passers too, for Thamel
    m2 = re.search(r"  var CFB = (\[\[.*?\]\]);", s, re.S)
    for g in json.loads(m2.group(1)) if m2 else []:
        for i, ci in ((5, 3), (7, 4)):
            if g[i + 1]:
                club_of.setdefault(str(g[i + 1]), (g[ci], g[i]))

    # every passer's whole name, to tell his clause of a headline from another man's
    passers = sorted({n for c, n in club_of.values() if len(fold(n)) >= 2})
    # the insiders' posts, each tied to the one passer it names in full
    names = {}
    for pid, (club, name) in club_of.items():
        k = " ".join(fold(name))
        if len(k.split()) >= 2:
            names.setdefault(k, set()).add(pid)
    posts = insiders()
    print("news: insiders %d posts, %d off X" % (len(posts), sum(1 for x in posts if x.get("source") == "x")))
    for x in posts:
        words = " " + " ".join(fold(x.get("headline"))) + " "
        who = set()
        for k, pids in names.items():
            if " " + k + " " in words:
                who |= pids
        if len(who) == 1:
            arts.append({"type": "HeadlineNews", "headline": x["headline"], "published": x.get("published") or "",
                         "categories": [{"type": "athlete", "athleteId": next(iter(who))}],
                         "by": x.get("byline") or "insider"})

    # every college club playing in the next two days, off its own ESPN feed:
    # college has no injury report to read, so the club's news is the report
    # (Jose, Oct 9, 2026: "why aren't you doing the injury report and
    # replacements")
    cfb_soon = set()
    for g in json.loads(m2.group(1)) if m2 else []:
        try:
            t = dt.datetime.fromisoformat(g[2].replace("Z", "+00:00"))
        except ValueError:
            continue
        if NOW - dt.timedelta(hours=4) < t < NOW + dt.timedelta(days=2):
            cfb_soon.add(str(g[1]))
    # the club ids off one scoreboard per day, not a summary per game, and the
    # feeds read side by side: one at a time it was ~200 requests and pushed
    # the afternoon sweeps past their 15 minutes (Oct 9-10, 2026)
    from concurrent.futures import ThreadPoolExecutor
    tids, seen_c = set(), {a.get("headline") for a in arts}
    for day in sorted({(NOW + dt.timedelta(days=k)).strftime("%Y%m%d") for k in (0, 1, 2)}):
        try:
            sb = rq.get("https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard"
                        "?groups=80&limit=300&dates=" + day, impersonate="chrome", timeout=20).json()
        except Exception:
            continue
        for e in sb.get("events") or []:
            if str(e.get("id")) in cfb_soon:
                for c in ((e.get("competitions") or [{}])[0]).get("competitors") or []:
                    tids.add(str((c.get("team") or {}).get("id")))

    def feed(tid):
        try:
            return rq.get("https://site.api.espn.com/apis/site/v2/sports/football/college-football/news?team=%s&limit=12" % tid,
                          impersonate="chrome", timeout=15).json().get("articles") or []
        except Exception:
            return []
    with ThreadPoolExecutor(8) as ex:
        for got in ex.map(feed, sorted(tids)):
            for a in got:
                if a.get("headline") not in seen_c:
                    seen_c.add(a.get("headline")); arts.append(a)
    print("news: %d college clubs' feeds read" % len(tids))
    held, named = load(HELD), load(NAMED)
    moved = []
    # theScore's injury mark on each college card's passer. ESPN's college
    # feeds never carried it: theScore had LaNorris Sellers QUESTIONABLE
    # (ankle) at 7:40 PM, five minutes before kickoff, and Cutter Woods
    # started -- the board said nothing and South Carolina went from -310 to
    # -150 on his slip (Jose, Nov 14, 2026: "get it from the score too").
    # The game is matched by its clock and either club's letters, and the man
    # only inside his own club's roster, by his whole name.
    SCORE_ST = {"QUESTIONABLE": "Questionable", "DOUBTFUL": "Doubtful", "OUT": "Out",
                "INJURED_RESERVE": "Injured Reserve", "IR": "Injured Reserve", "SUSPENDED": "Suspended"}
    try:
        lo, hi = (NOW - dt.timedelta(hours=6)).strftime("%Y-%m-%dT%H:00:00Z"), (NOW + dt.timedelta(days=2)).strftime("%Y-%m-%dT%H:00:00Z")
        sev = rq.get("https://api.thescore.com/ncaaf/events?game_date.in=%s,%s" % (lo, hi), impersonate="chrome124", timeout=20).json() or []
    except Exception:
        sev = []
    rosters = {}
    def roster(tid):
        if tid not in rosters:
            try:
                rosters[tid] = rq.get("https://api.thescore.com/ncaaf/teams/%s/players" % tid, impersonate="chrome124", timeout=20).json() or []
            except Exception:
                rosters[tid] = []
        return rosters[tid]
    n_score = 0
    for g in json.loads(m2.group(1)) if m2 else []:
        if str(g[1]) not in cfb_soon:
            continue
        try:
            t = dt.datetime.fromisoformat(g[2].replace("Z", "+00:00"))
        except ValueError:
            continue
        ev0 = None
        for e in sev:
            try:
                te = dt.datetime.strptime(e.get("game_date") or "", "%a, %d %b %Y %H:%M:%S %z")
            except ValueError:
                continue
            if abs((te - t).total_seconds()) <= 45 * 60 and ((e.get("away_team") or {}).get("abbreviation") == g[3] or
                                                            (e.get("home_team") or {}).get("abbreviation") == g[4]):
                ev0 = e
                break
        if not ev0:
            continue
        for i, ci, side in ((5, 3, "away_team"), (7, 4, "home_team")):
            pid, name = str(g[i + 1] or ""), g[i] or ""
            if not pid or not name:
                continue
            want = " ".join(fold(name))
            for pl in roster((ev0.get(side) or {}).get("id")):
                if (pl.get("position_abbreviation") or pl.get("position") or "") != "QB" or " ".join(fold(pl.get("full_name") or "")) != want:
                    continue
                inj = pl.get("injury") or {}
                st = SCORE_ST.get(str(inj.get("status") or "").upper())
                if not st:
                    # theScore no longer lists him: a mark it put down goes
                    if (held.get(pid) or {}).get("src", "").startswith("theScore"):
                        del held[pid]
                        moved.append("%s %s cleared (theScore lists no injury)" % (g[ci], name))
                    break
                try:
                    when = dt.datetime.strptime(inj.get("updated_at") or "", "%a, %d %b %Y %H:%M:%S %z").astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
                except ValueError:
                    when = NOW.strftime("%Y-%m-%dT%H:%MZ")
                if (held.get(pid) or {}).get("since", "") >= when:
                    break
                note = "%s (%s)" % (st, inj.get("note") or "")
                held[pid] = {"status": st, "abbr": st[0], "type": inj.get("note"), "side": inj.get("side"), "since": when,
                             "returns": None, "note": note, "src": "theScore, %s: %s %s" % (when, name, note)}
                moved.append("%s %s %s (theScore)" % (g[ci], name, note))
                n_score += 1
                break
    print("news: theScore read for %d college games, %d marks" % (len(sev), n_score))
    # everyone else on ESPN's injury report -- linemen, targets, backs, the
    # men QB Wire names -- for a headline that puts him back in the lineup
    # before the report catches up (Jose, Oct 8, 2026: Tyler Smith activated
    # off IR at 2:53 PM for TNF, the wire still said Questionable at 6:30)
    report = {}
    try:
        lj = rq.get("https://site.api.espn.com/apis/site/v2/sports/football/nfl/injuries", impersonate="chrome", timeout=30).json()
        for t in lj.get("injuries") or []:
            for i in t.get("injuries") or []:
                a0 = i.get("athlete") or {}
                # the report carries no id field: it is in the player's link
                m0 = re.search(r"/id/(\d+)", json.dumps(a0.get("links") or []))
                aid = str(a0.get("id") or (m0.group(1) if m0 else ""))
                if aid:
                    report[aid] = ((a0.get("team") or {}).get("abbreviation") or t.get("displayName") or "", a0.get("displayName") or "")
    except Exception:
        report = {}
    # each club playing in the next two days, off its own feed: the league's
    # feed does not carry a lineman's activation
    soon = set()
    for g in sched:
        try:
            t = dt.datetime.fromisoformat(g[2].replace("Z", "+00:00"))
        except ValueError:
            continue
        if NOW - dt.timedelta(hours=4) < t < NOW + dt.timedelta(days=2):
            soon |= {g[3], g[4]}
    seen_h = {a.get("headline") for a in arts}
    for club in sorted(soon):
        try:
            tj = rq.get(FEED.split("?")[0] + "?team=%s&limit=15" % club.lower(), impersonate="chrome", timeout=20).json()
        except Exception:
            continue
        for a in tj.get("articles") or []:
            if a.get("headline") not in seen_h:
                seen_h.add(a.get("headline")); arts.append(a)
    for a in sorted(arts, key=lambda a: a.get("published") or ""):
        tags = [(str(c["athleteId"]), c.get("description") or "") for c in a.get("categories") or []
                if c.get("type") == "athlete" and c.get("athleteId")]
        full, when = a.get("headline") or "", (a.get("published") or "")[:16] + "Z"
        try:
            if NOW - dt.datetime.fromisoformat(when.replace("Z", "+00:00")) > dt.timedelta(days=3):
                continue
        except ValueError:
            continue
        # every man tagged is read, each only on the clauses that name him:
        # the first man tagged is not always the man the headline is about
        # ("QB options to add with Jalen Hurts ruled out" marked Bhayshul
        # Tuten out, Oct 15, 2026), and a headline that never names him says
        # nothing about him
        for pid, _ in tags:
            if pid in club_of or pid not in report:
                continue
            was = held.get(pid) or {}
            if (was.get("since") or "") > when or ((was.get("since") or "") == when and not (was.get("src") or "").endswith(": " + full)):
                continue
            head = his_part(full, report[pid][1], [d for i, d in tags if i != pid], passers)
            status = read_status(head)
            status = None if status == "start" else status
            if status and was.get("status") != status:
                held[pid] = {"status": status, "abbr": status[0], "type": None, "side": None, "since": when, "returns": None,
                             "note": head, "src": "ESPN news, %s: %s" % (when, full)}
                moved.append("%s %s %s (%s)" % (report[pid][0], report[pid][1], status, head))
            elif not status and was and (was.get("src") or "").endswith(": " + full):
                # this same headline, read again, no longer marks him
                del held[pid]
                moved.append("%s %s cleared (%s)" % (report[pid][0], report[pid][1], full))
    # oldest first, so a later headline about the same man has the last word
    for a in sorted(arts, key=lambda a: a.get("published") or ""):
        if a.get("type") != "HeadlineNews":
            continue
        tags = [(str(c["athleteId"]), c.get("description") or "") for c in a.get("categories") or []
                if c.get("type") == "athlete" and c.get("athleteId")]
        full = a.get("headline") or ""
        when = (a.get("published") or "")[:16] + "Z"
        try:
            age = NOW - dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
        except ValueError:
            continue
        if age > dt.timedelta(days=3):
            continue
        src = "%s, %s: %s" % (a.get("by") or "ESPN news", when, full)
        # every passer tagged, each read only on the clauses that name him: "QB
        # Kienholz is questionable" sat under "RB Rule is doubtful" and he was
        # marked Doubtful for a week (Oct 9, 2026), and "Slovis to make 1st
        # career start with Carson Beck ruled out" marked Slovis out (Dec 4,
        # 2026). A headline that never names him is about someone else
        others = [d for _, d in tags]
        for pid, _ in tags:
            if pid not in club_of:
                continue
            club, name = club_of[pid]
            head = his_part(full, name, [o for o in others if (fold(o) or [""])[-1] != (fold(name) or [""])[-1]], passers)
            if not head:
                continue
            was = held.get(pid) or {}
            same = (was.get("src") or "") == src
            status = read_status(head)
            if status in (None, "Active", "start") and was and (same or ((was.get("since") or "") < when
                    and (was.get("src") or "").split(",")[0] in NEWS_SRC and status)):
                # cleared, back, named to start, or this same headline read
                # again and no longer a mark
                del held[pid]
                moved.append("%s %s cleared (%s)" % (club, name, head))
            if status in ("Injured Reserve", "Out", "Doubtful", "Questionable"):
                if (was.get("since") or "") >= when and not same:
                    continue
                if same and was.get("status") == status:
                    continue
                ret = None
                wk = re.search(r"(\w+)(?:-to-\w+)? weeks?", head)
                n = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8}
                if wk and (wk.group(1).lower() in n or wk.group(1).isdigit()):
                    k = int(wk.group(1)) if wk.group(1).isdigit() else n[wk.group(1).lower()]
                    ret = (NOW + dt.timedelta(weeks=k)).date().isoformat()
                held[pid] = {"status": status, "abbr": status[0], "type": None, "side": None,
                             "since": when, "returns": ret or was.get("returns"),
                             "note": head, "src": src}
                moved.append("%s %s %s (%s)" % (club, name, status, head))
                continue
            if status != "start":
                continue
            nxt = None
            for g in sorted(sched, key=lambda g: g[2]):
                try:
                    t = dt.datetime.fromisoformat(g[2].replace("Z", "+00:00"))
                except ValueError:
                    continue
                # the club's first game after the post was written, not after
                # now: "Fagnano to start Thursday" stayed readable for three
                # days and was filed under the next Monday's game once
                # Thursday's was over, over Brissett (Jose, Nov 16, 2026)
                if t > NOW - age and club in (g[3], g[4]):
                    nxt = g
                    break
            if nxt and dt.datetime.fromisoformat(nxt[2].replace("Z", "+00:00")) > NOW:
                key = "%s|%s" % (nxt[1], club)
                if (named.get(key) or {}).get("id") != pid:
                    named[key] = {"id": pid, "name": name, "why": src}
                    moved.append("%s %s named to start (%s)" % (club, name, head))

    # every mark the news put down is read again on its own words, so a mark
    # a misread headline left behind lets go: Josh Johnson held Out off "to
    # start QB Josh Johnson again with Carson Beck (back spasms) out" (Nov
    # 27, 2026), Tyler Shough on IR off "Saints don't plan to put Tyler Shough
    # on IR"
    names_of = dict((p, n) for p, (c, n) in club_of.items())
    names_of.update((p, r[1]) for p, r in report.items())
    for pid in list(held):
        h = held[pid]
        srcname = (h.get("src") or "").split(",")[0]
        full = (h.get("src") or "").split(": ", 1)[-1]
        if srcname not in NEWS_SRC or (pid not in names_of and not full.strip().endswith("?")):
            continue
        name = names_of.get(pid) or ""
        part = his_part(full, name, (), passers)
        st = read_status(part)
        if (part and st != h.get("status")) or full.strip().endswith("?"):
            del held[pid]
            moved.append("%s %s let go, misread (%s)" % ((club_of.get(pid) or report.get(pid) or ("", ""))[0], name, full))

    # any held mark, whatever it says, lets go once he has played since it
    # was written: Keelon Russell kept theScore's Nov 21 "Out (Undisclosed)"
    # through the Iron Bowl he started and onto his bowl card, because only a
    # game-day designation ever let go (Jose, Dec 16, 2026: "Alabama is hurt
    # or Russell is hurt?")
    for pid in list(held):
        if played_after(pid, held[pid].get("since") or ""):
            moved.append("%s let go, played since %s" % (pid, (held[pid].get("src") or "")[:60]))
            del held[pid]
    # the finals on file keep only the passers' lines, so that never freed
    # anybody else: Jahmyr Gibbs sat out in the lineup on a Dec 13 note after
    # 26 carries on Dec 20 (Dec 28, 2026). ESPN's own report dates every man's
    # entry, so one written after ours is the newer word, whoever he is.
    try:
        r = rq.get("https://site.api.espn.com/apis/site/v2/sports/football/nfl/injuries", impersonate="chrome", timeout=20)
        newer = {}
        for t in (r.json() or {}).get("injuries") or []:
            for i in t.get("injuries") or []:
                m = re.search(r"/id/(\d+)", json.dumps((i.get("athlete") or {}).get("links") or []))
                pid = str((i.get("athlete") or {}).get("id") or (m.group(1) if m else ""))
                newer[pid] = max(newer.get(pid, ""), i.get("date") or "")
    except Exception:
        newer = {}
    for pid in [p for p in held if newer.get(p, "") > (held[p].get("since") or "")]:
        moved.append("%s let go, ESPN is newer (%s)" % (pid, (held[pid].get("src") or "")[:60]))
        del held[pid]
    # and an NFL man ESPN no longer lists lets go once his club has played
    # since the mark, or two days on (Sam Darnold held Out two days off
    # "breaks out with 5 TDs", Dec 14, 2026): the news is held only until ESPN
    # catches up, and a report that has caught up and dropped him is the
    # newer word. (College has no ESPN report -- ESPN lists no college man
    # hurt at all -- so theScore's own roster is the word there, above.)
    # The league's report leaves out men on IR (Hurts, Watson, Lock), so the
    # word asked is the man's own ESPN entry, the one wire.py reads.
    nfl_ids = {str(q["id"]) for room in depth.values() for q in room.get("qbs") or []}
    for pid in [p for p in held if p in nfl_ids and p not in report]:
        club = (club_of.get(pid) or ("", ""))[0]
        # a day or two's grace: the news is read before ESPN's entry is
        # written, and that head start is the point of reading it
        since = held[pid].get("since") or ""
        try:
            stale = NOW - dt.datetime.fromisoformat(since.replace("Z", "+00:00")) > dt.timedelta(hours=48)
        except ValueError:
            stale = True
        if not club or not (stale or club_played_after(club, since)):
            continue
        try:
            r = rq.get("https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/seasons/%d/athletes/%s"
                       % (NOW.year if NOW.month >= 3 else NOW.year - 1, pid), impersonate="chrome", timeout=20)
            listed = r.status_code != 200 or bool((r.json() or {}).get("injuries"))
        except Exception:
            listed = True          # no answer is not a clean bill of health
        if not listed:
            moved.append("%s %s let go, ESPN lists no injury" % (club, (club_of.get(pid) or ("", ""))[1]))
            del held[pid]
    # a held mark lets go once the date he was due back has passed
    today = NOW.date().isoformat()
    for pid in [p for p, h in held.items() if h.get("returns") and h["returns"] < today]:
        del held[pid]
    # a game-day designation (questionable, doubtful, probable) is for one game:
    # it lets go once a game of his played after it is final. Caleb Williams
    # kept Oct 16's "questionable for Sunday" on his card into Thursday's next
    # game, with ESPN showing him clear (Jose, Oct 22, 2026: "why is it stale")
    for pid in [p for p, h in held.items() if (h.get("abbr") or "") in ("Q", "D", "P")]:
        if played_since(pid, (club_of.get(pid) or ("", ""))[0], held[pid].get("since") or ""):
            del held[pid]
    # a named start lets go once its game is over
    live = {str(g[1]) for g in sched}
    for key in [k for k in named if k.split("|")[0] not in live]:
        del named[key]

    json.dump(held, open(HELD, "w"), indent=1)
    json.dump(named, open(NAMED, "w"), indent=1)
    for line in moved:
        print("   " + line)
    print("news: %d headlines read, %d passers moved" % (len(arts), len(moved)))


if __name__ == "__main__":
    main()
