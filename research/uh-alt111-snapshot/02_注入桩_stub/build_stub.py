#!/usr/bin/env python3
"""Build freestanding ARM (ARMv5TE ARM mode, non-Thumb) position-independent stub blob.

Links relocatable ELF32 sections into one flat byte array `blob` and rewrites all relocations
relative to blob offsets (so internal pointers/branches need no per-branch patching after copying
to remote address). Only absolute addresses inside blob remain (R_ARM_ABS32), listed in
ALT111_ABS_PATCH_OFFS so the host adds remote_base once to each word after WriteProcessMemory.
"""
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VIEW = os.path.join(ROOT, "view")


def zig_exe():
    import ziglang
    return os.path.join(os.path.dirname(ziglang.__file__), "zig.exe")


def compile_stub_obj(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    obj = os.path.join(out_dir, "alt111_stub.o")
    cmd = [
        zig_exe(), "cc",
        "-target", "arm-freestanding-eabi",
        "-mcpu=arm926ej_s", "-marm", "-mno-unaligned-access",
        "-O2",
        "-fno-pic", "-fno-pie", "-fno-builtin", "-fno-jump-tables",
        "-fno-stack-protector", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
        "-ffreestanding", "-nostdlib",
        "-Wall", "-Wextra",
        "-I", VIEW,
        "-c", os.path.join(HERE, "alt111_stub.c"), "-o", obj,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    if r.returncode != 0:
        raise SystemExit(f"stub compile failed rc={r.returncode}")
    return obj


def s32(v):
    return v - 0x100000000 if v & 0x80000000 else v


class ElfObj:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        d = self.data
        assert d[:4] == b"\x7fELF" and d[4] == 1 and d[5] == 1, "expected ELF32 LSB"
        (e_type, e_machine, e_ver, e_entry, e_phoff, e_shoff, e_flags, e_ehsize,
         e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx) = struct.unpack_from("<HHIIIIIHHHHHH", d, 16)
        assert e_type == 1 and e_machine == 40, f"expected ET_REL ARM, got {e_type}/{e_machine}"
        self.sections = []
        for i in range(e_shnum):
            vals = struct.unpack_from("<IIIIIIIIII", d, e_shoff + i * e_shentsize)
            self.sections.append({
                "idx": i, "name_off": vals[0], "type": vals[1], "flags": vals[2], "addr": vals[3],
                "offset": vals[4], "size": vals[5], "link": vals[6], "info": vals[7],
                "addralign": vals[8] or 1, "entsize": vals[9],
            })
        shstr = self._sec_bytes(self.sections[e_shstrndx])
        for s in self.sections:
            s["name"] = self._cstr(shstr, s["name_off"])
        # symbols
        self.syms = []
        symsec = next((s for s in self.sections if s["type"] == 2), None)
        assert symsec is not None, "no .symtab"
        strtab = self._sec_bytes(self.sections[symsec["link"]])
        n = symsec["size"] // 16
        for i in range(n):
            st_name, st_value, st_size, st_info, st_other, st_shndx = struct.unpack_from(
                "<IIIBBH", self.data, symsec["offset"] + i * 16)
            self.syms.append({
                "name": self._cstr(strtab, st_name), "value": st_value, "size": st_size,
                "info": st_info, "shndx": st_shndx,
            })
        self.sym_by_name = {}
        for idx, s in enumerate(self.syms):
            if s["name"]:
                self.sym_by_name.setdefault(s["name"], idx)

    def _cstr(self, buf, off):
        end = buf.find(b"\x00", off)
        return buf[off:end].decode("utf-8", "replace")

    def _sec_bytes(self, s):
        if s["type"] == 8:  # NOBITS
            return bytes(s["size"])
        return self.data[s["offset"]:s["offset"] + s["size"]]

    def find_sym(self, name):
        assert name in self.sym_by_name, f"symbol {name!r} not found in stub ELF (have: {[s['name'] for s in self.syms if s['name']]})"
        return self.syms[self.sym_by_name[name]]


def link_blob(obj, relocs_extra=None):
    secs = obj.sections
    # Order: .text first, then other PROGBITS alloc, then NOBITS (.bss) so stack/literal pools close to code
    text_secs = [s for s in secs if s["type"] == 1 and (s["flags"] & 2) and s["size"] > 0 and s["name"] == ".text"]
    other_progbits = [s for s in secs if s["type"] == 1 and (s["flags"] & 2) and s["size"] > 0 and s["name"] != ".text"]
    nobits = [s for s in secs if s["type"] == 8 and (s["flags"] & 2) and s["size"] > 0]
    ordered = text_secs + sorted(other_progbits, key=lambda s: s["idx"]) + sorted(nobits, key=lambda s: s["idx"])

    blob = bytearray()
    sec_off = {}
    for s in ordered:
        al = max(4, s["addralign"])
        while len(blob) % al:
            blob.append(0)
        sec_off[s["idx"]] = len(blob)
        blob.extend(obj._sec_bytes(s))

    abs_patches = []
    call_targets = []
    func_offsets = set()
    for s in obj.syms:
        if (s["info"] & 0xf) == 2 and s["shndx"] in sec_off:  # STT_FUNC
            func_offsets.add(sec_off[s["shndx"]] + s["value"])

    def rd32(o):
        return struct.unpack_from("<I", blob, o)[0]

    def wr32(o, v):
        struct.pack_into("<I", blob, o, v & 0xffffffff)

    rel_types_seen = set()
    for rs in secs:
        if rs["type"] not in (4, 9):  # SHT_RELA / SHT_REL
            continue
        tgt = rs["info"]
        if tgt not in sec_off:
            continue  # relocations for non-alloc debug sections are not needed
        entsize = rs["entsize"] or (12 if rs["type"] == 4 else 8)
        raw = obj.data[rs["offset"]:rs["offset"] + rs["size"]]
        for off in range(0, len(raw), entsize):
            if rs["type"] == 9:
                r_offset, r_info = struct.unpack_from("<II", raw, off)
                has_a = False
                a_explicit = 0
            else:
                r_offset, r_info, a_explicit = struct.unpack_from("<IIi", raw, off)
                has_a = True
            r_type = r_info & 0xff
            r_sym = r_info >> 8
            rel_types_seen.add(r_type)
            place = sec_off[tgt] + r_offset
            sym = obj.syms[r_sym]
            assert sym["shndx"] != 0, f"undefined external symbol {sym['name']!r} referenced at place {place:#x} (rel type {r_type})"
            if sym["shndx"] == 0xfff1:  # SHN_ABS
                S = sym["value"]
            else:
                assert sym["shndx"] in sec_off, f"symbol {sym['name']!r} in non-blob section {sym['shndx']}"
                S = sec_off[sym["shndx"]] + sym["value"]

            if r_type == 2:  # R_ARM_ABS32
                assert place % 4 == 0
                A = rd32(place) if not has_a else a_explicit
                val = S + A
                assert 0 <= val < len(blob), f"ABS32 resolved outside blob ({val:#x} vs blob size {len(blob):#x}) at place {place:#x} sym={sym['name']!r}"
                wr32(place, val)
                abs_patches.append(place)
            elif r_type in (28, 29):  # R_ARM_CALL / R_ARM_JUMP24: ARM ELF formula S + A - P (P = place)
                w = rd32(place)
                assert (w & 0x0e000000) == 0x0a000000, f"not a B/BL instruction at {place:#x}: {w:#x}"
                if has_a:
                    simm = a_explicit
                else:
                    imm24 = w & 0xffffff
                    simm = (imm24 - 0x1000000) * 4 if (imm24 & 0x800000) else (imm24 << 2)
                T_runtime = S + simm + 8   # A contains initial -8 PC bias in SHT_REL; runtime PC = place + 8
                call_targets.append((place, T_runtime, sym["name"]))
                disp = T_runtime - (place + 8)
                assert disp % 4 == 0 and -(32 * 1024 * 1024) <= disp < (32 * 1024 * 1024), f"branch out of range disp={disp} at {place:#x}"
                wr32(place, (w & 0xff000000) | ((disp >> 2) & 0xffffff))
            elif r_type == 3:  # R_ARM_REL32 (position independent relative to place)
                A = rd32(place) if not has_a else a_explicit
                # For REL32 S is symbol VA (offset within section+symbol) and P is section offset:
                val = (S + A) - place
                wr32(place, val)
            elif r_type == 42:  # R_ARM_PREL31
                A = rd32(place) if not has_a else a_explicit
                val = (S + A) - place
                assert -(1 << 30) <= val < (1 << 30)
                wr32(place, (rd32(place) & 0x80000000) | (val & 0x7fffffff))
            else:
                raise RuntimeError(f"unsupported ARM relocation type {r_type} sym={sym['name']!r} at blob offset {place:#x}")

    # Export symbol offset map
    names = {
        "g_cfg": "ALT111_OFF_G_CFG",
        "g_target_110": "ALT111_OFF_T110",
        "g_target_loop": "ALT111_OFF_TLOOP",
        "g_target_unsup": "ALT111_OFF_TUNSUP",
        "stub_info": "ALT111_OFF_STUB_INFO",
        "stub_stream": "ALT111_OFF_STUB_STREAM",
        "stub_sess_setup_c": "ALT111_OFF_STUB_SESS",
        "stub_select_c": "ALT111_OFF_STUB_SELECT",
        "stub_sess_close_c": "ALT111_OFF_STUB_SESS_CLOSE",
        "hook_info_c": "ALT111_OFF_HOOK_INFO_C",
        "hook_stream_c": "ALT111_OFF_HOOK_STREAM_C",
    }
    offs = {}
    for sym_name, macro in names.items():
        s = obj.find_sym(sym_name)
        assert s["shndx"] in sec_off, f"symbol {sym_name} not in blob sections"
        o = sec_off[s["shndx"]] + s["value"]
        assert o % 4 == 0, f"symbol {sym_name} not 4-byte aligned: {o}"
        offs[macro] = o

    # Verify every BL target lands EXACTLY on a function entry (catches off-by-N branch encoding immediately)
    for place, target, sname in call_targets:
        w_new = struct.unpack_from("<I", blob, place)[0]
        imm = w_new & 0xffffff
        if imm & 0x800000:
            imm -= 0x1000000
        runtime_target = place + 8 + imm * 4
        assert runtime_target == target, f"BL decode mismatch at blob+{place:#x}: decoded={runtime_target:#x} expected={target:#x} sym={sname!r}"
        assert target in func_offsets, f"BL at blob+{place:#x} targets {target:#x} (sym={sname!r}) which is NOT a function start"

    # Sanity: blob must stay small (well under 64KB and +/-32MB branch range)
    assert len(blob) < 256 * 1024, f"blob unexpectedly large: {len(blob)}"
    return bytes(blob), sorted(set(abs_patches)), offs, sorted(rel_types_seen)


def emit_header(blob, abs_patches, offs, out_h):
    lines = [
        "/* Auto-generated by stub/build_stub.py from stub/alt111_stub.c. Do not edit by hand. */",
        "#pragma once",
        "#include <stdint.h>",
        f"#define ALT111_BLOB_SIZE {len(blob)}u",
        f"#define ALT111_ABS_PATCH_COUNT {len(abs_patches)}u",
    ]
    for macro, val in sorted(offs.items()):
        lines.append(f"#define {macro} {val}u")
    lines.append(f"static const uint32_t ALT111_ABS_PATCH_OFFS[ALT111_ABS_PATCH_COUNT ? ALT111_ABS_PATCH_COUNT : 1] = {{")
    for i in range(0, len(abs_patches), 8):
        chunk = ", ".join(f"{x}u" for x in abs_patches[i:i + 8])
        lines.append("  " + chunk + ("," if i + 8 < len(abs_patches) else ""))
    lines.append("};")
    lines.append("static const uint8_t ALT111_BLOB[ALT111_BLOB_SIZE] = {")
    for i in range(0, len(blob), 16):
        chunk = ", ".join(f"0x{b:02x}" for b in blob[i:i + 16])
        lines.append("  " + chunk + ("," if i + 16 < len(blob) else ""))
    lines.append("};")
    lines.append("")
    with open(out_h, "w", newline="\n") as f:
        f.write("\n".join(lines))


def build(out_dir=None, header_path=None):
    out_dir = out_dir or os.path.join(ROOT, "build", "stub111")
    header_path = header_path or os.path.join(VIEW, "alt111_blob.h")
    obj_path = compile_stub_obj(out_dir)
    obj = ElfObj(obj_path)
    blob, abs_patches, offs, rel_types = link_blob(obj)
    emit_header(blob, abs_patches, offs, header_path)
    print(f"[build_stub] blob={len(blob)} bytes, ABS32 patches={len(abs_patches)}, rel_types={rel_types}, header={header_path}")
    for k, v in sorted(offs.items()):
        print(f"  {k} = {v:#x} ({v})")
    return {"blob": blob, "abs_patches": abs_patches, "offs": offs, "obj_path": obj_path}


if __name__ == "__main__":
    build()
