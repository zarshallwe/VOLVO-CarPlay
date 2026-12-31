import struct, os, sys, json, subprocess
sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work")
from unicorn import *
from unicorn.arm_const import *
from uc_pe import ArmPeEmu

w = r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work"
dll_path = os.path.join(w, "DipoClient.dll")

# Exact request bytes from SensusCarPlay src/finder.h:119-123, session.h:247 (Version="950.7.1")
# Test MAC = AA:BB:0C:0D:0E:0F (same factory MAC literal as SensusCarPlay tests/receiver.cpp:127)
mac_bytes = [0xAA, 0xBB, 0x0C, 0x0D, 0x0E, 0x0F]
mac_int = 0
for b in mac_bytes:
    mac_int = (mac_int << 8) | b
host_val = "192.168.1.5"   # concrete instance of finder.h `host` (copied verbatim, no port appended by finder.h:119-121)
raw_req = (
    f"GET /ctrl-int/1/connect HTTP/1.1\r\nHost: {host_val}\r\n"
    f"User-Agent: AirPlay/950.7.1\r\n"
    f"AirPlay-Receiver-Device-ID: {mac_int}\r\n"
    "Connection: close\r\n\r\n"
).encode("ascii")

def add_string_handlers(emu):
    def tolower_fn(e):
        r0 = e.mu.reg_read(UC_ARM_REG_R0) & 0xFF
        c = chr(r0)
        return ord(c.lower()) if "a" <= c <= "z" else r0
    def strlen_fn(e):
        p = e.mu.reg_read(UC_ARM_REG_R0)
        s = bytes(e.mu.mem_read(p, 4096)).split(b"\x00")[0]
        return len(s)
    emu.imp_handlers[0x442] = tolower_fn
    emu.imp_handlers[0xa63] = strlen_fn

def read_cstr_mem(mu, p, maxlen=300):
    if p is None or p == 0 or p < 0x10000000 or p > 0x11000000:
        return None
    s = b""
    try:
        for i in range(maxlen):
            ch = bytes(mu.mem_read(p + i, 1))
            if ch == b"\x00": break
            s += ch
        if all(32 <= c < 127 for c in s):
            return s.decode()
    except Exception:
        pass
    return None

