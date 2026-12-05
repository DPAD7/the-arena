"""A boxer off The Ring: his cut-out picture, record and division.

   The Ring (ringmagazine.com) keeps a profile for every boxer it covers --
   a cut-out picture like the UFC's, his pro record, his division, and his
   fights with each opponent's own profile -- behind a plain request, so it
   runs on GitHub with no Mac (Jose, Oct 17, 2026: "if I do boxing then look
   at the ring magazine for this image ... DraftKings matches the time").

   Only the men on a bet he pasted are looked up, and only when the board
   doesn't hold them yet -- never a card or a division at a time.

   A man is found by his name: the opponent's profile through the fight they
   share when one man is already known, else The Ring's fighter list in its
   own order (most recently updated first), each profile's name read and kept
   in data/ring_index.json so a name is never looked for twice.

     site/faces/box/<slug>.jpg   his cut-out, square, centred on the head
     data/ring.json              {slug: {id, name, record, kos, division}}

       python3 build/ring.py "Fabio Wardley" "Daniel Dubois"
"""
import io
import json
import os
import re
import sys

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACES = os.path.join(D, "site", "faces", "box")
KEEP = os.path.join(D, "data", "ring.json")
INDEX = os.path.join(D, "data", "ring_index.json")
SITE = "https://www.ringmagazine.com"


def slug(name):
    """boxing.py's: accents folded, so José Ramírez is jose-ramirez in both"""
    import unicodedata
    t = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


def fold(name):
    import unicodedata
    n = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", "", re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", n)).strip()


def get(path):
    r = rq.get(SITE + path, impersonate="chrome", timeout=30)
    return r if r.status_code == 200 else None


def profile(fid):
    r = get("/api/fighter/profile/" + fid)
    try:
        return r.json() if r else None
    except ValueError:
        return None


def learn(p, index):
    """Every man a profile names in its fights, by id: an undercard man is
       reached through the man he fought, not a scan of the whole list."""
    for f in (p or {}).get("fights") or []:
        for side in ("fighterA", "fighterB"):
            x = f.get(side) or {}
            if x.get("id") and x.get("name"):
                index.setdefault(x["id"], x["name"])


_ROSTER = False


def roster(index):
    """Every man The Ring lists, by id, off its own paged fighter list
       (/api/fighters, 100 a page, about 46 pages). The fighter sitemap stops
       at a thousand, and an undercard man who has never met a man the index
       knows was not reachable at all: the whole Zuffa Boxing 14 undercard --
       Animashaun, Cleary, Ntambwe, Hart and eight more -- drew the
       silhouette on fight night (Dec 4, 2026). Read once a run, and only
       when a name is not already held."""
    global _ROSTER
    if _ROSTER:
        return False
    _ROSTER = True
    page, grew = 1, 0
    while page:
        try:
            j = rq.get(SITE + "/api/fighters", params={"page": page, "pageSize": 100},
                       impersonate="chrome", timeout=30).json()
        except Exception:
            break
        for x in j.get("data") or []:
            nm = " ".join(t for t in (x.get("firstName"), x.get("lastName")) if t).strip()
            if x.get("id") and nm and x["id"] not in index:
                index[x["id"]] = nm
                grew += 1
        page = j.get("next")
    if grew:
        json.dump(index, open(INDEX, "w"), indent=0, sort_keys=True)
    return bool(grew)


