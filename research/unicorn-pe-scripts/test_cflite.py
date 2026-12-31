import sys, plistlib
sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work")
from uc_pe import ArmPeEmu
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_LR, UC_ARM_REG_SP

emu = ArmPeEmu(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll")
mu = emu.mu

# Install more WinCE CRT/atomic handlers lazily as needed
def add_handlers():
    def r(n):
        return lambda: mu.reg_read([UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3][n])
    # atomic inc/dec (used on refcount at obj+4 via 0x1007ce58 ordinal 0x5d3 / 0x5d4 etc.)
    def atomic_add():
        p, v = r(0)(), r(1)()
        old = emu.read_u32(p)
        emu.write_u32(p, (old + v) & 0xffffffff)
        return (old + v) & 0xffffffff
    emu.imp_handlers[0x5d3] = lambda e: atomic_add()  # InterlockedIncrement-like? check signature: r0=addr? we'll log first if fails

# Probe 0x1007ce58 signature from CFRelease: at 0x1d3ac `add r0, r4, #4; bl #0x1007ce58` -> single arg = &refcount (InterlockedDecrement!)
# ordinal 0x5d3 (thunk 0x1007ce58): InterlockedDecrement(&val) returns new value
# Let's run and let unhandled ordinal errors tell us exact args if needed.

def cstr_ptr(s):
    return emu.write_cstr(s)

def new_cfstr(s):
    return emu.call(emu.base + 0x1cca4, (0, cstr_ptr(s), 0x08000100))

def dict_new():
    return emu.call(emu.base + 0x1ca60, (0, 0, emu.base + 0x82e90, emu.base + 0x82ea8))

def arr_new():
    return emu.call(emu.base + 0x1c6d0, (0, 0, emu.base + 0x82e68))

def dict_set(d, key, val):
    k = new_cfstr(key)
    emu.call(emu.base + 0x1caf8, (d, k, val))
    emu.call(emu.base + 0x1c5e4, (k,))  # CFRelease
    if val and val > emu.base:
        pass

def dict_set_int(d, key, val):
    k = new_cfstr(key)
    r = emu.call(emu.base + 0x2762c, (d, k, val & 0xffffffff, (val >> 32) & 0xffffffff))
    emu.call(emu.base + 0x1c5e4, (k,))
    assert r == 0, f"setInt {key} returned {r:#x}"

def arr_append_str(arr, s):
    k = new_cfstr(s)
    emu.call(emu.base + 0x1c768, (arr, k))
    emu.call(emu.base + 0x1c5e4, (k,))

def set_bool_false(d, key):
    kfalse_ptr = emu.read_u32(emu.base + 0xa1634)
    print(f"*(base+0xa1634) = {kfalse_ptr:#x} (expected base+0xa1628 = {emu.base+0xa1628:#x})")
    k = new_cfstr(key)
    emu.call(emu.base + 0x1caf8, (d, k, kfalse_ptr))
    emu.call(emu.base + 0x1c5e4, (k,))

# Build 111 viewAreas outer array + safeArea exactly like SensusCarPlay
va = dict_new()
assert va != 0, "CFMutableDictionaryCreate failed"
dict_set_int(va, "originXPixels", 0)
dict_set_int(va, "originYPixels", 0)
dict_set_int(va, "widthPixels", 640)
dict_set_int(va, "heightPixels", 480)
dict_set_int(va, "initialViewArea", 0)
set_bool_false(va, "viewAreaTransitionControl")
set_bool_false(va, "viewAreaSupportsFocusTransfer")

safe = dict_new()
dict_set_int(safe, "originXPixels", 88)
dict_set_int(safe, "originYPixels", 42)
dict_set_int(safe, "widthPixels", 464)
dict_set_int(safe, "heightPixels", 370)
set_bool_false(safe, "drawUIOutsideSafeArea")
dict_set(va, "safeArea", safe)
adj = arr_new()
dict_set(va, "adjacentViewAreas", adj)
set_bool_false(va, "cornerMasks")

arr = arr_new()
emu.call(emu.base + 0x1c768, (arr, va))

# Serialize to binary plist via CFPropertyListCreateData(0, arr, 200, 0, 0)
data_obj = emu.call(emu.base + 0x1cfa0, (0, arr, 200, 0, 0))
print("CFPropertyListCreateData returned CFDataRef:", hex(data_obj))
if data_obj == 0:
    raise SystemExit("serialization returned NULL")

# Find length and bytes: 0x1c840 and 0x1c868
r1 = emu.call(emu.base + 0x1c840, (data_obj,))
r2 = emu.call(emu.base + 0x1c868, (data_obj,))
print(f"0x1c840 -> {r1:#x} ({r1}), 0x1c868 -> {r2:#x} ({r2})")
# whichever looks like a pointer inside emu memory is byte ptr, the other is length
if 0x60000000 <= r2 < 0x71000000:
    n, p = r1, r2
elif 0x60000000 <= r1 < 0x71000000:
    n, p = r2, r1
else:
    # inspect memory around data_obj
    print("data_obj words:", [hex(emu.read_u32(data_obj + 4*k)) for k in range(10)])
    raise SystemExit("could not identify CFDataGetBytePtr")

blob = bytes(mu.mem_read(p, n))
print("bplist header:", blob[:16], "len:", len(blob))
parsed = plistlib.loads(blob)
print("PARSED PLIST FROM REAL DipoClient.dll CFLite:")
import pprint
pprint.pprint(parsed)

assert isinstance(parsed, list) and len(parsed) == 1
pv = parsed[0]
assert pv["widthPixels"] == 640 and pv["heightPixels"] == 480
assert pv["viewAreaTransitionControl"] is False
assert pv["viewAreaSupportsFocusTransfer"] is False
assert pv["cornerMasks"] is False
assert isinstance(pv["cornerMasks"], bool)
assert pv["safeArea"]["originXPixels"] == 88 and pv["safeArea"]["originYPixels"] == 42
assert pv["safeArea"]["widthPixels"] == 464 and pv["safeArea"]["heightPixels"] == 370
assert pv["safeArea"]["drawUIOutsideSafeArea"] is False and isinstance(pv["safeArea"]["drawUIOutsideSafeArea"], bool)
assert pv["adjacentViewAreas"] == []
print("\nALL PLIST TYPE/VALUE ASSERTIONS PASSED (including exact bool False, not integer 0)!")
