import sys, os, struct
sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work")
from uc_pe import ArmPeEmu
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *

DLL = r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll"

def make_emu():
    emu = ArmPeEmu(DLL, base=0x10000000)
    # silence logger global level checks: 0x100a13d8 is logger struct whose [0] is level
    emu.write_u32(0x100a13d8, 100)
    # stack canary global: let 0x7d440 pass by hooking 0x7d440 -> return cleanly
    return emu

print("================ EXPERIMENT 2A: Stream SETUP type dispatch slice 0x10015F04..0x10015FD4 ================")
for typ in [100, 101, 102, 110, 111, 113]:
    emu = make_emu()
    mu = emu.mu
    scratch = emu.malloc(0x4000, 16)
    mu.mem_write(scratch, b"\0" * 0x4000)
    logger_lvl = emu.malloc(16, 4)
    emu.write_u32(logger_lvl, 0)  # [r8] = 0 <= 0x32 so it enters log formatting branch 0x15fb4
    mu.reg_write(UC_ARM_REG_R4, typ)
    mu.reg_write(UC_ARM_REG_R6, 1)       # count = 1
    mu.reg_write(UC_ARM_REG_FP, 0)       # i = 0
    mu.reg_write(UC_ARM_REG_R7, scratch) # session ptr
    mu.reg_write(UC_ARM_REG_R8, logger_lvl)
    mu.reg_write(UC_ARM_REG_SL, scratch + 0x1000) # r10/sl = logger global ptr (avoid r4 at 0x15fd0 ldr r4,[sp,#0x30] - stack ok)
    # ensure stack slot [sp, #0x24] etc. zeroed
    sp = mu.reg_read(UC_ARM_REG_SP)
    mu.mem_write(sp - 0x100, b"\0" * 0x200)

    events = []
    HANDLERS = {0x1001390c: "audio_handler_0x1390c(type100/101)", 0x10014f74: "stream102_handler_0x14f74", 0x10013150: "video110_handler_0x13150"}
    def on_code(uc, addr, size, ud):
        if addr in HANDLERS:
            r0 = uc.reg_read(UC_ARM_REG_R0)
            r1 = uc.reg_read(UC_ARM_REG_R1)
            events.append(f"HIT {HANDLERS[addr]} (r1={r1:#x})")
            uc.reg_write(UC_ARM_REG_R0, 0)  # return success 0 so function continues normally
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif addr == 0x1005a824:  # log print fmt at r3 (or stack)
            try:
                r3 = uc.reg_read(UC_ARM_REG_R3)
                r1 = uc.reg_read(UC_ARM_REG_R1)
                s3 = emu.read_cstr(r3) if r3 > 0x10000000 else b""
                s1 = emu.read_cstr(r1) if r1 > 0x10000000 else b""
                sp_v = uc.reg_read(UC_ARM_REG_SP)
                arg0 = struct.unpack("<I", bytes(uc.mem_read(sp_v, 4)))[0]
                arg1 = struct.unpack("<I", bytes(uc.mem_read(sp_v+4, 4)))[0]
                events.append(f"LOG r3={s3!r} r1={s1!r} stack_arg0={arg0} arg1={arg1}")
            except Exception as e:
                events.append(f"LOG err {e}")
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif addr == 0x1005a33c:  # log level query
            uc.reg_write(UC_ARM_REG_R0, 1)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif addr == 0x10015fd4:  # cmp fp, r6 after fp++ -> stop here
            events.append("LOOP_NEXT_STREAM_DONE (reached 0x15FD4 cleanly)")
            uc.reg_write(UC_ARM_REG_PC, emu.ret_sentinel)
    mu.hook_add(UC_HOOK_CODE, on_code, begin=0x10000000, end=0x10100000)
    sp = mu.reg_read(UC_ARM_REG_SP)
    mu.reg_write(UC_ARM_REG_LR, emu.ret_sentinel)
    mu.emu_start(0x10015F04, emu.ret_sentinel, count=20000)
    print(f"input type={typ} (0x{typ:x}): final PC={mu.reg_read(UC_ARM_REG_PC):#x}")
    for e in events:
        print("   ", e)
