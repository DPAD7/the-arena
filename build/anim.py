"""The fight, cut for playback: site/anim/<bout>.json and site/anim/index.json.

   Every six seconds through a card, log_fights.py writes what ESPN says each
   man has landed -- by target and by range -- and where the clock stands;
   fight_plays.jsonl carries the moments ESPN calls out, takedowns, knockdowns,
   submission attempts, pauses. This turns that into what the card plays back:

     ev       every strike, one entry each, spread evenly across the six
              seconds it arrived in: {t, w, k, p, sig} for a significant one
              (w = a|b who threw it, k = head|body|leg, p = d|c|g for range),
              {t, w, grey} for a landed one ESPN did not call significant,
              {t, w, miss} for one thrown and missed, kd:1 on the one that put
              a man down; and {t, state, cl, gr, ac, bc} once a sample, saying
              how many clinch and ground strikes came in and how much control
              each man added, which is what moves the seam and turns the card
     moments  the called moments, on the same clock
     stop     the second the bout ended; how, fr, fc the method, round, time
     won      0 if the man on the left of the card won, 1 for the right
     fb       where the finishing strike landed

   The left man on the card is a and red; the right is b and blue -- the same
   order the card draws them in, read from FIGHTS in master.html, so the
   playback can never put a man on the wrong side of his own card.

   The feed breaks significant strikes down by distance head/body/leg and
   clinch head only; whatever is significant and neither is taken as ground.
   Total strikes have no breakdown at all, so a landed non-significant strike
   is grey and a missed one is hollow, and both land anywhere.

   Usage:  python3 build/anim.py            every logged bout
           python3 build/anim.py 401905375  one bout
"""
import glob
import json
import os
import re
import sys

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
import pagefile
SUB = "live" if os.environ.get("ARENA_LIVE") else ""
LOG = os.path.join(D, "data", SUB, "fight_log.jsonl")
PLAYS = os.path.join(D, "data", SUB, "fight_plays.jsonl")
WON = os.path.join(D, "data", "fight_winners.json")
OUT = os.path.join(D, "site", "anim", SUB)

HOW = {"ko/tko": "TKO", "ko": "KO", "tko": "TKO", "submission": "SUB", "sub": "SUB",
       "decision - unanimous": "UD", "decision - split": "SD", "decision - majority": "MD",
       "u dec": "UD", "s dec": "SD", "m dec": "MD", "decision": "DEC", "dq": "DQ", "nc": "NC"}
KEEP = ("Takedown Attempt", "Takedown", "Knockdown", "Submission Attempt", "Reversal",
        "Round Pause", "Round Unpause", "Round Start")
SIG = [("sigDistanceHeadStrikesLanded", "head", "d"), ("sigDistanceBodyStrikesLanded", "body", "d"),
       ("sigDistanceLegStrikesLanded", "leg", "d"), ("sigClinchHeadStrikesLanded", "head", "c")]


def rows(path):
    for line in open(path):
        line = line.strip()
        if not line:
            continue
        try:
            yield json.loads(line)
        except ValueError:
            continue


def clock_secs(s):
    m = re.match(r"^(\d+):(\d\d)$", str(s or ""))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def cards():
    """the card's own left and right, by ESPN id, per bout"""
    s = pagefile.read()
    i = s.index("  var FIGHTS = [[")
    j = s.index("];", i)
    out = {}
    for f in json.loads(s[i + len("  var FIGHTS = "):j + 1]):
        out[str(f[1])] = {"L": (f[3], str(f[4])), "R": (f[5], str(f[6]))}
    # the market says how many rounds the bout was for. site/prices.json, not
    # the copy baked into the page: the baked one is the thin eleven-market
    # read and carries no "rounds", which is how Tsarukyan's five-round bout
    # was drawn with three (Sep 20, 2026)
    try:
        fp = json.load(open(os.path.join(D, "site", "prices.json"))).get("FPROPS") or {}
    except (ValueError, OSError):
        fp = {}
    for b in out:
        out[b]["rounds"] = (fp.get(b) or {}).get("rounds")
    return out


