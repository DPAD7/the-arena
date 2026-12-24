"""The ticket: every price on a card with its call, one file for every sport
   (Jose, Dec 16, 2026: "every price, and EVERY one gets a call").

   One entry a game or bout in site/ticket.json, read by the page's ticket
   (gamePage) and by the log (build/log_reads.py), so what he sees is what is
   graded:

     sp     nfl | cfb | nba | ufc
     kick   the start, UTC
     rank   the moneyline read's rank within its own sport (NFL by the week,
            college by the week, NBA by the day, UFC by the card)
     rows   [market, side, who, odds, oid, call, model %, result]
              market  ML | H2H | PTD1 | PTD2 | RTD1 (football)
                      ML | KO | SUB | DEC (UFC)
                      ML, "PTS 25+" (and REB, AST, 3PM, PTS+REB,
                      PTS+AST, REB+AST, PRA), DD, TD, "H2H PTS" (REB,
                      AST, 3PM, BLK), "PTS TOG 44+" (NBA); an NBA prop
                      row carries a ninth item, the man's ESPN id (or
                      "a|b" for a pair), and the page finds it by its oid
              side    away | home (football, NBA); 0 | 1 (UFC, the card's order)
              call    take | lean | pass | none (no model: NO READ on the page)
              result  W | L | P | "" (not over), DNP for a man who did not play
     rsn    NBA (Dec 22, 2026): {price id: a sentence or two}, the reason under a
            TAKE or a LEAN, from the nightly loop (build/nba_loop.py); a PASS has none
     spots  NBA (Dec 17, 2026, build/nba_spots.py): the night's legs at -200
            to +200 the model says hit (its chance 50%+), ranked by that
            chance alone, each [leg, who, odds, oid, model %, model %, pid,
            under 0/1, rank in the night] (under: a night with none at 50%+
            lists its likeliest), with "night" (the ET date) and "spotwhy"
            {oid: {up, down, min}}, the reasons, kept for chat and not drawn

   The calls come only from the board's existing models, never a new rule on
   the page:

     ML    the model's side always: TAKE where the model's own tested TAKE
           fires, LEAN otherwise; the other side PASS. No read at all: none.
             NFL  data/ml_reads.json via suggest.json (TAKE 75%+, blind 76-90%)
             CFB  data/cfb_reads.json via suggest.json (TAKE 75%+)
             UFC  data/ufc_model_reads.json (build/ufc_model.py): our side LEAN,
                  TAKE only at the edge its blind test against the close
                  allowed (data/models/ufc_model.json "calls")
             NBA  data/nba_reads.json: our side LEAN, TAKE where its blind
                  band won 90%+ on 30+ games (data/models/nba_ml.json)
     NBA props  build/nba_props.py's own chance (a leg at -200 to +200
           through its hit map, learned only from what hit; nba_props.py
           cal()), judged the way the NFL moneyline is, on the model's own
           blind hit rate (Jose, Dec 18, 2026): TAKE at 90%+ where the
           market's blind 90-100 band won 90%+ on 30+ props, LEAN at 80%+
           where its 80-90 band won 80%+ on 30+ (a 90%+ read where only the
           80s held is a LEAN; see prop_bands), else PASS. The price gates
           one thing: a prop worse than -300 is PASS (Jose's standing rule,
           Dec 18, 2026; PRICE_FLOOR). A man the model has never seen play: none.
     H2H   NFL: the tested read (lead 4+ with every line) on its man, TAKE at
           the read's take, else LEAN; no read PASS. CFB: TAKE at 83.2%+,
           LEAN 60%+, else PASS, on the model's man; the other man PASS.
     PTD1  NFL: TAKE model 80+ with the book 85%+ (about 90% blind), LEAN 75+
           or 70+ with the book 80%+, else PASS. CFB: TAKE at the model's 90%
           with a line, LEAN 75+, else PASS.
     PTD2  TAKE where the tested 2+ rule fires (NFL rules, CFB 70%+), else PASS.
     KO, SUB, DEC  build/ufc_model.py's read, only where its blind test beat
                  the books' closing method prices; otherwise none (NO READ)
     RTD1  build/rush_td.py's chance he runs one in (data/rush_td_reads.json,
           the card's own passer): TAKE at 90%+, LEAN at 80%+, else PASS; a
           leg priced worse than -300 is PASS (PRICE_FLOOR); no price or no
           read: none. Each passer's reasons ride in rwhy.

   No model-test note (blind hit rates, log loss, calibration) is written to
   the ticket: those stay in data/models (Jose, Dec 18, 2026).

   A game keeps the entry it had at kickoff (prices and calls frozen), and is
   graded once it is final: football and NBA off ESPN's box score (the
   settled file first), UFC off site/final/mma-<event>.json. Entries are kept
   ten days after the start.

       python3 build/ticket.py [--dry]
"""
import datetime as dt
import glob
import json
import os
import re
import sys

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(D, "build"))
import pagefile

OUT = os.path.join(D, "site", "ticket.json")
NOW = dt.datetime.now(dt.timezone.utc)
DRY = "--dry" in sys.argv
KEEP_DAYS = 10
AHEAD_DAYS = 9


def T(x):
    return dt.datetime.fromisoformat(str(x).replace("Z", "+00:00"))


def load(*p):
    try:
        return json.load(open(os.path.join(D, *p)))
    except (OSError, ValueError):
        return {}


def implied(o):
    try:
        n = int(str(o).replace("−", "-").replace("+", ""))
    except (TypeError, ValueError):
        return None
    if n == 0:
        return None
    return -n / (-n + 100.0) if n < 0 else 100.0 / (n + 100)


