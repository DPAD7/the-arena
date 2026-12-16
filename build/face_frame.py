"""Where each face's eyes sit in its picture, measured once.

   ESPN frames a headshot on the top of the head, so a man with tall hair has
   his face pushed down and shrunk: Stephon Castle's eyes sit well below
   everybody else's and a fixed crop showed him low and cut off (Jose,
   Dec 16, 2026: "Just auto fix if a MFer has weird hair or not formatting --
   add that to the code").

   This reads every picture the board draws -- the files in site/faces
   (NFL, college, UFC, boxing) and ESPN's NBA headshots, which the wallet
   asks ESPN for directly -- finds the face (OpenCV's own Haar cascades; a
   skin-and-alpha read when no face is found) and writes, per picture,

       site/face_frame.json   {"<league>/<id>": [eye, face, x], ...}

   eye  the eye line, per mille of the picture's height
   face the face's height (brow to chin), per mille of the picture's height
   x    the face's center, per mille of the picture's width

   plus "_std": the board's standard [eye, face] (the median passer's face,
   the look of today's passer cards), which the page lines every other face up against. A
   picture is measured again only when its bytes change (data/face_frame_seen.json
   keeps a hash per path). Nothing here needs a paid service.

   Usage:  python3 face_frame.py [--no-nba] [--all]
"""
import hashlib
import io
import json
import os
import sys

import numpy as np

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACES = D + "/site/faces"
OUT = D + "/site/face_frame.json"
SEEN = D + "/data/face_frame_seen.json"
NBA_TEAMS = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams"
NBA_ROSTER = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/%s/roster"
NBA_HEAD = "https://a.espncdn.com/i/headshots/nba/players/full/%s.png"
LEAGUES = ("nfl", "college-football", "mma", "box")

_cv = None


def cv():
    global _cv
    if _cv is None:
        import cv2
        if not hasattr(cv2, "CascadeClassifier"):
            # OpenCV 5 moved the cascades out of the main wheel: the sweep
            # pins "<5"; without them only the skin read runs
            _cv = (cv2, None, None, None, None)
            return _cv
        h = cv2.data.haarcascades
        _cv = (cv2,
               cv2.CascadeClassifier(h + "haarcascade_frontalface_default.xml"),
               cv2.CascadeClassifier(h + "haarcascade_frontalface_alt2.xml"),
               cv2.CascadeClassifier(h + "haarcascade_profileface.xml"),
               cv2.CascadeClassifier(h + "haarcascade_eye.xml"))
    return _cv


def load(blob):
    """RGB on mid grey, and the alpha (None for a photograph)."""
    from PIL import Image
    im = Image.open(io.BytesIO(blob))
    im.load()
    alpha = None
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        a = np.asarray(im)[:, :, 3]
        if a.min() < 250:
            alpha = a
        bg = Image.new("RGBA", im.size, (128, 128, 128, 255))
        bg.alpha_composite(im)
        im = bg
    return np.asarray(im.convert("RGB")), alpha


