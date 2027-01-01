"""Every NBA player price, kept before tip, for the backtests.

   The ticket could not model an NBA prop because no player price was ever
   kept for a game that has been played (Jose, Dec 16, 2026). This keeps
   them: one file a game, data/nba_prices/<ESPN game id>.json, with every
   price the four books post on it --

     dk   DraftKings, as the NBA cards hold it (site/nba_cards.json) and, for
          the priced men the card does not draw, data/nba_bench.json: each
          man's ladders (pts reb ast tpm pra pr pa ra, "25" is 25+), the
          double- and triple-double, the head-to-heads and the two men's
          combined points
     czr  Caesars, every player market it posts (books.py reads it): the same
          ladders plus steals, blocks and blocks + steals, the over/unders
          ("Total Points 27.5": {"Over", "Under"}), the first quarter, and
          the game-wide ones (Top Scorer In Game, Most Rebounds ...)
     fan  Fanatics, through Oddschecker's grids: the milestones (points,
          assists, threes, steals, blocks), the double- and triple-double and
          the over/unders
     scr  theScore Bet, off its own page (books.py): the ladders and the
          double-double it posts, in a file from Dec 31, 2026 on
     ml   each book's moneyline, away and home

   A man is keyed by his ESPN id where he is tied (within his own club, by
   whoname.key() or a spelling recorded in data/nba_people.json); a man the
   cards do not carry keeps his written name behind a "?".

   When: books.py calls keep() at the end of each FULL and PREGAME pass. A
   game's file is written the first time any book prices it ("open"), and
   its "close" is written again on every pass in the last 45 minutes before
   tip -- the pregame wake 30 minutes out is the one that lands -- and never
   after tip. Two writes a game, so the repo does not carry a copy a sweep;
   a man first priced after the open was written is added to it then, with
   the time ("late": {book: {man: when}}), and that is the only other write.
"""
import datetime as dt
import json
import os
import re

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(D, "data", "nba_prices")
CLOSE = dt.timedelta(minutes=45)
# Oddschecker's market names to the cards' keys
OC_KIND = {"Player Points Milestones": "pts", "Player Rebounds Milestones": "reb",
           "Player Assists Milestones": "ast", "Player Threes Milestones": "tpm",
           "Player Steals Milestones": "stl", "Player Blocks Milestones": "blk",
           "Player Double Double": "dd", "Player Triple Double": "td"}


def T(x):
    return dt.datetime.fromisoformat(str(x).replace("Z", "+00:00"))


def put(book, who, kind, rung, odds):
    if not odds:
        return
    book.setdefault(who, {}).setdefault(kind, {})[rung or "y"] = odds


def snap(gid, g, czr_rows, oc_rows, game, at, scr_rows=None):
    """One game's prices at all four books, now."""
    dk, czr, fan, scr = {}, {}, {}, {}
    ml = {"dk": {s: (g.get("ml") or {}).get(s, [""])[0] for s in ("away", "home") if (g.get("ml") or {}).get(s)}}
    names = {}
    import nba_men
    for s in ("away", "home"):
        # every man DraftKings prices, the card's five and the rest (build/nba_men.py; Dec 24, 2026)
        for p in nba_men.priced(gid, g, s):
            names[p["id"]] = p["name"]
            for k, v in (p.get("dk") or {}).items():
                if isinstance(v, dict):
                    for r, x in v.items():
                        put(dk, p["id"], k, r, x[0])
                elif v:
                    put(dk, p["id"], k, "", v[0])
    h2h = [[x.get("type"), x.get("pid"), x.get("odds")] for x in g.get("h2h") or []]
    combo = [{"k": c["k"], "a": c["a"], "b": c["b"], "ln": {r: x[0] for r, x in c["ln"].items()}}
             for c in g.get("combo") or []]
    for who, kind, rung, odds in czr_rows or []:
        if kind == "ml":
            ml.setdefault("czr", {})[rung] = odds
        else:
            put(czr, who or "game", kind, rung, odds)
    for who, kind, rung, odds in scr_rows or []:
        if kind == "ml":
            ml.setdefault("scr", {})[rung] = odds
        else:
            put(scr, who, kind, rung, odds)
    for r in oc_rows:
        if not r["fan"]:
            continue
        if r["m"] == "Moneyline":
            continue        # Fanatics' moneyline comes off the DraftKings join below
        k = OC_KIND.get(r["m"])
        n = r["n"]
        if k:
            n = re.sub(r" Yes$", "", n)
            p = game.man(n)
            put(fan, p["id"] if p else "?" + n, k, "" if k in ("dd", "td") else r["ln"], r["fan"])
        else:
            m = re.match(r"^(.*) (Over|Under)$", n)
            who, side = (m.group(1), m.group(2)) if m else (n, "y")
            p = game.man(who)
            put(fan, p["id"] if p else "?" + who, "%s %s" % (r["m"], r["ln"]) if r["ln"] else r["m"], side, r["fan"])
    for r in oc_rows:
        if r["m"] == "Moneyline" and r["fan"] and r["dk"]:
            for s in ("away", "home"):
                if ((g.get("ml") or {}).get(s) or [None, None])[1] == r["dk"]:
                    ml.setdefault("fan", {})[s] = r["fan"]
    return {"at": at, "ml": ml, "dk": dk, "h2h": h2h, "combo": combo, "czr": czr, "fan": fan, "scr": scr, "names": names}