def find(name, near=None, scan=True):
    """The Ring's profile for a man, or None."""
    want = fold(name)
    index = json.load(open(INDEX)) if os.path.exists(INDEX) else {}
    for fid, n in list(index.items()):
        if fold(n) == want:
            got = profile(fid)
            if got:
                learn(got, index)
                json.dump(index, open(INDEX, "w"), indent=0, sort_keys=True)
            return got
    # the opponent of a man already found: through the fight they share
    if near:
        for f in near.get("fights") or []:
            for side in ("fighterA", "fighterB"):
                p = f.get(side) or {}
                if fold(p.get("name")) == want and p.get("id"):
                    got = profile(p["id"])
                    if got:
                        index[got["id"]] = got.get("name", "")
                        json.dump(index, open(INDEX, "w"), indent=0, sort_keys=True)
                        return got
    # the full roster, once a run, then the index again
    if roster(index):
        for fid, n in list(index.items()):
            if fold(n) == want:
                got = profile(fid)
                if got:
                    learn(got, index)
                    json.dump(index, open(INDEX, "w"), indent=0, sort_keys=True)
                return got
    if not scan:
        # not on The Ring: his face off Box.Live or Tapology, so boxing.py's own path
        # (pair_faces, then face(), which finds the file) draws him too
        elsewhere(name, [fold(near.get("name"))] if near else ())
        return None
    sm = get("/api/sitemap/sitemap-fighters")
    ids = re.findall(r"/fighters/([A-Za-z0-9]+)</loc>", sm.text) if sm else []
    found = None
    for fid in ids:
        if fid in index:
            continue
        p = profile(fid)
        if not p:
            continue
        index[fid] = p.get("name", "")
        learn(p, index)
        if fold(p.get("name")) == want:
            found = p
            break
    json.dump(index, open(INDEX, "w"), indent=0, sort_keys=True)
    if not found:
        elsewhere(name, [fold(near.get("name"))] if near else ())
    return found


