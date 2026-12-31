#!/usr/bin/env python3
"""ihu/toolchain.py's look for instructions that the Cortex-A9 of an IHU 3.0 does not have.

  python tests/test_a9.py"""
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ihu"))
import toolchain

CODE_AT, HOLDS_CODE = 0x1000, 0x60000020
LACKS = {"udiv r0, r0, r1": (0xFBB0, 0xF0F1), "sdiv r2, r3, r4": (0xFB93, 0xF2F4), "vfma.f32 s0, s1, s2": (0xEEA0, 0x0A81), "vfma.f64 d0, d1, d2": (0xEEA1, 0x0B02),
         "vfnms.f32 s0, s1, s2": (0xEE90, 0x0A81), "vfma.f32 q0, q1, q2": (0xEF02, 0x0C54), "vfms.f32 d0, d1, d2": (0xEF21, 0x0C12)}
HAS = {"vmla.f32 s0, s1, s2": (0xEE00, 0x0A81), "vmla.f32 q0, q1, q2": (0xEF02, 0x0D54), "vdiv.f32 s0, s1, s2": (0xEE80, 0x0A81), "umull r2, r3, r0, r1": (0xFBA0, 0x2301),
       "smull r2, r3, r0, r1": (0xFB80, 0x2301), "mla r0, r1, r2, r3": (0xFB01, 0x3002), "nop, then bx lr": (0xBF00, 0x4770)}
NOP = (0xBF00,)


def found(*halfwords):
    """what is found in a program with nothing but this code"""
    code = struct.pack("<%dH" % len(halfwords), *halfwords)
    pe = bytearray(0x200)
    struct.pack_into("<I", pe, 0x3C, 0x40)
    struct.pack_into("<H", pe, 0x46, 1)                                                      # one section, and no optional header
    struct.pack_into("<4I", pe, 0x58 + 8, len(code), CODE_AT, len(code), len(pe))
    struct.pack_into("<I", pe, 0x58 + 36, HOLDS_CODE)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "program.exe")
        with open(path, "wb") as f: f.write(pe + code)
        return toolchain.newer_than_a9(path)


bad = 0
for what, two in list(LACKS.items()) + list(HAS.items()):
    want = [CODE_AT + 2] if what in LACKS else []
    ok = found(*NOP, *two, *NOP, *NOP) == want
    bad += not ok
    print("%s %s: %s" % ("ok    " if ok else "FAILED", what, "found" if want else "left alone"))
sys.exit(bool(bad))
