"""Every UFC bout's market, as far back as bestfightodds.com keeps it, for the
   UFC model's training and its test against the close (Dec 16, 2026: the
   picks were 46-41 and the bar is the closing line, not 50%).

   Two kinds of page, both kept under cache/bfo/ (a finished bout's page never
   changes, so each is fetched once):

     a fighter's page   every bout he had, each with both men's OPENING line
                        and the CLOSING RANGE across the books (low ... high)
     an event's page    every book's closing moneyline and its prop sheet --
                        each man by KO/TKO, by submission, by decision, and
                        "goes to decision" -- for every bout on the card

   The crawl walks the archive outward: an event's page names its men, a man's
   page names his events, and only UFC events are followed. Nothing is
   guessed when the archive is tied to UFC Stats (data/ufc_hist/bouts.parquet):
   a bout matches on the date (a day either way: the archive writes US dates)
   and both men's names (whoname's key, in either order, or the surname with
   the other man whole). A bout that ties to two is left out.

   Writes data/ufc_hist/market.parquet, one row a UFC Stats bout with a price:
     fight_url, date, a, b (UFC Stats' order)
     a_open, b_open                     American odds, the archive's open
     a_clo, a_chi, b_clo, b_chi         the closing range, as the archive
                                        writes it (the low and the high)
     a_close, b_close                   the books' median closing line
     pa_open, pa_close                  a's chance, both prices' vig taken out
     n_books                            books with a closing line
     a_ko, a_sub, a_dec, b_ko, ...      the median closing method price,
                                        American odds, when a book had one
     a_ko_dk, ...                       DraftKings' own, when it had one
     dist, nodist                       goes to decision, and not

       python3 build/ufc_market.py --crawl [--since 2009]   fetch what is missing
       python3 build/ufc_market.py                          the recent cards, then the table
                                                            (a bout the cache cannot tie keeps its row)
"""
import glob
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
import whoname

CACHE = os.path.join(D, "cache", "bfo")
OUT = os.path.join(D, "data", "ufc_hist", "market.parquet")
BOUTS = os.path.join(D, "data", "ufc_hist", "bouts.parquet")
BASE = "https://www.bestfightodds.com"
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
UFC = re.compile(r"\bUFC\b|Ultimate Fighter|\bTUF\b", re.I)
NOT_UFC = re.compile(r"Road to UFC|Contender Series|DWCS|Dana White|Looking for a Fight|UFC BJJ|Fight Pass Invitational", re.I)


def cfile(path):
    return os.path.join(CACHE, re.sub(r"[^A-Za-z0-9._-]+", "_", path.strip("/"))[:150] + ".html")


_lk = threading.Lock()
_last = [0.0]


def get(path, fetch=True):
    """the archive's page, from the cache when it is there"""
    f = cfile(path)
    if os.path.exists(f):
        return open(f).read()
    if not fetch:
        return ""
    from curl_cffi import requests as rq
    for t in range(4):
        with _lk:                      # a gentle pace: one request every 0.25 s across threads
            w = _last[0] + 0.25 - time.time()
            if w > 0:
                time.sleep(w)
            _last[0] = time.time()
        try:
            r = rq.get(BASE + path, impersonate="chrome", timeout=40)
        except Exception:
            time.sleep(2 + 3 * t)
            continue
        if r.status_code == 200 and len(r.text) > 2000:
            os.makedirs(CACHE, exist_ok=True)
            open(f, "w").write(r.text)
            return r.text
        if r.status_code == 404:
            return ""
        time.sleep(3 + 5 * t)
    return ""


def text(x):
    import html as H
    return H.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x))).strip()


def when(s):
    m = re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* (\d{1,2})(?:st|nd|rd|th)? (\d{4})", s or "")
    return "%s-%02d-%02d" % (m.group(3), MONTHS[m.group(1).lower()], int(m.group(2))) if m else None


def ml(x):
    m = re.search(r"([+-]\d+)", x or "")
    return int(m.group(1)) if m else None


