#!/usr/bin/env python3
"""Runs CarPlayVL.exe / CarPlayVoCaoVL.exe (VL machine-code suite, derived from test_vk.py). Original text: Runs CarPlayExample.exe, the very file for the unit, in an ARM emulator. Or that of your app, if it has the example's shell.cpp and
the same names for what goes between that and the page: APP_PKG=path/to/MyApp/build/pkg

  python build.py && python build.py --fake30 && python tests/test_unit.py [story] [-v] [--shard 2/6]        needs: pip install "unicorn>=2"

Windows CE, Qt, OpenGL ES and the decoder are stand-ins, from SensusAuto's tests/emulate.py (GPL 2.0). The unit's CarPlay program, its menu,
its player and the iPhone are stand-ins too, made after what the programs of an IHU 3.2 do; in the stories with _30, those of a 3.0, where a stand-in
takes the place of core/graph30.c as well (test_graph30.py is for that). So this shows that the program does what it
should with them, not that the unit behaves like them. Time is made up."""
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

STORIES = ["show", "small", "menu", "jam", "silent", "nothing", "gone", "stale", "other", "closed", "refused", "back", "busy", "leave", "own", "faster", "clock", "swipes", "broken", "early", "again", "tile", "smalltile", "rival", "connecting", "wrongplaces", "show_new", "menu_new", "leave_new", "tile_new", "other_new", "connecting_new", "wrongplaces_new",
           "map", "mapchip", "mapkeys", "mapslow", "mapother", "map_new", "mapdown", "maptries", "mapback", "mapwrong", "mapdeaf", "maptaken", "share", "shareknown", "shareother", "sharedown", "sharetwice", "early4", "direct", "directother", "directfew", "directstart", "sorting", "reverse", "reverse_call", "reverse_dark", "reverse_short", "reverse_end", "reverse_new", "lateword", "replug", "nextphone", "sametime", "lateend", "lastcall", "swapped", "secondchance", "fullline", "oldtouches", "camerareplug", "camerareplugsoon", "camerareplugafter", "camerareplugmoment", "stopcopy", "mapthreads", "twice", "twice_word", "queuelock", "vhmap", "vhflow", "keyfix", "keyfix_new"]
STORIES += [s + unit for s in ("pinch", "pinchuntied", "pinchlate", "pinchother", "slide", "slidecar", "otherleft") for unit in ("", "_new", "_30")]
STORIES += ["vlcontract", "vlack", "vlackerr", "vlcancel89", "vlcancel125", "vlcancel6723", "vlcancel47", "vlsyncfail", "vlstale", "vlmapoffack", "vmsug"]
STORIES += [s + "_30" for s in ("plane", "small", "menu", "jam", "playerless", "lateend", "silent", "nothing", "gone", "stale", "other", "wrongplaces", "closed", "refused", "back", "busy", "leave", "own", "faster", "clock", "swipes", "broken", "early", "again",
                                "rival", "connecting", "swapped", "secondchance", "nextphone", "away", "strange", "handed", "nolist", "toolate", "slow", "race", "race2", "covered", "coveredlong", "camerareplug", "camerareplugsoon", "camerareplugafter", "camerareplughome", "camerareplugend", "camerareplugcall", "camerareplugmoment", "camerastream", "camerarace", "cameratwice", "camerafirst", "reverse", "reverse_call", "reverse_short", "reverse_end", "reverse_late", "reverse_twice", "reverse_left", "reverse_cross", "reverse_pending", "owner2", "reverse_gap", "reverse_jam", "reverse_popup", "camerahomesees", "camerahome", "camerahomeback", "camerahomecall", "camerahomeend", "camerahomeother", "camerahomeunplug", "saysno", "notjoined", "nokey", "opening", "twice", "notmade", "queuelock",
                                "rejoin", "rejoinpause", "rejoinsilent", "rejoinmutekept", "rejoinagain", "rejoinagain2", "rejoinagain3", "rejoinagain4", "rejoinagain5", "rejoinagain6", "rejoinagain7", "rejoincall", "rejoinlost", "rejoinself", "rejoinpulled", "rejoinend", "rejoinyank", "rejoinlate", "rejoinjam", "rejointired", "rejoinmark", "rejoinmend", "rejoinmend2", "stillfull", "notfull", "beginjam", "beginlost", "crossed", "rejoincamera", "rejoinpending", "rejoincovered", "rejoinring", "rejoinonce", "rejoinoff", "rejoinother", "otherphone", "rejoinendjam",
                                "drawnwell", "drawncut", "drawnturn", "drawnpile", "drawnfails", "drawnslower",
                                "takes", "takescamera", "takescall", "takesmenu", "takesend", "takesnew", "takeslate", "noyes", "noyessoon", "noyeslate", "noyesnever", "noyesafter", "noyescamera", "noyescall", "noyesmenu", "noyesend", "noyescovered", "noyesnew")] + ["race", "race2"]
if "--shard" in sys.argv:                                                     # 2/6: only the second sixth of them, for several PCs at once
    i = sys.argv.index("--shard"); at, of = map(int, sys.argv[i + 1].split("/")); del sys.argv[i:i + 2]
    if not 1 <= at <= of: sys.exit("--shard is like 2/6")
    STORIES = STORIES[at - 1::of]
if len(sys.argv) < 2 or sys.argv[1] not in STORIES + ["speed"]:              # speed: for test_speed.py
    with ThreadPoolExecutor(min(len(STORIES), os.cpu_count() or 1)) as pool:       # each story is a program of its own
        done = list(pool.map(lambda s: subprocess.run([sys.executable, __file__, s] + sys.argv[1:], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT), STORIES))
    print("".join(d.stdout for d in done), end="")
    sys.exit("FAILED" if any(d.returncode for d in done) else 0)

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_HOOK_BLOCK, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_THUMB  # noqa: E402
from unicorn.arm_const import *  # noqa: E402, F403

CASE, VERBOSE = sys.argv[1], "-v" in sys.argv
STORY, NEW, OLD = CASE.removesuffix("_new").removesuffix("_30"), CASE.endswith("_new"), CASE.endswith("_30")      # _new: with the other DiPO.exe of a 3.2 that is known, 0F5D5C05; _30: with a 3.0's
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.abspath(os.environ.get("APP_PKG") or os.path.join(ROOT, "build", "pkg"))      # another app on this core: its build/pkg
if OLD:
    PKG = os.path.join(os.path.dirname(PKG), "fake30", "pkg")
    if not os.path.isdir(PKG): sys.exit("FAILED %s: there is no %s, run build.py --fake30 first" % (CASE, PKG))
UNIT = os.path.join(os.path.dirname(PKG), "test", CASE)
MANIFEST = open(os.path.join(PKG, "ManifestFile.ini"), "rb").read().decode("utf-16")
EXE, APP_ID = re.search(r'ViewProcessName\s*= "([^"]+)"', MANIFEST).group(1), re.search(r"PackageID\s*= (0x\w+)", MANIFEST).group(1)
HOME = "\\HDD3\\Qt\\%s\\" % APP_ID
STUBS, HEAP, HEAP_SIZE, STACKS, STACK, BACK, SHARED = 0x70000000, 0x20000000, 0x08000000, 0x60000000, 0x100000, 0x700FFF00, 0x58000000
R = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
NEVER = float("inf")


def real(path): return os.path.join(UNIT, *[p for p in path.split("\\") if p])


def put(path, data=b""):
    os.makedirs(os.path.dirname(real(path)), exist_ok=True)
    open(real(path), "wb").write(data)


shutil.rmtree(UNIT, ignore_errors=True)
shutil.copytree(PKG, real(HOME + "app"))

# ---- the processor and its memory ----
uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9 if OLD else UC_CPU_ARM_CORTEX_A15)      # a 3.0's refuses sdiv, udiv and vfma
uc.reg_write(UC_ARM_REG_C1_C0_2, uc.reg_read(UC_ARM_REG_C1_C0_2) | (0xF << 20))
uc.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
u32 = lambda a: struct.unpack("<I", uc.mem_read(a, 4))[0]
i32 = lambda a: struct.unpack("<i", uc.mem_read(a, 4))[0]
s32 = lambda v: v - (1 << 32) if v >> 31 else v
w32 = lambda a, *v: uc.mem_write(a, struct.pack("<%dI" % len(v), *[x & 0xFFFFFFFF for x in v]))
wput = lambda a, t: uc.mem_write(a, t.encode("utf-16le") + b"\0\0")
for at, n in ((HEAP, HEAP_SIZE), (STUBS, 0x100000), (STACKS, 32 * STACK), (SHARED, 0x100000)): uc.mem_map(at, n)
heap_at, sizes, spare = HEAP, {}, {}


def cstr(a):
    b = b""
    while b"\0" not in b: b += bytes(uc.mem_read(a + len(b), 16))
    return b[:b.index(b"\0")].decode("latin-1")


def wstr(a, n=None):
    out = ""
    while n is None or len(out) < n:
        c = struct.unpack("<H", uc.mem_read(a + 2 * len(out), 2))[0]
        if n is None and not c: break
        out += chr(c)
    return out


def alloc(n):
    global heap_at
    n = max(16, (n + 15) & ~15)
    if spare.get(n): a = spare[n].pop(); uc.mem_write(a, b"\0" * n)
    else:
        a, heap_at = heap_at, heap_at + n + 16
        assert heap_at < HEAP + HEAP_SIZE, "out of memory"
        uc.mem_write(a + n, b"\xA5" * 16)                # a fence behind each block
    sizes[a] = n
    return a


# ---- the program ----
exe = open(os.path.join(PKG, EXE), "rb").read()
pe = struct.unpack_from("<I", exe, 0x3C)[0]
opt = pe + 24
entry, base = struct.unpack_from("<I", exe, opt + 16)[0], struct.unpack_from("<I", exe, opt + 28)[0]
uc.mem_map(base, (struct.unpack_from("<I", exe, opt + 56)[0] + 0xFFF) & ~0xFFF)
for i in range(struct.unpack_from("<H", exe, pe + 6)[0]):
    vs, va, rs, ro = struct.unpack_from("<4I", exe, opt + struct.unpack_from("<H", exe, pe + 20)[0] + 40 * i + 8)
    uc.mem_write(base + va, exe[ro:ro + min(rs, vs)])
names, by_name = [], {}


def stub(name):
    if name not in by_name:
        by_name[name] = STUBS + 4 * len(names)
        uc.mem_write(by_name[name], b"\x70\x47\x00\xbf")      # bx lr
        names.append(name)
    return by_name[name] | 1


o = base + struct.unpack_from("<I", exe, opt + 104)[0]
while u32(o + 12):
    ilt, iat, k = base + (u32(o) or u32(o + 16)), base + u32(o + 16), 0
    while u32(ilt + 4 * k):
        n = cstr(base + u32(ilt + 4 * k) + 2)
        w32(iat + 4 * k, alloc(32) if n.startswith("?staticMetaObject") else stub(n))
        k += 1
    o += 20

# ---- threads: one runs until it waits ----
now, stop, in_call, ended = 1000.0, None, 0, None
threads, current, stacks, born, pending = [], None, list(range(32)), [], []      # born: function, argument, handle


class Thread:
    def __init__(self, fn, args, name):
        self.name, self.wake, self.on, self.then, self.waits_for, self.handle = name, now, None, None, None, 0
        self.place = stacks.pop(0)
        for r in R: uc.reg_write(r, 0)
        for r, a in zip(R, args): uc.reg_write(r, a & 0xFFFFFFFF)
        sp = STACKS + STACK * (self.place + 1) - 64
        for i, a in enumerate(args[4:]): w32(sp + 4 * i, a)
        uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_LR, BACK | 1)
        uc.reg_write(UC_ARM_REG_PC, fn)
        self.ctx, self.pc = uc.context_save(), fn


def run(t, result=None):
    global current, stop
    current, stop = t, None
    work["wakes"] += 1
    uc.context_restore(t.ctx)
    if result is not None: uc.reg_write(R[0], result & 0xFFFFFFFF)
    try: uc.emu_start(t.pc, BACK)
    except UcError as e:
        print("CRASH in", t.name, e, "pc %x lr %x sp %x" % tuple(uc.reg_read(r) for r in (UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP)))
        raise
    if stop is None:
        t.wake = NEVER
        if t in threads: threads.remove(t)
        stacks.append(t.place); events[t.handle] = True
        return "ended"
    t.pc, t.ctx = uc.reg_read(UC_ARM_REG_LR), uc.context_save()
    if stop != "Wait": t.waits_for = None
    return stop


def pause(why, until_, on=None, then=None):
    global stop
    assert not in_call, "the first thread waits in " + why
    assert not held, "asleep with the unit's lock %s" % held
    stop = why
    current.wake, current.on, current.then = until_, on, then
    uc.emu_stop()


def call(fn, *args):
    """a function of the program on the first thread, which waits in exec()"""
    global in_call, current
    before, current = current, gui
    uc.context_restore(gui.ctx)
    for r, v in zip(R, args): uc.reg_write(r, v & 0xFFFFFFFF)
    uc.reg_write(UC_ARM_REG_LR, BACK | 1)
    in_call = 1
    uc.emu_start(fn, BACK)
    in_call = 0; current = before
    return uc.reg_read(R[0])


# ---- the stand-ins ----
work = dict.fromkeys(("wakes", "calls", "gl", "written", "uploaded", "looks", "log", "code", "redraws"), 0)      # what the program did, for speed()
files, events, next_handle, locks, last_error, held, soon_done = {}, {}, 100, {}, 0, [], []
abandoned = set()                       # locks that a program of the car's had when it ended
props, links, timers, drawn, updates, tiles = {}, {}, {}, {}, 0, []
came, out_at, late, rows = 0, None, [], []                                   # signals on their way to the window's thread; when a picture was decoded; how long each took to be drawn
layout = (0, 0, 0, 0, 0, 0, 0)
running, free_mb = ["nk.exe", "QtArbiter.exe", "DiPO.exe", EXE], 2000
owned = []                                                                   # names that other programs have
SHARED_LOGS = "\\HDD3\\homebrew\\logs\\" + EXE[:-4]                         # ihu/applog.h
MAY_WRITE = re.compile(re.escape(HOME) + r"data|^\\UH\d\\CarPlay-logs\\view-\d+\.log$|^\\HDD3\\homebrew(\\logs(\\%s(\\view(\.\d)?\.log)?)?)?$" % EXE[:-4], re.I)


