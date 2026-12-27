"""A void leg leaves its ticket and the ticket goes on without it.

   The stored shape, on every device and in the clock: bet["legs"] holds the
   legs still in play or decided, bet["voidLegs"] the ones the book gave back
   (status "void"), so nothing that walks the legs ever counts one. The price
   is worked out by taking the void leg's decimal odds off the ticket's; what
   it was stays in odds0 and topay0, and worked says ours is a figure we made,
   which the book's own replaces. A leg or a ticket with no odds is never
   guessed at: the price and the payout go blank. FanCash is not paid back
   with a win, so its payout is the winnings alone.

   settleVoids() in clock/watch.js is the same rule; change both together.
   (Dec 27, 2026)
"""
import time


def dec(o):
    try:
        n = int(str(o).replace("\u2212", "-"))
    except (TypeError, ValueError):
        return 0
    return 0 if not n else 1 + n / 100 if n > 0 else 1 + 100 / -n


def american(d):
    return "+%d" % round((d - 1) * 100) if d >= 2 else "\u2212%d" % round(100 / (d - 1))


def settle(bet, book=False):
    """Moves every leg marked void out of bet["legs"]. book: the price and
       payout on the bet are already the book's own for what is left. True
       when something moved."""
    out = [l for l in bet.get("legs") or [] if str(l.get("status") or "").lower() == "void"]
    if not out:
        return False
    bet["legs"] = [l for l in bet["legs"] if l not in out]
    bet["voidLegs"] = (bet.get("voidLegs") or []) + out
    if not bet["legs"]:
        bet.update(status="void", returned=bet.get("wager") or 0, settledAt=bet.get("settledAt") or int(time.time() * 1000))
        return True
    if book:
        return True
    bet.setdefault("odds0", bet.get("odds") or "")
    bet.setdefault("topay0", bet.get("topay"))
    d, cut, fan = dec(bet.get("odds")), 1.0, "fancash" in str(bet.get("boost") or "").lower().replace(" ", "")
    for l in out:
        cut *= dec(l.get("odds"))
    if d and cut and d / cut > 1:
        n, f = d / cut, lambda x: x - 1 if fan else x
        bet["topay"] = round(bet["topay"] * f(n) / f(d), 2) if bet.get("topay") else None
        bet["odds"] = american(n)
    else:
        bet["odds"], bet["topay"] = "", None
    bet["worked"] = 1
    return True