def fighter_rows(s):
    """[{ev, evname, date, names: [x, y], fpath: [x, y], open: [x, y], lo: [x, y], hi: [x, y]}] down a man's page"""
    out = []
    tb = re.search(r'<table class="team-stats-table".*?</table>', s, re.S)
    if not tb:
        return out
    ev = evname = date = None
    cur = None
    for attrs, row in re.findall(r"<tr([^>]*)>(.*?)</tr>", tb.group(0), re.S):
        if "event-header" in attrs:
            a = re.search(r'<a href="(/events/[^"]+)"[^>]*>(.*?)</a>', row, re.S)
            if a:
                ev, evname, date = a.group(1), text(a.group(2)), when(text(row))
            continue
        who = re.search(r'<th class="oppcell"><a href="(/fighters/[^"]+)"[^>]*>(.*?)</a>', row, re.S)
        if not who:
            continue
        cells = [ml(c) if re.search(r'id="oID', c) else None for c in re.findall(r'<td class="moneyline"[^>]*>(.*?)</td>', row, re.S)]
        cells = (cells + [None, None, None])[:3]
        if "main-row" in attrs:
            cur = {"ev": ev, "evname": evname, "date": date, "names": [text(who.group(2))], "fpath": [who.group(1)],
                   "open": [cells[0]], "lo": [cells[1]], "hi": [cells[2]]}
            out.append(cur)
        elif cur is not None and len(cur["names"]) == 1:
            cur["names"].append(text(who.group(2)))
            cur["fpath"].append(who.group(1))
            cur["open"].append(cells[0])
            cur["lo"].append(cells[1])
            cur["hi"].append(cells[2])
    return [r for r in out if len(r["names"]) == 2 and r["ev"]]


def event_info(s):
    """the event's name and date, and the men on it"""
    t = re.search(r"<h1[^>]*>(.*?)</h1>", s, re.S)
    name = text(t.group(1)) if t else ""
    d = when(text(s[:200000]))
    men = sorted(set(re.findall(r'href="(/fighters/[^"]+)"', s)))
    return name, d, men


def crawl(since="2009"):
    seen_ev, seen_f = set(), set()
    evq = set()
    for f in glob.glob(os.path.join(CACHE, "events_*.html")):
        s = open(f).read()
        p = re.search(r'<link rel="canonical" href="https://www.bestfightodds.com(/events/[^"]+)"', s)
        nm, _d, _ = event_info(s)
        if p and UFC.search(nm) and not NOT_UFC.search(nm):
            evq.add(p.group(1))
    for v in json.load(open(os.path.join(D, "data", "bfo_events.json"))).values():
        for p in [v.get("path")] + list(v.get("paths") or []):
            if p and UFC.search(v.get("name", "")) and not NOT_UFC.search(v.get("name", "")):
                evq.add(p)
    # a few famous men, so the walk reaches back whatever the cache held
    for p in ("/fighters/Jon-Jones-819", "/fighters/Anderson-Silva-38", "/fighters/Georges-St-Pierre-49", "/fighters/Donald-Cerrone-275",
              "/fighters/Jim-Miller-367", "/fighters/Andrei-Arlovski-56", "/fighters/Max-Holloway-3090"):
        seen_f.add(p)
        evq |= {r["ev"] for r in fighter_rows(get(p)) if r["date"] and r["date"] >= since and UFC.search(r["evname"] or "") and not NOT_UFC.search(r["evname"] or "")}
    rnd = 0
    with ThreadPoolExecutor(4) as ex:
        while evq:
            rnd += 1
            evs = sorted(evq - seen_ev)
            seen_ev |= set(evs)
            evq = set()
            pages = list(ex.map(get, evs))
            fq = set()
            for s in pages:
                fq |= set(event_info(s)[2]) if s else set()
            fq -= seen_f
            seen_f |= fq
            fps = list(ex.map(get, sorted(fq)))
            for s in fps:
                for r in fighter_rows(s):
                    if r["date"] and r["date"] >= since and UFC.search(r["evname"] or "") and not NOT_UFC.search(r["evname"] or ""):
                        if r["ev"] not in seen_ev:
                            evq.add(r["ev"])
            print("round %d: %d events, %d men read; %d events queued" % (rnd, len(evs), len(fq), len(evq)), flush=True)
    print("crawl: %d events, %d men" % (len(seen_ev), len(seen_f)))


# ---------------------------------------------------------------- the table
def prob(o):
    return 100.0 / (o + 100) if o > 0 else -o / (-o + 100.0)


def american(p):
    if p is None or not (0 < p < 1):
        return None
    return int(round(-100 * p / (1 - p))) if p >= 0.5 else int(round(100 * (1 - p) / p))


def med_line(slot):
    """the median book's line, as American odds, through the implied chance"""
    v = [prob(int(x)) for x in slot.values() if re.match(r"^[+-]\d+$", str(x))]
    return american(float(np.median(v))) if v else None


def tok(n):
    return whoname.key(str(n or "").translate(str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "đ": "d", "ß": "ss"})))


