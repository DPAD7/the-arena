"""Every picture the board draws, kept here rather than asked for each time.

   The page used to draw its club marks straight off ESPN's CDN and its
   fighters off ESPN and theScore. That is a request a reader's browser makes
   to somebody else, on every card, saying which game is being looked at --
   the same thing the four trackers were cut for. The faces of the passers
   were already ours; this makes the rest ours too.

     site/logos/nfl/<abbr>.png          32 clubs
     site/logos/ncaa/<espn id>.png      every college on the board
     site/faces/mma/<espn id>.png       the fighters, ESPN's picture
     site/faces/mma/s<score id>.png     theScore's, where ESPN has none

   Nothing is invented: a picture that will not come down is left out, and
   the page falls back to the original address for anything missing, so a
   fighter added tomorrow still has a face tonight.

   Usage:  python3 mirror.py            what is missing
           python3 mirror.py --all      everything again
"""
import json
import os
import re
import sys

from curl_cffi import requests as rq

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
import pagefile
ALL = "--all" in sys.argv
H = {"accept": "image/png,image/*;q=0.8"}

# the dark-ground mark: the board is black, and Ohio State's black lettering
# vanished on it (Jose, Oct 17, 2026); ESPN serves the plain one where a
# school has no dark one
ESPN_CLUB = "https://a.espncdn.com/combiner/i?img=/i/teamlogos/%s/500-dark/%s.png&w=96&h=96"
# 336, not 220: the bout card draws a fighter across his whole half of the
# head -- about 300 real pixels on a phone -- and a 220px picture blurs at
# that size. The passers were moved to 336 for the same reason; the fighters
# were missed (Jose, Sep 22, 2026: "make sure that none of the images are
# blurry for all 3 sports"). ESPN's combiner will serve any width asked for.
ESPN_MAN = ("https://a.espncdn.com/combiner/i?img=/i/headshots/mma/players/full/"
            "%s.png&w=336&h=336&scale=crop")
SCORE_MAN = "https://assets-sports-gcp.thescore.com/mma/fighter/%s/w192xh192_headshot.png"
# each picture that would not come down, and when: it is not asked for again
# for a day -- the same misses were asked for on every pass (Oct 12, 2026)
MISSES = D + "/data/mirror_misses.json"
# A face was fetched once and never again, so a wrong or old picture ESPN has
# since replaced stuck for good: Quentin Pasley wore another man's face from
# Sep 22 to Dec 16, 2026, when Jose saw it on Tafa v Pasley. Each fighter on
# the board is now asked for again once a week (when, in CHECKED -- a file's
# own time means nothing on a fresh checkout), and only a face that no longer
# matches ESPN's (FACE_DIFF) is pulled again. A replaced picture gets
# a new ?v= in the page's FACEV, because the service worker and _headers keep
# a face for a month under its address.
CHECKED = D + "/data/face_checked.json"
VERSIONS = D + "/data/face_versions.json"
RECHECK_DAYS = 7


def arrays():
    s = pagefile.read()
    out = {}
    for name in ("SCHED", "CFB", "FIGHTS"):
        m = re.search(r"var %s = (\[\[.*?\]\]);" % name, s, re.S)
        out[name] = json.loads(m.group(1)) if m else []
    m = re.search(r"var CFBID = (\{.*?\});", s, re.S)
    out["CFBID"] = json.loads(m.group(1)) if m else {}
    return out


# how far apart two pictures have to be, in bits of a 256-bit difference
# hash, before ours counts as the wrong face. ESPN re-shoots every man in fight
# week; a fresh photo of the same man lands under this and is left alone, and
# only a face that does not match is pulled again (Jose, Dec 16, 2026: new
# images only where a face is actually wrong). Pasley's wrong face was 61.
FACE_DIFF = 56


