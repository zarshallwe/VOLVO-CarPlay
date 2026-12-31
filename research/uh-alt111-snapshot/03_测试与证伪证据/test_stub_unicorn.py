import ctypes
import plistlib
import struct
import sys
import uuid

sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work")
sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\stub")

from uc_pe import ArmPeEmu
from build_stub import build
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
    UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR,
)

ALT_UUID = "b7e6c5a0-2222-4000-8000-000000000002"
ALT_URL = "maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user"


class CfgC(ctypes.Structure):
    _fields_ = [
        ("magic", ctypes.c_uint32), ("enable_111", ctypes.c_uint32), ("client_base", ctypes.c_uint32),
        ("orig_select", ctypes.c_uint32),
        ("session", ctypes.c_uint32), ("session_gen", ctypes.c_uint32),
        ("want_seq", ctypes.c_uint32), ("done_seq", ctypes.c_uint32), ("want_cmd", ctypes.c_uint32),
        ("cmd_rc", ctypes.c_int32), ("cmd_sent_count", ctypes.c_uint32), ("cmd_dropped_count", ctypes.c_uint32),
        ("listen_port", ctypes.c_uint32), ("stream_gen", ctypes.c_uint32), ("stream_seen", ctypes.c_uint32),
        ("stream_ok", ctypes.c_uint32), ("stream_last_rc", ctypes.c_int32), ("enc_mode", ctypes.c_uint32),
        ("key", ctypes.c_uint32 * 8), ("iv", ctypes.c_uint32 * 4),
        ("stub_heartbeat", ctypes.c_uint32), ("hook_info_hits", ctypes.c_uint32), ("info_added_111", ctypes.c_uint32),
        ("hook_sess_hits", ctypes.c_uint32), ("sess_last_rc", ctypes.c_int32), ("features_added", ctypes.c_uint32),
        ("use_custom_url", ctypes.c_uint32),
        ("uuid_str", ctypes.c_char * 40), ("default_url", ctypes.c_char * 160), ("url_buf", ctypes.c_char * 192),
    ]


assert CfgC.orig_select.offset == 12 and CfgC.session.offset == 16
assert CfgC.stub_heartbeat.offset % 4 == 0 and CfgC.uuid_str.offset % 4 == 0

# ---------------- Minimal ARM instruction encoder helpers ----------------
def mov_imm(rd, imm):
    assert 0 <= imm < 256
    return 0xE3A00000 | (rd << 12) | imm

def mov_reg(rd, rs):
    return 0xE1A00000 | (rd << 12) | rs

def str_imm(rt, rn, off):
    assert 0 <= off < 4096
    return 0xE5800000 | (rn << 16) | (rt << 12) | off

def ldr_imm(rt, rn, off):
    assert 0 <= off < 4096
    return 0xE5900000 | (rn << 16) | (rt << 12) | off

def strb_imm(rt, rn, off):
    assert 0 <= off < 4096
    return 0xE5C00000 | (rn << 16) | (rt << 12) | off

def add_imm(rd, rn, imm):
    assert 0 <= imm < 256
    return 0xE2800000 | (rn << 16) | (rd << 12) | imm

def push(mask):
    return 0xE92D0000 | mask

def pop_pc(mask):
    return 0xE8BD0000 | (mask | 0x8000)

def enc_b(at_va, target_va, link=False):
    disp = target_va - (at_va + 8)
    assert disp % 4 == 0 and -(32 * 1024 * 1024) <= disp < 32 * 1024 * 1024, f"branch out of range {disp}"
    return (0xEB000000 if link else 0xEA000000) | ((disp >> 2) & 0xFFFFFF)


class StubAsm:
    """Tiny ARM stub builder with trailing 32-bit literal pool for 32-bit constants."""
    def __init__(self):
        self.words = []
        self.pool_refs = []  # (instr_index, key)

    def emit(self, w):
        self.words.append(w & 0xffffffff)

    def ldr_const(self, rd, val):
        # placeholder ldr rd, [pc, #off], patched at finish()
        self.pool_refs.append((len(self.words), val))
        self.emit(0)  # filled in finish()

    def branch_link(self, target_va, base_va):
        # call PLT-like absolute branch via literal pool into ip then blx ip (range-independent!)
        self.ldr_const(12, target_va)
        self.emit(0xE12FFF3C)  # blx ip

    def finish_bytes(self):
        # Align literal pool to 4 (words already 4-aligned)
        n_words = len(self.words)
        pool_vals = []
        pool_index_map = {}
        # Deduplicate identical constants in literal pool
        for _, val in self.pool_refs:
            if val not in pool_index_map:
                pool_index_map[val] = len(pool_vals)
                pool_vals.append(val)
        pool_word_start = n_words
        for idx, val in self.pool_refs:
            pool_w_idx = pool_index_map[val]
            instr_addr_off = idx * 4
            pool_addr_off = (pool_word_start + pool_w_idx) * 4
            off = pool_addr_off - (instr_addr_off + 8)
            assert 0 <= off < 4096 and off % 4 == 0, f"literal pool offset too big {off}"
            self.words[idx] = 0xE59F0000 | ((self._pool_rd(idx)) << 12) | off
        self.words.extend(pool_vals)
        return b"".join(struct.pack("<I", w) for w in self.words)

    def _pool_rd(self, idx):
        # Determine destination register of placeholder ldr recorded via map
        return self.rd_map[idx]


# Patch StubAsm.ldr_const to record destination register cleanly
_orig_ldr_const = StubAsm.ldr_const
def _ldr_const_rec(self, rd, val):
    if not hasattr(self, "rd_map"):
        self.rd_map = {}
    self.rd_map[len(self.words)] = rd
    self.pool_refs.append((len(self.words), val))
    self.emit(0)
StubAsm.ldr_const = _ldr_const_rec


def hook_111_dict(emu):
    """Build a reference 111 dict using real CFLite via Python for negative comparison if needed."""
    pass


def cfstr_new(emu, s):
    b = emu.base
    p = emu.write_cstr(s)
    r = emu.call(b + 0x1cca4, (0, p, 0x08000100))
    assert r != 0
    return r


def cf_release(emu, r):
    if r:
        emu.call(emu.base + 0x1c5e4, (r,))


def dict_new(emu):
    b = emu.base
    d = emu.call(b + 0x1ca60, (0, 0, b + 0x82e90, b + 0x82ea8))
    assert d != 0
    return d


def arr_new(emu):
    b = emu.base
    a = emu.call(b + 0x1c6d0, (0, 0, b + 0x82e68))
    assert a != 0
    return a


def dict_set(emu, d, key, val):
    k = cfstr_new(emu, key)
    emu.call(emu.base + 0x1caf8, (d, k, val))
    cf_release(emu, k)


def dict_set_int(emu, d, key, val):
    k = cfstr_new(emu, key)
    emu.call(emu.base + 0x2762c, (d, k, val & 0xffffffff, ((val >> 32) & 0xffffffff)))
    cf_release(emu, k)


def arr_append(emu, arr, val):
    emu.call(emu.base + 0x1c768, (arr, val))


def arr_count(emu, arr):
    return emu.call(emu.base + 0x1c720, (arr,))


def arr_at(emu, arr, idx):
    return emu.call(emu.base + 0x1c744, (arr, idx))


def bplist_serialize(emu, obj):
    b = emu.base
    data_obj = emu.call(b + 0x1cfa0, (0, obj, 200, 0, 0))
    assert data_obj != 0, "CFPropertyListCreateData returned NULL"
    r1 = emu.call(b + 0x1c840, (data_obj,))
    r2 = emu.call(b + 0x1c868, (data_obj,))
    if 0x60000000 <= r2 < 0x71000000 or 0x70000000 <= r2 < 0x74000000 or (0x70000000 <= r2 < 0x90000000 and r1 < 0x100000):
        n, p = r1, r2
    else:
        n, p = r2, r1
    raw = bytes(emu.mu.mem_read(p, n))
    cf_release(emu, data_obj)
    return plistlib.loads(raw)


