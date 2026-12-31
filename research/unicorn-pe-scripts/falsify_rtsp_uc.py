import sys, os, struct
sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work")
from uc_pe import ArmPeEmu
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *

DLL = r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll"

def run_dispatch(method, path, proto="HTTP/1.1", has_cseq=False, verified_session=True, pin_mode=False):
    emu = ArmPeEmu(DLL, base=0x10000000)
    from unicorn.arm_const import UC_ARM_REG_R0 as _R0
    def _tolower(e):
        c = e.mu.reg_read(_R0)
        return (c + 32) if 65 <= c <= 90 else c
    def _toupper(e):
        c = e.mu.reg_read(_R0)
        return (c - 32) if 97 <= c <= 122 else c
    def _strlen(e):
        p = e.mu.reg_read(_R0)
        return len(e.read_cstr(p))
    emu.imp_handlers[0xa63] = _strlen
    emu.imp_handlers[0x42c] = _strlen
    emu.imp_handlers[0x442] = _tolower
    emu.imp_handlers[0x441] = _toupper
    mu = emu.mu
    # conn object (arg0): [conn+0x1c0] = resp_msg
    conn = emu.malloc(0x3000, 16)
    resp_msg = conn + 0x1000  # give separate clean memory instead
    resp_msg = emu.malloc(0x3000, 16)
    req = emu.malloc(0x3000, 16)
    ctx = emu.malloc(0x1000, 16)  # arg2 -> r6
    dummy = emu.malloc(0x100, 16)
    for p in (conn, resp_msg, req, ctx, dummy):
        mu.mem_write(p, b"\0" * 0x1000)
    emu.write_u32(conn + 0x1c0, resp_msg)
    # logger globals
    emu.write_u32(0x100a13d8, 100)  # log level high -> skip normal logs, but PIN denied log checks <=0x32 so set global logger for denied test:
    # 0x100087d0 uses logger at 0x100a13d8: to observe PIN denied log, hook 0x5a824 globally and leave level at 0 during that test or capture branch target
    cfg_base = emu.malloc(0x200, 16)
    mu.mem_write(cfg_base, b"\0" * 0x200)
    emu.write_u32(0x100a2168, cfg_base)
    if pin_mode:
        emu.write_u32(0x100a13d8, 0)
        mu.mem_write(cfg_base + 0x9c, b"\x01")
        mu.mem_write(cfg_base + 0x9d, b"\x01")
    emu.write_u32(ctx, cfg_base)

    # req fields in r7+0x2000 struct
    p_method = emu.write_cstr(method)
    p_path = emu.write_cstr(path)
    p_proto = emu.write_cstr(proto)
    emu.write_u32(req + 0x201c, p_method)
    emu.write_u32(req + 0x2020, len(method.encode()))
    emu.write_u32(req + 0x2050, p_path)
    emu.write_u32(req + 0x2054, len(path.encode()))
    emu.write_u32(req + 0x2070, p_proto)
    emu.write_u32(req + 0x2074, len(proto.encode()))

    sess_sub = emu.malloc(0x4000, 16)
    sess_sub2 = emu.malloc(0x4000, 16)
    mu.mem_write(sess_sub, b"\0" * 0x4000)
    mu.mem_write(sess_sub2, b"\0" * 0x4000)
    emu.write_u32(ctx + 4, sess_sub)
    emu.write_u32(sess_sub + 0x1c0, sess_sub2)    # ctx byte [ctx+0x1d0] = 1 if verified session
    mu.mem_write(ctx + 0x1d0, b"\x01" if verified_session else b"\x00")

    p_cseq_val = emu.write_cstr("7")
    logs = []
    statuses = []
    headers = []
    handler_hits = []
    resp_sent = []

    HOOK_RET0 = {0x10051a3c, 0x100525c8, 0x10050194, 0x100510b0, 0x1007d440, 0x100516ac}
    HANDLER_MAP = {
        0x10006514: "H /command (0x6514)",
        0x10007730: "H /info (0x7730)",
        0x10004918: "H /auth-setup (0x4918)",
        0x10004db0: "H /pair-setup (0x4db0)",
        0x10006878: "H /pair-verify (0x6878)",
        0x10005d4c: "H /pair-setup precheck (0x5d4c)",
        0x1000696c: "H SET_PARAMETER (0x696c)",
        0x10004a64: "H FLUSH (0x4a64)",
        0x10005468: "H GET_PARAMETER (0x5468)",
        0x100066f4: "H /feedback (0x66f4)",
        0x10004b60: "H /log (0x4b60)",
    }

    def on_code(uc, address, size, ud):
        if address == 0x10051a3c:
            r1 = uc.reg_read(UC_ARM_REG_R1)
            r2 = uc.reg_read(UC_ARM_REG_R2)
            statuses.append((emu.read_cstr(r1).decode(errors="replace"), r2))
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif address == 0x100525c8:
            r1 = uc.reg_read(UC_ARM_REG_R1)
            r2 = uc.reg_read(UC_ARM_REG_R2)
            try:
                k = emu.read_cstr(r1).decode(errors="replace") if r1 else ""
                v = emu.read_cstr(r2).decode(errors="replace") if r2 else ""
                headers.append((k, v))
            except Exception:
                pass
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif address == 0x100510b0:
            # header lookup: write CSeq length to [sp_arg] and return 1 only if has_cseq and r1 or r2 names CSeq
            # In disasm at 0x8c0c (pair-setup) r2=name, [sp]=out; at 0x8878-0x88c8 let's check args dynamically
            r0 = uc.reg_read(UC_ARM_REG_R0)
            r1 = uc.reg_read(UC_ARM_REG_R1)
            r2 = uc.reg_read(UC_ARM_REG_R2)
            sp_v = uc.reg_read(UC_ARM_REG_SP)
            if has_cseq and any(emu.read_cstr(x) == b"CSeq" for x in (r1, r2) if x):
                sp5 = struct.unpack("<I", bytes(uc.mem_read(sp_v, 4)))[0]
                if sp5:
                    uc.mem_write(sp5, struct.pack("<I", 1))
                    # also write ptr field? keep only where caller reads
                uc.reg_write(UC_ARM_REG_R0, 1)
            else:
                uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif address == 0x10050194:
            resp_sent.append(1)
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif address in (0x1007d440, 0x100516ac):
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif address in HANDLER_MAP:
            handler_hits.append(HANDLER_MAP[address])
            uc.reg_write(UC_ARM_REG_R0, 0xC8)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif address == 0x1005a824:
            r3 = uc.reg_read(UC_ARM_REG_R3)
            s3 = emu.read_cstr(r3) if r3 > 0x10000000 else b""
            sp_v = uc.reg_read(UC_ARM_REG_SP)
            st_args = struct.unpack("<4I", bytes(uc.mem_read(sp_v, 16)))
            logs.append((s3.decode(errors="replace"), st_args))
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif address == 0x1005a33c:
            uc.reg_write(UC_ARM_REG_R0, 1)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif address == 0x100087f8:
            logs.append("PATH_REACHED_0x100087F8 (Unverified RTSP request in PIN mode denied branch)")
    mu.hook_add(UC_HOOK_CODE, on_code, begin=0x10000000, end=0x10100000)

    r0 = mu.reg_read(UC_ARM_REG_R0)
    emu.call(0x10008400, (conn, req, ctx))
    last_st = statuses[-1] if statuses else None
    return {"statuses": statuses, "last_status": last_st, "headers": headers, "handler_hits": handler_hits, "resp_sent": len(resp_sent), "logs": logs}

