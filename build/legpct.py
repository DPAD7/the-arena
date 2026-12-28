"""The slip's percentage math, copied from the page to the alert clock.

   My Bets works out the chance a leg still lands in src/36-app-7.js; the
   clock says the same number in its end-of-quarter alerts. This writes
   clock/legpct.js from the page's own functions, so the two never differ
   (Dec 27, 2026). Run it after changing any of them, then deploy the clock.

       python3 build/legpct.py
"""
import os
import re

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = ("leftOf", "phi", "statP", "leadMult", "propPct", "ddPct", "tdPct", "atLeast", "priceP", "secsOf")
HEAD = '''/* The chance an open leg still lands, the same number My Bets shows, for the
   alerts at the end of a quarter (Dec 27, 2026: "End of quarter like we still
   needs two and percentage"). Written from src/36-app-7.js by build/legpct.py:
   change it there and run that, never here, so the phone's alert and the sheet
   always say one number. LP.d is site/livepct.json */
export const LP = { d: null, at: 0 };
'''


def grab(src, name):
    i = src.index("    function " + name + "(")
    k, d = src.index("{", i), 0
    while True:
        d += {"{": 1, "}": -1}.get(src[k], 0)
        if not d:
            return re.sub(r"^    ", "", src[i:k + 1], flags=re.M)
        k += 1


src = open(os.path.join(D, "src", "36-app-7.js")).read()
lpk = re.search(r"    var LPK = \{.*?\};\n", src, re.S).group(0)
out = HEAD + re.sub(r"^    ", "", lpk, flags=re.M)
out += "\n".join("export " + grab(src, n) for n in NAMES) + "\n"
open(os.path.join(D, "clock", "legpct.js"), "w").write(out)
print("clock/legpct.js", out.count("\n"), "lines")