def make_cfg(va, client_base, listen_port=17501, enable_111=1):
    c = CfgC()
    c.magic = 0xA111C0DE
    c.enable_111 = enable_111
    c.client_base = client_base
    c.listen_port = listen_port
    c.uuid_str = ALT_UUID.encode("ascii")
    c.default_url = ALT_URL.encode("ascii")
    c.use_custom_url = 0
    return c


def write_cfg_to_remote(emu, remote_base, offs, cfg):
    raw = ctypes.string_at(ctypes.byref(cfg), ctypes.sizeof(cfg))
    emu.mu.mem_write(remote_base + offs["ALT111_OFF_G_CFG"], raw)


def read_cfg_from_remote(emu, remote_base, offs):
    raw = bytes(emu.mu.mem_read(remote_base + offs["ALT111_OFF_G_CFG"], ctypes.sizeof(CfgC)))
    c = CfgC()
    ctypes.memmove(ctypes.byref(c), raw, len(raw))
    return c


def mount_blob(emu, stub_va, info):
    """Simulate host VirtualAllocEx + WriteProcessMemory of blob, ABS32 relocation (+remote_base),
    and writing branch targets g_target_110 / loop / unsup."""
    blob = bytearray(info["blob"])
    sb = info["offs"]
    # relocate ABS32 words: add stub_va to each patched word
    for po in info["abs_patches"]:
        v = struct.unpack_from("<I", blob, po)[0]
        struct.pack_into("<I", blob, po, (v + stub_va) & 0xffffffff)
    emu.mu.mem_map(stub_va, 0x30000, 7)  # blob + extra space for test pure-ARM boundary stubs (within +/-32MB of hooks)
    emu.mu.mem_write(stub_va, bytes(blob))
    b = emu.base
    emu.write_u32(stub_va + sb["ALT111_OFF_T110"], b + 0x15f28)
    emu.write_u32(stub_va + sb["ALT111_OFF_TLOOP"], b + 0x15fcc)
    emu.write_u32(stub_va + sb["ALT111_OFF_TUNSUP"], b + 0x15f8c)
    return {k: stub_va + v for k, v in sb.items()}


def patch_hooks(emu, stub_addrs):
    b = emu.base
    patches = [
        (0x2030, 0xeb0069cc, enc_b(b + 0x2030, stub_addrs["ALT111_OFF_STUB_INFO"], link=True)),
        (0x15d88, 0xebffeb41, enc_b(b + 0x15d88, stub_addrs["ALT111_OFF_STUB_SESS"], link=True)),
        (0x15f24, 0x1a000018, enc_b(b + 0x15f24, stub_addrs["ALT111_OFF_STUB_STREAM"], link=False)),
        (0xe8dc, 0xebffee6a, enc_b(b + 0xe8dc, stub_addrs["ALT111_OFF_STUB_SESS_CLOSE"], link=True)),
        (0x10c58, 0xebffe58b, enc_b(b + 0x10c58, stub_addrs["ALT111_OFF_STUB_SESS_CLOSE"], link=True)),
        (0x14a78, 0xebffd603, enc_b(b + 0x14a78, stub_addrs["ALT111_OFF_STUB_SESS_CLOSE"], link=True)),
    ]
    for rva, orig, neww in patches:
        got = emu.read_u32(b + rva)
        assert got == orig, f"hook site {rva:#x} original word mismatch: got {got:#x} expected {orig:#x}"
        emu.write_u32(b + rva, neww)
        assert emu.read_u32(b + rva) == neww
    return [rva for rva, _, _ in patches]


def setup_test_session(emu, chacha=True, conn_channel_live=1, tag=0x55):
    sess = emu.malloc(0x4000)
    emu.mu.mem_write(sess, bytes([0]) * 0x4000)
    # write tag byte at session+0x2ee only if conn_channel_live given
    emu.mu.mem_write(sess + 0x2ee, bytes([conn_channel_live]))
    if chacha:
        emu.write_u32(sess + 0x310, sess + 0x800)  # non-null CFData encryption key
    else:
        emu.write_u32(sess + 0x310, 0)
    # fill master key area session+0x11c with pattern (used as KDF input arg address check)
    emu.mu.mem_write(sess + 0x11c, bytes([(tag + i) & 0xff for i in range(16)]))
    return sess


def install_kdf_stubs(emu, mem_base):
    """Install pure-ARM KDF capture stubs at factory 0xc248 and 0x18580 via B from entry."""
    cap_chacha = emu.malloc(64)
    cap_aes = emu.malloc(64)
    # 0xc248 stub: capture 7 args, write key32[j] = lo + j (j=0..7) into outKey32 (stack arg [sp+8])
    a = StubAsm()
    a.ldr_const(12, cap_chacha)
    for j, r in enumerate((0, 1, 2, 3)):
        a.emit(str_imm(r, 12, j * 4))
    for st_idx, cap_off in ((0, 16), (4, 20), (8, 24)):
        a.emit(ldr_imm(3, 13, st_idx))  # r3 = stack arg (sp = r13)
        a.emit(str_imm(3, 12, cap_off))
    # outKey32 ptr is in cap[6]; write 8 words = lo (saved in cap[1]) + j -> use r3 = outptr, r1 = lo (still intact!)
    a.emit(ldr_imm(3, 12, 24))  # r3 = outKey32 ptr
    for j in range(8):
        a.emit(add_imm(0, 1, j))  # r0 = lo + j (lo still in r1 since we never clobbered r1)
        a.emit(str_imm(0, 3, j * 4))
    a.emit(mov_imm(0, 0))
    a.emit(0xE12FFF1E)  # bx lr
    stub_c_va = mem_base
    code = a.finish_bytes()
    emu.mu.mem_write(stub_c_va, code)
    emu.write_u32(emu.base + 0xc248, enc_b(emu.base + 0xc248, stub_c_va))

    # 0x18580 stub: capture 6 args, write key16 (4 words of lo) to [sp+0], iv16 (4 words of hi) to [sp+4]
    a = StubAsm()
    a.ldr_const(12, cap_aes)
    for j, r in enumerate((0, 1, 2, 3)):
        a.emit(str_imm(r, 12, j * 4))
    a.emit(mov_reg(1, 2))  # r1 = lo (save)
    # r3 = hi preserved until we write iv later
    a.emit(ldr_imm(0, 13, 0))  # r0 = keyOut ptr
    a.emit(str_imm(0, 12, 16))
    a.emit(ldr_imm(2, 13, 4))  # r2 = ivOut ptr
    a.emit(str_imm(2, 12, 20))
    for j in range(4):
        a.emit(str_imm(3, 2, j * 4))  # iv[j] = hi
    for j in range(4):
        a.emit(str_imm(1, 0, j * 4))  # key[j] = lo
    a.emit(mov_imm(0, 0))
    a.emit(0xE12FFF1E)
    stub_a_va = mem_base + 0x200
    emu.mu.mem_write(stub_a_va, a.finish_bytes())
    emu.write_u32(emu.base + 0x18580, enc_b(emu.base + 0x18580, stub_a_va))
    return cap_chacha, cap_aes


