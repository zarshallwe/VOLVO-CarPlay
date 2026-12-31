import struct, json
from capstone import *
from capstone.arm import *

data = open(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll", "rb").read()
pe_off = struct.unpack_from("<I", data, 0x3C)[0]
machine, nsec, _, _, _, opt_sz, _ = struct.unpack_from("<HHIIIHH", data, pe_off+4)
opt = pe_off + 24
magic = struct.unpack_from("<H", data, opt)[0]
image_base = struct.unpack_from("<I", data, opt+28)[0]
size_img = struct.unpack_from("<I", data, opt+56)[0]
dd_off = opt + 96
imp_rva, imp_sz = struct.unpack_from("<II", data, dd_off + 8)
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

def get_u16_at_rva(rva):
    o = rva_to_off(rva)
    return struct.unpack_from("<H", data, o)[0] if o is not None and o+2<=len(data) else 0

def get_cstr_at_rva(rva):
    o = rva_to_off(rva)
    if o is None: return ""
    e = data.find(b"\0", o)
    return data[o:e].decode("ascii", "ignore")

iat_targets = {}  # iat slot VA -> func name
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
        slot_rva = ft + 4*idx
        iat_targets[image_base + slot_rva] = fn
        idx += 1

print("toolhelp imports IAT slots:")
for k, v in iat_targets.items():
    print(f"  VA={k:#x} slot_off={k - image_base:#x} -> {v}")

# find .text executable section
text_secs = [s for s in secs if s[5] & 0x20000000]
print("exec sections:", [(s[0], hex(s[1]), hex(s[2])) for s in text_secs])
md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
md.detail = True

# Also scan literal pools for pointers to IAT slots (MSVC ARM thunk: ldr pc,[pc,#x] where pool entry is iat VA or code thunk)
# Let's disassemble all exec sections and find references to iat_targets
hits = []
for name, va, vsz, rptr, rsz, ch in text_secs:
    code = data[rptr:rptr+rsz]
    # pre-scan literal pool words that equal any IAT slot VA
    import bisect
    lit_ptr_to_iat = {}
    for p in range(0, len(code)-3, 4):
        val = struct.unpack_from("<I", code, p)[0]
        if val in iat_targets:
            lit_ptr_to_iat[va + p] = iat_targets[val]
    insns = list(md.disasm(code, image_base + va))
    # also direct movw/movt building IAT slot VA
    for idx, ins in enumerate(insns):
        target_fn = None
        if ins.mnemonic == "ldr" and len(ins.operands) == 2 and ins.operands[1].type == ARM_OP_MEM:
            mem = ins.operands[1].mem
            if mem.base == ARM_REG_PC:
                addr = (ins.address + 8 + mem.disp) & ~3
                if addr in lit_ptr_to_iat:
                    target_fn = lit_ptr_to_iat[addr]
        hits.append((idx, ins.address, target_fn, insns, lit_ptr_to_iat))

out_lines = []
by_fn = {}
for idx, addr, target_fn, insns, litmap in hits:
    if not target_fn: continue
    # print 10 ins before and 25 after (especially before CreateToolhelp32Snapshot and after Module32First)
    lo = max(0, idx - 14)
    hi = min(len(insns), idx + 30)
    block = []
    for j in range(lo, hi):
        ins = insns[j]
        tag = " <== CALL_SITE" if j == idx else ""
        block.append(f"    {ins.address:#x}: {ins.mnemonic} {ins.op_str}{tag}")
    # dedupe overlapping blocks later by simple key
    by_fn.setdefault(target_fn, []).append((addr, "\n".join(block)))

summary = []
for fn, blks in by_fn.items():
    summary.append(f"=== {fn}: {len(blks)} direct ldr-lit refs ===")
    for addr, b in blks[:12]:
        summary.append(f"-- ref at {addr:#x} --\n{b}")
open(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\dipoclient_module32_refs.txt", "w", encoding="utf-8").write("\n\n".join(summary))
print("wrote refs:", {k: len(v) for k, v in by_fn.items()})