def worth(rows):
    """The worth-the-price read beside each call (Dec 22, 2026), kept and never
       drawn: one entry per row, in the rows' order,

         [implied, gap]           a price with no other side on the board
         [implied, gap, no-vig]   a price whose other side is here too (the
                                  moneyline, a head to head)
         None                     no price or no model number

       implied is the chance the DraftKings price itself asks for; no-vig is
       that with the book's cut taken out, which only two sides can give; gap
       is the model's percent minus the no-vig number where there is one, the
       implied one where there is not. It is frozen at the tip with the call.
       The words do not read it: will it win stays the rule."""
    imp = [implied(r[3]) for r in rows]
    mate = {}
    ml = [i for i, r in enumerate(rows) if r[0] == "ML"]
    if len(ml) == 2:
        mate[ml[0]], mate[ml[1]] = ml[1], ml[0]
    seen = {}
    for i, r in enumerate(rows):
        if r[0].startswith("H2H ") and len(r) > 8 and "|" in str(r[8]):
            a, b = str(r[8]).split("|", 1)
            j = seen.get((r[0], b, a))
            if j is None:
                seen[(r[0], a, b)] = i
            else:
                mate[i], mate[j] = j, i
    out = []
    for i, r in enumerate(rows):
        if imp[i] is None or r[6] is None:
            out.append(None)
            continue
        j = mate.get(i)
        if j is not None and imp[j] is not None:
            nv = 100 * imp[i] / (imp[i] + imp[j])
            out.append([round(100 * imp[i], 1), round(r[6] - nv, 1), round(nv, 1)])
        else:
            out.append([round(100 * imp[i], 1), round(r[6] - 100 * imp[i], 1)])
    return out


def odds(slot):
    if not slot or not slot[0]:
        return None, ""
    return str(slot[0]).replace("−", "-"), (slot[1] if len(slot) > 1 else "") or ""


def rows_of(page, name):
    m = re.search(r"\b%s\s*=\s*(\[\[.*?\]\]);" % name, page, re.S)
    return json.loads(m.group(1)) if m else []


def row(m, s, who, slot, call, p=None):
    o, oid = odds(slot)
    return [m, s, who, o, oid, call, p, ""]


def sided(rows):
    """A market that must have a winner always shows a side (Jose, Dec 22, 2026): the moneyline and every
       head-to-head pair, in every sport. Where the read has worded both sides PASS, its likelier side -- the higher
       number, or the only side it gave a number of 50 or more -- is a LEAN; the other stays a PASS. A TAKE is never
       made or moved here, and a pair the read has no number for, or has dead level, is left as it is."""
    pairs = {}
    for r in rows:
        m = str(r[0])
        if m == "ML":
            pairs.setdefault(("ML",), []).append(r)
        elif m.startswith("H2H"):
            who = frozenset(str(r[8]).split("|")) if len(r) > 8 and "|" in str(r[8]) else None
            pairs.setdefault((m, who), []).append(r)
    for two in pairs.values():
        if len(two) != 2 or two[0][5] != "pass" or two[1][5] != "pass":
            continue
        a, b = two
        pa, pb = a[6], b[6]
        if pa is not None and pb is not None:
            best = a if pa > pb else b if pb > pa else None
        else:
            best = a if (pa is not None and pa >= 50) else b if (pb is not None and pb >= 50) else None
        if best is not None:
            best[5] = "lean"
    return rows


# ------------------------------------------------------------- football ---
def rush_call(p, o, c):
    """will he run one in: TAKE at a 90%+ chance, LEAN at 80%+, otherwise PASS.
    The word answers whether it hits, not whether the price is soft
    (Jose, Dec 17, 2026: "Why would I put take on it?" on a 22.8% leg).
    A leg priced worse than -300 is PASS (PRICE_FLOOR, Jose's standing rule)."""
    if p is None or implied(o) is None:
        return "none"
    if int(str(o).replace("−", "-").replace("+", "")) < PRICE_FLOOR:
        return "pass"
    pp = p * 100 if p <= 1 else p
    if pp >= 90:
        return "take"
    if pp >= 80:
        return "lean"
    return "pass"


