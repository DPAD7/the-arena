"""What Oddschecker answers from wherever this runs (GitHub's runners are
   turned away for part of the sweep, Dec 18, 2026). Status and size per ask,
   one at a time and then six at once.  python3 build/oc_probe.py"""
import html, json, re, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from curl_cffi import requests as R
OC = "https://www.oddschecker.com"
geo = {"ocGeo": urllib.parse.quote(json.dumps({"locationForIp": {"countryCode": "US", "subdivisionCode": "MD"}}))}
S = R.Session(impersonate="chrome")

def ask(p, s=None):
    t0 = time.time()
    try:
        r = (s or R).get(OC + p, impersonate="chrome", cookies=geo, timeout=40)
        t = html.unescape(r.text)
        print("%s %d %dB %d mkts %.1fs %s" % (p, r.status_code, len(t), t.count("ocMarketId"), time.time() - t0,
              "BLOCK" if "Attention Required" in t or "Just a moment" in t else ""), flush=True)
        return t
    except Exception as e:
        print(p, "ERR", e, flush=True)
        return ""

lg = ask("/us/basketball/nba")
games = sorted(set(re.findall(r'"urlPath":"(/us/basketball/nba/[^"]+)"', lg)))
print("games on league page:", len(games))
for p in ("/us/football/nfl", "/us/football/college-football", "/us/boxing-mma/ufc-mma"):
    ask(p)
print("--- one at a time, one session")
for p in games[:6]:
    ask(p, S)
print("--- six at once, no session")
with ThreadPoolExecutor(6) as ex:
    list(ex.map(ask, games[6:18]))
