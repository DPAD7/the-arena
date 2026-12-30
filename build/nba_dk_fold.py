"""The board's own saved NBA ladders, folded into the priced season (Dec 22, 2026).

   data/nba_dk/<season>.csv.gz holds DraftKings' real price of every rung, night by
   night, so the model's hit record can be read by price band (build/nba_refit.py
   replay, build/nba_learn.py --priced). Oct 20 to Dec 21, 2026 came from Action
   Network and BettingPros, which carry no rung of a combo ladder (PTS+REB, PTS+AST,
   PRA) but the main line. The board has kept every ladder it drew since Dec 16,
   2026 (data/nba_prices/<gid>.json, "close": the last read before tip), combos
   included. This adds each finished game's rungs that the file does not hold yet:

     k=r  date, gid, pid, mkt, N, price, src=board

   A rung already in the file is left as it is. Runs in every full sweep, before
   build/nba_learn.py; a night with nothing new writes nothing.

       python3 build/nba_dk_fold.py          fold
       python3 build/nba_dk_fold.py --dry    say what it would add
"""
import csv
import datetime as dt
import glob
import gzip
import io
import json
import os
import sys
from zoneinfo import ZoneInfo

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ET = ZoneInfo("America/New_York")
MK = ("pts", "reb", "ast", "tpm", "pr", "pa", "pra")
HEAD = ["date", "gid", "pid", "mkt", "k", "N", "line", "price", "under", "src"]


def season_file(day):
    y = int(day[:4]) if int(day[5:7]) >= 9 else int(day[:4]) - 1
    return os.path.join(D, "data", "nba_dk", "%d-%02d.csv.gz" % (y, (y + 1) % 100))


def price(o):
    try:
        n = int(str(o).replace("\u2212", "-").replace("+", ""))
    except (TypeError, ValueError):
        return None
    return n or None


def main():
    done = set()
    for y in (2027,):
        try:
            done |= set(json.load(open(os.path.join(D, "data", "nba_box", "%d.json" % y))))
        except (OSError, ValueError):
            pass
    add = {}
    for f in sorted(glob.glob(os.path.join(D, "data", "nba_prices", "*.json"))):
        try:
            j = json.load(open(f))
        except (OSError, ValueError):
            continue
        gid = str(j.get("gid") or "")
        if gid not in done or not j.get("when"):
            continue
        day = dt.datetime.fromisoformat(j["when"].replace("Z", "+00:00")).astimezone(ET).strftime("%Y-%m-%d")
        for pid, mk in (((j.get("close") or {}).get("dk")) or {}).items():
            for m, lad in mk.items():
                if m not in MK or not isinstance(lad, dict):
                    continue
                for n, o in lad.items():
                    p = price(o)
                    if n.isdigit() and p is not None:
                        add.setdefault(season_file(day), {})[(gid, str(pid), m, str(int(n)))] = (day, p)
    wrote = 0
    for f, rows in add.items():
        old = []
        if os.path.exists(f):
            old = list(csv.reader(io.TextIOWrapper(gzip.open(f), newline="")))[1:]
        have = {(r[1], r[2], r[3], r[5]) for r in old if r[4] == "r"}
        new = [[day, g, p, m, "r", n, "", str(o), "", "board"] for (g, p, m, n), (day, o) in rows.items() if (g, p, m, n) not in have]
        wrote += len(new)
        if not new or "--dry" in sys.argv:
            continue
        allr = sorted(old + new, key=lambda r: (r[0], r[1], r[3], r[2], r[4], int(r[5]) if r[5] else -1))
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(HEAD)
        w.writerows(allr)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "wb") as fh:
            with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as z:      # mtime 0: the same rows are the same bytes
                z.write(buf.getvalue().encode())
    print("nba_dk_fold: %d rungs added from the board's own ladders" % wrote)


def twos():
    """site/nba_twos.json: each man's 2+ threes price in every game this season,
       {pid: {gid: price}}, for the last-five chart and the game list on his page. A game the
       season file does not hold yet comes off the board's own last read."""
    got = {}
    for f in sorted(glob.glob(os.path.join(D, "data", "nba_dk", "*.csv.gz")))[-1:]:
        for r in csv.DictReader(io.TextIOWrapper(gzip.open(f), newline="")):
            if r["mkt"] == "tpm" and r["k"] == "r" and r["N"] == "2":
                got.setdefault(r["pid"], {})[r["gid"]] = (r["date"], int(r["price"]))
    for f in sorted(glob.glob(os.path.join(D, "data", "nba_prices", "*.json"))):
        try:
            j = json.load(open(f))
        except (OSError, ValueError):
            continue
        for pid, mk in (((j.get("close") or {}).get("dk")) or {}).items():
            p = price((mk.get("tpm") or {}).get("2")) if isinstance(mk, dict) else None
            if p is not None:
                got.setdefault(str(pid), {}).setdefault(str(j.get("gid")), (str(j.get("when"))[:10], p))
    out = {p: {g: v[1] for g, v in sorted(m.items(), key=lambda x: x[1][0])} for p, m in sorted(got.items())}
    txt = json.dumps(out, separators=(",", ":"))
    dst = os.path.join(D, "site", "nba_twos.json")
    if not os.path.exists(dst) or open(dst).read() != txt:
        open(dst, "w").write(txt)
    print("nba_twos: %d men" % len(out))


if __name__ == "__main__":
    main()
    if "--dry" not in sys.argv:
        twos()