def football(page, P, S):
    out = {}
    C = load("data", "cfb_reads.json").get("reads", {})
    RR = load("data", "rush_td_reads.json").get("games") or {}
    MR = load("data", "models", "rush_td.json")
    for lg, name in (("nfl", "SCHED"), ("cfb", "CFB")):
        mlidx = [9, 10, 11, 12] if lg == "nfl" else [10, 11, 12, 13]
        for g in rows_of(page, name):
            gid, kick = str(g[1]), g[2]
            if not kick or g[3] == "TBD":
                continue
            k = T(kick)
            if not (NOW - dt.timedelta(days=KEEP_DAYS) < k <= NOW + dt.timedelta(days=AHEAD_DAYS)):
                continue
            sg = S.get(gid) or {}
            pml = (P.get("SCHED" if lg == "nfl" else "CFB") or {}).get(gid) or [g[mlidx[0]], g[mlidx[1]], g[mlidx[2]], g[mlidx[3]]]
            pr = (P.get("PROPS") or {}).get(gid) or {}
            qb = {"away": (g[5], str(g[6])), "home": (g[7], str(g[8]))}
            rows = []
            # ML
            mr = sg.get("mlread") or {}
            side = mr.get("side") or (sg.get("lean") or {}).get("ml")
            if lg == "cfb" and not side:
                c = (C.get(gid) or {}).get("ml") or {}
                side = "away" if c.get("pick") == g[3] else "home" if c.get("pick") == g[4] else None
            model = mr.get("model")
            for i, w in enumerate(("away", "home")):
                call = "none" if not side else ("take" if (w == side and mr.get("call") == "take") else "lean" if w == side else "pass")
                p = None if model is None or not side else (model if w == side else 100 - model)
                rows.append(row("ML", w, g[3 + i], [pml[2 * i], pml[2 * i + 1]], call, p))
            # H2H
            hh = pr.get("h2h") or [None, None]
            if lg == "nfl":
                rd = sg.get("h2hread") or {}
                hs = rd.get("side")
                hc = ((sg.get("call") or {}).get("h2h") or {})
                for i, w in enumerate(("away", "home")):
                    call = "none" if not sg else "pass" if w != hs else ("take" if hc.get(w) == "take" else "lean")
                    rows.append(row("H2H", w, qb[w][0], hh[i] if i < len(hh) else None, call, rd.get("lead") if w == hs else None))
            else:
                c = (C.get(gid) or {}).get("h2h") or {}
                pid, p = str(c.get("pick_id") or ""), c.get("p")
                for i, w in enumerate(("away", "home")):
                    mine = pid and pid == qb[w][1]
                    call = "none" if not c else "pass" if not mine or p is None else ("take" if c.get("call") == "take" else "lean" if p >= 0.60 else "pass")
                    rows.append(row("H2H", w, qb[w][0], hh[i] if i < len(hh) else None, call, round(100 * p, 1) if mine and p is not None else None))
            # TDs
            td = sg.get("tdread") or {}
            rr = (RR.get(gid) or {}).get("men") or {}
            rc = (((MR.get("leagues") or {}).get(lg) or {}).get("calls") or {})
            rwhy = {}
            for i, w in enumerate(("away", "home")):
                rd = td.get(w) or {}
                lad = ((pr.get("ptd") or [[], []])[i] or []) if len(pr.get("ptd") or []) > i else []
                run = ((pr.get("atd") or [[], []])[i] or []) if len(pr.get("atd") or []) > i else []
                s1 = lad[0] if len(lad) > 0 else None
                s2 = lad[1] if len(lad) > 1 else None
                b1 = implied((s1 or [None])[0])
                p1 = rd.get("p1")
                if not sg:
                    c1 = "none"
                elif p1 is None:
                    c1 = "pass"
                elif lg == "nfl":
                    c1 = "take" if (p1 >= 0.80 and (b1 or 0) >= 0.85) else "lean" if (p1 >= 0.75 or (p1 >= 0.70 and (b1 or 0) >= 0.80)) else "pass"
                else:
                    c1 = "take" if rd.get("take1") else "lean" if p1 >= 0.75 else "pass"
                c2 = "take" if (rd.get("two") or {}).get("take") else "pass" if sg else "none"
                rows.append(row("PTD1", w, qb[w][0], s1, c1, round(100 * p1, 1) if p1 is not None else None))
                rows.append(row("PTD2", w, qb[w][0], s2, c2, None))
                rm = rr.get(qb[w][1]) or {}
                pr_ = rm.get("p")
                ro = (run[0] if run else None)
                rows.append(row("RTD1", w, qb[w][0], ro, rush_call(pr_, (ro or [None])[0], rc) if rc else "none",
                                None if pr_ is None else round(100 * pr_, 1)))
                if rm.get("why"):
                    rwhy[w] = rm["why"]
            sided(rows)
            out[gid] = {"sp": lg, "kick": kick, "away": g[3], "home": g[4], "qid": {w: qb[w][1] for w in qb},
                        "mlp": (model if side else None), "rows": rows, "rwhy": rwhy}
    return out


# ------------------------------------------------------------------ NBA ---
def nba_ml_bands():
    """the moneyline read's blind bands (data/models/nba_ml.json): a band
       that won 90%+ may TAKE, 80%+ LEAN, on 30+ games; the close gates nothing"""
    b = ((load("data", "models", "nba_ml.json").get("test") or {}).get("bands") or {})
    out = {}
    for k, v in b.items():
        lo, hi = (int(x) for x in k.split("-"))
        word = "take" if v.get("n", 0) >= 30 and v["pct"] >= 90 else "lean" if v.get("n", 0) >= 30 and v["pct"] >= 80 else "pass"
        out[(lo, hi)] = (word, v)
    return out


def nba_ml_call(p):
    for (lo, hi), (w, _) in nba_ml_bands().items():
        if lo <= p < hi + (1 if hi == 100 else 0):
            return w
    return "pass"


# the prop read (build/nba_props.py)
NBK = {"pts": "PTS", "reb": "REB", "ast": "AST", "tpm": "3PM", "pr": "PTS+REB", "pa": "PTS+AST", "ra": "REB+AST", "pra": "PRA"}
H2HN = {"pts": "PTS", "reb": "REB", "ast": "AST", "tpm": "3PM", "blk": "BLK", "pra": "PRA"}


# the prop words, by the model's own chance the way football's are (Jose,
# Dec 16, 2026, 7:03 PM; Dec 17, 7:11 AM: "I'm not trying to beat
# DraftKings"; Dec 18: judged on the model's own hit rate): a call answers
# one question, will it hit. TAKE at 90%+, LEAN at 80-90%, each only in a
# market whose band held blind (data/models/nba_props.json "calibration":
# the 90-100 band won 90%+, the 80-90 band 80%+, on 30+ props). A 90%+ read
# where only the 80s held is a LEAN. No edge or close enters a call; the
# price only sets the floor: a prop priced worse than -300 is never TAKE or
# LEAN, it is PASS (Jose's standing rule, Dec 18, 2026; rush_call too).
WORD_TAKE, WORD_LEAN = 0.90, 0.80
BAND_MIN_N = 30
PRICE_FLOOR = -300


def word_of(p, b):
    """TAKE at 90%+ where the market's 90+ band held, LEAN at 80%+ where its 80s held"""
    if p >= WORD_TAKE and b.get("take"):
        return "take"
    if p >= WORD_LEAN and b.get("lean"):
        return "lean"
    return "pass"