def run_case(state_name, ctx_1d0, srv_9c, gate_9d, raw_bytes):
    # Parse method/path/proto from the exact raw request bytes (same offsets as HTTPMessage layout)
    hdr = raw_bytes.split(b"\r\n", 1)[0].decode()
    method, path, proto_full = hdr.split(" ")
    proto_tok = proto_full.split("/")[0]

    emu = ArmPeEmu(dll_path)
    add_string_handlers(emu)
    mu = emu.mu

    rec = {
        "state": state_name,
        "ctx_plus_0x1d0": ctx_1d0, "srv_plus_0x9c": srv_9c, "global_0x100a2168_obj_plus_0x9d": gate_9d,
        "raw_request_ascii": raw_bytes.decode(),
        "method": method, "path": path,
        "status_code": None, "status_line_proto": None,
        "headers": [], "route_handlers_hit": [],
        "logs": [], "non_route_calls": [],
        "func_return_r0": None, "err": None, "heap_canary_bad": [],
    }

    def ret_r(r0=0):
        def h(emu_, addr, size, user):
            mu.reg_write(UC_ARM_REG_R0, r0)
            mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))
        return h

    def hook_status(emu_, addr, size, user):
        rec["status_line_proto"] = read_cstr_mem(mu, mu.reg_read(UC_ARM_REG_R1))
        rec["status_code"] = mu.reg_read(UC_ARM_REG_R2)
        mu.reg_write(UC_ARM_REG_R0, 0)
        mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))

    def hook_header(emu_, addr, size, user):
        r1 = mu.reg_read(UC_ARM_REG_R1)
        r2 = mu.reg_read(UC_ARM_REG_R2)
        r3 = mu.reg_read(UC_ARM_REG_R3)
        rec["headers"].append([read_cstr_mem(mu, r1), read_cstr_mem(mu, r2), r3 if r3 > 0x10000 else r3])
        mu.reg_write(UC_ARM_REG_R0, 0)
        mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))

    def hook_log(emu_, addr, size, user):
        # Signature at call sites: (r0=logctx, r1=srcfile_or_tag, r2=level(0x32), r3=fmt_str, [sp]=arg0, [sp+4]=arg1, ...)
        sp = mu.reg_read(UC_ARM_REG_SP)
        r2 = mu.reg_read(UC_ARM_REG_R2)
        r3 = mu.reg_read(UC_ARM_REG_R3)
        fmt = read_cstr_mem(mu, r3, 300)
        # read 4 stack varargs (safe words from our allocated stack)
        args = [mu.reg_read(UC_ARM_REG_R0)]
        stack_words = []
        for k in range(4):
            try:
                w32 = struct.unpack("<I", bytes(mu.mem_read(sp + 4*k, 4)))[0]
                stack_words.append(w32)
            except Exception:
                stack_words.append(None)
        # Decode common %.*s %.*s (stack_words = [n0, p0, n1, p1]) if fmt contains %.*
        rendered = fmt
        if fmt and "%.*s" in fmt and stack_words[0] is not None:
            try:
                n0, p0, n1, p1 = stack_words[0], stack_words[1], stack_words[2], stack_words[3]
                s0 = bytes(mu.mem_read(p0, min(max(n0,0),128))).decode(errors="replace") if 0x10000000 <= p0 < 0x11000000 and n0 < 256 else ""
                s1 = bytes(mu.mem_read(p1, min(max(n1,0),128))).decode(errors="replace") if 0x10000000 <= p1 < 0x11000000 and n1 < 256 else ""
                parts = fmt.split("%.*s")
                if len(parts) == 3:
                    rendered = parts[0] + s0 + parts[1] + s1 + parts[2]
            except Exception:
                pass
        rec["logs"].append({"call_va": "0x1005a824", "level_r2": r2, "fmt_va": hex(r3), "fmt": fmt, "stack_words_hex": [hex(x) if x is not None else None for x in stack_words], "rendered_best_effort": rendered})
        mu.reg_write(UC_ARM_REG_R0, 0)
        mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))

    framework = {
        0x10051a3c, 0x100525c8, 0x100510b0, 0x10051a6c, 0x10050e44,
        0x10050194, 0x100516ac, 0x1005a824, 0x1005a33c, 0x1005110c,
        0x10066d3c, 0x10066e08, 0x100689ac,
    }
    code = bytes(mu.mem_read(0x10008400, 0x900))
    bl_targets = set()
    for ins in emu.md.disasm(code, 0x10008400):
        if ins.mnemonic in ("bl", "blx") and ins.op_str.startswith("#"):
            t = int(ins.op_str[1:], 16)
            if t not in framework and not (0x10008400 <= t < 0x10008d00):
                bl_targets.add(t)

    for t in sorted(bl_targets):
        def mk_h(va):
            def h(emu_, addr, size, user):
                if va == 0x10005d4c:
                    # 0x5d4c is invoked right before hardcoded r4=0x193 (403) at 0x8724-0x8730 / 0x8c24-0x8c2c:
                    # record invocation without altering control flow outcome (0x8400 hardcodes 403 right after it).
                    rec["non_route_calls"].append(f"{va:#x} (called just before hardcoded 403 block)")
                    mu.reg_write(UC_ARM_REG_R0, 0)
                elif 0x10010000 <= va < 0x10080000:
                    rec["non_route_calls"].append(f"{va:#x}(helper ret=0)")
                    mu.reg_write(UC_ARM_REG_R0, 0)
                else:
                    if va < 0x10010000:
                        rec["route_handlers_hit"].append(f"{va:#x}")
                    mu.reg_write(UC_ARM_REG_R0, 0xC8)
                mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))
            return h
        mu.hook_add(UC_HOOK_CODE, mk_h(t), begin=t, end=t)

    mu.hook_add(UC_HOOK_CODE, hook_status, begin=0x10051a3c, end=0x10051a3c)
    mu.hook_add(UC_HOOK_CODE, hook_header, begin=0x100525c8, end=0x100525c8)
    mu.hook_add(UC_HOOK_CODE, hook_log, begin=0x1005a824, end=0x1005a824)
    mu.hook_add(UC_HOOK_CODE, ret_r(0), begin=0x1005a33c, end=0x1005a33c)
    for va in [0x100510b0, 0x10051a6c, 0x10050e44, 0x10050194, 0x100516ac, 0x1005110c]:
        mu.hook_add(UC_HOOK_CODE, ret_r(0), begin=va, end=va)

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
    pr_ptr = emu.write_cstr(proto_tok)
    emu.write_u32(req + 0x201c, m_ptr)
    emu.write_u32(req + 0x2020, len(method.encode()))
    emu.write_u32(req + 0x2050, p_ptr)
    emu.write_u32(req + 0x2054, len(path.encode()))
    emu.write_u32(req + 0x2070, pr_ptr)
    emu.write_u32(req + 0x2074, len(proto_tok.encode()))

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

    try:
        ret = emu.call(0x10008400, [arg0, req, r6], count=1000000)
        rec["func_return_r0"] = ret & 0xFFFFFFFF
    except Exception as ex:
        rec["err"] = str(ex)[:300]
    rec["heap_canary_bad"] = [hex(x) for x in emu.check_heap_canaries()]
    return rec

