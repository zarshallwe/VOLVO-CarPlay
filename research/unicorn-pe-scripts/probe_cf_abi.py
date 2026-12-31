import sys
sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work")
from uc_pe import ArmPeEmu

emu = ArmPeEmu(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll")
b = emu.base
emu.md.skipdata = True

print("array cb candidate (0x82e68):", [hex(emu.read_u32(b + 0x82e68 + 4 * k)) for k in range(8)])
print("dict cb candidate (0x82e90):", [hex(emu.read_u32(b + 0x82e90 + 4 * k)) for k in range(8)])
lits = [emu.read_u32(b + x) for x in (0xbf74, 0xbf78, 0xbf7c)]
print("lits 0xbf74,0xbf78,0xbf7c:", [hex(x) for x in lits])
for a in lits[:2]:
    if b <= a < b + 0xb0000:
        raw = bytes(emu.mu.mem_read(a, 40))
        print(f"  ptr {a:#x} (rva {a - b:#x}) hdr=({emu.read_u32(a):#x},{emu.read_u32(a+4):#x}) str={raw[8:].split(bytes([0]))[0]!r}")

for rva in (0x7e14c, 0x7e39c, 0x81a98, 0x811ac, 0x80c08, 0x7e8f8):
    raw = bytes(emu.mu.mem_read(b + rva, 32))
    print(f"CFSTR@{rva:#x}: hdr=({emu.read_u32(b+rva):#x},{emu.read_u32(b+rva+4):#x}) str={raw[8:].split(bytes([0]))[0]!r}")

for target, label in ((0x1ca60, "CFMutableDictCreate"), (0x1c6d0, "CFMutableArrCreate")):
    shown = 0
    for off in range(0x1000, 0x7dc00, 4):
        w = emu.read_u32(b + off)
        if (w >> 24) == 0xeb:
            imm = w & 0xffffff
            if imm & 0x800000:
                imm -= 0x1000000
            if off + 8 + (imm << 2) == target:
                print(f"=== {label} caller {off:#x} ===")
                for ins in emu.md.disasm(bytes(emu.mu.mem_read(b + off - 0x20, 0x24)), b + off - 0x20):
                    print(f"  {ins.address-b:#x}: {ins.mnemonic:7s} {ins.op_str}")
                shown += 1
                if shown >= 3:
                    break

mem = bytes(emu.mu.mem_read(b + 0x7e000, 0x23000))
for s in (b"enabledFeatures\x00", b"streams\x00", b"features\x00", b"type\x00", b"dataPort\x00"):
    pos = mem.find(s)
    while pos != -1:
        ab = 0x7e000 + pos
        h1, h2 = emu.read_u32(b + ab - 8), emu.read_u32(b + ab - 4)
        flag = "INLINE_CFSTR" if h1 == 0x10756 and h2 == 0x7fffffff else ("h1=" + hex(h1))
        print(f"string {s!r} at rva {ab:#x}: hdr@{ab-8:#x} ({h1:#x},{h2:#x}) -> {flag}")
        pos = mem.find(s, pos + 1)

# Find TypeID getters: CFArrayGetTypeID = 0x1c614; check nearby functions that call same core with different ID
for ins in emu.md.disasm(bytes(emu.mu.mem_read(b + 0x1c5f0, 0x50)), b + 0x1c5f0):
    print(f"  typeid region {ins.address-b:#x}: {ins.mnemonic:7s} {ins.op_str}")
