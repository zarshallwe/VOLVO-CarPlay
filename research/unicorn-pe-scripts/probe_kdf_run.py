import sys
sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work")
sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\stub")
from uc_pe import ArmPeEmu
from build_stub import build
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM

info = build()
blob = info["blob"]
md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
print("blob 0xf0..0x120:")
for ins in md.disasm(blob[0xf0:0x120], 0xf0):
    print(f"  {ins.address:#x}: {ins.mnemonic} {ins.op_str}")
print("blob 0x10f0..0x1114:")
for ins in md.disasm(blob[0x10f0:0x1114], 0x10f0):
    print(f"  {ins.address:#x}: {ins.mnemonic} {ins.op_str}")

emu = ArmPeEmu(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll")
b = emu.base
emu.md.skipdata = True
print("factory 0x2010..0x2060 around HOOK1:")
for ins in emu.md.disasm(bytes(emu.mu.mem_read(b + 0x2010, 0x50)), b + 0x2010):
    print(f"  {ins.address-b:#x}: {ins.mnemonic:8s} {ins.op_str}")

# Try running real 0xc248 unmocked with a synthetic session+0x310 CFData (or nonnull pointer) to see dependencies
outb = emu.malloc(64)
sess = emu.malloc(0x400)
for i in range(0, 0x400, 4):
    emu.write_u32(sess + i, 0)
# 0xc248 reads [session+0x310] and passes it as r0 to 0x5afb4
emu.write_u32(sess + 0x310, sess + 0x100)  # fake key context object at sess+0x100
try:
    rc = emu.call(b + 0xc248, [sess, 0x11223344, 0x55667788, 0, 0, 0x20, outb], count=20_000_000)
    print(f"unmocked 0xc248 returned {rc:#x}, key32={bytes(emu.mu.mem_read(outb,32)).hex()}")
except Exception as e:
    from unicorn.arm_const import UC_ARM_REG_PC
    pc = emu.mu.reg_read(UC_ARM_REG_PC)
    print(f"unmocked 0xc248 stopped: {type(e).__name__}: {e}, PC={pc:#x} (rva {pc-b if b<=pc<b+0xb0000 else -1:#x})")