def prop_bands():
    """per market: the blind hit rate and sample of its 90+ and 80-90 bands,
       and whether each word is allowed there"""
    out = {}
    for mk, v in (load("data", "models", "nba_props.json").get("test") or {}).items():
        c = {b["bin"]: b for b in v.get("calibration") or []}
        t, l = c.get("90-100") or {}, c.get("80-90") or {}
        out[mk] = {"take": (t.get("n") or 0) >= BAND_MIN_N and (t.get("actual") or 0) >= 90,
                   "lean": (l.get("n") or 0) >= BAND_MIN_N and (l.get("actual") or 0) >= 80,
                   "t": [t.get("n") or 0, t.get("actual") or 0], "l": [l.get("n") or 0, l.get("actual") or 0], "main": bool(v.get("main"))}
    return out


PB = None


def prop_call(p, o, mk, k=None):
    """a main market's rung (20+ PTS, 1+ and 2+ 3PM, 10+ REB, 10+ AST, DD)
       goes by its own blind bands; every other price by its market's"""
    global PB
    if PB is None:
        PB = prop_bands()
    if p is None or implied(o) is None:
        return "none"
    if int(str(o).replace("−", "-").replace("+", "")) < PRICE_FLOOR:
        return "pass"
    b = PB.get("%s%s" % (mk, k)) if k is not None and ("%s%s" % (mk, k)) in PB else (PB.get(mk) or {})
    return word_of(p, b)


CALLED = ("pts", "reb", "ast", "tpm", "pr", "pa", "pra")
CALLS = {}


LINES = None


def word_q(q, k=None):
    """the boosted model's own cut: 65%+ TAKE, 45%+ LEAN (shfacts round 10),
       or the market's own two lines where the board's graded calls have
       moved them and the move held on nights it did not learn from
       (build/nba_learn.py, data/nba_lines.json; a market with no TAKE
       line stops at LEAN)"""
    global LINES
    if LINES is None:
        LINES = load("data", "nba_lines.json").get("lines") or {}
    ln = LINES.get(k) or {}
    take, lean = ln.get("take", 65), ln.get("lean", 45)
    return "take" if take is not None and q >= take else "lean" if q >= lean else "pass"


LOOP = None


def loop_words(gid):
    """the nightly loop's words for a game still to tip (build/nba_loop.py, data/nba_loop/words.json):
       {price id: [take | lean, the price group, the reason]}, every other scored price a PASS. None where the
       loop has not worded the game, and the older lines decide."""
    global LOOP
    if LOOP is None:
        LOOP = load("data", "nba_loop", "words.json").get("games") or {}
    return LOOP.get(str(gid))


def loop_word(lw, slot, old):
    if lw is None:
        return old
    return (lw.get((slot[1] if slot and len(slot) > 1 else "") or "") or ["pass"])[0]


def nba_props(gid, G):
    """every NBA player price on the card, each with its call"""
    import nba_props as NP
    global CALLS
    LW = loop_words(gid)
    CG = (load("data", "nba_calls.json").get("games") or {}).get(gid) or {}
    CALLS = CG.get("props") or {}
    HQ, TQ = CG.get("h2h") or {}, CG.get("tog") or {}      # build/nba_more.py, the markets whose gate passed
    R = load("data", "nba_props", "%s.json" % gid)
    TH = load("data", "nba_threes.json") or {}
    men = R.get("men") or {}
    rows = []
    name = {}
    # every man DraftKings prices, the card's five and the rest (build/nba_men.py, Dec 24, 2026): a man off
    # the card has his rows here like any other, and the page, which finds a row by the id of a price it
    # draws, draws none of them
    import nba_men
    for side in ("away", "home"):
        for pl in nba_men.called(gid, G, side):
            name[str(pl["id"])] = (pl.get("name") or "", side)
    for side in ("away", "home"):
        for pl in nba_men.called(gid, G, side):
            pid, me = str(pl["id"]), men.get(str(pl["id"]))
            dk = pl.get("dk") or {}
            for k in ("pts", "reb", "ast", "tpm", "pr", "pa", "ra", "pra"):
                for v, slot in sorted((dk.get(k) or {}).items(), key=lambda x: int(x[0])):
                    mn = (me or {}).get("main") or {}
                    p = mn.get("%s%s" % (k, v), NP.p_at(me["sf"][k], int(v))) if me else None
                    p = NP.cal(p, (slot or [None])[0], k)       # the hit map at -200 to +200 (nba_props.py cal())
                    q = ((CALLS.get(pid) or {}).get(k) or {}).get(str(v))       # build/nba_calls.py: every rung, every price
                    # made threes, 2+ and 3+: the model built around them alone (build/nba_threes.py) adds its
                    # word while its blind walk says so ("on"). The board's own word stands; where this model's
                    # is the stronger one (TAKE at its take line, LEAN at its lean line) the rung takes that
                    # word and its number. It never turns a board TAKE or LEAN into a PASS (Dec 24, 2026: the
                    # loop's LEANs it read under its lean line still won, 15 of 20 rebuilt over the season)
                    t3 = ((TH.get("games") or {}).get(str(gid)) or {}).get(pid) if k == "tpm" and str(v) in ("2", "3") and TH.get("on") else None
                    tq = (t3 or {}).get(str(v))
                    if q is not None or tq is not None:
                        w = loop_word(LW, slot, word_q(q, k)) if q is not None else "pass"
                        if tq is not None:
                            tw = "take" if tq >= TH.get("take", 75) else "lean" if tq >= TH.get("lean", 60) else "pass"
                            rank = {"pass": 0, "lean": 1, "take": 2}
                            if rank[tw] > rank.get(w, 0) or q is None:
                                w, q = tw, tq
                        rows.append(row("%s %s+" % (NBK[k], v), side, pl.get("name"), slot, w, q) + [pid])
                        continue
                    rows.append(row("%s %s+" % (NBK[k], v), side, pl.get("name"), slot, "pass" if k in CALLED else prop_call(p, (slot or [None])[0], k, int(v)),
                                    None if p is None else round(100 * p, 1)) + [pid])
            for k in ("dd", "td"):
                slot = dk.get(k)
                if slot and slot[0]:
                    p = NP.cal(me.get(k) if me else None, slot[0], k)
                    rows.append(row(k.upper(), side, pl.get("name"), slot, prop_call(p, slot[0], k), None if p is None else round(100 * p, 1)) + [pid])
    # head to head: each pair DraftKings posts, the model's chance of each man
    pairs = {}
    for h in G.get("h2h") or []:
        pairs.setdefault(h["m"], []).append(h)
    for mid, two in pairs.items():
        k = NP.h2h_kind(two[0].get("type")) if len(two) == 2 else None
        if not k:
            continue
        for i, h in enumerate(two):
            o = two[1 - i]
            nm, sd = name.get(str(h["pid"]), ("", None))
            on = name.get(str(o["pid"]), ("", None))[0]
            q, qo = HQ.get(h["sel"]), HQ.get(o["sel"])
            if q is not None and qo is not None:
                # the boosted pair model: the likelier man TAKE at 65%+, LEAN under it, the other man PASS
                rows.append(row("H2H " + H2HN.get(k, k.upper()), sd or "", "%s (v %s)" % (nm or h["pid"], (on.split() or ["?"])[-1]), [h.get("odds"), h["sel"]],
                                loop_word(LW, [h.get("odds"), h["sel"]], "pass" if q <= qo else "take" if q >= 65 else "lean"), q) + ["%s|%s" % (h["pid"], o["pid"])])
                continue
            p = (R.get("h2h") or {}).get(h["sel"])
            rows.append(row("H2H " + H2HN.get(k, k.upper()), sd or "", "%s (v %s)" % (nm or h["pid"], (on.split() or ["?"])[-1]), [h.get("odds"), h["sel"]],
                            prop_call(p, h.get("odds"), "h2h_" + k), None if p is None else round(100 * p, 1)) + ["%s|%s" % (h["pid"], o["pid"])])
    # the two men's points together
    for c in G.get("combo") or []:
        if c.get("k") != "pts":
            continue
        a, b = str(c["a"]), str(c["b"])
        both = (R.get("both") or {}).get("%s|%s" % (a, b)) or {}
        who = "%s + %s" % (name.get(a, (a,))[0], name.get(b, (b,))[0])
        for v, slot in sorted((c.get("ln") or {}).items(), key=lambda x: int(x[0])):
            q = (TQ.get("%s|%s" % (a, b)) or {}).get(str(v))
            if q is not None:
                rows.append(row("PTS TOG %s+" % v, "", who, slot, loop_word(LW, slot, word_q(q, "tog")), q) + ["%s|%s" % (a, b)])
                continue
            p = both.get(v)
            rows.append(row("PTS TOG %s+" % v, "", who, slot, prop_call(p, (slot or [None])[0], "together"), None if p is None else round(100 * p, 1)) + ["%s|%s" % (a, b)])
    return rows


