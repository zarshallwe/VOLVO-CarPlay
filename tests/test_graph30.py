#!/usr/bin/env python3
"""core/graph30.c, the picture of an IHU 3.0, built for the PC and run against stand-ins for the unit's filters and display: graph30_test.c.
Then core/direct.c, by which a picture goes straight into the display: direct_test.c.

  python tests/test_graph30.py                        needs: pip install ziglang

It keeps addresses in 32 bits, so it is built for 32-bit programs. As Thumb code it is closest to what the unit runs, and goes through the ARM steps (DOOR):
that needs qemu-arm on a PC with Linux (qemu-user, which has the unit's Cortex-A9), or Docker on a Mac. As x86 code it runs on Windows and Linux as it is."""
import io
import os
import platform
import shutil
import subprocess
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T, OUT = os.path.join(HERE, "tests"), os.path.join(HERE, "build", "host")
MOST_SECONDS = 60
FLAGS = ["-O1", "-w", "-I" + os.path.join(T, "host30")]
CC = [sys.executable, "-m", "ziglang", "cc"]
LINUX = {"x86": "x86-linux-musl", "thumb": "thumb-linux-musleabihf"}


def build(name, target, *more, test="graph30_test"):
    """the program, or what the compiler says against it"""
    exe = os.path.join(OUT, test + "-" + name)
    made = subprocess.run(CC + ["-target", target, *more] + FLAGS + [os.path.join(T, test + ".c"), "-o", exe], capture_output=True, text=True)
    return exe, made.stderr if made.returncode else ""


def run(command, stop=lambda: None):
    ran = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        text = ran.communicate(timeout=MOST_SECONDS)[0]
        return ran.returncode, text
    except subprocess.TimeoutExpired:
        stop(); ran.kill()
        return 1, ran.communicate()[0] + "\nstopped: not done after %d s" % MOST_SECONDS


# all of graph30.c but its thread that draws; that thread; which picture that one takes next; those that go straight into the display; with plane.c, the first picture after the program's start, and what is
# tried before it stays
RUNS = [], ["drawing"], ["ways"], ["directly"], ["trial"], ["first"]
QEMU = ["qemu-arm", "-cpu", "cortex-a9"]


def both(command, other):
    """RUNS and the other test, beside each other"""
    with ThreadPoolExecutor() as pool: done = list(pool.map(run, [command + more for more in RUNS] + [other]))
    return max(abs(d[0]) for d in done), "".join(d[1] for d in done)


def on_linux(name, in_container):
    exe, wrong = build(name, LINUX[name], "-static", "-I" + os.path.join(T, "host30", "posix"))
    other, wrong_too = build(name, LINUX[name], "-static", "-I" + os.path.join(T, "host30", "posix"), test="direct_test")
    if wrong or wrong_too: return 1, wrong + wrong_too
    if not in_container: return both(QEMU * (name == "thumb") + [exe], QEMU * (name == "thumb") + [other])
    tar = io.BytesIO()
    with tarfile.open(fileobj=tar, mode="w") as t: t.add(exe, "test"); t.add(other, "other")
    image, container = "carplay-core-graph30:" + name, "carplay-core-graph30-%s-%d" % (name, os.getpid())
    subprocess.run(["docker", "import", "-", image], input=tar.getvalue(), check=True, capture_output=True)
    stop = lambda: subprocess.run(["docker", "kill", container], capture_output=True)
    done = [run(["docker", "run", "--rm", "--name", container, "--network", "none", image, *what], stop) for what in [["/test", *more] for more in RUNS] + [["/other"]]]
    return max(abs(d[0]) for d in done), "".join(d[1] for d in done)


def on_windows(name, _):
    exe, wrong = build(name + ".exe", "x86-windows-gnu")
    other, wrong_too = build(name + ".exe", "x86-windows-gnu", test="direct_test")
    return (1, wrong + wrong_too) if wrong or wrong_too else both([exe], [other])


def docker(): return shutil.which("docker") and not subprocess.run(["docker", "version"], capture_output=True).returncode


os.makedirs(OUT, exist_ok=True)
if os.name == "nt": how, names, in_container = on_windows, ["x86"], False
elif sys.platform == "linux" and platform.machine() == "x86_64": how, names, in_container = on_linux, list(LINUX) if shutil.which(QEMU[0]) else ["x86"], False
elif docker(): how, names, in_container = on_linux, list(LINUX), True
else: sys.exit("FAILED: this needs a PC with Windows or Linux, or Docker")
with ThreadPoolExecutor() as pool: done = list(pool.map(lambda n: how(n, in_container), names))
if "thumb" not in names: print("not run as Thumb code, which is what the unit runs: that needs qemu-arm (qemu-user) or Docker")
for name, (bad, text) in zip(names, done): print("==== %s: %s\n%s" % (name, "FAILED (%d)" % bad if bad else "ok", text))
sys.exit(any(bad for bad, _ in done))