def dhash(blob, n=16):
    """A picture's shape in 256 bits: each pixel brighter than its right-hand
       neighbour, on an n+1 by n grey copy over black."""
    import io
    from PIL import Image
    im = Image.open(io.BytesIO(blob)).convert("RGBA")
    bg = Image.new("RGBA", im.size, (0, 0, 0, 255))
    bg.alpha_composite(im)
    px = list(bg.convert("L").resize((n + 1, n), Image.LANCZOS).getdata())
    return [px[r * (n + 1) + c] > px[r * (n + 1) + c + 1] for r in range(n) for c in range(n)]


def matches(a, b):
    """Our picture and ESPN's show the same face."""
    try:
        return sum(x != y for x, y in zip(dhash(a), dhash(b))) <= FACE_DIFF
    except Exception:
        return a == b


def keep(url, path, recheck=False):
    """One picture, if it is not here already and the wire will give it up.

       recheck: a fighter on the board whose picture has not been looked at
       for a week is compared with ESPN's, and replaced only on a mismatch.
       Answers None (held, unchanged), True (written), "changed" (an old
       picture replaced) or False (the wire gave nothing)."""
    full = D + "/site/" + path
    had = os.path.exists(full)
    if had and not ALL and not recheck:
        return None
    os.makedirs(os.path.dirname(full), exist_ok=True)
    try:
        r = rq.get(url, headers=H, impersonate="chrome", timeout=30)
    except Exception:
        return None if had else False
    if r.status_code != 200 or len(r.content) < 200:
        return None if had else False
    if had and matches(open(full, "rb").read(), r.content):
        return None
    open(full, "wb").write(r.content)
    # and the same picture as webp, which is what the face route reaches for
    # first. Left to faces.py this drifted: the pngs here were refetched at 336
    # and the old 220px webps stayed beside them, so the route went on serving
    # the small one and the card stayed blurry (Jose, Sep 22, 2026). Built in
    # memory and written whole, so a conversion that throws leaves no empty
    # file behind to be served in the png's place.
    if full.endswith(".png") and "/faces/" in full:
        webp = full[:-4] + ".webp"
        try:
            import io
            from PIL import Image
            buf = io.BytesIO()
            Image.open(full).convert("RGBA").save(buf, "WEBP", quality=82, method=6)
            if buf.tell() < 500:
                raise ValueError("wrote %d bytes" % buf.tell())
            open(webp, "wb").write(buf.getvalue())
        except Exception as e:
            if os.path.exists(webp) and os.path.getsize(webp) < 500:
                os.remove(webp)
            print("   %s stayed a png: %s" % (os.path.basename(full), e))
    return "changed" if had else True