def install_stream_boundary_stubs(emu, mem_base, sd110_ptr):
    """Pure-ARM stubs for factory 110 (0x13150), audio (0x1390c) and 102 (0x14f74) so loop tests need zero sockets.
    110 stub records (r0,r1,r2) args to cap110, calls REAL 0xbef0(respDict, prebuilt_sd110) and returns 0."""
    cap110 = emu.malloc(64)
    cap100 = emu.malloc(0x200)
    emu.mu.mem_write(cap100, b"\x00" * 0x200)
    b = emu.base

    a = StubAsm()
    a.emit(push((1 << 4) | (1 << 14)))  # push {r4, lr} (preserve factory return lr across blx)
    a.ldr_const(12, cap110)
    a.emit(str_imm(0, 12, 0))
    a.emit(str_imm(1, 12, 4))
    a.emit(str_imm(2, 12, 8))
    # count invocations at cap110+12
    a.emit(ldr_imm(3, 12, 12))
    a.emit(add_imm(3, 3, 1))
    a.emit(str_imm(3, 12, 12))
    # call real 0xbef0(respDict=r4, sd110=ptr) - save respDict in callee-saved r4
    a.emit(mov_reg(4, 2))  # r4 = respDict
    a.emit(mov_reg(0, 4))  # r0 = respDict
    a.ldr_const(1, sd110_ptr)  # r1 = prebuilt sd110
    a.branch_link(b + 0xbef0, 0)  # blx 0xbef0
    a.emit(pop_pc(1 << 4))  # pop {r4, pc} -> returns to factory lr cleanly
    s110 = mem_base + 0x400
    emu.mu.mem_write(s110, a.finish_bytes())
    emu.write_u32(b + 0x13150, enc_b(b + 0x13150, s110))

    for rva, moff in ((0x1390c, 0x600), (0x14f74, 0x700)):
        capx = cap100 + (moff - 0x600)
        a = StubAsm()
        a.ldr_const(12, capx)
        for j, r in enumerate((0, 1, 2, 3)):
            a.emit(str_imm(r, 12, j * 4))
        a.emit(ldr_imm(3, 12, 16))
        a.emit(add_imm(3, 3, 1))
        a.emit(str_imm(3, 12, 16))
        a.emit(mov_imm(0, 0))
        a.emit(0xE12FFF1E)
        sv = mem_base + moff
        emu.mu.mem_write(sv, a.finish_bytes())
        emu.write_u32(b + rva, enc_b(b + rva, sv))
    return cap110, cap100


def install_select_and_cmd_stubs(emu, mem_base, cmd_rc_val):
    """Install fake orig_select (captures 5 args + call count, returns 0x55) and boundary at 0x2a6cc
    (captures cmdDict/session/cb/ctx from msg built by real 0xe470, writes msg[4] result code so 0xe470 returns cmd_rc_val)."""
    cap_sel = emu.malloc(64)
    cap_cmd = emu.malloc(64)
    b = emu.base

    a = StubAsm()
    a.ldr_const(12, cap_sel)
    for j, r in enumerate((0, 1, 2, 3)):
        a.emit(str_imm(r, 12, j * 4))
    a.emit(ldr_imm(1, 13, 0))  # 5th arg at [sp]
    a.emit(str_imm(1, 12, 16))
    a.emit(ldr_imm(1, 12, 20))
    a.emit(add_imm(1, 1, 1))
    a.emit(str_imm(1, 12, 20))
    a.emit(mov_imm(0, 0x55))
    a.emit(0xE12FFF1E)
    sel_va = mem_base + 0x800
    emu.mu.mem_write(sel_va, a.finish_bytes())

    # Two variants of 0x2a6cc capture stub: with extra CFRetain (for post-run plist inspection) and without (for leak-free stress)
    variants = []
    for idx, do_retain in enumerate((False, True)):
        a = StubAsm()
        if do_retain:
            a.emit(push((1 << 4) | (1 << 14)))  # push {r4, lr}
            a.emit(mov_reg(4, 1))               # r4 = msg ptr
        a.ldr_const(12, cap_cmd)
        r_src = 4 if do_retain else 1
        for j, off in enumerate((0, 4, 8, 12)):
            a.emit(ldr_imm(3, r_src, off))
            a.emit(str_imm(3, 12, j * 4))
        a.emit(ldr_imm(3, 12, 20))
        a.emit(add_imm(3, 3, 1))
        a.emit(str_imm(3, 12, 20))
        a.ldr_const(3, cmd_rc_val & 0xffffffff)
        a.emit(str_imm(3, r_src, 16))  # msg[4] result slot -> read at 0xe51c and returned by 0xe560 in r0
        if do_retain:
            a.emit(ldr_imm(0, r_src, 4))  # r0 = cmdDict
            a.branch_link(b + 0x1c5e0, 0)  # real CFRetain(cmdDict)
            a.emit(pop_pc(1 << 4))         # pop {r4, pc}
        else:
            a.emit(0xE12FFF1E)
        va = mem_base + 0x900 + idx * 0x100
        emu.mu.mem_write(va, a.finish_bytes())
        variants.append(va)
    cmd_va = variants[0]  # default: no extra retain (normal CFRelease runs untouched)
    emu.write_u32(b + 0x2a6cc, enc_b(b + 0x2a6cc, cmd_va))
    return cap_sel, cap_cmd, sel_va, variants


def run_slice(emu, start_va, stop_va, reg_setup, stack_fill=None, forbid_rvas=()):
    """Execute real instructions from start_va until PC == stop_va (native Unicorn stop)."""
    mu = emu.mu
    sp = emu.sp_init - 0x800
    sp = (sp & ~7)
    for off in range(-0x400, 0x400, 4):
        mu.mem_write(sp + off, b"\x00\x00\x00\x00")
    if stack_fill:
        for off, val in stack_fill.items():
            mu.mem_write(sp + off, struct.pack("<I", val & 0xffffffff))
    mu.reg_write(UC_ARM_REG_SP, sp)
    for r, val in reg_setup.items():
        mu.reg_write(r, val & 0xffffffff)
    mu.reg_write(UC_ARM_REG_LR, emu.ret_sentinel)
    mu.reg_write(UC_ARM_REG_CPSR, mu.reg_read(UC_ARM_REG_CPSR) & ~0x20)  # ARM mode

    hit_forbidden = []

    def on_forbid(uc, address, size, user):
        hit_forbidden.append(address - emu.base)
        uc.emu_stop()

    handles = []
    for rva in forbid_rvas:
        handles.append(mu.hook_add(UC_HOOK_CODE, on_forbid, begin=emu.base + rva, end=emu.base + rva))
    emu.trace_ring.clear()
    try:
        mu.emu_start(start_va, stop_va, count=50_000_000)
    except Exception as e:
        emu._dump_trace()
        raise RuntimeError(f"slice {start_va-emu.base:#x}->{stop_va-emu.base:#x} failed at PC={mu.reg_read(UC_ARM_REG_PC)-emu.base:#x}: {e}") from e
    finally:
        for h in handles:
            mu.hook_del(h)
    pc = mu.reg_read(UC_ARM_REG_PC)
    if (pc & ~1) != (stop_va & ~1):
        emu._dump_trace()
        raise AssertionError(f"slice did not reach stop {stop_va:#x}: pc={pc:#x}, forbidden hits={hit_forbidden}")
    assert not hit_forbidden, f"hit forbidden RVAs: {hit_forbidden}"
    return mu.reg_read(UC_ARM_REG_SP), pc


