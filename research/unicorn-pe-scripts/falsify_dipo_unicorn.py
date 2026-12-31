import struct, os, sys, json
sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work")
from unicorn import *
from unicorn.arm_const import *
from uc_pe import ArmPeEmu

w = r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work"
dll_path = os.path.join(w, "DipoClient.dll")

def add_string_handlers(emu):
    def tolower_fn(e):
        r0 = e.mu.reg_read(UC_ARM_REG_R0) & 0xFF
        c = chr(r0)
        return ord(c.lower()) if "a" <= c <= "z" else r0
    def strlen_fn(e):
        p = e.mu.reg_read(UC_ARM_REG_R0)
        s = bytes(e.mu.mem_read(p, 4096)).split(b"\x00")[0]
        return len(s)
    emu.imp_handlers[0x442] = tolower_fn   # symmetric case fold
    emu.imp_handlers[0xa63] = strlen_fn    # string length (used by 0x689ac suffix matcher)

def run_dispatch(method, path, proto="HTTP/1.1", ctx_1d0=0, srv_9c=0, gate_9d=0):
    emu = ArmPeEmu(dll_path)
    add_string_handlers(emu)
    mu = emu.mu

    rec = {
        "method": method, "path": path, "proto": proto,
        "ctx_1d0": ctx_1d0, "srv_9c": srv_9c, "gate_0x9d": gate_9d,
        "status_code": None, "status_line_proto": None,
        "headers": [], "handlers_hit": [],
        "func_return_r0": None, "err": None,
    }

    def rs(p):
        if p is None or p == 0 or p < 0x10000000 or p > 0x11000000:
            return None
        s = b""
        try:
            for i in range(256):
                ch = bytes(mu.mem_read(p + i, 1))
                if ch == b"\x00": break
                s += ch
            if all(32 <= c < 127 for c in s):
                return s.decode()
        except Exception:
            pass
        return None

    def ret_r(r0=0):
        def h(emu_, addr, size, user):
            mu.reg_write(UC_ARM_REG_R0, r0)
            mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))
        return h

    def hook_status(emu_, addr, size, user):
        r1 = mu.reg_read(UC_ARM_REG_R1)
        r2 = mu.reg_read(UC_ARM_REG_R2)
        rec["status_line_proto"] = rs(r1)
        rec["status_code"] = r2
        mu.reg_write(UC_ARM_REG_R0, 0)
        mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))

    def hook_header(emu_, addr, size, user):
        r1 = mu.reg_read(UC_ARM_REG_R1)
        r2 = mu.reg_read(UC_ARM_REG_R2)
        r3 = mu.reg_read(UC_ARM_REG_R3)
        rec["headers"].append((rs(r1), rs(r2), rs(r3) if rs(r3) is not None else hex(r3)))
        mu.reg_write(UC_ARM_REG_R0, 0)
        mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))

    framework = {
        0x10051a3c, 0x100525c8, 0x100510b0, 0x10051a6c, 0x10050e44,
        0x10050194, 0x100516ac, 0x1005a824, 0x1005a33c, 0x1005110c,
        0x10066d3c, 0x10066e08, 0x100689ac, 0x10066c64, 0x10066cd0,
    }

    # Collect ALL bl targets inside the main dispatch block so no handler runs raw on fake structs
    code = bytes(mu.mem_read(0x10008400, 0x900))
    bl_targets = set()
    for ins in emu.md.disasm(code, 0x10008400):
        if ins.mnemonic in ("bl", "blx") and ins.op_str.startswith("#"):
            t = int(ins.op_str[1:], 16)
            if t not in framework and not (0x10008400 <= t < 0x10008d00):
                bl_targets.add(t)

    rec["non_route_helpers"] = []
    for t in sorted(bl_targets):
        def mk_h(va):
            def h(emu_, addr, size, user):
                if va == 0x10005d4c:
                    # PIN/pairing verification helper returns 0 on success
                    if "0x10005d4c(ret=0)" not in rec["non_route_helpers"]:
                        rec["non_route_helpers"].append("0x10005d4c(ret=0)")
                    mu.reg_write(UC_ARM_REG_R0, 0)
                elif 0x10010000 <= va < 0x10080000:
                    # utility/helper functions (not route handlers): return 0 so branches treat as success/no-op
                    if f"{va:#x}(helper ret=0)" not in rec["non_route_helpers"]:
                        rec["non_route_helpers"].append(f"{va:#x}(helper ret=0)")
                    mu.reg_write(UC_ARM_REG_R0, 0)
                else:
                    if va < 0x10010000:
                        rec["handlers_hit"].append(f"{va:#x}")
                    mu.reg_write(UC_ARM_REG_R0, 0xC8)
                mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))
            return h
        mu.hook_add(UC_HOOK_CODE, mk_h(t), begin=t, end=t)

    mu.hook_add(UC_HOOK_CODE, hook_status, begin=0x10051a3c, end=0x10051a3c)
    mu.hook_add(UC_HOOK_CODE, hook_header, begin=0x100525c8, end=0x100525c8)
    for va in [0x100510b0, 0x10051a6c, 0x10050e44, 0x10050194, 0x100516ac, 0x1005110c]:
        mu.hook_add(UC_HOOK_CODE, ret_r(0), begin=va, end=va)
    for va in [0x1005a824, 0x1005a33c]:
        mu.hook_add(UC_HOOK_CODE, ret_r(0), begin=va, end=va)

    # global gate object at [0x100a2168] with byte +0x9d
    gptr = emu.malloc(0x400, 16)
    mu.mem_write(gptr, b"\x00" * 0x400)
    mu.mem_write(gptr + 0x9d, bytes([gate_9d & 1]))
    emu.write_u32(0x100a2168, gptr)

    arg0 = emu.malloc(0x1000, 16)
    resp_obj = emu.malloc(0x4000, 16)
    mu.mem_write(arg0, b"\x00" * 0x1000)
    mu.mem_write(resp_obj, b"\x00" * 0x4000)
    emu.write_u32(arg0 + 0x1c0, resp_obj)

    req = emu.malloc(0x3000, 16)
    mu.mem_write(req, b"\x00" * 0x3000)
    m_ptr = emu.write_cstr(method)
    p_ptr = emu.write_cstr(path)
    pr_b = proto.split("/")[0]
    pr_ptr = emu.write_cstr(pr_b)
    emu.write_u32(req + 0x201c, m_ptr)
    emu.write_u32(req + 0x2020, len(method.encode()))
    emu.write_u32(req + 0x2050, p_ptr)
    emu.write_u32(req + 0x2054, len(path.encode()))
    emu.write_u32(req + 0x2070, pr_ptr)
    emu.write_u32(req + 0x2074, len(pr_b.encode()))

    r6 = emu.malloc(0x2000, 16)
    srv = emu.malloc(0x2000, 16)
    mu.mem_write(r6, b"\x00" * 0x2000)
    mu.mem_write(srv, b"\x00" * 0x2000)
    emu.write_u32(r6, srv)
    mu.mem_write(srv + 0x9c, bytes([srv_9c & 1]))
    mu.mem_write(r6 + 0x1d0, bytes([ctx_1d0 & 0xFF]))
    p4 = emu.malloc(0x1000, 16)
    mu.mem_write(p4, b"\x00" * 0x1000)
    emu.write_u32(p4 + 0x1c0, resp_obj)
    emu.write_u32(r6 + 4, p4)

    trace = []
    def btrace(emu_, addr, size, user):
        if 0x10008500 <= addr < 0x10008cc8:
            trace.append(addr)
    mu.hook_add(UC_HOOK_CODE, btrace)
    try:
        ret = emu.call(0x10008400, [arg0, req, r6], count=1000000)
        # compress consecutive runs to unique decision PCs (keep order, drop consecutive repeats)
        comp = []
        for pc in trace:
            if not comp or comp[-1] != pc:
                comp.append(pc)
        rec["decision_pcs"] = [hex(x) for x in comp if (emu.read_u32(x) & 0x0f000000) == 0x0a000000 or x in (0x10008c6c, 0x10008c74, 0x10008820, 0x10008880)]
        rec["func_return_r0"] = ret & 0xFFFFFFFF
    except Exception as ex:
        rec["err"] = str(ex)[:300]
    rec["heap_canary_bad"] = [hex(x) for x in emu.check_heap_canaries()]
    rec["bl_targets_hooked"] = [hex(x) for x in sorted(bl_targets)]
    return rec