states = [
    ("S1_未配对_PIN/未验证门禁开启(ctx_1d0=0, srv_9c=0, gate_9d=1)", 0, 0, 1),
    ("S2_未配对_会话鉴权标志开启(ctx_1d0=0, srv_9c=1, gate_9d=1)", 0, 1, 1),
    ("S3_已配对正常CarPlay会话(ctx_1d0=1已验证字节非零, gate_9d=0)", 1, 0, 0),
    ("S3b_已配对正常会话_备选字段组合(ctx_1d0=0, srv_9c=0, gate_9d=0)", 0, 0, 0),
]

results = {
    "physical_network_note": "PC not connected to vehicle CarPlay USB network; cannot send live TCP packet to car/iPhone from this PC.",
    "sensuscarplay_source_refs": "src/finder.h:119-123; src/session.h:247 (Version=950.7.1); MAC AA:BB:0C:0D:0E:0F -> " + str(mac_int),
    "raw_request_hex": raw_req.hex(),
    "raw_request_bytes_len": len(raw_req),
    "target_mac_decimal": mac_int,
    "target_runs": [],
    "positive_controls_same_states": [],
}

for name, c1d0, s9c, g9d in states:
    results["target_runs"].append(run_case(name, c1d0, s9c, g9d, raw_req))
    ctrl_info = b"GET /info HTTP/1.1\r\nHost: 192.168.1.5\r\nCSeq: 1\r\n\r\n"
    results["positive_controls_same_states"].append(run_case(name + " | POSCTRL GET /info", c1d0, s9c, g9d, ctrl_info))

# Also POST variant of target in normal paired session S3b for completeness
raw_post = raw_req.replace(b"GET /ctrl-int/1/connect", b"POST /ctrl-int/1/connect", 1)
results["target_post_S3b"] = run_case(states[3][0] + " | POST variant", 0, 0, 0, raw_post)

# Verify harness integrity via positive controls where gate allows /info (S3, S3b)
assert results["target_runs"][2]["err"] is None and results["target_runs"][3]["err"] is None
assert results["target_runs"][0]["err"] is None and results["target_runs"][1]["err"] is None
assert results["positive_controls_same_states"][2]["status_code"] == 200, results["positive_controls_same_states"][2]
assert results["positive_controls_same_states"][3]["status_code"] == 200, results["positive_controls_same_states"][3]

# Also read literal strings at 0x1007f844 and 0x1007f7fc statically for evidence citation
emu_s = ArmPeEmu(dll_path)
lits = {
    "0x1007f844": read_cstr_mem(emu_s.mu, 0x1007f844, 200),
    "0x1007f7fc": read_cstr_mem(emu_s.mu, 0x1007f7fc, 200),
    "0x10081cc4": read_cstr_mem(emu_s.mu, 0x10081cc4, 200),
}
results["literal_strings"] = lits

out = os.path.join(w, "falsify_7000_3states.json")
json.dump(results, open(out, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
print("WROTE", out)
print(f"RAW LEN={len(raw_req)} MAC_DEC={mac_int}")
print("RAW REQUEST BYTES (repr):")
print(repr(raw_req.decode()))
print("LITERAL STRINGS:", json.dumps(lits, ensure_ascii=False))
print("\n=== TARGET RUNS (SensusCarPlay exact GET /ctrl-int/1/connect) ===")
for r in results["target_runs"]:
    print(json.dumps({k: r[k] for k in ("state","status_line_proto","status_code","headers","route_handlers_hit","logs","non_route_calls","func_return_r0","err","heap_canary_bad")}, ensure_ascii=False))
print("\n=== POSITIVE CONTROLS (GET /info in same states) ===")
for r in results["positive_controls_same_states"]:
    print(json.dumps({k: r[k] for k in ("state","status_code","route_handlers_hit","non_route_calls","err")}, ensure_ascii=False))
print("\n=== TARGET POST VARIANT (S3b) ===")
r = results["target_post_S3b"]
print(json.dumps({k: r[k] for k in ("status_code","headers","route_handlers_hit","logs","err")}, ensure_ascii=False))
