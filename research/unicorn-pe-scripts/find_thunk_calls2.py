import struct
from capstone import *
from collections import Counter

data = open(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll", "rb").read()
pe_off = struct.unpack_from("<I", data, 0x3C)[0]
opt_sz = struct.unpack_from("<H", data, pe_off+20)[0]
opt = pe_off + 24
image_base = struct.unpack_from("<I", data, opt+28)[0]
nsec = struct.unpack_from("<H", data, pe_off+6)[0]
sec_off = opt + opt_sz
secs = []
for i in range(nsec):
    o = sec_off + 40*i
    name = data[o:o+8].rstrip(b"\0").decode("ascii", "ignore")
    vsz, va, rsz, rptr = struct.unpack_from("<IIII", data, o+8)
    secs.append((name, va, vsz, rptr, rsz))
_, va, vsz, rptr, rsz = [s for s in secs if s[0] == ".text"][0]
code = data[rptr:rptr+rsz]

thunks = {
    0x7cde8: "CloseToolhelp32Snapshot",
    0x7cdf8: "Module32Next",
    0x7ce08: "Module32First",
    0x7ce18: "CreateToolhelp32Snapshot",
}
# also local code may call via function pointer loaded from IAT (ldr rX, [pc, #imm]; ldr rX, [rX]; blx rX)
# First raw scan for ARM bl / blx to thunk addresses
refs = []
for off in range(0, len(code)-4, 2):
    w = struct.unpack_from("<I", code, off)[0]
    addr = image_base + va + off
    top4 = (w >> 28) & 0xF
    op24 = (w >> 24) & 0xF
    if (w & 0x0E000000) == 0x0A000000 and (w & 0x0F000000) in (0x0B000000, 0x0A000000):
        # check B vs BL: bit 24 == 1 means BL, bit24==0 means B (skip B for call refs unless blx)
        pass
    # ARM BL: bits 27-24 == 1011 => (w >> 24) & 0x0F == 0xB
    if (w >> 24) & 0xF == 0xB:
        imm24 = w & 0xFFFFFF
        if imm24 & 0x800000: imm24 -= 0x1000000
        tgt = addr + 8 + (imm24 << 2)
        trva = tgt - image_base
        if trva in thunks:
            refs.append((thunks[trva], addr, "arm_bl"))
    # ARM BLX immediate: bits 31-25 = 1111101 => (w >> 25) == 0x7D
    if (w >> 25) == 0x7D:
        imm24 = w & 0xFFFFFF
        if imm24 & 0x800000: imm24 -= 0x1000000
        h = 2 if (w & 0xFFFFFF & 0x1000000 >> 24) else 0
        tgt = addr + 8 + (imm24 << 2) + (2 if (w & 0x1000000) else 0)
        trva = tgt - image_base
        if trva in thunks:
            refs.append((thunks[trva], addr, "arm_blx"))

# Thumb-2 BL/BLX pair scan (16-bit aligned halfwords)
for off in range(0, len(code)-4, 2):
    h1 = struct.unpack_from("<H", code, off)[0]
    h2 = struct.unpack_from("<H", code, off+2)[0]
    if (h1 & 0xF800) == 0xF000:
        addr = image_base + va + off
        s = (h1 >> 10) & 1
        j1 = (h2 >> 13) & 1
        j2 = (h2 >> 11) & 1
        i1 = 1 - (j1 ^ s)
        i2 = 1 - (j2 ^ s)
        if (h2 & 0xD000) == 0xD000:  # BL
            imm11 = h2 & 0x7FF
            imm10 = h1 & 0x3FF
            imm32 = (s << 24) | (i1 << 23) | (i2 << 22) | (imm10 << 12) | (imm11 << 1)
            if s: imm32 -= (1 << 25)
            tgt = ((addr + 4) & ~3) + imm32
            trva = tgt - image_base
            if trva in thunks:
                refs.append((thunks[trva], addr, "thumb_bl"))

print("raw refs:", len(refs), Counter(r[0] for r in refs))
md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
md.skipdata = True
out = []
seen = []
for fn, addr, kind in refs:
    if any(abs(addr - s) < 32 for s in seen): continue
    seen.append(addr)
    start_off = max(0, (addr - image_base - va) - 64)
    chunk = code[start_off:start_off+220]
    lines = [f"=== {fn} call @ RVA {addr-image_base:#x} ({kind}) ==="]
    for ins in md.disasm(chunk, image_base + va + start_off):
        if ins.address > addr + 80: break
        tag = " <== CALL" if abs(ins.address - addr) < 4 else ""
        lines.append(f"  {ins.address:#x} (rva {ins.address-image_base:#x}): {ins.mnemonic} {ins.op_str}{tag}")
    out.append("\n".join(lines))
open(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\dipoclient_module32_calls.txt", "w", encoding="utf-8").write("\n\n".join(out))
print("blocks written:", len(out))
