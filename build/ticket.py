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

   The calls come only from the board's existing models, never a new rule on
   the page:

     ML    the model's side always: TAKE where the model's own tested TAKE
           fires, LEAN otherwise; the other side PASS. No read at all: none.
             NFL  data/ml_reads.json via suggest.json (TAKE 75%+, blind 76-90%)
             CFB  data/cfb_reads.json via suggest.json (TAKE 75%+)
             UFC  data/ufc_model_reads.json (build/ufc_model.py): our side LEAN,
                  TAKE only at the edge its blind test against the close
                  allowed (data/models/ufc_model.json "calls")
             NBA  data/nba_reads.json (no TAKE: the blind test did not beat
                  the closing price, data/models/nba_ml.json)
     NBA props  build/nba_props.py's own chance. TAKE only in a market, side
           and edge band that beat DraftKings' closing price blind this
           season (data/models/nba_props_prices.json "bp"."take", off
           BettingPros' closes, build/nba_props_grade.py); LEAN at 80%+ in a
           market whose blind band held (80-90 won 80%+, or 90+ won 90%+, 30+
           props; see prop_bands), else PASS. A man the model has never seen
           play: none.
     H2H   NFL: the tested read (lead 4+ with every line) on its man, TAKE at
           the read's take, else LEAN; no read PASS. CFB: TAKE at 83.2%+,
           LEAN 60%+, else PASS, on the model's man; the other man PASS.
     PTD1  NFL: TAKE model 80+ with the book 85%+ (about 90% blind), LEAN 75+
           or 70+ with the book 80%+, else PASS. CFB: TAKE at the model's 90%
           with a line, LEAN 75+, else PASS.
     PTD2  TAKE where the tested 2+ rule fires (NFL rules, CFB 70%+), else PASS.
     KO, SUB, DEC  build/ufc_model.py's read, only where its blind test beat
                  the books' closing method prices; otherwise none (NO READ)
     RTD1  build/rush_td.py's chance he runs one in against the price's own %
           (data/rush_td_reads.json, the card's own passer): TAKE at the
           edge its blind test against the books' closing prices allowed
           (data/models/rush_td.json "calls": NFL only, where it beat the
           close and its bets paid in 2021-23 and since 2024), LEAN at the
           edge where TAKE is not allowed (college: no archive of prices to
           beat), else PASS; no price or no read: none. The cap and why are
           said under the touchdowns (rnote), and each passer's reasons ride
           in rwhy.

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


# ------------------------------------------------------------- football ---
def rush_note(lg, MR):
    """the rushing TD read's cap and its test, said under the touchdowns"""
    m = (MR.get("leagues") or {}).get(lg) or {}
    c, t = m.get("calls") or {}, ((m.get("test") or {}).get("test") or {})
    pr = t.get("priced") or {}
    if not pr:
        return ""
    yrs = "2024-26" if lg == "nfl" else "2026"
    s = ("1+ rushing TD: our model against the price. Blind test %s (%s %s starters with a price), log loss, lower is better: ours %.3f, the closing price %.3f, his season rate %.3f. " %
         (yrs, format(pr["n"], ","), "NFL" if lg == "nfl" else "college", pr["model"]["logloss"], pr["close"]["logloss"], pr["naive"]["logloss"]))
    if c.get("take"):
        tk = c["take"]
        s += ("TAKE when we are %d+ points over the price: %d of %d won since 2024, %+.1f units at the close (2021-23: %d of %d, %+.1f)." %
              (round(100 * tk["edge"]), tk["test"]["won"], tk["test"]["n"], tk["test"]["units"], tk["val"]["won"], tk["val"]["n"], tk["val"]["units"]))
    else:
        b = next((x for x in (t.get("bets") or []) if abs(x["edge"] - c.get("lean_edge", 0)) < 1e-9), None)
        s += ("It does not beat the closing price%s, so it never says TAKE; LEAN when we are %d+ points over it%s." %
              (" (college has no price archive; held against the board's own %s prices of 2026)" % format(pr["n"], ",") if lg == "cfb" else "",
               round(100 * c.get("lean_edge", 0.02)),
               (": %d of %d won there, %+.1f units" % (b["won"], b["n"], b["units"])) if b and b.get("n") else ""))
    return s


def rush_call(p, o, c):
    b = implied(o)
    if p is None or b is None:
        return "none"
    gap = p - b
    if c.get("take") and gap >= c["take"]["edge"]:
        return "take"
    if gap >= c.get("lean_edge", 1):
        return "lean"
    return "pass"


def football(page, P, S):
    out = {}
    C = load("data", "cfb_reads.json").get("reads", {})
    RR = load("data", "rush_td_reads.json").get("games") or {}
    MR = load("data", "models", "rush_td.json")
    RN = {lg: rush_note(lg, MR) for lg in ("nfl", "cfb")}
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
            out[gid] = {"sp": lg, "kick": kick, "away": g[3], "home": g[4], "qid": {w: qb[w][1] for w in qb},
                        "mlp": (model if side else None), "rows": rows, "rnote": RN.get(lg) or "", "rwhy": rwhy}
    return out


# ------------------------------------------------------------------ NBA ---
def nba_note():
    """the blind test, said plainly under every NBA moneyline read"""
    t = (load("data", "models", "nba_ml.json").get("test") or {})
    a = t.get("all") or {}
    if not a.get("n"):
        return ""
    beat = t.get("logloss_model", 1) < t.get("logloss_book", 0)
    return ("Blind test this season: the model's side won %d of %d (%.1f%%); the closing price said %.1f%%. %s" %
            (a["w"], a["n"], a["pct"], a["book_said"],
             "It reads games better than the close." if beat else "It does not beat the closing price yet, so it never says TAKE."))


# the prop read (build/nba_props.py): our chance against the price
PROP_LEAN = 0.05        # LEAN: the model 5+ points over the price's own %
PROP_MIN = 0.25         # and never on a long shot the model gives under 25%
PROP_MAX = 0.15         # a gap of more than 15 points is news the model does not
                        # have (a minutes limit, a man back from injury): PASS
NBK = {"pts": "PTS", "reb": "REB", "ast": "AST", "tpm": "3PM", "pr": "PTS+REB", "pa": "PTS+AST", "ra": "REB+AST", "pra": "PRA"}
H2HN = {"pts": "PTS", "reb": "REB", "ast": "AST", "tpm": "3PM", "blk": "BLK", "pra": "PRA"}


# the prop words (Dec 16, 2026). LEAN by the model's own chance, the way
# football's are (Jose, 7:03 PM: the edge-vs-price rule left the NBA a wall of
# PASS): 80%+ in a market whose band held blind (data/models/nba_props.json
# "calibration": 80-90 won 80%+, or 90-100 won 90%+, on 30+ props). TAKE is
# not the calibration: a read can be right 90% of the time and still lose to
# the price. TAKE only where the read beat DraftKings' closing price blind
# this season and its bets made money there (nba_props_grade.py, "bp"."take":
# a market, side and edge band, 150+ bets; the board's X+ rungs and the
# double-double are the over side). Where nothing passed, no TAKE at all. A
# TAKE at -1000 or past is still a TAKE; the page tags it HEAVY.
WORD_LEAN = 0.80
BAND_MIN_N = 30


def prop_bands():
    """per market: the blind hit rate and sample of its 90+ and 80-90 bands,
       and whether LEAN is allowed there"""
    out = {}
    for mk, v in (load("data", "models", "nba_props.json").get("test") or {}).items():
        c = {b["bin"]: b for b in v.get("calibration") or []}
        t, l = c.get("90-100") or {}, c.get("80-90") or {}
        held90 = (t.get("n") or 0) >= BAND_MIN_N and (t.get("actual") or 0) >= 90
        held80 = (l.get("n") or 0) >= BAND_MIN_N and (l.get("actual") or 0) >= 80
        out[mk] = {"lean": held80 or held90, "t": [t.get("n") or 0, t.get("actual")], "l": [l.get("n") or 0, l.get("actual")]}
    return out


def prop_takes(Q):
    """the cells that beat the close: {market: [(lo, hi), ...]}, over side only
       (the board posts X+ rungs and the double-double yes)"""
    out = {}
    for t in ((Q or {}).get("bp") or {}).get("take") or []:
        if t.get("side") == "over":
            out.setdefault(t["mk"], []).append((t["lo"], t["hi"]))
    return out


PB = PT = None


def prop_note(Q):
    """one line under the NBA tabs: where TAKE is allowed and its record against DraftKings' close"""
    bp = (Q or {}).get("bp") or {}
    if not bp.get("markets"):
        return "No NBA prop TAKE: no closing prices graded yet. LEAN at 80%+ where the blind band held."
    NM = dict(NBK, dd="DD", blk="BLK")
    tk = [t for t in bp.get("take") or [] if t.get("side") == "over"]
    un = [t for t in bp.get("take") or [] if t.get("side") == "under"]
    if not tk:
        won = [NM.get(k, k.upper()) for k, m in bp["markets"].items() if m.get("logloss_model", 1) < m.get("logloss_close", 0)]
        return ("No NBA prop TAKE: our read %s on log loss this season (%s lines, blind)%s. LEAN at 80%%+ where the blind band held." %
                ("lost to DK's close in every market" if not won else "beat DK's close only in %s, and its bets there did not pay" % ", ".join(won),
                 format(bp.get("lines", 0), ","),
                 ("; only %s paid, and the board posts no unders" % " and ".join(
                     "%s under, %s over the price (%d bets, %+.1fu)" % (NM.get(t["mk"], t["mk"].upper()), t["band"].replace("-", "–"), t["n"], t["units"]) for t in un)) if un else ""))
    return "TAKE only where we beat DK's close this season: %s. LEAN at 80%%+ where the blind band held." % "; ".join(
        "%s over, %s over the price: %d bets, %+.1fu v DK close" % (NM.get(t["mk"], t["mk"].upper()), t["band"].replace("-", "\u2013"), t["n"], t["units"]) for t in tk)


def prop_lean(p, b):
    """the model far enough over the price to call, and not so far it must be missing news
       (build/nba_props_grade.py's price test; information, not the ticket's gate)"""
    return p is not None and b is not None and p >= PROP_MIN and PROP_LEAN <= p - b <= PROP_MAX


def prop_call(p, o, mk, Q):
    global PB, PT
    if PB is None:
        PB, PT = prop_bands(), prop_takes(Q)
    b = implied(o)
    if p is None or b is None:
        return "none"
    if p >= PROP_MIN and any(lo <= p - b < hi for lo, hi in PT.get(mk) or ()):
        return "take"
    if p >= WORD_LEAN and (PB.get(mk) or {}).get("lean"):
        return "lean"
    return "pass"


def nba_props(gid, G, Q):
    """every NBA player price on the card, each with its call"""
    import nba_props as NP
    R = load("data", "nba_props", "%s.json" % gid)
    men = R.get("men") or {}
    rows = []
    name = {}
    for side in ("away", "home"):
        for pl in (G.get("players") or {}).get(side, []):
            name[str(pl["id"])] = (pl.get("name") or "", side)
    for side in ("away", "home"):
        for pl in (G.get("players") or {}).get(side, []):
            pid, me = str(pl["id"]), men.get(str(pl["id"]))
            dk = pl.get("dk") or {}
            for k in ("pts", "reb", "ast", "tpm", "pr", "pa", "ra", "pra"):
                for v, slot in sorted((dk.get(k) or {}).items(), key=lambda x: int(x[0])):
                    p = NP.p_at(me["sf"][k], int(v)) if me else None
                    rows.append(row("%s %s+" % (NBK[k], v), side, pl.get("name"), slot, prop_call(p, (slot or [None])[0], k, Q),
                                    None if p is None else round(100 * p, 1)) + [pid])
            for k in ("dd", "td"):
                slot = dk.get(k)
                if slot and slot[0]:
                    p = me.get(k) if me else None
                    rows.append(row(k.upper(), side, pl.get("name"), slot, prop_call(p, slot[0], k, Q), None if p is None else round(100 * p, 1)) + [pid])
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
            p = (R.get("h2h") or {}).get(h["sel"])
            rows.append(row("H2H " + H2HN.get(k, k.upper()), sd or "", "%s (v %s)" % (nm or h["pid"], (on.split() or ["?"])[-1]), [h.get("odds"), h["sel"]],
                            prop_call(p, h.get("odds"), "h2h_" + k, Q), None if p is None else round(100 * p, 1)) + ["%s|%s" % (h["pid"], o["pid"])])
    # the two men's points together
    for c in G.get("combo") or []:
        if c.get("k") != "pts":
            continue
        a, b = str(c["a"]), str(c["b"])
        both = (R.get("both") or {}).get("%s|%s" % (a, b)) or {}
        who = "%s + %s" % (name.get(a, (a,))[0], name.get(b, (b,))[0])
        for v, slot in sorted((c.get("ln") or {}).items(), key=lambda x: int(x[0])):
            p = both.get(v)
            rows.append(row("PTS TOG %s+" % v, "", who, slot, prop_call(p, (slot or [None])[0], "together", Q), None if p is None else round(100 * p, 1)) + ["%s|%s" % (a, b)])
    return rows


def nba(P):
    out = {}
    R = load("data", "nba_reads.json")
    note = nba_note()
    C = (load("site", "nba_cards.json").get("games") or {})
    Q = load("data", "models", "nba_props_prices.json")
    pnote = prop_note(Q)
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
            for i, (w, t) in enumerate((("away", a), ("home", h))):
                call = "none" if not side else ("take" if w == side and rd.get("call") == "take" else "lean" if w == side else "pass")
                p = None if not side else (rd["p"] if w == side else round(100 - rd["p"], 1))
                rows.append(row("ML", w, t[0], [t[4], t[5]], call, p))
            if gid in C:
                rows += nba_props(gid, C[gid], Q)
            out[gid] = {"sp": "nba", "kick": kick, "away": a[0], "home": h[0], "mlp": rd.get("p"), "rows": rows,
                        "why": rd.get("why") or [], "note": note if side else "", "pnote": pnote if gid in C else ""}
    return out


# ------------------------------------------------------------------ UFC ---
# the UFC read (build/ufc_model.py, Dec 16, 2026): the stats read leaned on
# the closing moneyline, tested blind against the close since 2024; what each
# market may say is in data/models/ufc_model.json "calls", from that test
UMK = {"KO": "ko", "SUB": "sub", "DEC": "dec"}
UNAME = {"ko": "KO/TKO", "sub": "Submission", "dec": "Decision"}


def ufc_notes(UM):
    """the moneyline's cap and the methods' reason, said under the ticket"""
    c = UM.get("calls") or {}
    ml = c.get("ml") or {}
    t = {x["read"]: x for x in ((UM.get("test") or {}).get("ml") or {}).get("test", [])}
    new = next((x for k, x in t.items() if k.startswith("new: ")), None)
    old = t.get("old ufc_reads")
    if not new:
        return "", ""
    note = ("Blind test since 2024 (%s men's fights): our side won %.1f%%; the closing price's favorite won %.1f%%; the old stats-only read %.1f%%. " %
            (format(new["n"], ","), new["hit"], t["close"]["hit"], old["hit"] if old else 0))
    if ml.get("take"):
        tk = ml["take"]
        note += "TAKE when we are %d+ points over the price: %d-%d there, %+.1f units." % (round(100 * tk["edge"]), tk["won"], tk["n"] - tk["won"], tk["units"])
    else:
        note += ("It reads fights %s the close, so it never says TAKE; LEAN names our side." %
                 ("no better than" if not ml.get("beat_close") else "a hair better than, but its bets did not make money at"))
    parts = []
    for k in ("ko", "sub", "dec"):
        x = c.get(k) or {}
        lt, lv = x.get("at_lean") or {}, x.get("at_lean_val") or {}
        if x.get("holds"):
            s_ = "%s: LEAN when our read is %d+ points over the price" % (UNAME[k], round(100 * x["lean_edge"]))
            if x.get("take"):
                tk = x["take"]
                s_ += ", TAKE at %d+ (since 2024: %d of %d won, %+.1f units at the close; 2021-23: %d of %d, %+.1f)" % (
                    round(100 * tk["edge"]), tk["won"], tk["n"], tk["units"], tk["val"]["won"], tk["val"]["n"], tk["val"]["units"])
            parts.append(s_ + ".")
        elif not x.get("beat_close"):
            parts.append("%s: NO READ. Our read did not beat the books' closing prices (%s prices since 2024)." % (UNAME[k], format(x.get("n") or 0, ",")))
        else:
            parts.append("%s: NO READ. Our read edged the closing prices, but its bets lost in 2021-23 (%d of %d won) and are too few since (%d)." % (
                UNAME[k], lv.get("won", 0), lv.get("n", 0), lt.get("n", 0)))
    pn = "How it ends. " + " ".join(parts)
    return note, pn


def ufc(page, P):
    out = {}
    B = load("site", "boxpicks.json")
    picks = B.get("picks") or {}
    UM = load("data", "models", "ufc_model.json")
    UR = (load("data", "ufc_model_reads.json").get("bouts") or {})
    C = UM.get("calls") or {}
    note, pnote = ufc_notes(UM)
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
        e = {"sp": "ufc", "kick": kick, "event": str(f[0]), "sides": sides, "mlp": mlp, "rows": rows,
             "note": note + ("" if not r or r.get("priced") else " No price yet: this is the stats read alone."), "pnote": pnote}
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
        if not e or T(e["kick"]) < NOW - dt.timedelta(days=KEEP_DAYS):
            continue
        out[gid] = e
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


if __name__ == "__main__":
    main()