def last_name(n):
    # a suffix is not a surname: Raul Rosas Jr. is ROSAS (Sep 28, 2026)
    bits = [b for b in str(n or "").strip().split(" ")
            if b.lower().strip(".,") not in ("jr", "sr", "ii", "iii", "iv")]
    return (bits[-1] if bits else "").upper()


def stamp(at):
    import datetime as dt
    try:
        return dt.datetime.fromisoformat(str(at).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def control(samples, side):
    """When each man held control, read off the live samples and nothing else.

       ESPN's timeInControl is a running total. Between two readings in which
       a man's total went up by n seconds, he held control for those n seconds,
       ending at the later reading -- so the stretch is drawn at the fight
       clock of that reading, n seconds long, on his side. Back-to-back
       stretches are one hold. A bout with no live readings has no stretch at
       all: a round's total spread across the round is a guess, and the bar
       is drawn only where it happened (Jose, Nov 7, Nov 8, Dec 5, 2026:
       "needs to be as it's happening, not guessing").

       ESPN moves its clock about every thirty seconds and the readings come
       every six, so a reading's fight time is the clock it shows plus the
       seconds since that clock first showed, never past the next clock it
       shows. The clock is time LEFT while the bout is on."""
    live = []
    for r in sorted(samples, key=lambda r: str(r.get("at"))):
        if r.get("state") != "in":
            continue
        rd = int(r.get("round") or 0)
        left = clock_secs(r.get("clock"))
        at = stamp(r.get("at"))
        if rd < 1 or left is None or at is None:
            continue
        tot = {}
        for m in r.get("men") or []:
            w = side.get(str(m.get("id")))
            if w:
                tot[w] = float((m.get("stats") or {}).get("timeInControl") or 0)
        live.append({"rd": rd, "base": (rd - 1) * 300 + (300 - left), "at": at, "tot": tot})
    # the fight time of each reading, walked on from the clock it shows
    for k, r in enumerate(live):
        first = k
        while first > 0 and live[first - 1]["base"] == r["base"] and live[first - 1]["rd"] == r["rd"]:
            first -= 1
        cap = r["rd"] * 300
        for j in range(k + 1, len(live)):
            if live[j]["base"] != r["base"]:
                if live[j]["rd"] == r["rd"]:
                    cap = min(cap, live[j]["base"])
                break
        r["t"] = min(cap, r["base"] + max(0.0, r["at"] - live[first]["at"]))
    segs = {"a": [], "b": []}
    for p, n in zip(live, live[1:]):
        for w in ("a", "b"):
            got = n["tot"].get(w, 0) - p["tot"].get(w, 0)
            if got <= 0 or w not in p["tot"]:
                continue
            t1 = n["t"]
            if n["rd"] != p["rd"]:
                # counted after the horn: it was had at the end of the round before
                t1 = min(p["rd"] * 300, p["t"] + got)
            t0 = max((t1 - 0.01) // 300 * 300, t1 - got)
            if t1 - t0 < 0.5:
                continue
            s = segs[w]
            # one reading apart is one hold: the totals move in thirty-second steps
            if s and t0 <= s[-1][1] + 6.5:
                s[-1][1] = max(s[-1][1], t1)
            else:
                s.append([t0, t1])
    out = [{"w": w, "t0": round(a, 1), "t1": round(b, 1)} for w in ("a", "b") for a, b in segs[w]]
    return sorted(out, key=lambda c: c["t0"])


def cut(bout, samples, plays, card, won_name):
    samples = sorted(samples, key=lambda r: r["at"])
    # a = left of the card, b = right
    side = {card["L"][1]: "a", card["R"][1]: "b"}
    names = [last_name(card["L"][0]), last_name(card["R"][0])]

    def t_of(r):
        left = clock_secs(r.get("clock"))
        rd = int(r.get("round") or 1)
        if r.get("state") == "post":
            # the result clock is time into the round
            into = r.get("secs") if isinstance(r.get("secs"), (int, float)) else (left or 0)
            return (max(1, rd) - 1) * 300 + float(into)
        if left is None:
            return None
        return (max(1, rd) - 1) * 300 + (300 - left)

    def stats(r):
        out = {}
        for m in r.get("men") or []:
            w = side.get(str(m.get("id")))
            if w:
                out[w] = m.get("stats") or {}
        return out

    ev, prev, prev_t = [], None, 0.0
    rounds_seen = 1
    for r in samples:
        if r.get("state") not in ("in", "post"):
            continue
        if r.get("state") == "in" and int(r.get("round") or 0) < 1:
            continue
        t = t_of(r)
        if t is None:
            continue
        rounds_seen = max(rounds_seen, int(r.get("round") or 1))
        now = stats(r)
        if prev is not None and t > prev_t:
            span = t - prev_t
            state = {"t": round(t), "state": 1, "cl": 0, "gr": 0, "ac": 0, "bc": 0}
            for w in ("a", "b"):
                p, n = prev.get(w) or {}, now.get(w) or {}
                d = lambda k: max(0, int((n.get(k) or 0) - (p.get(k) or 0)))
                got = []
                sig_sum = 0
                for key, k, pos in SIG:
                    c = d(key)
                    sig_sum += c
                    got += [{"w": w, "k": k, "p": pos, "sig": 1} for _ in range(c)]
                    if pos == "c":
                        state["cl"] += c
                ground = max(0, d("sigStrikesLanded") - sig_sum)
                state["gr"] += ground
                got += [{"w": w, "k": "head", "p": "g", "sig": 1} for _ in range(ground)]
                grey = max(0, d("totalStrikesLanded") - d("sigStrikesLanded"))
                got += [{"w": w, "grey": 1} for _ in range(grey)]
                miss = max(0, d("totalStrikesAttempted") - d("totalStrikesLanded"))
                got += [{"w": w, "miss": 1} for _ in range(miss)]
                kd = d("knockDowns")
                if kd:
                    heads = [g for g in got if g.get("k") == "head" and g.get("sig")]
                    (heads[-1] if heads else (got[-1] if got else None) or {}).update({"kd": 1})
                    if not got:
                        got.append({"w": w, "k": "head", "p": "d", "sig": 1, "kd": 1})
                state["ac" if w == "a" else "bc"] += d("timeInControl")
                # spread them across the sample, in the order they were counted
                n_got = len(got)
                for idx, g in enumerate(got):
                    g["t"] = round(prev_t + span * (idx + 1) / (n_got + 1), 2)
                    ev.append(g)
            ev.append(state)
        prev, prev_t = now, t
    ev.sort(key=lambda e: e["t"])

    last = samples[-1]
    post = [r for r in samples if r.get("state") == "post"]
    fin = post[-1] if post else last
    stop = t_of(fin) or prev_t
    how = HOW.get(str(fin.get("result") or "").lower().strip(), str(fin.get("result") or "").upper()[:4])
    fr = int(fin.get("round") or 0) or None
    fc = fin.get("clock") if fin.get("state") == "post" else None
    # the result clock is time into the round -- except when ESPN writes it
    # as time left: Parsons v Souza ended 4:16 into R1, the live clock read
    # 0:41 left, and the result came as "0:44", so the playback stopped at
    # 0:44 with every strike after it (Jose, Nov 7, 2026: "the times don't
    # match"). A stop before the live clock already reached is time left.
    live = [t_of(r) for r in samples if r.get("state") == "in" and int(r.get("round") or 0) == fr]
    live = [t for t in live if t is not None]
    reached = live[-1] if live else 0
    flip = (fr - 1) * 300 + (300 - (stop - (fr - 1) * 300)) if fr else stop
    if fin.get("state") == "post" and fr and stop < reached - 2 and \
            (fr - 1) * 300 <= reached <= fr * 300 and abs(flip - reached) < abs(stop - reached):
        into = flip - (fr - 1) * 300
        stop = flip
        fc = "%d:%02d" % (int(into) // 60, int(into) % 60)

    moments = []
    for p in sorted(plays, key=lambda p: (int(p.get("round") or 0), -(clock_secs(p.get("clock")) or 0))):
        w = p.get("what") or ""
        if not (w in KEEP or w.startswith("Pause Reason")):
            continue
        rd = int(p.get("round") or 0)
        left = clock_secs(p.get("clock"))
        if rd < 1:
            continue
        t = (rd - 1) * 300 + (300 - left if left is not None else 0)
        moments.append({"t": t, "what": w})

    won = None
    if won_name:
        if last_name(won_name) == names[0]:
            won = 0
        elif last_name(won_name) == names[1]:
            won = 1
    # where the finishing strike landed: the winner's last significant one
    fb = "head"
    if won is not None and how in ("TKO", "KO"):
        wsig = [e for e in ev if e.get("w") == ("a" if won == 0 else "b") and e.get("sig") and e.get("k")]
        if wsig:
            fb = wsig[-1]["k"]

    # the bout's length, never fewer rounds than it was fought
    rounds = max(int(card.get("rounds") or 3), rounds_seen, fr or 1)
    return {"bout": bout, "names": names, "rounds": rounds, "ev": ev, "moments": moments,
            "ctl": control(samples, side),
            "stop": round(stop, 2), "how": how, "fr": fr, "fc": fc, "won": won,
            "winner": last_name(won_name) if won_name else None, "fb": fb}


def main(only=None):
    card = cards()
    won = json.load(open(WON)) if os.path.exists(WON) else {}
    by, plays = {}, {}
    for r in rows(LOG):
        by.setdefault(str(r.get("bout")), []).append(r)
    for p in rows(PLAYS):
        plays.setdefault(str(p.get("bout")), []).append(p)
    os.makedirs(OUT, exist_ok=True)
    index = {}
    for f in glob.glob(os.path.join(OUT, "*.json")):
        if os.path.basename(f) != "index.json":
            try:
                d = json.load(open(f))
                index[str(d["bout"])] = {"names": d["names"], "rounds": d["rounds"], "how": d["how"]}
            except (ValueError, KeyError):
                pass
    done, skipped = 0, []
    for bout, samples in by.items():
        if only and bout != only:
            continue
        if bout not in card:
            skipped.append((bout, "not on a card"))
            continue
        if not any(r.get("state") == "post" for r in samples):
            skipped.append((bout, "never saw it end"))
            continue
        d = cut(bout, samples, plays.get(bout, []), card[bout], won.get(bout))
        # a recut keeps the winner the file already named when this copy of
        # the winners list has none for the bout (Parsons v Souza, Nov 7, 2026)
        if d["won"] is None:
            try:
                had = json.load(open(os.path.join(OUT, bout + ".json")))
                d["won"], d["winner"] = had.get("won"), had.get("winner")
                if d["won"] is not None and d["how"] in ("TKO", "KO"):
                    ws = [e for e in d["ev"] if e.get("w") == ("a" if d["won"] == 0 else "b") and e.get("sig") and e.get("k")]
                    d["fb"] = ws[-1]["k"] if ws else d["fb"]
            except (OSError, ValueError):
                pass
        if len([e for e in d["ev"] if not e.get("state")]) < 5:
            skipped.append((bout, "too few strikes logged"))
            continue
        json.dump(d, open(os.path.join(OUT, bout + ".json"), "w"), separators=(",", ":"))
        index[bout] = {"names": d["names"], "rounds": d["rounds"], "how": d["how"]}
        done += 1
        print("%s %-22s %s R%s %s  ev %d  moments %d  won %s" % (
            bout, " v ".join(d["names"]), d["how"], d["fr"], d["fc"], len(d["ev"]), len(d["moments"]), d["winner"]))
    json.dump(index, open(os.path.join(OUT, "index.json"), "w"), separators=(",", ":"))
    print("written: %d bouts, index of %d" % (done, len(index)))
    for b, why in skipped:
        print("skipped %s: %s" % (b, why))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
