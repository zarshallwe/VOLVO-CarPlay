import sys, struct
sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work")
from uc_pe import ArmPeEmu
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_R4

emu = ArmPeEmu(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll")
mu = emu.mu

# Inspect internal allocation function 0x1007d348 to see if we can let it run or stub it
print("disasm 0x1007d348..0x1007d378:")
for ins in emu.md.disasm(bytes(mu.mem_read(0x1007d348, 0x30)), 0x1007d348):
    print(f"  {ins.address:#x}: {ins.mnemonic} {ins.op_str}")

# Try running DllMain entry with native internal CRT functions (fully self-contained static DLL)
entry_va = emu.base + emu.entry_rva
try:
    r = emu.call(entry_va, (emu.base, 1, 0), count=20_000_000)
    print("DllMain returned:", r, hex(r))
except Exception as e:
    print("DllMain exception:", e)

# Scan .data slots pointing to objects with magic 0x56
seen = {}
for va in range(emu.base + 0xa1000, emu.base + 0xa2a00, 4):
    ptr = emu.read_u32(va)
    if emu.heap_base <= ptr < emu.heap_base + emu.heap_size - 32 or emu.base <= ptr < emu.base + 0xad000:
        try:
            raw = bytes(mu.mem_read(ptr, 16))
        except Exception:
            continue
        if raw[0] == 0x56 and 0 < raw[1] < 80:
            seen.setdefault(raw[1], []).append((va, ptr, raw.hex()))

print("=== .data object pointer slots grouped by typeID ===")
for t, items in sorted(seen.items()):
    print(f"typeID {t}: {len(items)} slots")
    for va, ptr, hx in items[:10]:
        print(f"   slot VA={va:#x} RVA={va - emu.base:#x} -> obj={ptr:#x} bytes={hx}")