def run_stream_type(stype):
    emu = ArmPeEmu(dll_path)
    add_string_handlers(emu)
    mu = emu.mu
    res = {"type": stype, "handlers_hit": [], "unsupported_log": False, "log_r4": None,
           "end_pc": None, "status_r0": None, "err": None}
    def mk_ret_handler(name):
        def h(emu_, addr, size, user):
            res["handlers_hit"].append(name)
            mu.reg_write(UC_ARM_REG_R0, 0)
            mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))
        return h
    mu.hook_add(UC_HOOK_CODE, mk_ret_handler("0x10013150 (110 main video)"), begin=0x10013150, end=0x10013150)
    mu.hook_add(UC_HOOK_CODE, mk_ret_handler("0x1001390c (100/101 audio)"), begin=0x1001390c, end=0x1001390c)
    mu.hook_add(UC_HOOK_CODE, mk_ret_handler("0x10014f74 (102 audio)"), begin=0x10014f74, end=0x10014f74)

    def at_log_branch(emu_, addr, size, user):
        res["unsupported_log"] = True
        res["log_r4"] = mu.reg_read(UC_ARM_REG_R4)
    mu.hook_add(UC_HOOK_CODE, at_log_branch, begin=0x10015fb4, end=0x10015fb4)

    def skip_logger(emu_, addr, size, user):
        mu.reg_write(UC_ARM_REG_R0, 0)
        mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))
    mu.hook_add(UC_HOOK_CODE, skip_logger, begin=0x1005a824, end=0x1005a824)
    mu.hook_add(UC_HOOK_CODE, skip_logger, begin=0x1005a33c, end=0x1005a33c)

    r8_ptr = emu.malloc(0x100, 16)
    mu.mem_write(r8_ptr, b"\x00" * 0x100)
    r7_ptr = emu.malloc(0x2000, 16)
    mu.mem_write(r7_ptr, b"\x00" * 0x2000)
    sl_ptr = emu.malloc(0x200, 16)
    mu.mem_write(sl_ptr, b"\x00" * 0x200)

    mu.reg_write(UC_ARM_REG_SP, emu.sp_init - 0x200)
    mu.reg_write(UC_ARM_REG_LR, emu.ret_sentinel)
    mu.reg_write(UC_ARM_REG_R4, stype)
    mu.reg_write(UC_ARM_REG_R6, 1)          # streams count = 1
    mu.reg_write(UC_ARM_REG_R11, 0)         # FP = loop index i = 0
    mu.reg_write(UC_ARM_REG_R8, r8_ptr)     # log context struct
    mu.reg_write(UC_ARM_REG_R7, r7_ptr)     # session ptr arg for handler
    mu.reg_write(UC_ARM_REG_R5, sl_ptr)     # streams item ptr
    mu.reg_write(UC_ARM_REG_R10, sl_ptr)    # SL arg

    try:
        mu.emu_start(0x10015f04, until=0x10015fd0, count=100000)
        res["end_pc"] = hex(mu.reg_read(UC_ARM_REG_PC))
        res["status_r0"] = mu.reg_read(UC_ARM_REG_R0)
    except UcError as ex:
        res["err"] = str(ex)
        res["end_pc"] = hex(mu.reg_read(UC_ARM_REG_PC))
    res["heap_canary_bad"] = [hex(x) for x in emu.check_heap_canaries()]
    return res

