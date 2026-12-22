"""The NBA calls learn from their own results (Dec 22, 2026).

   The nightly refit (build/nba_refit.py) learns the model from box scores,
   but the words were cut at fixed lines: 65%+ TAKE, 45%+ LEAN. This grades
   what the board actually called, night by night, and lets each market's
   two lines move on that record. It runs in every sweep, just before
   build/ticket.py, on the runner; nothing here needs the Mac.

   1. The record. site/ticket.json holds every call with its result for ten
      days. Each night whose games are all graded is written once to
      data/nba_record/<night>.json:

        {"night", "games", "m": {market: {"take": [W, L], "lean": [W, L],
                                           "pass": [W, L],
                                           "b": {"65": [W, L], ...}}}}

      take / lean / pass are the calls as the board made them (a PASS that
      lost is a right PASS, so "pass" [W, L] reads: L of them were right).
      "b" is the same rows by the model's own number in five-point bands,
      which is what lets a different line be tried on a night already
      played. Markets: the seven ladders (pts reb ast tpm pr pa pra), ml,
      h2h_<stat>, tog, dd, td. A push or a man who did not play is not a
      call's result and is left out.

      "g" is the worth-the-price record (Dec 22, 2026): the same rows by
      the gap between the model's percent and what the DraftKings price
      asks for (site/ticket.json "px", written by build/ticket.py worth()),
      in five-point bands from -30 to 30, split by his window: "in" is a
      price of -200 or better, "out" is a heavier favorite. Each band is
      [W, L, units], the units being one staked on every row at its price.
      It is kept to learn whether a gap wins more or pays more. No word
      reads it.

      "pb" is the hit record by price (Dec 22, 2026): the same rows by the
      model's band and then by what DraftKings asked, {model band: {price
      band: [W, L, units]}}. The price bands are his groups, the heavy side
      split in two: h2 -300 or worse (the board's HEAVY), h1 -299 to -201, fav -200 to -101, short
      even to +200, mid +201 to +500, long past that. A live night's prices
      are the ticket's own; a replayed night's are DraftKings' real prices
      of that night (data/nba_dk/<season>.csv.gz, Oct 20 to Dec 21, 2026,
      kept by build/nba_refit.py beside the replay as "$px"). It is a
      breakdown to read, so he can lay his own filter over the hit record:
      won, lost, and units last. No line moves on it and no word reads it.

   2. The lines. For each of the seven ladders (the markets whose word is a
      cut on the model's number), from every night the model has a number
      for. That is the whole season and the one before, not only the nights
      since the number went on the ticket (Dec 22, 2026: two live nights
      moved nothing): the nightly refit replays the model on every past
      night, each month scored by a fit that saw only the nights before it
      (build/nba_refit.py, data/nba_replay/<month>.json), and those are the
      model's own calls on those nights. A night from FIRST on that the
      ticket has graded is read live, off the ticket; every other night is
      the replay. Each night is marked, and the file says how many of each:

        TAKE line  starts at 65. It steps down while the band just under it
                   has won 65%+ on MINN+ calls, or up while the band just
                   over it has won under 65%. Past 85 the market has no
                   TAKE at all.
        LEAN line  starts at 45, the same walk on 45%.

   3. The check before a moved line is used. Every band whose word a move
      changes is graded only on nights the move did not learn from: for
      each night, the lines are picked from the nights before it, and the
      band counts on that night only if those earlier nights had already
      moved it. A move is kept when its bands, out of sample, did what the
      new word says on MINN+ calls (65%+ for a band made TAKE, under 65%
      for one taken out of TAKE, 45%+ for one made LEAN, under 45% for one
      made PASS). A move that fails, or has too few calls yet, is not used:
      that market keeps 65 / 45.

   Writes data/nba_lines.json, which build/ticket.py reads:
     {"lines": {market: {"take": 65 | null, "lean": 45}},
      "check": {market: the fixed and the moved record on the test nights,
                and "priced": the same two records by price band},
      "priced": {market: {word: {price band: [W, L, units]}}} -- the calls
                under the lines in use, on every night with a kept price}
   None of this is ever drawn: the page shows TAKE, LEAN or PASS and nothing else.

       python3 build/nba_learn.py            record, pick, check, write
       python3 build/nba_learn.py --dry      say what it would write
       python3 build/nba_learn.py --record   print the record by market
       python3 build/nba_learn.py --priced   print the hit record by price band
"""
import datetime as dt
import json
import os
import sys

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REC = os.path.join(D, "data", "nba_record")
OUT = os.path.join(D, "data", "nba_lines.json")
DRY = "--dry" in sys.argv
LAD = {"PTS": "pts", "REB": "reb", "AST": "ast", "3PM": "tpm", "PTS+REB": "pr", "PTS+AST": "pa", "PRA": "pra"}
H2H = {"PTS": "pts", "REB": "reb", "AST": "ast", "3PM": "tpm", "BLK": "blk", "PRA": "pra"}
SEVEN = ("pts", "reb", "ast", "tpm", "pr", "pa", "pra")
TAKE0, LEAN0 = 65, 45          # the fixed lines (build/ticket.py word_q)
TAKE_BAR, LEAN_BAR = 0.65, 0.45
MINN = 100                     # calls a band needs before it can move a line, and before a move is believed
TAKE_LO, TAKE_HI, LEAN_LO = 50, 85, 30
FIRST = "2026-12-22"           # the first night the ticket's ladder numbers were the rung-group calibrated model's; earlier nights are replayed
REPLAY = os.path.join(D, "data", "nba_replay")