def keep(cards, raw, people, game_cls, now=None):
    """cards: site/nba_cards.json's games; raw: books.NBA_RAW
       ({"czr": {gid: rows}, "scr": {gid: rows}, "oc": rows}); game_cls ties a written man."""
    now = now or dt.datetime.now(dt.timezone.utc)
    at = now.strftime("%Y-%m-%dT%H:%MZ")
    dk2g = {str(g.get("dk")): gid for gid, g in cards.items() if g.get("dk")}
    oc = {}
    for r in raw.get("oc") or []:
        gid = dk2g.get(r.get("dkev"))
        if gid:
            oc.setdefault(gid, []).append(r)
    os.makedirs(DIR, exist_ok=True)
    wrote = []
    for gid, g in cards.items():
        try:
            tip = T(g["when"])
        except (KeyError, ValueError):
            continue
        if now >= tip:
            continue
        s = snap(gid, g, (raw.get("czr") or {}).get(gid), oc.get(gid, []), game_cls(gid, g, people), at,
                 (raw.get("scr") or {}).get(gid))
        if not (s["dk"] or s["czr"] or s["fan"] or s["scr"]):
            continue        # nobody prices it yet: nothing to keep
        f = os.path.join(DIR, "%s.json" % gid)
        try:
            have = json.load(open(f))
        except (OSError, ValueError):
            have = None
        if have and tip - now > CLOSE:
            # the open is kept; the close waits for the last wake. A man a book first prices after the
            # game's open was written (the bench comes hours after the starters) has his first price
            # kept as his open, with the time it was read ("late"); nobody already there is touched
            new = []
            for bk in ("dk", "czr", "fan", "scr"):
                was = have.get("open", {}).setdefault(bk, {})
                for who, v in s[bk].items():
                    if who not in was and who != "game":
                        was[who] = v
                        have["open"].setdefault("late", {}).setdefault(bk, {})[who] = at
                        new.append(who)
            if new:
                for who in new:
                    if who in s["names"]:
                        have["open"].setdefault("names", {})[who] = s["names"][who]
                with open(f, "w") as fh:
                    json.dump(have, fh, separators=(",", ":"), sort_keys=True)
                wrote.append("%s %s@%s open +%d men" % (gid, g["away"]["ab"], g["home"]["ab"], len(set(new))))
            continue
        out = have or {"gid": gid, "when": g["when"], "away": g["away"]["ab"], "home": g["home"]["ab"], "open": s}
        out["when"] = g["when"]
        if tip - now <= CLOSE:
            out["close"] = s
        with open(f, "w") as fh:
            json.dump(out, fh, separators=(",", ":"), sort_keys=True)
        wrote.append("%s %s@%s %s" % (gid, g["away"]["ab"], g["home"]["ab"], "close" if "close" in out and out["close"] is s else "open"))
    print("NBA prices kept: %s" % ("; ".join(wrote) if wrote else "none due"))
