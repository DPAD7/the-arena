"""Is there an NBA final newer than the last refit?  (stdlib only: the sweep runs this
   before anything is installed.)  Exit 0 = refit now, 78 = nothing new.

   Newer means the box (data/nba_box/2027.json) holds more games than
   data/nba_fit/status.json recorded, and the last fit is at least five hours old,
   so the finals of one night make one refit, not one per sweep."""
import datetime as dt
import json
import os
import sys

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def jl(*p):
    try:
        return json.load(open(os.path.join(D, *p)))
    except (OSError, ValueError):
        return {}


st = jl("data", "nba_fit", "status.json")
n = len(jl("data", "nba_box", "2027.json"))
age = 99.0
try:
    age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.strptime(st["at"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)).total_seconds() / 3600
except (KeyError, ValueError):
    pass
new = n > (st.get("games") or 0)
print("nba box %d games, last fit %s (%d games, %.1f h ago): %s" % (n, st.get("at"), st.get("games") or 0, age, "refit" if new and age >= 5 else "nothing new"))
sys.exit(0 if new and age >= 5 else 78)