def nba(P):
    out = {}
    R = load("data", "nba_reads.json")
    C = (load("site", "nba_cards.json").get("games") or {})
    N = load("site", "nba.json")
    for day in sorted((N.get("days") or {})):
        for r in N["days"][day]:
            gid, kick = str(r[0]), r[1]
            k = T(kick)
            if not (NOW - dt.timedelta(days=KEEP_DAYS) < k <= NOW + dt.timedelta(days=AHEAD_DAYS)):
                continue
            a, h = r[5], r[6]
            rd = R.get(gid) or {}
            side = rd.get("side")
            rows = []
            cg = (load("data", "nba_calls.json").get("games") or {}).get(gid) or {}
            mq = cg.get("ml") or {}
            # the stats-only club-wins read (build/nba_ml_read.py, data/nba_ml_reads.json; Dec 22, 2026), the way the
            # NFL's ML reads data/ml_reads.json: its club is a TAKE where its number sits in the band that held 78+ in
            # every blind season, else a LEAN (a game always has a winner, so its side is always worded); the other
            # club a PASS. The price does not move the word. A game it has not worded falls to the older lines below
            nm = (load("data", "nba_ml_reads.json").get("games") or {}).get(gid)
            if nm and nm.get("side") in ("away", "home"):
                for w, t in (("away", a), ("home", h)):
                    mine = w == nm["side"]
                    rows.append(row("ML", w, t[0], [t[4], t[5]], nm.get("call", "lean") if mine else "pass", nm["p"] if mine else round(100 - nm["p"], 1)))
                side, mq = nm["side"], {nm["side"]: nm["p"], ("home" if nm["side"] == "away" else "away"): round(100 - nm["p"], 1)}
            elif len(mq) == 2:
                # the blended team model (build/nba_calls.py), the NFL's rule: its side is TAKE at 80%+ with the
                # book's own price implying 85%+, else LEAN; the other side PASS. The two numbers add to 100
                # (nba_calls.ml_pair), so the side is never one shown under 50; the 80% test reads the
                # calibrated number ("mlc") where the file has it, as it always did
                ms = "home" if mq["home"] > mq["away"] else "away"
                tq = (cg.get("mlc") or mq).get(ms, mq[ms])
                for i, (w, t) in enumerate((("away", a), ("home", h))):
                    b = implied(t[4])
                    call = "pass" if w != ms else "take" if (tq >= 80 and (b or 0) >= 0.85) else "lean"
                    # the nightly loop words the model's side like every other price (Dec 22, 2026): TAKE where its
                    # number is among the surest 1 in 100 of all calls, LEAN among the surest 1 in 10 at its price
                    if w == ms and b is not None:
                        call = loop_word(loop_words(gid), [t[4], t[5]], call)
                    rows.append(row("ML", w, t[0], [t[4], t[5]], call, mq[w] if w == ms else round(100 - mq[ms], 1)))
                side = ms
            for i, (w, t) in enumerate((("away", a), ("home", h))):
                if len(mq) == 2:
                    break
                # the model's side always gets at least LEAN, TAKE where its
                # blind band won 90%+; the other side PASS (Jose, Dec 17, 2026)
                call = "none" if not side else (("take" if nba_ml_call(rd["p"]) == "take" else "lean") if w == side else "pass")
                p = None if not side else (rd["p"] if w == side else round(100 - rd["p"], 1))
                rows.append(row("ML", w, t[0], [t[4], t[5]], call, p))
            if gid in C:
                rows += nba_props(gid, C[gid])
            # the reason under a TAKE or a LEAN, by the price's id: a sentence or two from the loop
            lw = loop_words(gid) or {}
            rsn = {r[4]: lw[r[4]][2] for r in rows if r[4] in lw and r[5] in ("take", "lean") and lw[r[4]][2]}
            sided(rows)
            out[gid] = {"sp": "nba", "kick": kick, "away": a[0], "home": h[0], "mlp": (max(mq.values()) if len(mq) == 2 else rd.get("p")), "rows": rows,
                        "why": (nm.get("why") if nm and nm.get("side") in ("away", "home") else rd.get("why")) or [], "rsn": rsn,
                        "_cand": spot_cands(gid, rows)}
    return out


