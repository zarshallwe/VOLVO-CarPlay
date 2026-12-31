#!/usr/bin/env python3
"""Reads the [path] lines of a log (core/trace.c), and in one of Mjolnir's: python3 tests/path.py LOG. For the roughest and the smoothest seconds: how even, and what was different before each uneven step. A log of CarPlay Full 0.6.7 or before, or
of Mjolnir 0.1.23 or before, does not say which those were: there each step that was not of two refreshes counts."""
import re, statistics as st, sys

REFRESH = 1000 / 60
HALF = 1 << 27


def moments(lines):
    """[name, events (ms, letter), stamps, whether the log says which steps were uneven]"""
    out = []
    for l in lines:
        m = re.search(r"\[path\] (.*)", l)
        if not m: continue
        t = m[1]
        if t.startswith("the "): out.append([t.split()[1], [], [], "the movement was off" in t])
        elif t.startswith("stamps ") and out: out[-1][2] += t.split()[1:]
        elif t.startswith("sizes "): continue               # of the pictures that came, in units of 100 bytes
        elif t.startswith("=") and out:
            now, *rest = t[1:].split()
            now = int(now)
            if out[-1][1]: now = out[-1][1][-1][0] + (now - out[-1][1][-1][0] + HALF) % (2 * HALF) - HALF      # the clock in the log begins anew after 3 days
            for x in rest: now += int(x[1:] or 0); out[-1][1].append((now, x[0]))
    return out


def steps(events):
    """one for each picture that appeared: refreshes since the one before; how many pictures the movement went on; ms from out of the decoder to seen, in the decoder, drawing; came how long after the
    one before; whether a picture was in the decoder, our window was drawn or the log written meanwhile"""
    out, waits, into, number, last, begun, laid, came, busy = [], [], [], 0, None, None, None, None, set()
    for t, what in events:
        if what == "c": gap = t - came if came is not None else 0; came = t; waits.append((t, gap))
        elif what == "i": into.append(t); busy.add("i")
        elif what == "o":
            number += 1; laid = (number, t, t - into.pop(0) if into else 0, waits.pop(0)[1] if waits else 0)
        elif what in "dD": begun, taken = t, laid if what == "d" or not laid else (laid[0] - 1, *laid[1:]); busy = {"i"} if into else set()
        elif what in "wl": busy.add(what)
        elif what == "u" and out and last and out[-1]["at"] == last[0]: out[-1]["off"] = True
        elif what == "y": last = None                      # another way of drawing from here on
        elif what == "s" and begun is not None and taken:
            if last: out.append(dict(at=t, refreshes=int((t - last[0]) / REFRESH + .5), pictures=taken[0] - last[1], decode=taken[2], gap=taken[3], draw=t - begun, start=begun - last[0], busy="".join(sorted(busy)), off=False))
            last = (t, taken[0]); begun = None
    return out


def report(name, events, stamps, said=False):
    s = [x for x in steps(events) if x["refreshes"] <= 6 or x["pictures"] > 1]
    if not s: return "%s: nothing" % name
    lines = ["%s: %d steps" % (name, len(s))]
    groups = ({"even": lambda x: not x["off"], "off": lambda x: x["off"]} if said else {"early": lambda x: x["refreshes"] < 2, "even": lambda x: x["refreshes"] == 2, "late": lambda x: x["refreshes"] > 2})
    for what, those in ((k, [x for x in s if belongs(x)]) for k, belongs in groups.items()):
        if those: lines.append("  %-5s %3d (%2.0f %%) | in the decoder %4.1f ms, came %4.1f ms after the one before, begun %4.1f ms after the last one was seen, drawn in %4.1f ms; decoder busy %3.0f %%, own window %2.0f %%, disk %2.0f %%"
            % (what, len(those), 100 * len(those) / len(s), *(st.mean(x[k] for x in those) for k in ("decode", "gap", "start", "draw")), *(100 * sum(c in x["busy"] for x in those) / len(those) for c in "iwl")))
    lines.append("  movement against time, ms off in the mean: %.1f" % st.mean(abs(x["pictures"] - x["refreshes"]) * REFRESH for x in s))
    lines.append("  stamps: %s" % " ".join(stamps[:12]))
    return "\n".join(lines)


if __name__ == "__main__":
    for m in moments(open(sys.argv[1], "rb").read().decode("utf-8", "replace").splitlines()): print(report(*m))
