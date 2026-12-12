"""Fight-week news for a UFC card, read from the public pages that print it.

Sources, in the order they are read (every one is public and needs no login):
  * Sherdog news RSS (https://www.sherdog.com/rss/news.xml) and its
    "<event> weigh-in results" article: each man's official weight, who missed
    and by how much, the catchweight and the purse fine. This is the hard fact
    of fight week; it lands the afternoon before the card.
  * ESPN's MMA news API (site.api.espn.com/apis/site/v2/sports/mma/ufc/news):
    headlines that name a man on the card.
  * MMA Fighting (https://www.mmafighting.com/rss/index.xml) and MMA Mania
    (https://www.mmamania.com/rss/current.xml) RSS: the same, for the
    replacements, withdrawals, injuries and weight-cut stories ESPN skips.
  * Tapology (https://www.tapology.com/fightcenter) is tried for the bout
    list's notes; it answers 403 to any plain request (Cloudflare), so it adds
    nothing from a scheduled run and the run says so.
  * UFC Stats is read by ufc_reads.py itself: each man's last fight (a KO/TKO
    loss and how long ago), his layoff, his UFC debut and a move up or down a
    division come from his UFC Stats history there, not from here.

A headline is kept only if it names the man in full and speaks of weight,
the weigh-in, a replacement, a withdrawal, an injury or short notice. Nothing
is matched loosely: a man is his full name as UFC Stats writes it (accents
and case folded), or nothing. Results are cached per card under
data/ufc_hist/news_<date>.json so a run can be replayed.
"""
import datetime as dt
import html
import json
import os
import re
import unicodedata

try:
    import requests as _rq
except Exception:          # the scheduled run installs curl_cffi, not requests
    try:
        from curl_cffi import requests as _rq
    except Exception:
        _rq = None

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIST = os.path.join(D, "data", "ufc_hist")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"}

SHERDOG_RSS = "https://www.sherdog.com/rss/news.xml"
ESPN_NEWS = "https://site.api.espn.com/apis/site/v2/sports/mma/ufc/news?limit=100"
RSS = (("MMA Fighting", "https://www.mmafighting.com/rss/index.xml"),
       ("MMA Mania", "https://www.mmamania.com/rss/current.xml"),
       ("Sherdog", SHERDOG_RSS))
TAPOLOGY = "https://www.tapology.com/fightcenter"
NEWSY = re.compile(r"miss(?:es|ed)? weight|weigh-?in|weight[- ]cut|\bcut\b|catchweight|overweight|\bheavy\b|replace|"
                   r"short[- ]notice|steps? in|new opponent|withdr[ae]w|pulls? out|out of (?:the|his|UFC)|injur|"
                   r"debut|moves? (?:up|down)|fined", re.I)


def fold(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]+", " ", s).split()


def _get(url, timeout=20):
    if _rq is None:
        return None
    try:
        r = _rq.get(url, headers=UA, timeout=timeout)
        return r.text if r.status_code == 200 else None
    except Exception:
        return None


def _text(page):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t)


def _items(xml):
    out = []
    for it in re.findall(r"<(?:item|entry)>(.*?)</(?:item|entry)>", xml or "", re.S):
        g = lambda tag: (re.search(r"<%s[^>]*>(.*?)</%s>" % (tag, tag), it, re.S) or [None, ""])[1]
        title = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", g("title"))).strip()
        link = re.sub(r"<!\[CDATA\[|\]\]>", "", g("link")).strip() or (re.search(r'href="([^"]+)"', it) or [None, ""])[1]
        when = g("pubDate") or g("published") or g("updated")
        out.append(dict(title=title, link=link, when=when.strip()))
    return out