def load(*p):
    try:
        return json.load(open(os.path.join(D, *p)))
    except (OSError, ValueError):
        return {}


def market(m):
    """a ticket row's market -> the record's key"""
    if m == "ML":
        return "ml"
    if m.startswith("H2H "):
        return "h2h_" + H2H.get(m[4:], m[4:].lower())
    if m.startswith("PTS TOG "):
        return "tog"
    if m in ("DD", "TD"):
        return m.lower()
    p = m.rsplit(" ", 1)
    if len(p) == 2 and p[0] in LAD and p[1].endswith("+"):
        return LAD[p[0]]
    return None


def night_of(e):
    return e.get("night") or (dt.datetime.fromisoformat(e["kick"].replace("Z", "+00:00")) - dt.timedelta(hours=10)).strftime("%Y-%m-%d")


def pay(o):
    """what one unit wins at an American price"""
    try:
        n = int(str(o).replace("\u2212", "-").replace("+", ""))
    except (TypeError, ValueError):
        return None
    return None if n == 0 else (n / 100.0 if n > 0 else 100.0 / -n)


PB = ("h2", "h1", "fav", "short", "mid", "long")
PB_NAME = {"h2": "-300 or worse", "h1": "-299 to -201", "fav": "-200 to -101", "short": "even to +200", "mid": "+201 to +500", "long": "+501 and up"}


def price_band(o):
    """an American price -> his group (build/nba_refit.py price_band, the same cuts)"""
    try:
        o = int(str(o).replace("\u2212", "-").replace("+", ""))
    except (TypeError, ValueError):
        return None
    if o == 0:
        return None
    return "h2" if o <= -300 else "h1" if o < -200 else "fav" if o < 100 else "short" if o <= 200 else "mid" if o <= 500 else "long"