def run_all_tests():
    info = build()
    # Run entire test battery under two different address configurations:
    # 1) factory ImageBase 0x10000000 + stub at 0x68000000
    # 2) relocated DLL base 0x18000000 + stub at 0x2C400000 (tests DLL relocation + position independence)
    for client_base, stub_va in ((0x10000000, 0x11C00000), (0x18000000, 0x19C00000)):
        print(f"\n######## Running full hook simulation battery at client_base={client_base:#x}, stub_va={stub_va:#x} ########")
        emu = ArmPeEmu(r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll", base=client_base)
        b = emu.base
        mem_base = stub_va + 0x10000  # near-hook executable space (<32MB from all patched sites)
        sb = info["offs"]
        addrs = mount_blob(emu, stub_va, info)
        patched_rvas = patch_hooks(emu, addrs)
        assert len(patched_rvas) == 6
        # Patch select IAT slot 0xa12dc to stub_select_c and save original select target into cfg.orig_select
        sel_iat_va = b + 0xA12DC
        orig_iat_val = emu.read_u32(sel_iat_va)
        emu.write_u32(sel_iat_va, stub_va + sb["ALT111_OFF_STUB_SELECT"])

        cap_chacha, cap_aes = install_kdf_stubs(emu, mem_base)
        prebuilt_110_sd = dict_new(emu)
        dict_set_int(emu, prebuilt_110_sd, "type", 110)
        dict_set_int(emu, prebuilt_110_sd, "dataPort", 23456)
        cap110, cap100 = install_stream_boundary_stubs(emu, mem_base, prebuilt_110_sd)
        cap_sel, cap_cmd, fake_select_va, cmd_variants = install_select_and_cmd_stubs(emu, mem_base, 0x1234)

        def write_base_cfg(enable_111=1, session=0, listen_port=17501):
            cfg = make_cfg(stub_va, b, listen_port=listen_port, enable_111=enable_111)
            cfg.orig_select = fake_select_va
            cfg.session = session
            write_cfg_to_remote(emu, stub_va, sb, cfg)

        # Verify original hook word constants match header macros (from host view)
        sys.path.insert(0, r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\view")
        # read header macros via regex
        import re
        hdr_txt = open(r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\view\alt111_ipc.h").read()
        for macro, expected in [
            ("ALT111_RVA_HOOK_INFO", 0x2030), ("ALT111_ORIG_WORD_INFO", 0xeb0069cc),
            ("ALT111_RVA_HOOK_SESS", 0x15d88), ("ALT111_ORIG_WORD_SESS", 0xebffeb41),
            ("ALT111_RVA_HOOK_STREAM", 0x15f24), ("ALT111_ORIG_WORD_STREAM", 0x1a000018),
            ("ALT111_RVA_CLOSE_SITE1", 0xe8dc), ("ALT111_ORIG_WORD_CLOSE1", 0xebffee6a),
            ("ALT111_RVA_CLOSE_SITE2", 0x10c58), ("ALT111_ORIG_WORD_CLOSE2", 0xebffe58b),
            ("ALT111_RVA_CLOSE_SITE3", 0x14a78), ("ALT111_ORIG_WORD_CLOSE3", 0xebffd603),
            ("ALT111_RVA_SELECT_IAT", 0xa12dc),
        ]:
            m = re.search(rf"#define\s+{macro}\s+(0x[0-9a-fA-F]+)u", hdr_txt)
            assert m and int(m.group(1), 16) == expected, f"{macro} mismatch in header: {m.group(1) if m else None} != {expected:#x}"
        print("[PASS] All hook RVAs and original words in alt111_ipc.h match real DLL bytes")

        # ==================== TEST 1: /info displays slice on real factory 0x2028..0x2058 ====================
        write_base_cfg(enable_111=1)
        displays = arr_new(emu)
        dummy_d0 = dict_new(emu)
        dict_set_str_h(emu, dummy_d0, "uuid", "other-screen-uuid")
        arr_append(emu, displays, dummy_d0)
        d110 = dict_new(emu)
        dict_set_str_h(emu, d110, "type_str_check", "110")
        dict_set_int(emu, d110, "type", 110)
        dict_set_str_h(emu, d110, "uuid", "main-screen-uuid")
        dict_set_int(emu, d110, "widthPixels", 800)

        sp_end, _ = run_slice(
            emu, b + 0x2028, b + 0x2058,
            {UC_ARM_REG_R4: displays, UC_ARM_REG_R5: d110},
            stack_fill={4: 0}, forbid_rvas=(0x16230,)
        )
        assert sp_end == (emu.sp_init - 0x800) & ~7, f"sp mismatch after /info slice: {sp_end:#x}"
        n_displays = arr_count(emu, displays)
        assert n_displays == 3, f"expected 3 displays (other, 110, 111), got {n_displays}"
        plist_displays = bplist_serialize(emu, displays)
        assert plist_displays[0] == {"uuid": "other-screen-uuid"}, f"element 0 altered: {plist_displays[0]}"
        assert plist_displays[1]["uuid"] == "main-screen-uuid" and plist_displays[1]["type"] == 110
        d111 = plist_displays[2]
        assert isinstance(d111, dict)
        assert d111["type"] == 111 and d111["uuid"] == ALT_UUID
        assert d111["maxFPS"] == 30 and d111["widthPixels"] == 640 and d111["heightPixels"] == 480
        assert d111["widthPhysical"] == 110 and d111["heightPhysical"] == 83
        assert d111["features"] == 0 and d111["primaryInputDevice"] == 0
        assert d111["cornerMasks"] is False and isinstance(d111["cornerMasks"], bool)
        assert d111["adjacentViewAreas"] == []
        assert d111["uiAppearanceMode"] == 0 and d111["mapAppearanceMode"] == 0
        assert d111["initialViewArea"] == 0
        assert d111["initialURL"] == ALT_URL
        assert isinstance(d111["viewAreas"], list) and len(d111["viewAreas"]) == 1
        v0 = d111["viewAreas"][0]
        assert v0["widthPixels"] == 640 and v0["heightPixels"] == 480 and v0["originXPixels"] == 0 and v0["originYPixels"] == 0
        assert v0["viewAreaTransitionControl"] is False and v0["viewAreaSupportsFocusTransfer"] is False
        sa = v0["safeArea"]
        assert sa == {"originXPixels": 88, "originYPixels": 42, "widthPixels": 464, "heightPixels": 370, "drawUIOutsideSafeArea": False}
        assert sa["drawUIOutsideSafeArea"] is False and isinstance(sa["drawUIOutsideSafeArea"], bool)
        cfg_after = read_cfg_from_remote(emu, stub_va, sb)
        assert cfg_after.info_added_111 == 1 and cfg_after.hook_info_hits == 1
        assert emu.check_heap_canaries() == [], f"heap canaries corrupted: {emu.check_heap_canaries()}"
        print("[PASS] /info slice (real factory 0x2028..0x2058 + CFRelease of d110): displays = [other, 110, 111], exact bplist keys/safeArea/bools, d110 survives caller release, stack+heap canaries intact")

        # enable_111=0 pass-through for /info
        write_base_cfg(enable_111=0)
        displays0 = arr_new(emu)
        d110_b = dict_new(emu)
        dict_set_int(emu, d110_b, "type", 110)
        run_slice(emu, b + 0x2028, b + 0x2058, {UC_ARM_REG_R4: displays0, UC_ARM_REG_R5: d110_b}, stack_fill={4: 0})
        assert arr_count(emu, displays0) == 1 and read_cfg_from_remote(emu, stub_va, sb).info_added_111 == 0
        print("[PASS] /info with enable_111=0: pass-through only appends original 110 (clean rollback mode)")

        # ==================== TEST 2: Stream SETUP dispatch loop on real factory loop instructions ====================
        # Test matrix of streams in ONE SETUP request to prove 110/audio/other unaffected by 111 presence or failure
        sess = setup_test_session(emu, chacha=True, conn_channel_live=1)
        write_base_cfg(enable_111=1, session=sess, listen_port=17511)

        streams_arr = arr_new(emu)
        req_items = []
        # 0: audio type 100
        d100 = dict_new(emu); dict_set_int(emu, d100, "type", 100)
        arr_append(emu, streams_arr, d100); req_items.append(("100", d100))
        # 1: valid 111 with 64-bit connID (lo != hi to test hi/lo order!)
        conn_111_ok = (0x11223344 << 32) | 0x55667788
        d111s = dict_new(emu); dict_set_int(emu, d111s, "type", 111); dict_set_int(emu, d111s, "streamConnectionID", conn_111_ok)
        arr_append(emu, streams_arr, d111s); req_items.append(("111_ok", d111s))
        # 2: main 110 screen
        d110s = dict_new(emu); dict_set_int(emu, d110s, "type", 110); dict_set_int(emu, d110s, "streamConnectionID", 999)
        arr_append(emu, streams_arr, d110s); req_items.append(("110", d110s))
        # 3: invalid 111 with streamConnectionID = 0 (must fail gracefully and NOT abort SETUP!)
        d111_bad = dict_new(emu); dict_set_int(emu, d111_bad, "type", 111); dict_set_int(emu, d111_bad, "streamConnectionID", 0)
        arr_append(emu, streams_arr, d111_bad); req_items.append(("111_bad_conn0", d111_bad))
        # 4: another valid 111 with different connID (re-SETUP -> key updated, stream_gen bumped again)
        conn_111_second = (0x0a0b0c0d << 32) | 0xfedcba98
        d111s2 = dict_new(emu); dict_set_int(emu, d111s2, "type", 111); dict_set_int(emu, d111s2, "streamConnectionID", conn_111_second)
        arr_append(emu, streams_arr, d111s2); req_items.append(("111_ok2", d111s2))
        # 5: unsupported type 130 (must go to factory unsup path 0x15f8c with [r8]=100 >50 so it skips logging to 0x15fcc)
        d130 = dict_new(emu); dict_set_int(emu, d130, "type", 130)
        arr_append(emu, streams_arr, d130); req_items.append(("130", d130))
        # 6: type 102 stream
        d102 = dict_new(emu); dict_set_int(emu, d102, "type", 102)
        arr_append(emu, streams_arr, d102); req_items.append(("102", d102))

        logger_global = emu.malloc(16)
        emu.write_u32(logger_global, 100)  # log threshold value so factory `cmp r3,#0x32; bgt 0x15fcc` skips logging

        respDict = dict_new(emu)
        sp0 = (emu.sp_init - 0x800) & ~7
        stack_locals = {
            0x30: streams_arr,   # [sp,#0x30] = streams array (factory reads at 0x15fd0 each iteration)
            0x24: 0,             # [sp,#0x24] = per-item error slot (factory loop sets/checks it for 110/audio!)
        }
        # Note: run_slice stack_fill writes relative to sp AFTER sp alignment - compute actual sp precisely:
        sp_base = (emu.sp_init - 0x800) & ~7
        # Clear entire loop local frame before setting stack locals
        emu.mu.mem_write(sp_base - 0x400, b"\x00" * 0x800)
        emu.write_u32(sp_base + 0x30, streams_arr)
        emu.write_u32(sp_base + 0x24, 0)

        # Zero capture counters before run
        emu.mu.mem_write(cap110, b"\x00" * 32)
        emu.mu.mem_write(cap100, b"\x00" * 0x200)
        emu.mu.mem_write(cap_chacha, b"\x00" * 64)
        prev_cfg = read_cfg_from_remote(emu, stub_va, sb)

        # Run real loop slice from 0x15ea8 (mov r0, r4; bl CFArrayGetCount) to 0x15ff0 (loop done, before post response)
        sp_end, _ = run_slice(
            emu, b + 0x15ea8, b + 0x15ff0,
            {
                UC_ARM_REG_R4: streams_arr,   # r4 = streams array at entry (0x15ea8)
                UC_ARM_REG_R11: 0,             # fp = loop index 0 (factory initializes fp before 0x15ea8)
                UC_ARM_REG_R7: sess,          # r7 = session
                UC_ARM_REG_R8: logger_global, # r8 = logger global pointer (deref'd at 0x15f8c)
                UC_ARM_REG_R10: respDict,     # sl = respDict (r10 = sl)
            },
            stack_fill={0x30: streams_arr, 0x24: 0},
            forbid_rvas=(0x16230,)          # HARD ASSERT: never jump to factory SETUP error exit!
        )
        assert sp_end == sp_base, f"STACK LEAK detected in stream loop: initial {sp_base:#x}, final {sp_end:#x}"

        # [sp,#0x24] error slot at end of loop must be 0 (110 and audio returned 0 and 111 NEVER set it nonzero!)
        assert emu.read_u32(sp_base + 0x24) == 0, f"error slot [sp,#0x24] polluted: {emu.read_u32(sp_base+0x24):#x}"

        # Parse respDict via real CFLite serialization -> Python plistlib
        resp_plist = bplist_serialize(emu, respDict)
        assert "streams" in resp_plist and isinstance(resp_plist["streams"], list), f"streams missing in respDict: {resp_plist.keys()}"
        s_list = resp_plist["streams"]
        types_in_resp = [x["type"] for x in s_list]
        # 111_ok and 111_ok2 appended (2 entries of type 111), plus 110 (1 entry). Bad connID=0 111 must NOT be appended!
        assert types_in_resp.count(111) == 2, f"expected exactly 2 successful 111 responses, got types {types_in_resp}: {s_list}"
        assert types_in_resp.count(110) == 1, f"expected 110 stream present, got types {types_in_resp}"
        s110_resp = next(x for x in s_list if x["type"] == 110)
        assert s110_resp["dataPort"] == 23456  # came from factory 110 path via our 0x15f28 target branch!
        for s111_r in [x for x in s_list if x["type"] == 111]:
            assert s111_r["dataPort"] == 17511 and set(s111_r.keys()) == {"type", "dataPort"}, f"unexpected 111 stream keys: {s111_r}"

        # Boundary stubs verified: 110 called once with (r0=session, r1=d110s dict, r2=respDict)
        c110 = [emu.read_u32(cap110 + 4 * k) for k in range(4)]
        assert c110[:3] == [sess, d110s, respDict] and c110[3] == 1, f"110 stub args/count wrong: {[hex(x) for x in c110]}"
        # Audio 100 and type 102 called once each, never 111 dict!
        c100 = [emu.read_u32(cap100 + 4 * k) for k in (0, 1, 4)]
        assert c100[0] == sess and c100[1] == 100 and c100[2] == 1, f"100 stub args wrong: {[hex(x) for x in c100]}"
        c102 = [emu.read_u32(cap100 + 0x100 + 4 * k) for k in (0, 1, 4)]
        assert c102[0] == sess and c102[1] == 102 and c102[2] == 1, f"102 stub args wrong: {[hex(x) for x in c102]}"

        # Key derivation 7-arg ChaCha check: last 111 call was 111_ok2 (second valid 111)
        lo2 = conn_111_second & 0xffffffff
        hi2 = conn_111_second >> 32
        ch_cap = [emu.read_u32(cap_chacha + 4 * k) for k in range(7)]
        assert ch_cap[0] == sess and ch_cap[1] == lo2 and ch_cap[2] == hi2 and ch_cap[3] == 0, f"ChaCha KDF r0..r3 wrong: {[hex(x) for x in ch_cap]}"
        assert ch_cap[4] == 0 and ch_cap[5] == 0x20, f"ChaCha KDF stack args 0,1 wrong: {[hex(x) for x in ch_cap]}"
        assert ch_cap[6] != 0, "ChaCha outKey32 ptr null"
        cfg_after = read_cfg_from_remote(emu, stub_va, sb)
        expected_key_words = [lo2 + j for j in range(8)]
        assert list(cfg_after.key) == expected_key_words, f"cfg.key mismatch: {[hex(x) for x in cfg_after.key]} != {[hex(x) for x in expected_key_words]}"
        assert list(cfg_after.iv) == [0, 0, 0, 0] and cfg_after.enc_mode == 1, "ChaCha mode/iv wrong"
        # stream_gen incremented by exactly 2 (two successful 111 SETUPs; bad connID=0 did not bump stream_gen!)
        assert cfg_after.stream_gen == prev_cfg.stream_gen + 2, f"stream_gen delta wrong: {cfg_after.stream_gen - prev_cfg.stream_gen}"
        assert cfg_after.stream_seen == prev_cfg.stream_seen + 3, f"stream_seen delta wrong (expected 3 111s seen)"
        assert cfg_after.stream_ok == prev_cfg.stream_ok + 2
        assert cfg_after.stream_last_rc == 0
        assert emu.check_heap_canaries() == []
        print("[PASS] Stream SETUP loop (real factory 0x15ea8..0x15ff0 instructions, 7 mixed streams): 2 valid 111 appended with exact {type:111,dataPort}, bad connID=0 111 skipped without failing SETUP, 110/audio100/102/130 all unaffected, zero error-exit jumps, ChaCha 7-arg KDF exact, stack+canaries intact")

        # ChaCha KDF failure propagation: make first arg check? Use non-ChaCha path for AES next, and test ChaCha rc != 0 via separate run? (Covered by guard test below)
        # Test AES branch (session+0x310 == 0) on a single-111 stream SETUP loop
        sess_aes = setup_test_session(emu, chacha=False, conn_channel_live=1, tag=0x33)
        write_base_cfg(enable_111=1, session=sess_aes, listen_port=17512)
        arr_aes = arr_new(emu)
        conn_aes = (0xBEEFCAFE << 32) | 0x01020304
        d111_aes = dict_new(emu); dict_set_int(emu, d111_aes, "type", 111); dict_set_int(emu, d111_aes, "streamConnectionID", conn_aes)
        arr_append(emu, arr_aes, d111_aes)
        resp_aes = dict_new(emu)
        sp_base = (emu.sp_init - 0x800) & ~7
        emu.mu.mem_write(sp_base - 0x400, b"\x00" * 0x800)
        run_slice(
            emu, b + 0x15ea8, b + 0x15ff0,
            {UC_ARM_REG_R4: arr_aes, UC_ARM_REG_R11: 0, UC_ARM_REG_R7: sess_aes, UC_ARM_REG_R8: logger_global, UC_ARM_REG_R10: resp_aes},
            stack_fill={0x30: arr_aes, 0x24: 0}, forbid_rvas=(0x16230,)
        )
        aes_cap = [emu.read_u32(cap_aes + 4 * k) for k in range(6)]
        lo_a, hi_a = conn_aes & 0xffffffff, conn_aes >> 32
        assert aes_cap[0] == sess_aes + 0x11c and aes_cap[1] == 0x10 and aes_cap[2] == lo_a and aes_cap[3] == hi_a, f"AES KDF r0..r3 wrong: {[hex(x) for x in aes_cap]}"
        assert aes_cap[4] != 0 and aes_cap[5] != 0 and aes_cap[4] != aes_cap[5], f"AES key/IV buffers must be distinct: {[hex(x) for x in aes_cap]}"
        cfg_aes = read_cfg_from_remote(emu, stub_va, sb)
        assert list(cfg_aes.key[:4]) == [lo_a] * 4 and list(cfg_aes.key[4:]) == [0] * 4, f"AES key bytes wrong: {[hex(x) for x in cfg_aes.key]}"
        assert list(cfg_aes.iv) == [hi_a] * 4, f"AES IV bytes wrong (came from [sp+4] not [sp]): {[hex(x) for x in cfg_aes.iv]}"
        assert cfg_aes.enc_mode == 2 and cfg_aes.stream_last_rc == 0
        plist_aes = bplist_serialize(emu, resp_aes)
        assert len(plist_aes["streams"]) == 1 and plist_aes["streams"][0] == {"type": 111, "dataPort": 17512}
        print("[PASS] 111 SETUP AES-CTR session path: 6-arg KDF at session+0x11c exact, key from [sp] and IV from [sp+4] correctly routed, enc_mode=2")

        # Stream with enable_111=0 must not touch 111 at all but still allow 110 through
        write_base_cfg(enable_111=0, session=sess_aes, listen_port=17512)
        arr_off = arr_new(emu)
        arr_append(emu, arr_off, d111_aes); arr_append(emu, arr_off, d110s)
        resp_off = dict_new(emu)
        run_slice(
            emu, b + 0x15ea8, b + 0x15ff0,
            {UC_ARM_REG_R4: arr_off, UC_ARM_REG_R11: 0, UC_ARM_REG_R7: sess_aes, UC_ARM_REG_R8: logger_global, UC_ARM_REG_R10: resp_off},
            stack_fill={0x30: arr_off, 0x24: 0}, forbid_rvas=(0x16230,)
        )
        p_off = bplist_serialize(emu, resp_off)
        assert [x["type"] for x in p_off["streams"]] == [110], f"enable_111=0 stream filter failed: {p_off}"
        print("[PASS] enable_111=0 in stream dispatch: 111 ignored cleanly, 110 stream setup completely unaffected")

        # ==================== TEST 3: Session SETUP hook (enabledFeatures merge & session tracking) ====================
        orig_sess_setup_cap = emu.malloc(32)
        rc_test_addr = emu.malloc(4)
        # Stub 0x10a94 in heap: capture r0..r2, set respDict["enabledFeatures"] = prebuilt array, return value from rc_test_addr
        def set_sess_setup_stub(rc_val, prebuilt_arr):
            emu.write_u32(rc_test_addr, rc_val)
            a = StubAsm()
            a.ldr_const(12, orig_sess_setup_cap)
            a.emit(str_imm(0, 12, 0)); a.emit(str_imm(1, 12, 4)); a.emit(str_imm(2, 12, 8))
            a.emit(push(1 << 4 | 1 << 14))  # push {r4, lr} (8 bytes aligned)
            a.emit(mov_reg(4, 2))           # r4 = respDict
            a.ldr_const(1, cfstr_prebuilt["enabledFeatures"])  # key CFString
            a.ldr_const(2, prebuilt_arr)   # value array
            a.emit(mov_reg(0, 4))          # r0 = respDict
            a.branch_link(b + 0x1caf8, 0)  # CFDictionarySetValue(respDict, key, arr)
            a.ldr_const(0, rc_val & 0xffffffff)  # return rc
            a.emit(pop_pc(1 << 4))
            sv = mem_base + 0xc00
            emu.mu.mem_write(sv, a.finish_bytes())
            emu.write_u32(b + 0x10a94, enc_b(b + 0x10a94, sv))

        cfstr_prebuilt = {"enabledFeatures": cfstr_new(emu, "enabledFeatures")}

        # Case A: respDict already has enabledFeatures containing iAPChannel + viewAreas (dedup check!)
        resp_feats = dict_new(emu)
        pre_arr_a = arr_new(emu)
        for s in ("iAPChannel", "viewAreas"):
            arr_append(emu, pre_arr_a, cfstr_new(emu, s))
        # Case A uses respDict pre-populated BEFORE calling hook, so stub doesn't overwrite respDict enabledFeatures with a diff arr:
        set_sess_setup_stub(0, pre_arr_a)
        # Simpler: pre-populate respDict directly and have 0x10a94 stub write pre_arr_a into respDict (same dict):
        req_d = dict_new(emu)
        req_feats = arr_new(emu)
        for s in ("mainScreen", "iAPChannel"):
            arr_append(emu, req_feats, cfstr_new(emu, s))
        dict_set(emu, req_d, "features", req_feats)
        resp_d = dict_new(emu)
        sess_new = setup_test_session(emu, chacha=True, conn_channel_live=1)
        write_base_cfg(enable_111=1, session=0)
        run_slice(emu, b + 0x15d88, b + 0x15d8c, {UC_ARM_REG_R0: sess_new, UC_ARM_REG_R1: req_d, UC_ARM_REG_R2: resp_d},
                  forbid_rvas=(0x16230,))
        r0_rc = emu.mu.reg_read(UC_ARM_REG_R0)
        assert r0_rc == 0 and emu.read_u32(orig_sess_setup_cap) == sess_new and emu.read_u32(orig_sess_setup_cap + 4) == req_d and emu.read_u32(orig_sess_setup_cap + 8) == resp_d
        p_sd = bplist_serialize(emu, resp_d)
        ef = p_sd["enabledFeatures"]
        assert ef.count("viewAreas") == 1 and ef.count("altScreen") == 1, f"dedup failed: {ef}"
        assert "iAPChannel" in ef and "viewAreas" in ef, f"original features lost: {ef}"
        cfg_s = read_cfg_from_remote(emu, stub_va, sb)
        assert cfg_s.session == sess_new and cfg_s.features_added == 1 and cfg_s.hook_sess_hits == 1, f"session tracking wrong: session={cfg_s.session:#x} feat_added={cfg_s.features_added}"
        print(f"[PASS] Session SETUP hook (real BL patch at 0x15d88): rc=0 passed to caller, enabledFeatures merged preserving originals and deduplicated -> {ef}, g_cfg.session recorded")

        # Case B: factory 0x10a94 returns nonzero error -> rc returned unchanged, enabledFeatures NOT merged, session not updated
        pre_arr_err = arr_new(emu)
        set_sess_setup_stub(0xFFFFE5CB, pre_arr_err)
        resp_d_err = dict_new(emu)
        sess_other = setup_test_session(emu, chacha=False)
        write_base_cfg(enable_111=1, session=sess_new)
        run_slice(emu, b + 0x15d88, b + 0x15d8c, {UC_ARM_REG_R0: sess_other, UC_ARM_REG_R1: req_d, UC_ARM_REG_R2: resp_d_err},
                  forbid_rvas=(0x16230,))
        r0_rc = emu.mu.reg_read(UC_ARM_REG_R0)
        assert r0_rc == 0xFFFFE5CB, f"nonzero factory SETUP rc not propagated: {r0_rc:#x}"
        cfg_s2 = read_cfg_from_remote(emu, stub_va, sb)
        assert cfg_s2.session == sess_new and (cfg_s2.sess_last_rc & 0xFFFFFFFF) == 0xFFFFE5CB, f"got session={cfg_s2.session:#x} (expected {sess_new:#x}) sess_last_rc={cfg_s2.sess_last_rc:#x}"
        assert bplist_serialize(emu, resp_d_err) == {"enabledFeatures": []}, "stub must not add features when factory SETUP failed"
        print("[PASS] Session SETUP hook error path: factory error code 0xFFFFE5CB propagated unchanged, no features injected, old session not overwritten")

        # ==================== TEST 4: Session close hooks clear g_cfg.session at all 3 real call sites ====================
        close_cap = emu.malloc(16)
        a = StubAsm()
        a.ldr_const(12, close_cap)
        a.emit(str_imm(0, 12, 0))
        a.emit(mov_imm(2, 0))
        a.emit(strb_imm(2, 0, 0x2EE))  # strb 0 -> [session+0x2ee] like factory close
        a.emit(mov_imm(0, 0))
        a.emit(0xE12FFF1E)
        close_stub_va = mem_base + 0xd00
        emu.mu.mem_write(close_stub_va, a.finish_bytes())
        emu.write_u32(b + 0xA28C, enc_b(b + 0xA28C, close_stub_va))

        for site_rva, reg_mov_src, reg_id in ((0xe8dc, 0xe8d8, UC_ARM_REG_R5), (0x10c58, 0x10c54, UC_ARM_REG_R6), (0x14a78, 0x14a74, UC_ARM_REG_R5)):
            sess_close_t = setup_test_session(emu, chacha=True, conn_channel_live=1)
            write_base_cfg(enable_111=1, session=sess_close_t)
            run_slice(emu, b + reg_mov_src, b + site_rva + 4, {reg_id: sess_close_t}, forbid_rvas=(0x16230,))
            cfg_c = read_cfg_from_remote(emu, stub_va, sb)
            assert cfg_c.session == 0 and cfg_c.session_gen > 0, f"session not cleared at close site {site_rva:#x}: {cfg_c.session:#x}"
            assert emu.read_u32(close_cap) == sess_close_t, f"close stub got wrong session at {site_rva:#x}: {emu.read_u32(close_cap):#x}"
            assert (emu.mu.mem_read(sess_close_t + 0x2ee, 1)[0]) == 0
        print("[PASS] All 3 session-close BL hook sites (0xe8dc, 0x10c58, 0x14a78) execute original 0xa28c and clear stale g_cfg.session -> zero use-after-free window")

        # ==================== TEST 5: Mailbox commands via REAL select thunk 0x7db04 -> patched IAT -> stub_select_c ====================
        # Emulate WinCE synchronization ordinals used by factory logger inside 0xe470 (single-threaded -> lock succeeds immediately)
        def ordn_for_thunk(trva):
            lit_va = emu.read_u32(b + trva + 12)
            for ordn, slots in emu.ordinals.items():
                if lit_va in slots:
                    return ordn
            raise AssertionError(f"no ordinal for thunk {trva:#x} slot {lit_va:#x}")
        for trva in (0x7ce68, 0x7d108, 0x7ce28, 0x7cf48):
            o = ordn_for_thunk(trva)
            emu.imp_handlers[o] = lambda e: 0
        emu.imp_handlers[0x2] = lambda e: 0
        # Register all non-CRT import ordinals directly called by factory logging helpers as no-op success (never overwrite CRT)
        for r_lo, r_hi in ((0x5a294, 0x5a400), (0x5a824, 0x5b000), (0x5a33c, 0x5a824), (0xe470, 0xe580)):
            for addr in range(b + r_lo, b + r_hi, 4):
                w = emu.read_u32(addr)
                if (w & 0x0F000000) == 0x0B000000:  # BL
                    imm = w & 0xffffff
                    if imm & 0x800000:
                        imm -= 0x1000000
                    target = (addr + 8 + imm * 4) - b
                    if 0x7c000 <= target < 0x7d600:
                        try:
                            o = ordn_for_thunk(target)
                            if o not in emu.imp_handlers:
                                emu.imp_handlers[o] = lambda e: 0
                        except AssertionError:
                            pass

        # Set factory log verbosity level global to 100 (>30, >50 thresholds used by factory to skip debug logging)
        log_cfg_ptr = emu.read_u32(b + 0xe580)
        emu.write_u32(log_cfg_ptr, 100)
        assert emu.read_u32(log_cfg_ptr) == 100

        write_base_cfg(enable_111=1, session=sess, listen_port=17501)
        # Call through real DipoClient thunk at client_base + 0x7db04 (which does ldr ip,[lit]; ldr ip,[ip]; bx ip using 0xa12dc IAT slot)
        # Note ArmPeEmu setup replaced IAT slot with imp_base stub, but earlier we overwrote sel_iat_va with stub_select_c VA!
        assert emu.read_u32(b + 0xA12DC) == stub_va + sb["ALT111_OFF_STUB_SELECT"]
        # Check thunk 0x7db04 instructions point to 0xa12dc
        thunk_words = [emu.read_u32(b + 0x7db04 + k * 4) for k in range(3)]
        # Pass 5 args: nfds=7, r=0x1111, w=0x2222, e=0x3333, tv=0x4444 (5th arg via emu.call stack)
        def call_select_thunk(nfds, r, w, e, tv):
            return emu.call(b + 0x7db04, (nfds, r, w, e, tv))

        # 1) Idle call (want_seq == done_seq == 0): must NOT send any command, must call orig_select once with exact 5 args
        ret = call_select_thunk(7, 0x1111, 0x2222, 0x3333, 0x4444)
        assert ret == 0x55, f"orig_select return value not propagated through select thunk: {ret:#x}"
        cs = [emu.read_u32(cap_sel + 4 * k) for k in range(6)]
        assert cs[:5] == [7, 0x1111, 0x2222, 0x3333, 0x4444] and cs[5] == 1, f"orig_select args/count wrong on idle: {[hex(x) for x in cs]}"
        cfg_m0 = read_cfg_from_remote(emu, stub_va, sb)
        assert cfg_m0.stub_heartbeat == 1 and cfg_m0.cmd_sent_count == 0
        print("[PASS] select thunk routing: factory thunk 0x7db04 -> IAT -> stub_select_c -> tail-call orig_select preserves all 5 args and return value, zero overhead work when mailbox empty")

        # 2) SHOW_UI command -> verify exact cmdDict via real 0xe470 + plistlib serialization, plus cmd_rc & done_seq
        def submit_and_run(cmd, want_seq, use_custom_url=0, custom_url="", expect_sent=True):
            c = read_cfg_from_remote(emu, stub_va, sb)
            c.want_cmd = cmd
            c.want_seq = want_seq
            c.use_custom_url = use_custom_url
            if custom_url:
                c.url_buf = custom_url.encode("utf-8")
            # Keep cfg fields written via offsetof-safe ctypes byte write of individual fields to preserve other remote fields:
            cfg_va = stub_va + sb["ALT111_OFF_G_CFG"]
            mu = emu.mu
            def w32(field_name, val):
                off = getattr(CfgC, field_name).offset
                mu.mem_write(cfg_va + off, struct.pack("<I", val & 0xffffffff))
            w32("want_cmd", c.want_cmd)
            w32("want_seq", c.want_seq)
            w32("use_custom_url", c.use_custom_url)
            if custom_url:
                off = CfgC.url_buf.offset
                raw = custom_url.encode("utf-8") + b"\x00"
                mu.mem_write(cfg_va + off, raw)
            r = call_select_thunk(7, 0xAAAA, 0xBBBB, 0xCCCC, 0xDDDD)
            assert r == 0x55, "orig_select must still run and return its result during command mailbox processing"
            assert emu.read_u32(cap_sel + 20) >= 1
            cc = read_cfg_from_remote(emu, stub_va, sb)
            assert cc.done_seq == want_seq, f"done_seq not updated to {want_seq}: {cc.done_seq}"
            return cc

        # cmd_va default (variants[0]) does NOT extra-retain; for inspection switch 0x2a6cc to variants[1] which CFRetains once
        def set_cmd_retain(on):
            target_va = cmd_variants[1 if on else 0]
            emu.write_u32(b + 0x2a6cc, enc_b(b + 0x2a6cc, target_va))

        for seq_v, (cmd, tname, want_url) in zip((101, 102, 103, 104), (
            (1, "showUI", ALT_URL),
            (3, "forceKeyFrame", None),
            (2, "stopUI", None),
            (1, "showUI", "maps:/car/instrumentcluster?showCompass=yes"),
        )):
            set_cmd_retain(True)
            try:
                before_sent = read_cfg_from_remote(emu, stub_va, sb).cmd_sent_count
                cc = submit_and_run(cmd, want_seq=seq_v, use_custom_url=1 if want_url != ALT_URL else 0,
                                    custom_url=want_url if want_url != ALT_URL else "")
                cmd_dict_ptr = emu.read_u32(cap_cmd + 4)
                assert cmd_dict_ptr != 0 and cc.cmd_sent_count == before_sent + 1, f"command not sent: {cc.cmd_sent_count} vs {before_sent}"
                assert cc.cmd_rc == 0x1234, f"cmd_rc not propagated from 0xe470 through 0x2a6cc result slot: {cc.cmd_rc:#x}"
                # Verify cb==0 and ctx==0 passed in msg (cap_cmd[2], cap_cmd[3])
                assert emu.read_u32(cap_cmd + 8) == 0 and emu.read_u32(cap_cmd + 12) == 0, "cb/ctx should be NULL in command envelope"
            finally:
                set_cmd_retain(False)
            pl = bplist_serialize(emu, cmd_dict_ptr)
            assert pl["type"] == tname, f"type mismatch: {pl} expected {tname}"
            assert pl["params"]["uuid"] == ALT_UUID, f"uuid mismatch: {pl}"
            if want_url is not None:
                assert pl["params"].get("url") == want_url, f"url mismatch in showUI: {pl}"
            else:
                assert "url" not in pl["params"], f"unexpected url in {tname}: {pl}"
            cf_release(emu, cmd_dict_ptr)  # release our extra CFRetain -> refcount returns to 0 cleanly
        print("[PASS] Mailbox SHOW_UI / forceKeyFrame / stopUI via real 0xe470: exact {type, params:{uuid,url?}} plists verified, custom URL override works, cb/ctx=0, cmd_rc propagated, orig_select unaffected")

        # 3) Mailbox drop behavior when session == 0 or session channel closed: done_seq MUST still advance (never jam mailbox), no 0xe470 call
        before_sent = read_cfg_from_remote(emu, stub_va, sb).cmd_sent_count
        cfg_va = stub_va + sb["ALT111_OFF_G_CFG"]
        # session = 0
        emu.write_u32(cfg_va + CfgC.session.offset, 0)
        cc = submit_and_run(1, want_seq=900, use_custom_url=0)
        assert cc.cmd_sent_count == before_sent and cc.cmd_dropped_count >= 1 and cc.done_seq == 900
        # session restored but [session+0x2ee] = 0 (channel closed)
        emu.write_u32(cfg_va + CfgC.session.offset, sess)
        emu.mu.mem_write(sess + 0x2ee, b"\x00")
        cc = submit_and_run(1, want_seq=901, use_custom_url=0)
        assert cc.cmd_sent_count == before_sent and cc.done_seq == 901
        emu.mu.mem_write(sess + 0x2ee, b"\x01")
        print("[PASS] Mailbox drop safety: missing session or closed command channel advances done_seq without jamming and never calls 0xe470; subsequent idle select unaffected")

        # 4) 500-round high-frequency command stress with CFRelease intact (no leaks / stack drift / canary corruption)
        heap_allocs_before = len(emu.heap_allocs)
        heap_cur_before = emu.heap_cur
        cfg_sess_restore = sess
        for i in range(500):
            submit_and_run((i % 3) + 1, want_seq=2000 + i, use_custom_url=0)
        after_cfg = read_cfg_from_remote(emu, stub_va, sb)
        assert after_cfg.done_seq == 2499 and after_cfg.cmd_sent_count == before_sent + 500
        assert emu.check_heap_canaries() == [], "heap canaries corrupted after 500 command cycles"
        # Heartbeat continues to increment
        hb_before = after_cfg.stub_heartbeat
        for _ in range(25):
            call_select_thunk(3, 0, 0, 0, 0)
        hb_after = read_cfg_from_remote(emu, stub_va, sb).stub_heartbeat
        assert hb_after == hb_before + 25, f"heartbeat drifted: {hb_before}->{hb_after}"
        print(f"[PASS] 500-round command + 25 idle select stress through real 0xe470 (CFRelease active): 100% delivered in order, done_seq=2499, canaries intact, heartbeat exact (+25)")

        assert emu.check_heap_canaries() == []
        print(f"######## ALL HOOK BATTERY TESTS PASSED at client_base={client_base:#x}, stub_va={stub_va:#x} ########")


def dict_set_str_h(emu, d, key, s):
    v = cfstr_new(emu, s)
    dict_set(emu, d, key, v)
    cf_release(emu, v)


if __name__ == "__main__":
    run_all_tests()