class Share:
    """memory that the graphics read too, and what they make of it: each dot of a texture is four bytes of it"""
    AT, STEP, SIZE = 0x94000000, 0x200000, 0x800000
    high, uniform, two_bytes = {}, {}, False
    pieces, images, textures, order, frame, last, seen, rows, failed = {}, {}, {}, "", 0, 0, [], [], []

    def make():
        w, h, about = arg(0), arg(1), arg(2); assert (w, h) == (192, 1344), (w, h)
        i = next(i for i in range(4) if i not in Share.pieces); Share.pieces[i] = 1
        at = Share.AT + i * Share.STEP; w32(about, w, h, 0, at, at, 0x41BF7384); return 0x7B000010 + i
    def image():
        assert (arg(1), arg(2)) == (0, 0x30B0); w, h, kind, at = struct.unpack("<4I", uc.mem_read(arg(3), 16)); assert w == 192 and not at & 15; Share.high[at] = h; Share.two_bytes = kind != 2; Share.images[at + 1] = at; return at + 1
    def written(at):                                     # not one that is on the screen or was until just now
        if (at - Share.AT) % Share.STEP == 0 and at in Share.seen[-2:]: Share.failed.append(at)
    def read(w, h):
        """what the program for shared pictures makes of the texture, dot by dot"""
        a = Share.textures[Share.last]; all_ = bytes(uc.mem_read(a, 768 * Share.high[a])); top, end = Share.high[a] * 2 // 3, round(Share.uniform[2][1]); up = end - round(end * Share.uniform[1][1]); assert Share.uniform[3] == (top, Share.high[a]); m = lambda x, y: all_[y * 768 + x]
        swap = STORY == "shareknown"                     # these graphics have red and blue the other way round
        def byte(x, y): i = x & 3; i = i if (Share.order == "rgba") == swap else (2, 1, 0, 3)[i]; return m((x & ~3) + i, y) if STORY != "shareother" and not Share.two_bytes and not (STORY == "directother" and a < Share.AT) else 9
        limit, out = (lambda v: max(0, min(255, round(v)))), bytearray()
        Y = [[byte(x, up + y) for x in range(w)] for y in range(h)]; C = {y: [byte(x, top + y) for x in range(w)] for y in range(max(0, up // 2 - 1), end // 2)}
        def colour(x, y, k):
            px, py = x // 2, (up + y) // 2; qx, qy = max(0, min(w // 2 - 1, px + (1 if x & 1 else -1))), max(0, min(end // 2 - 1, py + (1 if y & 1 else -1)))
            return (9 * C[py][2 * px + k] + 3 * C[py][2 * qx + k] + 3 * C[qy][2 * px + k] + C[qy][2 * qx + k]) / 16 - 128
        for y in reversed(range(h)):
            for x in range(w):
                l, u, v = (Y[y][x] - 16) * 1.1644, colour(x, y, 0), colour(x, y, 1)
                out += bytes((limit(l + 1.596 * v), limit(l - .3918 * u - .813 * v), limit(l + 2.0172 * u), 255))
        return bytes(out)


uc.mem_map(Share.AT, Share.SIZE)


class Held:
    """a thread that loses the processor in the middle of copying out of one of the decoder's buffers, and whether that buffer goes meanwhile"""
    wanted, at, gone = False, 0, False
    def done(): Held.at = 0; return 0


class Decoder:
    comp, cb, state, ports, buffers, inputs, free_out, given, made, freed, delay, deaf, ready = 0, 0, 1, {}, {0: [], 1: []}, [], [], [], 0, 0, 0, False, 0
    use, open_ = "", 0


def arg(i): return uc.reg_read(R[i]) if i < 4 else u32(uc.reg_read(UC_ARM_REG_SP) + 4 * (i - 4))


def handle(v):
    global next_handle
    next_handle += 4
    files[next_handle] = v
    return next_handle


def changes(path):
    assert MAY_WRITE.match(path), "it writes to " + path
    return real(path)


def find_data(a, d, name):
    p = os.path.join(d, name)
    uc.mem_write(a, b"\0" * 560)
    w32(a, 0x10 if os.path.isdir(p) else 0x80); w32(a + 28, 0, os.stat(p).st_size)
    wput(a + 40, name)


def omx_state(d, new): d.state = new; pending.append((u32(d.cb), (d.comp, 0, 0, 0, new, 0)))


def on_call(_uc, at, _size, _):
    global updates, last_error, came, out_at, now
    n = names[(at - STUBS) // 4]
    r = 0
    if n not in ("EnterCriticalSection", "LeaveCriticalSection"): work["calls"] += 1
    if n[:2] == "gl": work["gl"] += 1
    if n == "memcpy":
        work["written"] += arg(2)
        if Share.AT <= arg(0) < Share.AT + Share.SIZE: Share.written(arg(0))
    elif n == "glTexSubImage2D": work["uploaded"] += arg(4) * arg(5) * {0x1909: 1, 0x190A: 2}.get(arg(6), 4)
    elif n == "ReadProcessMemory": work["looks"] += 1
    elif n == "WriteFile": work["log"] += arg(2)
    if n.startswith("omx."): dec = Decoder; assert dec.use and dec.comp == arg(0)
    elif n == "OMX_Deinit": assert not Decoder.use
    if n == "EnterCriticalSection":
        o = locks.get(arg(0))
        assert o is None or o[0] is current, "%s waits for a lock that %s holds while it sleeps" % (current.name, o[0].name)
        locks[arg(0)] = (current, (o[1] if o else 0) + 1); return
    if n == "LeaveCriticalSection":
        o = locks[arg(0)]; assert o[0] is current
        locks[arg(0)] = (current, o[1] - 1) if o[1] > 1 else None; return
    if n == "GetTickCount": r = int(now)
    elif n == "LocalAlloc": r = alloc(arg(1))
    elif n == "LocalFree": spare.setdefault(sizes.pop(arg(0)), []).append(arg(0))
    elif n == "memcpy":
        uc.mem_write(arg(0), bytes(uc.mem_read(arg(1), arg(2))))
        if Held.wanted and not in_call and any(u32(b + 8) <= arg(1) < u32(b + 8) + sizes[u32(b + 8)] for b in Decoder.buffers[1]):
            Held.wanted, Held.at = False, arg(1); return pause("memcpy", now + 400, None, Held.done)
        return
    elif n == "Sleep": return pause("Sleep", now + max(1, arg(0)))
    elif n == "CreateEventW": r = handle("event " + (wstr(arg(3)) if arg(3) else "")); events[r] = bool(arg(2))
    elif n == "CreateMutexW": r = handle("mutex " + (wstr(arg(2)) if arg(2) else "")); last_error = 183 if arg(2) and wstr(arg(2)) in owned else 0
    elif n == "ReleaseMutex": held.remove(files[arg(0)]); r = 1
    elif n == "EventModify":
        events[arg(0)] = arg(1) == 3; r = 1
        if files[arg(0)] == "event DIPOQUEUEEVENT": events[arg(0)] = False; Car.signal()
        if files[arg(0)] == "event UI_FUNCDB_SERVER_FUNCWAIT_07": Car.signalled = True
        if files[arg(0)] == "event EVHANDLER_EVNAME_7": Car.woken = True
    elif n == "WaitForSingleObject":
        e, ms = arg(0), arg(1)
        if files[e] == "mutex UI_FUNCDB_QUEUE_SYNC_FUNCTION_07" and Car.locked:
            def ours(): held.append(files[e]); return 0
            return pause("Wait", now + ms, lambda: not Car.locked, lambda: 258 if Car.locked else ours())
        if files[e][:5] == "mutex": held.append(files[e]); uc.reg_write(R[0], 0x80 if any(files[e].endswith(n) for n in abandoned) else 0); return      # pause() sees to it that none is held in sleep

        def end():
            if events.get(e): events[e] = False; return 0
            return 258
        current.waits_for = files[e]
        return pause("Wait", NEVER if ms == 0xFFFFFFFF else now + ms, lambda: events.get(e), end)
    elif n in ("GetLocalTime", "GetSystemTime"): uc.mem_write(arg(0), struct.pack("<8H", 2026, 12, 6, 26, 12, 30, 15, 0))
    elif n == "GetLastError": r = last_error
    elif n == "SetLastError": last_error = arg(0)
    elif n == "GetDiskFreeSpaceExW": uc.mem_write(arg(1), struct.pack("<Q", free_mb << 20)); r = 1
    elif n == "GetModuleFileNameW": wput(arg(1), HOME + "app\\" + EXE); r = len(HOME) + 4 + len(EXE)
    elif n == "CreateFileMappingW": r = handle(wstr(arg(5))); last_error = 183 if files[r] in Car.shared else 0
    elif n == "MapViewOfFile": r = Car.shared[files[arg(0)]]
    elif n == "UnmapViewOfFile": assert arg(0) in Car.shared.values(); r = 1
    # files
    elif n == "CreateFileW":
        name, w, how = wstr(arg(0)), arg(1) & 0x40000000, arg(4)
        p = changes(name) if w else real(name)
        try:
            r = handle(open(p, "rb" if not w else "r+b" if how == 3 or how == 4 and os.path.exists(p) else "w+b"))
        except OSError: r, last_error = 0xFFFFFFFF, 2
    elif n == "ReadFile": d = files[arg(0)].read(arg(2)); uc.mem_write(arg(1), d); w32(arg(3), len(d)); r = 1
    elif n == "WriteFile":
        text = bytes(uc.mem_read(arg(1), arg(2))); files[arg(0)].write(text); w32(arg(3), arg(2)); r = 1
        if STORY == "rejoinpending" and b"session is to end" in text and not Car.pended:      # the menu says "camera", and DiPO.exe has not come to it yet. It never does if the app's call takes its place
            Car.pended = True; w32(Car.QUEUE + 20, 0, 0); soon_done.append((now + 60, lambda: Car.said(0) if (u32(Car.QUEUE + 20), u32(Car.QUEUE + 24)) == (0, 0) else Car.wiped.append(now)))
        if STORY == "rejoinyank" and b"next session is to begin" in text and Car.get(Car.SESSION) == 2: Car.unplug()
    elif n == "SetFilePointer": files[arg(0)].seek(s32(arg(1)), arg(3)); r = files[arg(0)].tell()
    elif n == "GetFileSize":
        f = files[arg(0)]
        if f.writable(): f.flush()
        r = os.fstat(f.fileno()).st_size
    elif n == "FlushFileBuffers": files[arg(0)].flush(); r = 1
    elif n in ("CloseHandle", "CloseToolhelp32Snapshot", "FindClose"):
        f = files.pop(arg(0), None); r = 1
        if hasattr(f, "close"): f.close()
    elif n in ("DeleteFileW", "MoveFileW", "CreateDirectoryW"):
        p = changes(wstr(arg(0)))
        try: os.remove(p) if n[0] == "D" else os.mkdir(p) if n[0] == "C" else os.rename(p, changes(wstr(arg(1)))); r = 1
        except OSError: pass
        if STORY == "rejoinendjam" and p.endswith("rejoin-try"): return pause("DeleteFileW", now + 60, None, lambda: 1)      # the worker does not get the processor for a while
    elif n == "GetFileAttributesW": p = real(wstr(arg(0))); r = 0xFFFFFFFF if not os.path.exists(p) else 0x10 if os.path.isdir(p) else 0x80
    elif n == "FindFirstFileW":
        d, _, pat = wstr(arg(0)).rpartition("\\")
        d = real(d); pat = pat.rstrip("*").lower()
        got = sorted(f for f in os.listdir(d) if f.lower().startswith(pat)) if os.path.isdir(d) else []
        if got: find_data(arg(1), d, got[0]); r = handle([d, got[1:]])
        else: r = 0xFFFFFFFF
    elif n == "FindNextFileW":
        d, rest = files[arg(0)]
        if rest: find_data(arg(1), d, rest.pop(0)); r = 1
    elif n == "wsprintfW":
        f, k, out, i = wstr(arg(1)), 2, "", 0
        while i < len(f):
            if f[i] != "%": out += f[i]; i += 1; continue
            j = i + 1
            while f[j] in "0123456789": j += 1
            out += wstr(arg(k)) if f[j] == "s" else ("%" + f[i + 1:j + 1]) % arg(k); k += 1; i = j + 1
        wput(arg(0), out); r = len(out)
    # programs and libraries
    elif n == "CreateThread": r = handle("thread"); events[r] = False; born.append((arg(2), arg(3), r)); arg(5) and w32(arg(5), 0x500)
    elif n in ("CeSetThreadPriority", "AddVectoredExceptionHandler"): r = 1
    elif n == "LoadLibraryW": r = handle(wstr(arg(0)))
    elif n == "GetProcAddressW": r = 0 if STORY == "slidecar" and "PageGroupView" in wstr(arg(1)) else stub(wstr(arg(1)))
    elif "requestPageGroupView" in n: Car.left += 1
    elif n == "??_FIPI_ExternalInterface@@QAAXXZ": uc.mem_write(arg(0), b"\1" * 0x600); Car.interface = arg(0)
    elif n == "?GetInstance@IPI_ExternalInterface@@KAPAV1@XZ": r = Car.interface
    elif n == "CreateToolhelp32Snapshot": r = handle([list(enumerate(running)), 0])
    elif n in ("Process32First", "Process32Next"):
        have, i = s = files[arg(0)]
        s[1] += 1
        if i < len(have): a = arg(1); assert u32(a) == 564, u32(a); r = 1; w32(a + 8, 0x100 + have[i][0]); wput(a + 36, have[i][1])
    # the unit's CarPlay program
    elif n == "OpenProcess": assert arg(2) == Car.ID; r = 0 if STORY == "closed" else handle("DiPO.exe"); last_error = 5
    elif n == "ReadProcessMemory":
        a, size = arg(1), arg(3); Car.copied.append(size)
        assert files[arg(0)] == "DiPO.exe"
        if Car.lives and Dim.LIB <= a and a + size <= Dim.END: uc.mem_write(arg(2), bytes(uc.mem_read(a, size))); w32(arg(4), size); r = 1
        elif Car.lives and Car.LOW <= a and a + size <= Car.HIGH:
            if Car.pending and a == Car.INPUT + 0x38 and Car.get(a) == 1:       # the menu says "camera", and DiPO.exe has not come to it yet. It never does if the app's call takes its place
                Car.pending = False; w32(Car.QUEUE + 20, 0, 0); soon_done.append((now + 60, lambda: Car.said(0) if (u32(Car.QUEUE + 20), u32(Car.QUEUE + 24)) == (0, 0) else Car.wiped.append(now)))
            uc.mem_write(arg(2), bytes(Car.mem[a:a + size])); w32(arg(4), size); r = 1
    elif n == "WriteProcessMemory":
        a, size = arg(1), arg(3); assert files[arg(0)] == "DiPO.exe"
        if a >= Dim.LIB:
            assert Dim.may_write(a, size), "it writes to %x, %d bytes" % (a, size)
            uc.mem_write(a, bytes(uc.mem_read(arg(2), size))); w32(arg(4), size); uc.reg_write(R[0], 1); return
        assert not OLD or a != Car.INPUT + 0x40, "nobody has read what that place is on a 3.0"
        assert a >= Car.CLIENT or (a, size) in ((Car.STATUS, 4), (Car.ASK_KIND, 4), (Car.ASK, 1), (Car.ASK_NOT, 1)) or OLD and (a, size) in ((Car.KEY, 4), (Car.SESSION, 4)) or (size == 4 and a in (0x30328, 0x37968)), "it writes to %x, %d bytes" % (a, size)
        assert not any(at <= a < at + 0x400 for at in (Car.STOP, Car.START)), "it writes into the library's code: %x" % a
        if Car.crossing and a == Car.INPUT + 0x38 and Car.get(Car.STATUS) == 1: Car.crossing = 0; w32(Car.QUEUE + 20, 0, 2); Car.said(2)      # the menu says "media" right after the app has looked
        if a == Car.STATUS and Car.between and u32(arg(2)) != 3: Car.between.pop()()
        if Car.lives and Car.writable:
            Car.mem[a:a + size] = uc.mem_read(arg(2), size)
            if (a, size) in ((0x30328, 4), (0x37968, 4)): Car.media_written.append((a, Car.get(a)))
            else: Car.written.append((a, size))
            w32(arg(4), size); r = 1
        if Car.camera_at and Car.camera_at == {(Car.STATUS, 3): "poked", (Car.ASK, 1): "asked"}.get((a, Car.mem[a])): Car.camera_at = None; Car.event(lambda: Car.said(0))
        if Car.crossed and a == Car.KEY and Car.get(a) != Car.BUTTON:       # the menu says something right now: it does not ask for the lock
            Car.crossed = False; w32(Car.QUEUE + 20, 0, Car.get(Car.STATUS)); w32(Car.QUEUE + 8, 8, 0, 1); Car.woken = Car.signalled = True
            soon_done.append((now + 40, lambda: (w32(Car.QUEUE + 16, 0), setattr(Car, "signalled", True), setattr(Car, "woken", True))))      # it has its answer
    elif n == "?NotifyTouchEvent@IPI_DiPO@@SA?AW4IPI_RESULT@@EPAKK@Z":
        assert Car.interface, "IPILib without its object: the program would end here"
        Car.name_finger(arg(0), u32(arg(1)), arg(2))
    # the driver display and what the map needs
    elif n in Dim.CALLS:
        r = Dim.CALLS[n]()
        if r is None: return
    # the decoder
    elif n == "OMX_FreeHandle": dec = Decoder; assert dec.comp == arg(0); assert not any(dec.buffers.values()); dec.freed += 1; dec.use = ""
    elif n == "OMX_GetHandle":
        assert cstr(arg(1)) == "OMX.RENESAS.VIDEO.DECODER.H264"
        dec = Decoder; assert not dec.use; dec.use = "used"
        c = dec.comp = alloc(0x80); dec.cb = arg(3); dec.state = 1; dec.sorts = 1; dec.kept = None; dec.inputs = []; dec.free_out = []; dec.buffers = {0: [], 1: []}
        dec.ports = {0: [0x60, 0, 0, 0, 4, 2, 0x80000] + [0] * 17, 1: [0x60, 0, 1, 1, 6, 4, 1 << 20] + [0] * 17}
        for off, f in ((0x14, "omx.command"), (0x18, "omx.get"), (0x1C, "omx.set"), (0x38, "omx.allocate"), (0x3C, "omx.free"), (0x40, "omx.empty"), (0x44, "omx.fill")): w32(c + off, stub(f))
        w32(arg(0), c)
    elif n == "omx.command": omx_state(dec, arg(2)) if arg(2) != 2 or dec.state == 3 else setattr(dec, "want_idle", True)
    elif n in ("omx.get", "omx.set"):
        what, a = arg(1), arg(2)
        if what == 0x01000004: w32(a + 8, 2, 0)
        elif what == 0x02000001:
            p = dec.ports[u32(a + 8)]
            if n == "omx.get": w32(a, *p)
            else:
                if u32(a + 8) == 1 and u32(a + 16) > 6 and STORY in ("share", "shareknown", "directfew"): r = 0x80001005
                else: p[:] = struct.unpack("<24I", uc.mem_read(a, 96))
                if p[2]: p[6] = p[14] * p[15] * 3 // 2
        elif what == 0x7F004000:
            assert u32(a) == 0x10 and u32(a + 8) == 1 and dec.state == 1
            if STORY == "sorting": r = 0x80001019
            elif n == "omx.get": w32(a + 12, 1)
            else: dec.sorts = u32(a + 12)
    elif n == "omx.allocate":
        b = alloc(0x4C); w32(b, 0x4C, 0, alloc(arg(4)), arg(4)); w32(arg(1), b); dec.buffers[arg(2)].append(b)
        if sum(len(x) for x in dec.buffers.values()) == dec.ports[0][4] + dec.ports[1][4]: omx_state(dec, 2)
    elif n == "omx.free": assert dec.state == 1; b = arg(2); assert u32(b + 8) not in Share.images.values(), "a buffer goes while the graphics have it"; dec.buffers[arg(1)].remove(b); Held.gone |= u32(b + 8) <= Held.at < u32(b + 8) + sizes[u32(b + 8)]; [spare.setdefault(sizes.pop(x), []).append(x) for x in (u32(b + 8), b)]
    elif n == "omx.fill":
        assert arg(1) not in dec.free_out; dec.free_out.append(arg(1))
        if u32(arg(1) + 8) in Share.seen[-2:]: Share.failed.append(u32(arg(1) + 8))
    elif n == "omx.empty": b = arg(1); assert dec.state == 3; dec.inputs.append((bytes(uc.mem_read(u32(b + 8), u32(b + 0x10))), b)); assert u32(b + 0x40) == 0x10
    # Qt
    elif n == "?fromWCharArray@QString@@SA?AV1@PBGH@Z": t = wstr(arg(1), arg(2)); a = alloc(2 * len(t) + 2); wput(a, t); w32(arg(0), a); r = arg(0)
    elif n.startswith("?utf16@"): r = u32(arg(0))
    elif n.startswith("?fromLocalFile"): w32(arg(0), u32(arg(1))); r = arg(0)
    elif n.startswith("?setSource"): props["source"] = wstr(u32(arg(1)))
    elif n == "??0QVariant@@QAA@H@Z": w32(arg(0), arg(1)); r = arg(0)
    elif n == "??0QVariant@@QAA@ABVQString@@@Z": w32(arg(0), u32(arg(1))); r = arg(0)
    # the unit's network framework
    elif n.startswith("?GetInstance@QVICIF"): r = 0x7000F100
    elif n.startswith("?setProperty"): props[cstr(arg(1))] = i32(arg(2)); r = int(b"property int " + cstr(arg(1)).encode() + b":" in QML)
    elif n.startswith("?rootObject"): r = 0x7000F000
    elif n.startswith("?connect@"): links[cstr(arg(2))[1:]] = (arg(3), cstr(arg(4))[1:], arg(5)); w32(arg(0), 1); r = arg(0)
    elif n.startswith("?startTimer"): timers[len(timers) + 1] = [arg(1), now + arg(1), arg(0)]; r = len(timers)
    elif n.startswith("?killTimer"): timers[arg(1)][1] = NEVER
    elif n.startswith("?timerId"): r = u32(arg(0))
    elif n.startswith("?update@"): updates += 1; work["redraws"] += 1
    elif n.startswith("?activate@"): assert links["came()"][2] == 2, "not queued: it would run on the decoder's thread"; came += 1
    elif n.startswith("?exec@"): return pause("exec", NEVER)
    elif n == "?getWidgetAttribute@QIVIBuiltInSystemUI@@QBA?AUSystemUI_LayoutInfo@@XZ": w32(arg(1), *layout); r = arg(1)
    elif n == "?requestFullScreenView@QIVIBuiltInSystemUI@@QBAXXZ": Car.fs_reqs += 1
    elif n.startswith("?requestGetStartUp"): w32(arg(1), 0, 0, 0, 0); r = arg(1)
    elif n.startswith("?registerApp"): tiles.append(wstr(u32(arg(1))))
    elif n.startswith("??0"): r = arg(0)
    # OpenGL ES, and memory shared with it
    elif n == "eglCreateImageKHR": r = Share.image()
    elif n == "eglDestroyImageKHR": gone = Share.images.pop(arg(1)); r = 1; Share.seen[-2:] = [0 if x == gone and gone < Share.AT else x for x in Share.seen[-2:]]      # let go: another decoder may have that memory next
    elif n == "glEGLImageTargetTexture2DOES": Share.textures[drawn["bound"]] = Share.images[arg(1)]
    elif n == "glShaderSource": t = cstr(u32(arg(2))); Share.order = t[14:18] if t.startswith("#define BYTES ") else Share.order
    elif n == "glGetUniformLocation": r = {"part": 1, "size": 2, "rows": 3, "hole": 4, "y": 5, "c": 6}[cstr(arg(1))]
    elif n == "glGenFramebuffers": w32(arg(1), 9)
    elif n == "glBindFramebuffer": Share.frame = arg(1) if arg(1) == 9 else 0
    elif n == "glCheckFramebufferStatus": r = 0x8CD5
    elif n == "glReadPixels": assert Share.frame; uc.mem_write(u32(uc.reg_read(UC_ARM_REG_SP) + 8), Share.read(arg(2), arg(3)))
    elif n in ("glGetShaderiv", "glGetProgramiv"): w32(arg(2), 1)
    elif n == "glGetIntegerv": w32(arg(1), *((0, 0, 768, 1024) if arg(0) == 0x0BA2 else (4,) if arg(0) == 0x0CF5 else (7,)))
    elif n in ("glGetString", "eglQueryString"):       # a long list, as real ones are
        t = b" ".join(b"GL_TEST_extension_%d" % i for i in range(60)) + b"\0"; r = alloc(len(t)); uc.mem_write(r, t)
    elif n == "eglGetCurrentDisplay": r = 1
    elif n == "eglGetProcAddress": r = stub(cstr(arg(0))) if "Image" in cstr(arg(0)) else 0
    elif n == "glGetVertexAttribiv": w32(arg(2), 0)
    elif n in ("glCreateShader", "glCreateProgram"): r = 5
    elif n == "glGenTextures": drawn["textures"] = drawn.get("textures", 10) + 1; assert arg(0) == 1; w32(arg(1), drawn["textures"])
    elif n == "glBindTexture": drawn["bound"] = arg(1)
    elif n == "glFinish": drawn["finished"] = drawn.get("finished", 0) + 1
    elif n == "glTexImage2D": drawn[arg(6)] = (arg(3), arg(4), bytes(uc.mem_read(arg(8), 8)) if arg(8) else b"")
    elif n == "glTexSubImage2D":
        if STORY == "share": now += 4                    # as it is in a car
        drawn.setdefault("into", []).append(drawn["bound"]); arg(6) != 0x1908 and rows.append(bytes(uc.mem_read(arg(8) + 748 * 3, 748)))
    elif n.startswith("?setSamples@"): props["samples"] = arg(1)
    elif n == "glUniform3fv": drawn["hole"] = struct.unpack("<3f", uc.mem_read(arg(2), 12))
    elif n == "glUniform2fv":
        Share.uniform[arg(0)] = struct.unpack("<2f", uc.mem_read(arg(2), 8))
        if arg(0) == 1 and not Share.frame: drawn["part"] = Share.uniform[1]
    elif n == "glViewport": drawn["last"] = tuple(arg(i) for i in range(4))
    elif n == "glDrawArrays" and Share.frame: Share.last = drawn["bound"]
    elif n == "glDrawArrays":
        a = Share.textures.get(drawn["bound"])
        if a:
            if a not in Share.seen[-1:]: Share.seen.append(a); rows.append(bytes(uc.mem_read(a + 768 * 3, 748)))
        drawn["shared"] = bool(a); drawn["at"] = drawn["last"]; drawn["n"] = drawn.get("n", 0) + 1; drawn["when"] = now; out_at is not None and late.append(now - out_at); out_at = None
    uc.reg_write(R[0], int(r) & 0xFFFFFFFF)


# ---- the unit's CarPlay program DiPO.exe, the menu, the player, and an iPhone ----
def bits(*parts): return "".join(format(v, "0%db" % n) for v, n in parts)
def ue(v): return "0" * (len(bin(v + 1)) - 3) + bin(v + 1)[2:]


def settings(w, h):
    """H.264's settings (SPS, PPS) for this size, as an iPhone made them"""
    mw, mh = (w + 15) // 16, (h + 15) // 16
    b = bits((100, 8), (0, 8), (31, 8)) + ue(0) + ue(1) + ue(0) + ue(0) + "00" + ue(0) + ue(2) + ue(4) + "0" + ue(mw - 1) + ue(mh - 1) + "11" + "1" + ue(0) + ue((mw * 16 - w) // 2) + ue(0) + ue((mh * 16 - h) // 2) + "0" + "1"
    b += "0" * (-len(b) % 8)
    raw = bytes(int(b[i:i + 8], 2) for i in range(0, len(b), 8))
    return [b"\x27" + re.sub(b"\0\0(?=[\0-\3])", b"\0\0\3", raw), b"\x28\xee\x3c\x80"]


QML = open(os.path.join(PKG, "qml", "main.qml"), "rb").read()


class Car:
    SUM, PLACES = (0xD9E75D0D, [0xBBA60, 0xC9150, 0xC9154, 0xC915C, 0xC916C, 0xC9170, 0xC917D, 0xC9180, 0xC91B1]) if OLD else (0x0F5D5C05, [0xC2ACC, 0xD037C, 0xD0380, 0xD0388, 0xD0398, 0xD039C, 0xD03A9, 0xD03AC, 0xD03DD]) if NEW else (0x4971FD1F, [0xC2ADC, 0xD038C, 0xD0390, 0xD0398, 0xD03A8, 0xD03AC, 0xD03B9, 0xD03BC, 0xD03ED])
    STATUS, AT_CLIENT, SESSION, ASK_KIND, AT_SCREEN, AT_INPUT, ASK, ASK_NOT, STREAM = PLACES
    AT_TOLD, AT_SETTINGS, OTHER, RATE = (0x24, 0x34, 4, 60) if OLD else (0x2C, 0x3C, 6, 60)       # OTHER: "something else is on the screen", as the menu says it
    camera_at = None                                                # when the menu says that the camera is on: see camerafirst()
    never, relaxed, IN_LIBRARY, LIBRARY, LISTED_TOLD = False, 0, 0xB810C, 0x220000, 0x206000       # a 3.0: the phone may not take the screen; how often the car has allowed it, unasked by the menu; where its library lists what its iPhones were told
    LOW, HIGH, ID, RING = 0x10000, 0x300000, 0x102, 0x70800
    CLIENT, SCREEN, INPUT, THREAD, LIST, TOLD = 0x200000, 0x201000, 0x202000, 0x203000, 0x204000, 0x205000
    # a 3.0's DipoClient.dll, for rejoin(): where it is loaded, its stop and start, whose session runs. Only the stories of rejoin() have its code
    DLL = LIBRARY - 0x3B644
    KEY, BUTTON, STOP, START, BUSY, CALLS = 0xB8120, DLL + 0x3B480, DLL + 0x3E950, DLL + 0x40254, DLL + 0x5A0D4, 0x207000
    keys, lib, returns, by_itself, stop_ms, notes, at_start, deaf_to_start, crossed = [], [], True, False, 400, [], [], 0, False
    # seen in a car: a phone that had less than needs_ms between two sessions takes part in everything, and never sends a picture. once_more: see begins_again()
    needs_ms, ended, pauses, once_more = 3000, 0, [], []
    pended, wiped, crossing, pending = False, [], 0, False
    PHONE_SAYS, eager, took_at = 0xC9134, [], []                    # a 3.0's: the phone's last word of who has the screen, 1: it has it itself. eager: so many ms after each permission it takes the screen by itself; took_at: when it did, and who was noted as the owner
    UNIT, OURS = (748, 480, 134, 86, 8, 60), (748, 856, 134, 153, 8, (60 if OLD else 45))
    mem, lives, written, says, asked_menu, asked_phone, fingers, sent, lost = bytearray(HIGH), True, [], [], [], [], [], [], 0
    media_written, flushes, fs_reqs = [], [], 0
    left = 0                                                                 # how often the page has asked for the home screen
    whole = False                                                            # a whole picture is sent next
    copied = []                                                              # how much each read of it was
    writable, listed = STORY != "refused", 0xBF124 if not OLD and not NEW else 0      # listed: what leads into the library of a 3.2
    signalled, woken, locked, waits, todo, busy, slow = False, False, False, False, [], 0, 0
    answers, plays, phone_sends, stream, size, touches = True, True, True, False, None, []
    interface, event_set, player, played = 0, False, "none", 0      # player: "waits" for the ring's event, "reads", "failed", "none"
    shared = {"UI_FUNCDB_SHAREDINFO_MEMORY": SHARED, "UI_FUNCDB_QUEUE_FUNCTION_07": SHARED + 0x8000, "DIPOQUEUEMEM": SHARED + 0x20000}
    LISTED, QUEUE, DATA = SHARED + 4, SHARED + 0x8000, SHARED + 0x20000

    def get(a): return struct.unpack_from("<I", Car.mem, a)[0]
    def put(a, *v): struct.pack_into("<%dI" % len(v), Car.mem, a, *v)

    def begin():
        c, total = Car, 0x811C9DC5
        c.put(0x1E100, *c.PLACES[:-1], 0 if STORY == "wrongplaces" else c.PLACES[-1])
        c.put(0x30324, 0xE92D4000, 0xE1A0C00D, 0xE59F0010)
        c.put(0x37964, 0xE3530000, 0xEA000034, 0xEA000033)
        for i in range(0x1A000 // 4 - 1): total = (total ^ c.get(0x1E000 + 4 * i)) * 0x01000193 & 0xFFFFFFFF
        c.put(0x38000 - 4, total ^ (c.SUM * pow(0x01000193, -1, 1 << 32) & 0xFFFFFFFF) if STORY != "other" else 1)
        c.put(Car.STATUS, c.OTHER); c.put(Car.AT_CLIENT, c.CLIENT); c.put(Car.SESSION, 1); c.put(Car.AT_SCREEN, c.SCREEN, c.INPUT); c.mem[Car.ASK_NOT] = 1
        if OLD: c.put(c.IN_LIBRARY, c.LIBRARY); c.put(c.LIBRARY + 0x1E8E8, 0); c.put(c.KEY, c.BUTTON); c.put(0xC9280, c.CALLS); c.put(c.CALLS, c.CALLS + 0x100); c.put(c.CALLS + 0x220, 0x1000, 0x1000)
        c.put(c.LISTED_TOLD + 0x1C, 0)
        if c.listed and not c.get(c.listed): c.put(c.listed, c.LIBRARY + 0x730E8); c.put(c.LIBRARY + 0xA24FC, 0)
        c.put(c.CLIENT + c.AT_TOLD, 0); c.put(c.CLIENT + c.AT_SETTINGS, c.CLIENT + 0x100); c.put(c.CLIENT + 0x160, *c.UNIT); c.put(c.INPUT + 0xC, 10, 424, 748, 480)
        c.locked, c.waits, c.todo = False, False, []; c.hum()
        w32(c.LISTED + 0x80, 9)
        for i in range(9): wput(c.LISTED + 0x88 + 128 * i, "DIPO" if i == 7 else "PROGRAM%d" % i); wput(c.LISTED + 0x1488 + 128 * i, "EVHANDLER_EVNAME_%d" % i); w32(c.LISTED + 0x2888 + 4 * i, c.ID if i == 7 else 0x200 + i)
        w32(c.QUEUE, 0x10410, 0x10400, 12, 12, 0)                   # as the last call left it
        if OLD: w32(c.QUEUE + 20, 0, c.OTHER)                       # what was said last is what is noted
        w32(c.DATA, 0x11435612, 0x70700, 0x70700, 0, 2)             # so that the first pictures go over its end

    def has_code():
        """its stop and start are zeros here, and a last word that makes the sum right"""
        for at, n, target in ((Car.STOP, 0x32C, 0xE0D2F859), (Car.START, 0x2EC, 0x72482408)):
            total = 0x811C9DC5
            for i in range(n // 4 - 1): total = total * 0x01000193 & 0xFFFFFFFF
            Car.put(at + n - 4, total ^ (target * pow(0x01000193, -1, 1 << 32) & 0xFFFFFFFF))

    def session(state, busy): Car.put(Car.CLIENT + 0x5C, state); Car.put(Car.BUSY, busy)

    def lib_stop():
        """_Stop of DipoClient.dll: at once in state 3; when the phone has let go, DiPO.exe is told (4: disconnectSession), then the session's thread ends"""
        c = Car
        if c.get(c.CLIENT + 0x5C) == 3 or not c.get(c.BUSY): return
        c.put(c.CLIENT + 0x5C, 3)

        def told_4():
            if c.get(c.SESSION) != 1: c.put(c.SESSION, 2)
            c.put(c.SCREEN + 0x1C, 0); c.stop()

        def thread_ends():
            c.session(0, 0); c.ended = now
            if c.by_itself: c.lib_start()
        soon_done.append((now + c.stop_ms, told_4)); soon_done.append((now + c.stop_ms + 60, thread_ends))

    def lib_start():
        """_Start: only if none runs. The phone finds the car again, and DiPO.exe accepts it only in state 2 (completeCarPlayAuth)"""
        c = Car
        assert c.get(c.CLIENT + 0x5C) != 3, "a start in a stop: DiPO.exe's thread waits for up to ten seconds"
        if c.get(c.CLIENT + 0x5C) or c.get(c.BUSY): return
        c.pauses.append(now - c.ended); c.phone_sends = c.by_itself or c.pauses[-1] >= c.needs_ms
        c.at_start.append(c.get(c.TOLD + 0x1C)); c.put(c.CLIENT + 0x5C, 1); soon_done.append((now + 80, lambda: c.session(2, c.CLIENT)))

        def accepted():
            c.notes.append(c.get(c.SESSION))
            if c.returns and c.get(c.SESSION) == 2: c.tell(); c.put(c.SESSION, 3); soon_done.append((now + 900, lambda: c.phone() and c.put(c.SESSION, 4))); soon_done.append((now + 900 + c.word_after, c.first_word)); drops()
        def drops():
            if not c.once_more: return
            after, away = c.once_more.pop(0)
            def drop():
                if not c.phone(): return
                if not away: c.tell(); drops(); return                                                               # only told anew, "never" among it: seen between two words of the app
                c.put(c.SESSION, 2); c.put(c.SCREEN + 0x1C, 0); c.stop(); soon_done.append((now + away, again))
            def again(): c.tell(); c.put(c.SESSION, 4); soon_done.append((now + c.word_after, c.first_word)); drops()
            soon_done.append((now + after, drop))
        def too_late(): c.returns or c.put(c.SESSION, 5)                                                     # _ConnectTimerProc: the iPhone has ten seconds
        soon_done.append((now + 1500, accepted)); soon_done.append((now + 10000, too_late))

    def key(kind, press):
        """notifyKeyEvent: taken only while an iPhone is there, and handed to the library through the pointer"""
        c = Car
        if not c.phone(): return
        to = c.get(c.KEY); c.keys.append((kind, press, to))
        assert to in (c.BUTTON, c.STOP, c.START), "DiPO.exe jumps to %x" % to
        if to == c.START and c.deaf_to_start: c.deaf_to_start -= 1; return                                   # it came to the key too late: the pointer leads to the keys again
        if to != c.BUTTON: c.lib.append("stop" if to == c.STOP else "start"); (c.lib_stop if to == c.STOP else c.lib_start)()

    def connect():
        """the first iPhone is told what the settings say; that is noted down (_SetupAirPlay), and all that follow are told what is noted"""
        c = Car
        c.tell(); c.session(2, c.CLIENT); c.put(Car.SESSION, 2)
        soon_done.append((now + 300, lambda: c.put(Car.SESSION, 4))); soon_done.append((now + 300 + c.word_after, c.first_word))
    def tell():
        c = Car
        at = c.LIBRARY + 0x1E8E8 if OLD else c.LIBRARY + 0xA24FC if c.listed and c.get(c.listed) == c.LIBRARY + 0x730E8 else 0
        n = at and c.get(at) and c.get(c.LISTED_TOLD + 0x1C)                       # the library adds one for each connection, and uses the first
        if at or not c.get(c.CLIENT + c.AT_TOLD):
            to = c.TOLD + 0x100 * n
            w, h, wm, hm, _, rate = struct.unpack_from("<6I", c.mem, c.CLIENT + 0x160); c.put(to + 0xC, 8, rate, 0, w, h, wm, hm); c.put(c.CLIENT + c.AT_TOLD, to)
            if at: c.put(at, c.LISTED_TOLD); c.put(c.LISTED_TOLD, 0x156); c.put(c.LISTED_TOLD + 0x1C, n + 1, c.LISTED_TOLD + 0x100); c.put(c.LISTED_TOLD + 0x100 + 4 * n, to)
        if OLD: c.never = True; c.put(c.SCREEN + 8, 1, 500, 1000, 500, 0)      # getInitialModeParam: the car has the screen, and the phone may never take it
        c.size = struct.unpack_from("<2I", c.mem, c.TOLD + 0x18)
    word_after = 60

    def first_word():
        """notifyModesChanged: the iPhone tells who has the screen, the car. What is noted otherwise is taken back"""
        c = Car
        if not c.phone(): return
        c.put(c.INPUT + 0x40, 1)
        if OLD: c.put(c.PHONE_SAYS, 2)
        if c.get(c.SCREEN + 0x1C) in (3, 4): c.put(c.SCREEN + 0x1C, 0)
    def unplug(): Car.session(0, 0); OLD and Car.put(Car.CLIENT + Car.AT_TOLD, 0); Car.put(Car.SESSION, 1); Car.put(Car.SCREEN + 0x1C, 0); Car.stop()
    def phone(): return Car.get(Car.SESSION) in (3, 4)
    def knows(): return Car.get(Car.STATUS) == 0 or Car.get(Car.STATUS) == 3 and Car.get(Car.SCREEN + 0x1C) == 1      # a 3.0's DiPO.exe, of the camera: its word, or the app's note while the screen is lent

    def round():
        """DiPO.exe's one thread for calls and events (UI_FunctionDBServer::DoAction, NEventHandler::EventWaitLoop). After a call it waits for the
        caller's second signal, without a limit, and does nothing else"""
        c, q = Car, Car.QUEUE
        if now < c.busy or c.locked or not c.answers: return
        if c.waits:
            if not c.signalled: return
            c.signalled = c.waits = False; c.woken = True
        if not c.woken: return
        if u32(q + 16):
            if OLD and u32(q + 16) == 1 and (u32(q + 8), u32(q + 12), u32(q + 20)) == (12, 0, 2):
                kind, let_go = u32(q + 24), u32(q + 28)
                assert (kind, let_go) == (2, 2), "a key that means something to the phone: %s" % ((kind, let_go),)
                c.todo.append(lambda: c.key(kind, let_go)); w32(q + 8, 0, 0); w32(q + 16, 4); c.locked = True; soon_done.append((now + 2, c.answered)); return
            assert u32(q + 16) == 1 and (u32(q + 8), u32(q + 12), u32(q + 20)) == (8, 0, 0), "another function: %s" % [u32(q + 4 * i) for i in range(7)]
            v = u32(q + 24); slow, c.slow = c.slow, 0
            if c.never and v == c.OTHER: c.relaxed += 1
            else: c.says.append(v)
            if c.camera_at == v: c.camera_at = None; c.todo.append(lambda: c.said(0))
            c.todo += [lambda: setattr(c, "busy", now + slow), lambda: c.said(v)]; w32(q + 8, 0, 0); w32(q + 16, 4)
            c.locked = True; soon_done.append((now + 2, c.answered)); return
        c.woken = False
        while c.todo and now >= c.busy: c.todo.pop(0)()
        c.woken = bool(c.todo)

    def hum(): Car.woken = True; soon_done.append((now + 700, Car.hum))      # there is always something else for it
    def answered(): Car.signalled = Car.locked = False; Car.waits = True
    def event(what): Car.todo.append(what); Car.woken = True
    def menu(v): Car.waits = False; w32(Car.QUEUE + 20, 0, v); Car.event(lambda: Car.said(v))      # the menu's own call, with both signals

    def said(v):
        """notifyApplicationScreenStatus"""
        c, before = Car, Car.get(Car.STATUS)
        if OLD and v > 4: return                                    # "invalid number": it drops it
        if v != before:
            owner, popup = c.get(c.SCREEN + 0x1C), c.get(c.SCREEN + 0x58) == 3 and v == 5
            if popup: pass
            elif OLD and v in (0, 1, 2, 4):                         # FUN_000300b8, with the numbers that D9E75D0D has for each
                lent, what = v < 2, c.get(c.SCREEN + 8)
                if owner == 2 or owner != 3 and owner == int(not lent) and what == 3: c.never = True; c.put(c.SCREEN + 8, 3, 500, 0, 0, 1000 if lent else 500); c.car_takes(int(lent))
                elif owner == 3 or owner == int(not lent) and what == 1: c.never = lent; c.put(c.SCREEN + 8, 1, 500, *((1000, 1000, 0) if lent else (500, 100, 0))); c.car_takes(int(lent))      # not lent: the phone may take it if the user wants it
            elif v in (2, 6): c.car_takes(0)
            elif v in (4, 5): c.car_takes(1)
            elif v in (0, 1): c.car_takes(2)
            elif v == 3 and owner in (1, 2) and not OLD: c.put(c.SCREEN + 0x1C, 0); c.phone_takes()      # lent before: given back. The phone answers at once here, so that nobody can be quicker
            elif v == 3 and owner != 3:
                c.mem[Car.ASK] = 1
                if OLD:                                             # it gives the screen up. The phone answers twice: that the car has it, which undoes a note that it is the phone's, and then that it has it itself
                    c.never = False; c.put(c.SCREEN + 8, 2, 0, 0, 0, 0)
                    if owner == 1: c.put(c.SCREEN + 0x1C, 0); soon_done.append((now + 45, lambda: c.get(c.SCREEN + 0x1C) in (2, 3) and c.put(c.SCREEN + 0x1C, 0)))
            if not popup: c.put(c.SCREEN + 0x58, v)
            c.put(Car.STATUS, v)
        if not c.phone(): return
        c.put(c.INPUT + 0x38, int(v == 3))
        if v == 3 and not c.get(c.INPUT + 8): c.put(c.INPUT + 8, c.THREAD); c.mem[c.THREAD + 0xF0:c.THREAD + 0x100] = c.mem[c.INPUT + 0xC:c.INPUT + 0x1C]; c.put(c.THREAD + 0x108, c.LIST, c.LIST, c.LIST + 2000)
        if c.mem[Car.ASK]:
            c.mem[Car.ASK] = 0
            if not c.mem[Car.ASK_NOT] and c.get(Car.ASK_KIND) == 0: c.asked_phone.append(now); taken = c.taken; soon_done.append((now + 300, lambda: taken == c.taken and c.event(c.phone_takes)))      # unless the car has taken the screen since
        if v != 3 or not c.mem[Car.STREAM]: c.mem[Car.ASK_NOT] = 0

    taken, between = 0, []                                                    # between: what the car does just before the app writes its word back
    def car_takes(owner):
        if OLD and not owner and Car.get(Car.SCREEN + 0x1C) in (2, 3) and Car.eager: soon_done.append((now + Car.eager.pop(0), lambda: Car.event(Car.phone_took)))
        if OLD: Car.put(Car.PHONE_SAYS, 2)
        Car.taken += 1; Car.put(Car.SCREEN + 0x1C, owner); Car.stop()

    def phone_took():
        """seen in a car by mazzarin: it may take the screen, and does so by itself. DiPO.exe passes over that while the screen is noted as lent, but the phone sends its picture"""
        c = Car
        if not c.phone() or c.never: return
        c.took_at.append((now, c.get(c.SCREEN + 0x1C))); c.phone_takes(True)      # asked_menu then tells that the car's own page would come

    def phone_takes(by_itself=False):
        """notifyModesChanged: the phone has the screen"""
        c = Car
        if not c.phone(): return
        if c.never:                                                 # seen in a car: the phone says that the car has it
            if c.get(c.SCREEN + 0x1C) in (2, 3): c.put(c.SCREEN + 0x1C, 0); c.put(c.SCREEN + 8, 3, 500, 0, 0, 500)
            return
        if OLD and not by_itself and c.get(c.SCREEN + 0x1C) == 1 and c.get(c.STATUS) != c.OTHER: return      # lent: that is only noted down in the log. If the menu has not said so it is the app's note, and the phone knows nothing of it
        if OLD: c.put(c.PHONE_SAYS, 1)
        if c.get(c.SCREEN + 0x1C) in ((0,) if OLD else (0, 1)): c.asked_menu.append(True); c.put(c.SCREEN + 0x1C, 3)      # the menu would switch to the unit's own CarPlay view
        if not c.phone_sends or c.stream: return
        c.stream, c.mem[Car.STREAM], c.player = True, 1, "waits"
        assert not u32(c.DATA + 20), "the player would end at once: the last one's stop is still set"
        sent = [0]

        def picture():
            if not c.stream: return
            n = sent[0]; sent[0] += 1
            whole = not n or c.whole; c.whole = False
            units = (settings(*c.size) if whole else []) + [(b"\x25" if whole else b"\x21") + bytes([1 + (len(c.sent) * 7 + i) % 255 for i in range(200)]) * (n % 7 * 9 + 1 if n else 150) + b"\7" * (n % 4)]
            wait = c.write(struct.pack("<Q", 0), b"".join(struct.pack(">I", len(u)) + u for u in units))      # each with its length in front
            if not wait: c.sent.append(b"".join(b"\0\0\0\1" + u for u in units))
            soon_done.append((now + (wait or 1000 / (c.get(c.TOLD + 0x10) or 60)), picture))
        soon_done.append((now + 200, picture))

    def stop():
        c = Car
        if c.stream and c.player == "waits": w32(c.DATA + 20, 1); c.signal(); soon_done.append((now + 40, c.stopped))
        c.stream = False; c.mem[Car.STREAM] = 0
    def stopped(): assert Car.player == "none" and not u32(Car.DATA + 20), "the player waits for its end for ever"

    def signal():
        """the ring's event: one of those who wait is woken, the most urgent one, and that is not the player"""
        mine = [t for t in threads if t.waits_for == "event DIPOQUEUEEVENT" and t.on]
        if mine: next(events.__setitem__(e, True) for e, f in files.items() if f == "event DIPOQUEUEEVENT")
        elif Car.player == "waits": Car.player = "reads"; soon_done.append((now + 1, Car.play))
        else: Car.event_set = True

    def play():
        """as DipoSourceFilter.dll reads the ring, and the unit's decoder what it gets"""
        c, h = Car, Car.DATA
        assert not [x for x in held if "DIPOQUEUE" in x]
        if not u32(h + 12):
            if u32(h + 20): w32(h + 20, 0); c.player = "none"; return
            c.player = "waits"
            if c.event_set: c.event_set = False; c.signal()
            return
        if not c.plays: return
        got, two = u32(h + 8), []
        for _ in range(2):
            got %= c.RING; n = u32(h + 24 + got); got += 4
            two.append(bytes(uc.mem_read(h + 24 + (got + i) % c.RING, 1)[0] for i in range(min(n, 40)))); got += n + 3 & ~3
            if got > c.RING: got -= c.RING
            w32(h + 12, u32(h + 12) - 4 - (n + 3 & ~3))
        assert len(two[0]) == 8 and len(two[1]) > 8, "half a pair for the player: %s" % two
        w32(h + 8, got); c.played += 1
        if two[1][4] == 0x27 and two[1][4:4 + len(settings(748, 480)[0])] != settings(748, 480)[0]: c.player = "failed"; return
        c.play()

    def write(*records):
        """as DipoClient.dll writes the ring"""
        c, h = Car, Car.DATA
        need = sum(4 + (len(r) + 3 & ~3) for r in records)
        assert not [x for x in held if "DIPOQUEUE" in x]
        if c.RING - u32(h + 12) < need: c.lost += 1; return 500
        for r in records:
            at = u32(h + 4)
            if at == c.RING: at = 0
            w32(h + 24 + at, len(r)); at += 4; w32(h + 4, at)
            pad, part = -len(r) % 4, c.RING - at
            w32(h + 12, u32(h + 12) + 4 + len(r) + pad)
            uc.mem_write(h + 24 + at, r[:part]); uc.mem_write(h + 24, r[part:])
            w32(h + 4, at + len(r) + pad if len(r) <= part else len(r) + pad - part)
        c.signal()
        return 0

    def passed(down, x, y):
        """to the library, which has it sent on a thread of its own"""
        Car.touches.append((down, x, y))
        if Dim.listens: soon_done.append((now + 0.2, lambda: Dim.finger(down, x, y)))

    def touch(finger, *points):
        """a finger as the touch thread sees it: ten milliseconds from point to point, the last one lets go"""
        c, t = Car, Car.THREAD

        def one(x, y, down):
            ax, ay, w, h = struct.unpack_from("<4I", c.mem, t + 0xF0)
            if not (ax <= x <= ax + w and ay <= y <= ay + h): x, y, down = ax, ay, 0
            if c.get(t + 0x100) == finger:
                c.passed(down, x - ax, y - ay)
                if not down: c.put(t + 0x100, 0)
            else: end = c.get(t + 0x10C); c.put(end, finger, int(now) & 0xFFFF, down, x, y); c.put(t + 0x10C, end + 20)
            first, end = c.get(t + 0x108), c.get(t + 0x10C)
            if end - first > 1200: c.mem[first:end - 20] = c.mem[first + 20:end]; c.put(t + 0x10C, end - 20)      # it keeps the last 60
        for i, (x, y) in enumerate(points): soon_done.append((now + 10 * i, lambda x=x, y=y, d=int(i < len(points) - 1): one(x, y, d)))

    def name_finger(n, finger, since):
        c, t = Car, Car.THREAD
        assert n == 1 and c.get(c.INPUT + 0x38), "touches are not wanted"
        c.fingers.append(finger); ax, ay = struct.unpack_from("<2I", c.mem, c.INPUT + 0xC)
        if not c.get(t + 0x100): c.put(t + 0x100, finger)
        for at in range(c.get(t + 0x108), c.get(t + 0x10C), 20):
            f, when, down, x, y = struct.unpack_from("<5I", c.mem, at)
            if f == finger and when >= since:
                c.passed(down, x - ax, y - ay)
                if not down: c.put(t + 0x100, 0)
        c.put(t + 0x10C, c.get(t + 0x108))


class Dim:
    """DipoClient.dll as inside.c uses it, the iPhone's second stream, and the unit's display chip"""
    LIB, ROOM, END = 0x300000, 0x400000, 0x800000
    SERVER, SESSION, TOUCH, CONN = LIB + 0xA9000, LIB + 0xAA000, LIB + 0xAB000, LIB + 0xAB800
    OWN = bytes(range(1, 73))                                                    # the library's description of its touch screen: what it says does not matter here
    WORD = {0x7E460: "displays", 0x7E14C: "type", 0x7E39C: "uuid", 0x82050: "maxFPS", 0x82038: "widthPhysical", 0x82020: "heightPhysical", 0x8200C: "widthPixels", 0x81FF4: "heightPixels", 0x7EC34: "features",
            0x7E8F8: "streams", 0x7FC48: "streamConnectionID", 0x81A98: "dataPort", 0x7F5CC: "extendedFeatures", 0x811AC: "forceKeyFrame", 0x7F38C: "params", 0x80BFC: "url",
            0x7F530: "limitedUI", 0x7F584: "limitedUIElements"}
    things, count, sent, commands, streams = {}, 0, [], [], []                # sent: what the stream has for its reader
    cmd_calls, send_rc, stock_main, stock_no_displays = [], 0, None, False
    given, alive, waits, taken, room_at, closed = 0, False, False, 0, ROOM, False
    DU, CAR, PIECE = 0xFEB00000, (0x80100000, 0x80400000), 0x90000000
    led, pieces, order = [], 0, 0

    def may_write(a, size): return a >= Dim.ROOM or (a, size) in ((Dim.SERVER + 0x1C, 4), (Dim.SERVER + 0x24, 4))
    def begin():
        d = Dim
        uc.mem_map(d.LIB, d.END - d.LIB); uc.mem_map(d.DU, 0x70000); uc.mem_map(0xE6150000, 0x1000); uc.mem_map(0x80000000, 0x1000000); uc.mem_map(d.PIECE, 0x1000000)
        source = open(os.path.join(ROOT, "core", "into.c")).read(); unit = "30" if OLD else "32"; code = re.search(r"CODE_%s\[\] = \{(.*?)\n\};" % unit, source, re.S).group(1)
        d.at = {k: int(v, 0) // int(by or 1) for k, v, by in re.findall(r"\.(\w+) = (\w+)(?: / (\d+))?", source[source.index("{ CODE_%s, sizeof" % unit):].split("} },")[0])}
        places_, total = [(int(a, 16), int(n)) for a, n in re.findall(r"\{ (0x\w+), (\d+) \}", code)], 0x811C9DC5
        inside_ = open(os.path.join(ROOT, "core", "inside.c")).read()
        d.names = {int(v, 16): k for k, v in re.findall(r"\b([A-Z_]+) = (0x\w+)", re.search(r"enum \{ DICT_NEW.*?\};", inside_, re.S).group(0))}
        if OLD: d.names = {}
        else: d.names[0x74E2C] = "SETUP"
        d.names.update({v: {"copy": "COPY", "made": "SESSION", "ui": "UI", "event": "EVENT"}.get(k, k.upper()) for k, v in d.at.items() if v >= 0x1000 and k not in ("client", "asked", "asks", "hid", "screen", "own")})
        d.WORD = {**d.WORD, d.at["hid"]: "hidDevices", d.at["screen"]: "hidDescriptor"}
        uc.mem_write(d.LIB + d.at["own"], d.OWN[:d.at["own_bytes"]])
        for a in d.names: w32(d.LIB + a, 0xE12FFF1E)                         # bx lr: the library is ARM code, not Thumb
        words = [a + 4 * k for a, n in places_ for k in range(n)]
        for a in words[:-1]: total = (total ^ u32(d.LIB + a)) * 0x01000193 & 0xFFFFFFFF
        want = int(re.search(r"SUM_%s (0x\w+)u" % unit, source).group(1), 16)
        w32(d.LIB + words[-1], total ^ (want * pow(0x01000193, -1, 1 << 32) & 0xFFFFFFFF) if STORY not in ("mapother", "pinchother") else 5)
        uc.mem_map(Car.CLIENT, 0x8000)                                       # DiPO.exe's own memory, for the code that runs there: see enter()
        w32(d.LIB + 0x1622C, 0xE51FF004, BACK | 1)                           # ldr pc, [pc, #-4]
        OLD or struct.pack_into("<I", Car.mem, 0xBF124, d.LIB + 0x730E8)
        uc.hook_add(UC_HOOK_CODE, d.library, begin=d.LIB, end=d.LIB + 0x7FFFF)
        r = d.DU; w32(r + 0x11020, 0x50001, 0x20); w32(r + 0x40, 0, 768, 0, 1024); w32(r + 0x30040, 0, 640, 0, 480); w32(r + 0x51020, 0)
        for n, w, h, a, b in ((1, 768, 1024, 0x80700000, 0x80A00000), (5, 768, 1024, 0x80700000, 0x80A00000), (2, 640, 480, *d.CAR)):
            w32(r + n * 0x100, 0, w); w32(r + n * 0x100 + 0x10, w, h); w32(r + n * 0x100 + 0x20, a, b); w32(r + n * 0x100 + 0x90, 1)
        for a in d.CAR: uc.mem_write(a, b"\x77" * (640 * 480 * 4))
        d.before = bytes(uc.mem_read(d.DU, 0x70000))
        assert 0x7F530 not in d.names and 0x7F584 not in d.names and 0xA1630 not in d.names and 0xA1634 not in d.names
        assert d.names.get(0x1CA88) == "DICT_COPY" and d.names.get(0x1C744) == "ARR_AT" and d.names.get(0xE470) == "SEND_COMMAND"
        w32(d.LIB + 0xA1630, d.new(True)); w32(d.LIB + 0xA1634, d.new(False))
        d.cmd_calls = []; d.send_rc = getattr(d, 'send_rc_next', 0); d.send_rc_next = 0; d.stock_main = getattr(d, 'stock_main_next', None); d.stock_main_next = None; d.stock_no_displays = False
        install_ack_stub(d)
        uc.hook_add(UC_HOOK_MEM_WRITE, lambda _u, _k, a, size, v, _: d.led.append((now, a - d.DU, v & 0xFFFFFFFF)), begin=d.DU, end=d.DU + 0x6FFFF)
    def server():
        """the library sets up a server for the next iPhone"""
        d = Dim; w32(d.LIB + d.at["client"], Car.CLIENT); Car.put(Car.CLIENT, d.SERVER); Car.put(Car.CLIENT + d.at["touch"], d.TOUCH); w32(d.SERVER + 0x1C, d.LIB + d.at["copy"], 0, d.LIB + d.at["made"])

    # the library's things: dictionaries, lists and words, counted as the library counts them
    class Data(bytes): h = 0                                                     # bytes, which stay the same thing in a dictionary
    def new(v):
        Dim.count += 1; h = 0x7A000000 + 16 * Dim.count; Dim.things[h] = [v, 1]
        if isinstance(v, Dim.Data): v.h = h
        return h
    def key(h): return Dim.WORD.get(h - Dim.LIB) or Dim.things[h][0]
    def value(h): return Dim.things[h][0] if h in Dim.things else Dim.WORD[h - Dim.LIB]
    def library(_uc, at, _size, _):
        d, n = Dim, Dim.names.get(at - Dim.LIB)
        if not n: return
        r, a, th = 0, [arg(i) for i in range(7)], Dim.things
        def error(p, e=0): w32(p, e)
        if n == "DICT_NEW": r = d.new({})
        elif n == "LIST_NEW": r = d.new([])
        elif n == "TEXT_NEW": assert a[2] == 0x08000100; r = d.new(cstr(a[1]))
        elif n == "RELEASE":
            th[a[0]][1] -= 1; assert th[a[0]][1] >= 0, "released once too often: %s" % th[a[0]]
        elif n == "DICT_SET": th[a[0]][0][d.key(a[1])] = d.value(a[2]); r = 0
        elif n == "DICT_SET_NUMBER": th[a[0]][0][d.key(a[1])] = a[2] | a[3] << 32
        elif n == "DICT_GET": v = th[a[0]][0].get(d.key(a[1])) if isinstance(th[a[0]][0], dict) else None; r = 0 if v is None else v.h if isinstance(v, d.Data) else d.new(v)
        elif n == "DATA_NEW": r = d.new(d.Data(uc.mem_read(a[1], a[2])))
        elif n == "DATA_AT": uc.mem_write(d.LIB + 0xAC000, bytes(th[a[0]][0])); r = d.LIB + 0xAC000
        elif n == "DATA_BYTES": r = len(th[a[0]][0])
        elif n == "UI": assert a[0] == d.SESSION and a[2] == Car.CLIENT; d.to_car += 1
        elif n == "EVENT": assert a[:3] == [d.TOUCH, 2, 0] and a[5] == d.SESSION; d.reports.append(bytes(uc.mem_read(a[3], a[4])))
        elif n == "DICT_NUMBER": v = th[a[0]][0].get(d.key(a[1])); error(a[2], 0 if v is not None else 5); uc.reg_write(R[1], (v or 0) >> 32); r = (v or 0) & 0xFFFFFFFF
        elif n in ("DICT_TYPED", "LIST_TYPED"):
            if n[0] == "D":
                v = th[a[0]][0].get(d.key(a[1])) if isinstance(th[a[0]][0], dict) else None
            else:
                v = th[a[0]][0][a[1]] if isinstance(th[a[0]][0], list) and 0 <= a[1] < len(th[a[0]][0]) else None
            error(a[3], 0 if v is not None else 5); r = d.new(v) if v is not None else 0
        elif n == "DICT_COPY":
            src = th[a[2]][0] if a[2] in th else None
            r = d.new(dict(src)) if isinstance(src, dict) else 0
        elif n == "ARR_AT":
            lst = th[a[0]][0] if a[0] in th else None
            r = d.new(lst[a[1]]) if isinstance(lst, list) and 0 <= a[1] < len(lst) else 0
        elif n == "LIST_ADD": th[a[0]][0].append(d.value(a[1]))
        elif n == "LIST_COUNT": r = len(th[a[0]][0])
        elif n == "ADD_STREAM": th[a[0]][0].setdefault("streams", []).append(d.value(a[1]))
        elif n == "LISTEN": w32(a[4], 7011); w32(a[6], 0x5001); d.alive = d.closed = False
        elif n == "KEY_NEW": assert a[1:3] == [0x55667788, 0x11223344] and a[5] == 32; uc.mem_write(a[6], b"K" * 32)
        elif n == "KEY_OLD": uc.mem_write(a[4], b"K" * 16); uc.mem_write(a[5], b"I" * 16)
        elif n == "CHACHA_BEGIN": assert bytes(uc.mem_read(a[1], 32)) == b"K" * 32; d.nonce = struct.unpack("<Q", uc.mem_read(a[2], 8))[0]; assert d.nonce == d.taken, "picture %d opened with the number of %d" % (d.taken, d.nonce); d.taken += 1
        elif n == "CHACHA_ALSO": assert a[2] == 128
        elif n in ("CHACHA_RUN", "AES_RUN"): uc.mem_write(a[3], bytes(x ^ 0x5A for x in uc.mem_read(a[1], a[2]))); r = a[2] if n[0] == "C" else 0
        elif n == "CHACHA_END": error(a[3], 0 if bytes(uc.mem_read(a[2], 16)) == b"S" * 16 else 9)
        elif n == "SEND_COMMAND":
            cmd_copy = dict(th[a[1]][0]); d.commands.append(cmd_copy); d.cmd_calls.append((cmd_copy, a[2], a[3], d.send_rc))
            r = d.send_rc
            if r == 0: d.asked(cmd_copy)
        elif n in ("COPY", "SETUP", "SESSION"): d.went_on.append((n, a[:3]))
        elif n == "CF_EQUAL":
            # VM: compare CFString contents by value (TEXT_NEW makes a fresh handle per call; pointer compare would fail)
            t0 = th[a[0]][0] if a[0] in th else None; t1 = th[a[1]][0] if a[1] in th else None
            r = 1 if (a[0] == a[1] or (t0 is not None and t0 == t1)) else 0
        elif n in ("LIST_TYPE", "DICT_TYPE", "AES_BEGIN", "AES_END"): pass
        else: raise AssertionError(n)
        uc.reg_write(R[0], r & 0xFFFFFFFF)
    reports, to_car, listens = [], 0, False                   # what goes to the iPhone; how often the car's icon in CarPlay was tapped; the library has begun with its touch screen
    went_on, strayed, answers = [], [], "map"            # what an iPhone does when it is asked for a whole picture: "map", "middle", "nothing"
    def asked(c):
        """as iOS has it: the screen is read from params, and is the middle one without that"""
        if c["type"] != "forceKeyFrame" or Dim.answers == "nothing": return
        if c.get("params", {}).get("uuid") == Dim.told["displays"][-1]["uuid"] and Dim.answers == "map": Dim.given = 0      # the stream's first picture is a whole one
        else: Car.whole = True

    def enter(fn, args, stack=(), **regs):
        """the library calls one of its pointers. stack: { place from the stack's start: word }"""
        global current
        assert u32(fn), "nothing is there"
        uc.mem_write(Car.CLIENT, bytes(Car.mem[Car.CLIENT:Car.CLIENT + 0x8000])); own = u32(Car.AT_INPUT); w32(Car.AT_INPUT, Car.INPUT)      # the app itself is loaded at that last place: another program, but here there is one memory
        t = Thread(fn, args, "the library"); uc.context_restore(t.ctx)
        sp = uc.reg_read(UC_ARM_REG_SP) - 0x400
        for at, v in dict(stack).items(): w32(sp + at, v)
        uc.reg_write(UC_ARM_REG_SP, sp); uc.reg_write(UC_ARM_REG_LR, Dim.LIB + 0x1622C)
        if "r9" in regs: uc.reg_write(UC_ARM_REG_R9, regs["r9"])
        uc.reg_write(UC_ARM_REG_CPSR, uc.reg_read(UC_ARM_REG_CPSR) & ~0x20); t.pc = fn; t.ctx = uc.context_save()      # ARM
        before = current
        watch = uc.hook_add(UC_HOOK_CODE, lambda _u, a, _s, _: Dim.strayed.append(hex(a)), begin=base, end=base + 0xFFFFF)      # the app's own code, which DiPO.exe does not have
        how = run(t)
        while how != "ended": assert t.on(), "it waits in the library: " + how; then, t.on, t.then = t.then, None, None; how = run(t, then())
        uc.hook_del(watch); w32(Car.AT_INPUT, own)
        current = before

    def info():
        """/info: gives what the iPhone is told"""
        d = Dim; stock = dict(d.stock_main) if d.stock_main is not None else {"uuid": "the middle screen"}; answer = d.new({} if d.stock_no_displays else {"displays": [stock]}); d.went_on.clear()
        d.enter(u32(d.SERVER + 0x1C), (1, d.LIB + 0x7F410, 3, 4), {0x58 + 4: answer, 0x58 + 32: d.LIB + 0x7594})
        assert d.went_on == [("COPY", [1, d.LIB + 0x7F410, 3])], "the library's own does not go on as it was: %s" % d.went_on
        return d.things[answer][0]
    # two fingers: its touch screen
    def hello():
        """a session, and what the library does at its beginning"""
        d = Dim; w32(d.SESSION + d.at["s_ui"], d.LIB + d.at["ui"]); d.went_on.clear(); d.enter(u32(d.SERVER + 0x24), (d.SERVER, d.SESSION, 3)); assert d.went_on == [("SESSION", [d.SERVER, d.SESSION, 3])], d.went_on
        w32(d.TOUCH + d.at["report"], d.LIB + d.at["event"]); w32(d.TOUCH + d.at["context"], d.SESSION); d.listens = True
    def whose(at, session=None):
        """what lies there of the session. Seen by running the library's own function (3.2): r8 is 0 by then, and only its caller, 77 + 9 words further, still has the connection in r7"""
        d = Dim; session = session or d.SESSION
        if not d.at.get("conn"): return {at + 16: session}
        w32(d.CONN + 8, session); return {at + 16: 0, at + 4 * d.at["conn"]: d.CONN, at + 4 * d.at["back"]: d.LIB + d.at["answers"]}
    def ask_info():
        """/info: gives the descriptions of its touch screen, and of a knob, that the iPhone hears"""
        d = Dim; own = d.Data(d.OWN[:d.at["own_bytes"]]); d.new(own); answer = d.new({"displays": [], "hidDevices": [{"hidDescriptor": d.knob()}, {"hidDescriptor": own}]}); d.went_on.clear()
        at = 4 * d.at["stack"]; d.enter(u32(d.SERVER + 0x1C), (1, d.LIB + d.at["asked"], 3, 4), {at + 4: answer, at + 4 * d.at["from"]: d.LIB + d.at["asks"], **d.whose(at)})
        assert d.went_on == [("COPY", [1, d.LIB + d.at["asked"], 3])], d.went_on
        knob, screen = [bytes(x["hidDescriptor"]) for x in d.things[answer][0]["hidDevices"]]; assert knob == b"a knob"; return screen
    def knob(): v = Dim.Data(b"a knob"); Dim.new(v); return v
    def finger(down, x, y):
        """dipo_ui_touch_event"""
        d = Dim; w, h = Car.get(Car.CLIENT + 0x160), Car.get(Car.CLIENT + 0x164); at = d.LIB + 0xAD000
        uc.mem_write(at, struct.pack("<B2H", down, x * 32767 // w, y * 32767 // h)); d.enter(u32(d.TOUCH + d.at["report"]), (d.TOUCH, 2, 0, at), {0: 5, 4: d.SESSION})
    def heard():
        """the reports, as the iPhone reads them: for each finger whether it is down, and where in the picture"""
        w, h = Car.OURS[:2]; out = []
        for b in Dim.reports:
            if len(b) == 5: d, x, y = struct.unpack("<B2H", b); out.append([(d, round(x * w / 32767), round(y * h / 32767))]); continue
            f = [struct.unpack_from("<2B2H", b, 6 * i) for i in range(2)]; assert len(b) == 12 and [k[0] for k in f] == [0, 1], b
            out.append([(d, round(x * w / 32767), round(y * h / 32767)) for _, d, x, y in f])
        return out
    def setup(request, answer=None):
        d = Dim; answer = d.new({}) if answer is None else answer; q = d.new(request); d.went_on.clear()
        d.enter(u32(d.SESSION + 0x48), (d.SESSION, 2, 3), {0x8C + 32: d.LIB + 0x8080, 0x8C + 36 + 16: answer}, r9=q)
        assert d.went_on == [("SETUP", [d.SESSION, 2, 3])], d.went_on
        return d.things[answer][0]
    def session(paired):
        d = Dim; w32(d.SESSION + 0x48, d.LIB + 0x74E2C); w32(d.SESSION + 0x310, paired); d.went_on.clear()
        d.enter(u32(d.SERVER + 0x24), (d.SERVER, d.SESSION, 3)); assert d.went_on == [("SESSION", [d.SERVER, d.SESSION, 3])], d.went_on

    def connect(paired=1, pictures=NEVER):
        """an iPhone, up to its first pictures of the map"""
        d = Dim; d.told = d.info(); d.session(paired); d.features = d.setup({"sourceVersion": "1"}); d.sealed = paired
        d.answer = d.setup({"streams": [{"type": 110}, {"type": 111, "streamConnectionID": 0x1122334455667788}]})
        d.sent, d.taken, d.given = [], 0, 0
        screens = d.told["displays"][1:]
        if not screens: return
        d.alive = True
        stream = open(os.path.join(ROOT, "tests", "data", "map.h264"), "rb").read()
        units, last = [u for u in re.split(b"\0\0\0?\1", stream) if u], []
        sps, pps, frames = next(u for u in units if u[0] & 31 == 7), next(u for u in units if u[0] & 31 == 8), [u for u in units if u[0] & 31 in (1, 5)]
        d.settings = (b"\1" + sps[1:4] + b"\xFF\xE1" + struct.pack(">H", len(sps)) + sps + b"\1" + struct.pack(">H", len(pps)) + pps)
        d.send(1, d.settings)
        def picture():
            if not d.alive: return
            if d.given >= min(len(frames), pictures): soon_done.append((now + 50, picture)); return      # until it is asked for a whole one
            d.send(0, struct.pack(">I", len(frames[d.given])) + frames[d.given]); d.given += 1; soon_done.append((now + 1000 / screens[0]["maxFPS"], picture))
        soon_done.append((now + 100, picture))
    def send(kind, b):
        if kind == 0: b = bytes(x ^ 0x5A for x in b) + (b"S" * 16 if Dim.sealed else b"")
        Dim.sent.append(struct.pack("<IB", len(b), kind) + b"\0" * 123 + b)

    # what is on show
    def shown(): return u32(Dim.DU + 0x220) & ~15
    def screen(at): return bytes(uc.mem_read(at, 640 * 480 * 4))

    # the system's functions
    def accept():
        def go(): return 0x5002 if Dim.alive else 0xFFFFFFFF
        pause("accept", NEVER, lambda: Dim.alive or Dim.closed, go)
    def select():
        assert u32(arg(1)) == 1 and u32(arg(1) + 4) == 0x5002
        pause("select", now + 200, lambda: Dim.sent or Dim.closed or not Dim.alive, lambda: int(bool(Dim.sent or Dim.closed or not Dim.alive)))
    def recv():
        a, n = arg(1), arg(2)
        def go():
            if not Dim.sent: return 0
            b = Dim.sent[0][:n]; uc.mem_write(a, b); Dim.sent[0] = Dim.sent[0][n:]
            if not Dim.sent[0]: Dim.sent.pop(0)
            return len(b)
        pause("recv", NEVER, lambda: Dim.sent or Dim.closed or not Dim.alive, go)
    def closesocket():
        if arg(0) == 0x5002 or not Dim.alive: Dim.closed = True
        return 0
    def allocate():
        assert files[arg(0)] == "DiPO.exe" and arg(3) == 0x3000 and arg(4) == 0x40
        r, Dim.room_at = Dim.room_at, Dim.room_at + (arg(2) + 0xFFFF & ~0xFFFF); assert Dim.room_at <= Dim.END; return r
    def kernel():
        what, w = arg(1), arg(2)
        if what == 1:
            at, n = u32(w), u32(w + 4); assert at == 0xE6150000 or at == Dim.DU or 0x80000000 <= at and at + n <= 0x81000000 or Share.AT <= at and at + n <= Share.AT + Share.SIZE or Dim.PIECE <= at and at + n <= Dim.PIECE + 0x1000000, "%x is not the display's" % at
            w32(arg(4), at)
        return 1
    def piece():
        if arg(0) == 192: return Share.make()
        Dim.pieces += 1; assert arg(0) == 640 and arg(1) * 2560 >= 2 * 1228800 + 16; return 0x7B000000
    def piece_end():
        if arg(0) == 0x7B000000: Dim.pieces -= 1
        else: del Share.pieces[arg(0) - 0x7B000010]; assert not Share.images or STORY != "leave"
        return 0
    CALLS = {"accept": accept, "select": select, "recv": recv, "closesocket": closesocket, "ioctlsocket": lambda: 0, "VirtualAllocEx": allocate, "FlushInstructionCache": lambda: (Car.flushes.append((arg(1), arg(2))), 1)[1], "VirtualProtectEx": lambda: (w32(arg(4), 0x20), 1)[1], "LoadKernelLibrary": lambda: handle("memory"),
             "KernelLibIoControl": kernel, "NGFX_CreatePixmapSurface": piece, "NGFX_DeletePixmapSurface": piece_end, "?GetCurrent3DRenderAddress@NSurface@@QAAKXZ": lambda: Dim.PIECE if arg(0) == 0x7B000000 else Share.AT + (arg(0) - 0x7B000010) * Share.STEP}


Dim.CALLS = {k: getattr(v, "__func__", v) for k, v in Dim.CALLS.items()}
uc.hook_add(UC_HOOK_CODE, on_call, begin=STUBS, end=STUBS + 0xEFFF)


class Plane:
    """an IHU 3.0's filters and its video plane, as far as core/graph30.h promises: tests/fake_graph30.c. What it is given and shows is noted where the
    stories look for it on a 3.2: Decoder.given, Decoder.freed, drawn"""
    BOX, NONE, READY, PICTURE, FAILED = 0x71000000, 0, 2, 3, 4
    state, opened, place, places, shown, waiting, begun, settings, checked, tidied, ended = 0, [], None, [], 0, 0, False, b"", 0, 0, 0
    due, early, anew = None, [], 0                    # the size that is expected, and what of it came before the filters were joined
    breaks, in_turn = False, False                    # the filters fail once a picture has gone to the thread that draws; the decoder has to wait for each picture
    joins, busy_until, covered, gone, wants_key, alone, deaf = True, 0, False, False, False, False, False      # what the stories set

    def open(*a):
        p = Plane; assert p.state == p.NONE and not p.ended, "it is open"
        if p.covered or now < p.busy_until: return -1
        assert a[0] <= 748 and a[2:] == (0, a[0], 748, 856), "opened for %s" % (a,)
        p.opened.append(a); p.shown, p.waiting, p.begun, p.settings, p.gone, p.state = 0, 0, False, b"", False, p.READY if p.joins else p.FAILED
        assert p.due == a[:2], "opened for %s, and %s is expected" % (a[:2], p.due)
        early, p.early = p.early, []
        if p.joins: [p.take(b) for b in early]
        return int(p.joins)
    def give(at, n, *_):
        p, b = Plane, bytes(uc.mem_read(at, n)); assert p.due, "nothing is expected"
        if p.state == p.NONE or p.old: p.early.append(b)
        else: p.take(b)
        return 0
    old = False                                       # the filters that are there are those of the last stream
    def expect(w, h, *_): p = Plane; p.due, p.early, p.old = (w, h) if w else None, [], p.state != p.NONE; return 0
    def fresh(*_): Plane.anew += 1; return 0
    def take(b):
        p = Plane; kinds = [b[i + 4] & 31 for i in range(len(b) - 4) if b[i:i + 4] == b"\0\0\0\1"]
        assert p.state in (p.READY, p.PICTURE), "nothing is open"
        if not {1, 5} & set(kinds): p.settings += b; return 0
        Decoder.given.append(p.settings + b); p.settings = b""
        p.begun |= 5 in kinds; p.waiting += p.begun; p.show(); return 0
    def show():                                                              # what came before there was a place for it is kept
        p = Plane
        if p.covered and p.state != p.NONE: p.gone = True                                            # it steps aside, and what is made anew begins with a whole picture
        if p.waiting and p.place and not p.deaf and not p.gone: p.shown += p.waiting; p.waiting, p.state = 0, p.PICTURE; drawn["at"] = place_of(*p.place); drawn["n"] = p.shown
    def close(*_):
        p = Plane
        if p.state != p.NONE: p.state, p.gone, p.old = p.NONE, False, False; Decoder.freed += 1; p.at_close = p.place
        return 1
    def put(x, y, w, h, *_): Plane.place = (x, y, w, h) if w else None; Plane.places.append(Plane.place); Plane.show(); return 0
    def tidy(*_): Plane.tidied += 1; return 0
    def check(*_): Plane.checked += 1; return int(STORY == "rejoinoff")
    def end(*_): Plane.ended += 1; Plane.size_then = picture_size(), told(); assert Plane.state == Plane.NONE, "the decoder is still open"; return 1
    CALLS = [open, give, close, lambda *_: Plane.state, lambda *_: Plane.shown, lambda *_: Plane.alone, lambda *_: len(Plane.early) or Plane.waiting, lambda *_: 330 - len(Plane.early), lambda *_: Plane.wants_key or Plane.gone and not Plane.covered, put, tidy, lambda *_: Plane.covered, check, end, expect, fresh, lambda *_: Plane.state == Plane.PICTURE or Plane.breaks, lambda *_: Plane.in_turn]

    def called(_uc, _kind, _at, _size, what, _): w32(Plane.BOX, int(Plane.CALLS[what - 1](*struct.unpack("<6i", uc.mem_read(Plane.BOX + 4, 24)))))


if OLD:
    uc.mem_map(Plane.BOX, 0x1000)
    uc.hook_add(UC_HOOK_MEM_WRITE, Plane.called, begin=Plane.BOX + 28, end=Plane.BOX + 28)


def decode(d_):
    global out_at
    while d_.state == 3 and d_.inputs and d_.free_out and now >= d_.ready:
        d_.ready = now + d_.delay
        d, b = d_.inputs.pop(0)
        d_.given.append(d)
        pending.append((u32(d_.cb + 4), (d_.comp, 0, b)))
        if d_.deaf: continue
        stamp = u32(b + 0x38), u32(b + 0x3C)
        if d_.sorts:                                                        # as in the car: each comes out when the next has come
            stamp, d_.kept = d_.kept, stamp
            if not stamp: continue
        out, p = d_.free_out.pop(0), d_.ports[1]
        for i in range(0, p[14] * p[13], p[14] * 100): uc.mem_write(u32(out + 8) + i, b"\x51" * 8)
        uc.mem_write(u32(out + 8) + p[14] * p[15], b"\xC0" * 8)
        for at in (0, p[14] * p[15]): uc.mem_write(u32(out + 8) + at + p[14] * 3, bytes((7 * i + d_.made) % 251 for i in range(p[14])))      # a row of its own in each picture
        w32(out + 0x10, p[14] * p[15] * 3 // 2); w32(out + 0x38, *stamp); w32(out + 0x40, 0x10); d_.made += 1
        pending.append((u32(d_.cb + 8), (d_.comp, 0, out))); out_at = now


# ---- Qt's side of the signals: the slot is found by name in the program's hand-written meta-object, as Qt does it ----
SCRATCH = alloc(256)


def emit(signal, *values):
    receiver, slot, _how = links[signal]
    meta = call(u32(u32(receiver)), receiver)
    strings, data = u32(meta + 4), u32(meta + 8)
    text = lambda i: bytes(uc.mem_read(strings + 16 * i + i32(strings + 16 * i + 12), i32(strings + 16 * i + 4))).decode()
    ids = {text(u32(data + 4 * (u32(data + 20) + 5 * i))) + "()": i for i in range(u32(data + 16))}
    w32(SCRATCH, 0, *[SCRATCH + 64 + 4 * i for i in range(len(values))])
    if values: w32(SCRATCH + 64, *values)
    call(u32(meta + 12), receiver, 0, ids[slot], SCRATCH)


def advance(ms):
    """lets the unit run for this long"""
    global now, updates, came
    end = now + ms
    while True:
        decode(Decoder)
        Car.round()
        for x in sorted((x for x in soon_done if x[0] <= now), key=lambda x: x[0]): soon_done.remove(x); x[1]()
        while pending: fn, a = pending.pop(0); threads.append(Thread(fn, a, "callback"))
        while born: fn, a, h = born.pop(0); threads.append(Thread(fn, (a,), "thread at %x" % fn)); threads[-1].handle = h
        ran = False
        for t in list(threads):
            if t in threads and (t.wake <= now or (t.on and t.on())):
                then, t.on, t.then = t.then, None, None
                run(t, then() if then else None); ran = True
        for i, t in list(timers.items()):
            if t[1] <= now: t[1] = now + t[0]; w32(SCRATCH + 128, i); call(u32(u32(t[2]) + 24), t[2], SCRATCH + 128)
        while came: came -= 1; emit("came()")
        if updates: updates = 0; emit("afterRendering()"); emit("frameSwapped()")
        if ran and any(t.wake <= now or (t.on and t.on()) for t in threads) or born or pending: continue
        if now >= end: return
        soon = [end] + [t.wake for t in threads if t.wake > now] + [t[1] for t in timers.values() if t[1] > now] + [x[0] for x in soon_done]
        soon += [Decoder.ready] * (Decoder.ready > now)
        now = max(now + .01, min(soon))


def until(what, ms=20000):
    end = now + ms
    while now < end and not what(): advance(50)
    return bool(what())


def place(state):
    global layout
    layout = {2: (0, 0, 0, 0, 0, 0, 2), 3: (8, 320, 748, 576, 8, 499, 3), 4: (10, 56, 748, 856, 10, 56, 4)}[state]
    emit("notifyWillSetWidgetState()"); advance(100); emit("notifyDidSetWidgetState()")


def the_log():
    d = real(HOME + "data\\out")
    return "".join(open(os.path.join(d, f), encoding="latin-1", newline="").read() for f in sorted(os.listdir(d)) if re.match(r"view-\d+\.log", f))


fails = []


def check(what, ok, detail=""):
    print(("ok    " if ok else "FAILED") + " " + what + ("" if ok else "   " + str(detail)))
    if not ok: fails.append(what)


def start(before=lambda: None, arguments=""):
    global gui, layout
    os.makedirs(real("\\HDD7\\Qt"));
    for old in ("SD2#APL#DiPO.exe", "programs.txt", "copy-0001.log"): put(HOME + "data\\out\\" + old, b"old")
    layout = (8, 320, 748, 576, 8, 499, 3)
    cmd = alloc(256 + 2 * len(arguments)); wput(cmd, '0x00000004 %s "" "" 0:3:1:0:0x0a:2' % APP_ID + arguments)
    Car.begin(); before()
    gui = Thread(base + entry, (1, 0, cmd), "first thread")
    check(EXE + " starts", run(gui) == "exec")
    advance(3500)


press = lambda what, value: emit("command(int,int)", what, value)
now_is = lambda *names: tuple(props.get(n) for n in names)
place_of = lambda x, y, w, h: (x, 1024 - y - h, w, h)              # OpenGL counts from the bottom
picture_size = lambda: struct.unpack_from("<6I", Car.mem, Car.CLIENT + 0x160)
told = lambda: struct.unpack_from("<4I", Car.mem, Car.TOLD + 0x18)      # what each further iPhone gets


def connected(first_size=True):
    """full view, and an iPhone connected; first_size False: before the app was started"""
    start(before=(lambda: None) if first_size else Car.connect); place(4); advance(900)
    if first_size: check("the size is set", now_is("car", "size") == (1, 2) and picture_size() == Car.OURS, (props, picture_size())); Car.connect(); advance(1200)


def live(where=(10, 56, 748, 856)):
    drawn.pop("at", None); emit("fullScreenAsked()"); press(2, 1); advance(250)
    check("the page says that it asks", props["live"] == 1, props)
    check("the picture comes, in its place", until(lambda: "at" in drawn, 5000) and drawn["at"] == place_of(*where) and now_is("live", "pictureHeight") == (2, where[3]), (drawn, props))


def end_it(): timers.clear(); threads.append(gui); gui.wake, gui.then = now, lambda: 0; advance(3000)


def plane():
    """the whole way on an IHU 3.0"""
    connected()
    check("shown on the page: size and iPhone, and that the picture is under it", now_is("car", "size", "live", "under") == (2, 2, 0, 1), props)
    check("what a run that died may have left on the display is looked after, once", Plane.checked == 1, Plane.checked)
    check("nothing is said to the unit unasked", not Car.says and not Car.relaxed and not any(a < 0x200000 for a, n in Car.written), (Car.says, Car.written))
    live(); advance(20000)
    check("the car allowed the phone to take the screen, then is told once that CarPlay is on it; its menu is not asked to switch", Car.relaxed == 1 and Car.says == [3] and not Car.asked_menu, (Car.relaxed, Car.says, Car.asked_menu))
    check("and still knows what the menu itself said", Car.get(Car.STATUS) == Car.OTHER)
    check("the filters are joined once, for the picture as it is", Plane.opened == [(748, 856, 0, 748, 748, 856)], Plane.opened)
    check("the picture has its place before the page says that it is there", [x for x in Plane.places if x] == [(10, 56, 748, 856)], Plane.places)
    check("the unit's player gets none of the large pictures, and goes on waiting", Car.played == 0 and Car.player == "waits" and Car.lost == 0, (Car.played, Car.player, Car.lost))
    n = len(Decoder.given)
    check("every picture reaches the filters, whole and in order, also over the end of the ring", n > 550 and Decoder.given == Car.sent[:n] and len(Car.sent) - n < 4, (n, len(Car.sent)))
    check("60 a second", all(int(x) in range(57, 62) for x in re.findall(r"a second: (\d+) came, (\d+) decoded, (\d+) drawn", the_log())[-1]), re.findall(r"\[speed\].*", the_log()))
    check("OpenGL draws nothing of it, and OpenMAX is not asked for", not work["gl"] and Decoder.comp == 0 and "libomxr" not in the_log(), (work, Decoder.comp))
    area = (10, 56, 748, 856)
    check("touches are taken where the picture is", struct.unpack_from("<4I", Car.mem, Car.INPUT + 0xC) == area == struct.unpack_from("<4I", Car.mem, Car.THREAD + 0xF0))
    check("a tap", tap())
    place(3); advance(1500)
    check("away from full view the picture goes, and the car takes the screen back", Plane.place is None and Car.says == [3, Car.OTHER] and Car.get(Car.SCREEN + 0x1C) == 0 and not Car.stream and Car.get(Car.STATUS) == Car.OTHER, (Plane.place, Car.says))
    check("the touches' place is as before, and the filters are let go", struct.unpack_from("<4I", Car.mem, Car.INPUT + 0xC) == (10, 424, 748, 480) and Decoder.freed == 1 and now_is("live", "pictureHeight") == (0, 0), props)
    place(4); check("back in full view it goes on by itself", until(lambda: props["live"] == 2, 5000) and Car.says == [3, Car.OTHER, 3] and len(Plane.opened) == 2)
    advance(1000); end_it()
    check("the app ends: the screen and the display are the car's again before the program is gone", Car.says[-1] == Car.OTHER and Plane.ended == 1 and Plane.place is None and Decoder.freed == 2 and "exit 0" in the_log(), (Car.says, Plane.ended, Plane.place, Decoder.freed))
    Car.unplug(); advance(600); check("the unit's player was let go", Car.player == "none")


def covered():
    """the display goes to something else, the camera for one, and the menu says nothing of it"""
    connected(); live(); advance(1000)
    n, freed = len(Car.says), Decoder.freed; Plane.covered = True; advance(25000)
    check("the menu and the phone are left alone, however long it takes", len(Car.says) == n and len(Plane.opened) == 1 and Decoder.freed == freed and props["live"] == 2 and Car.get(Car.STATUS) == Car.OTHER, (Car.says[n:], Plane.opened, props))
    Plane.covered = False
    check("it is over: the filters are let go", until(lambda: Decoder.freed == freed + 1, 3000), Decoder.freed)
    check("and with new ones CarPlay is back by itself", until(lambda: len(Plane.opened) == 2 and props["live"] == 2, 8000), (props, Car.says[n:]))
    check("what may have been left on the display is looked after", Plane.tidied > 100)


def camerastream():
    """the camera is on, and the iPhone goes on sending, whole pictures too"""
    connected(); live(); advance(1000); n, sent = len(Plane.opened), len(Car.sent); Car.put(Car.STATUS, 0)
    for _ in range(12): Car.whole = True; advance(250)
    check("no filters are opened beside the camera", len(Car.sent) > sent + 60 and len(Plane.opened) == n and Plane.state == Plane.NONE and Plane.place is None, (len(Car.sent) - sent, Plane.opened))
    Car.menu(Car.OTHER); check("after it CarPlay is back", until(lambda: len(Plane.opened) == n + 1 and props["live"] == 2, 8000), props)


def cameratwice():
    """the camera comes on once more, at every moment around the one when CarPlay is asked for again"""
    connected(); live(); bad = []
    for ms in range(480, 580, 4):
        Car.menu(0); advance(300); Car.menu(Car.OTHER); advance(ms); Car.menu(0); n = len(Plane.opened); advance(400)
        if Plane.place or len(Plane.opened) > n or not Car.knows(): bad.append((ms, "beside the camera", Plane.place, Car.get(Car.STATUS)))
        Car.menu(Car.OTHER)
        if not until(lambda: props["live"] == 2, 6000): bad.append((ms, "CarPlay does not come back", props["live"])); live()
    check("no picture is up beside it, and CarPlay always comes back by itself", not bad, bad)


def camerafirst():
    """the camera's word reaches DiPO.exe right before one of the app's, which wipes it out: at each of the four moments when that can be"""
    connected()
    for moment, when in (("poked", "after the app has made it news that something else is on the screen"), (Car.OTHER, "together with the app's word for that"),
                         ("asked", "after the phone is to be asked"), (3, "together with the app's word that CarPlay is on the screen")):
        if OLD and moment == Car.OTHER: continue                    # DiPO.exe is then as if there had been no camera, so it cannot be seen. While the queue shows the last word only a moment between two instructions is left for that
        press(2, 1); Car.unplug(); advance(1500); Car.connect(); Car.camera_at, n = moment, len(Plane.opened); advance(4000)
        check(when + ": no picture is opened beside the camera", Car.camera_at is None and len(Plane.opened) == n and Plane.place is None, (Car.camera_at, Plane.opened[n:], Plane.place))
        if moment == Car.OTHER: check("that it is on is lost, so the app has stopped asking", props["live"] == -2, props); press(2, 1); advance(100)
        else: check("DiPO.exe still knows that it is on, and the unit's own page has not come", Car.knows() and not Car.asked_menu, (Car.get(Car.STATUS), Car.asked_menu))
        Car.menu(Car.OTHER); check("after it CarPlay comes", until(lambda: len(Plane.opened) == n + 1 and props["live"] == 2, 9000), props)


def camerarace():
    """the camera comes on at every moment around the one when a new iPhone is asked for its screen"""
    connected(); bad, noted = [], 0
    for ms in list(range(1200, 1700, 25)) + list(range(1290, 1310, 3)):
        press(2, 1); Car.unplug(); advance(1500); Car.connect(); advance(ms); Car.menu(0); n = len(Plane.opened); advance(1500)
        knows = Car.knows(); noted += knows
        if Plane.place or len(Plane.opened) > n or not (knows or props["live"] == -2): bad.append((ms, Car.get(Car.STATUS), Plane.place, props["live"]))
        Car.menu(Car.OTHER)
        if knows and not until(lambda: props["live"] == 2, 6000): bad.append((ms, "CarPlay does not come back", props["live"]))
    check("no picture is opened beside it, and either DiPO.exe still knows of the camera and CarPlay comes by itself after it, or the app has stopped asking", not bad, bad)
    check("nearly always the first", noted >= 24, noted)


def coveredlong():
    """the menu says that the camera is over, and the display is not given back yet"""
    connected(); live(); advance(1000)
    n = len(Car.says); Car.menu(0); Plane.covered = True; advance(3000); Car.menu(Car.OTHER); advance(6000)
    check("nothing is asked and nothing is opened, whatever the menu says", len(Car.says) == n and len(Plane.opened) == 1 and props["live"] == 1, (Car.says[n:], props))
    Plane.covered = False
    check("the display is given back: CarPlay comes by itself", until(lambda: len(Plane.opened) == 2 and props["live"] == 2, 8000) and Car.says[n:] == [3], (props, Car.says[n:]))


def notjoined():
    Plane.joins = False; connected(); press(2, 1)
    check("the filters do not join: said on the page, and not tried again by itself", until(lambda: props["live"] == -4, 8000) and len(Plane.opened) == 1, (props, Plane.opened)); advance(9000)
    check("the car has its screen back, and nothing stays open", Car.says == [3, Car.OTHER] and Car.get(Car.SCREEN + 0x1C) == 0 and Plane.state == Plane.NONE and len(Plane.opened) == 1, (Car.says, Plane.state))
    Plane.joins = True; live()


def nokey():
    connected(); live(); advance(2000); n = len(Car.says); Plane.wants_key = True; Plane.deaf = True
    check("the renderer waits for a whole picture: the phone is asked again, as it sends one only at the start", until(lambda: len(Car.says) > n, 3000) and Car.says[n:n + 2] == [Car.OTHER, 3][:len(Car.says) - n], Car.says)
    Plane.wants_key = Plane.deaf = False; check("and it is back", until(lambda: props["live"] == 2 and len(Plane.opened) == 2, 6000), props)


def opening():
    connected(); Plane.busy_until = now + 5000; press(2, 1); advance(4000)
    check("a picture of the car's own is up: what comes meanwhile waits", not Plane.opened and props["live"] == 1 and len(Car.says) == 1 and Car.lost == 0, (Plane.opened, props, Car.says, Car.lost))
    check("then nothing is missing", until(lambda: props["live"] == 2, 6000) and Decoder.given == Car.sent[:len(Decoder.given)] and Car.says == [3], (props, len(Decoder.given), Car.says))


def playerless():
    """the unit's own player has been ended for our picture, and pictures of its own size come"""
    Plane.alone = True; Car.plays = False; connected(first_size=False); live((10, 56 + 188, 748, 480)); before = Car.lost; advance(9000)
    check("the ring is emptied before it is full: the phone's stream never waits", Car.lost == before == 0 and Decoder.given == Car.sent[:len(Decoder.given)] and len(Decoder.given) > 280, (before, Car.lost, len(Decoder.given)))


def nextphone():
    start(before=lambda: (Car.connect(), Car.unplug())); place(4); press(1, 1); advance(900)
    check("an iPhone was there and went before the app was started: the size is set all the same", told() == Car.OURS[:4] and picture_size() == Car.OURS, (told(), picture_size()))
    press(2, 1)
    for i in range(3):
        if i: Car.unplug(); advance(1500)
        Car.connect(); check("it gets the full size, and is shown", Car.size == (748, 856) and until(lambda: props["live"] == 2 and props["pictureHeight"] == 856, 6000), (Car.size, props))
    end_it(); check("the page is ended: the next iPhone gets the car's own size", picture_size() == Car.UNIT and told() == Car.UNIT[:4], (picture_size(), told()))


def away():
    """the app is closed while no iPhone is there: the next one must not be told our size, which the unit's own player cannot show"""
    start(before=Car.connect); place(4); advance(900); press(1, 1); advance(500)
    check("the next iPhone is to get the full size", told() == Car.OURS[:4], told())
    Car.unplug(); Car.put(Car.AT_CLIENT, 0); advance(1500); end_it()      # not even a client
    check("closed without an iPhone: the car's own size is noted again", told() == Car.UNIT[:4], told())


def strange():
    start(before=lambda: (Car.connect(), struct.pack_into("<4I", Car.mem, Car.TOLD + 0x18, 960, 540, 1, 2))); place(4); advance(900); press(1, 1); advance(900)
    check("what iPhones are told is not a size we know: nothing is written, and the page does not promise the full size", told() == (960, 540, 1, 2) and picture_size() == Car.UNIT and props["size"] == 0, (told(), picture_size(), props["size"]))


def handed():
    connected(); live(); Car.put(Car.SCREEN + 0x1C, 2); place(2); advance(1500)      # a 3.0 has 2 for the phone too
    check("the screen is given back however the phone has it", Car.says == [3, Car.OTHER] and Car.get(Car.SCREEN + 0x1C) == 0, Car.says)


def nolist():
    start(before=lambda: Car.put(Car.IN_LIBRARY, 0x7FFF0000)); place(4); advance(900); Car.connect(); advance(1200); live()
    check("a list out of reach is said, and the first iPhone still gets the full size", Car.size == (748, 856) and "cannot be read (7fff0000" in the_log())


def toolate():
    connected(); Car.slow = 4000; press(2, 1)
    check("DiPO.exe is late when the phone is to be allowed: it is not asked, as it would refuse", until(lambda: props["live"] == -2, 8000) and not Car.asked_phone and not Car.asked_menu, (props, Car.asked_phone))
    advance(5000); check("the car has the screen, and the menu's word is as it was", Car.get(Car.SCREEN + 0x1C) == 0 and Car.get(Car.STATUS) == Car.OTHER)
    live(); place(3); advance(1500); Car.never = True; Car.put(Car.SCREEN + 8, 3, 500, 0, 0, 500)      # as a refusal leaves it
    place(4); check("after a refusal the phone is allowed again", until(lambda: props["live"] == 2, 5000), props)


def slow():
    connected(); live(); advance(1500); Car.slow = 4000; place(3); advance(12000)
    check("DiPO.exe is late when the screen is given back: it is given back all the same", Car.get(Car.SCREEN + 0x1C) == 0 and not Car.stream, (Car.get(Car.SCREEN + 0x1C), Car.get(Car.STATUS), Car.stream))


def menu_interrupts(at, when):
    """the menu says "camera" right after we have said `at`"""
    said = Car.said
    def both(v):
        said(v)
        if v == at and Car.said is both: Car.said = said; said(0)
    Car.said = both; when()


def race():
    connected(); live(); advance(1500); menu_interrupts(Car.OTHER, lambda: place(2)); advance(5000)
    check("the camera comes just as the screen is given back: the menu's word stays", Car.get(Car.STATUS) == 0 and Car.get(Car.SCREEN + 0x1C) in (1, 2), (Car.get(Car.STATUS), Car.says))


def race2():
    connected(); menu_interrupts(Car.OTHER if OLD else 3, lambda: press(2, 1)); advance(5000)
    check("the camera comes just as the phone is to be asked: CarPlay does not come over it", Car.get(Car.STATUS) == 3 and Car.get(Car.SCREEN + 0x1C) in (1, 2) and not (OLD and Car.asked_phone) and props["live"] == 1, (Car.get(Car.STATUS), props))
    n = len(Car.says); Car.menu(Car.OTHER); check("after it CarPlay comes by itself", until(lambda: props["live"] == 2, 5000) and Car.says[n:] == [3], (props, Car.says[n:]))


def there_before(**what):
    """an iPhone was connected before the app was opened"""
    for k, v in what.items(): setattr(Car, k, v)
    start(before=lambda: (Car.has_code(), Car.connect())); place(4); press(2, 1)


def as_it_was(): return Car.get(Car.KEY) == Car.BUTTON and not os.path.exists(real(HOME + "data\\rejoin-try"))


def full_now(ms=20000): return until(lambda: now_is("size", "live", "pictureHeight") == (2, 2, 856), ms)


def closes():
    end_it(); advance(13000)
    check("the page is ended: all is as it was", "exit 0" in the_log() and picture_size() == Car.UNIT and told() == Car.UNIT[:4] and as_it_was() and u32(Car.QUEUE + 16) == 0, (picture_size(), told(), the_log()[-300:]))


def rejoin():
    there_before()
    check("the page says that the iPhone connects once more", until(lambda: props["live"] == 3, 3000), props)
    check("without a cable it gets the full size, and is shown", full_now() and Car.size == (748, 856) and drawn["at"] == place_of(10, 56, 748, 856), (Car.size, props, Car.lib))
    check("its session was ended once and begun once", Car.lib == ["stop", "start"], Car.lib)
    check("DiPO.exe was waiting for the iPhone when it came", Car.notes == [2], Car.notes)
    check("DiPO.exe's pointer leads to the keys again, and no mark is left", as_it_was(), hex(Car.get(Car.KEY)))
    advance(250); check("touches count for the full size", picture_size() == Car.OURS and tap(), picture_size())
    advance(20000); check("and not again", Car.lib == ["stop", "start"] and props["live"] == 2, Car.lib)
    Car.unplug(); advance(1500); Car.connect(); check("a cable still does it too", full_now(8000) and Car.lib == ["stop", "start"], props)
    closes()


def rejoinpause():
    """the phone needs a pause between two sessions"""
    there_before(); check("three and a half seconds", full_now() and Car.lib == ["stop", "start"] and 3500 <= Car.pauses[0] < 4100, (props, Car.lib, Car.pauses)); closes()


def rejoinsilent():
    there_before(needs_ms=1e9)
    check("it is back and never answers: the page says that it has to be unplugged", until(lambda: props["live"] == -5, 30000) and Car.lib == ["stop", "start"], (props, Car.lib))
    advance(30000); check("nothing more is tried", len(Car.lib) == 2 and props["live"] == -5, (props, Car.lib))
    Car.phone_sends = True; Car.unplug(); advance(1500); Car.connect(); advance(500); press(2, 1); check("with the cable it opens in full", full_now(9000) and len(Car.lib) == 2, (props, Car.lib))
    end_it(); check("closed after that: this phone is well again", os.path.exists(real(HOME + "data\\full-phone")))


def rejoinmutekept():
    """a phone that does not answer is not one to come back to"""
    there_before(needs_ms=1e9); until(lambda: props["live"] == -5, 70000); end_it()
    check("a phone that does not answer is not kept in mind", not os.path.exists(real(HOME + "data\\full-phone")))


def begins_again(*more):
    """the phone begins more than one session after it is back: more is when, and how long it is away then; 0: it is only told anew, "never" among it"""
    there_before(once_more=list(more)); check("it is shown in full", full_now(30000) and Car.lib == ["stop", "start"] and not Car.asked_menu and not Car.once_more, (props, Car.lib, Car.asked_menu, Car.once_more))
    advance(6000); check("and stays", props["live"] == 2 and Car.stream, props); closes()


def rejoinagain(): begins_again((2300, 0), (690, 2200))             # as in a car
def rejoinagain2(): begins_again((2150, 0))                         # between the app's two words
def rejoinagain3(): begins_again((2700, 2200))                      # right after it was asked
def rejoinagain4():
    begins_again(*[(k, 0) for k in (2150, 520, 520, 520)]); check("it was not asked before it may", len(Car.asked_phone) == 1, Car.asked_phone)
def rejoinagain5(): begins_again((2448, 2200))                      # gone in the milliseconds before and after "CarPlay" is said: that is not the camera
def rejoinagain6(): begins_again((2452, 2200))
def rejoinagain7(): begins_again((2445, 0))                         # it may no more when it is asked, and says no: it is asked again


def rejoincall():
    begin = Car.begin; Car.begin = lambda: (begin(), Car.put(Car.CALLS + 0x224, 0x101C))      # one in the list
    there_before(); check("during a call it opens small, and the call is left alone", until(lambda: now_is("live", "pictureHeight") == (2, 480), 9000) and not Car.lib, (props, Car.lib))
    advance(5000); check("as long as it lasts", not Car.lib)
    Car.put(Car.CALLS + 0x224, 0x1000); check("after it the iPhone gets the full size", full_now() and Car.lib == ["stop", "start"], (props, Car.lib))


def rejoinlost():
    there_before(returns=False)
    check("the iPhone does not come back, and DiPO.exe gives it up: said", until(lambda: props["live"] == -5, 19000) and as_it_was() and Car.get(Car.SESSION) == 5, props)
    advance(9000); check("and nothing more is tried", Car.lib == ["stop", "start"], Car.lib)
    Car.unplug(); advance(1500); Car.connect(); check("with the cable it has the full size, and opens by itself", full_now(8000) and Car.size == (748, 856), (Car.size, props))


def rejoinself():
    there_before(by_itself=True); check("the car begins the next session itself: ours is not needed", full_now() and Car.lib == ["stop"], (Car.lib, props))


def rejoinpulled():
    there_before(stop_ms=3000); until(lambda: Car.lib == ["stop"], 5000); advance(300); Car.unplug(); advance(4000)
    check("the cable is pulled meanwhile: it is left at that", Car.lib == ["stop"] and as_it_was() and Car.get(Car.SESSION) == 1, (Car.lib, Car.get(Car.SESSION)))
    Car.connect(); check("and the iPhone opens in full when it is back", full_now(9000), props)


def rejoinend():
    there_before(stop_ms=15000); until(lambda: Car.lib == ["stop"], 5000); advance(100); end_it()      # longer than carplay_end() waits otherwise
    check("the program ends only when that session has begun", until(lambda: "exit 0" in the_log(), 30000) and 0 < the_log().find("next session is to begin") < the_log().find("exit 0"), the_log()[-600:])
    check("and all is as it was by then", picture_size() == Car.UNIT and told() == Car.UNIT[:4] and as_it_was() and u32(Car.QUEUE + 16) == 0, (picture_size(), told())); advance(4000)
    check("closed meanwhile: the iPhone has a session again, with the car's own size", Car.lib == ["stop", "start"] and Car.phone() and Car.size == (748, 480) and Car.at_start == [480], (Car.lib, Car.size, Car.at_start))


def rejoinyank():
    there_before(); until(lambda: "gone meanwhile" in the_log(), 9000); advance(6000)
    check("the cable is pulled right before the next session is to begin: DiPO.exe still knows that there is no iPhone", Car.get(Car.SESSION) == 1 and Car.lib == ["stop"] and as_it_was(), (Car.get(Car.SESSION), Car.lib))
    Car.connect(); check("and the iPhone opens in full when it is back", full_now(9000), props)


def rejoinlate():
    there_before(deaf_to_start=1); check("DiPO.exe misses the first word to begin: it is said once more", full_now(30000) and Car.lib == ["stop", "start"] and Car.notes == [2], (Car.lib, Car.notes, props))


def rejoinjam():
    """the menu has the queue for a long time just as the session is to end"""
    def taken(): Car.answers = False; w32(Car.QUEUE + 16, 2)
    start(before=lambda: (Car.has_code(), Car.connect())); place(4); taken(); press(2, 1); led = set()
    for i in range(36): advance(50); led.add((Car.get(Car.KEY), Car.get(Car.SESSION)))
    check("as long as the queue is not ours nothing is changed in DiPO.exe: the car's own keys work as always", led <= {(Car.BUTTON, 2), (Car.BUTTON, 4)} and not Car.lib and "session is to end" in the_log(), (led, Car.lib))
    w32(Car.QUEUE + 16, 0); Car.answers = True
    check("and then all goes its way", full_now(30000) and Car.lib == ["stop", "start"] and as_it_was(), (Car.lib, props))


def rejointired():
    there_before(stop_ms=60000); check("a session that does not end is given up", until(lambda: props["live"] == -5, 40000) and Car.lib == ["stop"] and as_it_was(), (props, Car.lib))
    advance(3000); press(2, 1); advance(1000); check("the page goes on saying what to do, also after a tap", props["live"] == -5 and not Car.says, (props, Car.says))
    advance(40000); check("later as well", Car.lib == ["stop"] and not Car.says, (Car.lib, Car.says))
    n = work["looks"]; advance(1000); n = work["looks"] - n; check("and DiPO.exe is not looked at more often than while waiting", n < 1000, n)      # one look is some 25 reads
    Car.unplug(); advance(1500); Car.connect(); check("with the cable it opens in full", full_now(9000), props)


def rejoinmark():
    put(HOME + "data\\rejoin-try"); there_before()
    check("the app ended in the middle of it: this time the iPhone is left as it is, and shown small", until(lambda: now_is("live", "pictureHeight") == (2, 480), 9000) and not Car.lib, (Car.lib, props))
    check("but only this once", not os.path.exists(real(HOME + "data\\rejoin-try")))


def rejoinmend():
    begin = Car.begin; Car.begin = lambda: (begin(), Car.put(Car.KEY, Car.STOP)); there_before()
    check("the app ended while DiPO.exe's pointer led to the stop: it is put right first", until(lambda: Car.get(Car.KEY) == Car.BUTTON, 200) and not Car.lib, hex(Car.get(Car.KEY)))
    check("and all works", full_now(), props)


def rejoinmend2():
    """the app ended while the pointer led to the start: DiPO.exe's note says that an iPhone is there, and there is none"""
    begin = Car.begin; Car.begin = lambda: (begin(), Car.put(Car.KEY, Car.START), Car.put(Car.SESSION, 4)); start(); place(4)
    check("both are put right", until(lambda: Car.get(Car.KEY) == Car.BUTTON, 200) and Car.get(Car.SESSION) == 2 and not Car.lib, (hex(Car.get(Car.KEY)), Car.get(Car.SESSION)))


KEPT = "this iPhone still has the full size"

def stillfull():
    """the app was closed and is opened again, while the iPhone stayed connected with the full size"""
    put(HOME + "data\\full-phone", struct.pack("<2I", Car.ID, Car.TOLD)); size = Car.phone_takes
    Car.phone_takes = lambda: (setattr(Car, "size", (748, 856)), size())
    there_before(); check("it is shown at once, without connecting anew", full_now(9000) and KEPT in the_log() and not Car.lib and picture_size() == Car.OURS, (Car.lib, props))
    closes(); check("and noted again", open(real(HOME + "data\\full-phone"), "rb").read() == struct.pack("<2I", Car.ID, Car.TOLD))


def notfull():
    put(HOME + "data\\full-phone", struct.pack("<2I", Car.ID, Car.TOLD)); there_before()
    check("the note was wrong: its picture shows it, and it connects once more", full_now() and KEPT in the_log() and Car.lib == ["stop", "start"], (Car.lib, props))


def ended_and_jammed(ms):
    """the menu has the queue for that long, from the moment on when the iPhone's session has ended"""
    there_before(); until(lambda: Car.lib == ["stop"], 5000); Car.answers = False; w32(Car.QUEUE + 16, 2); advance(ms)
    check("nothing is changed in DiPO.exe meanwhile", as_it_was_led() and Car.lib == ["stop"], (Car.get(Car.KEY), Car.lib))
    w32(Car.QUEUE + 16, 0); Car.answers = True


def as_it_was_led(): return Car.get(Car.KEY) == Car.BUTTON and Car.get(Car.SESSION) != 4


def beginjam():
    ended_and_jammed(6000); check("the menu had the queue for six seconds in between: the next session begins all the same", full_now(20000) and Car.lib == ["stop", "start"], (Car.lib, props))


def beginlost():
    ended_and_jammed(30000); advance(3000)
    check("for half a minute: it is said that the iPhone has to be connected again", props["live"] == -5 and "does not count" not in the_log(), props)
    Car.unplug(); advance(1500); Car.connect(); check("and that helps", full_now(12000), props)


def crossed():
    """the menu says something just as the queue is ours"""
    said, heard = Car.said, []; Car.said = lambda v: (heard.append((v, len(Car.lib))), said(v)); Car.crossed = True; there_before()
    check("its word is not lost, and the iPhone gets the full size", full_now(20000) and not Car.crossed and Car.lib == ["stop", "start"] and heard[0][1] == 0, (heard, Car.lib, props))


def rejoinendjam():
    """the app is closed when the iPhone's session has ended. The menu has the queue for a while then, and DiPO.exe misses two words: longer than carplay_end() waits otherwise"""
    there_before(deaf_to_start=2); until(lambda: Car.lib == ["stop"], 5000); Car.answers = False; w32(Car.QUEUE + 16, 2); advance(700); end_it()
    advance(5000); w32(Car.QUEUE + 16, 0); Car.answers = True
    check("the app ends, and the iPhone has a session again by then", until(lambda: "exit 0" in the_log(), 40000) and Car.lib == ["stop", "start"], (Car.lib, the_log()[-600:]))
    check("and only when the car has its own size back", Plane.size_then == (Car.UNIT, Car.UNIT[:4]) and as_it_was_led(), (Plane.size_then, picture_size(), told()))


def drawn_marks(): return sorted(f for f in os.listdir(real(HOME + "data")) if f.startswith("draw-"))
def rate_told(): return Car.get(Car.TOLD + 0x10), picture_size()[5]


def drawnwell():
    """60 a second and a thread that draws, on an IHU 3.0: tried first, and then so for good"""
    connected(); check("60 a second are asked for", rate_told() == (60, 60), rate_told()); live()
    check("while it is not known to go well there is a mark", drawn_marks() == ["draw-try"], drawn_marks()); advance(25000)
    check("after a while it is", drawn_marks() == ["draw-ok"], drawn_marks()); end_it(); check("and stays", drawn_marks() == ["draw-ok"], drawn_marks())


def drawncut():
    """the last run ended in the trial"""
    put(HOME + "data\\draw-try"); start(); place(4); advance(900); Car.connect(); advance(1200)
    check("this one does without: 30 a second", rate_told() == (30, 30) and drawn_marks() == ["draw-try-2"], (rate_told(), drawn_marks()))
    live(); advance(25000); check("and that is not taken for a success", drawn_marks() == ["draw-try-2"], drawn_marks())


def given_up_for(why):
    check(why + ": given up for good", until(lambda: "draw-old" in drawn_marks(), 60000) and drawn_marks() == ["draw-old"], drawn_marks()); advance(500)
    check("the next iPhone is asked for 30", rate_told() == (30, 30), rate_told())


def drawnturn(): connected(); live(); Plane.in_turn = True; given_up_for("the decoder has to wait for each picture"); check("CarPlay goes on", props["live"] == 2, props)
def drawnpile():
    connected(); live(); advance(25000); check("it had gone well", drawn_marks() == ["draw-ok"], drawn_marks())
    Plane.CALLS[6] = lambda *_: 15; given_up_for("the pictures pile up"); check("CarPlay goes on", props["live"] == 2, props)
def drawnfails(): connected(); live(); Plane.breaks, Plane.state = True, Plane.FAILED; given_up_for("the filters fail soon")


def drawnslower():
    """an earlier version of the app was open, and has asked for 30"""
    start(before=lambda: Car.put(Car.CLIENT + 0x160, 748, 856, 134, 153, 8, 30)); place(4); advance(900)
    check("now it is 60", now_is("car", "size") == (1, 2) and picture_size() == Car.OURS, (props, picture_size())); Car.connect(); advance(1200); live()


def otherphone():
    """the note is about another connection"""
    put(HOME + "data\\full-phone", struct.pack("<2I", Car.ID, Car.TOLD + 0x100)); there_before()
    check("it is not taken for this one's: the iPhone connects once more", full_now() and KEPT not in the_log() and Car.lib == ["stop", "start"], (Car.lib, props))


def stays_small(why):
    check(why + ": the iPhone is shown small", until(lambda: now_is("live", "pictureHeight") == (2, 480), 9000), props); advance(5000)
    check("and nothing was written for a reconnect", not Car.lib and not any(a in (Car.KEY, Car.SESSION) for a, _ in Car.written), Car.lib)


def rejoinoff():
    there_before(); stays_small("the app has not asked for it")


def rejoinother():
    begin = Car.begin; Car.begin = lambda: (begin(), Car.put(Car.KEY, Car.BUTTON + 4)); there_before()
    stays_small("DiPO.exe's pointer leads somewhere else than in the programs that were read"); check("and still does", Car.get(Car.KEY) == Car.BUTTON + 4)


def rejoinonce():
    size = Car.phone_takes; Car.phone_takes = lambda: (setattr(Car, "size", (748, 480)), size())
    there_before(); check("the iPhone comes back small all the same", until(lambda: Car.lib == ["stop", "start"], 9000) and until(lambda: now_is("live", "pictureHeight") == (2, 480), 15000), (Car.lib, props))
    advance(15000); check("it is shown like that, and not sent away again", Car.lib == ["stop", "start"] and now_is("live", "pictureHeight") == (2, 480) and as_it_was(), (Car.lib, props))


def rejoinring():
    """a call that the iPhone's list does not have, only the menu"""
    start(before=lambda: (Car.has_code(), Car.connect())); place(4); Car.menu(1); advance(300); press(2, 1); advance(8000)
    check("the menu says that there is a call: the iPhone is left as it is", not Car.lib and as_it_was(), Car.lib)
    Car.menu(Car.OTHER); check("after it, it gets the full size", full_now() and Car.lib == ["stop", "start"], (Car.lib, props))


def rejoincovered():
    """the display goes to something else, the camera for one, and the menu says nothing of it"""
    begin = Car.begin; Car.begin = lambda: (begin(), Car.put(Car.CALLS + 0x224, 0x101C))      # a call at first, or it would be done at once
    there_before(); until(lambda: now_is("live", "pictureHeight") == (2, 480), 9000); Plane.covered = True; advance(500)
    Car.put(Car.CALLS + 0x224, 0x1000); advance(6000); check("the iPhone is left as it is meanwhile", not Car.lib and as_it_was(), Car.lib)
    Plane.covered = False; check("and gets the full size afterwards", full_now() and Car.lib == ["stop", "start"], (Car.lib, props))


def rejoinpending():
    """the camera comes on right before the app has the iPhone's session ended"""
    start(before=lambda: (Car.has_code(), Car.connect(), Car.menu(Car.OTHER))); place(4); press(2, 1); advance(9000)
    check("its word is not wiped out, the iPhone is left as it is, and nothing is shown", Car.pended and not Car.wiped and Car.knows() and not Car.lib and not Plane.opened, (Car.pended, Car.wiped, Car.lib, Plane.opened))
    Car.menu(Car.OTHER); check("after it, it gets the full size", full_now() and Car.lib == ["stop", "start"], (Car.lib, props))


def rejoincamera():
    """the reversing camera is on when it could be done; and another time it comes in the middle of it"""
    start(before=lambda: (Car.has_code(), Car.connect())); place(4); Car.menu(0); advance(300); press(2, 1); advance(8000)
    check("while the camera is on the iPhone is left as it is, and nothing is shown or said", not Car.lib and not Car.says and not Plane.opened and as_it_was(), (Car.lib, Car.says, Plane.opened))
    Car.menu(Car.OTHER); check("after it the iPhone is to connect once more", until(lambda: Car.lib == ["stop"], 9000), (Car.lib, props))
    Car.menu(0); advance(12000)
    check("the camera comes meanwhile: the iPhone gets its session all the same, and nothing is put over the camera", Car.lib == ["stop", "start"] and Car.phone() and not Car.says and not Plane.opened and not any(Plane.places) and as_it_was(), (Car.lib, Car.says, Plane.places))
    Car.menu(Car.OTHER); check("and is shown in full when the camera has gone", full_now(8000) and Car.lib == ["stop", "start"], (Car.lib, props))


def show():
    connected()
    check("shown on the page: size and iPhone", now_is("car", "size", "live") == (2, 2, 0), props)
    check("only this run's log is there", sorted(os.listdir(real(HOME + "data\\out"))) == ["view-0001.log"])
    check("nothing is said to the unit unasked", not Car.says and not any(a < 0x200000 for a, n in Car.written), (Car.says, Car.written))
    live(); advance(20000)
    check("the unit is told once that CarPlay is on the screen, and its menu is not asked to switch", Car.says == [3] and not Car.asked_menu, (Car.says, Car.asked_menu))
    check("and still knows what the menu itself said", Car.get(Car.STATUS) == 6)
    check("the unit's player gets none of the large pictures, and goes on waiting", Car.played == 0 and Car.player == "waits" and Car.lost == 0, (Car.played, Car.player, Car.lost))
    n = len(Decoder.given)
    check("every picture reaches the decoder, whole and in order, also over the end of the ring", n > 1100 and Decoder.given == Car.sent[:n] and len(Car.sent) - n < 4, (n, len(Car.sent)))
    check("60 a second on the screen, in whole blocks for the decoder", drawn["n"] > 1100 and Decoder.ports[1][12:14] == [752, 864] and drawn[0x1909][:2] == (748, 856), (drawn["n"], Decoder.ports[1]))
    check("each picture is drawn as soon as it is decoded, not at the next look", len(late) > 1100 and max(late[5:]) < 1, (len(late), max(late), sum(late) / len(late)))
    area = (10, 56, 748, 856)
    check("touches are taken where the picture is", struct.unpack_from("<4I", Car.mem, Car.INPUT + 0xC) == area == struct.unpack_from("<4I", Car.mem, Car.THREAD + 0xF0))
    Car.touch(5, (110, 156), (110, 156)); advance(3); press(3, 1); advance(300)
    check("a short tap", Car.touches == [(1, 100, 100), (0, 100, 100)] and Car.fingers == [5], (Car.touches, Car.fingers))
    Car.touches.clear(); way = [(200 + 5 * i, 700 - 10 * i) for i in range(40)]
    Car.touch(5, *way); advance(25); press(3, 1); advance(600)
    check("a swipe of the same finger, from its very start, and nothing of the tap", Car.touches == [(int(i < 39), x - 10, y - 56) for i, (x, y) in enumerate(way)], Car.touches)
    Car.touches.clear(); press(3, 1); advance(1000); check("a press that the unit does not have does nothing", not Car.touches and len(Car.fingers) == 2)
    place(2); advance(1500)
    check("closed, the car takes the screen back, and the phone stops", Car.says == [3, 6] and Car.get(Car.SCREEN + 0x1C) == 0 and not Car.stream and Car.get(Car.STATUS) == 6, Car.says)
    check("the touches' place is as before", struct.unpack_from("<4I", Car.mem, Car.INPUT + 0xC) == (10, 424, 748, 480) and Decoder.freed == 1 and props["live"] == 0)
    place(4); check("back in full view it goes on by itself", until(lambda: props["live"] == 2, 5000) and Car.says == [3, 6, 3])
    os.makedirs(real("\\UH1")); place(3); advance(7000); advance(4000); check("nothing is written to a stick", not os.listdir(real("\\UH1")))
    os.makedirs(real("\\UH2\\CarPlay-logs")); put("\\UH2\\CarPlay-logs\\view-0001.log", b"old" * 99999); advance(25000); check("but to one with the folder for it: this log, once, with the speed", (t := open(real("\\UH2\\CarPlay-logs\\view-0001.log"), encoding="latin-1", newline="").read()) and len(t) > 2000 and the_log().startswith(t) and "large pieces" in t and re.search(r"\[delay\] a picture is decoded \d ms after it came \(at most \d+\), and drawn after \d ms", t) and re.search(r"\[speed\] a second: (59|60) came, (59|60) decoded, (59|60) drawn", t), t[-600:])
    check("DiPO.exe is called with both signals, and let go at once", not Car.waits and max(int(x) for x in re.findall(r"(?:done|taken in) after (\d+) ms", the_log())) < 20, re.findall(r".* after \d+ ms", the_log()))
    Car.unplug(); advance(600)
    check("the player was let go", Car.player == "none")
    good = {bytes((7 * i + k) % 251 for i in range(748)) for k in range(251)}
    check("all pictures are whole, copied in either way", len(rows) > 2000 and all(row in good for row in rows), (len(rows), [i for i, row in enumerate(rows) if row not in good][:20]))
    into = [a for a in drawn["into"][::2]]
    check("the ways to draw are tried in turn, then one is kept", drawn["finished"] == 160 and the_log().count("[draw] from now on: ") == 1 and len(re.findall(r"\[draw\] (?:one texture|three in turn|three, waited for): 160 pictures", the_log())) == 3, (drawn["finished"], re.findall(r".*\[draw\].*", the_log())))
    check("shared memory is tried out after that. It is no faster here, so it goes back to the other way, without a gap", "the graphics read it as they should, order 0" in the_log() and "shared memory: 160 pictures" in the_log() and not drawn["shared"] and len(Share.seen) > 100 and not Share.failed and os.path.exists(real(HOME + "data\\share-bad")), (len(Share.seen), Share.failed, re.findall(r".*\[shared\].*", the_log())))
    check("three textures in turn: none is written that was used for the picture before", len(set(into)) == 3 and all(a != b for a, b in zip(into[-100:], into[-99:])), into[-10:])
    check("anti-aliasing is off, and as a picture was drawn it stays so", "samples" not in props and not os.path.exists(real(HOME + "data\\plain-try")), props)


def small():
    connected(first_size=False)
    check("an iPhone that was there before keeps its size, touches with it, and that is said", now_is("car", "size") == (2, 1) and picture_size() == Car.UNIT and told() == Car.OURS[:4], (props, told()))
    live((10, 56 + 188, 748, 480)); advance(200 * OLD)      # until there is a picture, touches are looked for five times a second
    Car.touch(9, (10, 244), (757, 723)); advance(3); press(3, 1); advance(200)
    check("touches count from the small picture's corner", Car.touches == [(1, 0, 0), (0, 747, 479)], Car.touches)
    check("the unit's player gets every picture of its own size", len(Car.sent) - Car.played < 2 and Car.player in ("waits", "reads"), (Car.played, len(Car.sent)))
    Car.unplug(); advance(1500)
    check("the iPhone is pulled out: now the size is set", now_is("car", "size", "live") == (1, 2, 0) and picture_size() == Car.OURS and Decoder.freed == 1 and Car.says == [3], (props, Car.says))
    Car.connect(); check("and comes back with the full size, shown at once", until(lambda: props["pictureHeight"] == 856, 6000) and drawn["at"] == place_of(10, 56, 748, 856), props)


def menu():
    connected()
    w32(Car.QUEUE + 8, 4, 0, 0); soon_done.append((now + 40, lambda: w32(Car.QUEUE + 8, 8, 0, 2))); soon_done.append((now + 90, lambda: w32(Car.QUEUE + 8, 0, 0, 0)))
    live(); advance(1000)
    for name, first, wait in (("the reversing camera", 0, 5000), ("a call", 1, 3000), ("a message over the picture", 5, 2000))[:2 if OLD else 3]:      # a 3.0 has no number for a message
        n, freed = len(Car.says), Decoder.freed; Car.menu(first)
        if OLD: check(name + ": our picture is away at once, and the filters with it", until(lambda: Decoder.freed == freed + 1, 400), Decoder.freed)
        advance(wait)
        check(name + ": nothing is said, only \"CarPlay\" is noted", len(Car.says) == n and Car.get(Car.STATUS) == (5 if first == 5 else 3), (Car.says, Car.get(Car.STATUS)))
        Car.menu(Car.OTHER); given = len(Decoder.given); advance(4000)
        check("and after it the picture comes back", Car.says[n:] == [3] and len(Decoder.given) > given + 60 and Decoder.given[-1] in Car.sent[-3:], (Car.says[n:], len(Decoder.given) - given))
    Car.car_takes(0); advance(1500)
    check("the phone gives the screen back: the page is there again", props["live"] == 0 and Car.says[-1] == 3 and Decoder.freed == (3 if OLD else 1), (props, Car.says))
    advance(5000); check("and it stays", props["live"] == 0 and not Car.stream)
    live(); Car.menu(3); place(2); advance(1500)
    check("the unit's own CarPlay view comes: nothing is said against it", Car.says[-1] == 3 and Car.get(Car.STATUS) == 3 and Car.stream, Car.says)
    check("the menu was never asked to switch", not Car.asked_menu)


def jam():
    Car.plays = False
    connected(first_size=False); live((10, 56 + 188, 748, 480)); advance(30000)
    check("a player that does not read does not hold up the picture", len(Decoder.given) > 850 and Decoder.given == Car.sent[:len(Decoder.given)] and Car.lost < 3, (len(Decoder.given), len(Car.sent), Car.lost))
    check("said once", the_log().count("the ring is emptied") == 1)


def silent():
    Car.answers = False
    connected(); press(2, 1)
    check("DiPO.exe does not answer", until(lambda: props["live"] == -2, 8000), props)
    check("the screen's owner is as before, and the queue is free", Car.get(Car.SCREEN + 0x1C) == 0 and u32(Car.QUEUE + 16) == 0)
    advance(5000); check("it is not tried again by itself", the_log().count("the car has the screen: " if OLD else "asking the phone") == 1)      # a 3.0 is not even asked, as DiPO.exe did not take the first call


def nothing():
    Car.phone_sends = False
    connected(); press(2, 1)
    check("the phone sends nothing: three tries, then it is said", until(lambda: props["live"] == -3, 60000) and Car.says == [3, Car.OTHER] * 3, (props, Car.says))
    check("no decoder was asked for", Decoder.comp == 0)


def gone():
    connected(); live(); Car.lives = False; running.remove("DiPO.exe"); advance(3000)
    check("DiPO.exe ends", now_is("car", "live") == (0, 0) and Decoder.freed == 1, props)
    if OLD: check("the picture has lost its place before the filters go", Plane.at_close is None, Plane.at_close)
    Car.lives = True; running.insert(2, "DiPO.exe"); Car.stop(); Car.begin(); Car.connect()
    check("and is found again", until(lambda: props["car"] == 2 and props["size"] == 0, 5000), props)


def stale():
    connected(); Car.mem[Car.ASK_NOT] = 0; Car.menu(3); advance(2000)
    check("the unit's own CarPlay view has the picture", Car.stream and Car.asked_menu)
    n = len(Car.says); press(2, 1)
    check("the menu never said that it is gone: the picture is asked for anew, as it has no beginning", until(lambda: props["live"] == 2, 40000) and Car.says[n:] == [3, Car.OTHER, 3], (props, Car.says))


def back():
    start(); Car.put(Car.CLIENT + 0x160, *Car.OURS); Car.connect(); advance(700); place(4); advance(500)
    check("the app ended meanwhile, and the iPhone has the full size", now_is("car", "size") == (2, 2), props)
    live()
    check("the menu does not switch to the unit's own CarPlay", len(Car.asked_phone) == 1 and not Car.asked_menu)


def busy():
    connected(); Car.slow = 9000; press(2, 1)
    check("DiPO.exe has something else to do for nine seconds", until(lambda: props["live"] == -2, 8000), props)
    advance(9000); Car.menu(2); advance(3000)
    check("late as it is, it does not ask the phone any more, and the unit's own CarPlay does not come up", not Car.asked_phone and not Car.asked_menu and Car.get(Car.SCREEN + 0x1C) == 0, (Car.asked_phone, Car.says))
    Car.busy = now + 9000; press(2, 1)
    check("nor when it does not even take the call", until(lambda: props["live"] == -2, 8000), props)
    advance(9000); Car.menu(Car.OTHER); advance(3000); check("again nothing comes up", not Car.asked_phone and not Car.asked_menu)
    live()


def lateend():
    """DiPO.exe has much to do as the app is closed, and takes in late that something else is on the screen"""
    connected(); live(); advance(1000); Car.slow = 600
    timers.clear(); threads.append(gui); gui.wake, gui.then = now, lambda: 0
    check("the program ends", until(lambda: "exit 0" in the_log(), 5000), the_log()[-300:]); check("but only once the decoder is closed", Decoder.freed == 1, the_log()[-600:])


def lastcall():
    """the app is closed while DiPO.exe has no time for as long as a call waits for its answer: the call has to be taken back before the program is gone"""
    connected(); live(); advance(1000); Car.busy = now + 4000; timers.clear(); threads.append(gui); gui.wake, gui.then, then = now, lambda: 0, now
    while gui in threads and now - then < 20000: advance(1)
    took = now - then
    for x in (threads, pending, born): x.clear()                               # they are gone with it
    advance(20000); check("DiPO.exe does not wait for a program that is gone", not Car.waits and u32(Car.QUEUE + 16) == 0, (Car.waits, u32(Car.QUEUE + 16)))
    check("and the end takes no longer than it may", took < 5500, took)


def secondchance():
    """DiPO.exe could not be written once, and is started anew by the unit"""
    start(); place(4); Car.writable = False; Car.put(Car.CLIENT + 0x160, *Car.UNIT); press(1, 1); advance(1500); check("it is out of reach", props["car"] == -1, props)
    Car.lives = False; running.remove("DiPO.exe"); advance(3000); Car.lives = Car.writable = True; running.insert(2, "DiPO.exe"); Car.begin()
    check("the next one is not", until(lambda: props["car"] == 1, 8000), props); press(1, 1); advance(1000); check("and gets the size", picture_size() == Car.OURS, picture_size())


def fullline():
    """a line of the log that is full before a number's turn comes"""
    start(arguments=" " + "x" * 1500); check("the program goes on", now_is("car") == (1,), props)


def stopcopy():
    """CarPlay is stopped while a picture is being copied out of the decoder's buffer"""
    connected(); live(); advance(2500); Held.wanted = True; check("one is being copied", until(lambda: Held.at, 2000)); press(2, 0); advance(1500)
    check("its buffer goes only after that", Decoder.freed == 1 and not Held.at and not Held.gone, (Decoder.freed, Held.at, Held.gone))


def swapped():
    """one iPhone is still connecting as the app leaves the screen, and another one is as it comes back"""
    def connects(): Car.connect(); soon_done.clear(); Car.hum(); Car.put(Car.SESSION, 3)
    connected(first_size=False); Car.unplug(); advance(1500); press(2, 1); n = len(Car.says); connects(); advance(1000); check("the first one is waited for", len(Car.says) == n and props["live"] == 1, (Car.says[n:], props))
    place(2); advance(500); Car.unplug(); advance(7000); connects(); advance(200); place(4); press(2, 1); advance(2000)
    check("the second one is not asked at once either", len(Car.says) == n, Car.says[n:]); advance(5000); check("but after five seconds", len(Car.says) > n, Car.says[n:])


def leave():
    connected(); live()
    timers.clear(); threads.append(gui); gui.wake, gui.then = now, lambda: 0; advance(3000)
    check("the page is ended: the next iPhone gets the car's own size", picture_size() == Car.UNIT and told() == Car.UNIT[:4], (picture_size(), told()))
    check("and the program does end", "exit 0" in the_log() and gui not in threads)
    check("no mark is left", not os.path.exists(real(HOME + "data\\full-try")))


def own():
    connected(); Car.mem[Car.ASK_NOT] = 0; Car.menu(3); advance(3000)
    check("the unit's own CarPlay view asks for the large picture: its player gets none of it", Car.stream and len(Car.sent) > 50 and Car.played == 0 and Car.player == "waits", (len(Car.sent), Car.played, Car.player))


def faster():
    connected(); signal = Car.signal

    def first():
        Car.signal = signal
        if Car.player == "waits": Car.player = "reads"; soon_done.append((now + .5, Car.play))
        else: signal()
    Car.signal = first; live(); advance(5000)
    check("the unit's player is faster once and fails: the picture stays all the same", Car.player == "failed" and drawn["n"] > 100 and Car.lost == 0, (Car.player, drawn, Car.lost))


def tap(x=300, y=400, told=True):
    Car.touches.clear(); Car.touch(1, (x, y), (x, y)); advance(3)
    if told: press(3, 1)
    advance(700); return Car.touches == [(1, x - 10, y - 56), (0, x - 10, y - 56)]


def clock():
    global now
    connected(); live(); got = []
    for wait in (1, 30000, 34000, 40000, 66000, 100, 20000, 131000): now += wait; advance(300); got.append(tap())      # skipped, not run through
    check("taps arrive at any time, though the unit's touch times begin anew every 65.5 seconds", all(got), got)
    place(3); advance(1500); place(4); until(lambda: props["live"] == 2, 5000); advance(100); check("and after the home screen", tap())
    Car.unplug(); advance(1500); Car.connect(); advance(1500); press(2, 1); until(lambda: props["live"] == 2, 5000); advance(200 * OLD); check("and after the iPhone was unplugged", tap())


def swipes():
    connected(); live(); advance(500); named = lambda: len(Car.fingers)
    way = [(600 - 10 * i, 500) for i in range(40)]; Car.touch(1, *way); advance(1000)
    check("a swipe that the page is not told of arrives whole, and once", Car.touches == [(int(i < 39), x - 10, y - 56) for i, (x, y) in enumerate(way)] and named() == 1, Car.touches)
    check("a tap that the page is not told of does not: it may be the unit's own", not tap(told=False) and named() == 1, Car.touches)
    Car.touch(1, *[(700, 20 + 10 * i) for i in range(40)]); advance(1000)
    check("nor a swipe that comes in from outside the picture", named() == 1, Car.touches)
    advance(5000); press(3, 1); advance(1000)
    check("and those are not passed on later", named() == 1, Car.touches)
    check("then a tap as ever", tap())
    said = re.findall(r"\[touch\] finger .*", the_log())
    check("the log, which other apps can read, does not tell where a finger was", said and not any(re.search(r"\d,\d", s) for s in said), said)


def pinch_on(first=False):
    Dim.begin(); start(before=lambda: first and Car.connect()); place(4); advance(900); Dim.server(); advance(300)
    check("off: nothing is put into the library", u32(Dim.SERVER + 0x1C) == Dim.LIB + Dim.at["copy"] and Dim.room_at == Dim.ROOM and now_is("pinch") == (0,), props)
    if first: Dim.hello(); check("the library as it is", Dim.ask_info() == Dim.OWN[:Dim.at["own_bytes"]])
    press(6, 2); advance(500)
    if STORY != "pinchother": check("on: it is in the library's server", u32(Dim.SERVER + 0x1C) >= Dim.ROOM and u32(Dim.SERVER + 0x24) >= Dim.ROOM, props)


def pinch_phone():
    """an iPhone, up to its picture. Gives how the touch screen was described to it"""
    Dim.hello(); said = Dim.ask_info(); Car.connect(); advance(1200); live(); advance(500); Dim.reports.clear(); Car.touches.clear()
    check("the code that was put there never left its own memory and the library's", not Dim.strayed, Dim.strayed[:5]); return said


def two(first, other, told=True):
    """two fingers, ten milliseconds from point to point; each has let go with its last one"""
    Dim.reports.clear(); Car.touches.clear(); Car.touch(1, *first); soon_done.append((now + 40, lambda: Car.touch(2, *other))); advance(3)
    if told: press(3, 1)
    advance(10 * max(len(first), len(other)) + 600); return Dim.heard()


def fields(b):
    """a touch screen's description, as far as it is needed: for each finger what its report has, in bits"""
    fingers, at, bits, used = [], 0, 0, []
    while at < len(b):
        n = b[at] & 3; tag, v = b[at] & 0xFC, int.from_bytes(b[at + 1:at + 1 + n], "little"); at += 1 + n
        if tag == 0x08: used.append(v)
        elif tag == 0xA0: fingers += [[]] if v == 2 else []; used = []
        elif tag == 0x74: bits = v
        elif tag == 0x80: fingers[-1] += [(used[0] if used else 0, bits)]; used = used[1:]
    return fingers


def pinch():
    pinch_on(); said = pinch_phone()
    one = [(0x38, 8), (0x33, 1), (0, 7), (0x30, 16), (0x31, 16)]; check("the iPhone is told of two fingers, each with number, touch, x and y", fields(said) == [one, one], fields(said))
    check("and the page says so", until(lambda: props["pinch"] == 3, 1000), props)
    a, b = [(300 - 3 * i, 500) for i in range(50)], [(400 + 3 * i, 520 + i) for i in range(50)]; got = two(a, b); both = [g for g in got if g[1][0]]
    check("two fingers that move apart arrive, both in the same report", len(got) == 50 and len(both) >= 45, (len(got), len(both)))
    off = [max(abs(g[0][1] - (a[i][0] - 10)), abs(g[1][1] - (b[i - 4][0] - 10)), abs(g[1][2] - (b[i - 4][1] - 56))) for i, g in enumerate(got) if g[1][0]]      # the second one came four steps later
    check("each where it is at that very step", max(off) <= 1, off)
    check("both let go together", got[-1][0][0] == got[-1][1][0] == 0 and Car.left == 0 and "slid" not in the_log(), got[-1])
    got = two([(300, 300 + 5 * i) for i in range(30)], [(2, 2)] * 30)      # the other one is outside the picture
    check("one finger arrives as one, whatever is outside the picture", [g[0] for g in got] == [(int(i < 29), 290, 244 + 5 * i) for i in range(30)] and not any(g[1][0] for g in got), got[:3])
    check("then a tap", tap()); n = len(Dim.reports); check("in the same form", all(len(r) == 12 for r in Dim.reports) and n)
    press(6, 1); advance(300); check("turned off: this iPhone keeps two until it has gone", now_is("pinch") == (0,) and fields(Dim.ask_info()) == [one, one] and tap() and len(Dim.reports[-1]) == 12)
    Car.unplug(); advance(1000); Dim.listens = False; Dim.server(); advance(300)
    check("the next one is told of one, as ever, and has its reports as ever", pinch_phone() == Dim.OWN[:Dim.at["own_bytes"]] and tap() and [len(r) for r in Dim.reports] == [5, 5], Dim.reports)
    press(6, 2); advance(300); check("on again: this one has to be connected again", until(lambda: props["pinch"] == 2, 7000), props); check("and is not told otherwise meanwhile", Dim.ask_info() == Dim.OWN[:Dim.at["own_bytes"]] and tap() and len(Dim.reports[-1]) == 5)
    check("nothing of the library's is let go too often", all(v[1] >= 0 for v in Dim.things.values()))


def pinchuntied():
    """the library's touch screen belongs to no connection as the iPhone asks: it hears of one finger, touches go on, and the log says why"""
    pinch_on(); Dim.hello(); w32(Dim.TOUCH + Dim.at["context"], 0); own = Dim.OWN[:Dim.at["own_bytes"]]
    check("it is told of one finger", Dim.ask_info() == own); advance(500)
    check("the log says what was missing", "not tied to this connection" in the_log(), the_log()[-300:])
    check("the next connection is as it should be, and has two", len(fields(pinch_phone())) == 2)


def pinchlate():
    pinch_on(first=True); press(2, 1); check("its picture comes", until(lambda: props["live"] == 2, 6000), props); check("an iPhone that was there before is to be connected again", until(lambda: props["pinch"] == 2, 8000), props)
    check("it has its one finger as ever", tap(400, 500) is not None and [len(r) for r in Dim.reports] == [5, 5], Dim.reports)
    Car.unplug(); advance(1000); Dim.listens = False; Dim.server(); advance(300); check("the next connection has two", len(fields(pinch_phone())) == 2 and until(lambda: props["pinch"] == 3, 1000), props)


def pinchother():
    pinch_on(); check("another DipoClient.dll is not touched", now_is("pinch") == (-1,) and Dim.room_at == Dim.ROOM and u32(Dim.SERVER + 0x1C) == Dim.LIB + Dim.at["copy"], props)
    check("and touches go on as ever", pinch_phone() == Dim.OWN[:Dim.at["own_bytes"]] and tap())


def slide_now(way, up=0): return two([(400 + way * 8 * i, 500 + up * i) for i in range(40)], [(300 + way * 8 * i, 560 + up * i) for i in range(40)])


def slide():
    pinch_on(); pinch_phone(); got = slide_now(1); down = [bool(g[0][0] or g[1][0]) for g in got]
    check("two fingers that slide to the side together lead to the home screen, once", Car.left == 1 and Dim.to_car == 0, (Car.left, Dim.to_car))
    check("the iPhone has both let go at that moment, and hears no more of it", True in down and False in down and not any(down[down.index(False):]) and down.index(False) < 25, down)
    check("to the other side too", slide_now(-1) and Car.left == 2, Car.left); slide_now(1, up=8); check("not when they go down as much", Car.left == 2, Car.left)
    two([(300 - 5 * i, 500) for i in range(40)], [(400 + 5 * i, 500) for i in range(40)]); check("nor when they go apart", Car.left == 2, Car.left)
    two([(100 + 10 * i, 500) for i in range(40)], [(400, 700)] * 40); check("nor when only one moves", Car.left == 2, Car.left)
    two([(100 + 10 * i, 500) for i in range(40)], [(2, 2)] * 40); check("nor with one finger", Car.left == 2 and tap(), Car.left)


def slidecar():
    pinch_on(); pinch_phone(); slide_now(1); check("a unit without that way: the slide does what the car's icon in CarPlay does, once", Car.left == 0 and Dim.to_car == 1, (Car.left, Dim.to_car)); check("then a tap", tap())


def otherleft():
    """one of two fingers lets go: the other one, still moving, is no swipe of its own"""
    connected(); live(); advance(500); Car.touch(1, *[(300, 400)] * 20); soon_done.append((now + 40, lambda: Car.touch(2, *[(500 - 5 * i, 600) for i in range(60)]))); advance(3); press(3, 1); advance(1500)
    check("the first one arrives, and nothing else", Car.fingers == [1] and Car.touches == [(1, 290, 344)] * 19 + [(0, 290, 344)], (Car.fingers, len(Car.touches)))
    way = [(600 - 10 * i, 500) for i in range(40)]; Car.touches.clear(); Car.touch(3, *way); advance(1000); check("the next swipe does", Car.touches == [(int(i < 39), x - 10, y - 56) for i, (x, y) in enumerate(way)], Car.touches); check("and a tap", tap())


def oldtouches():
    """DiPO.exe keeps sixty touches that were not for the picture, and nobody touches the screen: they are not copied again and again"""
    connected(); live(); advance(500); Car.touch(1, *[(5, 20 + i) for i in range(70)]); advance(3000); check("it keeps sixty", Car.get(Car.THREAD + 0x10C) - Car.get(Car.THREAD + 0x108) == 1200)
    Car.copied.clear(); advance(1000); n = sum(x >= 100 and x % 20 == 0 for x in Car.copied)
    check("none of them is copied in a second", n == 0, "%d times, %d bytes in %d reads in all" % (n, sum(Car.copied), len(Car.copied))); print("       read: %d bytes in %d reads" % (sum(Car.copied), len(Car.copied)))
    way = [(600 - 10 * i, 500) for i in range(40)]; Car.touch(1, *way); advance(1000)
    check("a swipe is seen all the same, though the list was full, and arrives whole", Car.touches == [(int(i < 39), x - 10, y - 56) for i, (x, y) in enumerate(way)], Car.touches); check("then a tap", tap())


def broken():
    connected(); live(); advance(2000); Car.stop(); n = len(Car.sent); advance(300)
    check("the stream ends by itself: the page says that it asks again", props["live"] == 1 and props["pictureHeight"] == 0, props)
    check("and the picture is back soon, with touches", until(lambda: props["live"] == 2, 4000) and len(Car.sent) > n and tap(), props)
    Car.phone_sends = False; Car.stop(); advance(3000); Car.unplug(); advance(2000); Car.phone_sends = True; Car.connect()
    check("the iPhone's connection ends too: once it is back, so is the picture, without a tap", until(lambda: props["live"] == 2, 8000), props)


def early():
    begin = Car.begin
    Car.begin = lambda: (begin(), Car.put(Car.SESSION, 2))          # the first iPhone is just connecting, and has not been told a size
    start(); check("the full size is set at once, without a tap", picture_size() == Car.OURS, picture_size())
    Car.connect(); advance(1200); check("so the first iPhone after the unit's start has the full size", Car.size == (748, 856) and now_is("car", "size") == (2, 2), (Car.size, props))
    place(4); live()
    check("a mark says that it is being tried", os.path.exists(real(HOME + "data\\full-try")))
    advance(60000); check("and is gone after a minute", not os.path.exists(real(HOME + "data\\full-try")))


def again():
    put(HOME + "data\\full-try"); put(HOME + "data\\plain-try"); [put(HOME + "data\\out\\view-000%d.log" % i, b"run %d" % i) for i in (1, 4, 5)]; os.makedirs(real("\\UH3\\CarPlay-logs")); put(SHARED_LOGS + "\\view.log", b"the run before"); start(); advance(1000)
    check("the unit went down within a minute of the last start: the size is left alone", not Car.written and props["size"] == 0, Car.written)
    check("nothing was drawn without anti-aliasing at the last start: it is on, and stays so", props.get("samples") == 8 and os.path.exists(real(HOME + "data\\plain-try")), props)
    check("but only this once", not os.path.exists(real(HOME + "data\\full-try")))
    press(1, 1); advance(600); check("and a tap sets it", picture_size() == Car.OURS)
    advance(12000); to = real("\\UH3\\CarPlay-logs"); check("the logs that are kept go to the stick, the older ones too", sorted(os.listdir(to)) == ["view-000%d.log" % i for i in (4, 5, 6)] and open(to + "/view-0005.log").read() == "run 5", os.listdir(to))
    shared = {f: open(os.path.join(real(SHARED_LOGS), f), encoding="latin-1", newline="").read() for f in os.listdir(real(SHARED_LOGS))}; own = open(real(HOME + "data\\out\\view-0006.log"), encoding="latin-1", newline="").read()
    check("the folder that all apps share has the same lines, and the run before", sorted(shared) == ["view.1.log", "view.log"] and shared["view.1.log"] == "the run before" and shared["view.log"].startswith("==== ") and shared["view.log"].partition("\n")[2] == own, {f: t[:200] for f, t in shared.items()})


def tile():
    connected(); live(); advance(1000); place(3); drawn.pop("at", None); n = len(Decoder.given); advance(3000)
    check("on the home screen its lower part goes on, all over the tile and in the same scale", drawn.get("at") == place_of(8, 320, 748, 576) and abs(drawn["part"][1] - 576 / 856) < 1e-6 and now_is("live", "pictureHeight") == (2, 856), (drawn.get("at"), props))
    check("without a new beginning", Car.says == [3] and len(Decoder.given) > n + 150 and Decoder.freed == 0, (Car.says, len(Decoder.given) - n))
    fingers = len(Car.fingers); Car.touch(1, (300, 600), (300, 600)); advance(3); press(3, 1); advance(300)
    Car.touch(1, *[(300, 520 + 8 * i) for i in range(40)]); advance(500)
    check("no touch there is passed on: the unit turns its pages with them", len(Car.fingers) == fingers and not Car.touches, Car.touches)
    place(4); advance(1000); check("nor in full view later", len(Car.fingers) == fingers, Car.touches)
    check("full view has the full size, and touches", drawn["at"] == place_of(10, 56, 748, 856) and drawn["part"] == (1, 1) and tap() and Car.says == [3], (drawn["at"], Car.says))
    Car.menu(0); place(3); advance(2000); Car.menu(Car.OTHER); check("after the reversing camera it comes back in the tile too", until(lambda: Car.says == [3, 3], 5000), Car.says)
    place(2); advance(1500); check("closed, the car has its screen back", props["live"] == 0 and Car.says[-1] == 6 and Decoder.freed == 1, Car.says)
    place(3); advance(1500); Car.menu(3); advance(600); place(3); n = len(Car.says); advance(6000)
    check("in the tile nothing is said against the unit's own CarPlay view", len(Car.says) == n, Car.says[n:])


def smalltile():
    connected(first_size=False); live((10, 56 + 188, 748, 480)); place(3); drawn.pop("at", None); advance(1000)
    check("a picture of the car's own size is there as a whole", drawn.get("at") == place_of(8, 320, 748, 480) and drawn["part"] == (1, 1), drawn)


def connecting():
    connected(first_size=False); Car.unplug(); advance(1500); place(4 if OLD else 3); press(2, 1); n = len(Car.says)
    Car.connect(); soon_done.clear(); Car.hum(); Car.put(Car.SESSION, 3); advance(2000)
    check("an iPhone that is still connecting is not asked for its screen yet, and the page says that it is coming", len(Car.says) == n and now_is("car", "live") == (2, 1), (Car.says, props))
    Car.put(Car.SESSION, 4); Car.first_word(); check("once it is connected, it is", until(lambda: props["live"] == 2, 6000) and Car.says[n:] == [3] and not Car.asked_menu, (Car.says, props))
    Car.unplug(); advance(1500); Car.connect(); soon_done.clear(); Car.hum(); Car.put(Car.SESSION, 3); advance(1000); Car.unplug(); advance(1000)
    check("unplugged meanwhile: nothing is asked", now_is("car", "live") == (1, 0) and Car.says[n:] == [3], (props, Car.says))
    n = len(Car.says); Car.connect(); soon_done.clear(); Car.hum(); Car.put(Car.SESSION, 3); advance(7000)
    check("one that never gets further is asked after five seconds", Car.says[n:n + 1] == [3], Car.says[n:])


def lateword():
    Car.word_after = 2500; connected(first_size=False); Car.unplug(); advance(1500); place(4); press(2, 1); n = len(Car.says)
    Car.connect(); advance(2500); check("connected, but the iPhone's first word has not come: it is not asked", len(Car.says) == n and props["live"] == 1, (Car.says, props))
    check("it is as soon as that has come, and the unit's own page is not", until(lambda: props["live"] == 2, 3000) and Car.says[n:] == [3] and not Car.asked_menu, (Car.says, props, Car.asked_menu))
    Car.word_after = 1e9; Car.unplug(); advance(1500); n = len(Car.says); Car.connect(); advance(4500); check("one whose word never comes", len(Car.says) == n)
    check("is asked after five seconds", until(lambda: props["live"] == 2, 3000), props)


def replug():
    connected(); live(); advance(2000); Car.put(Car.SCREEN + 0x1C, 0); Car.stop(); advance(500); Car.unplug(); advance(2000)
    check("the iPhone is unplugged, and the page does not want its picture", props["live"] == 0, props); n = len(Car.says)
    Car.word_after = 900; Car.connect(); advance(750); press(2, 1); advance(300)      # as in a car: the page asks 0.45 seconds after it has connected
    check("the page asks before the iPhone's first word: it waits", len(Car.says) == n and props["live"] == 1, (Car.says[n:], props))
    check("and has the picture after that", until(lambda: props["live"] == 2, 3000) and Car.says[n:] == [3] and not Car.asked_menu, (Car.says[n:], Car.asked_menu, props))


def sametime():
    """the camera at the very moment that the phone is asked: before, between and after all that take() does"""
    connected(); live(); advance(2000)
    for name, first in (("camera", 0), ("a dark screen", 4)):
        for ms in range(0, 24, 2):
            Car.menu(6 if Car.get(Car.STATUS) != 6 else 2); n = len(Car.says)      # the car takes the screen: half a second later the phone is asked again
            until(lambda: len(Car.says) > n, 3000); advance(ms); Car.menu(first); advance(1500)
            quiet = not Car.stream; Car.menu(3); advance(3000)
            check("%s %d ms after the phone was asked" % (name, ms), quiet and not Car.asked_menu and Car.stream and props["live"] == 2 and Car.get(Car.SCREEN + 0x1C) == 3, (quiet, Car.asked_menu, props, Car.says[n:]))
    def half(first, owner): Car.car_takes(owner); Car.event(lambda: Car.put(Car.STATUS, first))      # DiPO.exe has done what belongs to the word, and notes it after our write
    for name, does in (("the camera's word is written over", lambda: Car.said(0)), ("a dark screen's word", lambda: Car.said(4)), ("the camera's word comes just after", lambda: half(0, 2))):
        for after in (3, 6):
            Car.menu(6 if Car.get(Car.STATUS) != 6 else 2); Car.between.append(does); until(lambda: not Car.between, 3000); advance(1500); quiet = not Car.stream
            Car.menu(after); advance(3000)
            check("%s; then %d" % (name, after), quiet and not Car.asked_menu and Car.stream and props["live"] == 2 and Car.get(Car.SCREEN + 0x1C) == 3, (quiet, Car.asked_menu, props, Car.get(Car.STATUS)))
    check("that is noticed", the_log().count("at the same moment") == 6, the_log().count("at the same moment"))


def rival():
    owned.append("CarPlayCoreOwner"); start(); place(4); press(1, 1); press(2, 1); advance(3000)
    check("next to another app on this core nothing is touched", now_is("car", "size", "live") == (-3, 0, 0) and not Car.written and not Car.says, (props, Car.written))
    owned.clear(); running.append("Lysview.exe"); advance(5000)
    check("nor next to Lysview, which does not know of the name", props["car"] == -3 and not Car.written, props)
    running.remove("Lysview.exe"); check("once it is gone, all is as ever", until(lambda: props["car"] == 1 and picture_size() == Car.OURS, 6000), props)


def other():
    start(); place(4); advance(300); Car.connect(); press(1, 1); press(2, 1); advance(3000)
    check("the page is told its number, to be reported", props.get("sum") and "is another one: %x." % (props["sum"] & 0xFFFFFFFF) in the_log(), props)
    check("another DiPO.exe is not touched", now_is("car", "size", "live") == (-2, 0, 0) and not Car.written and not Car.says, (props, Car.written))


def wrongplaces():
    start(); place(4); advance(300); Car.connect(); press(1, 1); press(2, 1); advance(3000)
    check("a DiPO.exe whose code does not use our places is not touched, though its sum is known", now_is("car", "size", "live") == (-2, 0, 0) and not Car.written and not Car.says and "it does not use %x" % Car.STREAM in the_log(), (props, Car.written))


def closed():
    start(); place(4); press(1, 1); press(2, 1); advance(3000)
    check("no way in", props["car"] == -1 and not Car.written, props)


def refused():
    start(); place(4); press(1, 1); advance(600)
    check("nothing can be written: said, and nothing more is tried", now_is("car", "size") == (-1, 0), props)
    Car.connect(); advance(700); press(2, 1); advance(3000); check("not by Show CarPlay either", not Car.says and props["live"] == 0)


VH_LUT = list(range(480))  # VJ: VG original 1:1 row mapping (row k of source -> row k of plane)
_TRUTH = None
def map_truth(n):
    global _TRUTH
    if _TRUTH is None:
        raw = open(r"<LOCAL_USER>\\AppData\\Local\\Temp\\vg_dim_study\\map_480_decoded.rgb", "rb").read()
        _TRUTH = [raw[i * 640 * 480 * 3:(i + 1) * 640 * 480 * 3] for i in range(len(raw) // (640 * 480 * 3))]
    return _TRUTH[n]

def look_at(n):
    """VH: canvas row y must equal source row VH_LUT[y] (the H264 test stream is 640x480 so sx == x)"""
    at = Dim.shown(); s = Dim.screen(at); ref = map_truth(n)
    def light_screen(x0, y0):
        b = [s[4 * ((y0 + j) * 640 + x0 + i):][:3] for j in range(0, 32, 4) for i in range(0, 40, 4)]
        return sum((29 * p[0] + 150 * p[1] + 77 * p[2]) / 256 for p in b) / len(b)
    def light_ref(x0, y0):
        tot = 0.0; cnt = 0
        for j in range(0, 32, 4):
            sy = VH_LUT[y0 + j]
            for i in range(0, 40, 4):
                o = 3 * (sy * 640 + x0 + i); r, g, bl = ref[o], ref[o + 1], ref[o + 2]
                tot += (29 * bl + 150 * g + 77 * r) / 256; cnt += 1
        return tot / cnt
    is_ = [light_screen(x, r) for r in range(0, 480, 32) for x in range(0, 640, 40)]
    want = [light_ref(x, r) for r in range(0, 480, 32) for x in range(0, 640, 40)]
    return max(abs(a - b) for a, b in zip(is_, want))

def plane_top_bottom_bands():
    """VH: source top red band and bottom green band must sit flush at plane rows 0..7 and 472..479 (zero black borders)"""
    s = Dim.screen(Dim.shown())
    top_lum = sum(sum(s[4 * (y * 640 + x):][:3]) for y in range(0, 8) for x in range(200, 440, 8)) / (8 * 30)
    bot_lum = sum(sum(s[4 * (y * 640 + x):][:3]) for y in range(472, 480) for x in range(200, 440, 8)) / (8 * 30)
    return top_lum > 170 and bot_lum > 160, (round(top_lum, 1), round(bot_lum, 1))

def map_on(rate, way=0, paired=1, **more):
    Dim.begin(); start(); place(4); advance(300); Dim.server(); advance(500)
    check("off: nothing of the unit is touched for a map", not Dim.led and u32(Dim.SERVER + 0x1C) == Dim.LIB + 0x74540 and Dim.room_at == Dim.ROOM and now_is("dim", "dimRate") == (0, 0), props)
    if way: press(5, way)
    press(4, rate); advance(600)
    eff = 30 if rate else 0
    check("on: dim_rate is fixed 30 (60 clamped to 30) and server set", now_is("dim", "dimRate") == (1 if eff else 0, eff) and u32(Dim.SERVER + 0x1C) >= Dim.ROOM, (props, eff))
    Dim.connect(paired, **more); Car.connect()
    check("the code that was put there never left its own memory and the library's", not Dim.strayed, Dim.strayed[:5])
    check("VL /info publishes displays and identical displayPanels with stock main cloned first and cluster last",
          len(Dim.told["displays"]) == 2 and Dim.told.get("displayPanels") == Dim.told["displays"], Dim.told)
    screen = Dim.told["displays"][-1]
    main = Dim.told["displays"][0]
    stock_uuid = (Dim.stock_main or {}).get("uuid", "the middle screen")
    check("VM: cluster type=111 640x480 30fps physical 140x105mm (VK-proven 116 DPI compact platter), uuid/uid",
          (screen.get("type"), screen.get("widthPixels"), screen.get("heightPixels"), screen.get("maxFPS"), screen.get("widthPhysical"), screen.get("heightPhysical")) == (111, 640, 480, 30, 140, 105)
          and screen.get("uuid") == "b8000000-5056-4d41-8000-0000000000b8" and screen.get("uid") == screen.get("uuid"), screen)
    check("VM 3D showsInstruments: name Instrument Cluster, properties ['Instrument Cluster', 'showsInstruments'] (displayLocation=0 -> instrumentClusterCameraStyle), no features/nightMode/primaryInputDevice",
          screen.get("name") == "Instrument Cluster" and screen.get("properties") == ["Instrument Cluster", "showsInstruments"]
          and all(k not in screen for k in ("features", "nightMode", "primaryInputDevice")), {k: screen.get(k) for k in ("name", "properties", "features", "nightMode", "primaryInputDevice")})
    check("VL contract initialURL is Right (prime) URL and NOT topAligned",
          screen.get("initialURL") == "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no", screen.get("initialURL"))
    sa_ok = False
    v = (screen.get("viewAreas") or [None])[0]
    if v and isinstance(v.get("safeArea"), dict):
        sa = v["safeArea"]
        sa_ok = ((v.get("originXPixels"), v.get("originYPixels"), v.get("widthPixels"), v.get("heightPixels")) == (0, 0, 640, 480)
                 and (sa.get("originXPixels"), sa.get("originYPixels"), sa.get("widthPixels"), sa.get("heightPixels")) == (180, 38, 280, 372)
                 and sa["originXPixels"] + sa["widthPixels"] / 2 == 320)
    check("VM viewAreas outer 0,0,640,480 safeArea (180,38,280,372) centerX 320 safeBottom 410 initialViewArea=0 adjacentViewAreas=[]",
          sa_ok and screen.get("initialViewArea") == 0 and screen.get("adjacentViewAreas") == [], screen.get("viewAreas"))
    ivs = screen.get("initialVideoStreams")
    check("VL limitedUI=false limitedUIElements=[] cornerMasks=False initialVideoStreams=[{uuid,0,0,zIndex=0}]",
          screen.get("limitedUI") is False and screen.get("limitedUIElements") == [] and screen.get("cornerMasks") is False
          and isinstance(ivs, list) and len(ivs) == 1 and ivs[0].get("uuid") == screen.get("uuid")
          and (ivs[0].get("originXPixels"), ivs[0].get("originYPixels"), ivs[0].get("zIndex")) == (0, 0, 0), (screen.get("initialVideoStreams"), screen.get("cornerMasks")))
    check("VL main cloned keeps uuid/features/nightMode plus modern fields, no nightMode override in /info",
          main.get("uuid") == stock_uuid and main.get("uid") == stock_uuid
          and main.get("cornerMasks") is False and main.get("limitedUI") is False and main.get("limitedUIElements") == []
          and isinstance(main.get("initialVideoStreams"), list) and main["initialVideoStreams"][0].get("uuid") == stock_uuid
          and ("nightMode" not in main or main.get("nightMode") == (Dim.stock_main or {}).get("nightMode", "ABSENT")) and "nightMode" not in Dim.told, main)
    check("VL top-level altScreenSuggestUIURLs 4 luka entries + extendedFeatures + SETUP enabledFeatures",
          Dim.told.get("extendedFeatures") == ["altScreen", "viewAreas"]
          and Dim.told.get("altScreenSuggestUIURLs") == ["maps:/car/instrumentcluster", "maps:/car/instrumentcluster/map", "maps:/car/instrumentcluster/instructioncard", "maps:/"]
          and "altScreenSuggestUIURLs" not in screen
          and Dim.features.get("enabledFeatures") == ["altScreen", "viewAreas"], (Dim.told.get("extendedFeatures"), Dim.features))
    check("the stream it asks for has an answer, and the middle screen's is left to the library", Dim.answer.get("streams") == [{"type": 111, "dataPort": 7011}], Dim.answer)


def map():
    # Alias "map" story in STORIES list to VH map test as well (in case anyone runs map)
    vhmap()

def mapthreads():
    """the map is turned off and on: its threads leave nothing behind"""
    def turn(on): press(4, on); check("the map is " + ("on" if on else "off"), until(lambda: props["dim"] == (5 if on else 0), 4000), props); advance(600)
    map_on(60); advance(1200); live(); until(lambda: props["dim"] == 5, 3000); advance(500); n = sum(f == "thread" for f in files.values())
    for _ in range(4): turn(0); turn(60)
    left = sum(f == "thread" for f in files.values()); check("no handle more than before", left <= n, (n, left))


def mapchip():
    map_on(30, way=1); advance(1200)
    check("decoded by the video chip instead", until(lambda: props["dim"] == 5, 4000) and Decoder.use == "used", props)
    n = len(Dim.led); advance(2000); check("30 a second are drawn", 100 <= len(Dim.led) - n <= 130, len(Dim.led) - n)      # two addresses each
    Dim.alive = False; Car.unplug(); advance(1000)
    check("unplugged: the car has its display back", bytes(uc.mem_read(Dim.DU, 0x70000)) == Dim.before and now_is("dim") == (1,), props)
    Dim.server(); advance(200); Dim.connect(); Car.connect(); check("the next connection has the map again", until(lambda: props["dim"] == 5, 6000), props)


def mapkeys():
    map_on(30, paired=0, pictures=20); advance(2500)
    check("an iPhone with the older kind of key", props["dim"] == 5 and look_at(19) < 12, (props, look_at(19)))


def mapslow():
    map_on(30); advance(1200); live(); check("the map is there", until(lambda: props["dim"] == 5, 3000), props)
    advance(4000); Decoder.delay = 25; then = now; behind = until(lambda: props["dim"] == -5, 3000); Decoder.delay = 0; advance(100)
    check("the middle screen falls behind: the map goes, the car has its display back", behind and bytes(uc.mem_read(Dim.DU, 0x70000)) == Dim.before, props)
    check("before any of the middle screen's pictures is lost", "a picture is lost" not in the_log() and Car.says == [3], (Car.says, now - then))
    n = len(Dim.led); advance(3000); check("and it stays away, while CarPlay goes on", len(Dim.led) == n and now_is("dim", "live") == (-5, 2), props)
    Decoder.delay = 25; until(lambda: "not decoded any more either" in the_log(), 1500); Decoder.delay = 0; advance(2000)
    check("once more: it is not decoded any more either, and CarPlay goes on", "not decoded any more either" in the_log() and props["live"] == 2 and "a picture is lost" not in the_log(), the_log()[-600:])
    Dim.alive = False; Car.unplug(); advance(1000); Dim.server(); advance(200); Dim.connect(); Car.connect(); advance(1200); press(2, 1)
    check("the iPhone's next connection has it again", until(lambda: props["dim"] == 5, 6000), props)


def mapother():
    Dim.begin(); start(); place(4); Dim.server(); press(4, 30); advance(1500)
    check("another DipoClient.dll is not touched", now_is("dim") == (-3,) and Dim.room_at == Dim.ROOM and u32(Dim.SERVER + 0x1C) == Dim.LIB + 0x74540, props)


def mapdown():
    [put(HOME + "data\\" + f) for f in ("dim-60", "map-try", "map-try-2")]; Dim.begin(); start(); place(4); Dim.server(); advance(1500)
    check("the unit went down twice as the iPhone connected: the map is left off", now_is("dim") == (-1,) and Dim.room_at == Dim.ROOM and not os.path.exists(real(HOME + "data\\dim-60")), props)


def lose():
    """the app is behind by more than the ring has: the pictures in between are gone"""
    at = Dim.ROOM + bytes(uc.mem_read(Dim.ROOM, 8192)).index(Dim.settings) + 512; w32(at, u32(at) + 0x200000)
def lost_one(answers):
    map_on(60); advance(1200); live(); until(lambda: props["dim"] == 5, 3000); advance(1500)
    Dim.answers = answers; lose(); check("a picture of the map is gone: that is noticed", until(lambda: "a whole one is needed" in the_log(), 500), the_log()[-600:])
def asked_for(): return [c for c in Dim.commands if c["type"] == "forceKeyFrame"]


def mapback():
    lost_one("map")
    check("the map comes back, without a new connection", until(lambda: props["dim"] == 5 and Dim.shown() in (Dim.PIECE, Dim.PIECE + 0x12C000), 4000), (props, hex(Dim.shown() or 0)))
    check("asked once, and for the map's screen", asked_for() == [{"type": "forceKeyFrame", "params": {"uuid": Dim.told["displays"][-1]["uuid"]}}] and "a whole picture came" in the_log(), Dim.commands)
    check("the code that asks never left its own memory and the library's", not Dim.strayed, Dim.strayed[:5])
    advance(1500); lose(); check("and a second time", until(lambda: len(asked_for()) == 2, 5000) and (advance(500), props["dim"])[1] == 5, (props, Dim.commands))
    check("CarPlay goes on, and nothing is left behind", props["live"] == 2 and "a picture is lost" not in the_log() and not os.path.exists(real(HOME + "data\\key-try")), props)
    lose(); advance(50); Dim.alive = False; Car.unplug(); n = len(asked_for()); advance(5000); check("an iPhone that is gone is not asked", len(asked_for()) == n, asked_for())


def mapwrong():
    lost_one("middle")
    check("a picture of the middle screen comes instead: it says to connect again", until(lambda: props["dim"] == 2, 4000) and "of the middle screen instead" in the_log(), props)
    advance(8000); check("it was asked once, and never again", len(asked_for()) == 1, len(asked_for()))
    check("the car has its display back, and CarPlay goes on", bytes(uc.mem_read(Dim.DU, 0x70000)) == Dim.before and props["live"] == 2, props)


def mapdeaf():
    lost_one("nothing")
    check("no whole picture comes: it says to connect again", until(lambda: props["dim"] == 2, 9000), props)
    advance(8000); check("it was asked three times, and no more", len(asked_for()) == 3 and props["live"] == 2, len(asked_for()))
    Dim.answers = "map"; Dim.alive = False; Car.unplug(); advance(1000); Dim.server(); advance(200); Dim.connect(); Car.connect()
    check("the next connection has the map again", until(lambda: props["dim"] == 5, 6000), props)


def maptaken():
    map_on(30); advance(1200); until(lambda: props["dim"] == 5, 3000); advance(500)
    slowest = 0
    for i in range(130):
        w32(Dim.DU + 0x220, *Dim.CAR); then = now
        while Dim.shown() in Dim.CAR and now - then < 500: advance(5)
        slowest = max(slowest, now - then); advance(150)
    check("the car takes its layer back, again and again: each time it is ours within a moment", slowest <= 20 and props["dim"] == 5, slowest)
    check("which the log says, but not every time", 5 <= len(re.findall("the car has set the layer up again", the_log())) <= 12, len(re.findall("the car has set the layer up again", the_log())))
    check("the car's own pictures were not drawn in", all(Dim.screen(a) == b"\x77" * (640 * 480 * 4) for a in Dim.CAR))
    Car.put(0xD03B0, 0x206000); Car.put(0x206008, 1); advance(300); check("the iPhone guides a route", now_is("route") == (1,), props)
    Car.put(0x206008, 2); advance(300); check("the car's own navigation has taken over", now_is("route") == (2,) and "guided by the car's own navigation" in the_log(), props)
    press(4, 0); advance(500); check("off: the display is as it was", bytes(uc.mem_read(Dim.DU, 0x70000)) == Dim.before, hex(Dim.shown()))


def maptries():
    put(HOME + "data\\key-try"); put(HOME + "data\\dim-60"); Dim.begin(); start(); place(4); Dim.server(); advance(1000)
    check("the last start ended while it asked for a whole picture: noted, so it does not ask", os.path.exists(real(HOME + "data\\key-bad")) and not os.path.exists(real(HOME + "data\\key-try")))
    check("it is remembered from the last start", now_is("dim", "dimRate") == (1, 60) and u32(Dim.SERVER + 0x1C) >= Dim.ROOM, props)
    for _ in range(5):
        if len(Dim.info()["displays"]) < 2: break
        advance(6000)
    check("an iPhone that never gets connected with it: turned off by itself", now_is("dim") == (-1,) and len(Dim.info()["displays"]) == 1, props)


marks = lambda: sorted(f for f in os.listdir(real(HOME + "data")) if f.startswith("share"))
good_rows = lambda: all(row in {bytes((7 * i + k) % 251 for i in range(748)) for k in range(251)} for row in rows)
def share():
    connected(); live(); advance(16000)
    check("without handing over it is faster, so it stays", drawn["shared"] and re.search(r"shared memory: 0\.\d ms for each picture, it was \d\.\d: used from now on", the_log()) and marks() == ["share-good"], (marks(), re.findall(r".*\[(?:shared|draw)\].*", the_log())))
    n, t = len(drawn["into"]), drawn["n"]; late.clear(); advance(3000)
    check("nothing is handed over any more, and every picture is drawn at once", len(drawn["into"]) == n and drawn["n"] - t > 170 and max(late) < 1, (len(drawn["into"]) - n, drawn["n"] - t))
    check("each picture is whole, and none is written that the graphics may still read", good_rows() and not Share.failed and len(Share.seen) > 300, (len(Share.seen), Share.failed[:5]))
    place(3); advance(1500); check("in the tile too", drawn["shared"] and drawn["at"] == place_of(8, 320, 748, 576), drawn)
    Car.unplug(); advance(1500); Car.connect(); place(4); check("and with the next connection", until(lambda: props["live"] == 2, 9000) and (advance(500), drawn["shared"])[1], props)
    end_it(); check("the app ends: all of it goes back to the unit", not Share.pieces and not Share.images and marks() == ["share-good"] and "exit 0" in the_log(), (Share.pieces, Share.images, marks()))


def shareknown():
    put(HOME + "data\\share-good"); connected(first_size=False); live((10, 56 + 188, 748, 480)); advance(1000)
    check("known to be good: used from the first moment, with red and blue as these graphics have them, for the small picture too", drawn["shared"] and len(drawn.get("into", [])) < 9 and "order 1" in the_log() and good_rows(), re.findall(r".*\[shared\].*", the_log()))
    advance(2000); check("no trying out in turn", "finished" not in drawn and marks() == ["share-good"] and not Share.failed, (drawn, marks()))


def shareother():
    connected(); live(); advance(12000)
    check("graphics that read it in another way: found out before anything of it is seen, and it goes on as before", not drawn["shared"] and not Share.seen and not Share.pieces and "dots are wrong" in the_log() and drawn["n"] > 600, re.findall(r".*\[shared\].*", the_log()))


def sharedown():
    [put(HOME + "data\\" + f) for f in ("share-good", "share-try")]; connected(); live(); advance(9000)
    check("the last start ended with it: not used this time", not Share.seen and not drawn["shared"] and marks() == ["share-good", "share-try-2"], marks())


def sharetwice():
    [put(HOME + "data\\" + f) for f in ("share-good", "share-try", "share-try-2")]; connected(); live(); advance(9000)
    check("twice: never again", not Share.seen and "share-bad" in marks() and "share-try" not in marks() and "share-try-2" not in marks(), marks())


def direct():
    put(HOME + "data\\share-good"); connected(); live(); advance(5000); seen = lambda: Share.seen[-1] < Share.AT
    check("shared memory is known to be good: after it come the decoder's own buffers, once one was read as it should be", drawn["shared"] and seen() and "read as they should be, used from now on" in the_log() and "direct-good" in os.listdir(real(HOME + "data")), re.findall(r".*\[shared\].*", the_log()))
    w, n, t = work["written"], len(Decoder.given), drawn["n"]; late.clear(); advance(4000); w, n = (work["written"] - w) / (len(Decoder.given) - n), len(Decoder.given) - n
    check("nothing is copied any more, and every picture is drawn at once", w < 60000 and n > 230 and drawn["n"] - t > 230 and max(late) < 1, (w, n, drawn["n"] - t, max(late)))
    ages = [int(x) for x in re.findall(r"a picture is decoded (\d+) ms after it came", the_log())]
    check("the decoder keeps no picture back until the next one comes", "as they are decoded: 0, it was 1" in the_log() and ages and max(ages) < 10, ages)
    check("each picture is whole; the decoder never gets a buffer that is on the screen or was until just now", good_rows() and not Share.failed, Share.failed[:5])
    place(3); advance(1500); check("in the tile too", seen() and drawn["at"] == place_of(8, 320, 748, 576), drawn["at"])
    place(2); advance(3000); check("off the screen: the graphics let go of the buffers before they are gone", Decoder.freed == 1 and not [a for a in Share.images.values() if a < Share.AT], Share.images)
    check("the mark for bad ends is gone", "direct-try" not in marks(), marks())
    place(4); check("back again: the new decoder's buffers", until(lambda: props["live"] == 2, 6000) and (advance(2500), seen())[1] and the_log().count("read as they should be") == 2, re.findall(r".*\[shared\].*", the_log()))
    check("and no mark while it is used again: the power may go at any time", "direct-try" not in marks(), marks())
    Car.unplug(); advance(2000); Car.connect(); check("and after the iPhone was unplugged", until(lambda: props["live"] == 2, 9000) and (advance(3500), seen())[1], props)
    for _ in range(3): Car.menu(0); advance(1500); Car.menu(Car.OTHER); advance(4000)
    check("and after the camera, three times", props["live"] == 2 and good_rows() and not Share.failed, (props, Share.failed[:5]))
    end_it(); check("the app ends while it is so: all is given back", not Share.pieces and not Share.images and "exit 0" in the_log() and marks() == ["share-good"] and "direct-try" not in os.listdir(real(HOME + "data")), (Share.pieces, Share.images))


def directother():
    put(HOME + "data\\share-good"); connected(); live(); advance(6000)
    check("graphics that cannot read the decoder's own buffers: found out unseen, and shared memory stays", drawn["shared"] and min(Share.seen) >= Share.AT and "own buffers: not used" in the_log() and all(a >= Share.AT for a in Share.images.values()) and good_rows() and not Share.failed, re.findall(r".*\[shared\].*", the_log()))


def directfew():
    put(HOME + "data\\share-good"); connected(); live(); advance(6000)
    check("a decoder that gives no more buffers: shared memory stays", drawn["shared"] and min(Share.seen) >= Share.AT and "no more than 6 buffers can be had" in the_log() and drawn["n"] > 300, re.findall(r".*\[(?:shared|video)\].*", the_log())[:9])


def directstart():
    [put(HOME + "data\\" + f) for f in ("share-good", "direct-try")]; connected(); live(); advance(6000)
    check("the last start ended with the decoder's own buffers: this one goes without them, but with shared memory", drawn["shared"] and min(Share.seen) >= Share.AT and "direct-try-2" in os.listdir(real(HOME + "data")) and Decoder.ports[1][4] == 6, os.listdir(real(HOME + "data")))


def sorting():
    connected(); live(); advance(5000); ages = [int(x) for x in re.findall(r"a picture is decoded (\d+) ms after it came", the_log())]
    check("a decoder that insists on sorting: pictures all the same, each a picture later", drawn["n"] > 200 and "as they are decoded: 80001019" in the_log() and ages and min(ages) >= 10, (drawn["n"], ages))


def reversing(name, first, wait):
    connected(); live(); advance(2000)
    ours = lambda: not Car.asked_menu and Car.stream and Car.get(Car.SCREEN + 0x1C) == 3 and props["live"] == 2 and tap()
    for after in (3, Car.OTHER, 2):
        Car.menu(first); advance(wait); check(name + ": the picture stops, and the page knows why", not Car.stream and props["lent"] == 1, props); n = len(Decoder.given)
        Car.menu(after); advance(300); check("it ends with %d: the page knows" % after, props["lent"] == 2, props)
        advance(2700); check("ours again, and the unit's own page was not asked for", ours() and len(Decoder.given) > n + 60, (props, Car.asked_menu, Car.says, len(Decoder.given) - n))
        advance(2000); check("and that is over", props["lent"] == 0, props); Car.menu(Car.OTHER); advance(3000); check("the menu says %d: still ours" % Car.OTHER, ours(), props)


def reverse(): reversing("the reversing camera", 0, 6000)
def reverse_call(): reversing("a call", 1, 3000)
def reverse_dark(): reversing("a dark screen", 4, 3000)
def reverse_short(): reversing("a short look back", 0, 250)


def reverse_end():
    connected(); live(); advance(2000)
    ours = lambda: not Car.asked_menu and Car.stream and Car.get(Car.SCREEN + 0x1C) == 3 and props["live"] == 2 and tap()
    Car.menu(0); advance(2000); Car.menu(1); advance(2000); Car.menu(3); advance(3000); check("a call during the camera", ours(), (props, Car.asked_menu))
    Car.menu(0); advance(2000); press(2, 0); advance(1000); 
    if OLD: check("not wanted any more meanwhile: the camera's end is waited for", Car.knows() and props["lent"] == 1, props); Car.menu(3); advance(5000); check("and the unit's own page is not asked for", not Car.asked_menu and Car.get(Car.SCREEN + 0x1C) == 0 and props["lent"] == 0, (Car.asked_menu, props))
    else: check("ended meanwhile: the note is as it was", Car.get(Car.STATUS) == 0 and props["lent"] == 0, (Car.get(Car.STATUS), props))


def camera_twice(word):
    """the camera comes on once more, at every moment around the one when the phone is asked for its screen again"""
    connected(); live(); bad = []
    for ms in range(476, 520, 4):
        Car.menu(0); advance(300); Car.menu(Car.OTHER); advance(ms); Car.menu(0); advance(60)
        for _ in range(30):
            advance(20)
            if Car.get(Car.SCREEN + 0x1C) not in ((1,) if OLD else (1, 2)): bad.append((ms, "the phone has the screen beside the camera", Car.get(Car.SCREEN + 0x1C))); break
        Car.menu(word)
        if not until(lambda: props["live"] == 2 and Car.stream, 6000): bad.append((ms, "CarPlay does not come back", props["live"])); live()
        if Car.asked_menu: bad.append((ms, "the menu is asked for the car's own page, which ends the app")); Car.asked_menu.clear()
    check("the camera keeps the screen, and CarPlay comes back by itself after it", not bad, bad)


def twice(): camera_twice(Car.OTHER)
def twice_word(): camera_twice(3)


def queuelock():
    """a program of the car's ended while it had the lock of DiPO.exe's queue, another while it had the ring's"""
    connected(); abandoned.update(("UI_FUNCDB_QUEUE_SYNC_FUNCTION_07", "DIPOQUEUELOCK")); live(); advance(3000)
    check("the phone is asked all the same, and the locks are given back", Car.stream and not held, held)


def notmade():
    """a unit whose picture lies under the window, and an app whose page is not made for that"""
    global QML
    QML = b""; start(); place(4); advance(1500); Car.connect(); advance(3000)
    check("it is told as another unit, and nothing is changed", props["car"] == -2 and not Car.written and not Plane.opened and not Plane.checked and "not made for that" in the_log(), (props, Car.written))


def reverse_late():
    """a 3.0's DiPO.exe is busy when the camera is over"""
    connected(); live(); advance(2000)
    for slow in (2000, 5000, 7000):
        Car.menu(0); advance(2000); Car.says.clear(); Car.relaxed = 0; Car.slow = slow; Car.menu(3)
        check("DiPO.exe is busy for %d ms at the end: the picture comes back, and the car's word is said once" % slow, until(lambda: props["live"] == 2, slow + 6000) and (Car.relaxed, Car.says) == (1, [3]) and not Car.asked_menu, (props["live"], Car.relaxed, Car.says, Car.asked_menu)); advance(2000)
    Car.menu(0); advance(2000); Car.slow = 60000; Car.menu(3)
    check("it is busy for a minute: the picture comes back after that", not until(lambda: props["live"] == 2, 55000) and until(lambda: props["live"] == 2, 15000) and not Car.asked_menu, (props, Car.asked_menu))


def reverse_twice():
    """the menu says "CarPlay" at the end of the camera, and it comes on once more, at every moment until the picture is back"""
    connected(); live(); bad = []
    for ms in list(range(0, 80, 4)) + list(range(450, 580, 9)) + list(range(530, 550)) + [900, 1200]:
        Car.menu(0); advance(300); Car.menu(3); advance(ms); Car.menu(0); n = len(Plane.opened); advance(400)
        if Plane.place or len(Plane.opened) > n or not Car.knows(): bad.append((ms, "beside the camera", Plane.place, Car.get(Car.STATUS), Car.get(Car.SCREEN + 0x1C)))
        Car.menu(3)
        if not until(lambda: props["live"] == 2, 6000): bad.append((ms, "CarPlay does not come back", props["live"])); live()
        if Car.asked_menu: bad.append((ms, "the unit's own page")); Car.asked_menu.clear()
    check("no picture is up beside it, CarPlay always comes back by itself, and the unit's own page never", not bad, bad)


def reverse_pending():
    """the camera comes on again just as it has gone off, and DiPO.exe has not come to that word yet when the app wants to say its own"""
    connected(); live(); advance(1500); n = len(Car.says); Car.menu(0); advance(1000); check("lent", props["lent"] == 1, props)
    Car.pending = True; Car.menu(3); advance(1500)
    check("the camera's word is not wiped out, and the phone is not asked", not Car.pending and not Car.wiped and Car.knows() and Car.says[n:] == [] and Plane.place is None, (Car.pending, Car.wiped, Car.says[n:]))
    Car.menu(3); check("after it the picture is back", until(lambda: props["live"] == 2, 6000) and not Car.asked_menu, (props, Car.asked_menu))


def owner2():
    """DiPO.exe notes the phone as owner 2, which on a 3.2 is a loan"""
    connected(); live(); advance(1500); Car.put(Car.SCREEN + 0x1C, 2); shown = Plane.shown; advance(1500)
    check("the picture goes on", props["lent"] == 0 and props["live"] == 2 and Plane.shown > shown, (props, Plane.shown - shown))
    Car.menu(2); advance(300); Car.put(Car.SCREEN + 0x1C, 2); advance(1000); check("and is not taken for a loan at the menu's next word either", props["lent"] == 0, props)


def reverse_gap():
    """DiPO.exe notes who has the screen before it notes the camera's word, and the app looks in between"""
    connected(); live(); advance(2500); Car.put(Car.SCREEN + 0x1C, 1); advance(100); check("that is not the phone's no", props["live"] in (1, 2), props)
    Car.menu(0); advance(1500); check("lent", props["lent"] == 1, props)
    Car.menu(3); check("after it the picture is back", until(lambda: props["live"] == 2, 6000) and not Car.asked_menu, (props, Car.asked_menu))


def reverse_popup():
    """the menu says something that a 3.0's DiPO.exe drops, just as the camera goes off"""
    connected(); live(); advance(1500); Car.menu(0); advance(1000); check("lent", props["lent"] == 1, props)
    w32(Car.QUEUE + 20, 0, 3); Car.said(3); w32(Car.QUEUE + 20, 0, 5); Car.said(5)
    check("the picture comes back all the same", until(lambda: props["live"] == 2, 8000) and not Car.asked_menu, (props, Car.asked_menu, Car.says))


def reverse_jam():
    """the queue is not free for three seconds when the camera goes off"""
    connected(); live(); advance(1500); Car.menu(0); advance(1000); check("lent", props["lent"] == 1, props)
    answers = Car.answers; w32(Car.QUEUE + 20, 0, 3); Car.said(3); Car.answers = False; w32(Car.QUEUE + 16, 2); advance(3000); w32(Car.QUEUE + 16, 0); Car.answers = answers
    check("the picture comes back all the same", until(lambda: props["live"] == 2, 8000) and not Car.asked_menu, (props, Car.asked_menu, Car.says))


def camerahomesees():
    """the page can see for three seconds that the camera has gone off, also if it is not in full view then"""
    connected(); camera_home(); Car.menu(3); advance(500); check("it is told", props["lent"] == 2, props); n = len(Car.says)
    advance(1500); check("and the phone is not asked meanwhile", props["lent"] == 2 and Car.says[n:] == [] and not Car.stream and not Car.asked_menu, (props, Car.says[n:]))
    check("in full view CarPlay is back", full_again(), props); advance(3000); check("and then it is over", props["lent"] == 0 and props["live"] == 2, props)


def saysno():
    """the phone says that the car has the screen right when it is asked: nobody but the phone has said anything, so it is not the camera"""
    connected(); said = Car.said

    def answered(v):
        said(v)
        if v == 3 and Car.said is answered: Car.said = said; Car.put(Car.SCREEN + 0x1C, 0); Car.put(Car.SCREEN + 8, 3, 500, 0, 0, 500)
    Car.said = answered; press(2, 1); check("it is asked again and shown, and the screen is not taken for lent", until(lambda: props["live"] == 2, 5000) and props["lent"] == 0, props)


kept_off = lambda: Car.get(Car.SCREEN + 0x1C) == 1 and Car.get(Car.STATUS) == Car.OTHER      # the screen is noted as lent, though the menu has said nothing of the kind
lent_for = lambda word: Car.get(Car.SCREEN + 0x1C) == 1 and Car.get(Car.STATUS) in (word, 3) and not Car.stream and Plane.place is None
back_now = lambda ms=9000: until(lambda: now_is("size", "live", "pictureHeight") == (2, 2, 856), ms) and not Car.asked_menu


def all_noted():
    check("then the screen is noted as the phone's, and the menu's word as before", Car.get(Car.SCREEN + 0x1C) == 3 and Car.get(Car.STATUS) == Car.OTHER, (Car.get(Car.SCREEN + 0x1C), Car.get(Car.STATUS)))
    advance(300); check("touches arrive", tap(), Car.touches)


def ends_well(): end_it(); check("the page is ended: the screen is the car's", "exit 0" in the_log() and Car.get(Car.SCREEN + 0x1C) == 0 and Car.get(Car.STATUS) == Car.OTHER and u32(Car.QUEUE + 16) == 0, (Car.get(Car.SCREEN + 0x1C), Car.get(Car.STATUS), the_log()[-300:]))


def takes_itself(*ms): connected(); Car.eager = list(ms); press(2, 1)


def takes():
    """seen in a car, with an iPhone that was new to it: it took the screen 0.1 s after it had been allowed to, and the car's own page came"""
    takes_itself(110); check("this app stays, and the picture comes at the first go", back_now(), (Car.asked_menu, Car.took_at, props))
    check("it had taken it by itself, while the screen was noted as lent, and was not asked", Car.took_at and Car.took_at[-1][1] == 1 and not Car.asked_phone and "has taken the screen by itself" in the_log(), (Car.took_at, Car.asked_phone)); all_noted(); ends_well()


def takescamera(word=0):
    """the camera or a call comes in that half second"""
    takes_itself(); check("the screen is noted as lent until the phone is asked", until(kept_off, 9000), Car.get(Car.SCREEN + 0x1C)); advance(60); Car.menu(word); advance(1500)
    check("then it is the car's: nothing is asked", lent_for(word) and not Car.asked_phone, (Car.get(Car.SCREEN + 0x1C), Car.get(Car.STATUS), Car.asked_phone)); advance(5000); check("and it stays so", lent_for(word) and not Car.asked_phone, Car.asked_phone)
    Car.menu(Car.OTHER); check("CarPlay comes afterwards", back_now(), (props, Car.asked_menu)); ends_well()


def takescall(): takescamera(1)


def takesmenu():
    """the driver opens the car's own CarPlay page in that half second"""
    takes_itself(); check("it waits", until(kept_off, 9000)); advance(60); Car.menu(3); advance(40)
    check("that counts: the screen is not noted as lent any more", Car.get(Car.SCREEN + 0x1C) != 1 and Car.get(Car.STATUS) == 3, (Car.get(Car.SCREEN + 0x1C), Car.get(Car.STATUS))); advance(700); check("nor later", Car.get(Car.SCREEN + 0x1C) != 1, Car.get(Car.SCREEN + 0x1C))


def takesend():
    """the app is closed in that half second"""
    takes_itself(); check("it waits", until(kept_off, 9000)); advance(60); ends_well()


def takesnew():
    """the iPhone begins a further session in that half second, which may never take the screen"""
    takes_itself(); check("it waits", until(kept_off, 9000)); advance(60); Car.tell(); check("it is allowed once more, and shown at the first go", back_now() and "says no" not in the_log(), props); advance(1000); ends_well()


def takeslate():
    """it does so just after it has been asked: as ever"""
    takes_itself(560); check("the picture comes", back_now() and len(Car.asked_phone) == 1, (Car.asked_menu, Car.asked_phone, props)); advance(1000); ends_well()


def says_no(yes_after=None, then=lambda: None):
    """an iPhone that says no when it is asked for the first time. yes_after: so many ms later it takes the screen by itself. Returns when it has said no: []: not yet"""
    said_no, answers = [], Car.phone_takes

    def answer(by_itself=False):
        if said_no or by_itself: return answers(by_itself)
        said_no.append(now); Car.put(Car.PHONE_SAYS, 2)
        if Car.get(Car.SCREEN + 0x1C) in (2, 3): Car.put(Car.SCREEN + 0x1C, 0)      # DiPO.exe notes the car as the owner; what the phone may do stays as it was
        if yes_after is not None: soon_done.append((now + yes_after, lambda: Car.event(Car.phone_took)))
        then()
    connected(); Car.phone_takes = answer; press(2, 1)
    return said_no


def noyes(ms=40):
    """seen in a car, with an iPhone that had only been there for a second: it said no 453 ms after it had been asked, and took the screen 40 ms later. The car's own page came, and the app ended"""
    said_no = says_no(ms); check("this app stays, and the picture comes", back_now() and len(said_no) == 1, (Car.asked_menu, Car.took_at, props))
    check("the screen was noted as lent when it took it, and it was not asked again", Car.took_at[-1][1] == 1 and len(Car.asked_phone) == 1 and "the iPhone says no" in the_log() and "has taken the screen by itself" in the_log(), (Car.took_at, Car.asked_phone)); all_noted(); ends_well()


def noyessoon(): noyes(12)
def noyeslate(): noyes(440)


def noyesnever():
    """it says no, and nothing more"""
    said_no = says_no(); check("the picture comes", back_now() and len(Car.asked_phone) == 2, (Car.asked_menu, Car.asked_phone, props)); check("it was asked again half a second after the no", 480 <= Car.asked_phone[1] - said_no[0] <= 700, (Car.asked_phone, said_no)); ends_well()


def noyesafter():
    """its yes comes once it has been asked again"""
    says_no(600); check("the picture comes", back_now(), (Car.asked_menu, Car.took_at, props)); advance(1000); ends_well()


def noyescamera(word=0):
    """the camera or a call comes in the half second after the no"""
    said_no = says_no(); check("the screen is noted as lent", until(lambda: said_no and kept_off(), 9000)); advance(60); Car.menu(word); advance(1500)
    check("then it is the car's: nothing is asked", lent_for(word) and len(Car.asked_phone) == 1, (Car.get(Car.SCREEN + 0x1C), Car.get(Car.STATUS), Car.asked_phone)); advance(5000); check("and it stays so", lent_for(word) and len(Car.asked_phone) == 1, Car.asked_phone)
    Car.menu(Car.OTHER); check("CarPlay comes afterwards", back_now(), (props, Car.asked_menu)); ends_well()


def noyescall(): noyescamera(1)


def noyesmenu():
    """the driver opens the car's own CarPlay page then"""
    said_no = says_no(); check("it waits", until(lambda: said_no and kept_off(), 9000)); advance(60); Car.menu(3); advance(40)
    check("that counts: the screen is not noted as lent any more", Car.get(Car.SCREEN + 0x1C) != 1 and Car.get(Car.STATUS) == 3, (Car.get(Car.SCREEN + 0x1C), Car.get(Car.STATUS))); advance(700); check("nor later", Car.get(Car.SCREEN + 0x1C) != 1, Car.get(Car.SCREEN + 0x1C))


def noyesend():
    """the app is closed then"""
    said_no = says_no(); check("it waits", until(lambda: said_no and kept_off(), 9000)); advance(60); ends_well()


def noyescovered():
    """the display goes to something else when it says no, and the menu says nothing of it"""
    said_no = says_no(then=lambda: setattr(Plane, "covered", True)); check("it has said no", until(lambda: said_no, 9000)); advance(4000); check("it is not asked meanwhile", len(Car.asked_phone) == 1, Car.asked_phone)
    Plane.covered = False; check("CarPlay comes when it is over", back_now(), (props, Car.asked_menu)); ends_well()


def noyesnew():
    """a further session begins then, which may never take it: it is allowed once more"""
    said_no = says_no(); check("it waits", until(lambda: said_no and kept_off(), 9000)); advance(60); Car.tell(); check("the picture comes", back_now(), (props, Car.asked_menu)); advance(1000); ends_well()


def reverse_left():
    """an app before this one broke off while the camera was on: "CarPlay" is still noted"""
    connected(); Car.menu(0); advance(300); Car.put(Car.STATUS, 3); Car.put(Car.INPUT + 0x38, 0); press(2, 1); advance(5000)
    check("the phone is not asked during the camera", not Car.asked_phone and Plane.place is None and props["lent"] == 1, (Car.asked_phone, props))
    Car.menu(3); check("after it the picture comes, and not the unit's own page", until(lambda: props["live"] == 2, 6000) and not Car.asked_menu, (props, Car.asked_menu))


def reverse_cross():
    """a call comes during the camera, and is over between two looks of the app"""
    connected(); live(); advance(1500); Car.menu(0); advance(1000); check("lent", props["lent"] == 1, props)
    Car.crossing = 1; Car.menu(1); check("the picture comes back", until(lambda: props["live"] == 2, 6000) and not Car.crossing, (props, Car.crossing))
    advance(4000); check("and the page is told that it is over", props["lent"] == 0, props)


def replugged(first=0, away=1000, there=3000, home=False, after=lambda: None):
    """the iPhone's connection ends and comes back while the camera or a call has the screen: seen in a car by mazzarin. DiPO.exe then has the car as the owner, though the menu's last word is still the camera's"""
    connected(); live(); advance(2000); Car.menu(first); advance(2000)
    if home: place(3); advance(1000)
    Car.unplug(); advance(away); Car.connect(); advance(there); n = len(Car.says); after(); Car.menu(3); advance(300)
    check("the menu says CarPlay at the end: the car's own page is not called up", not Car.asked_menu, (Car.asked_menu, props))
    if home: advance(5000); place(4)
    check("and the picture is back", until(lambda: props["live"] == 2 and Car.stream, 9000) and not Car.asked_menu and tap(), (Car.asked_menu, props)); return n
def camerareplug(): replugged()
def camerareplugsoon():
    """each moment at which the camera can end around the iPhone's return"""
    replugged(there=350)
    for there in (0, 100, 290, 310, 420, 700, 1200, 2500):
        Car.asked_menu.clear(); advance(3000); Car.menu(0); advance(1500); Car.unplug(); advance(700); Car.connect(); advance(there); Car.menu(3)
        check("%d ms after it connects" % there, until(lambda: props["live"] == 2 and Car.stream, 12000) and not Car.asked_menu, (Car.asked_menu, props))
def camerareplughome(): replugged(home=True)
def camerareplugcall(): replugged(1)
def camerareplugmoment(): replugged(away=5)
def camerareplugafter():
    """the camera ends while the iPhone is still away"""
    connected(); live(); advance(2000); Car.menu(0); advance(2000); Car.unplug(); advance(1500); check("the page says that there is no iPhone", now_is("car", "live") == (1, 0), props)
    Car.menu(3); advance(1500); check("nothing is lent any more", Car.get(Car.SCREEN + 0x1C) == 0 and Car.get(Car.STATUS) not in (0, 1) and props["lent"] != 1, (Car.get(Car.SCREEN + 0x1C), Car.get(Car.STATUS), props))
    Car.connect(); check("the iPhone comes back: so does the picture", until(lambda: props["live"] == 2 and Car.stream, 9000) and not Car.asked_menu and tap(), (Car.asked_menu, props))
    Car.menu(0); advance(2000); Car.menu(3); check("and after the next camera", until(lambda: props["live"] == 2 and Car.stream, 9000) and not Car.asked_menu, (Car.asked_menu, props))
def camerareplugend():
    connected(); live(); advance(2000); Car.menu(0); advance(2000); Car.unplug(); advance(1000); Car.connect(); advance(2000); timers.clear(); threads.append(gui); gui.wake, gui.then = now, lambda: 0; advance(3000)
    check("the app is closed meanwhile: the menu's word is the camera's again", Car.get(Car.STATUS) == 0 and "exit 0" in the_log(), Car.get(Car.STATUS))


def camera_home(first=0):
    """full view is left by the key for the home screen while the camera or a call has the screen. Later the menu says "CarPlay" all the same"""
    props["live"] == 2 or live(); advance(1500); n = len(Car.says); Car.menu(first); advance(2000); place(3); advance(1000)
    check("on the home screen meanwhile: nothing is said, and there is no picture", Car.says[n:] == [] and Plane.place is None and not Car.stream and props["live"] == 0, (Car.says[n:], Plane.place, props))
    return n


def not_called(n, name): check(name + ": the car's own page is not called up, and the car has the screen", not Car.asked_menu and not Car.stream and not Car.says[n:] and Car.get(Car.SCREEN + 0x1C) == 0 and props["live"] == 0 and props["lent"] == 0, (Car.asked_menu, Car.says[n:], Car.get(Car.SCREEN + 0x1C), props))
def full_again(): place(4); return until(lambda: props["live"] == 2 and Car.stream, 6000) and not Car.asked_menu


def camerahome():
    connected()
    for first, name in ((0, "the camera is over"), (1, "a call is over")):
        n = camera_home(first); Car.menu(3); advance(5000); not_called(n, name)
        check("and in full view CarPlay is back", full_again(), (props, Car.says[n:]))


def camerahomeback():
    connected(); n = camera_home(); place(4); advance(1500)
    check("in full view again, and the camera is still on: it is waited for", props["live"] == 1 and not Car.says[n:] and Plane.place is None and Car.knows(), (props, Car.says[n:]))
    Car.menu(3); check("after it the picture is back", until(lambda: props["live"] == 2, 6000) and not Car.asked_menu, (props, Car.says[n:]))


def camerahomecall():
    connected(); n = camera_home(); Car.menu(1); advance(2000); Car.menu(0); advance(2000); Car.menu(3); advance(5000); not_called(n, "a call too, and both are over")
    check("and in full view CarPlay is back", full_again(), props)


def camerahomeend():
    connected(); n = camera_home(); end_it(); advance(3000)
    check("then the app ends: the camera is noted again, and nothing is said", "exit 0" in the_log() and Car.get(Car.STATUS) == 0 and Car.get(Car.SCREEN + 0x1C) == 1 and not Car.says[n:], (Car.get(Car.STATUS), Car.says[n:]))
    Car.menu(3); advance(1500); check("and the car's own CarPlay page comes after it as ever", Car.asked_menu)


def camerahomeother():
    connected(); n = camera_home(); Car.menu(2); advance(4000); not_called(n, "the radio comes after it"); check("and that is noted", Car.get(Car.STATUS) == 2, Car.get(Car.STATUS))
    check("in full view CarPlay is back", full_again(), props)


def camerahomeunplug():
    connected(); camera_home(); Car.unplug(); advance(1000); Car.menu(Car.OTHER); advance(2000); place(4); Car.connect()
    check("the iPhone is unplugged meanwhile: the next one opens as ever", until(lambda: props["live"] == 2, 9000), props)


def early4():
    put(HOME + "data\\dim-60"); put(HOME + "data\\dim-chip"); put(HOME + "data\\map-try"); Dim.begin(); start(); place(3); press(2, 1); advance(500); Dim.server(); advance(500)
    Car.connect(); soon_done.clear(); Car.hum(); Car.put(Car.SESSION, 3); Dim.connect(); advance(400); Car.put(Car.SESSION, 4); Car.first_word(); then = now
    until(lambda: 3 in Car.says, 4000); check("an iPhone that has just connected is asked a second later: at once, the unit's own CarPlay page came", 950 <= now - then <= 1200, now - then)
    check("the choice of the video chip from 0.3.0 does not count any more", until(lambda: props["dim"] == 5, 5000) and "decoding on the processor" in the_log(), props)
    end_it(); check("an orderly end is not taken for one that the map has caused", not [f for f in os.listdir(real(HOME + "data")) if f.startswith(("map-try", "key-try"))], os.listdir(real(HOME + "data")))


def speed():
    """how much the program does for each picture, and for each second without one: read by test_speed.py. Counts, not times: the same on every PC"""
    def code(_uc, _at, size, _): work["code"] += size
    def write(_uc, _kind, _at, size, _value, _): work["written"] += size

    def measure(name, ms):
        for k in work: work[k] = 0
        late.clear(); came_, decoded, shown = len(Car.sent), len(Decoder.given), drawn.get("n", 0)
        advance(ms)
        got = dict(work, seconds=ms / 1000, came=len(Car.sent) - came_, decoded=len(Decoder.given) - decoded, drawn=drawn.get("n", 0) - shown, latest=max(late, default=0))
        print("count", name, json.dumps(got))

    uc.hook_add(UC_HOOK_BLOCK, code, begin=base, end=base + 0xFFFFFF)       # before anything runs: what is translated already is not counted
    uc.hook_add(UC_HOOK_MEM_WRITE, write, begin=HEAP, end=HEAP + HEAP_SIZE - 1)
    uc.hook_add(UC_HOOK_MEM_WRITE, write, begin=Share.AT, end=Share.AT + Share.SIZE - 1)
    put(HOME + "data\\share-good")                          # as it is from the second start on
    start(); place(4); advance(3000); measure("waiting", 4000)
    Car.connect(); advance(1200); live(); measure("first pictures", 500)      # these are copied in both ways in turn, later ones only in the unit's, as time stands still here
    advance(3000); measure("full view", 2000)
    place(3); advance(2000); measure("tile", 2000)
    place(2); advance(4000); measure("closed", 4000)



# ---- VL real ARM-state trampoline + DiPO memory ACK chain verification ----
IOFF = {"magic": 0, "lib": 8, "reader": 364, "showui_cb": 368, "ui_ring": 1024, "stream_gen": 1016, "ui_seq": 1020, "on": 1000, "url": 1160, "session": 1376, "sug_key_str": 988, "cmd_cb": 2452, "orig_cmd": 2456, "cmd_hook_sess": 2460, "suggest_key": 2464, "ui_pending_tok": 2468, "ui_pending_gen": 2472, "ui_acc_gen": 2476, "ui_acc_right": 2480, "retry_gen": 2484, "sizeof": 2488}
RIGHT_URL = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no"
TOP_URL = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no"
STUB_CB = Dim.LIB + 0xAE000
ACK_RES = Dim.LIB + 0xAE400


def _movw(rd, imm16): return 0xE3000000 | ((imm16 & 0xF000) << 4) | (rd << 12) | (imm16 & 0x0FFF)
def _movt(rd, imm16): return 0xE3400000 | ((imm16 & 0xF000) << 4) | (rd << 12) | (imm16 & 0x0FFF)


def build_ack_caller_words():
    """ARM-state stand-in for DipoClient.dll 0x9D50..0x9D5C (status->r0, resp->r1 when status==0 else 0, ctx->r2, mov lr,pc; mov pc,cb).
    Entry args: r0=cb, r1=status, r2=resp, r3=ctx; [sp_entry] = sp4 flag (0: sp%8==0, 1: sp%8==4 at call site)."""
    return [
        0xE92D41F0,                  # 0: push {r4, r5, r6, r7, r8, lr}   (sp = S - 24)
        0xE24DD010,                  # 1: sub sp, sp, #16                 (sp = S - 40)
        0xE1A0700D,                  # 2: mov r7, sp                      (r7 = frame base F = S - 40, callee-saved)
        0xE5871000,                  # 3: str r1, [r7, #0]                (status)
        0xE5872004,                  # 4: str r2, [r7, #4]                (resp)
        0xE5873008,                  # 5: str r3, [r7, #8]                (ctx)
        0xE587000C,                  # 6: str r0, [r7, #12]               (cb)
        0xE5973028,                  # 7: ldr r3, [r7, #40]               (sp4 flag at [S])
        0xE3530000,                  # 8: cmp r3, #0
        0x124DD004,                  # 9: subne sp, sp, #4                (sp4 -> sp = S-44 (%8==4); else S-40 (%8==0))
        0xE1A0600D,                  # 10: mov r6, sp                     (r6 = exact call-site SP, callee-saved)
        0xE3A04044,                  # 11: mov r4, #0x44                  (sentinel A)
        0xE3A05055,                  # 12: mov r5, #0x55                  (sentinel B)
        0xE597E000,                  # 13: ldr lr, [r7, #0]               (temp status for test)
        0xE35E0000,                  # 14: cmp lr, #0
        0xE5970000,                  # 15: ldr r0, [r7, #0]               (arg0 = status)
        0xE5971004,                  # 16: ldr r1, [r7, #4]               (arg1 = resp)
        0x13A01000,                  # 17: movne r1, #0                   (if status != 0: resp = NULL, as 0x9D4C)
        0xE5972008,                  # 18: ldr r2, [r7, #8]               (arg2 = ctx)
        0xE597300C,                  # 19: ldr r3, [r7, #12]              (r3 = cb, even -> ARM state)
        0xE1A0E00F,                  # 20: mov lr, pc                     (lr = addr(20)+8 = addr(22), ARM even!)
        0xE1A0F003,                  # 21: mov pc, r3                     (jump to cb in ARM state)
        # ---- cb returns here in ARM state (lr = addr(22)) ----
        0xE1A0D006,                  # 22: mov sp, r6                     (restore call-site sp before flag compares)
        _movw(8, ACK_RES & 0xFFFF),   # 23: movw r8, lo(ACK_RES)
        _movt(8, (ACK_RES >> 16) & 0xFFFF),  # 24: movt r8, hi(ACK_RES)
        0xE5880000,                  # 25: str r0, [r8, #0]               (cb return value)
        0xE3A03000,                  # 26: mov r3, #0
        0xE3540044,                  # 27: cmp r4, #0x44
        0x13A03001,                  # 28: movne r3, #1
        0xE5883004,                  # 29: str r3, [r8, #4]               (bad_r4 flag)
        0xE3A03000,                  # 30: mov r3, #0
        0xE3550055,                  # 31: cmp r5, #0x55
        0x13A03001,                  # 32: movne r3, #1
        0xE5883008,                  # 33: str r3, [r8, #8]               (bad_r5 flag)
        0xE3A03000,                  # 34: mov r3, #0
        0xE15D0006,                  # 35: cmp sp, r6
        0x13A03001,                  # 36: movne r3, #1
        0xE588300C,                  # 37: str r3, [r8, #12]              (bad_sp flag)
        0xE10F3000,                  # 38: mrs r3, cpsr
        0xE2033020,                  # 39: and r3, r3, #0x20              (Thumb bit after return, should be 0)
        0xE5883010,                  # 40: str r3, [r8, #16]
        0xE597E024,                  # 41: ldr lr, [r7, #36]              (saved original LR at [S - 4] = [F + 36])
        0xE287D010,                  # 42: add sp, r7, #16                (sp = F + 16 = S - 24 = saved r4..r8 block)
        0xE8BD01F0,                  # 43: pop {r4, r5, r6, r7, r8}
        0xE12FFF1E,                  # 44: bx lr                          (returns to Dim.LIB + 0x1622C -> BACK|1)
    ]


# Self-verify stub encodings with Capstone before anything runs
_mdt_stub = __import__("capstone").Cs(__import__("capstone").CS_ARCH_ARM, __import__("capstone").CS_MODE_ARM)
_dec = list(_mdt_stub.disasm(struct.pack("<%dI" % len(build_ack_caller_words()), *build_ack_caller_words()), STUB_CB))
assert len(_dec) == 45 and all(x.address == STUB_CB + 4 * i for i, x in enumerate(_dec)), "ARM caller stub encoding gap!"
assert _dec[0].mnemonic == "push" and _dec[20].mnemonic == "mov" and _dec[21].mnemonic == "mov" and _dec[44].mnemonic == "bx", [x.mnemonic for x in _dec]


def install_ack_stub(d):
    w32(STUB_CB, *build_ack_caller_words())
    w32(ACK_RES, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF)


def deliver_ack(cb, status, resp, ctx, sp4=0):
    """Calls real injected ARM trampoline cb from our DiPO-region ARM caller stub via Dim.enter (ARM state).
    Asserts callback never strayed into Lysview EXE and ABI/stack/instruction-state preserved."""
    assert cb and cb % 4 == 0 and Dim.ROOM <= cb < Dim.END, ("cb not aligned/in DiPO room", hex(cb))
    assert Dim.ROOM <= ctx < Dim.END, ("ctx not in DiPO room", hex(ctx))
    w32(ACK_RES, 0xDEAD0001, 1, 1, 1, 1)
    Dim.strayed.clear()
    Dim.enter(STUB_CB, (cb, status & 0xFFFFFFFF, resp & 0xFFFFFFFF, ctx), {0: sp4})
    r0, bad_r4, bad_r5, bad_sp, cpsr_t = struct.unpack("<5I", uc.mem_read(ACK_RES, 20))
    ok = (r0 == 0 and bad_r4 == 0 and bad_r5 == 0 and bad_sp == 0 and cpsr_t == 0 and not Dim.strayed)
    check("ACK trampoline ABI/sp/alarm clean (cb in DiPO, status=%d sp4=%d, r0=%d bad(r4,r5,sp)=%d,%d,%d strayed=%d)" % (s32(status), sp4, r0, bad_r4, bad_r5, bad_sp, len(Dim.strayed)),
          ok, (hex(cb), hex(ctx), r0, bad_r4, bad_r5, bad_sp, cpsr_t, Dim.strayed[:5]))


def vl_showuis():
    u = Dim.told["displays"][-1]["uuid"] if Dim.told and Dim.told.get("displays") else "b8000000-5056-4d41-8000-0000000000b8"
    return [c for c in Dim.commands if c.get("type") == "showUI" and c.get("params", {}).get("uuid") == u]


def vl_prime_call():
    """the single showUI sent with a completion callback (cb != 0), or None"""
    found = [t for t in Dim.cmd_calls if t[0].get("type") == "showUI" and t[1]]
    return found


def vl_first_prime_session(pictures=40):
    map_on(30, pictures=pictures)
    until(lambda: len(vl_prime_call()) >= 1 and Dim.given >= 1, 6000)
    advance(300)



SUG_CALLER = Dim.LIB + 0xAF000
SUG_RES = Dim.LIB + 0xAF400
ORIG_CB = Dim.LIB + 0xB0000
ORIG_RES = Dim.LIB + 0xB0400
ORIG_CFG = Dim.LIB + 0xB0800
SUG_OUT_PTR = Dim.LIB + 0xB0C00


def _movw(rd, imm16):
    assert 0 <= imm16 < 65536
    return 0xE3000000 | ((imm16 & 0xF000) << 4) | (rd << 12) | (imm16 & 0x0FFF)


def _movt(rd, imm16):
    assert 0 <= imm16 < 65536
    return 0xE3400000 | ((imm16 & 0xF000) << 4) | (rd << 12) | (imm16 & 0x0FFF)


def _ls(load, rt, rn, byte_off):
    assert 0 <= byte_off < 4096 and 0 <= rt < 16 and 0 <= rn < 16
    return 0xE5800000 | (0x00100000 if load else 0) | (rn << 16) | (rt << 12) | byte_off


def build_sug_caller_words():
    """ARM caller mimicking DipoClient 0x39AC-0x39D0 / 0xE170-0xE190.
    Entry args: r0=cb, r1=session, r2=type_s, r3=params; [sp_entry+0]=out_ptr ptr, [sp_entry+4]=ctx, [sp_entry+8]=sp4.
    Frame F = sp after push(24B)+sub(24B) = S - 48. [F+44] = saved lr ([S-4]), [F+48]=[S], [F+52]=[S+4], [F+56]=[S+8].
    """
    w = []
    w += [0xE92D41F0]                   # push {r4, r5, r6, r7, r8, lr}
    w += [0xE24DD018]                   # sub sp, sp, #24
    w += [0xE1A0700D]                   # mov r7, sp (r7 = F)
    for i in range(4): w.append(_ls(False, i, 7, 4 * i))   # [F+0..12] = r0..r3 (cb, session, type_s, params)
    w.append(_ls(True, 3, 7, 48))       # ldr r3, [r7, #48] (out_ptr ptr)
    w.append(_ls(False, 3, 7, 20))      # str r3, [r7, #20]
    w.append(_ls(True, 3, 7, 52))       # ldr r3, [r7, #52] (ctx)
    w.append(_ls(False, 3, 7, 24))      # str r3, [r7, #24]
    w.append(0xE24DD010)                # sub sp, sp, #16 (call-args scratch below F, never overlaps [F+0..24])
    w.append(_ls(True, 3, 7, 56))       # ldr r3, [r7, #56] (sp4 flag)
    w.append(0xE3530000)                # cmp r3, #0
    w.append(0x124DD004)                # subne sp, sp, #4
    w.append(0xE1A0600D)                # mov r6, sp (r6 = exact call-site sp)
    w.append(_ls(True, 3, 7, 20)); w.append(_ls(False, 3, 13, 0))   # [sp+0] = out_ptr ptr (rn=13 sp)
    w.append(_ls(True, 3, 7, 24)); w.append(_ls(False, 3, 13, 4))   # [sp+4] = ctx
    w += [0xE3A04044, 0xE3A05055]       # mov r4, #0x44 ; mov r5, #0x55 (sentinels)
    w.append(_ls(True, 0, 7, 4))        # ldr r0, [r7, #4] (session)
    w.append(_ls(True, 1, 7, 8))        # ldr r1, [r7, #8] (type_s)
    w.append(0xE3A02000)                # mov r2, #0
    w.append(_ls(True, 3, 7, 12))       # ldr r3, [r7, #12] (params)
    w.append(_ls(True, 12, 7, 0))       # ldr ip, [r7, #0] (cb)
    w += [0xE1A0E00F, 0xE1A0F00C]       # mov lr, pc ; mov pc, ip
    ret_idx = len(w)
    w += [_movw(8, SUG_RES & 0xFFFF), _movt(8, (SUG_RES >> 16) & 0xFFFF)]
    w.append(_ls(False, 0, 8, 0))        # str r0, [r8, #0]  (cb return r0)
    w += [0xE3540044, 0x13A03001, 0x03A03000]; w.append(_ls(False, 3, 8, 4))   # [r8+4] = bad_r4
    w += [0xE3550055, 0x13A03001, 0x03A03000]; w.append(_ls(False, 3, 8, 8))   # [r8+8] = bad_r5
    w += [0xE15D0006, 0x13A03001, 0x03A03000]; w.append(_ls(False, 3, 8, 12))  # [r8+12] = bad_sp (sp != r6)
    w += [0xE10F3000, 0xE2033020]; w.append(_ls(False, 3, 8, 16))              # [r8+16] = cpsr Thumb bit
    w.append(_ls(False, 6, 8, 20))       # str r6, [r8, #20] (caller call-site sp value)
    w.append(0xE0463007)                # sub r3, r6, r7
    w.append(_ls(False, 3, 8, 24))       # str r3, [r8, #24] (sp - F = -16 or -20)
    w.append(_ls(True, 14, 7, 44))      # ldr lr, [r7, #44] (original lr at [S-4])
    w.append(0xE287D018)                # add sp, r7, #24 (sp = S - 24)
    w += [0xE8BD01F0, 0xE12FFF1E]       # pop {r4, r5, r6, r7, r8} ; bx lr
    return ret_idx, w


def build_orig_cb_words():
    w = [0xE92D4010]                    # push {r4, lr} (entry sp+0 is now [sp+8], entry sp+4 is [sp+12])
    w += [_movw(4, ORIG_RES & 0xFFFF), _movt(4, (ORIG_RES >> 16) & 0xFFFF)]
    w.append(_ls(True, 12, 4, 0)); w.append(0xE28CC001); w.append(_ls(False, 12, 4, 0))  # count++
    for i in range(4): w.append(_ls(False, i, 4, 4 + 4 * i))  # r0..r3 at [ORIG_RES+4..16]
    w.append(_ls(True, 12, 13, 8)); w.append(_ls(False, 12, 4, 20))   # entry [sp+0] (out_ptr ptr) -> +20
    w.append(_ls(True, 12, 13, 12)); w.append(_ls(False, 12, 4, 24))  # entry [sp+4] (ctx) -> +24
    w.append(_ls(False, 14, 4, 28))      # lr -> +28
    w.append(0xE28DC008); w.append(_ls(False, 12, 4, 32))   # add r12, sp, #8 (entry sp); str r12, [r4, #32]
    w.append(_ls(True, 12, 4, 20)); w.append(_ls(True, 12, 12, 0)); w.append(_ls(False, 12, 4, 36))  # *out_ptr before -> +36
    w.append(_ls(True, 12, 4, 20)); w += [_movw(14, 0x7777), _movt(14, 0x7777)]; w.append(_ls(False, 14, 12, 0))  # *out_ptr = 0x77777777
    w += [_movw(14, ORIG_CFG & 0xFFFF), _movt(14, (ORIG_CFG >> 16) & 0xFFFF)]
    w.append(_ls(True, 0, 14, 0))       # ldr r0, [lr] (configured return value)
    w.append(0xE8BD8010)                # pop {r4, pc}
    return w


_SUG_RET_IDX, _SUG_CALLER_W = build_sug_caller_words()
_ORIG_CB_W = build_orig_cb_words()
SUG_RET_ADDR = SUG_CALLER + 4 * _SUG_RET_IDX
_md_sug = __import__("capstone").Cs(__import__("capstone").CS_ARCH_ARM, __import__("capstone").CS_MODE_ARM)
_d1 = list(_md_sug.disasm(struct.pack("<%dI" % len(_SUG_CALLER_W), *_SUG_CALLER_W), SUG_CALLER))
_d2 = list(_md_sug.disasm(struct.pack("<%dI" % len(_ORIG_CB_W), *_ORIG_CB_W), ORIG_CB))
assert len(_d1) == len(_SUG_CALLER_W) and all(x.address == SUG_CALLER + 4 * i for i, x in enumerate(_d1)), "SUG_CALLER ARM encoding gap!"
assert len(_d2) == len(_ORIG_CB_W) and all(x.address == ORIG_CB + 4 * i for i, x in enumerate(_d2)), "ORIG_CB ARM encoding gap!"


def install_sug_stubs(d):
    w32(SUG_CALLER, *_SUG_CALLER_W)
    w32(ORIG_CB, *_ORIG_CB_W)
    w32(ORIG_RES, *([0] * 10))
    w32(ORIG_CFG, 0x1234ABCD)


def call_session_cmd_via_stub(cb_slot, session, type_s, params, out_init, ctx_val=0x55667788, sp4=0):
    """Calls MEM(session+0x2C) trampoline through our ARM DiPO-style caller; checks r4/r5/sp/cpsr/strayed on every call."""
    assert cb_slot and cb_slot % 4 == 0 and Dim.ROOM <= cb_slot < Dim.END, ("bad cmd cb slot", hex(cb_slot))
    w32(SUG_OUT_PTR, out_init)
    w32(SUG_RES, *([0xFFFFFFFF] * 7))
    Dim.strayed.clear()
    Dim.enter(SUG_CALLER, (cb_slot, session, type_s, params), {0: SUG_OUT_PTR, 4: ctx_val, 8: sp4})
    sr = struct.unpack("<7I", uc.mem_read(SUG_RES, 28))
    r0, bad4, bad5, badsp, cpsr_t, caller_sp, sp_minus_f = sr
    ok = (bad4 == 0 and bad5 == 0 and badsp == 0 and cpsr_t == 0 and not Dim.strayed and s32(sp_minus_f) == (-20 if sp4 else -16))
    check("cmd trampoline ABI caller-side clean (r0=%s sp4=%d bad(r4,r5,sp)=%d,%d,%d thumb=%d strayed=%d)" % (
        hex(r0), sp4, bad4, bad5, badsp, cpsr_t, len(Dim.strayed)), ok, (sr, Dim.strayed[:5]))
    return r0, u32(SUG_OUT_PTR), caller_sp


def vmsug():
    """End-to-end VM machine-code verification:
    - /info 3D showsInstruments (cluster 3D camera, no nightMode/features override)
    - into.c patches inside_cmd_arm literal marker with exact DiPO inside* p
    - [session+0x2C] command slot hooked idempotently to ARM cmd_cb, orig_cmd saved
    - suggestUI ACKed HTTP-200 style (r0=0, *out_reply=0) without stock callback; prime->ACK->topAligned chain & -6723 fallback;
      gen==0 ACK-only; in-flight prime not duplicated; suggest_key cached once and CF_EQUAL compares string content not handle
    - map OFF or non-suggestUI commands pure-tail-jump to original callback with bit-identical r0-r3/[sp]/[sp+4]/sp/lr and return value.
    """
    map_on(30, pictures=60)
    install_sug_stubs(Dim)
    d = Dim
    screen = d.told["displays"][-1]
    check("vmsug /info 3D properties=['Instrument Cluster','showsInstruments'] and no nightMode/features override",
          screen.get("properties") == ["Instrument Cluster", "showsInstruments"] and "nightMode" not in screen and "features" not in screen, screen)

    until(lambda: len(vl_prime_call()) >= 1, 6000)
    advance(200)
    prim0 = vl_prime_call()
    check("vmsug initial first-IDR prime showUI present", len(prim0) == 1, len(prim0))
    p = u32(prim0[0][2] + 12)
    cmd_cb = u32(p + IOFF["cmd_cb"])
    check("inside struct magic VN 0x50414D3A, cmd_cb is aligned ARM code in DiPO RAM and != showui_cb",
          u32(p + IOFF["magic"]) == 0x50414D3A and Dim.ROOM <= cmd_cb < d.END and cmd_cb % 4 == 0 and cmd_cb != u32(p + IOFF["showui_cb"]),
          (hex(p), hex(u32(p + IOFF["magic"])), hex(cmd_cb), hex(u32(p + IOFF["showui_cb"]))))

    # Verify into.c patched the exact literal word that cmd_cb's ldr r0, [pc, #imm] loads
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM); md.detail = True
    arm_ins = list(md.disasm(bytes(uc.mem_read(cmd_cb, 44)), cmd_cb))
    ldr0 = [x for x in arm_ins if x.mnemonic == "ldr" and x.op_str.startswith("r0, [pc")][0]
    lit_addr = (ldr0.address + 8) + ldr0.operands[1].mem.disp
    check("into.c literal patch: cmd_cb ldr r0 literal address holds exact DiPO inside* p",
          lit_addr % 4 == 0 and u32(lit_addr) == p, (hex(lit_addr), hex(u32(lit_addr)), hex(p)))

    # Settle initial prime so no prime is in flight
    deliver_ack(prim0[0][1], 0, 0, prim0[0][2], sp4=0)
    advance(300)
    check("initial prime chain settled: [RIGHT_URL, TOP_URL]", [c["params"].get("url") for c in vl_showuis()] == [RIGHT_URL, TOP_URL],
          [c["params"].get("url") for c in vl_showuis()])
    check("prime in-flight cleared after ACK", u32(p + IOFF["ui_pending_tok"]) == 0, u32(p + IOFF["ui_pending_tok"]))

    # Hook installation through real inside_on_setup and inside_on_session
    w32(d.SESSION + d.at["s_ui"], d.LIB + d.at["ui"])
    w32(d.SESSION + 0x48, d.LIB + 0x74E2C)
    w32(d.SESSION + 0x2C, ORIG_CB)
    # inside_on_setup checks S_SETUP == thunk[HOOK_SETUP] after session hook; run Dim.setup when hooked, or Dim.session to install:
    # Use Dim.session (calls inside_on_session which sets S_SETUP then hook_session_cmd)
    Dim.session(1)
    check("hook_session_cmd via inside_on_session wrote cmd_cb into [SESSION+0x2C] and saved ORIG_CB",
          u32(d.SESSION + 0x2C) == cmd_cb and u32(p + IOFF["orig_cmd"]) == ORIG_CB and u32(p + IOFF["cmd_hook_sess"]) == d.SESSION,
          (hex(u32(d.SESSION + 0x2C)), hex(u32(p + IOFF["orig_cmd"])), hex(cmd_cb)))

    # Idempotency: same session slot called again -> orig_cmd never overwritten with cmd_cb
    Dim.setup({"sourceVersion": "1"})       # triggers inside_on_setup -> hook_session_cmd while slot already cmd_cb
    Dim.session(1)                          # triggers inside_on_session again on same session slot
    check("repeated hook_session_cmd / sessionCreated on same session is idempotent (orig_cmd stays ORIG_CB)",
          u32(d.SESSION + 0x2C) == cmd_cb and u32(p + IOFF["orig_cmd"]) == ORIG_CB, (hex(u32(p + IOFF["orig_cmd"])),))

    # Slot signature mismatch guard: corrupt s_ui signature -> must NOT overwrite SESSION+0x2C
    w32(d.SESSION + 0x2C, ORIG_CB)
    w32(d.SESSION + d.at["s_ui"], 0x12345678)
    Dim.setup({"sourceVersion": "1"})
    check("hook_session_cmd refuses session whose s_ui slot signature does not match stock ui function",
          u32(d.SESSION + 0x2C) == ORIG_CB, hex(u32(d.SESSION + 0x2C)))
    w32(d.SESSION + d.at["s_ui"], d.LIB + d.at["ui"])
    Dim.setup({"sourceVersion": "1"})
    check("hook_session_cmd re-arms cleanly once signature restored", u32(d.SESSION + 0x2C) == cmd_cb, hex(u32(d.SESSION + 0x2C)))

    # --- Part A: stream_gen == 0 (before first IDR): ACK only, *out_reply=0, no showUI, CF_EQUAL by content + cache once ---
    saved_gen = u32(p + IOFF["stream_gen"])
    w32(p + IOFF["stream_gen"], 0)
    d.commands.clear(); d.cmd_calls.clear(); w32(ORIG_RES, 0)
    w32(ORIG_CFG, 0x1234ABCD)
    type_s_a = d.new("suggestUI")
    r0, oval, _ = call_session_cmd_via_stub(u32(d.SESSION + 0x2C), d.SESSION, type_s_a, 0x11110001, 0x11112222, sp4=0)
    sk1 = u32(p + IOFF["suggest_key"])
    check("suggestUI before stream (gen=0): r0=0, *out_reply=0, stock callback NOT called, NO showUI sent",
          r0 == 0 and oval == 0 and u32(ORIG_RES) == 0 and vl_showuis() == [], (r0, oval, u32(ORIG_RES), vl_showuis()))
    check("suggest_key cached CFString is fresh handle != incoming type handle (CF_EQUAL compares content, not pointer), value='suggestUI', refcount 1",
          sk1 != 0 and sk1 != type_s_a and sk1 in d.things and d.things[sk1][0] == "suggestUI" and d.things[sk1][1] == 1,
          (hex(sk1), hex(type_s_a), d.things.get(sk1)))
    type_s_b = d.new("suggestUI")
    r0b, ovalb, _ = call_session_cmd_via_stub(u32(d.SESSION + 0x2C), d.SESSION, type_s_b, 0x11110002, 0x33334444, sp4=1)
    check("second suggestUI reuses cached suggest_key handle (no recreate) and still r0=0/*out_reply=0",
          r0b == 0 and ovalb == 0 and u32(p + IOFF["suggest_key"]) == sk1 and d.things[sk1][1] == 1, (r0b, ovalb, hex(u32(p + IOFF["suggest_key"]))))
    w32(p + IOFF["stream_gen"], saved_gen)

    # --- Part B: live suggestUI -> Right(chain=1) -> ACK(status=0) -> topAligned(chain=0); in-flight dedup; -6723 fallback; force_reprime ---
    d.commands.clear(); d.cmd_calls.clear()
    r0, oval, _ = call_session_cmd_via_stub(u32(d.SESSION + 0x2C), d.SESSION, d.new("suggestUI"), 0x22220001, 0xCAFEBABE, sp4=1)
    urls1 = [c["params"].get("url") for c in vl_showuis()]
    prim1 = vl_prime_call()
    check("suggestUI with stream_gen live: r0=0, *out_reply=0, sends EXACTLY [RIGHT_URL] (chain=1, cb!=0) and no immediate TOP_URL",
          r0 == 0 and oval == 0 and urls1 == [RIGHT_URL] and len(prim1) == 1 and prim1[0][1] != 0 and prim1[0][2] != 0, (r0, oval, urls1, len(prim1)))

    # Second suggestUI while prime is in flight -> must not pile up a second prime
    r0i, oi, _ = call_session_cmd_via_stub(u32(d.SESSION + 0x2C), d.SESSION, d.new("suggestUI"), 0x22220002, 0xCAFE0002, sp4=0)
    check("suggestUI while prime in flight: r0=0/out=0 and prime_in_flight gate prevents duplicate prime",
          r0i == 0 and oi == 0 and [c["params"].get("url") for c in vl_showuis()] == [RIGHT_URL], [c["params"].get("url") for c in vl_showuis()])

    deliver_ack(prim1[0][1], 0, 0, prim1[0][2], sp4=1)
    urls2 = [c["params"].get("url") for c in vl_showuis()]
    last_cb_ctx = [(t[1], t[2]) for t in Dim.cmd_calls if t[0].get("type") == "showUI"][-1]
    check("ACK(status=0) on suggestUI prime chains EXACTLY [RIGHT_URL, TOP_URL] with followup (cb=0, ctx=0)",
          urls2 == [RIGHT_URL, TOP_URL] and last_cb_ctx == (0, 0), (urls2, last_cb_ctx))

    # suggestUI again even though Right was already accepted -> force_reprime=1 sends Right again (luka suggestUI reason)
    r0c, ovalc, _ = call_session_cmd_via_stub(u32(d.SESSION + 0x2C), d.SESSION, d.new("suggestUI"), 0x22220003, 0xCAFE0003, sp4=0)
    urls3 = [c["params"].get("url") for c in vl_showuis()]
    prim2 = [t for t in vl_prime_call() if t[2] != prim1[0][2] or True]
    active_prims = vl_prime_call()
    check("second suggestUI (already_acc=1 but force_reprime=1) sends Right prime again and returns 0/out=0",
          r0c == 0 and ovalc == 0 and urls3 == [RIGHT_URL, TOP_URL, RIGHT_URL] and len(active_prims) == 2, (urls3, len(active_prims)))
    # deliver ACK with kCanceledErr (-6723): luka does NOT ignore it -> falls back to topAligned once
    cb2, ctx2 = active_prims[-1][1], active_prims[-1][2]
    deliver_ack(cb2, -6723, 0, ctx2, sp4=1)
    urls4 = [c["params"].get("url") for c in vl_showuis()]
    check("suggestUI prime ACK status=-6723 falls back to TOP_URL (luka semantics, fixes VL stuck chain)",
          urls4 == [RIGHT_URL, TOP_URL, RIGHT_URL, TOP_URL] and u32(ctx2) == 0, urls4)

    # --- Part C: map OFF pass-through (suggestUI also passes to stock when p->on==0), bit-exact ABI ---
    w32(p + IOFF["on"], 0)
    d.commands.clear()
    for idx, (tname, out_init, ret_val, sp4) in enumerate((
            ("suggestUI", 0xCAFE1111, 0x1234ABCD, 0),
            ("suggestUI", 0xCAFE2222, -6714, 1))):
        w32(ORIG_RES, *([0] * 10))
        w32(ORIG_CFG, ret_val & 0xFFFFFFFF)
        t_h = d.new(tname)
        ctx_val = 0x55660000 + idx
        params_val = 0x77880000 + idx
        rr, oval, csp = call_session_cmd_via_stub(u32(d.SESSION + 0x2C), d.SESSION, t_h, params_val, out_init, ctx_val, sp4)
        or_ = struct.unpack("<10I", uc.mem_read(ORIG_RES, 40))
        exact = (rr == (ret_val & 0xFFFFFFFF)
                 and or_[0] == 1 and or_[1] == d.SESSION and or_[2] == t_h and or_[3] == 0 and or_[4] == params_val
                 and or_[5] == SUG_OUT_PTR and or_[6] == ctx_val and or_[7] == SUG_RET_ADDR and or_[8] == csp
                 and or_[9] == out_init and oval == 0x77777777)
        check("map OFF pass-through #%d (%s ret=%d sp4=%d): orig_cb called 1x with bit-identical r0-r3/[sp]/[sp+4]/sp/lr, out untouched before orig, exact return value"
              % (idx, tname, ret_val, sp4), exact, (hex(rr), or_, hex(oval)))
    check("map OFF pass-through emitted zero HU showUI commands", not vl_showuis(), vl_showuis())

    # --- Part D: map ON non-suggestUI commands pass through unchanged, suggest_key cache untouched ---
    w32(p + IOFF["on"], 1)
    sk_before = u32(p + IOFF["suggest_key"])
    for idx, (tname, out_init, ret_val, sp4) in enumerate((
            ("disableBluetooth", 0x51510001, -6714, 0),
            ("hidSetInputMode", 0x51510002, 0, 1),
            ("forceKeyFrame", 0x51510003, 0x1234ABCD, 0),
            ("requestUI", 0x51510004, 5, 1))):
        d.commands.clear(); d.cmd_calls.clear(); w32(ORIG_RES, *([0] * 10))
        w32(ORIG_CFG, ret_val & 0xFFFFFFFF)
        t_h = d.new(tname)
        params_h = d.new({"type": tname, "idx": idx})
        ctx_val = 0x99000000 + idx
        rr, oval, csp = call_session_cmd_via_stub(u32(d.SESSION + 0x2C), d.SESSION, t_h, params_h, out_init, ctx_val, sp4)
        or_ = struct.unpack("<10I", uc.mem_read(ORIG_RES, 40))
        exact = (rr == (ret_val & 0xFFFFFFFF)
                 and or_[0] == 1 and or_[1] == d.SESSION and or_[2] == t_h and or_[3] == 0 and or_[4] == params_h
                 and or_[5] == SUG_OUT_PTR and or_[6] == ctx_val and or_[7] == SUG_RET_ADDR and or_[8] == csp
                 and or_[9] == out_init and oval == 0x77777777)
        check("map ON non-suggestUI '%s' pass-through #%d bit-exact to original callback" % (tname, idx),
              exact and not d.commands and u32(p + IOFF["suggest_key"]) == sk_before, (exact, d.commands, rr, or_))

    # --- Part E: self-loop / empty-orig safety guards (never jump to 0 or self, never recurse) ---
    for bad_orig in (cmd_cb, 0):
        w32(p + IOFF["orig_cmd"], bad_orig)
        r0g, ovalg, _ = call_session_cmd_via_stub(u32(d.SESSION + 0x2C), d.SESSION, d.new("suggestUI"), 0, 0xABCD0001, sp4=0)
        check("guard orig_cmd=%s returns safely r0=0 without self-loop or jump-to-0" % hex(bad_orig), r0g == 0, (r0g, ovalg))
    w32(p + IOFF["orig_cmd"], ORIG_CB)

    check("vmsug never strayed into Lysview EXE throughout all trampoline runs", not Dim.strayed, Dim.strayed[:5])



def vhmap():
    """VL dedicated machine-code verification: 640x480 30fps, 1:1 full-bleed, luka initialURL=Right + first-IDR showUI(Right)->ACK->showUI(topAligned), no 400ms blind timer."""
    map_on(60, pictures=100); advance(1200); live()
    check("VL map live on driver display (dim==5)", until(lambda: props["dim"] == 5, 3000), props)
    until(lambda: Dim.given == 100, 9000); advance(400)
    ok, lums = plane_top_bottom_bands()
    check("VL full-bleed: top band flush at rows 0..7 and bottom band flush at 472..479 (NO black borders)", ok, lums)
    check("VL row remap matches exact model at every cell (max brightness diff < 12)", look_at(99) < 12, look_at(99))
    advance(6000)
    ts = sorted(t for t, a, _ in Dim.led if a in (0x220, 0x224))
    diffs = [b - a for a, b in zip(ts, ts[1:]) if b - a > 0]
    check("VL dashboard display layer addresses only 0x220/0x224 and map throttle interval >= 29ms (30fps gear, not 60fps)",
          (not diffs or min(diffs) >= 29) and props.get("dimRate") == 30, (len(ts), min(diffs) if diffs else None))
    # Before any ACK: ONLY rightAligned prime must exist, no blind timer topAligned
    sh = vl_showuis()
    sh_urls = [c["params"].get("url") for c in sh]
    check("VL before ACK: ONLY rightAligned showUI has been sent (no 400ms blind topAligned timer)",
          sh_urls == [RIGHT_URL], sh_urls)
    prim = vl_prime_call()
    check("VL prime showUI carries exactly one ARM cb + ring ctx in DiPO room", len(prim) == 1 and prim[0][2] != 0 and prim[0][3] == 0, prim)
    if prim:
        cb, ctx = prim[0][1], prim[0][2]
        deliver_ack(cb, 0, 0, ctx, sp4=1)       # DipoClient 0x9C38 real sp%8 == 4 case
        sh2 = [c["params"].get("url") for c in vl_showuis()]
        check("VL after ACK(status=0): exact [rightAligned, topAligned] sequence, second showUI has cb=0 ctx=0",
              sh2 == [RIGHT_URL, TOP_URL] and [(t[1], t[2]) for t in Dim.cmd_calls if t[0].get("type") == "showUI"][-1] == (0, 0), sh2)
        deliver_ack(cb, 0, 0, ctx, sp4=0)       # duplicate ACK must be ignored
        check("VL duplicate ACK of same ring token is a no-op", [c["params"].get("url") for c in vl_showuis()] == [RIGHT_URL, TOP_URL], sh2)
    # Map toggle off restores car's own driver display, CarPlay session unaffected
    press(4, 0); advance(800)
    check("VL map OFF restores car display cleanly and CarPlay keeps running", bytes(uc.mem_read(Dim.DU, 0x70000)) == Dim.before and now_is("dim") == (0,) and Car.get(Car.SESSION) == 4, (props, Car.get(Car.SESSION)))
    press(4, 30); advance(1500)
    check("VL map ON again via toggle works at 30 fps", until(lambda: props["dim"] == 5 and Dim.shown() != 0, 6000) and props.get("dimRate") == 30, props)
    check("VL strayed list still empty after full map cycle", not Dim.strayed, Dim.strayed[:5])


def vlcontract():
    # 1) Custom stock main with type/features/nightMode preserved by modern_main clone
    Dim.stock_main_next = {"uuid": "main-stock-uuid", "type": 110, "features": 2, "nightMode": True}
    map_on(30, pictures=20)
    main = Dim.told["displays"][0]
    check("VL modern_main clone preserves stock type/features/nightMode and adds modern keys",
          main.get("type") == 110 and main.get("features") == 2 and main.get("nightMode") is True
          and main.get("uuid") == "main-stock-uuid" and main.get("uid") == "main-stock-uuid", main)
    # 2) enabledFeatures merge keeps pre-existing items
    ans = Dim.new({"enabledFeatures": ["carPlay", "altScreen"]})
    out = Dim.setup({"sourceVersion": "1"}, answer=ans)
    check("VL SETUP enabledFeatures merge keeps pre-existing items and appends missing viewAreas",
          out.get("enabledFeatures")[:1] == ["carPlay"] and "altScreen" in out["enabledFeatures"] and "viewAreas" in out["enabledFeatures"] and len(out["enabledFeatures"]) == 4,
          out)
    # 3) Missing stock main uuid -> publish NEITHER displays NOR displayPanels nor extended/altScreenSuggest
    Dim.stock_main = {"type": 110, "features": 2}     # no "uuid"
    before_keys = ("displays",)
    told2 = Dim.info()
    check("VL /info without stock main uuid refuses atomic publish (keeps stock displays untouched, no displayPanels/extendedFeatures/altScreenSuggestUIURLs)",
          told2.get("displays") == [{"type": 110, "features": 2}] and all(k not in told2 for k in ("displayPanels", "extendedFeatures", "altScreenSuggestUIURLs")), told2)
    # 4) Missing displays list altogether -> still safe and atomic
    Dim.stock_no_displays = True
    told3 = Dim.info()
    check("VL /info without displays list refuses publish safely", told3 == {}, told3)
    check("VL vlcontract never strayed into EXE and made no callback showUI", not Dim.strayed and not [t for t in Dim.cmd_calls if t[0].get("type") == "showUI" and t[1] is not None and t[1] != 0], Dim.strayed)


def vlacking_generic(mode):
    vl_first_prime_session(60)
    advance(6000)
    urls0 = [c["params"].get("url") for c in vl_showuis()]
    prim = vl_prime_call()
    check("ACK pre-check: only rightAligned prime sent after 6s of idle stream without ACK", urls0 == [RIGHT_URL] and len(prim) == 1, (urls0, len(prim)))
    if not prim or urls0 != [RIGHT_URL]:
        return
    cb, ctx = prim[0][1], prim[0][2]
    p = u32(ctx + 12)      # sl[3] = self_p written by send_showui
    check("ring slot self-pointer matches real inside struct (magic INSIDE_MAGIC, showui_cb==cb, stream_gen matches)",
          u32(p + IOFF["magic"]) == 0x50414D3A and u32(p + IOFF["showui_cb"]) == cb and u32(ctx + 4) == u32(p + IOFF["stream_gen"]) and u32(ctx + 8) == 1,
          (hex(p), hex(u32(p + IOFF["magic"])), hex(u32(p + IOFF["showui_cb"])), hex(cb)))
    if mode == "ok":
        deliver_ack(cb, 0, 0x12340000, ctx, sp4=0)          # also tests aligned sp%8==0 entry
        urls1 = [c["params"].get("url") for c in vl_showuis()]
        check("status=0 ACK ships target topAligned ONCE (rightAligned -> topAligned)", urls1 == [RIGHT_URL, TOP_URL], urls1)
        check("followup topAligned sent with cb=0 ctx=0 (no further chaining)",
              [(t[1], t[2]) for t in Dim.cmd_calls if t[0].get("type") == "showUI"][-1] == (0, 0), Dim.cmd_calls[-2:])
        deliver_ack(cb, 0, 0, ctx, sp4=1)                    # replayed ACK ignored
        check("replay of same ACK ignored", [c["params"].get("url") for c in vl_showuis()] == [RIGHT_URL, TOP_URL], urls1)
    elif mode == "err":
        deliver_ack(cb, -50, 0, ctx, sp4=1)                  # non-cancel failure -> eta-prime-fallback (luka status!=0 still sends wanted once)
        urls1 = [c["params"].get("url") for c in vl_showuis()]
        check("non-cancel error status=-50 still falls back to wanted topAligned ONCE (luka eta-prime-fallback)", urls1 == [RIGHT_URL, TOP_URL], urls1)
    elif mode in ("c89", "c125", "c6723"):
        st = {"c89": -89, "c125": -125, "c6723": -6723}[mode]
        deliver_ack(cb, st, 0, ctx, sp4=1)
        check("non-superseded error/cancel status %d falls back to TOP_URL once (luka alt_showui_done: ONLY -47 skips)" % st,
              [c["params"].get("url") for c in vl_showuis()] == [RIGHT_URL, TOP_URL], st)
        check("ring token still consumed once (slot token cleared to 0 by ack entry)", u32(ctx) == 0, u32(ctx))
    elif mode == "c47":
        deliver_ack(cb, -47, 0, ctx, sp4=1)
        check("ALT_CMD_SUPERSEDED (-47) sends NO topAligned (luka queue-superseded rule)", [c["params"].get("url") for c in vl_showuis()] == [RIGHT_URL], -47)
        check("ring token still consumed once (-47)", u32(ctx) == 0, u32(ctx))
    check("vlack family never strayed", not Dim.strayed, Dim.strayed[:5])


def vlack(): vlacking_generic("ok")
def vlackerr(): vlacking_generic("err")
def vlcancel89(): vlacking_generic("c89")
def vlcancel125(): vlacking_generic("c125")
def vlcancel6723(): vlacking_generic("c6723")
def vlcancel47(): vlacking_generic("c47")


def vlsyncfail():
    Dim.send_rc_next = -7      # simulate synchronous queue/dispatch failure on prime SEND_COMMAND (applied inside Dim.begin)
    vl_first_prime_session(30)
    Dim.send_rc = 0
    urls = [c["params"].get("url") for c in vl_showuis()]
    check("synchronous dispatch failure (rc=-7) on prime immediately sends fallback topAligned once (luka eta-prime-sync-fallback)",
          urls == [RIGHT_URL, TOP_URL], urls)
    prim = [t for t in Dim.cmd_calls if t[0].get("type") == "showUI" and t[1]]
    check("prime callback slot was cancelled synchronously (token slot = 0)", len(prim) == 1 and u32(prim[0][2]) == 0, prim and hex(u32(prim[0][2])))
    if prim:
        deliver_ack(prim[0][1], 0, 0, prim[0][2], sp4=0)
        deliver_ack(prim[0][1], -50, 0, prim[0][2], sp4=1)
        check("late ACK arriving after sync-fail fallback is ignored (still exactly 2 showUIs)", [c["params"].get("url") for c in vl_showuis()] == [RIGHT_URL, TOP_URL], urls)
    check("vlsyncfail never strayed", not Dim.strayed, Dim.strayed[:5])


def vlstale():
    vl_first_prime_session(40)
    prim = vl_prime_call()
    check("vlstale prime exists", len(prim) == 1, len(prim))
    if not prim: return
    cb, ctx = prim[0][1], prim[0][2]
    p = u32(ctx + 12)
    gen = u32(p + IOFF["stream_gen"])
    w32(p + IOFF["stream_gen"], gen + 1)     # simulate newer stream generation already opened
    deliver_ack(cb, 0, 0, ctx, sp4=0)
    check("late ACK from an older stream_gen is ignored (no topAligned)", [c["params"].get("url") for c in vl_showuis()] == [RIGHT_URL], gen)
    check("vlstale never strayed", not Dim.strayed, Dim.strayed[:5])


def vlmapoffack():
    vl_first_prime_session(40)
    prim = vl_prime_call()
    check("vlmapoffack prime exists", len(prim) == 1, len(prim))
    if not prim: return
    cb, ctx = prim[0][1], prim[0][2]
    p = u32(ctx + 12)
    w32(p + IOFF["on"], 0)                  # map switched off before ACK arrived
    deliver_ack(cb, 0, 0, ctx, sp4=1)
    check("ACK arriving when p->on==0 (map off) sends no topAligned", [c["params"].get("url") for c in vl_showuis()] == [RIGHT_URL], "on=0")
    check("vlmapoffack never strayed", not Dim.strayed, Dim.strayed[:5])


def vhflow():
    """VH interaction state machine on real ARM shell.cpp + carplay.c machine code:
    - Opening App gives full-window splash (cpActive=0, no auto CarPlay picture, no pull on tile)
    - Logo tap enters full CarPlay immediately on existing session (no re-handshake)
    - Physical Home (4 -> non-4) latches Home, closes CarPlay picture, NEVER pulls back (even after 6s)
    - Re-opening App from background resets to splash (cpActive=0, no auto CarPlay)
    - Tapping logo again brings full CarPlay back immediately
    - Half-screen never shows black or pulls CarPlay picture (place is PLACE_NONE in state 3)"""
    Dim.begin(); Dim.server(); start(); place(4); advance(800); Car.connect(); advance(1800)
    tell_orig = Car.tell
    cnt = {"tell": 0}
    def tell_count():
        cnt["tell"] += 1; tell_orig()
    Car.tell = tell_count

    check("1) App opened into full view (state 4) with cpActive=0 and NO auto CarPlay stream pulled",
          props.get("layoutState") == 4 and props.get("cpActive") == 0 and props.get("live") != 2 and "at" not in drawn,
          (props, drawn))

    # User taps logo on full App splash view
    emit("fullScreenAsked()"); advance(100)
    check("2) Logo tap immediately sets cpActive=1 in shell.cpp", props.get("cpActive") == 1, props)
    ok = until(lambda: props.get("live") == 2 and props.get("pictureHeight") == 856 and drawn.get("at") == place_of(10, 56, 748, 856), 6000)
    advance(500)
    check("3) Full CarPlay picture live on existing session (zero re-handshakes)", ok and Car.get(Car.SESSION) == 4 and cnt["tell"] == 0, (props, drawn.get("at"), Car.get(Car.SESSION), cnt))
    sess_before = Car.get(Car.SESSION)

    # Physical Home: HMI switches from state 4 to tile state 3
    drawn.pop("at", None)
    place(3); advance(600)
    check("4) Physical Home (4->3) latches Home and sets cpActive=0, picture closed", props.get("cpActive") == 0 and props.get("pictureHeight") == 0, props)
    drawn.pop("at", None)
    advance(6000)
    check("5) NEVER pulls back to full CarPlay within 6s after Home (state stays 3, no full picture drawn)",
          props.get("layoutState") == 3 and props.get("cpActive") == 0 and ("at" not in drawn or drawn.get("at") != place_of(10, 56, 748, 856)) and Car.get(Car.SESSION) == sess_before and cnt["tell"] == 0,
          (props, drawn.get("at"), Car.get(Car.SESSION), cnt))

    # Also check hidden background (state 2) does not pull
    place(2); advance(800)
    check("6) In background state 2 still no pull-back", props.get("layoutState") == 2 and props.get("cpActive") == 0, props)

    # User re-taps App icon on HMI: app comes to foreground (state 4 directly from HMI)
    place(4); advance(500)
    check("7) Re-opening App from background resets to full splash (cpActive=0, no auto CarPlay picture)",
          props.get("layoutState") == 4 and props.get("cpActive") == 0 and ("at" not in drawn or drawn.get("at") != place_of(10, 56, 748, 856)),
          (props, drawn.get("at")))

    # User taps logo again -> full CarPlay back on same session
    emit("fullScreenAsked()")
    ok2 = until(lambda: props.get("live") == 2 and props.get("pictureHeight") == 856 and drawn.get("at") == place_of(10, 56, 748, 856), 6000)
    check("8) Logo tap after Home brings full CarPlay back fast on SAME session (no rejoin)", ok2 and Car.get(Car.SESSION) == sess_before == 4 and cnt["tell"] == 0, (props, Car.get(Car.SESSION), cnt))

    f0 = Car.fs_reqs
    place(3)
    emit("notifyDidSetWidgetState()")
    emit("notifyDidSetWidgetState()")
    advance(8000)
    check("VK 9) Physical Home (4->3) even with TWO extra Did notifications + 8s NEVER pulls back (0 requestFullScreenView, cpActive=0, state stays 3)",
          Car.fs_reqs - f0 == 0 and props.get("layoutState") == 3 and props.get("cpActive") == 0, (Car.fs_reqs - f0, props.get("layoutState"), props.get("cpActive")))

    f1 = Car.fs_reqs
    emit("fullScreenAsked()"); advance(5000)
    check("VK 10) Logo tap from state 3 sends EXACTLY 2 requestFullScreenView (1 immediate + 1 retry at 350ms), never loops over seconds",
          Car.fs_reqs - f1 == 2 and props.get("cpActive") == 1, (Car.fs_reqs - f1, props.get("cpActive")))

    place(4); advance(200); place(3); advance(200)
    f2 = Car.fs_reqs
    emit("fullScreenAsked()"); advance(100); place(3); advance(3000)
    check("VK 11) Logo tap followed by physical Home within 100 ms cancels the 350 ms retry immediately (only 1 request, cpActive=0, no pull back)",
          Car.fs_reqs - f2 == 1 and props.get("layoutState") == 3 and props.get("cpActive") == 0, (Car.fs_reqs - f2, props.get("layoutState"), props.get("cpActive")))


def keyfix():
    Dim.begin(); start(); place(4); advance(2000)
    if NEW:
        check("VK media patch on OTHER known 3.2 build (0x0F5D5C05): NEVER touches 0x30328 or 0x37968",
              not Car.media_written and Car.get(0x30328) == 0xE1A0C00D and Car.get(0x37968) == 0xEA000034,
              (Car.media_written, hex(Car.get(0x30328)), hex(Car.get(0x37968))))
        return
    w0, w1 = Car.get(0x30328), Car.get(0x37968)
    check("VK media patch on 0x4971FD1F: 0x30328 becomes mov pc,lr (0xE12FFF1E) and 0x37968 becomes b #0x3796c (0xEAFFFFFF)",
          (w0, w1) == (0xE12FFF1E, 0xEAFFFFFF), (hex(w0), hex(w1), Car.media_written, the_log()[-500:]))
    check("VK media patch wrote EXACTLY those 2 words once and flushed instruction cache",
          sorted(Car.media_written) == [(0x30328, 0xE12FFF1E), (0x37968, 0xEAFFFFFF)] and len(Car.media_written) == 2 and len(Car.flushes) >= 1,
          (Car.media_written, Car.flushes))
    advance(5000)
    check("VK media patch idempotent over 5 more seconds (still 2 writes, LOG confirmation present)",
          len(Car.media_written) == 2 and "steering media-key fix active" in the_log(), (Car.media_written, the_log()[-500:]))

print("----", CASE)
globals()[STORY]()
broken = [hex(a) for a, n in sizes.items() if bytes(uc.mem_read(a + n, 16)) != b"\xA5" * 16]
check("no write behind a block of memory", not broken, broken)
errors = [x for x in the_log().splitlines() if "ERROR" in x or " there is no " in x]
if VERBOSE: print(the_log())
check("no errors in the log but those expected", STORY in ("vhmap", "drawncut", "drawnturn", "drawnpile", "drawnfails", "mapslow", "mapwrong", "mapdeaf", "mapother", "mapdown", "maptries", "sharedown", "sharetwice", "directstart", "broken", "silent", "busy", "lastcall", "secondchance", "nothing", "gone", "stale", "other", "wrongplaces", "pinchother", "closed", "refused", "race", "race2", "toolate", "slow", "strange", "nolist", "notjoined", "nokey", "camerafirst", "covered", "notmade", "reverse_late", "rejoinpending", "rejoinsilent", "rejoinmutekept", "rejoinendjam", "rejoinlost", "rejointired", "rejoinmend", "rejoinmend2", "reverse_jam", "rejoinjam", "beginjam", "beginlost", "mapback", "vhmap", "vhflow", "keyfix", "mapthreads", "mapkeys") or CASE == "map_new" or not errors, errors)
sys.exit(1 if fails else 0)
