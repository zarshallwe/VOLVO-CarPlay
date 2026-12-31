#!/usr/bin/env python3
"""h264_take() goes by the lengths that the phone sends, h264_look() by the start codes in their place. Both have to find the same, in made-up
pictures of all kinds and in broken ones.

  python tests/test_h264.py                                   needs: pip install ziglang"""
import ctypes
import os
import random
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Info(ctypes.Structure):
    _fields_ = [("starts", ctypes.c_int), ("units", ctypes.c_int), ("types", ctypes.c_uint), ("bad", ctypes.c_int), ("body", ctypes.c_uint),
                ("sps", ctypes.c_void_p), ("sps_bytes", ctypes.c_uint), ("pps", ctypes.c_void_p), ("pps_bytes", ctypes.c_uint)]


def run(f, data):
    """what it finds, and what is in the memory afterwards"""
    b, i = ctypes.create_string_buffer(data + b"\xA5" * 16, len(data) + 16), Info()
    f(ctypes.byref(i), b, ctypes.c_uint(len(data)))
    at = ctypes.addressof(b)
    assert b.raw[len(data):] == b"\xA5" * 16, "written behind the picture"
    return (i.starts, i.units, i.types, i.bad, i.body, i.sps and i.sps - at, i.sps_bytes, i.pps and i.pps - at, i.pps_bytes), b.raw[:len(data)]


def body(r, n):
    """a unit's bytes: as in a real one, a 3 is put behind two zeros where 0 to 3 would follow"""
    out, zeros = bytearray(), 0
    for _ in range(n):
        v = r.choice((0, 0, 0, 1, 2, 3, r.randrange(256)))
        if zeros >= 2 and v < 4: out.append(3); zeros = 0
        out.append(v); zeros = zeros + 1 if not v else 0
    return bytes(out)


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        lib = os.path.join(tmp, "h264.dll" if os.name == "nt" else "h264.so")
        with open(os.path.join(tmp, "util.h"), "w") as f: f.write("#pragma once\n#include <string.h>\ntypedef unsigned char u8; typedef unsigned u32;\n")
        with open(os.path.join(ROOT, "core", "h264.h")) as f, open(os.path.join(tmp, "h264.h"), "w") as g: g.write(f.read())
        with open(os.path.join(ROOT, "core", "h264.c")) as f, open(os.path.join(tmp, "h264.c"), "w") as g: g.write(f.read())
        subprocess.check_call([sys.executable, "-m", "ziglang", "cc", "-O2", "-shared", "-fPIC", "-o", lib, os.path.join(tmp, "h264.c")])
        so = ctypes.CDLL(lib)
        r, fails, seen = random.Random(1), 0, {"good": 0, "bad": 0, "no lengths": 0}
        for n in range(60000):
            units = [bytes([r.choice((1, 5, 6, 7, 8, 9, 0x21, 0x41, 0x25, 0x67, 0x68, r.randrange(256)))]) + body(r, r.choice((0, 1, 3, r.randrange(60), r.randrange(600)))) for _ in range(r.randrange(1, 7))]
            if n % 5 == 0: units[r.randrange(len(units))] = bytes(r.randrange(1, 5))      # nothing but zeros
            by_length, by_code = b"".join(struct.pack(">I", len(u)) + u for u in units), b"".join(b"\0\0\0\1" + u for u in units)
            if n % 7 == 0:                                      # cut off, or already with start codes: left as it is
                by_length = by_code = by_code if n % 2 else by_length[:-r.randrange(1, len(units[-1]) + 4)]
                if run(so.h264_take, by_length)[1] != by_length: continue      # what is left has lengths that are right, by chance
                seen["no lengths"] += 1
            want, got = (run(so.h264_look, by_code)[0], by_code), run(so.h264_take, by_length)
            seen["bad" if want[0][3] else "good"] += 1
            if got != want:
                fails += 1
                if fails < 4: print("FAILED", by_length[:80].hex(), "\n  by the start codes", want[0], "\n  by the lengths   ", got[0])
        for data in (b"", b"\0", b"\0\0\0\1", b"\0\0\0\5abc", b"\xff\xff\xff\xffabc", b"\0\0\0\0", b"\0\0\0\0\0\0\0\1a"):
            if run(so.h264_take, data)[0] != run(so.h264_look, data)[0]: fails += 1; print("FAILED", data)
        print("%s 60000 pictures are understood the same both ways %s" % ("FAILED" if fails else "ok    ", seen))
        if os.name == "nt": ctypes.windll.kernel32.FreeLibrary(ctypes.c_void_p(so._handle))
    sys.exit(1 if fails else 0)


main()