results = {"stream_setup_types": [], "rtsp_dispatch": [], "bl_targets_hooked": None}

for t in [99, 100, 101, 102, 110, 111, 112]:
    results["stream_setup_types"].append(run_stream_type(t))

path = "/ctrl-int/1/connect"
# (label, method, path, ctx_1d0, srv_9c, gate_9d)
# ctx_1d0=0, srv_9c=0, gate_9d=0 -> normal active session (not PIN-gated)
# srv_9c=1, ctx_1d0=0, gate_9d=1 -> PIN/digest unauthenticated restriction active
cases = [
    ("CTRL-1 normal session: GET /info", "GET", "/info", 0, 0, 0),
    ("CTRL-2 normal session: POST /command", "POST", "/command", 0, 0, 0),
    ("CTRL-3 normal session: OPTIONS", "OPTIONS", "*", 0, 0, 0),
    ("TARGET-1 normal session: GET /ctrl-int/1/connect (exact SensusCarPlay bytes)", "GET", path, 0, 0, 0),
    ("TARGET-2 normal session: POST /ctrl-int/1/connect", "POST", path, 0, 0, 0),
    ("TARGET-3 PIN unauth gate active: GET /ctrl-int/1/connect", "GET", path, 0, 1, 1),
    ("TARGET-4 PIN unauth gate active: POST /ctrl-int/1/connect", "POST", path, 0, 1, 1),
    ("TARGET-5 unauth allowlist positive control: GET /info under PIN gate", "GET", "/info", 0, 1, 1),
    ("TARGET-6 unauth allowlist positive control: POST /pair-setup under PIN gate", "POST", "/pair-setup", 0, 1, 1),
]
for label, m, p, c1d0, s9c, g9d in cases:
    r = run_dispatch(m, p, "HTTP/1.1", c1d0, s9c, g9d)
    r["label"] = label
    results["bl_targets_hooked"] = r.pop("bl_targets_hooked")
    results["rtsp_dispatch"].append(r)

# Verify core harness controls (normal live session)
for r in results["rtsp_dispatch"]:
    assert r["err"] is None, f"Emulation error in {r['label']}: {r['err']}"
    assert not r["heap_canary_bad"], f"Heap canary corrupt in {r['label']}"
assert results["rtsp_dispatch"][0]["handlers_hit"] == ["0x10007730"] and results["rtsp_dispatch"][0]["status_code"] == 200
assert len(results["rtsp_dispatch"][1]["handlers_hit"]) >= 1 and results["rtsp_dispatch"][1]["status_code"] == 200
assert results["rtsp_dispatch"][2]["status_code"] == 200 and results["rtsp_dispatch"][2]["handlers_hit"] == []
out = os.path.join(w, "falsify_dipo_results.json")
json.dump(results, open(out, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
print("WROTE", out)
print("\n=== A. STREAM SETUP TYPE DISPATCH (Unicorn real ARM code 0x10015F04..0x15FD0) ===")
for r in results["stream_setup_types"]:
    print(json.dumps(r, ensure_ascii=False))
print("\n=== B. RTSP DISPATCH 0x10008400 (Unicorn real ARM code; handlers hook-returned 200) ===")
for r in results["rtsp_dispatch"]:
    s = {k: v for k, v in r.items() if k != "bl_targets_hooked"}
    print(json.dumps(s, ensure_ascii=False))
print("\nALL HARD ASSERTIONS PASSED.")




