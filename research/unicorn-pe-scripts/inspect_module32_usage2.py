import struct
from capstone import *
from capstone.arm import *

data = open(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll", "rb").read()
pe_off = struct.unpack_from("<I", data, 0x3C)[0]
nsec = struct.unpack_from("<H", data, pe_off+6)[0]
opt_sz = struct.unpack_from("<H", data, pe_off+20)[0]
opt = pe_off + 24
image_base = struct.unpack_from("<I", data, opt+28)[0]
entry_rva = struct.unpack_from("<I", data, opt+16)[0]
imp_rva = struct.unpack_from("<I", data, opt+96+8)[0]
sec_off = opt + opt_sz
secs = []
for i in range(nsec):
    o = sec_off + 40*i
    name = data[o:o+8].rstrip(b"\0").decode("ascii", "ignore")
    vsz, va, rsz, rptr = struct.unpack_from("<IIII", data, o+8)
    chars = struct.unpack_from("<I", data, o+36)[0]
    secs.append((name, va, vsz, rptr, rsz, chars))

def rva_to_off(rva):
    for name, va, vsz, rptr, rsz, ch in secs:
        if va <= rva < va + max(vsz, rsz):
            return rptr + (rva - va)
    return None

def get_cstr_at_rva(rva):
    o = rva_to_off(rva)
    if o is None: return ""
    e = data.find(b"\0", o)
    return data[o:e].decode("ascii", "ignore")

iat_targets = {}
o = rva_to_off(imp_rva)
while True:
    oft, ts, fc, name_rva, ft = struct.unpack_from("<IIIII", data, o)
    o += 20
    if oft == 0 and name_rva == 0: break
    dll = get_cstr_at_rva(name_rva)
    if dll.lower() != "toolhelp.dll": continue
    ilt = oft if oft else ft
    io = rva_to_off(ilt)
    idx = 0
    while True:
        ent = struct.unpack_from("<I", data, io + 4*idx)[0]
        if ent == 0: break
        fn = get_cstr_at_rva(ent + 2) if not (ent & 0x80000000) else f"ord{ent & 0xffff}"
        iat_targets[image_base + ft + 4*idx] = fn
        idx += 1

print("entry_rva:", hex(entry_rva), "lowbit:", entry_rva & 1)
code_sec = [s for s in secs if s[0] == ".text"][0]
_, va, vsz, rptr, rsz, _ = code_sec
code = data[rptr:rptr+rsz]

# 1) find literal pool locations (scan every 2 bytes) whose word == iat VA
pool_entries = {}
for p in range(0, len(code)-3, 2):
    val = struct.unpack_from("<I", code, p)[0]
    if val in iat_targets:
        pool_entries[va + p] = (iat_targets[val], val)
print("pool_entries count:", len(pool_entries), [(hex(k), v[0]) for k,v in pool_entries.items()][:16])

# 2) also find local import thunks: instructions `ldr pc, [pc]` or `ldr ip,[pc]` near a pool_entry
# Scan Thumb-2 and ARM for calls referencing pool addresses or movw/movt building IAT slot VAs
refs = []  # (func_name, call_site_va, mode)
pool_vas = set(pool_entries.keys())

for mode_name, cs_mode, step in [("thumb", CS_MODE_THUMB, 2), ("arm", CS_MODE_ARM, 4)]:
    md = Cs(CS_ARCH_ARM, cs_mode)
    md.detail = True
    # track linearly (approximate, reset movw map on branch labels is fine for local context)
    movw_map = {}
    insns = list(md.disasm(code, image_base + va))
    for i, ins in enumerate(insns):
        # track movw/movt
        if ins.mnemonic in ("movw", "movt") and len(ins.operands) == 2 and ins.operands[1].type == ARM_OP_IMM:
            r = ins.operands[0].reg
            imm = ins.operands[1].imm & 0xffff
            prev = movw_map.get(r, (0, 0))
            if ins.mnemonic == "movw":
                movw_map[r] = (imm, i)
            else:
                val = (prev[0] | (imm << 16)) if i - prev[1] < 12 else (imm << 16)
                movw_map[r] = (val, i)
                if val in iat_targets:
                    refs.append((iat_targets[val], ins.address, mode_name, "movwt", insns, i))
        # ldr reg, [pc, #imm]
        if ins.mnemonic.startswith("ldr") and len(ins.operands) == 2 and ins.operands[1].type == ARM_OP_MEM:
            mem = ins.operands[1].mem
            if mem.base == ARM_REG_PC:
                if mode_name == "thumb":
                    addr = ((ins.address + 4) & ~3) + mem.disp
                else:
                    addr = (ins.address + 8 + mem.disp)
                if addr in pool_vas:
                    fn, iat_va = pool_entries[addr]
                    refs.append((fn, ins.address, mode_name, f"pool@{addr:#x}", insns, i))
        # direct bl to a thunk that loads from pool
        if ins.mnemonic in ("bl", "blx") and len(ins.operands) == 1 and ins.operands[0].type == ARM_OP_IMM:
            tgt = ins.operands[0].imm & ~1
            off = tgt - (image_base + va)
            if 0 <= off < len(code) - 8:
                w = struct.unpack_from("<I", code, off)[0]
                # ARM thunk ldr pc, [pc] = e59ff000
                if w == 0xe59ff000:
                    pool_addr = (tgt + 8) - (image_base + va)
                    if pool_addr >= 0:
                        pval = struct.unpack_from("<I", code, pool_addr)[0]
                        if pval in iat_targets:
                            refs.append((iat_targets[pval], ins.address, mode_name, f"thunk@{tgt:#x}", insns, i))

print("refs found:", len(refs))
from collections import Counter
print(Counter(r[0] for r in refs))

# Write blocks for CreateToolhelp32Snapshot and Module32First/Next
out = []
seen = []
for fn, addr, mode_name, how, insns, i in refs:
    if any(abs(addr - s) < 64 for s in seen):
        continue
    seen.append(addr)
    lo = max(0, i - 20)
    hi = min(len(insns), i + 35)
    lines = [f"=== {fn} @ {addr:#x} ({mode_name}, {how}) ==="]
    for j in range(lo, hi):
        ins = insns[j]
        tag = " <== REF" if j == i else ""
        lines.append(f"  {ins.address:#x}: {ins.mnemonic} {ins.op_str}{tag}")
    out.append("\n".join(lines))
open(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\dipoclient_module32_refs2.txt", "w", encoding="utf-8").write("\n\n".join(out))
print("blocks written:", len(out))