def same_man(x, y):
    """2: the whole name (any order); 1: the surname; 0: no"""
    kx, ky = tok(x), tok(y)
    if not kx or not ky:
        return 0
    if kx == ky or sorted(kx.split()) == sorted(ky.split()) or kx.replace(" ", "") == ky.replace(" ", ""):
        return 2
    sx, sy = set(kx.split()), set(ky.split())
    if kx.split()[-1] == ky.split()[-1] or (len(sx & sy) >= 1 and (kx.split()[0] == ky.split()[0])):
        return 1
    return 0


def event_sheets():
    """{(event path, sorted name keys): {names, ml: {book: [x, y]}, sheet}} from every cached UFC event page"""
    import bfo_odds as B
    out = {}
    for f in glob.glob(os.path.join(CACHE, "events_*.html")):
        s = open(f).read()
        p = re.search(r'<link rel="canonical" href="https://www.bestfightodds.com(/events/[^"]+)"', s)
        if not p:
            continue
        for mu in B.parse_event(s):
            per = {}
            for label, slot in mu["props"].items():
                i = B.side_of(label, mu["names"])
                lk = B.nkey(label)
                if i is not None:
                    rest = None
                    for cand in sorted(B.cands(mu["names"][i]), key=len, reverse=True):
                        if lk.startswith(cand + " "):
                            rest = lk[len(cand) + 1:]
                            break
                    key = {"wins by tko ko": "ko", "wins by tko ko or dq": "ko", "wins by submission": "sub", "wins by decision": "dec"}.get(rest)
                    if key:
                        per.setdefault(key, [{}, {}])[i] = slot
                elif lk == "fight goes to decision":
                    per["dist"] = slot
                elif lk in ("fight doesn t go to decision",):
                    per["nodist"] = slot
            out[(p.group(1), tuple(sorted(tok(n) for n in mu["names"])))] = {"names": mu["names"], "ml": mu["ml"], "per": per}
    return out