def haar(rgb):
    cv2, front, alt, prof, eyes = cv()
    if front is None:
        return None
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    g = cv2.equalizeHist(g)
    H, W = g.shape
    lo = int(min(H, W) * 0.12)
    for casc, nb in ((front, 5), (alt, 4), (front, 3), (prof, 4)):
        got = casc.detectMultiScale(g, scaleFactor=1.06, minNeighbors=nb, minSize=(lo, lo))
        # the face of a headshot is big and in the top two thirds
        got = [b for b in got if b[1] + b[3] / 2 < H * 0.7 and b[2] < W * 0.8]
        if len(got):
            x, y, w, h = max(got, key=lambda b: b[2] * b[3])
            # the eye line, from the eyes themselves when both are found
            top = g[y:y + h // 2 + h // 8, x:x + w]
            es = eyes.detectMultiScale(top, scaleFactor=1.05, minNeighbors=4,
                                       minSize=(max(4, w // 10), max(4, w // 10)), maxSize=(w // 2, w // 2))
            es = sorted(es, key=lambda e: e[2] * e[3], reverse=True)[:2]
            if len(es) == 2 and abs((es[0][1] + es[0][3] / 2) - (es[1][1] + es[1][3] / 2)) < h * 0.12 \
                    and abs(es[0][0] - es[1][0]) > w * 0.2:
                ey = y + sum(e[1] + e[3] / 2 for e in es) / 2
            else:
                ey = y + h * 0.42
            # a Haar box runs brow to lip; the face is a fifth longer, to the chin
            return ey / H, h * 1.2 / H, (x + w / 2) / W, "haar"
    return None


def skin(rgb, alpha):
    """No face found: the skin of the head. Its top is the brow line under any
       hair, its widest run the cheeks; the eyes sit a little under the top."""
    cv2 = cv()[0]
    H, W = rgb.shape[:2]
    ycc = cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb)
    m = (ycc[:, :, 1] > 135) & (ycc[:, :, 1] < 180) & (ycc[:, :, 2] > 85) & (ycc[:, :, 2] < 135)
    if alpha is not None:
        m &= alpha > 128
    m[int(H * 0.75):] = False          # the shoulders and the shirt
    rows = m.sum(1)
    hit = np.where(rows > W * 0.06)[0]
    if len(hit) < H * 0.08:
        return None
    top = hit[0]
    # the head is the run of skin rows from its top down to the neck: where
    # the run narrows to under half its widest, or ends
    run = rows[top:]
    wide = run[: max(1, int(H * 0.3))].max()
    end = top + len(run)
    for i, r in enumerate(run):
        if i > H * 0.12 and r < wide * 0.45:
            end = top + i
            break
    fh = end - top
    cols = np.where(m[top:end].sum(0) > fh * 0.2)[0]
    cx = (cols[0] + cols[-1]) / 2 / W if len(cols) else 0.5
    return (top + fh * 0.33) / H, fh * 1.05 / H, cx, "skin"


def measure(blob):
    rgb, alpha = load(blob)
    got = haar(rgb) or skin(rgb, alpha)
    if not got:
        return None
    e, f, x, how = got
    # a headshot's face fills a third of the picture or more; anything else
    # is a misread (a face in the crowd, a glove), and draws as it always did
    if not (0.2 < e < 0.75 and 0.3 < f < 0.95):
        return None
    return [int(round(e * 1000)), int(round(f * 1000)), int(round(x * 1000))], how


def files():
    """league/id -> the picture the page draws (png before webp: the png is
       what every face path asks for)"""
    out = {}
    for lg in LEAGUES:
        d = os.path.join(FACES, lg)
        if not os.path.isdir(d):
            continue
        for n in sorted(os.listdir(d)):
            stem, ext = os.path.splitext(n)
            if ext.lower() not in (".png", ".jpg", ".jpeg", ".webp") or stem == "unknown":
                continue
            k = lg + "/" + stem
            if k in out and not n.endswith(".png"):
                continue
            out[k] = os.path.join(d, n)
    return out


def nba_ids():
    from curl_cffi import requests as rq
    ids = set()
    try:
        teams = rq.get(NBA_TEAMS, timeout=20).json()["sports"][0]["leagues"][0]["teams"]
    except Exception as e:
        print("nba teams: %s" % e)
        return ids
    for t in teams:
        tid = t["team"]["id"]
        try:
            for a in rq.get(NBA_ROSTER % tid, timeout=20).json().get("athletes", []):
                if str(a.get("id", "")).isdigit():
                    ids.add(str(a["id"]))
        except Exception as e:
            print("nba roster %s: %s" % (tid, e))
    return ids


def main():
    redo = "--all" in sys.argv
    old = json.load(open(OUT)) if os.path.exists(OUT) and not redo else {}
    seen = json.load(open(SEEN)) if os.path.exists(SEEN) and not redo else {}
    new = dict((k, v) for k, v in old.items() if not k.startswith("_"))
    hows = {}
    fresh = 0
    for k, p in files().items():
        blob = open(p, "rb").read()
        h = hashlib.sha1(blob).hexdigest()[:12]
        if seen.get(k) == h:
            continue
        seen[k] = h
        new.pop(k, None)
        try:
            got = measure(blob)
        except Exception as e:
            print("%s: %s" % (k, e))
            got = None
        if got:
            new[k], how = got
            hows[how] = hows.get(how, 0) + 1
        fresh += 1
    if "--no-nba" not in sys.argv:
        from curl_cffi import requests as rq
        from concurrent.futures import ThreadPoolExecutor
        want = [i for i in sorted(nba_ids()) if "nba/" + i not in seen]

        def one(i):
            try:
                r = rq.get(NBA_HEAD % i, timeout=20)
                return i, (r.content if r.status_code == 200 else b"")
            except Exception:
                return i, None
        with ThreadPoolExecutor(8) as ex:
            for i, blob in ex.map(one, want):
                if blob is None:
                    continue           # asked again next time
                seen["nba/" + i] = hashlib.sha1(blob).hexdigest()[:12] if blob else "none"
                got = measure(blob) if blob else None
                if got:
                    new["nba/" + i], how = got
                    hows[how] = hows.get(how, 0) + 1
                fresh += 1
    # the standard: the median passer's face, the look of the passer cards
    # today, which every other face is lined up against
    hs = [v for k, v in new.items() if not k.startswith("_")]
    qb = [v for k, v in new.items() if k.split("/")[0] in ("nfl", "college-football")] or hs
    if qb:
        new["_std"] = [int(np.median([v[0] for v in qb])), int(np.median([v[1] for v in qb]))]
    body = json.dumps(dict(sorted(new.items())), separators=(",", ":"))
    if "--dry" in sys.argv:
        print("face_frame: dry, %d measured, nothing written" % fresh)
        return
    if not os.path.exists(OUT) or open(OUT).read() != body:
        open(OUT, "w").write(body)
    json.dump(dict(sorted(seen.items())), open(SEEN, "w"), separators=(",", ":"))
    print("face_frame: %d measured (%s), %d on file, standard %s"
          % (fresh, ", ".join("%s %d" % kv for kv in sorted(hows.items())) or "none",
             len(hs), new.get("_std")))


if __name__ == "__main__":
    main()