CASES = [
    ("SensusCarPlay exact GET /ctrl-int/1/connect HTTP/1.1 (no CSeq), normal session", dict(method="GET", path="/ctrl-int/1/connect", proto="HTTP/1.1", has_cseq=False, verified_session=True, pin_mode=False)),
    ("GET /ctrl-int/1/connect RTSP/1.0 with CSeq, normal session", dict(method="GET", path="/ctrl-int/1/connect", proto="RTSP/1.0", has_cseq=True, verified_session=True, pin_mode=False)),
    ("POST /ctrl-int/1/connect RTSP/1.0 with CSeq, normal session", dict(method="POST", path="/ctrl-int/1/connect", proto="RTSP/1.0", has_cseq=True, verified_session=True, pin_mode=False)),
    ("GET /ctrl-int/1/connect HTTP/1.1 in unverified PIN pairing mode", dict(method="GET", path="/ctrl-int/1/connect", proto="HTTP/1.1", has_cseq=False, verified_session=False, pin_mode=True)),
    ("[CONTROL] OPTIONS * RTSP/1.0", dict(method="OPTIONS", path="*", proto="RTSP/1.0", has_cseq=True, verified_session=True, pin_mode=False)),
    ("[CONTROL] GET /info RTSP/1.0", dict(method="GET", path="/info", proto="RTSP/1.0", has_cseq=True, verified_session=True, pin_mode=False)),
    ("[CONTROL] POST /command RTSP/1.0", dict(method="POST", path="/command", proto="RTSP/1.0", has_cseq=True, verified_session=True, pin_mode=False)),
]
for name, kw in CASES:
    res = run_dispatch(**kw)
    print(f"\nCASE: {name}")
    print(f"  last_status={res['last_status']} all_statuses={res['statuses']}")
    print(f"  handlers_invoked={res['handler_hits']} resp_send_calls={res['resp_sent']}")
    print(f"  headers={res['headers']}")
    if res["logs"]:
        print(f"  logs={res['logs']}")