def gap_band(g):
    return str(int(min(max(g, -30), 30) // 5 * 5))


def grade(T):
    """{night: its record} for every night on the ticket whose NBA games are all graded"""
    by = {}
    for gid, e in T.items():
        if e.get("sp") == "nba":
            by.setdefault(night_of(e), []).append(e)
    out = {}
    for night, es in by.items():
        if not all(e.get("done") for e in es):
            continue
        M = {}
        for e in es:
            px = e.get("px") or []
            for n, r in enumerate(e["rows"]):
                k = market(r[0])
                if not k or r[5] not in ("take", "lean", "pass") or r[7] not in ("W", "L"):
                    continue
                m = M.setdefault(k, {"take": [0, 0], "lean": [0, 0], "pass": [0, 0], "b": {}})
                i = 0 if r[7] == "W" else 1
                m[r[5]][i] += 1
                x, w = (px[n] if n < len(px) else None), pay(r[3])
                if r[6] is not None:
                    b = str(int(min(max(r[6], 0), 99.9) // 5 * 5))
                    m["b"].setdefault(b, [0, 0])[i] += 1
                    pb = price_band(r[3])
                    if pb and w is not None:
                        y = m.setdefault("pb", {}).setdefault(b, {}).setdefault(pb, [0, 0, 0])
                        y[i] += 1
                        y[2] = round(y[2] + (w if i == 0 else -1), 2)
                if x and w is not None:
                    g = m.setdefault("g", {"in": {}, "out": {}})["in" if w >= 0.5 else "out"].setdefault(gap_band(x[1]), [0, 0, 0])
                    g[i] += 1
                    g[2] = round(g[2] + (w if i == 0 else -1), 2)
        if M:
            out[night] = {"night": night, "games": len(es), "m": M}
    return out


def keep(nights):
    """write each graded night once (again only if a late result moved it)"""
    wrote = 0
    for night, rec in nights.items():
        f = os.path.join(REC, "%s.json" % night)
        try:
            old = json.load(open(f))
        except (OSError, ValueError):
            old = None
        if old != rec:
            wrote += 1
            if not DRY:
                os.makedirs(REC, exist_ok=True)
                json.dump(rec, open(f, "w"), separators=(",", ":"), sort_keys=True)
    return wrote


def record():
    """every kept night, oldest first"""
    out = []
    for f in sorted(os.listdir(REC)) if os.path.isdir(REC) else []:
        if f.endswith(".json"):
            j = load("data", "nba_record", f)
            if j.get("m"):
                out.append(j)
    return out


def replay():
    """{night: {market: {band: [W, L]}}} from the refit's replay, the seven ladders"""
    out = {}
    for f in sorted(os.listdir(REPLAY)) if os.path.isdir(REPLAY) else []:
        if not f.endswith(".json"):
            continue
        for key, nights in load("data", "nba_replay", f).items():
            k = key.split("+")[0]
            if k in SEVEN:
                for night, b in nights.items():
                    out.setdefault(night, {}).setdefault(k, {})["b"] = b
        for key, nights in (load("data", "nba_replay", f).get("$px") or {}).items():
            k = key.split("+")[0]
            if k in SEVEN:
                for night, pb in nights.items():
                    out.setdefault(night, {}).setdefault(k, {})["pb"] = pb
    return out


def units(R):
    """every night the lines learn from, oldest first: live from FIRST on where the ticket graded it, else replayed"""
    live = {n["night"]: n for n in R if n["night"] >= FIRST}
    out = [dict(n, live=1) for n in live.values()]
    out += [{"night": night, "m": m, "live": 0} for night, m in replay().items() if night not in live]
    return sorted(out, key=lambda n: n["night"])


def bands(nights, k):
    """a market's bands added over some nights: {band: [W, L]}"""
    B = {}
    for n in nights:
        for b, (w, l) in ((n["m"].get(k) or {}).get("b") or {}).items():
            x = B.setdefault(int(b), [0, 0])
            x[0] += w
            x[1] += l
    return B


def pbands(nights, k):
    """a market's rows with a price, added over some nights: {model band: {price band: [W, L, units]}}"""
    B = {}
    for n in nights:
        for b, d in ((n["m"].get(k) or {}).get("pb") or {}).items():
            for p, (w, l, u) in d.items():
                x = B.setdefault(int(b), {}).setdefault(p, [0, 0, 0])
                x[0] += w
                x[1] += l
                x[2] = round(x[2] + u, 2)
    return B


def ptally(B, take, lean, out=None):
    """priced rows under a pair of lines: {word: {price band: [W, L, units]}}"""
    out = out if out is not None else {}
    for b, d in B.items():
        t = out.setdefault(word(b, take, lean), {})
        for p, (w, l, u) in d.items():
            x = t.setdefault(p, [0, 0, 0])
            x[0] += w
            x[1] += l
            x[2] = round(x[2] + u, 2)
    return out


def rate(B, b):
    w, l = B.get(b, (0, 0))
    return (w / (w + l) if w + l else None), w + l


def pick(B):
    """the two lines a record asks for: (take or None, lean)"""
    def walk(start, bar, lo, hi):
        t = start
        r, n = rate(B, t - 5)
        while t - 5 >= lo and n >= MINN and r >= bar:
            t -= 5
            r, n = rate(B, t - 5)
        if t == start:
            r, n = rate(B, t)
            while t <= hi and n >= MINN and r < bar:
                t += 5
                r, n = rate(B, t)
        return t
    take = walk(TAKE0, TAKE_BAR, TAKE_LO, TAKE_HI)
    lean = min(walk(LEAN0, LEAN_BAR, LEAN_LO, take - 5), take)
    return (take if take <= TAKE_HI else None), lean


def word(b, take, lean):
    return "take" if take is not None and b >= take else "lean" if b >= lean else "pass"


def tally(B, take, lean):
    """a night's bands under a pair of lines: {word: [W, L]}"""
    out = {"take": [0, 0], "lean": [0, 0], "pass": [0, 0]}
    for b, (w, l) in B.items():
        x = out[word(b, take, lean)]
        x[0] += w
        x[1] += l
    return out


def check(nights, k, take, lean):
    """the moved bands of one market, graded out of sample. Returns
       (kept, the fixed record and the moved record on the test nights, why)"""
    moved = [b for b in range(0, 100, 5) if word(b, take, lean) != word(b, TAKE0, LEAN0)]
    fixed, new = {"take": [0, 0], "lean": [0, 0], "pass": [0, 0]}, {"take": [0, 0], "lean": [0, 0], "pass": [0, 0]}
    seen = {b: [0, 0] for b in moved}
    pf, pn = {}, {}             # the same test nights by price band, where a price was kept
    run = {}
    for i in range(1, len(nights)):
        for b, (w, l) in bands(nights[i - 1:i], k).items():
            x = run.setdefault(b, [0, 0])
            x[0] += w
            x[1] += l
        t0, l0 = pick(run)
        Bn = bands(nights[i:i + 1], k)
        for w, x in tally(Bn, TAKE0, LEAN0).items():
            fixed[w][0] += x[0]
            fixed[w][1] += x[1]
        for w, x in tally(Bn, t0, l0).items():
            new[w][0] += x[0]
            new[w][1] += x[1]
        Pn = pbands(nights[i:i + 1], k)
        ptally(Pn, TAKE0, LEAN0, pf)
        ptally(Pn, t0, l0, pn)
        for b in moved:
            # the nights before this one had already made this band's move
            if word(b, t0, l0) == word(b, take, lean) and b in Bn:
                seen[b][0] += Bn[b][0]
                seen[b][1] += Bn[b][1]
    ok, why = True, []
    for b in moved:
        w, l = seen[b]
        to, was = word(b, take, lean), word(b, TAKE0, LEAN0)
        r = w / (w + l) if w + l else None
        good = (w + l >= MINN) and ((r >= TAKE_BAR) if to == "take" else (r < TAKE_BAR) if was == "take" else (r >= LEAN_BAR) if to == "lean" else (r < LEAN_BAR))
        why.append({"band": b, "was": was, "to": to, "w": w, "l": l, "ok": bool(good)})
        ok &= bool(good)
    return ok, {"fixed": fixed, "moved": new, "bands": why, "priced": {"fixed": pf, "moved": pn}}


def main():
    T = load("site", "ticket.json")
    wrote = keep(grade(T))
    R = record()
    if "--record" in sys.argv:
        tot = {}
        for n in R:
            for k, m in n["m"].items():
                t = tot.setdefault(k, {"take": [0, 0], "lean": [0, 0], "pass": [0, 0]})
                for w in t:
                    t[w][0] += m[w][0]
                    t[w][1] += m[w][1]
        print("%d nights, %s to %s" % (len(R), R[0]["night"] if R else "-", R[-1]["night"] if R else "-"))
        for k, t in sorted(tot.items()):
            print("  %-8s TAKE %d-%d  LEAN %d-%d  PASS %d won, %d lost" % (k, t["take"][0], t["take"][1], t["lean"][0], t["lean"][1], t["pass"][0], t["pass"][1]))
        return
    N = units(R)
    if "--priced" in sys.argv:
        L = load("data", "nba_lines.json").get("lines") or {}
        pn = [n for n in N if any((m.get("pb")) for m in n["m"].values())]
        print("hit record by price band, the calls under the lines in use: %d nights with a kept price, %s to %s" % (
            len(pn), pn[0]["night"] if pn else "-", pn[-1]["night"] if pn else "-"))
        for k in SEVEN:
            ln = L.get(k) or {"take": TAKE0, "lean": LEAN0}
            t = ptally(pbands(N, k), ln["take"], ln["lean"])
            print("  %s (TAKE %s+, LEAN %s+)" % (k, ln["take"], ln["lean"]))
            for w in ("take", "lean", "pass"):
                for p in PB:
                    if p in t.get(w, {}):
                        a, b, u = t[w][p]
                        print("    %-4s %-13s %5d-%-5d %3.0f of 100   (units %+.1f)" % (w.upper(), PB_NAME[p], a, b, 100.0 * a / (a + b), u))
        return
    lines, chk = {}, {}
    for k in SEVEN:
        take, lean = pick(bands(N, k))
        if (take, lean) == (TAKE0, LEAN0):
            lines[k] = {"take": TAKE0, "lean": LEAN0}
            continue
        ok, c = check(N, k, take, lean)
        c.update(asked={"take": take, "lean": lean}, kept=ok)
        chk[k] = c
        lines[k] = {"take": take, "lean": lean} if ok else {"take": TAKE0, "lean": LEAN0}
    nl = sum(1 for n in N if n.get("live"))
    said = {k: {str(b): v for b, v in sorted(bands(N, k).items())} for k in SEVEN}
    priced = {k: ptally(pbands(N, k), lines[k]["take"], lines[k]["lean"]) for k in SEVEN}
    priced = {k: v for k, v in priced.items() if v}
    out = {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "nights": {"live": nl, "replayed": len(N) - nl, "first": N[0]["night"] if N else None, "last": N[-1]["night"] if N else None},
           "lines": lines, "check": chk, "bands": said, "priced": priced}
    old = load("data", "nba_lines.json")
    same = old.get("lines") == lines and old.get("check") == chk and old.get("nights") == out["nights"] and old.get("bands") == said and (old.get("priced") or {}) == priced
    if not DRY and not same:
        json.dump(out, open(OUT, "w"), indent=1, sort_keys=True)
    moved = {k: v for k, v in lines.items() if (v["take"], v["lean"]) != (TAKE0, LEAN0)}
    print("nba_learn: %d ticket nights kept (%d written now); learning from %d nights (%d live, %d replayed); lines moved: %s; asked but not kept: %s" % (
        len(R), wrote, len(N), nl, len(N) - nl, ", ".join("%s %s/%s" % (k, v["take"], v["lean"]) for k, v in moved.items()) or "none",
        ", ".join("%s %s/%s" % (k, c["asked"]["take"], c["asked"]["lean"]) for k, c in chk.items() if not c["kept"]) or "none"))


if __name__ == "__main__":
    main()
