"""A git merge driver for site/prices.json: two writers, no price lost.

   prices.json is one line, so any two runs that both wrote it conflict on
   the whole file, and every writer settled the conflict by keeping its own
   copy whole (-X theirs in the workflows, --theirs in ship.sh). On Dec 4,
   2026 the 01:33 sweep had started before the title-game fix landed; its
   copy won the rebase and took the six title games' moneylines and props,
   and ten kickoffs, back out of the file -- every cell a dash.

   This merges by key instead, one level into each shelf (SCHED, CFB,
   FIGHTS, PROPS, FPROPS, KICKS ...): a key one side changed takes that
   side's value, a key both changed takes the copy being written now
   (%B, the commit replayed), a key one side removed and the other left as
   it was goes. Nothing ever leaves conflict markers.

   Set up with:
       git config merge.pricesjson.driver "python3 build/merge_json.py %O %A %B"
   and .gitattributes:  site/prices.json merge=pricesjson
"""
import json
import sys


def load(p):
    try:
        return json.load(open(p))
    except Exception:
        return None


def merge(o, a, b):
    """Three-way, by key, recursing into dicts once."""
    if not (isinstance(a, dict) and isinstance(b, dict)):
        return b if b is not None else a
    o = o if isinstance(o, dict) else {}
    out = {}
    for k in set(a) | set(b) | set(o):
        ino, ina, inb = k in o, k in a, k in b
        vo, va, vb = o.get(k), a.get(k), b.get(k)
        if ina and inb:
            if va == vb:
                out[k] = va
            elif isinstance(va, dict) and isinstance(vb, dict) and isinstance(vo, dict) and k.isupper():
                out[k] = merge(vo, va, vb)     # a shelf: merge it by key too
            elif ino and va == vo:
                out[k] = vb
            elif ino and vb == vo:
                out[k] = va
            else:
                out[k] = vb
        elif ina:
            # b removed it, or never had it
            if ino and va == vo:
                continue                     # removed by b, untouched by a
            out[k] = va
        elif inb:
            if ino and vb == vo:
                continue
            out[k] = vb
    return out


def main():
    o, a, b = sys.argv[1:4]
    A, B = load(a), load(b)
    if A is None or B is None:
        sys.exit(1)                          # not JSON: let git report it
    m = merge(load(o) or {}, A, B)
    json.dump(m, open(a, "w"), separators=(",", ":"))
    sys.exit(0)


if __name__ == "__main__":
    main()