def face(p, name):
    """His cut-out, square, centred on his head, on the board's dark tile."""
    from PIL import Image
    img = (p.get("cutOutImage") or p.get("heroImage") or {}).get("file") or {}
    if not img.get("url"):
        return ""
    raw = rq.get("https:" + img["url"] + "?w=1600", impersonate="chrome", timeout=30).content
    im = Image.open(io.BytesIO(raw)).convert("RGBA")
    w, h = im.size
    a = im.getchannel("A").point(lambda v: 255 if v > 40 else 0)
    if not a.getbbox():
        return ""
    top = a.getbbox()[1]
    head = a.crop((0, top, w, top + int(h * 0.18))).getbbox()
    cx = (head[0] + head[2]) // 2
    side = int(h * 0.62)
    y0 = max(0, top - int(side * 0.06))
    tile = Image.new("RGBA", (side, side), (21, 23, 27, 255))
    tile.alpha_composite(im.crop((cx - side // 2, y0, cx + side // 2, y0 + side)))
    os.makedirs(FACES, exist_ok=True)
    tile.convert("RGB").resize((400, 400)).save(os.path.join(FACES, slug(name) + ".jpg"), quality=90)
    return "box:" + slug(name)


TAP = "https://www.tapology.com"
_TRIED = set()
_TAPLAST = [0.0]


# The fallback is capped so it can never stall a sweep: on Dec 4, 2026 it
# walked every boxer on every old card, three seconds a read and 45 more on
# each 429, and boxing.py ran for over an hour. Now: only men on a card from
# 3 days back to 10 ahead, at most 16 men and 120 seconds a run, one second
# between Tapology reads, and a 429 shuts Tapology for the rest of the run.
_BUDGET = {"men": 16, "until": None, "tap_off": False}
_NOW_CARDS = None


def _on_now(name):
    """Whether he is on a boxing card from three days back to ten ahead."""
    global _NOW_CARDS
    if _NOW_CARDS is None:
        import datetime as _dt
        _NOW_CARDS = set()
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import pagefile
            m = re.search(r"  var BOXFIGHTS = (\[\[.*?\]\]);", pagefile.read(), re.S)
            now = _dt.datetime.now(_dt.timezone.utc)
            for f in (json.loads(m.group(1)) if m else []):
                try:
                    t = _dt.datetime.fromisoformat(str(f[2]).replace("Z", "+00:00"))
                except Exception:
                    continue
                if now - _dt.timedelta(days=3) <= t <= now + _dt.timedelta(days=10):
                    _NOW_CARDS.update((fold(f[3]), fold(f[5])))
        except Exception:
            pass
    return fold(name) in _NOW_CARDS


def _budget_left():
    import time
    if _BUDGET["until"] is None:
        _BUDGET["until"] = time.time() + 120
    return _BUDGET["men"] > 0 and time.time() < _BUDGET["until"]


def _tap(path, **params):
    """One Tapology page, paced a second apart; a 429 shuts Tapology for the
       rest of the run instead of waiting on it."""
    import time
    if _BUDGET["tap_off"] or not _budget_left():
        return None
    time.sleep(max(0, 1 - (time.time() - _TAPLAST[0])))
    try:
        r = rq.get(TAP + path, params=params or None, impersonate="safari", timeout=15)
    except Exception:
        return None
    _TAPLAST[0] = time.time()
    if r.status_code == 429:
        _BUDGET["tap_off"] = True
        return None
    return r if r.status_code == 200 else None


def _opponents(name):
    """The men he meets on the board's own BOXFIGHTS, folded: the check that
       a Tapology page is his and not a namesake's."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import pagefile
        m = re.search(r"  var BOXFIGHTS = (\[\[.*?\]\]);", pagefile.read(), re.S)
        bouts = json.loads(m.group(1)) if m else []
    except Exception:
        return []
    me = fold(name)
    return [fold(f[5] if fold(f[3]) == me else f[3]) for f in bouts
            if len(f) > 5 and me in (fold(f[3]), fold(f[5]))]


def tapology(name, vs=()):
    """His picture off Tapology when The Ring has no man: the undercard of
       Zuffa Boxing 14 (Ntambwe, Animashaun, Cleary, Talley, Mendy and six
       more) is on Tapology and nowhere else free (Dec 4, 2026). Its pages
       are Cloudflare-walled to a Chrome fingerprint but answer a Safari one
       with a plain request, and its pictures are a plain CDN. Searched by his
       surname; a result is his when it is a Boxer Page and its record names
       a man he meets on the board, else when it is the one exact name."""
    import html
    want = fold(name)
    if not want:
        return ""
    vs = [v for v in (vs or _opponents(name)) if v]
    r = _tap("/search", term=want.split()[-1], mainSearchFilter="fighters")
    if not r:
        return ""
    rows = re.findall(r"<td class='altA'><a href=\"(/fightcenter/fighters/[^\"]+)\">([^<]+)</a>", r.text)
    bare = lambda n: fold(re.sub(r'"[^"]*"', " ", html.unescape(n)))
    exact = [h for h, n in rows if bare(n) == want]
    near = [h for h, n in rows if h not in exact and set(want.split()) & set(bare(n).split())]
    sole = ""
    for h in (exact + near if vs else exact)[:8]:
        got = _tap(h)
        t = got.text if got else ""
        if "| Boxer Page |" not in t:
            continue
        img = re.search(r"<meta content='(https://images\.tapology\.com/[a-z_]+_images/[^']+)' property='og:image'>", t)
        if not img:
            continue
        low = " ".join(fold(re.sub(r"[\W\d_]+", " ", html.unescape(t))).split())
        if any(re.search(r"\b%s\b" % re.escape(v), low) for v in vs):
            return html.unescape(img.group(1))
        if h in exact and len(exact) == 1:
            sole = html.unescape(img.group(1))
    return sole


def boxlive(name, vs=()):
    """His cut-out off Box.Live (box.live/boxers/<slug>/, a plain request):
       the og:image of his own page, kept only when its file carries his
       surname and, where the board knows whom he meets, the page names that
       man. Jesse Hart and Andrew Tabiti are here and not on Tapology."""
    import html
    want = fold(name)
    if not want:
        return ""
    vs = [v for v in (vs or _opponents(name)) if v]
    try:
        r = rq.get("https://box.live/boxers/%s/" % slug(name), impersonate="chrome", timeout=30)
    except Exception:
        return ""
    if r.status_code != 200:
        return ""
    img = re.search(r'<meta property="og:image" content="(https://box\.live/wp-content/uploads/[^"]+)"', r.text)
    if not img or want.split()[-1] not in fold(re.sub(r"[\W\d_]+", " ", img.group(1).rsplit("/", 1)[-1])):
        return ""
    low = " ".join(fold(re.sub(r"[\W\d_]+", " ", html.unescape(r.text))).split())
    if vs and not any(re.search(r"\b%s\b" % re.escape(v), low) for v in vs):
        return ""
    return img.group(1)


def square(im):
    """A square on his head: a cut-out by its own outline, the way face()
       takes The Ring's; a photo by a face found where OpenCV is installed,
       else the top of the frame at its centre, where a weigh-in or profile
       picture holds him."""
    from PIL import Image
    w, h = im.size
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        a = im.getchannel("A").point(lambda v: 255 if v > 40 else 0)
        if a.getbbox() and a.getextrema()[0] == 0:
            top = a.getbbox()[1]
            head = a.crop((0, top, w, top + int(h * 0.3))).getbbox()
            cx = (head[0] + head[2]) // 2 if head else w // 2
            side = min(w, h)
            x0 = max(0, min(w - side, cx - side // 2))
            tile = Image.new("RGBA", (side, side), (21, 23, 27, 255))
            tile.alpha_composite(im.crop((x0, max(0, top - side // 25), x0 + side, max(0, top - side // 25) + side)))
            return tile.convert("RGB").resize((400, 400), Image.LANCZOS)
    im = im.convert("RGB")
    side, cx, y0 = int(min(w, h * 0.62)), w // 2, 0
    try:
        import cv2
        import numpy as np
        cc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        fs = cc.detectMultiScale(cv2.cvtColor(np.array(im), cv2.COLOR_RGB2GRAY), 1.1, 6,
                                 minSize=(max(24, h // 14),) * 2)
        if len(fs):
            x, y, fw, fh = max(fs, key=lambda f: f[2] * f[3])
            side, cx, y0 = min(int(fh * 2.6), w, h), x + fw // 2, max(0, y - int(fh * 0.55))
    except Exception:
        pass
    x0 = max(0, min(w - side, cx - side // 2))
    tile = Image.new("RGB", (side, side), (21, 23, 27))
    tile.paste(im.crop((x0, y0, x0 + side, y0 + side)), (0, 0))
    return tile.resize((400, 400), Image.LANCZOS)


def elsewhere(name, vs=()):
    """His face when The Ring has none -- Box.Live's cut-out, else Tapology's
       picture -- kept as the board's file; once a run per man, and never
       over a face already kept."""
    from PIL import Image
    path = os.path.join(FACES, slug(name) + ".jpg")
    if os.path.exists(path):
        return "box:" + slug(name)
    key = (fold(name), tuple(vs or ()))
    if key in _TRIED:
        return ""
    _TRIED.add(key)
    if not _on_now(name) or not _budget_left():
        return ""
    _BUDGET["men"] -= 1
    for where, look in (("Box.Live", boxlive), ("Tapology", tapology)):
        src = look(name, vs)
        if not src:
            continue
        try:
            raw = rq.get(src, impersonate="safari", timeout=30).content
            os.makedirs(FACES, exist_ok=True)
            square(Image.open(io.BytesIO(raw))).save(path, quality=90)
        except Exception as e:
            print("  %s: %s picture: %s" % (name, where, e))
            continue
        print("  %s: face off %s" % (name, where))
        return "box:" + slug(name)
    print("  %s: no face on Box.Live or Tapology" % name)
    return ""


def boxer(name, near=None, vs=()):
    """Find him, keep his face if the board has none, and say what The Ring has."""
    p = find(name, near)
    if not p:
        print("  %s: not on The Ring" % name)
        elsewhere(name, vs)
        return None, None
    rec = ((p.get("records") or {}).get("pro")) or {}
    div = ((p.get("primaryDivision") or {}).get("name") or "").replace("Ring", "").replace("Men", "").replace("Women", "").strip(" –-")
    out = {"id": p["id"], "name": p.get("name", name),
           "record": "%s-%s-%s" % (rec.get("wins", 0), rec.get("losses", 0), rec.get("draws", 0)) if rec else "",
           "kos": rec.get("knockouts"), "division": div}
    path = os.path.join(FACES, slug(name) + ".jpg")
    out["face"] = ("box:" + slug(name)) if os.path.exists(path) else face(p, name)
    keep = json.load(open(KEEP)) if os.path.exists(KEEP) else {}
    keep[slug(name)] = out
    json.dump(keep, open(KEEP, "w"), indent=1, sort_keys=True)
    return out, p


def pair(a, b):
    """Both men of one bout: the second through the first where it can."""
    oa, pa = boxer(a, vs=[fold(b)])
    ob, _ = boxer(b, near=pa, vs=[fold(a)])
    return oa, ob


FLAGS = os.path.join(D, "site", "flags.json")
FLAGDIR = os.path.join(D, "site", "ico", "flags")
COUNTRIES = os.path.join(D, "data", "countries.json")


def flag_code(nat):
    """The Ring's country as the board's flag file: the name ESPN's codes are
       kept under, else its two-letter code with the flag fetched once."""
    names = json.load(open(COUNTRIES))
    country = (nat or {}).get("country") or ""
    if names.get(country):
        return names[country]
    iso = ((nat or {}).get("countryCode") or "").lower()
    if not iso:
        return ""
    path = os.path.join(FLAGDIR, iso + ".png")
    if not os.path.exists(path):
        from PIL import Image
        r = rq.get("https://flagcdn.com/w160/%s.png" % iso, impersonate="chrome", timeout=30)
        if r.status_code != 200:
            return ""
        im = Image.open(io.BytesIO(r.content)).convert("RGBA")
        im.thumbnail((72, 72), Image.LANCZOS)
        im.save(path, optimize=True)
    names[country] = iso
    json.dump(names, open(COUNTRIES, "w"), indent=1, sort_keys=True, ensure_ascii=False)
    return iso


def flags():
    """A boxer's flag, from The Ring's nationality, the way an MMA man's comes
       from ESPN (Jose, Oct 18, 2026). A boxer has no ESPN id, so his flag is
       kept under box:<his name> in site/flags.json, the key his face uses."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import pagefile
    m = re.search(r"  var BOXFIGHTS = (\[\[.*?\]\]);", pagefile.read(), re.S)
    bouts = json.loads(m.group(1)) if m else []
    have = json.load(open(FLAGS)) if os.path.exists(FLAGS) else {}
    new, miss = 0, []
    for f in bouts:
        a, b = f[3], f[5]
        if not a or not b or "TBA" in (a + b):
            continue
        ka, kb = "box:" + slug(a), "box:" + slug(b)
        if have.get(ka) and have.get(kb):
            continue
        # only the two men of the bout: each by name, or through the other
        pa = find(a, scan=False)
        pb = find(b, near=pa, scan=False)
        if pb and not pa:
            pa = find(a, near=pb, scan=False)
        for k, p, n in ((ka, pa, a), (kb, pb, b)):
            if have.get(k):
                continue
            code = flag_code((p or {}).get("nationality"))
            if code:
                have[k] = code
                new += 1
            else:
                miss.append(n)
    json.dump(have, open(FLAGS, "w"), separators=(",", ":"), sort_keys=True)
    print("boxing flags: %d new, %d not on The Ring: %s" % (new, len(miss), ", ".join(miss)))


if __name__ == "__main__" and sys.argv[1:] == ["--flags"]:
    flags()
elif __name__ == "__main__":
    names = sys.argv[1:]
    for i in range(0, len(names) - 1, 2):
        print(pair(names[i], names[i + 1]))