# ---------------------------------------------------------- NBA spots ---
# build/nba_spots.py: every over at -200 to +200 the model says hits (its
# chance 50%+), the night's list ranked by that chance alone; a night with
# none lists its likeliest leg, marked under. Each spot: [leg, who, odds,
# oid, model %, model %, pid, under, rank], its reasons in "spotwhy" (kept
# for chat, not drawn) with his minutes note ("min": the projection, the
# lineup match and who is out tonight)
RNBK = {v: k for k, v in NBK.items()}


def spot_cands(gid, rows):
    import nba_spots
    R = load("data", "nba_props", "%s.json" % gid)
    men = R.get("men") or {}
    out = []
    for r in rows:
        if len(r) < 9 or r[6] is None or not nba_spots.playable(r[3]):
            continue
        m = r[0]
        if m == "DD":
            k = "dd"
        else:
            parts = m.rsplit(" ", 1)
            if len(parts) != 2 or parts[0] not in RNBK or not parts[1].endswith("+"):
                continue
            k = "%s|%s" % (RNBK[parts[0]], parts[1][:-1])
        up, down = ((men.get(str(r[8])) or {}).get("why") or {}).get(k) or [[], []]
        out.append({"leg": m, "who": r[2], "o": r[3], "oid": r[4], "p": r[6], "pid": str(r[8]),
                    "up": [t for _, t in up], "down": [t for _, t in down],
                    "min": (men.get(str(r[8])) or {}).get("mnote") or ""})
    return out


def spots(out):
    """each night's spots across its NBA games still to tip"""
    import nba_spots
    nights = {}
    for gid, e in out.items():
        if e.get("sp") != "nba" or "_cand" not in e:
            continue
        night = (T(e["kick"]) - dt.timedelta(hours=10)).strftime("%Y-%m-%d")
        for c in e.pop("_cand"):
            nights.setdefault(night, []).append((gid, c))
        e["spots"], e["spotwhy"], e["night"] = [], {}, night
    for night, C in nights.items():
        C.sort(key=lambda x: -x[1]["p"])
        keep = [x for x in C if x[1]["p"] >= 100 * nba_spots.P_MIN] or C[:1]
        for n, (gid, c) in enumerate(keep, 1):
            e = out[gid]
            under = 0 if c["p"] >= 100 * nba_spots.P_MIN else 1
            e["spots"].append([c["leg"], c["who"], c["o"], c["oid"], c["p"], c["p"], c["pid"], under, n])
            e["spotwhy"][c["oid"]] = {"up": c["up"], "down": c["down"], "min": c.get("min") or ""}


# ------------------------------------------------------------------ UFC ---
# the UFC read (build/ufc_model.py, Dec 16, 2026): the stats read leaned on
# the closing moneyline, tested blind against the close since 2024; what each
# market may say is in data/models/ufc_model.json "calls", from that test
UMK = {"KO": "ko", "SUB": "sub", "DEC": "dec"}


