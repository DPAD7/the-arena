"""The pregame shape of each NBA man's counts, for the tracker's live percent.

   site/ticket.json holds the board's chance for every rung DraftKings posts
   (3PM 2+, PTS 20+, ...). The tracker's sheet rolls a leg's chance forward
   as the game runs, and for that it needs one small thing per man and stat:
   the rate those rungs describe. Threes, rebounds and assists are counts
   and fit one Poisson rate; points and the sums come in ones, twos and
   threes and are wider than that, so they fit a mean and a spread (a normal
   through the rungs). Written for the games not yet settled only, as
   site/livepct.json: {game: {man: {tpm: rate, ast: rate, reb: rate,
   pts: [mean, spread], pr: [..], pa: [..], pra: [..], dd: chance}}} -- a few kilobytes,
   so the phone never reads the eight-megabyte ticket for it
   (Jose, Dec 23, 2026: "build it with the percents").

       python3 build/live_pct.py          from site/ticket.json
"""
import json
import math
import os
from statistics import NormalDist

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(D, "site", "livepct.json")
ND = NormalDist()
# the ticket's market word -> the cards' key, and how it is fitted
STATS = {"3PM": ("tpm", "P"), "AST": ("ast", "P"), "REB": ("reb", "P"), "PTS": ("pts", "N"),
         "PTS+REB": ("pr", "N"), "PTS+AST": ("pa", "N"), "PRA": ("pra", "N")}


def pois_ge(lam, k):
    if k <= 0:
        return 1.0
    t, s = math.exp(-lam), 0.0
    for i in range(k):
        s += t
        t *= lam / (i + 1)
    return max(0.0, 1 - s)


def fit_pois(rungs):
    """The one rate whose chances sit nearest the rungs'."""
    return min((sum((pois_ge(l / 20, n) - p) ** 2 for n, p in rungs.items()), l / 20) for l in range(1, 1400))[1]


def fit_norm(rungs):
    """A mean and a spread through the rungs (a straight line through their
       probits); None where the rungs do not fall as the number rises."""
    pts = [(n, ND.inv_cdf(min(.985, max(.015, 1 - p)))) for n, p in rungs.items()]
    if len(pts) < 2:
        return None
    mx, mz = sum(n for n, z in pts) / len(pts), sum(z for n, z in pts) / len(pts)
    sxx, sxz = sum((n - mx) ** 2 for n, z in pts), sum((n - mx) * (z - mz) for n, z in pts)
    if not sxx or sxz <= 0:
        return None
    sig = sxx / sxz
    return mx - 0.5 - mz * sig, sig


def shapes(ticket):
    out = {}
    for gid, e in (ticket or {}).items():
        if not isinstance(e, dict) or e.get("sp") != "nba" or e.get("done"):
            continue
        rungs = {}
        for r in e.get("rows") or []:
            # the pregame chance of a double-double, as the ticket has it
            if r[0] == "DD" and len(r) >= 9 and r[6] is not None and r[8] and "|" not in str(r[8]):
                out.setdefault(gid, {}).setdefault(str(r[8]), {})["dd"] = round(float(r[6]) / 100, 3)
                continue
            m = str(r[0]).rsplit(" ", 1)
            if len(m) != 2 or m[0] not in STATS or len(r) < 9 or r[6] is None or not r[8] or "|" in str(r[8]):
                continue
            try:
                n = int(m[1].rstrip("+"))
            except ValueError:
                continue
            rungs.setdefault((str(r[8]), m[0]), {})[n] = float(r[6]) / 100
        for (pid, st), rg in rungs.items():
            key, kind = STATS[st]
            if kind == "P":
                val = round(fit_pois(rg), 2)
            else:
                f = fit_norm(rg)
                if not f:
                    continue
                val = [round(f[0], 2), round(f[1], 2)]
            out.setdefault(gid, {}).setdefault(pid, {})[key] = val
    return out


def write(ticket):
    out = shapes(ticket)
    json.dump(out, open(OUT, "w"), separators=(",", ":"), sort_keys=True)
    return out


if __name__ == "__main__":
    o = write(json.load(open(os.path.join(D, "site", "ticket.json"))))
    print("livepct: %d games, %d men" % (len(o), sum(len(v) for v in o.values())))
