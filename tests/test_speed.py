#!/usr/bin/env python3
"""Does the program do more work than it did? Counts it in the emulator of test_unit.py and compares with tests/speed.json.

  python build.py && python tests/test_speed.py               fails if something is above what is noted
  python tests/test_speed.py --accept                         notes down what it is now: commit speed.json, and say why in the message

These are counts, not times: the same on every PC, however busy it is. What they can not show is how fast a car's processor, decoder and
graphics are, or the delay that you feel. For that there are the [speed] and [delay] lines in the log from a car."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NOTED = os.path.join(HERE, "speed.json")
MORE = {"gl": 1.02, "redraws": 1.02, "uploaded": 1.02, "written": 1.02}      # 2 % for what goes with the pictures, 10 % for the rest
WHAT = {"code": "bytes of code run", "written": "bytes written to memory", "uploaded": "bytes given to the graphics", "gl": "OpenGL calls",
        "redraws": "redraws asked for", "calls": "calls into the system", "wakes": "times that a thread wakes", "looks": "reads of DiPO.exe's memory", "log": "bytes logged"}

ran = subprocess.run([sys.executable, os.path.join(HERE, "test_unit.py"), "speed"], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
got = {}
for line in ran.stdout.splitlines():
    if line.startswith("count "): head, _, data = line[6:].partition(" {"); got[head] = json.loads("{" + data)
if ran.returncode or len(got) != 5: sys.exit(ran.stdout + "FAILED: the program did not run as it should, so nothing was compared")

fails, now = [], {}


def check(what, ok, detail=""):
    print(("ok    " if ok else "FAILED") + " " + what + detail)
    if not ok: fails.append(what)


for name, g in got.items():
    if g["came"]:
        check("%s: every picture that comes is decoded and drawn, once" % name, abs(g["decoded"] - g["came"]) < 3 and abs(g["drawn"] - g["came"]) < 3, "   %(came)d came, %(decoded)d decoded, %(drawn)d drawn" % g)
        check("%s: drawn as soon as it is decoded" % name, g["latest"] < 1, "   at most %.1f ms later" % g["latest"])
    else: check("%s: nothing is drawn" % name, not g["drawn"] and not g["gl"], "   %(drawn)d times" % g)
    per = g["came"] or g["seconds"]
    now[name + (", each picture" if g["came"] else ", each second")] = {k: round(g[k] / per, 1) for k in WHAT}

if "--accept" in sys.argv:
    if fails: sys.exit("FAILED: not noted down")
    with open(NOTED, "w") as f: json.dump(now, f, indent=1); f.write("\n")
    sys.exit(print("noted down in tests/speed.json"))

noted, less = json.load(open(NOTED)), []
for name, values in now.items():
    for k, v in values.items():
        old = noted[name][k]
        check("%s: %s" % (name, WHAT[k]), v <= old * MORE.get(k, 1.10) + (.5 if k in MORE else 1), "   %s, noted %s%s" % (v, old, " (%+.0f %%)" % (100 * v / old - 100) if old else ""))
        if v < old / 1.10 - 1: less.append("%s: %s" % (name, WHAT[k]))
if less: print("\nLess than noted, well done. So that it stays so, run this with --accept:\n  " + "\n  ".join(less))
if fails: print("\nMore work than before. If it is worth it, run this with --accept, commit tests/speed.json and say why.")
sys.exit(1 if fails else 0)