def _when(s):
    for f in ("%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            return dt.datetime.strptime(s.strip(), f)
        except Exception:
            pass
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def _names_in(text, names):
    """the card's men whose full name is in the text (folded)"""
    t = " " + " ".join(fold(text)) + " "
    return [n for n in names if " " + " ".join(fold(n)) + " " in t]


def weigh_ins(event_name, names, day):
    """Sherdog's weigh-in results for the card: {name: dict(lbs, missed, fine_pct, note)}"""
    xml = _get(SHERDOG_RSS)
    num = re.match(r"(UFC \d+)", event_name)
    key = (num.group(1) if num else event_name.split(":")[0]).lower()
    art = None
    for it in _items(xml):
        w = _when(it["when"])
        if "weigh-in results" in it["title"].lower() and key in it["title"].lower() and \
                (w is None or abs((w.date() - day).days) <= 2):
            art = it
            break
    if not art:
        return {}, None
    page = _get(art["link"])
    if not page:
        return {}, art
    t = _text(page)
    out = {}
    # "Charles Oliveira (155.5) vs. Diego Lopes (156)"; a star marks a miss
    side = r"([A-Z][\w'.\- ]{2,60}?)\s*\((\d{3}(?:\.\d)?)\)(\*?)"
    for m in re.finditer(side + r"\s*vs\.\s*" + side, t):
        for k in (1, 4):
            hit = _names_in(m.group(k), names)
            if hit:
                out[hit[-1]] = dict(lbs=float(m.group(k + 1)), missed=bool(m.group(k + 2)))
    # Sherdog stars a man who missed; the footnote under the table says the
    # catchweight and the fine ("*Tafa had weight-cut issues, necessitating the
    # 222-pound catchweight, and has been fined 40 percent of his purse.")
    for n, v in out.items():
        if not v["missed"]:
            continue
        sur = fold(n)[-1]
        for s in re.findall(r"\*\s*([^*]{10,300}?\.)", t) + re.split(r"(?<=[.!?])\s+", t):
            if len(s) > 300 or sur not in " ".join(fold(s)).split() or not re.search(r"fined|catchweight", s, re.I):
                continue
            f = re.search(r"(\d+)\s*(?:percent|%)", s)
            c = re.search(r"(\d{3})-pound catchweight", s)
            if f and "fine_pct" not in v:
                v["fine_pct"] = int(f.group(1))
            if c and "catchweight" not in v:
                v["catchweight"] = int(c.group(1))
    return out, art


def headlines(names, day, days=10):
    """fight-week headlines naming a man on the card: {name: [dict(source, title, when, link)]}"""
    out = {}
    seen = set()

    def keep(src, title, when, link):
        w = _when(when) if isinstance(when, str) else None
        if w is not None and not (day - dt.timedelta(days=days) <= w.date() <= day):
            return
        if not NEWSY.search(title) or title in seen:
            return
        for n in _names_in(title, names):
            seen.add(title)
            out.setdefault(n, []).append(dict(source=src, title=title, when=(w.date().isoformat() if w else ""), link=link))
    j = _get(ESPN_NEWS)
    try:
        for a in json.loads(j or "{}").get("articles", []):
            keep("ESPN", a.get("headline", ""), a.get("published", ""), ((a.get("links") or {}).get("web") or {}).get("href", ""))
    except Exception:
        pass
    for src, url in RSS:
        for it in _items(_get(url)):
            keep(src, it["title"], it["when"], it["link"])
    return out


def card_news(event_name, names, day, dry=False):
    """everything above for one card, cached; names are the men's full names"""
    fn = os.path.join(HIST, "news_%s.json" % day.isoformat())
    try:
        cache = json.load(open(fn))
    except Exception:
        cache = None
    try:
        wi, art = weigh_ins(event_name, names, day)
        hl = headlines(names, day)
        tap = _get(TAPOLOGY, timeout=10)
        got = dict(event=event_name, day=day.isoformat(), fetched=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                   weigh_in=wi, weigh_in_source=(art or {}).get("link"), headlines=hl,
                   tapology="read" if tap else "403 or unreachable from a plain request; not used")
    except Exception as e:
        print("  news failed (%s); %s" % (e, "using the cached read" if cache else "no fight-week news"))
        return cache or {}
    # a later read that lost the weigh-in (the article fell off the feed) keeps the cached one
    if cache and cache.get("weigh_in") and not got["weigh_in"]:
        got["weigh_in"], got["weigh_in_source"] = cache["weigh_in"], cache.get("weigh_in_source")
    if cache:
        for n, v in (cache.get("headlines") or {}).items():
            have = {x["title"] for x in got["headlines"].get(n, [])}
            got["headlines"].setdefault(n, []).extend(x for x in v if x["title"] not in have)
    if not dry:
        os.makedirs(HIST, exist_ok=True)
        json.dump(got, open(fn, "w"), indent=1, ensure_ascii=False)
    return got


if __name__ == "__main__":
    import sys
    nm = sys.argv[2:] or ["Junior Tafa", "Quentin Pasley", "Charles Oliveira", "Diego Lopes"]
    print(json.dumps(card_news(sys.argv[1] if len(sys.argv) > 1 else "UFC 335", nm, dt.date.today(), dry=True), indent=1)[:4000])
