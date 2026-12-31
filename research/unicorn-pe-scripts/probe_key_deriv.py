import sys
sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work")
from uc_pe import ArmPeEmu

emu = ArmPeEmu(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll")
b = emu.base
emu.md.skipdata = True

def dump(start, end):
    for ins in emu.md.disasm(bytes(emu.mu.mem_read(b + start, end - start)), b + start):
        print(f"{ins.address - b:#07x}: {ins.mnemonic:8s} {ins.op_str}")

print("=== stream dispatch loop 0x15e90..0x15fd0 ===")
dump(0x15e90, 0x15fd0)
print("=== 0x13150 (110 stream setup) 0x13150..0x13420 ===")
dump(0x13150, 0x13420)
