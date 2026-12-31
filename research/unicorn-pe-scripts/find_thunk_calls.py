import struct
from capstone import *
from capstone.arm import *
from collections import Counter

data = open(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll", "rb").read()
pe_off = struct.unpack_from("<I", data, 0x3C)[0]
nsec = struct.unpack_from("<H", data, pe_off+6)[0]
opt_sz = struct.unpack_from("<H", data, pe_off+20)[0]
opt = pe_off + 24
image_base = struct.unpack_from("<I", data, opt+28)[0]
sec_off = opt + opt_sz
secs = []
for i in range(nsec):
    o = sec_off + 40*i
    name = data[o:o+8].rstrip(b"\0").decode("ascii", "ignore")
    vsz, va, rsz, rptr = struct.unpack_from("<IIII", data, o+8)
    chars = struct.unpack_from("<I", data, o+36)[0]
    secs.append((name, va, vsz, rptr, rsz, chars))
_, va, vsz, rptr, rsz, _ = [s for s in secs if s[0] == ".text"][0]
code = data[rptr:rptr+rsz]

pool_to_fn = {
    0x7cdf4: "CloseToolhelp32Snapshot",
    0x7ce04: "Module32Next",
    0x7ce14: "Module32First",
    0x7ce24: "CreateToolhelp32Snapshot",
}
md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
md.detail = True
thunks = {}  # thunk RVA -> fn
for fn, pool_rva in [(v, k) for k, v in pool_to_fn.items()]:
    # thunk is before pool_rva, check 4..32 bytes before pool_rva for ldr pc, [pc, #imm] resolving to pool_rva
    for back in range(4, 36, 4):
        t_rva = pool_rva - back
        w = struct.unpack_from("<I", code, t_rva - va)[0]
        for ins in md.disasm(struct.pack("<I", w), image_base + t_rva):
            if ins.mnemonic == "ldr" and ins.operands[1].type == ARM_OP_MEM and ins.operands[1].mem.base == ARM_REG_PC:
                addr = ins.address + 8 + ins.operands[1].mem.disp
                if addr == image_base + pool_rva:
                    thunks[t_rva] = fn
                    print(f"thunk RVA {t_rva:#x} (VA {image_base+t_rva:#x}): {ins.mnemonic} {ins.op_str} -> {fn}")
print("thunks found:", len(thunks))

thunk_vas = {image_base + r: (fn, r) for r, fn in thunks.items()}
refs = []
for mode_name, cs_mode in [("arm", CS_MODE_ARM), ("thumb", CS_MODE_THUMB)]:
    m = Cs(CS_ARCH_ARM, cs_mode)
    m.detail = True
    insns = list(m.disasm(code, image_base + va))
    for i, ins in enumerate(insns):
        if ins.mnemonic in ("bl", "blx") and ins.operands and ins.operands[0].type == ARM_OP_IMM:
            tgt = ins.operands[0].imm & ~1
            if tgt in thunk_vas:
                refs.append((thunk_vas[tgt][0], ins.address, mode_name, insns, i))

print("call refs:", len(refs), Counter(r[0] for r in refs))
out = []
seen = []
for fn, addr, mode_name, insns, i in refs:
    if any(abs(addr - s) < 40 for s in seen): continue
    seen.append(addr)
    lo = max(0, i - 20)
    hi = min(len(insns), i + 35)
    lines = [f"=== {fn} call @ VA {addr:#x} (RVA {addr-image_base:#x}, {mode_name}) ==="]
    for j in range(lo, hi):
        ins = insns[j]
        tag = " <== CALL" if j == i else ""
        lines.append(f"  {ins.address:#x}: {ins.mnemonic} {ins.op_str}{tag}")
    out.append("\n".join(lines))
open(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\dipoclient_module32_calls.txt", "w", encoding="utf-8").write("\n\n".join(out))
print("blocks written:", len(out))
