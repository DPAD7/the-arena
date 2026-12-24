"""Every NBA man DraftKings prices, the card's and the rest.

   The card draws the starting five before the tip (site/nba_cards.json,
   "players"). DraftKings prices more men than that, and every one of them
   has his prices kept and gets a call (Dec 24, 2026). build/nba_cards.py
   keeps the men it does not draw in data/nba_bench.json, a file the page
   never reads, so the card is what it was:

     {"games": {gid: {"away": [man, ...], "home": [...]}}}
     man   id, name, last, pos, inj and "dk", his prices as the card holds a
           man's; "off": 1 while ESPN has him out or doubtful (prices kept,
           no call); an id behind a "?" is a written name no source could
           tie (prices kept under the name, no call)

   priced()  every man with a price, for what is kept (build/nba_prices.py,
             build/books.py)
   called()  the men a call is made on: the same, less the men who are off
   Both give the card's own men first, as the card orders them, then the
   rest. A man who joins the card after the tip with no price on him (the
   bench checks in) is read here with the prices he was kept with.
"""
import json
import os

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(D, "data", "nba_bench.json")
_B = None


def bench(fresh=False):
    global _B
    if _B is None or fresh:
        try:
            _B = json.load(open(BENCH)).get("games") or {}
        except (OSError, ValueError):
            _B = {}
    return _B


def priced(gid, G, side, calls=False):
    """the card's men on this side, then every other man DraftKings prices on it"""
    more = [p for p in (bench().get(str(gid)) or {}).get(side) or [] if not (calls and (p.get("off") or str(p["id"]).startswith("?")))]
    kept = {str(p["id"]): p for p in more}
    out, seen = [], set()
    for p in (G.get("players") or {}).get(side) or []:
        b = kept.get(str(p["id"]))
        out.append(b if b is not None and not p.get("dk") else p)
        seen.add(str(p["id"]))
    return out + [p for p in more if str(p["id"]) not in seen]


def called(gid, G, side):
    return priced(gid, G, side, calls=True)


def with_bench(cards):
    """the cards' games, each side's "players" holding every priced man: for the readers that keep prices"""
    out = {}
    for gid, G in cards.items():
        g = dict(G)
        g["players"] = {s: priced(gid, G, s) for s in ("away", "home")}
        out[gid] = g
    return out
