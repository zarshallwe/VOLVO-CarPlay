import struct
from capstone import *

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
def rva_off(rva):
    for n, va, vsz, rptr, rsz in secs:
        if va <= rva < va + max(vsz, rsz): return rptr + (rva - va)
    return None
def read_cstr(rva):
    o = rva_off(rva)
    if o is None: return ""
    e = data.find(b"\0", o)
    return data[o:e].decode("ascii", "replace")
def read_wstr(rva):
    o = rva_off(rva)
    if o is None: return ""
    out = []
    while o+1 < len(data):
        w = struct.unpack_from("<H", data, o)[0]
        if w == 0: break
        out.append(chr(w))
        o += 2
    return "".join(out)

# literals used around 0x10076294 and 0x100762cc
# 0x10076294: ldr r1, [pc, #0xd14] -> PC = 0x1007629c -> addr = 0x10076fb0
# 0x1007625c: ldr r1, [pc, #0xcac] -> PC = 0x10076264 -> addr = 0x10076f10
for insn_addr, disp in [(0x10076294, 0xd14), (0x1007625c, 0xcac), (0x10076264, 0xd48), (0x100762cc, 0xcd8), (0x100762d0, 0xc38)]:
    pc = insn_addr + 8
    lit_addr = pc + disp
    val = struct.unpack("<I", data[rva_off(lit_addr - image_base):rva_off(lit_addr - image_base)+4])[0]
    print(f"ldr @ {insn_addr:#x}: [lit {lit_addr:#x}] = {val:#x} -> wstr='{read_wstr(val - image_base)}' cstr='{read_cstr(val - image_base)}'")

# Wider disassembly 0x10076180..0x10076360
va0 = 0x10076180
o0 = rva_off(va0 - image_base)
code = data[o0:o0 + (0x10076360 - va0)]
md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
md.skipdata = True
for ins in md.disasm(code, va0):
    print(f"  {ins.address:#x} (rva {ins.address-image_base:#x}): {ins.mnemonic} {ins.op_str}")