def ufc(page, P):
    out = {}
    B = load("site", "boxpicks.json")
    picks = B.get("picks") or {}
    UM = load("data", "models", "ufc_model.json")
    UR = (load("data", "ufc_model_reads.json").get("bouts") or {})
    C = UM.get("calls") or {}
    fights = {str(f[1]): f for f in rows_of(page, "FIGHTS")}
    FP = P.get("FPROPS") or {}
    for bid in set(picks) | set(UR):
        p = picks.get(bid) or {}
        f = fights.get(str(bid))
        r = UR.get(str(bid))
        sides = (r or {}).get("sides") or p.get("sides") or []
        if not f or len(sides) != 2:
            continue
        kick = f[2]
        ml = (P.get("FIGHTS") or {}).get(str(bid)) or [f[8], f[9], f[10], f[11]]
        rows = []
        if r:
            pr = r["p"]
            pk = 0 if pr[0] >= pr[1] else 1
            tk = (C.get("ml") or {}).get("take")
            for i in (0, 1):
                b = implied(ml[2 * i])
                take = tk and i == pk and r.get("priced") and b is not None and pr[i] / 100.0 - b >= tk["edge"]
                rows.append(row("ML", i, sides[i], [ml[2 * i], ml[2 * i + 1]], "take" if take else "lean" if i == pk else "pass", pr[i]))
            for mk, key in UMK.items():
                c = C.get(key) or {}
                for i in (0, 1):
                    slot = ((FP.get(str(bid)) or {}).get(key) or [None, None])[i]
                    pm = r[key][i]
                    # tested only pooled with the book's own six method prices:
                    # without DraftKings' whole method sheet there is no read
                    if not c.get("holds") or not r.get("pooled"):
                        call = "none"
                    else:
                        b = implied((slot or [None])[0])
                        gap = None if b is None else pm / 100.0 - b
                        call = ("take" if c.get("take") and gap is not None and gap >= c["take"]["edge"] else
                                "lean" if gap is not None and gap >= c.get("lean_edge", 1) else "pass")
                    rows.append(row(mk, i, sides[i], slot, call, pm if call != "none" else None))
            mlp = max(pr)
        else:
            # no read from the new model (it did not run): the old read's side, never TAKE
            t = p.get("ticket") or {}
            if not t.get("ml"):
                continue
            pk = sides.index(t["ml"]["sel"]) if t["ml"]["sel"] in sides else -1
            pp = t["ml"].get("p")
            for i in (0, 1):
                call = "none" if pk < 0 else ("lean" if i == pk else "pass")
                rows.append(row("ML", i, sides[i], [ml[2 * i], ml[2 * i + 1]], call, (pp if i == pk else 100 - pp) if pp is not None and pk >= 0 else None))
            for mk, key in UMK.items():
                for i in (0, 1):
                    rows.append(row(mk, i, sides[i], ((FP.get(str(bid)) or {}).get(key) or [None, None])[i], "none", None))
            mlp = pp
        sided(rows)
        e = {"sp": "ufc", "kick": kick, "event": str(f[0]), "sides": sides, "mlp": mlp, "rows": rows}
        out[str(bid)] = e
    # the rank inside the ticket: by our side's chance, within the card
    for ev in {e["event"] for e in out.values()}:
        ids = sorted((b for b, e in out.items() if e["event"] == ev and e.get("mlp") is not None), key=lambda b: -out[b]["mlp"])
        for n, b in enumerate(ids, 1):
            out[b]["rank"] = n
    return out


# ------------------------------------------------------------- grading ---
def espn(sport, gid):
    from curl_cffi import requests as rq
    path = {"nfl": "football/nfl", "cfb": "football/college-football", "nba": "basketball/nba"}[sport]
    for f in (os.path.join(D, "site", "final", "%s.json" % gid), os.path.join(D, "site", "final", "nba-%s.json" % gid)):
        try:
            j = json.load(open(f))
            st = ((((j.get("header") or {}).get("competitions") or [{}])[0].get("status") or {}).get("type") or {})
            if st.get("completed") and (sport == "nba" or (j.get("boxscore") or {}).get("players")):
                return j
        except (OSError, ValueError):
            pass
    try:
        return rq.get("https://site.api.espn.com/apis/site/v2/sports/%s/summary?event=%s" % (path, gid), impersonate="chrome", timeout=20).json()
    except Exception:
        return None


def grade_team(e, j):
    comp = ((j.get("header") or {}).get("competitions") or [{}])[0]
    if not (((comp.get("status") or {}).get("type") or {}).get("completed")):
        return False
    sc = {c.get("homeAway"): int(c.get("score") or 0) for c in comp.get("competitors", [])}
    qb = {}
    for t in (j.get("boxscore") or {}).get("players", []):
        for st in t.get("statistics", []):
            lab = st.get("labels") or []
            for a in st.get("athletes", []):
                v = dict(zip(lab, a.get("stats") or []))
                q = qb.setdefault(str(a["athlete"]["id"]), {"yd": 0, "ptd": 0, "rtd": 0})
                if st.get("name") == "passing":
                    q["yd"] = int(v.get("YDS", 0) or 0)
                    q["ptd"] = int(v.get("TD", 0) or 0)
                if st.get("name") == "rushing":
                    q["rtd"] = int(v.get("TD", 0) or 0)
    for r in e["rows"]:
        m, w = r[0], r[1]
        if m == "ML":
            r[7] = "W" if sc.get(w, 0) > sc.get("home" if w == "away" else "away", 0) else "P" if sc.get("away") == sc.get("home") else "L"
            continue
        me = qb.get(e.get("qid", {}).get(w, ""))
        if not me:
            r[7] = "DNP"
            continue
        if m == "H2H":
            o = qb.get(e["qid"]["home" if w == "away" else "away"])
            r[7] = "" if not o else "W" if me["yd"] > o["yd"] else "P" if me["yd"] == o["yd"] else "L"
        elif m in ("PTD1", "PTD2"):
            r[7] = "W" if me["ptd"] >= (1 if m == "PTD1" else 2) else "L"
        elif m == "RTD1":
            r[7] = "W" if me["rtd"] >= 1 else "L"
    return True


def grade_nba(e, j):
    """the moneyline off the score, every prop off the box (data/nba_box/)"""
    if not grade_team(e, j):
        return False
    import nba_box
    B = nba_box.load(nba_box.CUR)
    gid = e.get("_id")
    rec = B.get(gid) or nba_box.read(gid)
    if not rec:
        return False
    got = {}
    for r in rec[5]:
        got[r[0]] = {"pts": r[5], "reb": r[6], "ast": r[7], "tpm": r[8], "blk": r[13] if len(r) > 13 else 0}
    def val(pid, k):
        g = got.get(pid)
        if g is None:
            return None
        if k in ("pr", "pa", "ra", "pra"):
            return sum(g[x] for x in {"pr": ("pts", "reb"), "pa": ("pts", "ast"), "ra": ("reb", "ast"), "pra": ("pts", "reb", "ast")}[k])
        return g[k]
    back = {v: k for k, v in NBK.items()}
    hb = {v: k for k, v in H2HN.items()}
    for r in e["rows"]:
        if r[0] == "ML" or len(r) < 9:
            continue
        m, ref = r[0], str(r[8])
        if m.startswith("H2H "):
            a, b = ref.split("|")
            k = hb.get(m[4:])
            x, y = val(a, k), val(b, k)
            r[7] = "DNP" if x is None or y is None else "W" if x > y else "P" if x == y else "L"
        elif m.startswith("PTS TOG "):
            a, b = ref.split("|")
            x, y = val(a, "pts"), val(b, "pts")
            r[7] = "DNP" if x is None or y is None else "W" if x + y >= int(m[8:-1]) else "L"
        elif m in ("DD", "TD"):
            g = got.get(ref)
            if g is None:
                r[7] = "DNP"
            else:
                n = sum(1 for x in ("pts", "reb", "ast") if g[x] >= 10)
                r[7] = "W" if n >= (2 if m == "DD" else 3) else "L"
        else:
            lab, v = m.rsplit(" ", 1)
            x = val(ref, back.get(lab))
            r[7] = "DNP" if x is None else "W" if x >= int(v.rstrip("+")) else "L"
    return True