def build():
    rows = {}
    for f in glob.glob(os.path.join(CACHE, "fighters_*.html")):
        for r in fighter_rows(open(f).read()):
            if not (r["date"] and UFC.search(r["evname"] or "") and not NOT_UFC.search(r["evname"] or "")):
                continue
            k = (r["ev"], tuple(sorted(r["fpath"])))
            if k not in rows or sum(v is not None for v in r["open"] + r["lo"]) > sum(v is not None for v in rows[k]["open"] + rows[k]["lo"]):
                rows[k] = r
    print("archive: %d UFC bouts on men's pages" % len(rows))
    SH = event_sheets()
    print("archive: %d bouts on event pages" % len(SH))
    byd = {}
    for r in rows.values():
        byd.setdefault(r["date"], []).append(r)
    bouts = pd.read_parquet(BOUTS)
    out = []
    amb = miss = 0
    for b in bouts.itertuples():
        d = pd.Timestamp(b.date)
        cands = []
        for dd in (0, -1, 1):
            for r in byd.get((d + pd.Timedelta(days=dd)).strftime("%Y-%m-%d"), []):
                for flip in (False, True):
                    x, y = (r["names"][1], r["names"][0]) if flip else r["names"]
                    s1, s2 = same_man(b.a, x), same_man(b.b, y)
                    if s1 and s2 and s1 + s2 >= 3:
                        cands.append((s1 + s2 - abs(dd), flip, r))
        if not cands:
            miss += 1
            continue
        cands.sort(key=lambda c: -c[0])
        if len(cands) > 1 and cands[1][0] == cands[0][0] and cands[1][2] is not cands[0][2]:
            amb += 1
            continue
        _, flip, r = cands[0]
        ia, ib = (1, 0) if flip else (0, 1)
        e = {"fight_url": b.fight_url, "date": b.date, "a": b.a, "b": b.b,
             "a_open": r["open"][ia], "b_open": r["open"][ib], "a_clo": r["lo"][ia], "a_chi": r["hi"][ia],
             "b_clo": r["lo"][ib], "b_chi": r["hi"][ib], "ev": r["ev"]}
        sh = SH.get((r["ev"], tuple(sorted(tok(n) for n in r["names"]))))
        if sh:
            # the sheet's own order against UFC Stats'
            fs = same_man(b.a, sh["names"][1]) > same_man(b.a, sh["names"][0])
            ja, jb = (1, 0) if fs else (0, 1)
            books = {bk: v for bk, v in sh["ml"].items() if v[0] and v[1]}
            if books:
                e["a_close"] = med_line({bk: v[ja] for bk, v in books.items()})
                e["b_close"] = med_line({bk: v[jb] for bk, v in books.items()})
                e["n_books"] = len(books)
                if "DraftKings" in books:
                    e["a_close_dk"], e["b_close_dk"] = int(books["DraftKings"][ja]), int(books["DraftKings"][jb])
            for k in ("ko", "sub", "dec"):
                pair = sh["per"].get(k)
                if pair:
                    for s, j in (("a", ja), ("b", jb)):
                        e["%s_%s" % (s, k)] = med_line(pair[j]) if pair[j] else None
                        dk = (pair[j] or {}).get("DraftKings")
                        e["%s_%s_dk" % (s, k)] = int(dk) if dk and re.match(r"^[+-]\d+$", dk) else None
                        e["%s_%s_n" % (s, k)] = len(pair[j] or {})
            for k in ("dist", "nodist"):
                if sh["per"].get(k):
                    e[k] = med_line(sh["per"][k])
        # the close when no event sheet had it: the middle of the archive's range
        if e.get("a_close") is None and None not in (r["lo"][ia], r["hi"][ia], r["lo"][ib], r["hi"][ib]):
            e["a_close"] = american((prob(r["lo"][ia]) + prob(r["hi"][ia])) / 2)
            e["b_close"] = american((prob(r["lo"][ib]) + prob(r["hi"][ib])) / 2)
        out.append(e)
    M = pd.DataFrame(out)
    if M.empty:
        print("market: nothing tied from the pages on this machine; the table is left as it is")
        return
    # what the archive on this machine could not tie keeps the row it had:
    # the runner holds no cache, only the cards it just read
    # and a bout read again from a man's page alone keeps the event sheet it had
    if os.path.exists(OUT):
        old = pd.read_parquet(OUT).drop(columns=["pa_open", "pa_close"], errors="ignore").drop_duplicates("fight_url")
        M = M.drop_duplicates("fight_url").set_index("fight_url").combine_first(old.set_index("fight_url")).reset_index()

    def fair(x, y):
        ok = x.notna() & y.notna()
        px = x.where(ok).map(lambda v: prob(int(v)) if pd.notna(v) else np.nan)
        py = y.where(ok).map(lambda v: prob(int(v)) if pd.notna(v) else np.nan)
        return px / (px + py)
    M["pa_open"] = fair(M["a_open"], M["b_open"])
    M["pa_close"] = fair(M["a_close"], M["b_close"])
    for c in M.columns:
        if c not in ("fight_url", "date", "a", "b", "ev", "pa_open", "pa_close"):
            M[c] = pd.to_numeric(M[c], errors="coerce").astype("Int64")
    M.to_parquet(OUT, index=False)
    yr = pd.to_datetime(M["date"]).dt.year
    print("market: %d of %d bouts tied (%d untied, %d two ways); close %d, open %d, method sheets %d" %
          (len(M), len(bouts), miss, amb, M["pa_close"].notna().sum(), M["pa_open"].notna().sum(),
           M.get("a_ko", pd.Series(dtype=float)).notna().sum()))
    print(pd.crosstab(yr, M["pa_close"].notna()).to_string())


def update(days=21):
    """the cards of the last three weeks: their pages and their men's pages
       (a man's page gains the bout after it is fought, so it is read again)"""
    evs = json.load(open(os.path.join(D, "data", "bfo_events.json")))
    import datetime as dt
    cut = dt.date.today() - dt.timedelta(days=days)
    paths = []
    for v in evs.values():
        for p in [v.get("path")] + list(v.get("paths") or []):
            if p and UFC.search(v.get("name", "")) and not NOT_UFC.search(v.get("name", "")):
                paths.append(p)
    n = 0
    for p in paths[-12:]:
        s = get(p)
        if not s:
            continue
        for fp in event_info(s)[2]:
            f = cfile(fp)
            rows = fighter_rows(open(f).read()) if os.path.exists(f) else []
            if rows and max(r["date"] or "" for r in rows) >= cut.isoformat():
                continue
            if os.path.exists(f) and os.path.getmtime(f) > time.time() - 86400:
                continue
            if os.path.exists(f):
                os.remove(f)
            get(fp)
            n += 1
    print("update: %d men's pages read for the recent cards" % n)


if __name__ == "__main__":
    if "--crawl" not in sys.argv:
        update()
    if "--crawl" in sys.argv:
        i = sys.argv.index("--since") if "--since" in sys.argv else -1
        crawl(sys.argv[i + 1] if i > 0 else "2009")
    build()