def main():
    a = arrays()
    want = []
    clubs = {g[3] for g in a["SCHED"]} | {g[4] for g in a["SCHED"]}
    for ab in sorted(x for x in clubs if x):
        want.append((ESPN_CLUB % ("nfl", ab.lower()), "logos/nfl/%s.png" % ab.lower()))
    seen = set()
    for g in a["CFB"]:
        for ab in (g[3], g[4]):
            cid = a["CFBID"].get(ab)
            if not cid or cid in seen:
                continue
            seen.add(cid)
            want.append((ESPN_CLUB % ("ncaa", cid), "logos/ncaa/%s.png" % cid))
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc)
    # the men whose faces are asked for again: those on the last card that
    # has started and every card after it -- what the board is showing --
    # not the whole year's thousand (the weekly look stays cheap)
    stamp = now.strftime("%Y-%m-%dT%H:%MZ")
    began = [str(f[2]) for f in a["FIGHTS"] if str(f[2]) <= stamp]
    soon = (now - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%MZ")
    if began:
        last = dt.datetime.strptime(max(began)[:10], "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
        soon = min(soon, (last - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%MZ"))
    live = set()
    for f in a["FIGHTS"]:
        for eid, sid in ((f[4], f[12] if len(f) > 12 else ""),
                         (f[6], f[13] if len(f) > 13 else "")):
            if eid:
                want.append((ESPN_MAN % eid, "faces/mma/%s.png" % eid))
                if str(f[2]) >= soon:
                    live.add("faces/mma/%s.png" % eid)
            # theScore's copy only where ESPN has none. The page reaches for
            # ESPN's first and never gets past it, so mirroring both held 402
            # pictures that could not be drawn -- 18.8MB and 587 files, on
            # every deploy, for nothing. Not one of them was the only picture
            # we had of anybody (Jose, Sep 22, 2026: "so we don't need that?").
            if sid and not (eid and os.path.exists(
                    D + "/site/faces/mma/%s.png" % eid)):
                want.append((SCORE_MAN % sid, "faces/mma/s%s.png" % sid))
    try:
        misses = json.load(open(MISSES))
    except (OSError, ValueError):
        misses = {}
    try:
        checked = json.load(open(CHECKED))
    except (OSError, ValueError):
        checked = {}
    try:
        versions = json.load(open(VERSIONS))
    except (OSError, ValueError):
        versions = {}
    got = miss = had = rested = 0
    gone = []
    changed = []
    for url, path in want:
        recheck = False
        if path in live:
            try:
                recheck = now - dt.datetime.fromisoformat(checked[path]) >= dt.timedelta(days=RECHECK_DAYS)
            except (KeyError, ValueError):
                recheck = True
        last = misses.get(path)
        if last and not ALL and not os.path.exists(D + "/site/" + path):
            try:
                fresh = now - dt.datetime.fromisoformat(last) < dt.timedelta(days=1)
            except ValueError:
                fresh = False
            if fresh:
                rested += 1
                miss += 1
                gone.append(path)      # still none to be had, as far as we know
                continue
        r = keep(url, path, recheck)
        if r is not False and path in live:
            checked[path] = now.isoformat(timespec="minutes")
        if r == "changed":
            import hashlib
            key = os.path.basename(path)[:-4]
            versions[key] = hashlib.sha1(open(D + "/site/" + path, "rb").read()).hexdigest()[:8]
            changed.append(key)
            print("  face changed: %s" % path)
            r = True
        if r is None:
            had += 1
            misses.pop(path, None)
        elif r:
            got += 1
            misses.pop(path, None)
        else:
            miss += 1
            gone.append(path)
            misses[path] = now.isoformat(timespec="minutes")
            print("  no picture: %s" % path)
    json.dump(misses, open(MISSES, "w"), indent=0, sort_keys=True)
    checked = {k: v for k, v in checked.items() if k in live}
    json.dump(checked, open(CHECKED, "w"), indent=0, sort_keys=True)
    json.dump(versions, open(VERSIONS, "w"), indent=0, sort_keys=True)
    # the versions into the page, so a changed face is asked for at a new address
    page = pagefile.read()
    line = "  var FACEV = %s;" % json.dumps(versions, sort_keys=True, separators=(",", ":"))
    new = re.sub(r"^  var FACEV = \{.*?\};$", lambda m: line, page, count=1, flags=re.M)
    if new != page:
        print("FACEV written to the page" if pagefile.write(new) else "page moved under us: FACEV next run")
    if changed:
        print("faces changed: %s" % ", ".join(changed))
    if rested:
        print("  %d misses not asked again until a day has passed" % rested)
    # A man neither ESPN nor theScore has a picture of was still asked for by
    # every reader's browser, on every card, and answered 404 -- an outside
    # request that could never succeed. The names are written down so the page
    # skips straight to the silhouette and calls nobody (Jose, Sep 22, 2026:
    # "wire it so that it gets the new first and saves them").
    nopic = sorted({os.path.basename(p)[:-4] for p in gone
                    if p.startswith("faces/mma/")})
    json.dump(nopic, open(D + "/site/nopic.json", "w"),
              separators=(",", ":"))
    print("mirrored %d, already held %d, none to be had %d (of %d)" % (got, had, miss, len(want)))
    print("no picture anywhere: %d fighters, written to site/nopic.json" % len(nopic))


if __name__ == "__main__":
    main()