def grade_ufc(e, bouts):
    c = bouts.get(e.get("_id"))
    if not c or not (((c.get("status") or {}).get("type") or {}).get("completed")):
        return False
    names = [((x.get("athlete") or {}).get("displayName") or "") for x in c.get("competitors", [])]
    win = [n for n, x in zip(names, c.get("competitors", [])) if x.get("winner")]
    how = ((c.get("how") or {}).get("type") or "").lower()
    meth = "KO" if ("ko" in how or "knockout" in how) else "SUB" if "sub" in how else "DEC" if "decision" in how else ""
    fold = lambda s: re.sub(r"[^a-z]", "", (s or "").lower())
    w = win[0] if win else None
    for r in e["rows"]:
        mine = w is not None and fold(r[2]) == fold(w)
        if r[0] == "ML":
            r[7] = "W" if mine else "L" if w else "P"
        else:
            r[7] = "W" if mine and r[0] == meth else "L"
    return True


def main():
    page = pagefile.read()
    P = load("site", "prices.json")
    S = load("site", "suggest.json")
    old = load("site", "ticket.json")
    fresh = {}
    fresh.update(football(page, P, S))
    fresh.update(nba(P))
    fresh.update(ufc(page, P))
    out = {}
    for gid in set(old) | set(fresh):
        o, f = old.get(gid), fresh.get(gid)
        # frozen at the start; a game first seen after its start has no call
        # made before it, so it gets no ticket entry at all
        e = o if (o and T(o["kick"]) <= NOW) else (f if (f and T(f["kick"]) > NOW) else None)
        if e is o and o is not None:
            o.pop("_cand", None)
        # model-test notes are internal and never ride to the page (Jose,
        # Dec 18, 2026), frozen entries included
        if e:
            for k in ("note", "pnote", "rnote"):
                e.pop(k, None)
        if not e or T(e["kick"]) < NOW - dt.timedelta(days=KEEP_DAYS):
            continue
        # the worth-the-price read rides with the call and freezes with it; a
        # game frozen before Dec 22, 2026 gets it once, from its frozen rows
        if e["sp"] == "nba" and (e is not o or len(e.get("px") or ()) != len(e["rows"])):
            e["px"] = worth(e["rows"])
        out[gid] = e
    spots(out)
    # ranks within each sport: NFL keeps its read's rank; the rest by the model %
    groups = {}
    for gid, e in out.items():
        if e["sp"] == "nfl":
            r = ((S.get(gid) or {}).get("mlread") or {}).get("rank")
            if r and T(e["kick"]) > NOW:
                e["rank"] = r
            continue
        if e["sp"] == "ufc":
            continue
        k = T(e["kick"])
        key = (e["sp"], k.strftime("%G-%V") if e["sp"] == "cfb" else (k - dt.timedelta(hours=10)).strftime("%Y-%m-%d"))
        groups.setdefault(key, []).append(gid)
    for key, ids in groups.items():
        ids = [i for i in ids if out[i].get("mlp") is not None]
        for n, i in enumerate(sorted(ids, key=lambda i: -out[i]["mlp"]), 1):
            if T(out[i]["kick"]) > NOW or "rank" not in out[i]:
                out[i]["rank"] = n
    # grading
    bouts = {}
    if any(e["sp"] == "ufc" for e in out.values()):
        for f in glob.glob(os.path.join(D, "site", "final", "mma-*.json")):
            for ev in load(f).get("events", []):
                for c in ev.get("competitions", []):
                    bouts[str(c.get("id"))] = c
    graded = 0
    for gid, e in out.items():
        if e.get("done") or T(e["kick"]) > NOW - dt.timedelta(hours=2 if e["sp"] != "ufc" else 0):
            continue
        if e["sp"] == "ufc":
            e["_id"] = gid
            ok = grade_ufc(e, bouts)
            e.pop("_id", None)
        else:
            j = espn(e["sp"], gid)
            if e["sp"] == "nba":
                e["_id"] = gid
                ok = bool(j) and grade_nba(e, j)
                e.pop("_id", None)
            else:
                ok = bool(j) and grade_team(e, j)
        if ok:
            e["done"] = 1
            graded += 1
    print("ticket: %d games (%s), %d graded now" % (len(out), ", ".join("%s %d" % (s, sum(1 for e in out.values() if e["sp"] == s)) for s in ("nfl", "cfb", "nba", "ufc")), graded))
    if not DRY:
        json.dump(out, open(OUT, "w"), separators=(",", ":"), sort_keys=True)
        # the tracker's live percent reads each man's pregame shape from a
        # file of its own, a few kilobytes (build/live_pct.py)
        try:
            import live_pct
            live_pct.write(out)
        except Exception as ex:
            print("livepct failed:", ex)


if __name__ == "__main__":
    main()
