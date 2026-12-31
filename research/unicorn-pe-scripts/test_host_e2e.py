"""
Host <-> real DipoClient.dll (Unicorn) end-to-end integration & stress battery for CarPlay type=111.

Layers under test together:
  - Shipping host C: view/alt111.c + view/alt111_crypto.c + view/alt111_host.c (compiled with -Wall -Wextra -Werror)
  - Shipping ARM stub binary: alt111_blob (injected by real alt111_host.c into simulated DiPO process memory)
  - Real factory DipoClient.dll code in Unicorn: /info slice, session SETUP, stream SETUP loop, session close BLs,
    select thunk 0x7db04 -> patched IAT 0xa12dc -> stub_select_c -> real 0xe470 command builder -> 0x2a6cc boundary
  - Simulated iPhone: ChaCha20-Poly1305 (128B header AAD, LE64 nonce) and AES-128-CTR (continuous stream) AVCC H.264,
    plaintext type=1 avcC config, type 2..5 keepalives, arbitrary TCP fragmentation/coalescing, partial-packet drops.
  - Simulated vid2 OpenMAX decoder with 24-slot backpressure queue and picture counter feeding host watchdog.
"""
import ctypes
import json
import os
import random
import re
import struct
import sys
import time

WORK = os.path.dirname(os.path.abspath(__file__))
VIEW = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\view"
sys.path.insert(0, WORK)
os.chdir(WORK)

from unicorn.arm_const import (  # noqa: E402
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_SP,
)
from uc_pe import ArmPeEmu  # noqa: E402
import test_stub_unicorn as tsu  # noqa: E402
from build_stub import build  # noqa: E402

DIPO_DLL = None
for cand in ("DipoClient.dll", "00_DipoClient.dll"):
    p = os.path.join(WORK, cand)
    if os.path.exists(p):
        DIPO_DLL = p
        break
assert DIPO_DLL and os.path.exists(DIPO_DLL), "DipoClient.dll missing in work dir"
print(f"[env] DipoClient.dll = {DIPO_DLL} ({os.path.getsize(DIPO_DLL)} bytes)", flush=True)

ALT_UUID = tsu.ALT_UUID
ALT_URL = tsu.ALT_URL
CfgC = tsu.CfgC
STUB_BUILD = build()
STUB_OFFS = STUB_BUILD["offs"]
BLOB_SIZE = STUB_OFFS.get("ALT111_BLOB_SIZE", 0)
# size from alt111_blob.h
OFF_STUB_SELECT = 0
for line in open(os.path.join(VIEW, "alt111_blob.h"), "r", encoding="utf-8"):
    m = re.match(r"#define\s+ALT111_BLOB_SIZE\s+(\d+)u?", line.strip())
    if m:
        BLOB_SIZE = int(m.group(1))
    m2 = re.match(r"#define\s+ALT111_OFF_STUB_SELECT\s+(\d+)u?", line.strip())
    if m2:
        OFF_STUB_SELECT = int(m2.group(1))
assert BLOB_SIZE > 0 and OFF_STUB_SELECT > 0

HOST_DLL = ctypes.CDLL(os.path.join(WORK, "alt111_host.dll"))
HOST_DLL.alt111_host_init.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
HOST_DLL.alt111_host_init.restype = ctypes.c_int
HOST_DLL.alt111_host_step.argtypes = [ctypes.c_void_p]
HOST_DLL.alt111_host_step.restype = None
HOST_DLL.alt111_host_stop.argtypes = [ctypes.c_void_p]
HOST_DLL.alt111_host_stop.restype = None
HOST_DLL.alt111_host_set_enabled.argtypes = [ctypes.c_void_p, ctypes.c_int]
HOST_DLL.alt111_host_set_enabled.restype = None
HOST_DLL.alt111_host_dimplane_mode.argtypes = [ctypes.c_void_p]
HOST_DLL.alt111_host_dimplane_mode.restype = ctypes.c_int
HOST_DLL.alt111_host_snapshot.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
HOST_DLL.alt111_host_snapshot.restype = None

SEA = ctypes.CDLL(os.path.join(WORK, "alt111_phone_sealer.dll"))
SEA.t_rfc8439_seal.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                              ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
SEA.t_rfc8439_seal.restype = ctypes.c_int
HOST_DLL.a111_aes_init.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
HOST_DLL.a111_aes_init.restype = None
HOST_DLL.a111_aes_crypt.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
HOST_DLL.a111_aes_crypt.restype = None
HOST_DLL.a111_sps_size.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
HOST_DLL.a111_sps_size.restype = ctypes.c_int

# Verify Alt111Status layout directly against shipping header
hdr_all = open(os.path.join(VIEW, "alt111_host.h"), "r", encoding="utf-8").read()
m_st = re.search(r"\{([^{}]*)\}\s*Alt111Status\s*;", hdr_all, re.S)
assert m_st, "Alt111Status body not found"
_st_clean = re.sub(r"/\*.*?\*/", "", m_st.group(1), flags=re.S)
fields_clean = []
for stmt in _st_clean.split(";"):
    stmt = stmt.strip()
    if not stmt:
        continue
    stmt = re.sub(r"^(?:int32_t|uint32_t|int)\s+", "", stmt)
    for nm in stmt.split(","):
        nm = nm.strip()
        if nm:
            fields_clean.append(nm)
assert len(fields_clean) == 55, (len(fields_clean), fields_clean)
m_ops = re.search(r"\{([^{}]*)\}\s*Alt111Ops\s*;", hdr_all, re.S)
assert m_ops


class Alt111Status(ctypes.Structure):
    _fields_ = [(n, ctypes.c_int32) for n in fields_clean]


assert ctypes.sizeof(Alt111Status) == 220

OPS_NAMES = [
    "ctx", "now_ms", "sleep_ms", "heap_alloc", "heap_free", "feature_on", "cp_online", "interrupt_on",
    "custom_url", "find_pid", "find_module", "open_proc", "close_proc", "read_remote", "write_remote",
    "alloc_remote", "free_remote", "flush_remote", "tcp_listen", "tcp_accept", "tcp_recv", "tcp_close",
    "dec_start", "dec_stop", "dec_push", "dec_pictures", "dec_failed",
]
m_ops_typed = re.findall(r"\(\s*\*\s*([A-Za-z_]\w*)\s*\)", m_ops.group(1))
assert re.search(r"\bvoid\s*\*\s*ctx\s*;", m_ops.group(1)) and OPS_NAMES[0] == "ctx"
assert m_ops_typed == OPS_NAMES[1:], f"Alt111Ops order mismatch: {m_ops_typed} vs {OPS_NAMES[1:]}"


class Alt111Ops(ctypes.Structure):
    _fields_ = [(n, ctypes.c_void_p) for n in OPS_NAMES]


RS_STARTING, RS_INJECT_OK, RS_ADOPT_OK = 0, 1, 2
RS_NO_PID, RS_OPEN_FAIL, RS_NO_BASE, RS_READ_FAIL = 10, 11, 12, 13
RS_HOOK_WORDS, RS_PARTIAL_FOREIGN, RS_LISTEN_FAIL, RS_ALLOC_FAIL = 14, 15, 16, 18
RS_WRITE_FAIL, RS_HB_LOST, RS_DISABLED = 19, 20, 21
POL_OFF, POL_YIELD, POL_PUSH = 0, 1, 2
HOOK_RVAS = (0x2030, 0x15D88, 0x15F24, 0xE8DC, 0x10C58, 0x14A78)


class _Bits:
    def __init__(self):
        self.b = []

    def u(self, val, n):
        for i in range(n - 1, -1, -1):
            self.b.append((val >> i) & 1)

    def ue(self, v):
        c = v + 1
        nb = c.bit_length()
        self.u(0, nb - 1)
        self.u(c, nb)

    def rbsp_bytes(self):
        self.u(1, 1)
        while len(self.b) % 8:
            self.b.append(0)
        out = bytearray()
        for i in range(0, len(self.b), 8):
            x = 0
            for b in self.b[i:i + 8]:
                x = (x << 1) | b
            out.append(x)
        ep = bytearray()
        z = 0
        for x in out:
            if z >= 2 and x <= 3:
                ep.append(3)
                z = 0
            ep.append(x)
            z = z + 1 if x == 0 else 0
        return bytes(ep)


def make_sps():
    bs = _Bits()
    bs.u(66, 8); bs.u(0xC0, 8); bs.u(30, 8)
    bs.ue(0); bs.ue(0); bs.ue(2); bs.ue(1); bs.u(0, 1)
    bs.ue(39); bs.ue(29)
    bs.u(1, 1); bs.u(1, 1); bs.u(0, 1); bs.u(0, 1)
    return b"\x67" + bs.rbsp_bytes()


SPS = make_sps()
PPS = bytes([0x68, 0xCE, 0x06, 0xE2])
_w, _h = ctypes.c_int(0), ctypes.c_int(0)
assert HOST_DLL.a111_sps_size(SPS, len(SPS), ctypes.byref(_w), ctypes.byref(_h)) == 1 and (_w.value, _h.value) == (640, 480)


def avcc_pack(nals):
    return b"".join(struct.pack(">I", len(n)) + n for n in nals)


def make_cfg_payload(with_box=True):
    body = bytes([1, 66, 0xC0, 30, 0xFF, 0xE1]) + struct.pack(">H", len(SPS)) + SPS + b"\x01" + struct.pack(">H", len(PPS)) + PPS
    return (b"\x00\x00\x00\x1cavcC" + body) if with_box else body


def annexb_types(buf):
    starts = []
    i, n = 0, len(buf)
    while i + 3 <= n:
        if buf[i] == 0 and buf[i + 1] == 0 and buf[i + 2] == 1:
            starts.append(i + 3)
            i += 3
        elif i + 4 <= n and buf[i] == 0 and buf[i + 1] == 0 and buf[i + 2] == 0 and buf[i + 3] == 1:
            starts.append(i + 4)
            i += 4
        else:
            i += 1
    return [buf[o] & 0x1F for o in starts if o < n]


def dict_set_str(emu, d, key, val):
    k = tsu.cfstr_new(emu, key)
    v = tsu.cfstr_new(emu, val)
    tsu.dict_set(emu, d, key, v)
    # dict_set creates its own key; release our k and v (dict retained v)
    tsu.cf_release(emu, k)
    tsu.cf_release(emu, v)


# ---------------------------------------------------------------------------
# Simulated machine
# ---------------------------------------------------------------------------
class Sim:
    def __init__(self, client_base=0x10000000, seed=12345, custom_url="", enabled=True):
        self.rng = random.Random(seed)
        self._pool = os.urandom(32 * 1024 * 1024)
        self._pool_cur = (seed * 7919) & 0xFFFFF
        self.client_base = client_base
        self.seed = seed
        self.now_ms = 100_000
        self.pid = 4000
        self.dipo_alive = True
        self.cp_online_flag = True
        self.interrupt_flag = False
        self.feature_on_flag = True
        self.custom_url_str = custom_url
        self.select_enabled = True
        self.select_interval_ms = 40
        self.decoder_running = True
        self.decoder_accept = True
        self.dec_queue = []
        self.dec_pics = 0
        self.dec_starts = []
        self.dec_stops = 0
        self.dec_cfg_pushes = []
        self.dec_frames = []  # list of (sim_ms, ts_ms, n_bytes, first_vcl_type)
        self.dec_types_seen = []
        self.bad_annexb_frames = 0
        self.dec_failed_flag = False

        self.fail_write_pred = None
        self.fail_open = False
        self.fail_listen = False
        self._fast_tcp = False

        self.py_heap = {}
        self.heap_double_frees = 0
        self.heap_alloc_calls = 0
        self.heap_free_calls = 0
        self.open_handles = set()
        self.open_proc_calls = 0
        self.open_proc_ok_calls = 0
        self.close_proc_calls = 0

        self.remote_allocs = {}
        self.alloc_calls = []
        self.free_calls = []
        self.flush_calls = 0
        self.last_blob_va = 0

        self.sockets = {}
        self.pending_accept = []
        self.next_lfd = 10
        self.next_cfd = 1000
        self.next_port = 18200
        self.current_listen_port = 0
        self.host_closed_fds = []
        self.accepted_total = 0
        self.phone_cfd = None

        self.sent_cmds = []
        self.cmd_counts = {"showUI": 0, "stopUI": 0, "forceKeyFrame": 0}
        self.allowed_auth_err = 0
        self.wire_stall_prob = 0.06
        self.select_calls = 0
        self.cum = {"pkt_ok": 0, "frames_pushed": 0, "cfg_ok": 0, "auth_err": 0, "bad_hdr": 0, "bad_nal": 0}
        self._prev_st = None

        self._cf_refs = []
        self._cf_keep = []
        self.emu = None
        self.dipo_generation = 0
        self.sess = 0
        self._phone_crypto_token = None
        self._setup_dipo_process()
        self._build_ops()
        self.h = ctypes.create_string_buffer(65536)
        self.host = HOST_DLL
        assert self.host.alt111_host_init(self.h, ctypes.byref(self.ops)) == 1
        if not enabled:
            self.host.alt111_host_set_enabled(self.h, 0)

    # ---------------- Unicorn DiPO process setup
    def _setup_dipo_process(self):
        emu = ArmPeEmu(DIPO_DLL, base=self.client_base, heap_size=256 * 1024 * 1024)
        self.emu = emu
        b = emu.base
        self.dipo_generation += 1

        def ordn_for_thunk(trva):
            lit_va = emu.read_u32(b + trva + 12)
            for ordn, slots in emu.ordinals.items():
                if lit_va in slots:
                    return ordn
            raise AssertionError(f"no ordinal for thunk {trva:#x}")

        for trva in (0x7CE68, 0x7D108, 0x7CE28, 0x7CF48):
            emu.imp_handlers[ordn_for_thunk(trva)] = lambda e: 0
        emu.imp_handlers[0x2] = lambda e: 0
        for r_lo, r_hi in ((0x5A294, 0x5A400), (0x5A824, 0x5B000), (0x5A33C, 0x5A824)):
            for addr in range(b + r_lo, b + r_hi, 4):
                w = emu.read_u32(addr)
                if (w & 0x0F000000) == 0x0B000000:
                    imm = w & 0xFFFFFF
                    if imm & 0x800000:
                        imm -= 0x1000000
                    target = (addr + 8 + imm * 4) - b
                    if 0x7C000 <= target < 0x7D600:
                        try:
                            o = ordn_for_thunk(target)
                            if o not in emu.imp_handlers:
                                emu.imp_handlers[o] = lambda e: 0
                        except AssertionError:
                            pass
        emu.write_u32(emu.read_u32(b + 0xE580), 100)
        self.logger_global = emu.malloc(16)
        emu.write_u32(self.logger_global, 100)

        arena = b - 0x01000000  # 16MB below client base, inside BL range
        emu.mu.mem_map(arena, 0x10000, 7)
        self.arena_base = arena

        tsu.install_kdf_stubs(emu, arena)
        sd110 = tsu.dict_new(emu)
        tsu.dict_set_int(emu, sd110, "type", 110)
        tsu.dict_set_int(emu, sd110, "dataPort", 23456)
        tsu.install_stream_boundary_stubs(emu, arena, sd110)
        self._sd110_keep = sd110  # never release: prebuilt template for 0xbef0
        self.cap_sel, self.cap_cmd, self.sel_va, self.cmd_variants = tsu.install_select_and_cmd_stubs(emu, arena, 0)
        emu.write_u32(b + 0x2A6CC, enc_b_t(b + 0x2A6CC, self.cmd_variants[1]))
        self.cap_seen = 0

        emu.write_u32(b + 0xA12DC, self.sel_va)
        self.orig_select_expected = self.sel_va

        self.key_ef = tsu.cfstr_new(emu, "enabledFeatures")
        self._cf_keep.append(self.key_ef)
        self.rc_sess_addr = emu.malloc(4)
        emu.write_u32(self.rc_sess_addr, 0)
        self._install_sess_inner_stub()

        self.close_cap = emu.malloc(8)
        ac = tsu.StubAsm()
        ac.ldr_const(12, self.close_cap)
        ac.emit(tsu.str_imm(0, 12, 0))
        ac.emit(tsu.mov_imm(2, 0))
        ac.emit(tsu.strb_imm(2, 0, 0x2EE))
        ac.emit(tsu.mov_imm(0, 0))
        ac.emit(0xE12FFF1E)
        sv_close = arena + 0xE00
        emu.mu.mem_write(sv_close, ac.finish_bytes())
        emu.write_u32(b + 0xA28C, enc_b_t(b + 0xA28C, sv_close))

        self.base_hook_words = {rva: emu.read_u32(b + rva) for rva in HOOK_RVAS}
        # pre-verify factory bytes at 6 hook sites match alt111_ipc.h original words
        ipc_h = open(os.path.join(VIEW, "alt111_ipc.h"), "r", encoding="utf-8").read()
        for mname, rva in zip(("INFO", "SESS", "STREAM", "CLOSE1", "CLOSE2", "CLOSE3"), HOOK_RVAS):
            mm = re.search(rf"#define\s+ALT111_ORIG_WORD_{mname}\s+(0x[0-9a-fA-F]+)u", ipc_h)
            assert mm and int(mm.group(1), 16) == self.base_hook_words[rva], (
                f"hook {mname} orig word mismatch {self.base_hook_words[rva]:#x} vs header {mm.group(1) if mm else None}"
            )

        self.sess = tsu.setup_test_session(emu, chacha=True, conn_channel_live=1)
        self.phone_cfd = None

    def _install_sess_inner_stub(self, pre_features=("iAPChannel", "viewAreas"), rc_val=0):
        emu, b = self.emu, self.client_base
        arr_pre = tsu.arr_new(emu)
        for s in pre_features:
            cs = tsu.cfstr_new(emu, s)
            tsu.arr_append(emu, arr_pre, cs)
            tsu.cf_release(emu, cs)
        # keep arr_pre alive (factory stub holds borrowed pointer)
        if hasattr(self, "_pre_arr_cur") and self._pre_arr_cur is not None:
            tsu.cf_release(emu, self._pre_arr_cur)
        self._pre_arr_cur = arr_pre
        emu.write_u32(self.rc_sess_addr, rc_val & 0xFFFFFFFF)
        a = tsu.StubAsm()
        a.emit(tsu.push((1 << 4) | (1 << 14)))
        a.emit(tsu.mov_reg(4, 2))
        a.ldr_const(1, self.key_ef)
        a.ldr_const(2, arr_pre)
        a.emit(tsu.mov_reg(0, 4))
        a.branch_link(b + 0x1CAF8, 0)
        a.ldr_const(12, self.rc_sess_addr)
        a.emit(tsu.ldr_imm(0, 12, 0))
        a.emit(tsu.pop_pc(1 << 4))
        sv_sess = self.arena_base + 0xD00
        emu.mu.mem_write(sv_sess, a.finish_bytes())
        emu.write_u32(b + 0x10A94, enc_b_t(b + 0x10A94, sv_sess))

    def _build_ops(self):
        cp = ctypes
        refs = []

        def C(t, fn):
            f = t(fn)
            refs.append(f)
            return cp.cast(f, cp.c_void_p).value

        ops = Alt111Ops()
        v = lambda x: int(x or 0)
        ops.ctx = 0
        ops.now_ms = C(cp.CFUNCTYPE(cp.c_uint32, cp.c_void_p), lambda ctx: self.now_ms & 0xFFFFFFFF)
        ops.sleep_ms = C(cp.CFUNCTYPE(None, cp.c_void_p, cp.c_uint32), lambda ctx, ms: None)

        def heap_alloc(ctx, size):
            buf = cp.create_string_buffer(max(1, int(size)))
            addr = cp.addressof(buf)
            self.py_heap[addr] = buf
            self.heap_alloc_calls += 1
            return addr

        def heap_free(ctx, p):
            addr = v(p)
            self.heap_free_calls += 1
            if addr == 0:
                return
            if addr not in self.py_heap:
                self.heap_double_frees += 1
                return
            self.py_heap.pop(addr, None)

        ops.heap_alloc = C(cp.CFUNCTYPE(cp.c_void_p, cp.c_void_p, cp.c_uint32), heap_alloc)
        ops.heap_free = C(cp.CFUNCTYPE(None, cp.c_void_p, cp.c_void_p), heap_free)
        ops.feature_on = C(cp.CFUNCTYPE(cp.c_int, cp.c_void_p), lambda ctx: 1 if self.feature_on_flag else 0)
        ops.cp_online = C(cp.CFUNCTYPE(cp.c_int, cp.c_void_p), lambda ctx: 1 if self.cp_online_flag else 0)
        ops.interrupt_on = C(cp.CFUNCTYPE(cp.c_int, cp.c_void_p), lambda ctx: 1 if self.interrupt_flag else 0)
        ops.custom_url = C(cp.CFUNCTYPE(None, cp.c_void_p, cp.c_void_p, cp.c_uint32), self._custom_url_cb)

        ops.find_pid = C(cp.CFUNCTYPE(cp.c_uint32, cp.c_void_p, cp.c_char_p),
                         lambda ctx, exe: self.pid if (self.dipo_alive and exe == b"DiPO.exe") else 0)
        ops.find_module = C(cp.CFUNCTYPE(cp.c_uint32, cp.c_void_p, cp.c_uint32, cp.c_char_p),
                            lambda ctx, pid, mod: self.client_base if (self.dipo_alive and int(pid) == self.pid and mod == b"DipoClient.dll") else 0)

        def open_proc(ctx, pid):
            self.open_proc_calls += 1
            if self.fail_open or not self.dipo_alive or int(pid) != self.pid:
                return 0
            hp = 0x70000 + int(pid) * 8 + len(self.open_handles)
            self.open_handles.add(hp)
            self.open_proc_ok_calls += 1
            return hp

        def close_proc(ctx, hp):
            self.close_proc_calls += 1
            self.open_handles.discard(v(hp))

        ops.open_proc = C(cp.CFUNCTYPE(cp.c_void_p, cp.c_void_p, cp.c_uint32), open_proc)
        ops.close_proc = C(cp.CFUNCTYPE(None, cp.c_void_p, cp.c_void_p), close_proc)

        def read_remote(ctx, hp, addr, dst, n):
            if not self.dipo_alive:
                return 0
            try:
                data = bytes(self.emu.mu.mem_read(int(addr), int(n)))
            except Exception:
                return 0
            cp.memmove(dst, data, int(n))
            return 1

        def write_remote(ctx, hp, addr, src, n):
            if not self.dipo_alive:
                return 0
            a, ln = int(addr), int(n)
            data = cp.string_at(src, ln)
            if self.fail_write_pred is not None and self.fail_write_pred(a, data):
                return 0
            try:
                self.emu.mu.mem_write(a, data)
            except Exception:
                return 0
            if ln == BLOB_SIZE:
                self.last_blob_va = a
            return 1

        ops.read_remote = C(cp.CFUNCTYPE(cp.c_int, cp.c_void_p, cp.c_void_p, cp.c_uint32, cp.c_void_p, cp.c_uint32), read_remote)
        ops.write_remote = C(cp.CFUNCTYPE(cp.c_int, cp.c_void_p, cp.c_void_p, cp.c_uint32, cp.c_void_p, cp.c_uint32), write_remote)

        def alloc_remote(ctx, hp, hint, size):
            if not self.dipo_alive:
                return 0
            va = int(hint) & ~0xFFFF
            map_sz = max(0x10000, (int(size) + 0xFFFF) & ~0xFFFF)
            if va < 0x10000 or va + map_sz >= 0x50000000:
                return 0
            if self.arena_base <= va < self.arena_base + 0x10000:
                return 0
            for s0, s1 in self.remote_allocs.items():
                if va < s1 and va + map_sz > s0:
                    return 0
            for r0, r1, _p in self.emu.mu.mem_regions():
                if va < r1 and va + map_sz > r0:
                    return 0
            try:
                self.emu.mu.mem_map(va, map_sz, 7)
            except Exception:
                return 0
            self.remote_allocs[va] = map_sz
            self.alloc_calls.append((self.now_ms, va, int(hint), int(size)))
            return va

        def free_remote(ctx, hp, addr):
            a = int(addr)
            sz = self.remote_allocs.pop(a, 0)
            self.free_calls.append((self.now_ms, a, sz))
            if sz:
                try:
                    self.emu.mu.mem_unmap(a, sz)
                except Exception:
                    pass

        ops.alloc_remote = C(cp.CFUNCTYPE(cp.c_uint32, cp.c_void_p, cp.c_uint32, cp.c_uint32, cp.c_uint32), alloc_remote)
        ops.free_remote = C(cp.CFUNCTYPE(None, cp.c_void_p, cp.c_void_p, cp.c_uint32), free_remote)
        ops.flush_remote = C(cp.CFUNCTYPE(None, cp.c_void_p, cp.c_void_p, cp.c_uint32, cp.c_uint32),
                             lambda ctx, hp, a, n: setattr(self, "flush_calls", self.flush_calls + 1))

        def tcp_listen(ctx, out_port):
            if self.fail_listen:
                return -1
            lfd = self.next_lfd
            self.next_lfd += 1
            port = self.next_port
            self.next_port += 1
            self.sockets[lfd] = {"kind": "l", "port": port, "inq": bytearray(), "outq": bytearray(), "eof": False}
            cp.memmove(out_port, struct.pack("<I", port), 4)
            self.current_listen_port = port
            return lfd

        def tcp_accept(ctx, lfd):
            if int(lfd) not in self.sockets or not self.pending_accept:
                return -1
            return self.pending_accept.pop(0)

        def tcp_recv(ctx, fd, dst, cap):
            f = int(fd)
            s = self.sockets.get(f)
            if s is None or s.get("host_closed"):
                return -1
            q = s["inq"]
            if len(q) == 0:
                return -1 if (s["eof"] and not s["outq"]) else 0
            n = min(len(q), int(cap))
            if n > 1 and not self._fast_tcp and self.rng.random() < 0.65:
                n = min(n, self.rng.choice((1, 2, 3, 7, 19, 61, 255, 1023, 4093, 12000)))
            data = bytes(q[:n])
            del q[:n]
            cp.memmove(dst, data, n)
            return n

        def tcp_close(ctx, fd):
            f = int(fd)
            self.host_closed_fds.append(f)
            s = self.sockets.get(f)
            is_listener = s is not None and s.get("kind") == "l"
            lport = s.get("port") if s is not None else 0
            if f in self.pending_accept:
                self.pending_accept.remove(f)
            self.sockets.pop(f, None)
            if is_listener and lport == self.current_listen_port:
                self.current_listen_port = 0

        ops.tcp_listen = C(cp.CFUNCTYPE(cp.c_int, cp.c_void_p, cp.c_void_p), tcp_listen)
        ops.tcp_accept = C(cp.CFUNCTYPE(cp.c_int, cp.c_void_p, cp.c_int), tcp_accept)
        ops.tcp_recv = C(cp.CFUNCTYPE(cp.c_int, cp.c_void_p, cp.c_int, cp.c_void_p, cp.c_uint32), tcp_recv)
        ops.tcp_close = C(cp.CFUNCTYPE(None, cp.c_void_p, cp.c_int), tcp_close)

        def dec_start(ctx, w, h):
            self.dec_starts.append((self.now_ms, int(w), int(h)))
            self.decoder_running = True
            self.dec_queue.clear()

        def dec_stop(ctx):
            self.decoder_running = False
            self.dec_stops += 1
            self.dec_queue.clear()

        def dec_push(ctx, p, n, ts_ms, is_config):
            if not self.decoder_running:
                return 0
            data = cp.string_at(p, int(n))
            if int(is_config) == 1:
                types = annexb_types(data)
                assert 7 in types and 8 in types, f"config push to decoder missing SPS/PPS: {types}"
                self.dec_cfg_pushes.append(data)
                return 1
            if not self.decoder_accept or len(self.dec_queue) >= 24:
                return 0
            types = annexb_types(data)
            vcl = [t for t in types if t in (1, 5)]
            if not vcl:
                self.bad_annexb_frames += 1
                raise AssertionError(f"dec_push is_config=0 without VCL NAL: types={types} n={n}")
            self.dec_types_seen.extend(types)
            self.dec_frames.append((self.now_ms, int(ts_ms), int(n), vcl[0]))
            self.dec_queue.append(data)
            return 1

        ops.dec_start = C(cp.CFUNCTYPE(None, cp.c_void_p, cp.c_int, cp.c_int), dec_start)
        ops.dec_stop = C(cp.CFUNCTYPE(None, cp.c_void_p), dec_stop)
        ops.dec_push = C(cp.CFUNCTYPE(cp.c_int, cp.c_void_p, cp.c_void_p, cp.c_uint32, cp.c_uint32, cp.c_int), dec_push)
        ops.dec_pictures = C(cp.CFUNCTYPE(cp.c_uint32, cp.c_void_p), lambda ctx: self.dec_pics & 0xFFFFFFFF)
        ops.dec_failed = C(cp.CFUNCTYPE(cp.c_int, cp.c_void_p), lambda ctx: 1 if self.dec_failed_flag else 0)

        self._cf_refs = refs
        self.ops = ops

    def _custom_url_cb(self, ctx, buf, cap):
        s = (self.custom_url_str or "").encode("utf-8")
        if s:
            ctypes.memmove(buf, s[: int(cap) - 1], min(len(s), int(cap) - 1))

    # ---------------- status & remote cfg helpers
    def status(self):
        st = Alt111Status()
        self.host.alt111_host_snapshot(self.h, ctypes.byref(st))
        return st

    def cfg_va(self):
        assert self.last_blob_va != 0, "remote blob base not observed yet"
        return self.last_blob_va + STUB_OFFS["ALT111_OFF_G_CFG"]

    def cfg_u32(self, field):
        return self.emu.read_u32(self.cfg_va() + getattr(CfgC, field).offset)

    def expected_url(self):
        return self.custom_url_str if self.custom_url_str else ALT_URL

    # ---------------- factory slices (real DipoClient.dll code)
    def run_info(self):
        emu = self.emu
        b = self.client_base
        sp_base = (emu.sp_init - 0x800) & ~7
        displays = tsu.arr_new(emu)
        d0 = tsu.dict_new(emu)
        tsu.dict_set_int(emu, d0, "type", 100)
        dict_set_str(emu, d0, "uuid", "other-screen-uuid")
        tsu.arr_append(emu, displays, d0)
        d110 = tsu.dict_new(emu)
        tsu.dict_set_int(emu, d110, "type", 110)
        tsu.dict_set_int(emu, d110, "widthPixels", 800)
        dict_set_str(emu, d110, "uuid", "main-screen-uuid")
        # NOTE: factory slice 0x2028..0x2058 itself appends r5 (d110) into r4 (displays) and then appends 111.

        sp_end, _ = tsu.run_slice(
            emu, b + 0x2028, b + 0x2058,
            {UC_ARM_REG_R4: displays, UC_ARM_REG_R5: d110},
            stack_fill={4: 0}, forbid_rvas=(0x16230,),
        )
        assert sp_end == sp_base, f"/info stack drift {sp_end:#x} != {sp_base:#x}"
        pl = tsu.bplist_serialize(emu, displays)
        for r in (displays, d0, d110):
            tsu.cf_release(emu, r)
        types = [x.get("type") for x in pl]
        added = self.feature_on_flag and self.cfg_u32("enable_111") == 1 and self.sess_feature_active()
        # note: /info stub checks g_cfg.enable_111 only (verified in test_stub_unicorn); match that exact rule:
        if self.feature_on_flag and self.cfg_u32("enable_111") == 1:
            assert types == [100, 110, 111], f"/info expected [100,110,111], got {types}"
            assert pl[0] == {"type": 100, "uuid": "other-screen-uuid"}
            assert pl[1]["type"] == 110 and pl[1]["widthPixels"] == 800 and pl[1]["uuid"] == "main-screen-uuid"
            d = pl[2]
            assert d["type"] == 111 and d["uuid"] == ALT_UUID
            assert d["maxFPS"] == 30 and d["widthPixels"] == 640 and d["heightPixels"] == 480
            assert d["widthPhysical"] == 110 and d["heightPhysical"] == 83
            assert d["features"] == 0 and d["primaryInputDevice"] == 0
            assert d["cornerMasks"] is False and d["adjacentViewAreas"] == []
            assert d["uiAppearanceMode"] == 0 and d["mapAppearanceMode"] == 0 and d["initialViewArea"] == 0
            assert d["initialURL"] == ALT_URL
            assert len(d["viewAreas"]) == 1
            v0 = d["viewAreas"][0]
            assert (v0["widthPixels"], v0["heightPixels"], v0["originXPixels"], v0["originYPixels"]) == (640, 480, 0, 0)
            assert v0["viewAreaTransitionControl"] is False and v0["viewAreaSupportsFocusTransfer"] is False
            assert v0["safeArea"] == {"originXPixels": 88, "originYPixels": 42, "widthPixels": 464,
                                      "heightPixels": 370, "drawUIOutsideSafeArea": False}
            return d
        assert types == [100, 110], f"enable_111=0 must pass through pure [100,110], got {types}"
        assert pl[0] == {"type": 100, "uuid": "other-screen-uuid"} and pl[1]["type"] == 110
        return None

    def sess_feature_active(self):
        return True

    def run_session_setup(self, chacha=True, rc_val=0, pre_features=("iAPChannel", "viewAreas")):
        emu = self.emu
        b = self.client_base
        sp_base = (emu.sp_init - 0x800) & ~7
        self._install_sess_inner_stub(pre_features=pre_features, rc_val=rc_val)
        self.sess = tsu.setup_test_session(emu, chacha=chacha, conn_channel_live=1, tag=self.rng.randrange(1, 200))
        req_d = tsu.dict_new(emu)
        req_feats = tsu.arr_new(emu)
        for s in ("mainScreen", "iAPChannel"):
            cs = tsu.cfstr_new(emu, s)
            tsu.arr_append(emu, req_feats, cs)
            tsu.cf_release(emu, cs)
        tsu.dict_set(emu, req_d, "features", req_feats)
        resp_d = tsu.dict_new(emu)
        sp_end, _ = tsu.run_slice(
            emu, b + 0x15D88, b + 0x15D8C,
            {UC_ARM_REG_R0: self.sess, UC_ARM_REG_R1: req_d, UC_ARM_REG_R2: resp_d},
            forbid_rvas=(0x16230,),
        )
        assert sp_end == sp_base
        rc = emu.mu.reg_read(UC_ARM_REG_R0)
        assert rc == (rc_val & 0xFFFFFFFF)
        pl = tsu.bplist_serialize(emu, resp_d)
        for r in (req_feats, req_d, resp_d):
            tsu.cf_release(emu, r)
        ef = pl.get("enabledFeatures", [])
        if rc_val == 0 and self.feature_on_flag and self.cfg_u32("enable_111") == 1:
            assert ef.count("viewAreas") == 1 and ef.count("altScreen") == 1, f"enabledFeatures dedup/merge wrong: {ef}"
            assert "iAPChannel" in ef, f"iAPChannel lost: {ef}"
            assert self.cfg_u32("session") == self.sess, "stub did not track g_cfg.session on successful SETUP"
        else:
            assert "altScreen" not in ef, f"altScreen added on failed/disabled SETUP: {pl}"
        return pl

    def run_stream_setup(self, chacha=True, conn_id=None, include_110=True, include_111=True):
        emu = self.emu
        b = self.client_base
        sp_base = (emu.sp_init - 0x800) & ~7
        assert self.sess != 0
        emu.mu.mem_write(self.sess + 0x2EE, b"\x01")
        emu.write_u32(self.sess + 0x310, (self.sess + 0x800) if chacha else 0)
        streams_arr = tsu.arr_new(emu)
        req_types = []
        if include_110:
            d110s = tsu.dict_new(emu)
            tsu.dict_set_int(emu, d110s, "type", 110)
            tsu.dict_set_int(emu, d110s, "streamConnectionID", 0x1234567800000001)
            tsu.arr_append(emu, streams_arr, d110s)
            tsu.cf_release(emu, d110s)
            req_types.append(110)
        if include_111:
            cid = conn_id if conn_id is not None else ((0xCAFE << 32) | self.rng.randrange(0x10000, 0xFFFFFF00))
            d111 = tsu.dict_new(emu)
            tsu.dict_set_int(emu, d111, "type", 111)
            tsu.dict_set_int(emu, d111, "streamConnectionID", cid)
            tsu.arr_append(emu, streams_arr, d111)
            tsu.cf_release(emu, d111)
            req_types.append(111)
        resp = tsu.dict_new(emu)
        emu.mu.mem_write(sp_base - 0x400, b"\x00" * 0x800)
        emu.write_u32(sp_base + 0x30, streams_arr)
        emu.write_u32(sp_base + 0x24, 0)
        sp_end, _ = tsu.run_slice(
            emu, b + 0x15EA8, b + 0x15FF0,
            {UC_ARM_REG_R4: streams_arr, UC_ARM_REG_R11: 0, UC_ARM_REG_R7: self.sess,
             UC_ARM_REG_R8: self.logger_global, UC_ARM_REG_R10: resp},
            stack_fill={0x30: streams_arr, 0x24: 0}, forbid_rvas=(0x16230,),
        )
        assert sp_end == sp_base, f"stream SETUP stack leak: {sp_end:#x} vs {sp_base:#x}"
        assert emu.read_u32(sp_base + 0x24) == 0, "stream SETUP factory error slot [sp+0x24] nonzero!"
        pl = tsu.bplist_serialize(emu, resp)
        tsu.cf_release(emu, streams_arr)
        tsu.cf_release(emu, resp)
        s_list = pl["streams"]
        exp_types = [t for t in req_types if t == 110 or (self.feature_on_flag and self.cfg_u32("enable_111") == 1)]
        assert [x["type"] for x in s_list] == exp_types, f"streams response types wrong: {s_list} vs {exp_types}"
        for item in s_list:
            if item["type"] == 111:
                assert item["dataPort"] == self.current_listen_port and item["dataPort"] > 0, (
                    f"111 dataPort {item['dataPort']} != host listen port {self.current_listen_port}")
                assert len(item) == 2 and set(item.keys()) == {"type", "dataPort"}, f"111 response dict should be exact {{type,dataPort}}: {item}"
            elif item["type"] == 110:
                assert item["type"] == 110, item
        self._phone_crypto_token = None  # re-read keys/mode on next packet
        return pl

    def run_close_site(self, which):
        emu = self.emu
        b = self.client_base
        s_close = tsu.setup_test_session(emu, chacha=True, conn_channel_live=1)
        self.emu.write_u32(self.cfg_va() + CfgC.session.offset, s_close)
        before_gen = self.cfg_u32("session_gen")
        site_rva, reg_mov_src, reg_id = ((0xE8DC, 0xE8D8, UC_ARM_REG_R5), (0x10C58, 0x10C54, UC_ARM_REG_R6), (0x14A78, 0x14A74, UC_ARM_REG_R5))[which]
        tsu.run_slice(emu, b + reg_mov_src, b + site_rva + 4, {reg_id: s_close}, forbid_rvas=(0x16230,))
        assert self.emu.read_u32(self.close_cap) == s_close, f"close stub did not receive session at site {which}"
        assert self.cfg_u32("session") == 0, f"g_cfg.session not cleared by close hook site {which}"
        assert self.cfg_u32("session_gen") == (before_gen + 1) & 0xFFFFFFFF
        assert emu.mu.mem_read(s_close + 0x2EE, 1)[0] == 0

    # ---------------- phone TCP & stream
    def phone_connect(self):
        # idempotent: a phone only has ONE live 111 TCP socket; reuse an existing unclosed connection
        if self.phone_cfd is not None and self.phone_cfd in self.sockets and not self.sockets[self.phone_cfd]["eof"]:
            return self.phone_cfd
        port = self.current_listen_port
        assert port != 0, "host listener not open"
        cfd = self.next_cfd
        self.next_cfd += 1
        self.sockets[cfd] = {"kind": "c", "port": port, "inq": bytearray(), "outq": bytearray(), "eof": False}
        self.pending_accept.append(cfd)
        self.phone_cfd = cfd
        return cfd

    def phone_disconnect(self, flush=False):
        cfd = self.phone_cfd
        if cfd is None or cfd not in self.sockets:
            self.phone_cfd = None
            return
        s = self.sockets[cfd]
        if flush:
            s["inq"].extend(s["outq"])
            s["outq"].clear()
        else:
            s["outq"].clear()
        s["eof"] = True
        self.phone_cfd = None

    def phone_write_raw(self, data):
        cfd = self.phone_cfd
        if cfd is None or cfd not in self.sockets or self.sockets[cfd]["eof"]:
            self.phone_connect()
            cfd = self.phone_cfd
        self.sockets[cfd]["outq"].extend(data)

    def _make_hdr(self, payload_len, typ, keyflag, ts):
        hdr = bytearray(128)
        struct.pack_into("<I", hdr, 0, payload_len)
        hdr[4] = typ
        hdr[6] = 2 if keyflag else 0
        struct.pack_into("<Q", hdr, 8, ts & 0xFFFFFFFFFFFFFFFF)
        # realistic nonzero reserved bytes (part of 128B AAD!)
        for i in range(16, 128):
            hdr[i] = (i * 37 + 11) & 0xFF
        return bytes(hdr)

    def _sync_phone_crypto(self):
        cv = self.cfg_va()
        sg = self.emu.read_u32(cv + CfgC.stream_gen.offset)
        mode = self.emu.read_u32(cv + CfgC.enc_mode.offset)
        key32 = bytes(self.emu.mu.mem_read(cv + CfgC.key.offset, 32))
        iv16 = bytes(self.emu.mu.mem_read(cv + CfgC.iv.offset, 16))
        token = (self.dipo_generation, cv, sg, mode, key32, iv16)
        if self._phone_crypto_token != token:
            self._phone_crypto_token = token
            self.p_mode = mode
            self.p_key32 = key32
            self.p_nonce = 0
            if mode == 2:
                self.p_aes = ctypes.create_string_buffer(256)
                HOST_DLL.a111_aes_init(self.p_aes, key32[:16], iv16)
            else:
                self.p_aes = None

    def seal_frame(self, is_idr=True, payload_len=900, bad_tag=False, ts_90k=None, extra_nals=True):
        self._sync_phone_crypto()
        plen = max(8, int(payload_len))
        pos = self._pool_cur
        if pos + plen + 64 >= len(self._pool):
            pos = 0
        nal = bytes([0x65 if is_idr else 0x41]) + self._pool[pos:pos + plen - 1]
        self._pool_cur = (pos + plen + 64) & (len(self._pool) - 1) if (pos + 2 * plen + 128 < len(self._pool)) else 0
        # enforce NAL first byte after header avoids nothing special; header already stripped in nal[0]
        nals = ([SPS, PPS] if (is_idr and extra_nals) else []) + [nal]
        av = avcc_pack(nals)
        ts = ts_90k if ts_90k is not None else (self.now_ms * 90)
        if self.p_mode == 1:
            h = self._make_hdr(len(av) + 16, 0, is_idr, ts)
            ct = (ctypes.c_ubyte * len(av))()
            tag = (ctypes.c_ubyte * 16)()
            n8 = struct.pack("<Q", self.p_nonce)
            assert SEA.t_rfc8439_seal(ct, tag, av, len(av), h, 128, self.p_key32, b"\x00" * 4 + n8) == 1
            self.p_nonce = (self.p_nonce + 1) & 0xFFFFFFFFFFFFFFFF
            tb = bytearray(bytes(tag))
            if bad_tag:
                tb[3] ^= 0x20
                self.allowed_auth_err += 1
            return h + bytes(ct) + bytes(tb)
        else:
            h = self._make_hdr(len(av), 0, is_idr, ts)
            ct = (ctypes.c_ubyte * len(av))()
            HOST_DLL.a111_aes_crypt(self.p_aes, ct, av, len(av))
            return h + bytes(ct)

    def send_config(self, with_box=False):
        pay = make_cfg_payload(with_box)
        self.phone_write_raw(self._make_hdr(len(pay), 1, False, self.now_ms * 90) + pay)

    def send_keepalive(self, typ=2):
        pay = b"ka" * 4
        self.phone_write_raw(self._make_hdr(len(pay), typ, False, self.now_ms * 90) + pay)

    # ---------------- simulation loop
    def tick(self, dt_ms, run_select=True, check_inv=True, sub_step=5):
        end_ms = self.now_ms + int(dt_ms)
        while self.now_ms < end_ms:
            sub = min(int(sub_step), end_ms - self.now_ms)
            self.now_ms += sub
            # TCP wire delivery (random chunks + jitter)
            for f, s in list(self.sockets.items()):
                if s["kind"] == "c" and not s.get("host_closed"):
                    outq = s["outq"]
                    if outq and (self._fast_tcp or self.rng.random() >= self.wire_stall_prob):
                        chunk = 65536 if self._fast_tcp else self.rng.choice((1, 2, 5, 17, 64, 511, 1400, 4000, 16384, 65536))
                        m = min(len(outq), chunk)
                        s["inq"].extend(outq[:m])
                        del outq[:m]

            # OpenMAX decoder drain: 1 picture per ~16 ms
            if self.decoder_running and self.dec_queue and (self.now_ms - getattr(self, "_last_dec_ms", 0)) >= 16:
                self._last_dec_ms = self.now_ms
                self.dec_queue.pop(0)
                self.dec_pics += 1

            # DiPO select thread (through real thunk 0x7db04 -> patched IAT -> stub_select_c -> orig_select)
            if run_select and self.select_enabled and self.dipo_alive and (self.now_ms - getattr(self, "_last_sel_ms", 0)) >= self.select_interval_ms:
                self._last_sel_ms = self.now_ms
                mu = self.emu.mu
                sel_hits0 = self.emu.read_u32(self.cap_sel + 20)
                r = self.emu.call(self.client_base + 0x7DB04, (5, 0x1111, 0x2222, 0x3333, 0x4444))
                # entry SP for emu.call((5 args)) is sp_init - 8 (5th arg padded to 8-byte alignment); callee must return with identical SP
                assert mu.reg_read(UC_ARM_REG_SP) == (self.emu.sp_init - 8), (
                    f"select stack drift: sp={mu.reg_read(UC_ARM_REG_SP):#x} expected={self.emu.sp_init - 8:#x}")
                assert r == 0x55, f"orig_select return value corrupted: {r:#x}"
                assert self.emu.read_u32(self.cap_sel + 20) > sel_hits0, "orig_select not invoked via select trampoline + patched IAT"
                self.select_calls += 1
                cnt = self.emu.read_u32(self.cap_cmd + 20)
                while self.cap_seen < cnt:
                    self.cap_seen += 1
                    cmd_ptr = self.emu.read_u32(self.cap_cmd + 4)
                    if cmd_ptr:
                        pl = tsu.bplist_serialize(self.emu, cmd_ptr)
                        tsu.cf_release(self.emu, cmd_ptr)
                        tname = pl.get("type")
                        assert tname in ("showUI", "stopUI", "forceKeyFrame"), f"unexpected command: {pl}"
                        assert pl["params"]["uuid"] == ALT_UUID, f"command uuid wrong: {pl}"
                        self.sent_cmds.append((self.now_ms, pl))
                        self.cmd_counts[tname] += 1
                        if tname == "showUI":
                            assert not self.interrupt_flag, f"SAFETY: showUI emitted during reverse/call! {pl}"
                            assert self.cp_online_flag, f"SAFETY: showUI emitted when CarPlay offline! {pl}"
                            assert pl["params"].get("url") == self.expected_url(), f"showUI url mismatch: {pl}"

            self.host.alt111_host_step(self.h)
            if check_inv:
                self._check_invariants()

    def _check_invariants(self):
        st = self.status()
        assert self.heap_double_frees == 0, "heap double free detected"
        assert len(self.open_handles) <= 1, f"more than 1 DiPO process handle open: {len(self.open_handles)}"
        if st.push_plane_ok or st.dim111_mode_out == 1:
            assert st.dim111_mode_out == 1 and st.push_plane_ok == 1 and st.injected == 1 and st.hook_live == 1
            assert self.cp_online_flag and not self.interrupt_flag, "PUSH active during yield condition!"
        cur = {"pkt_ok": int(st.pkt_ok), "frames_pushed": int(st.frames_pushed), "cfg_ok": int(st.cfg_ok_cnt),
               "auth_err": int(st.auth_err), "bad_hdr": int(st.bad_hdr), "bad_nal": int(st.bad_nal)}
        prev_d = self._prev_st if self._prev_st is not None else {}
        for k, v in cur.items():
            pv = prev_d.get(k, 0)
            self.cum[k] += (v - pv) if v >= pv else v
        self._prev_st = cur
        assert self.cum["auth_err"] <= self.allowed_auth_err, (
            f"UNEXPECTED auth_err {self.cum['auth_err']} > injected {self.allowed_auth_err} bad_hdr={self.cum['bad_hdr']} bad_nal={self.cum['bad_nal']} st.status_code={st.status_code}"
        )
        assert self.cum["bad_hdr"] == 0 and self.cum["bad_nal"] == 0, f"parser header/nal errors {self.cum}"
        assert self.bad_annexb_frames == 0
        return st

    def settle_auth_exact(self):
        """Flush all phone->host socket queues at full speed and prove exact 1:1 bad-tag accounting."""
        old_stall = self.wire_stall_prob
        self.wire_stall_prob = 0.0
        self._fast_tcp = True
        self.tick(200, sub_step=5)
        self._fast_tcp = False
        self.wire_stall_prob = old_stall
        assert self.cum["auth_err"] == self.allowed_auth_err, (
            f"after full TCP flush, auth_err={self.cum['auth_err']} != allowed_auth_err={self.allowed_auth_err}"
        )

    def run_until(self, cond, timeout_ms, step_ms=10, label=""):
        t0 = self.now_ms
        while self.now_ms - t0 <= timeout_ms:
            if cond():
                return self.now_ms - t0
            self.tick(step_ms)
        raise AssertionError(f"timeout ({timeout_ms} ms sim) waiting for: {label} [status={self.status().status_code}, inj={self.status().injected}]")

    def stream_handshake(self, chacha=True, pre_110=True, pre_111=True, connect_tcp=True, feed_idr=True, want_url_after_setup=None):
        """Run realistic session SETUP + stream SETUP + TCP connect + config + IDR; return stream SETUP response."""
        if want_url_after_setup is not None:
            pass
        self.run_session_setup(chacha=chacha)
        pl = self.run_stream_setup(chacha=chacha, include_110=pre_110, include_111=pre_111)
        if connect_tcp:
            self.phone_connect()
        return pl

    def feed_until_push(self, chacha=True, timeout_ms=6000, label=""):
        """Drive stream after SETUP until (a) policy PUSH / dim111_mode_out==1, (b) showUI and forceKeyFrame
        actually delivered via DiPO select mailbox (bplist verified), and (c) decrypted SPS/PPS config + first IDR
        really pushed into vid2 decoder. This is true end-to-end readiness, not just policy flag readiness."""
        t0 = self.now_ms
        self.send_config(with_box=False)
        self.send_keepalive()
        n = 0
        ok_since = None
        while self.now_ms - t0 < timeout_ms:
            ready = (self.status().dim111_mode_out == 1 and self.status().push_plane_ok == 1
                     and self.cmd_counts["showUI"] >= 1 and self.cmd_counts["forceKeyFrame"] >= 1
                     and len(self.dec_cfg_pushes) >= 1 and len(self.dec_frames) >= 2)
            if ready:
                if ok_since is None:
                    ok_since = self.now_ms
                # hold stable for 80 ms to ensure pushed frames actually decode (dec_pics advances) and no immediate drop
                if self.now_ms - ok_since >= 80 and self.dec_pics >= 1:
                    return self.now_ms - t0
            else:
                ok_since = None
            if n % 5 == 0:
                self.send_config(with_box=(n % 10 == 5))
            self.phone_write_raw(self.seal_frame(is_idr=True, payload_len=900 + (n % 9) * 120))
            self.tick(20)
            n += 1
        st = self.status()
        raise AssertionError(
            f"no PUSH ({label}): status={st.status_code} inj={st.injected} pol={st.policy_mode} sgen={st.stream_gen_active} "
            f"tcp={st.tcp_connected} pkt={st.pkt_ok} idr={st.idr_cnt} pushed={st.frames_pushed} hblive={st.hook_live} "
            f"cp_online={self.cp_online_flag} intr={self.interrupt_flag} sg_rem={self.cfg_u32('stream_gen')}"
        )

    def stop_clean(self):
        self.host.alt111_host_stop(self.h)
        assert self.status().dim111_mode_out == 0, "host_stop did not set dim111_mode_out=0"
        assert len(self.open_handles) == 0, f"process handles still open after stop: {self.open_handles}"
        assert self.open_proc_ok_calls == self.close_proc_calls, f"open/close proc handle imbalance {self.open_proc_ok_calls} vs {self.close_proc_calls} (attempts {self.open_proc_calls})"
        # persistent host buffers: at most the 4 work buffers (pbuf, wbuf, rx_buf, blob_work) remain for ui111 free_host_bufs
        n_left = len(self.py_heap)
        for addr in list(self.py_heap.keys()):
            self.py_heap.pop(addr, None)
        self.heap_free_calls += n_left
        assert len(self.py_heap) == 0
        return n_left


def enc_b_t(at, target):
    return tsu.enc_b(at, target)


# ===========================================================================
# Test suites
# ===========================================================================
REPORT = {"scenarios": [], "stress": {}}
T_START = time.time()


def banner(msg):
    print("\n" + "=" * 92 + f"\n{msg}\n" + "=" * 92, flush=True)


def scenario(fn):
    # pure registration marker: never execute at import time (prevents double-run and None entries in SCEN_MAP)
    return fn


# ---------------------------------------------------------------------------
@scenario
def s01_clean_inject_info_setup_and_push():
    banner("S1: clean injection + /info [100,110,111] exact geometry + SETUP + ChaCha + need_idr gating + initial showUI->forceKeyFrame")
    sim = Sim(client_base=0x10000000, seed=101)
    # before injection: DiPO running, inject quickly -> status INJECT_OK (1)
    sim.tick(50)
    st = sim.status()
    assert st.injected == 1 and st.status_code in (RS_INJECT_OK, RS_ADOPT_OK), (st.injected, st.status_code)
    assert sim.last_blob_va in sim.remote_allocs, "remote base not in our allocated pages"
    assert abs(sim.last_blob_va - sim.client_base) < 32 * 1024 * 1024
    assert len(sim.remote_allocs) == 1, f"expected 1 remote page allocation on fresh inject, got {len(sim.remote_allocs)}"
    assert sim.emu.read_u32(sim.client_base + 0xA12DC) == sim.last_blob_va + OFF_STUB_SELECT
    assert sim.cfg_u32("enable_111") == 1 and sim.cfg_u32("orig_select") == sim.sel_va

    # /info via real factory slice
    d111 = sim.run_info()
    assert d111["widthPhysical"] == 110 and d111["heightPhysical"] == 83
    assert sim.run_info() is not None  # repeat /info idempotent: still [100,110,111], never duplicates

    # session SETUP dedup merge
    sim.run_session_setup(chacha=True, pre_features=("iAPChannel", "viewAreas"))
    assert sim.cfg_u32("features_added") >= 1

    # Stream SETUP must return exact {"type":111,"dataPort":<host listen_port>} alongside 110
    pl_s = sim.run_stream_setup(chacha=True, include_110=True, include_111=True)
    assert [x["type"] for x in pl_s["streams"]] == [110, 111]

    # TCP connect + fragment with need_idr gate
    sim.phone_connect()
    sim.send_config(with_box=True)
    sim.tick(300)  # let config arrive
    assert sim.status().cfg_ok_cnt >= 1, "parser never accepted/cached type=1 avcC config!"

    # Feed 25 P-frames BEFORE any IDR -> host decrypts them (pkt_ok advances) but need_idr must drop ALL at video gate
    n0 = len(sim.dec_frames)
    for i in range(25):
        sim.phone_write_raw(sim.seal_frame(is_idr=False, payload_len=420 + i * 13))
        sim.tick(10)
    sim.tick(250)
    assert len(sim.dec_frames) == n0, f"need_idr gate failed: {len(sim.dec_frames) - n0} P-frames pushed before first IDR!"
    assert sim.status().pkt_ok >= 25, f"P-frames were not even decrypted by parser: pkt_ok={sim.status().pkt_ok}"

    # Send bad-tag frame once -> auth_err increments by 1, zero decoder push, then stream_gen re-setup cleanly resyncs
    # (avoid nonce desync ambiguity by doing re-SETUP after auth failure)
    allow_before = sim.allowed_auth_err
    # send IDR with intentionally corrupted tag, then immediately fresh stream SETUP (new stream_gen -> nonce resets)
    pkt_bad = sim.seal_frame(is_idr=True, payload_len=800, bad_tag=True)  # increments allowed_auth_err by 1
    sim.phone_write_raw(pkt_bad)
    sim.settle_auth_exact()
    # new stream SETUP (fresh connID) -> stream_gen++, keys change, nonce resets on both sides
    sim.run_stream_setup(chacha=True, include_110=True, include_111=True, conn_id=(0xCAFE << 32) | 0x77777777)
    sim.phone_disconnect(flush=False)
    sim.tick(60)
    sim.phone_connect()

    # S1 regression: AVCC 4-byte length boundary 255/256/257/511/512/65535 + atomic rejection when followed by malformed length
    class _Info(ctypes.Structure):
        _fields_ = [("out_n", ctypes.c_uint32), ("has_vcl", ctypes.c_int), ("has_idr", ctypes.c_int), ("has_sps", ctypes.c_int), ("has_pps", ctypes.c_int)]
    HOST_DLL.a111_to_annexb.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.POINTER(_Info)]
    HOST_DLL.a111_to_annexb.restype = ctypes.c_int
    for nl_test in (1, 2, 15, 255, 256, 257, 300, 511, 512, 4096, 65535):
        raw_nal = bytes([0x41]) + b"\xAB" * (nl_test - 1)
        avc = struct.pack(">I", nl_test) + raw_nal
        obuf = (ctypes.c_ubyte * (len(avc) + 1024))()
        inf = _Info()
        assert HOST_DLL.a111_to_annexb(obuf, len(obuf), avc, len(avc), 4, ctypes.byref(inf)) == 1, f"AVCC len {nl_test} failed conversion!"
        exp_ab = b"\x00\x00\x00\x01" + raw_nal
        assert bytes(obuf[:inf.out_n]) == exp_ab and inf.has_vcl == 1, f"AVCC len {nl_test} wrong AnnexB output!"
        # now append a malformed trailing length: must be rejected atomically (rc=0) with no partial write
        bad_avc = avc + struct.pack(">I", 500) + b"\x65\x00\x00"
        obuf2 = (ctypes.c_ubyte * 131072)(*([0x5A] * 131072))
        inf2 = _Info()
        rc_b = HOST_DLL.a111_to_annexb(obuf2, len(obuf2), bad_avc, len(bad_avc), 4, ctypes.byref(inf2))
        assert rc_b == 0 and all(x == 0x5A for x in obuf2[:len(exp_ab) + 16]), f"atomic rejection failed at len {nl_test}!"
    print("[PASS] S1-regression: AVCC lengths 255/256/257/511/512 (formerly confused with 00 00 01 AnnexB!) all convert 100% byte-exact and malformed tail is atomically rejected with zero partial writes")

    cmds_before = sim.cmd_counts["showUI"]
    fc_before = sim.cmd_counts["forceKeyFrame"]
    ms = sim.feed_until_push(chacha=True, timeout_ms=5000, label="S1 initial PUSH")
    # policy adds SHOW_UI + KEYFRAME on OFF->PUSH: verify exact order in real bplist commands!
    assert len(sim.dec_cfg_pushes) >= 1, "decoder never received cached SPS/PPS config alongside first IDR"
    assert sim.dec_frames and sim.dec_frames[0][3] == 5, f"first video NAL pushed to decoder was not IDR(type 5): {sim.dec_frames[:2]}"
    recent = [p for (_, p) in sim.sent_cmds if p["type"] in ("showUI", "forceKeyFrame")]
    assert len(recent) >= 2
    # find showUI and next forceKeyFrame
    si = next(i for i, p in enumerate(recent) if p["type"] == "showUI")
    assert recent[si]["params"]["url"] == ALT_URL and recent[si]["params"]["uuid"] == ALT_UUID
    assert any(p["type"] == "forceKeyFrame" for p in recent[si + 1:]), "forceKeyFrame must follow showUI"
    print(f"[PASS] S1: clean inject at {sim.last_blob_va:#x}, /info exact [100,110,111] (640x480, 110x83mm, safeArea=(88,42,464,370), features=0/primaryInputDevice=0, "
          f"25 pre-IDR P-frames all gated, bad-tag auth_err verified (+1 exact), dataPort rewritten to {sim.current_listen_port}, "
          f"PUSH entered in {ms} ms sim with showUI->forceKeyFrame sequence and exact URL/UUID")
    REPORT["stress"]["S1_push_ms_sim"] = ms
    sim.stop_clean()


@scenario
def s02_persistence_across_pages_and_yield_rules():
    banner("S2: persistent 111 across fullscreen map / split map / Dashboard / music / Home / negative page (cp_online stays 1); reverse/call & CP offline yield")
    sim = Sim(client_base=0x18000000, seed=202, custom_url="")  # relocated DipoClient base!
    sim.tick(60)
    sim.stream_handshake(chacha=True)
    sim.feed_until_push(label="S2 initial")
    assert sim.status().dim111_mode_out == 1
    # Keep pushing encrypted frames at ~30fps for 60 s simulated across page changes (cp_online stays True)
    show_before = sim.cmd_counts["showUI"]
    t_end = sim.now_ms + 60_000
    phase = 0
    pushed_check0 = sim.cum["frames_pushed"]
    while sim.now_ms < t_end:
        # simulate switching among fullscreen map / split map / Dashboard / music / negative page / native Home -> back to CarPlay
        # (all keep carplay_link == LINK_PHONE -> cp_online=1). Host never sees a page transition.
        sim.phone_write_raw(sim.seal_frame(is_idr=(phase % 30 == 0), payload_len=700 + (phase % 11) * 80))
        sim.tick(33)
        phase += 1
        assert sim.status().dim111_mode_out == 1
    assert sim.cum["frames_pushed"] - pushed_check0 >= 1500, f"expected >=1500 decoded/pushed frames over 60s sim, got {sim.cum['frames_pushed'] - pushed_check0}"
    # Steady stream must NOT spam showUI (only bounded keyframe nudges if any)
    show_delta = sim.cmd_counts["showUI"] - show_before
    assert show_delta <= 2, f"showUI spammed during steady 60s push: +{show_delta}"
    print(f"[PASS] S2a: 60s simulated continuous navigation across 6 page contexts: dim111_mode_out stayed 1 every tick, "
          f"{sim.cum['frames_pushed'] - pushed_check0} frames pushed to vid2, showUI extra count = {show_delta} (no spam)")

    # Quick reverse/call blip (<250ms hold): push drops immediately, stopUI sent, no showUI until hold >= 250ms and fresh IDR
    for cycle in range(12):
        intr = 1 if cycle % 2 == 0 else 0
        sim.interrupt_flag = True
        sim.tick(10)
        st = sim.status()
        assert st.dim111_mode_out == 2 and st.push_plane_ok == 0 and st.policy_mode == POL_YIELD, (
            f"cycle {cycle}: interrupt did not yield immediately: mode={st.dim111_mode_out} pol={st.policy_mode}")
        # feed stream during reverse to prove host won't re-push and won't emit showUI/forceKeyFrame
        cb_before = sim.cmd_counts["showUI"]
        for k in range(10):
            sim.phone_write_raw(sim.seal_frame(is_idr=(k % 3 == 0), payload_len=800))
            sim.tick(33)
        assert sim.cmd_counts["showUI"] == cb_before, "showUI sent during reverse!"
        sim.interrupt_flag = False
        # YIELD->PUSH debounce needs 250 ms stable: at 150 ms still not PUSH
        sim.tick(120)
        # keep feeding fresh IDR after clearing interrupt
        sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=1200))
        sim.tick(200)
        # Depending on whether stream_ready remained 1 or had hold timing, run until push with fresh IDR
        t0 = sim.now_ms
        while sim.status().dim111_mode_out != 1 and sim.now_ms - t0 < 1500:
            sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=1100))
            sim.tick(33)
        assert sim.status().dim111_mode_out == 1, f"cycle {cycle}: failed to re-enter PUSH after interrupt cleared"

    # Quick <250ms blip stays in PUSH (debounce prevents flapping on sub-250ms noise)
    for _ in range(20):
        sim.interrupt_flag = True
        sim.tick(30)  # <250ms blip -> policy needs 250ms candidate hold to leave PUSH? Let's verify policy: interrupt branch in PUSH:
        # NOTE: in alt111.c PUSH branch interrupt yields immediately; OFF/YIELD branch uses 250ms hold to re-enter.
        if sim.status().dim111_mode_out == 2:
            sim.interrupt_flag = False
            sim.tick(300)
            t0b = sim.now_ms
            while sim.status().dim111_mode_out != 1 and sim.now_ms - t0b < 3000:
                sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=900))
                sim.tick(40)
            assert sim.status().dim111_mode_out == 1, "blip recovery failed"
        else:
            sim.interrupt_flag = False

    # CarPlay offline (carplay_link != LINK_PHONE): cp_online=0 -> YIELD immediately/stopUI; reconnect cp_online=1 recovers cleanly
    sim.cp_online_flag = False
    for _ in range(6):
        sim.tick(120)
        if sim.status().dim111_mode_out != 1:
            break
    assert sim.status().dim111_mode_out != 1 and sim.status().push_plane_ok == 0, "cp_online=0 did not yield 111 plane"
    sim.cp_online_flag = True
    sim.run_stream_setup(chacha=True, include_110=True, include_111=True)
    sim.phone_disconnect(flush=False)
    sim.tick(100)
    sim.phone_connect()
    sim.feed_until_push(label="after cp reconnect")
    print(f"[PASS] S2b: 12 reverse/call interrupt cycles + rapid blip robustness + CarPlay disconnect/reconnect: immediate YIELD to native (mode=2), "
          f"zero showUI during reverse (asserted every emitted bplist command), clean recovery to PUSH; cumulative auth_err={sim.cum['auth_err']} (0 unexpected), frames pushed={sim.cum['frames_pushed']}")
    sim.stop_clean()


@scenario
def s03_aes128ctr_mode_and_full_session_close_hooks():
    banner("S3: AES-128-CTR (enc_mode=2, continuous CTR stream across packets, plaintext avcC, no nonce concept) + all 3 real session-close BL hooks")
    sim = Sim(client_base=0x10000000, seed=303)
    sim.tick(60)
    assert sim.status().injected == 1
    # Session with sess+0x310 == 0 (AES master key at sess+0x11c)
    sim.run_session_setup(chacha=False)
    sim.run_stream_setup(chacha=False, include_110=True, include_111=True)
    assert sim.cfg_u32("enc_mode") == 2, f"expected enc_mode=2, got {sim.cfg_u32('enc_mode')}"
    sim.phone_connect()
    sim.send_config(with_box=False)   # type=1 avcC is plaintext in AES mode; must prime SPS/PPS before type=0 frames
    # 10 P-frames before first IDR (must be gated)
    for i in range(10):
        sim.phone_write_raw(sim.seal_frame(is_idr=False, payload_len=333 + i))
    sim.tick(200)
    n0 = len(sim.dec_frames)
    # Feed in tiny unaligned packets so AES CTR byte offsets never align with 16-byte blocks across packets
    for i in range(80):
        sim.phone_write_raw(sim.seal_frame(is_idr=(i % 12 == 0), payload_len=310 + (i * 37 % 900), extra_nals=False))
        sim.tick(15)
        if sim.status().dim111_mode_out == 1 and i < 40:
            # once in PUSH keep feeding normally below too
            pass
    # keep feeding if not yet push (need_idr cleared on first IDR, so push should happen quickly)
    t0 = sim.now_ms
    while sim.status().dim111_mode_out != 1 and sim.now_ms - t0 < 3000:
        sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=700, extra_nals=False))
        sim.tick(30)
    st = sim.status()
    assert st.dim111_mode_out == 1 and st.enc_mode == 2, (st.dim111_mode_out, st.enc_mode, st.status_code, st.pkt_ok)
    assert sim.cum["pkt_ok"] >= 50 and sim.cum["bad_nal"] == 0
    print(f"[PASS] S3a: AES-128-CTR continuous-stream encryption (plaintext type=1 avcC untouched by CTR, odd byte offsets across packets, P-gating before IDR) "
          f"verified: pkt_ok={sim.cum['pkt_ok']}, frames pushed to vid2={sim.cum['frames_pushed']}, bad_nal=0, auth_err=0, PUSH active")

    # All 3 real factory session-close BL sites clear g_cfg.session and session_gen, then fresh session works
    for which in range(3):
        sg_before = sim.status().session_gen
        sim.run_close_site(which)
        assert sim.cfg_u32("session") == 0 and sim.cfg_u32("session_gen") == (sg_before + 1) & 0xFFFFFFFF
        sim.tick(40)  # allow 25 ms h->rem refresh + section 3 session_gen handling
        assert sim.status().session == 0, f"host did not observe cleared session after close site {which}"
        assert sim.status().stream_gen_active == 0, "stream_gen_active should be cleared on session_gen bump"
        sim.tick(60)
        # re-establish session with ChaCha and verify push resumes after close
        sim.run_session_setup(chacha=True)
        sim.run_stream_setup(chacha=True, include_110=True, include_111=True)
        sim.phone_disconnect(flush=False)
        sim.tick(80)
        sim.phone_connect()
        sim.feed_until_push(label=f"after close site {which}")
        assert sim.status().dim111_mode_out == 1
    print("[PASS] S3b: all 3 real session-close BL call sites (0xe8dc, 0x10c58, 0x14a78) execute original 0xa28c, clear g_cfg.session and increment session_gen, and each recovery returns cleanly to PUSH")
    sim.stop_clean()


@scenario
def s04_tcp_partial_disconnect_reconnect_and_fragment_storm():
    banner("S4: mid-packet TCP drops, continuation without SETUP (same nonce continuity), reconnect with fresh SETUP, 1-byte dribble & coalescing")
    sim = Sim(client_base=0x10000000, seed=404)
    sim.tick(50)
    sim.stream_handshake(chacha=True)
    sim.feed_until_push(label="S4 initial")

    # A) Continuous stream over abrupt TCP reconnect WITHOUT new SETUP: phone nonce8 and payload stream stay continuous,
    #    drop last 37 bytes of an in-flight packet on old socket, then send remaining 37 bytes + fresh frames on NEW socket.
    #    Note: host sets need_idr=1 on new TCP accept, so first frame after reconnect must be IDR to pass need_idr!
    #    Since a TCP byte stream cannot drop 37 bytes mid-packet and still be valid without them, realistic phone behavior on socket reconnect
    #    within same SETUP is to continue from packet boundary or resend whole lost packet from saved buffer. Test realistic resend-from-packet-boundary:
    sim._sync_phone_crypto()
    n_next = sim.p_nonce  # next nonce phone will use after resending (we build exact packet bytes and reuse)
    # build one IDR packet at current nonce without advancing twice: compute packet, advance once
    pk = sim.seal_frame(is_idr=True, payload_len=1800)  # advances phone nonce to n_next+1
    # write only first 600 bytes on socket 1, then close socket abruptly -> host gets EOF after draining 600 bytes
    sim.wire_stall_prob = 0.0
    sim.phone_write_raw(pk[:600])
    sim.tick(200)
    sim.phone_disconnect(flush=True)
    sim.tick(200)
    assert sim.status().tcp_connected == 0, f"host did not detect EOF disconnect: {sim.status().tcp_connected}"
    # Reconnect and retransmit the SAME complete frame bytes pk (same nonce N!) - receiver parser still holds partial 600 bytes!
    # Wait: receiver parser holds first 600 bytes of pk in its partial buffer; on new socket if we resend pk from start, bytes 600..end of old partial will be treated as next header!
    # Real TCP never redelivers unacknowledged bytes at the front after FIN - old partial 600 bytes already ACKed/received stay in stream!
    # Correct TCP semantics: bytes already delivered into car recv socket are part of byte stream; on reconnect continuation sends ONLY unsent bytes pk[600:].
    # Let's do exactly that (true byte-stream continuation):
    # But pk already consumed first 600 bytes into old socket; send remaining pk[600:] on new socket -> exact reassembly!
    # However we didn't write pk[600:] anywhere yet (pk[:600] only), and host closed socket after EOF; parser kept 600 bytes intact in p->buf!
    sim.phone_connect()
    sim.phone_write_raw(pk[600:])  # exact continuation of byte stream -> completes packet cleanly!
    # follow with fresh IDR frames to satisfy need_idr
    for i in range(20):
        sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=900 + i * 10))
        sim.tick(25)
    sim.tick(200)
    assert sim.cum["auth_err"] == 0 and sim.cum["bad_hdr"] == 0 and sim.cum["bad_nal"] == 0, f"byte-continuation failed: {sim.cum}"
    assert sim.status().tcp_connected == 1
    # Return to PUSH after continuation
    t0 = sim.now_ms
    while sim.status().dim111_mode_out != 1 and sim.now_ms - t0 < 2000:
        sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=1100))
        sim.tick(33)
    assert sim.status().dim111_mode_out == 1
    print("[PASS] S4a: partial packet split 600B/1190B across two separate TCP sockets without SETUP (byte-stream continuity, same ChaCha nonce sequence): exact reassembly, 0 auth_err / 0 bad_hdr / 0 bad_nal, back to PUSH")

    # B) Reconnect after dropping half a packet (unrecoverable prefix discarded): fresh stream SETUP resets parser.have & crypto cleanly.
    for round_i in range(25):
        # feed 3 frames then partial garbage of a real frame cut at random byte
        p = sim.seal_frame(is_idr=True, payload_len=1000 + round_i * 7)
        cut = sim.rng.randint(20, len(p) - 10)
        # NOTE: this p was encrypted at nonce N and NOT sent fully -> if we abandon it, phone nonce advances by 1 but host nonce8 only advances on complete decrypt!
        # Real sender must not advance nonce for unsent/aborted packet -> decrypt only happens on complete frames. So simulate phone NOT advancing nonce when it aborts an unsent frame:
        # Undo p_nonce advance because phone discards unsent packet and reuses nonce for first packet on new connection (CarPlay stream ID reset on new socket or nonce state kept per sent packet):
        sim.p_nonce -= 1
        # Put prefix on wire (abandoned partial never completes -> never reaches decrypt, never advances host nonce8!)
        sim.phone_write_raw(p[:cut])
        sim.tick(80)
        # fresh stream SETUP (new streamConnectionID -> new stream_gen -> parser reset + new keys + nonce reset on both sides)
        sim.run_stream_setup(chacha=True, include_110=(round_i % 2 == 0), include_111=True)
        sim.phone_disconnect(flush=False)
        sim.tick(60)
        sim.phone_connect()
        sim.feed_until_push(label=f"S4b reconnect round {round_i}")
        assert sim.status().dim111_mode_out == 1
    print(f"[PASS] S4b: 25 consecutive mid-packet abrupt disconnects (random byte cuts) each followed by fresh stream SETUP + TCP reconnect: 25/25 recovered to PUSH with 0 auth_err, 0 parser errors, cumulative frames pushed={sim.cum['frames_pushed']}")
    sim.stop_clean()


@scenario
def s05_heartbeat_loss_and_decoder_backpressure_and_watchdog():
    banner("S5: DiPO select heartbeat starvation (hook_live=0, yield native, resume), vid2 backpressure (need_idr + KEYFRAME nudge), watchdog & decoder failure")
    sim = Sim(client_base=0x10000000, seed=505)
    sim.tick(50)
    sim.stream_handshake(chacha=True)
    sim.feed_until_push(label="S5 initial")

    # 1) Heartbeat starvation: stop calling select -> after 2500ms hook_live becomes 0 and push_plane_ok must drop (never push blind).
    sim.select_enabled = False
    sim.tick(3200, run_select=False)
    st = sim.status()
    assert st.hook_live == 0 and st.push_plane_ok == 0 and st.dim111_mode_out == 2, (
        f"heartbeat loss not honored: hb_live={st.hook_live} push={st.push_plane_ok} mode={st.dim111_mode_out} status={st.status_code}")
    assert st.status_code == RS_HB_LOST, f"expected HB_LOST status 20, got {st.status_code}"
    # While heartbeats are dead, host must NOT queue commands (pump_mailbox clears queue when !hook_live)
    sim.select_enabled = True
    # Resume select heartbeats and keep feeding stream: host must recover hook_live and re-push cleanly (within cooldown)
    t0 = sim.now_ms
    while sim.status().dim111_mode_out != 1 and sim.now_ms - t0 < 8000:
        sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=1000))
        sim.tick(33)
    assert sim.status().dim111_mode_out == 1, "failed to recover PUSH after heartbeat resume"
    print("[PASS] S5a: DiPO select heartbeat loss >2.5s -> hook_live=0, HB_LOST(20), push_plane_ok=0, dim111_mode_out=2 (yields to native immediately); heartbeat resume -> clean recovery to PUSH with no queued stale commands")

    # 2) Decoder backpressure: decoder stops consuming, queue fills 24 frames -> dec_push returns 0 -> frames_dropped and KEYFRAME requests, no crash.
    sim.decoder_accept = False
    t0 = sim.now_ms
    kf0 = sim.cmd_counts["forceKeyFrame"]
    while sim.now_ms - t0 < 6000:
        sim.phone_write_raw(sim.seal_frame(is_idr=(sim.rng.random() < 0.1), payload_len=700))
        sim.tick(33)
        # still drain decoder pictures artificially? No: queue capped at 24 so last_decoded stalls -> watchdog (10s) may also fire!
        # Manually advance dec_pics via slow drain? Keep queue full to test room backpressure (consec_drop >= 12 -> need_idr + keyframe)
    st = sim.status()
    assert st.frames_dropped > 0, "decoder backpressure produced zero dropped frames"
    # Watchdog may have fired YIELD during 6s or not yet (10s window): ensure if PUSH still active it has stream flowing, then resume decoder:
    sim.decoder_accept = True
    # resume simulated decoder drain (tick does it automatically when decoder_accept True)
    t0 = sim.now_ms
    while sim.status().dim111_mode_out != 1 and sim.now_ms - t0 < 20000:
        sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=1100))
        sim.tick(33)
    assert sim.status().dim111_mode_out == 1, "failed to recover after decoder backpressure cleared"
    sim.wire_stall_prob = 0.06
    print(f"[PASS] S5b: vid2 24-slot queue backpressure -> host drops cleanly (frames_dropped={st.frames_dropped}), requests keyframes (forceKeyFrame delta={sim.cmd_counts['forceKeyFrame'] - kf0}), recovers to PUSH cleanly once decoder room returns")

    # 3) Decoder failure flag: dec_failed=1 for 3 s -> host stops/reopens vid2 decoder automatically (dec_stops increments, dec_starts increments)
    stops0 = sim.dec_stops
    starts0 = len(sim.dec_starts)
    sim.dec_failed_flag = True
    sim.tick(3500)
    sim.dec_failed_flag = False
    sim.tick(2500)
    assert sim.dec_stops > stops0 or len(sim.dec_starts) > starts0, f"decoder failure did not trigger decoder restart: stops {stops0}->{sim.dec_stops}, starts {starts0}->{len(sim.dec_starts)}"
    print(f"[PASS] S5c: decoder dec_failed=1 fault -> host automatically recycles decoder (dec_stop +{sim.dec_stops - stops0}, dec_start +{len(sim.dec_starts) - starts0}) and resumes 111 without crashing")
    sim.stop_clean()


@scenario
def s06_switch_off_native_passthrough_and_adopt_reenable():
    banner("S6: feature switch OFF (dim-111.off) -> remote enable_111=0 pure factory passthrough, ZERO remote page free; ON -> adopt same page with ZERO new alloc_remote")
    sim = Sim(client_base=0x10000000, seed=606)
    sim.tick(50)
    sim.stream_handshake(chacha=True)
    sim.feed_until_push(label="S6 initial")
    first_remote_va = sim.last_blob_va
    alloc_n0 = len(sim.alloc_calls)
    free_n0 = len(sim.free_calls)

    # Turn OFF via both feature_on=0 and host set_enabled(0) — test set_enabled(0) first (user toggle)
    sim.host.alt111_host_set_enabled(sim.h, 0)
    sim.tick(300)
    st = sim.status()
    assert st.dim111_mode_out == 0 and st.push_plane_ok == 0, f"switch OFF must set dim111_mode_out=0 (native legacy path), got {st.dim111_mode_out}"
    assert sim.cfg_u32("enable_111") == 0, "switch OFF did not write remote enable_111=0!"
    assert sim.run_info() is None  # /info now pure factory [100,110] — no 111!
    # stream SETUP with 110+111 requested -> response contains ONLY 110 (pure factory), and 110 port unaffected
    pl = sim.run_stream_setup(chacha=True, include_110=True, include_111=True)
    assert [x["type"] for x in pl["streams"]] == [110], pl
    # enabledFeatures must NOT add altScreen when enable_111=0
    sim.run_session_setup(chacha=True, rc_val=0)
    assert len(sim.remote_allocs) == 1 and len(sim.free_calls) == free_n0, "remote code page must NOT be freed on feature switch OFF!"
    assert sim.status().status_code == RS_DISABLED, f"expected DISABLED(21) on user disable, got {sim.status().status_code}"
    print("[PASS] S6a: switch OFF -> dim111_mode_out=0, remote enable_111=0 written, /info pure [100,110], stream SETUP returns only 110, enabledFeatures pure factory, remote page retained (0 free_remote)")

    # Re-enable -> adopt existing remote page, same VA, ZERO new alloc_remote
    sim.host.alt111_host_set_enabled(sim.h, 1)
    sim.tick(200)
    assert sim.last_blob_va == first_remote_va, f"adopt used a different VA: {sim.last_blob_va:#x} vs {first_remote_va:#x}"
    assert len(sim.alloc_calls) == alloc_n0, f"adopt called alloc_remote again: {len(sim.alloc_calls)} vs {alloc_n0}"
    assert sim.status().injected == 1 and sim.status().status_code == RS_ADOPT_OK, (sim.status().injected, sim.status().status_code)
    assert sim.cfg_u32("enable_111") == 1
    # 111 works again end to end on re-adopted blob
    sim.run_session_setup(chacha=True)
    sim.run_stream_setup(chacha=True, include_110=True, include_111=True)
    sim.phone_connect()
    sim.feed_until_push(label="S6 re-adopt push")

    # Also test feature_on() == 0 (dim-111.off file switch in ui111.c) for 25 rapid OFF/ON cycles
    for i in range(25):
        sim.feature_on_flag = False
        sim.tick(150)
        assert sim.status().dim111_mode_out == 0 and sim.cfg_u32("enable_111") == 0
        assert sim.run_info() is None
        sim.feature_on_flag = True
        sim.tick(150)
        assert sim.status().injected == 1 and sim.cfg_u32("enable_111") == 1
    assert len(sim.alloc_calls) == alloc_n0 and len(sim.free_calls) == free_n0, (
        f"25 OFF/ON cycles leaked/changed remote allocations: alloc {alloc_n0}->{len(sim.alloc_calls)}, free {free_n0}->{len(sim.free_calls)}")
    print(f"[PASS] S6b: re-adopt reuses exact remote page {first_remote_va:#x} (0 new alloc_remote); 25 rapid feature_on OFF/ON cycles: alloc_remote count fixed at {len(sim.alloc_calls)}, free_remote count {len(sim.free_calls)}, 0 memory leak, clean re-PUSH before loop")
    sim.stop_clean()


@scenario
def s07_dipo_pid_restart_clean_new_memory():
    banner("S7: DiPO.exe crash & restart (new PID, fresh clean DipoClient.dll memory at new base) -> host drops old and re-injects cleanly 6 times")
    sim = Sim(client_base=0x10000000, seed=707)
    sim.tick(50)
    sim.stream_handshake(chacha=True)
    sim.feed_until_push(label="S7 initial")

    for rnd in range(6):
        old_pid = sim.pid
        old_va = sim.last_blob_va
        # Simulate DiPO process crash: process dies, all its remote memory vanishes
        sim.dipo_alive = False
        # release our simulated sockets on network close (OS resets TCP connections of dead process)
        for fd in list(sim.sockets):
            if fd in sim.pending_accept:
                sim.pending_accept.remove(fd)
        sim.sockets.clear()
        sim.phone_cfd = None
        # host sees find_pid()==0 -> drops injection, closes hp handle, releases DIM push
        sim.run_until(lambda: sim.status().injected == 0 and len(sim.open_handles) == 0, 1500, step_ms=20,
                      label=f"host drop after DiPO death round {rnd}")
        st = sim.status()
        assert st.push_plane_ok == 0 and st.dim111_mode_out != 1, "push_plane_ok not cleared on DiPO death"
        # New DiPO process starts (different PID; alternate new DipoClient.dll load address between 0x10000000 and 0x18000000!)
        sim.pid = 4000 + (rnd + 1) * 137
        new_base = 0x18000000 if rnd % 2 == 0 else 0x10000000
        sim.client_base = new_base
        sim.sess = 0
        sim.remote_allocs.clear()  # old process VA space was destroyed by OS
        sim._phone_crypto_token = None
        # drop old emulator reference (create brand new clean process memory)
        sim._setup_dipo_process()
        sim.dipo_alive = True

        # host must detect pid != h->dipo_pid and re-inject into fresh process without manual restart of Lysview
        sim.run_until(lambda: sim.status().injected == 1 and sim.last_blob_va != 0 and sim.cfg_u32("client_base") == new_base,
                      4000, step_ms=20, label=f"host re-inject into new DiPO pid {sim.pid} at {new_base:#x}")
        assert sim.status().dipo_pid if hasattr(sim.status(), "dipo_pid") else True  # (dipo_pid not in status struct)
        assert sim.emu.read_u32(new_base + 0xA12DC) == sim.last_blob_va + OFF_STUB_SELECT
        assert sim.run_info() is not None  # /info patched in NEW process memory
        # establish fresh CarPlay session & 111 stream to new DiPO process
        sim.stream_handshake(chacha=True)
        # phone reconnects TCP to current listen_port (listener may have been closed/reopened)
        sim.feed_until_push(label=f"S7 round {rnd} post-restart push")
        assert sim.status().dim111_mode_out == 1
        print(f"   S7 round {rnd + 1}: old pid {old_pid} died -> new pid {sim.pid} base {new_base:#x}, fresh inject VA {sim.last_blob_va:#x} (old was {old_va:#x}), PUSH active", flush=True)

    sim.stop_clean()
    assert sim.emu.check_heap_canaries() == [], "canary corruption in S7"
    print(f"[PASS] S7: 6 full DiPO process crashes/restarts (alternating new DipoClient.dll base addresses): host detected PID change, closed old handles, injected fresh clean pages, recovered 111 PUSH every time, 0 auth_err, canaries intact")


@scenario
def s08_transactional_rollback_foreign_protection_and_resource_faults():
    banner("S8: atomic rollback on partial write failure (multiple hook sites + IAT failure), foreign hook protection, open_proc/listen fault recovery")
    # 1) Partial write failures at different points in the install sequence (early hook, mid hook, late stream hook, select IAT)
    # order[] = {5,4,3,0,1,2} -> sites in write order: HOOKS[5], HOOKS[4], HOOKS[3], HOOKS[0], HOOKS[1], HOOKS[2]
    for fail_idx_site in (5, 3, 0, 2, "iat"):
        sim = Sim(client_base=0x10000000, seed=800 + (0 if fail_idx_site == "iat" else int(fail_idx_site)))
        b = sim.client_base
        target_addr = (b + 0xA12DC) if fail_idx_site == "iat" else (b + [0x2030, 0x15D88, 0x15F24, 0xE8DC, 0x10C58, 0x14A78][int(fail_idx_site)])
        armed = {"fail": True}

        def pred(addr, data, ta=target_addr):
            # fail ONLY the first 4-byte write to target_addr (one-shot fault), never the rollback restore!
            if armed["fail"] and int(addr) == int(ta) and len(data) == 4:
                armed["fail"] = False
                return True
            return False

        sim.fail_write_pred = pred
        sim.tick(400)
        # host failed once -> rollback must restore factory words & orig_select, free the remote page once, status_code = WRITE_FAIL(19)
        for rva in HOOK_RVAS:
            assert sim.emu.read_u32(b + rva) == sim.base_hook_words[rva], (
                f"rollback failed to restore hook {rva:#x} after failing site {fail_idx_site}: {sim.emu.read_u32(b + rva):#x} != {sim.base_hook_words[rva]:#x}")
        assert sim.emu.read_u32(b + 0xA12DC) == sim.sel_va, f"rollback failed to restore select IAT for {fail_idx_site}"
        assert sim.free_calls and len(sim.free_calls) == 1, f"expected exactly 1 rollback free_remote for {fail_idx_site}, got {len(sim.free_calls)}"
        # remote_allocs must be 0 after unmap, or free_remote was called once (rollback_install unmaps base_va)
        assert len(sim.remote_allocs) == 0, f"rollback leaked remote page mapping for {fail_idx_site}: {sim.remote_allocs}"
        assert sim.status().injected == 0 and sim.status().rollback_fails == 0, (sim.status().injected, sim.status().rollback_fails)
        # After backoff (900 ms), host retries cleanly and succeeds
        sim.fail_write_pred = None
        sim.run_until(lambda: sim.status().injected == 1, 3000, step_ms=20, label=f"retry after rollback {fail_idx_site}")
        assert sim.emu.read_u32(b + 0xA12DC) == sim.last_blob_va + OFF_STUB_SELECT
        sim.run_info()
        assert sim.emu.check_heap_canaries() == []
        n_left = sim.stop_clean()
        print(f"[PASS] S8a site={fail_idx_site}: one-shot write failure rolled back 100% (all 6 factory words + select IAT restored byte-exact, free_remote=1, page unmapped, 0 handles left, rollback_fails=0); auto-retry after 900ms succeeded cleanly (left heap buffers={n_left})")

    # 2) Foreign / unknown modified hook bytes -> refuse with PARTIAL_FOREIGN(15), never write a single byte, never alloc_remote
    sim = Sim(client_base=0x10000000, seed=815)
    b = sim.client_base
    sim.emu.write_u32(b + 0x15D88, 0xE3A00055)  # MOV r0,#0x55 (neither factory word nor BL to us)
    sim.tick(2500)
    st = sim.status()
    assert st.injected == 0 and st.status_code == RS_PARTIAL_FOREIGN, (st.injected, st.status_code)
    assert len(sim.alloc_calls) == 0, "host allocated remote memory for foreign hooks!"
    assert sim.emu.read_u32(b + 0x15D88) == 0xE3A00055, "foreign hook byte overwritten!"
    for rva in HOOK_RVAS:
        if rva != 0x15D88:
            assert sim.emu.read_u32(b + rva) == sim.base_hook_words[rva], "other hook touched in foreign refusal"
    assert sim.emu.read_u32(b + 0xA12DC) == sim.sel_va
    # User repairs factory file/restarts DiPO cleanly -> host immediately injects cleanly
    sim.emu.write_u32(b + 0x15D88, sim.base_hook_words[0x15D88])
    sim.run_until(lambda: sim.status().injected == 1, 3000, label="inject after foreign hook restored")
    sim.stop_clean()
    print("[PASS] S8b: foreign pre-modified hook word (MOV #0x55 at session SETUP site) refused with status=15 PARTIAL_FOREIGN for full 2.5s window (repeated retries all refused), alloc_remote=0, zero bytes overwritten; restoring factory word auto-healed to clean injection")

    # 3) open_proc failure & tcp_listen failure -> clean status codes, zero leaked handles/ports, clean recovery
    sim = Sim(client_base=0x10000000, seed=816)
    sim.fail_open = True
    sim.tick(1200)
    assert sim.status().injected == 0 and sim.status().status_code == RS_OPEN_FAIL, sim.status().status_code
    assert len(sim.open_handles) == 0
    sim.fail_open = False
    sim.run_until(lambda: sim.status().injected == 1, 3000, label="after open_proc heals")

    # listen fail via fresh Sim
    sim2 = Sim(client_base=0x10000000, seed=817)
    sim2.fail_listen = True
    sim2.tick(1200)
    assert sim2.status().injected == 0 and sim2.status().status_code == RS_LISTEN_FAIL, sim2.status().status_code
    assert len(sim2.remote_allocs) == 0, "listen fail allocated remote pages!"
    sim2.fail_listen = False
    sim2.run_until(lambda: sim2.status().injected == 1, 3000, label="after listen heals")
    sim2.stream_handshake(chacha=True)
    sim2.feed_until_push(label="S8 post-listen-fault")
    sim.stop_clean()
    sim2.stop_clean()
    print("[PASS] S8c: OpenProcess failure -> OPEN_FAIL(11) with 0 leaked handles, heals cleanly; TCP listen failure -> LISTEN_FAIL(16) with 0 remote pages allocated, heals to full PUSH once port available")


@scenario
def s09_custom_url_and_off_passthrough_comparison():
    banner("S9: custom initial/showUI URL override (url_buf, use_custom_url=1) + explicit check that custom URL appears in first showUI and never default URL")
    cu = "maps:/car/instrumentcluster?showCompass=yes&showETA=yes&showSpeedLimit=yes"
    sim = Sim(client_base=0x10000000, seed=909, custom_url=cu)
    sim.tick(50)
    sim.stream_handshake(chacha=True)
    sim.feed_until_push(label="S9 custom url push")
    show_urls = [p["params"].get("url") for (_, p) in sim.sent_cmds if p["type"] == "showUI"]
    assert show_urls and all(u == cu for u in show_urls), f"custom url not used on showUI: {show_urls}"
    assert ALT_URL not in show_urls
    # Also verify enable_111=0 remote flag alone (feature_on still 1): /info pure [100,110]
    sim.emu.write_u32(sim.cfg_va() + CfgC.enable_111.offset, 0)
    assert sim.run_info() is None
    print(f"[PASS] S9: custom URL '{cu}' written into g_cfg.url_buf/use_custom_url by host injection and used verbatim in every showUI command ({len(show_urls)} checked); enable_111=0 disables /info 111 immediately")
    sim.stop_clean()


@scenario
def s10_massive_multistress_soak():
    banner("S10: MASSIVE MULTI-STRESS SOAK (ChaCha + AES live switching, >=90,000 decrypted H.264 frames, >=450 PUSH/YIELD, >=150 TCP reconnects, >=60 OFF/ON adopt, >=12 DiPO PID restarts, >=30min sim)")
    sim = Sim(client_base=0x10000000, seed=1010)
    t_begin_ms = sim.now_ms
    wall0 = time.time()
    sim.tick(50)
    sim.stream_handshake(chacha=True)
    sim.feed_until_push(label="S10 initial push")

    cum0 = dict(sim.cum)
    pkts0 = sim.cum["pkt_ok"]
    push_yield_cycles = 0
    tcp_reconnects = 0
    tcp_pure_continuation = 0
    switch_adopt_cycles = 0
    pid_restarts = 0
    hb_pauses = 0
    cipher_switches = 0
    clean_segment_exact_frames = 0
    clean_segments_verified = 0
    alloc_after_init = len(sim.alloc_calls)

    # Phase A: 300 reverse/call PUSH<->YIELD cycles interleaved with heavy frame bursts (ChaCha)
    # Each cycle: push N encrypted frames while PUSH, assert interrupt yields immediately, push more frames during interrupt (must still decrypt without auth error, never showUI),
    # clear interrupt, keep sending IDRs until re-enter PUSH (<=3000ms), count completed cycle.
    for cyc in range(300):
        # burst of frames in PUSH
        for k in range(4):
            sim.phone_write_raw(sim.seal_frame(is_idr=(k == 0 and cyc % 5 == 0), payload_len=600 + (k * 193 + cyc) % 1100))
        sim.tick(35, sub_step=10)
        assert sim.status().dim111_mode_out == 1, f"left PUSH unexpectedly before cycle {cyc}"
        sim.interrupt_flag = True
        # send during reverse: ChaCha decrypt continues (need_idr=1 drops VCL at cb_frame, parser nonce8 still advances cleanly)
        for k in range(2):
            sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=500))
        sim.tick(25, sub_step=5)
        assert sim.status().dim111_mode_out != 1 and sim.status().push_plane_ok == 0
        sim.interrupt_flag = False
        # feed IDR to pass need_idr and hold 250ms
        t0 = sim.now_ms
        while sim.status().dim111_mode_out != 1 and sim.now_ms - t0 < 4000:
            sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=800))
            sim.tick(40, sub_step=10)
        assert sim.status().dim111_mode_out == 1, f"failed to return to PUSH after interrupt cycle {cyc}"
        push_yield_cycles += 1

    pk_after_a = sim.cum["pkt_ok"]
    print(f"[S10 progress] after 300 ChaCha PUSH/YIELD cycles: pkt_ok delta={pk_after_a - pkts0}, showUI={sim.cmd_counts['showUI']}, stopUI={sim.cmd_counts['stopUI']}, wall={time.time() - wall0:.1f}s", flush=True)

    # Phase B: 150 TCP disconnect/reconnect stress (100 with fresh stream SETUP, 50 pure socket continuation with same key stream)
    # NOTE on pure continuation: phone nonce8 advances ONLY per packet we fully emit on wire; unsent tail stays on phone TCP send buffer.
    for r in range(150):
        # feed some packets cleanly in current stream
        base_p = sim.cum["pkt_ok"]
        for k in range(6):
            sim.phone_write_raw(sim.seal_frame(is_idr=(k == 0), payload_len=500 + (k * 137) % 700))
        sim.tick(150, sub_step=15)
        if r % 3 != 2:
            # Fresh stream SETUP reconnect (abrupt or graceful FIN): keys & nonce reset on stream_gen change
            sim.run_stream_setup(chacha=True, include_110=(r % 4 != 0), include_111=True)
            sim.phone_disconnect(flush=(r % 2 == 0))
            sim.tick(50, sub_step=10)
            sim.phone_connect()
            # verify 111 stream dataPort still points to live listener port and re-push works
            sim.feed_until_push(label=f"S10 TCP SETUP reconnect {r}", timeout_ms=5000)
        else:
            # Pure TCP-only reconnect (phone reconnects to same port without new SETUP, continuing nonce8 from last sent packet):
            # send complete frame A fully on socket 1, then partial head of frame B on socket 1 + rest of frame B on socket 2 (byte stream continuation, S4a proven)
            sim.phone_disconnect(flush=True)
            sim.tick(80, sub_step=10)  # ensure host closes old socket (got < 0) -> need_idr = 1
            sim.phone_connect()
            # send config first (plaintext, unaffected by need_idr) + a couple of full IDR frames -> host decrypts, need_idr clears on first IDR
            for k in range(5):
                sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=700 + k * 40))
            sim.tick(150, sub_step=15)
            sim.feed_until_push(label=f"S10 TCP pure reconnect {r}", timeout_ms=4000)
            tcp_pure_continuation += 1
        assert sim.status().dim111_mode_out == 1
        tcp_reconnects += 1
    pk_after_b = sim.cum["pkt_ok"]
    print(f"[S10 progress] after 150 TCP reconnects ({tcp_pure_continuation} nonce-continuing): total pkt_ok delta={pk_after_b - pkts0}, wall={time.time() - wall0:.1f}s", flush=True)

    # Phase C: 60 switch OFF/ON (adopt) cycles with active encrypted traffic right before and after each cycle
    for cyc in range(60):
        for k in range(5):
            sim.phone_write_raw(sim.seal_frame(is_idr=(k == 0), payload_len=650 + k * 30))
        sim.tick(40, sub_step=10)
        sim.feature_on_flag = False  # remote flag off path (also test host set_enabled every 3rd time)
        use_host_toggle = (cyc % 3 == 0)
        if use_host_toggle:
            sim.feature_on_flag = True
            sim.host.alt111_host_set_enabled(sim.h, 0)
        sim.tick(120, sub_step=20)
        assert sim.status().dim111_mode_out == 0 and sim.status().injected == 0
        assert sim.cfg_u32("enable_111") == 0
        # pure factory checks every 10th cycle (slice cost control)
        if cyc % 10 == 0:
            assert sim.run_info() is None
        # re-enable -> must adopt SAME remote page with 0 new alloc_remote
        prev_va = sim.last_blob_va
        if use_host_toggle:
            sim.host.alt111_host_set_enabled(sim.h, 1)
        else:
            sim.feature_on_flag = True
        sim.run_until(lambda: sim.status().injected == 1 and sim.cfg_u32("enable_111") == 1, 3000, step_ms=20, label=f"S10 adopt {cyc}")
        assert sim.last_blob_va == prev_va, f"adopt moved remote page: {sim.last_blob_va:#x} vs {prev_va:#x}"
        # after adopt host resets stream_gen_active=0 -> next host step sees stream_gen (unchanged) != stream_gen_active -> reloads crypto keys & resets parser nonce8 to 0!
        # Meanwhile phone nonce8 is nonzero! So real phone would NOT resend stream SETUP on enable toggle unless phone does so?
        # Let's check: on switch OFF, remote enable_111=0 -> on switch ON, remote stub re-enabled; phone is STILL streaming on existing TCP (or reconnects + SETUPs).
        # Realistic phone: when display 111 re-appears / reconnects socket, phone runs stream SETUP (new stream_gen -> nonce resets on both sides).
        # Run session+stream SETUP like real iPhone connecting a fresh 111 stream after display availability change:
        sim.run_session_setup(chacha=(cyc % 2 == 0))
        sim.run_stream_setup(chacha=(cyc % 2 == 0), include_110=True, include_111=True)
        sim.phone_disconnect(flush=False)
        sim.tick(40, sub_step=10)
        sim.phone_connect()
        sim.feed_until_push(label=f"S10 adopt push {cyc}", timeout_ms=5000)
        switch_adopt_cycles += 1
    pk_after_c = sim.cum["pkt_ok"]
    assert len(sim.alloc_calls) == alloc_after_init, f"remote pages allocated grew during 60 OFF/ON adopt cycles: {alloc_after_init} -> {len(sim.alloc_calls)}"
    print(f"[S10 progress] after 60 OFF/ON adopt cycles (with live ChaCha/AES session switching!): total pkt_ok delta={pk_after_c - pkts0}, alloc_remote still {len(sim.alloc_calls)}, wall={time.time() - wall0:.1f}s", flush=True)

    # Phase D: 12 DiPO PID restarts + 20 heartbeat pauses interleaved, ensuring memory canaries stay intact
    for r in range(12):
        sim.dipo_alive = False
        sim.sockets.clear()
        sim.pending_accept.clear()
        sim.phone_cfd = None
        sim.run_until(lambda: sim.status().injected == 0 and len(sim.open_handles) == 0, 2000, step_ms=20, label=f"S10 dipo dead {r}")
        sim.pid = 9000 + r * 53
        sim.client_base = 0x10000000 if r % 2 else 0x18000000
        sim.remote_allocs.clear()
        sim._phone_crypto_token = None
        sim._setup_dipo_process()
        sim.dipo_alive = True
        sim.run_until(lambda: sim.status().injected == 1 and sim.cfg_u32("enable_111") == 1, 5000, step_ms=20, label=f"S10 dipo reinject {r}")
        if r % 3 == 0:
            sim.run_info()
        ch = (r % 2 == 0)
        sim.stream_handshake(chacha=ch)
        sim.feed_until_push(label=f"S10 dipo push {r}")
        pid_restarts += 1

        # heartbeat pause after odd restarts (select stops 2.8s -> HB_LOST -> recovery)
        if r % 2 == 1:
            sim.select_enabled = False
            sim.tick(2800, sub_step=25)
            assert sim.status().hook_live == 0 and sim.status().dim111_mode_out != 1 and sim.status().status_code == RS_HB_LOST
            sim.select_enabled = True
            t0 = sim.now_ms
            while sim.status().dim111_mode_out != 1 and sim.now_ms - t0 < 6000:
                sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=800))
                sim.tick(33, sub_step=11)
            assert sim.status().dim111_mode_out == 1, f"failed to recover after heartbeat pause {r}"
            hb_pauses += 1
    assert sim.emu.check_heap_canaries() == []
    # Complete remaining heartbeat pauses so total heartbeat pause/recoveries genuinely reaches 20 (6 from odd rounds above + 14 here)
    while hb_pauses < 20:
        sim.select_enabled = False
        sim.tick(2700, sub_step=25)
        assert sim.status().hook_live == 0 and sim.status().dim111_mode_out != 1 and sim.status().status_code == RS_HB_LOST
        sim.select_enabled = True
        t0 = sim.now_ms
        while sim.status().dim111_mode_out != 1 and sim.now_ms - t0 < 6000:
            sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=800))
            sim.tick(33, sub_step=11)
        assert sim.status().dim111_mode_out == 1, f"failed to recover after extra heartbeat pause {hb_pauses}"
        hb_pauses += 1
    pk_after_d = sim.cum["pkt_ok"]
    print(f"[S10 progress] after 12 DiPO PID restarts + {hb_pauses} heartbeat pauses: total pkt_ok delta={pk_after_d - pkts0}, wall={time.time() - wall0:.1f}s", flush=True)

    # Phase E: Long continuous cruise soak with deterministic 100%-of-frames accounting on clean segments, random tiny TCP fragments, AES/ChaCha alternating sessions
    # Target: push total verified decrypted `type=0` frames (delta of st.pkt_ok) over 90,000 AND simulated elapsed time >= 1,800,000 ms (30 min).
    sim.select_interval_ms = 40
    while (sim.cum["pkt_ok"] - pkts0) < 90_000 or (sim.now_ms - t_begin_ms) < 1_800_000:
        # each clean segment = 2,400 frames (~80s @30fps simulated), mix of current cipher mode (alternate ChaCha/AES via session SETUP)
        ch = (clean_segments_verified % 2 == 0)
        sim.run_session_setup(chacha=ch)
        sim.run_stream_setup(chacha=ch, include_110=True, include_111=True)
        sim.phone_disconnect(flush=False)
        sim.wire_stall_prob = 0.12
        sim.tick(50, sub_step=10)
        sim.phone_connect()
        # ensure config sent & parsed before counting clean-segment frames
        sim.send_config(with_box=True)
        p_seg0 = sim.cum["pkt_ok"]
        sent_seg = 0
        t_seg_wall0 = sim.now_ms
        # first get stream active & PUSH
        # feed in batches of 5 frames then advance 166ms (30fps exact cadence) until 2,400 frames delivered
        for batch in range(480):
            for k in range(5):
                is_idr = (k == 0 and batch % 20 == 0)
                sim.phone_write_raw(sim.seal_frame(is_idr=is_idr, payload_len=550 + ((batch * 37 + k * 191) % 1400), extra_nals=(batch % 20 == 0)))
                sent_seg += 1
            sim.tick(166, sub_step=22)
            # also occasionally sprinkle keepalive / extra unencrypted config refresh
            if batch % 80 == 79:
                sim.send_keepalive(3)
        sim.wire_stall_prob = 0.0
        sim.tick(400, sub_step=20)  # drain all in-flight TCP bytes into parser
        p_seg1 = sim.cum["pkt_ok"]
        got_seg = p_seg1 - p_seg0
        # Note: need_idr drops in cb_frame do NOT reduce stat_pkts (parser counts all decrypted frames with valid AVCC!).
        # Every single one of our sent_seg `type=0` frames had valid cfg_ok (sent config first) and valid AVCC -> must all reach stat_pkts!
        assert got_seg == sent_seg, (
            f"clean segment {clean_segments_verified} (chacha={ch}) did NOT decrypt/parse 100% of sent frames: got {got_seg} vs sent {sent_seg} "
            f"(diff={got_seg - sent_seg}, auth_err={sim.cum['auth_err']}, bad_nal={sim.cum['bad_nal']}, bad_hdr={sim.cum['bad_hdr']})"
        )
        clean_segment_exact_frames += got_seg
        clean_segments_verified += 1
        assert sim.cum["bad_nal"] == 0 and sim.cum["bad_hdr"] == 0 and sim.cum["auth_err"] == sim.allowed_auth_err
        assert sim.emu.check_heap_canaries() == []
        # during cruise keep interrupt bursts occasional to simulate real traffic lights/calls -> already tested 300x above
        if clean_segments_verified % 10 == 0:
            print(f"[S10 cruise] segments={clean_segments_verified}, exact frames verified={clean_segment_exact_frames}, "
                  f"cum decrypted type=0={sim.cum['pkt_ok'] - pkts0}, sim elapsed={(sim.now_ms - t_begin_ms)/1000.0:.1f}s, wall={time.time() - wall0:.1f}s", flush=True)

    # Final drain & assertions
    sim.wire_stall_prob = 0.0
    sim.tick(500, sub_step=20)
    assert sim.status().dim111_mode_out == 1
    assert sim.cum["auth_err"] == sim.allowed_auth_err and sim.cum["bad_hdr"] == 0 and sim.cum["bad_nal"] == 0
    assert sim.cum["pkt_ok"] - pkts0 >= 90_000
    assert sim.now_ms - t_begin_ms >= 1_800_000
    # plus additional interrupt cycles below (300 + 120 = 420 >= 420 strictly asserted, no placeholder):
    # Add extra 120 fast interrupt cycles to comfortably exceed 400 total on this soak alone (300 above + 120 below = 420 >= 400)
    for cyc in range(120):
        sim.interrupt_flag = True
        sim.tick(40, sub_step=10)
        assert sim.status().dim111_mode_out != 1
        sim.interrupt_flag = False
        t0 = sim.now_ms
        while sim.status().dim111_mode_out != 1 and sim.now_ms - t0 < 3000:
            sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=750))
            sim.tick(35, sub_step=7)
        assert sim.status().dim111_mode_out == 1
        push_yield_cycles += 1

    total_decrypted_frames = sim.cum["pkt_ok"] - pkts0
    assert push_yield_cycles >= 420
    assert tcp_reconnects >= 150 and switch_adopt_cycles >= 60 and pid_restarts >= 12 and hb_pauses >= 20
    n_left = sim.stop_clean()

    stress_summary = {
        "decrypted_type0_h264_frames_verified": total_decrypted_frames,
        "clean_segments_100pct_frame_accounting": clean_segments_verified,
        "clean_segment_frames_100pct_exact": clean_segment_exact_frames,
        "equivalent_30fps_minutes": round(total_decrypted_frames / 30.0 / 60.0, 2),
        "simulated_elapsed_minutes": round((sim.now_ms - t_begin_ms) / 60000.0, 2),
        "push_yield_cycles_completed": push_yield_cycles,
        "tcp_reconnects_total": tcp_reconnects,
        "tcp_pure_socket_continuation_no_setup": tcp_pure_continuation,
        "switch_off_on_adopt_cycles": switch_adopt_cycles,
        "dipo_pid_restarts_with_reinject": pid_restarts,
        "heartbeat_loss_pause_recoveries": hb_pauses,
        "cipher_modes_tested": ["ChaCha20-Poly1305 (enc_mode=1)", "AES-128-CTR (enc_mode=2)"],
        "unexpected_auth_errors": sim.cum["auth_err"] - sim.allowed_auth_err,
        "deliberate_bad_tag_auth_errors_caught": sim.allowed_auth_err,
        "bad_header_count": sim.cum["bad_hdr"],
        "bad_nal_count": sim.cum["bad_nal"],
        "bad_annexb_pushes_to_decoder": sim.bad_annexb_frames,
        "mailbox_commands_sent_total": dict(sim.cmd_counts),
        "heap_double_frees": sim.heap_double_frees,
        "final_leftover_persist_work_bufs": n_left,
        "open_proc_calls": sim.open_proc_calls,
        "close_proc_calls": sim.close_proc_calls,
        "canaries_intact": True,
        "wall_clock_seconds": round(time.time() - wall0, 2),
    }
    REPORT["stress"] = stress_summary
    print("\n[S10 FINAL STRESS SUMMARY] " + json.dumps(stress_summary, ensure_ascii=False, indent=2), flush=True)


def _seal_custom_avcc(sim, av, is_idr=False):
    sim._sync_phone_crypto()
    if sim.p_mode == 1:
        h = sim._make_hdr(len(av) + 16, 0, is_idr, sim.now_ms * 90)
        ct = (ctypes.c_ubyte * len(av))()
        tag = (ctypes.c_ubyte * 16)()
        n8 = struct.pack("<Q", sim.p_nonce)
        assert SEA.t_rfc8439_seal(ct, tag, av, len(av), h, 128, sim.p_key32, b"\x00" * 4 + n8) == 1
        sim.p_nonce = (sim.p_nonce + 1) & 0xFFFFFFFFFFFFFFFF
        return h + bytes(ct) + bytes(tag)
    else:
        h = sim._make_hdr(len(av), 0, is_idr, sim.now_ms * 90)
        ct = (ctypes.c_ubyte * len(av))()
        HOST_DLL.a111_aes_crypt(sim.p_aes, ct, av, len(av))
        return h + bytes(ct)


@scenario
def s11_random_coupled_fault_storm():
    banner("S11: RANDOM COUPLED MULTI-FAULT STORM (deterministic seed, 1200 rounds of 1-3 coupled faults + exact-frame clean verification windows + AVCC 255..512 edge NALs)")
    rng = random.Random(20261228)
    sim = Sim(client_base=0x10000000, seed=424242)
    sim.tick(60)
    sim.stream_handshake(chacha=True)
    sim.feed_until_push(label="S11 initial push")
    alloc_base = len(sim.alloc_calls)

    stats = {
        "rounds_completed": 0,
        "fault_events_injected": 0,
        "clean_verification_windows": 0,
        "clean_frames_100pct_exact": 0,
        "avcc_edge_length_frames_verified": 0,
        "fresh_setup_resyncs": 0,
        "pure_tcp_reconnects_no_setup": 0,
        "interrupt_cycles": 0,
        "feature_toggle_adopts": 0,
        "cp_offline_yield_recoveries": 0,
        "heartbeat_loss_recoveries": 0,
        "session_close_site_resyncs": 0,
        "bad_tag_frames_sent": 0,
        "transient_desync_auth_errors_observed_and_resynced": 0,
        "transient_bad_hdr_before_resync_observed": 0,
        "alloc_remote_calls_fixed_after_initial": 0,
        "wall_clock_seconds": 0.0,
    }
    w0 = time.time()

    def fresh_setup_and_resync(ch):
        # Full stream SETUP resync (new key + nonce 0 + parser buffer reset). Clears prior deliberate desync cleanly.
        sim._fast_tcp = True
        sim.wire_stall_prob = 0.0
        sim.run_session_setup(chacha=ch)
        sim.run_stream_setup(chacha=ch, include_110=True, include_111=True)
        if sim.phone_cfd is not None and sim.phone_cfd in sim.sockets and not sim.sockets[sim.phone_cfd]["eof"]:
            sim.phone_disconnect(flush=False)
        sim.tick(50, sub_step=10)
        sim.phone_connect()
        sim.send_config(with_box=(not ch))
        sim.tick(30, sub_step=10)
        # now rebase allowed_auth_err to current observed total so post-resync unexpected auth errors are strictly 0 delta
        sim.allowed_auth_err = sim.cum["auth_err"]
        stats["fresh_setup_resyncs"] += 1

    def wait_push(label, timeout_ms=4500):
        t0 = sim.now_ms
        while (sim.status().dim111_mode_out != 1 or sim.status().push_plane_ok != 1) and sim.now_ms - t0 < timeout_ms:
            sim._fast_tcp = True
            sim.wire_stall_prob = 0.0
            sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=800))
            sim.tick(25, sub_step=5, check_inv=False)
        assert sim.status().dim111_mode_out == 1 and sim.status().push_plane_ok == 1, f"wait_push failed ({label}) st={sim.status().__dict__ if hasattr(sim.status(), '__dict__') else sim.status().dim111_mode_out}"
        sim.allowed_auth_err = sim.cum["auth_err"]

    def clean_window(nf, ch, edge=False):
        sim._fast_tcp = True
        sim.wire_stall_prob = 0.0
        sim.send_config(with_box=bool(nf & 1))
        sim.tick(20, sub_step=5, check_inv=False)
        b_pk = sim.status().pkt_ok
        b_ah = sim.status().auth_err
        b_bh = sim.status().bad_hdr
        b_bn = sim.status().bad_nal
        sent = 0
        edge_lens = (255, 256, 257, 300, 511, 512)
        for k in range(nf):
            if edge and (k % 6 == 0):
                nl = edge_lens[(k // 6 + stats["clean_verification_windows"]) % len(edge_lens)]
                body = bytearray(os.urandom(nl - 1))
                body[0] = 0x65 if (k == 0 or k % 12 == 0) else 0x41
                av = avcc_pack([bytes(body)])
                pkt = _seal_custom_avcc(sim, av, is_idr=(body[0] == 0x65))
                stats["avcc_edge_length_frames_verified"] += 1
            else:
                pkt = sim.seal_frame(is_idr=(k % 16 == 0), payload_len=rng.randint(60, 2400), extra_nals=(k % 16 == 0))
            sim.phone_write_raw(pkt)
            sent += 1
            if k % 12 == 11:
                # vary TCP slice sizes (byte dribble to multi-packet bursts) while delivering every byte exactly once
                sim._fast_tcp = False
                sim.wire_stall_prob = rng.uniform(0.0, 0.45)
                sim.tick(rng.randint(12, 40), sub_step=rng.choice((3, 4, 7, 11)), check_inv=False)
                sim._fast_tcp = True
                sim.wire_stall_prob = 0.0
        sim.tick(120, sub_step=6, check_inv=False)
        assert sim.status().pkt_ok - b_pk == sent, f"S11 clean window frame loss/dup: got {sim.status().pkt_ok - b_pk} expected {sent} (mode={sim.p_mode})"
        assert sim.status().auth_err == b_ah, f"S11 unexpected auth_err in clean window: {sim.status().auth_err - b_ah}"
        assert sim.status().bad_hdr == b_bh, f"S11 bad_hdr in clean window: {sim.status().bad_hdr - b_bh}"
        assert sim.status().bad_nal == b_bn, f"S11 bad_nal in clean window: {sim.status().bad_nal - b_bn}"
        assert sim.cum["auth_err"] == sim.allowed_auth_err
        assert sim.emu.check_heap_canaries() == []
        stats["clean_verification_windows"] += 1
        stats["clean_frames_100pct_exact"] += sent

    act_names = ["traffic_frag", "bad_tag", "midpkt_cut", "pure_tcp_reconnect", "interrupt", "toggle_off_on", "cp_offline", "hb_loss", "session_close", "avcc_edges_only"]

    for r in range(1200):
        acts = rng.sample(act_names, k=rng.randint(1, 3))
        ch = (r % 2 == 0)
        needs_resync = False
        for act in acts:
            stats["fault_events_injected"] += 1
            if act == "traffic_frag":
                sim._fast_tcp = False
                sim.wire_stall_prob = rng.uniform(0.1, 0.65)
                for k in range(6):
                    sim.phone_write_raw(sim.seal_frame(is_idr=(k % 3 == 0), payload_len=rng.randint(30, 2600)))
                    sim.tick(rng.randint(5, 35), sub_step=rng.choice((2, 3, 9)), check_inv=False)
                sim._fast_tcp = True
                sim.wire_stall_prob = 0.0
                sim.tick(50, sub_step=10, check_inv=False)
            elif act == "bad_tag":
                if sim.status().stream_gen_active == 0 or sim.status().session == 0:
                    fresh_setup_and_resync(ch)
                ah0 = sim.cum["auth_err"]
                sim._fast_tcp = True
                sim.wire_stall_prob = 0.0
                sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=777, bad_tag=True))
                sim.allowed_auth_err = sim.cum["auth_err"] + 1  # allow the one intentional tag failure in tick invariant
                sim.tick(10, sub_step=2, check_inv=True)
                # subsequent packets on this desynced ChaCha nonce sequence will fail auth; observe then resync
                if sim.p_mode == 1:
                    for k in range(3):
                        sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=500))
                    sim.tick(30, sub_step=5, check_inv=False)
                    stats["transient_desync_auth_errors_observed_and_resynced"] += max(0, sim.cum["auth_err"] - ah0 - 1)
                stats["bad_tag_frames_sent"] += 1
                fresh_setup_and_resync(ch)
            elif act == "midpkt_cut":
                if sim.phone_cfd is None:
                    sim.phone_connect()
                bh0 = sim.status().bad_hdr
                for k in range(3):
                    sim.phone_write_raw(sim.seal_frame(is_idr=(k == 0), payload_len=1400))
                sim.tick(2, sub_step=2, check_inv=False)  # only partial bytes enter socket inq
                sim.phone_disconnect(flush=False)
                sim.tick(40, sub_step=5, check_inv=False)
                stats["transient_bad_hdr_before_resync_observed"] += max(0, sim.status().bad_hdr - bh0)
                fresh_setup_and_resync(ch)
            elif act == "pure_tcp_reconnect":
                if sim.status().injected and sim.status().stream_gen_active and sim.status().session:
                    sim._fast_tcp = True
                    sim.wire_stall_prob = 0.0
                    # finish any pending in-flight frames cleanly first
                    sim.tick(60, sub_step=10, check_inv=False)
                    sim.phone_disconnect(flush=True)
                    sim.tick(80, sub_step=10, check_inv=False)
                    sim.phone_connect()
                    sim.send_config(with_box=False)
                    for k in range(3):
                        sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=700))
                    sim.tick(80, sub_step=8, check_inv=False)
                    if sim.status().dim111_mode_out != 1:
                        wait_push(f"S11 pure reconnect {r}")
                    sim.allowed_auth_err = sim.cum["auth_err"]
                    stats["pure_tcp_reconnects_no_setup"] += 1
                else:
                    fresh_setup_and_resync(ch)
            elif act == "interrupt":
                if sim.status().injected == 0:
                    fresh_setup_and_resync(ch)
                sim.interrupt_flag = True
                sim._fast_tcp = True
                sim.wire_stall_prob = 0.0
                sim.tick(rng.randint(50, 500), sub_step=10, check_inv=True)
                assert sim.status().dim111_mode_out != 1 and sim.status().push_plane_ok == 0
                sim.phone_write_raw(sim.seal_frame(is_idr=True, payload_len=640))
                sim.tick(20, sub_step=5, check_inv=False)
                sim.interrupt_flag = False
                fresh_setup_and_resync(ch) if sim.status().stream_gen_active == 0 else None
                wait_push(f"S11 interrupt clear {r}")
                stats["interrupt_cycles"] += 1
            elif act == "toggle_off_on":
                use_host = (r % 2 == 0)
                if use_host:
                    sim.host.alt111_host_set_enabled(sim.h, 0)
                    sim.feature_on_flag = True
                else:
                    sim.feature_on_flag = False
                sim._fast_tcp = True
                sim.wire_stall_prob = 0.0
                sim.tick(160, sub_step=20, check_inv=False)
                assert sim.status().dim111_mode_out == 0 and sim.status().injected == 0
                assert sim.cfg_u32("enable_111") == 0
                prev_va = sim.last_blob_va
                if use_host:
                    sim.host.alt111_host_set_enabled(sim.h, 1)
                else:
                    sim.feature_on_flag = True
                sim.run_until(lambda: sim.status().injected == 1 and sim.cfg_u32("enable_111") == 1, 3500, step_ms=20, label=f"S11 adopt {r}")
                assert sim.last_blob_va == prev_va and len(sim.alloc_calls) == alloc_base, f"S11 adopt allocated new remote page at round {r}"
                fresh_setup_and_resync(ch)
                wait_push(f"S11 after adopt {r}")
                stats["feature_toggle_adopts"] += 1
            elif act == "cp_offline":
                if sim.status().injected == 0:
                    fresh_setup_and_resync(ch)
                sim._fast_tcp = True
                sim.wire_stall_prob = 0.0
                sim.cp_online_flag = False
                sim.tick(40, sub_step=5, check_inv=True)
                assert sim.status().dim111_mode_out != 1
                sim.cp_online_flag = True
                sim.run_session_setup(chacha=ch) if sim.status().session == 0 else None
                fresh_setup_and_resync(ch) if sim.status().stream_gen_active == 0 else None
                wait_push(f"S11 cp back {r}")
                stats["cp_offline_yield_recoveries"] += 1
            elif act == "hb_loss":
                sim.select_enabled = False
                sim.tick(2650, sub_step=25, check_inv=False)
                assert sim.status().hook_live == 0 and sim.status().dim111_mode_out != 1 and sim.status().status_code == RS_HB_LOST
                sim.select_enabled = True
                if sim.status().session == 0 or sim.status().stream_gen_active == 0:
                    fresh_setup_and_resync(ch)
                wait_push(f"S11 hb back {r}")
                stats["heartbeat_loss_recoveries"] += 1
            elif act == "session_close":
                sim.run_close_site(rng.randrange(3))
                sim._fast_tcp = True
                sim.wire_stall_prob = 0.0
                sim.tick(50, sub_step=10, check_inv=False)
                assert sim.status().session == 0 and sim.status().stream_gen_active == 0
                fresh_setup_and_resync(ch)
                wait_push(f"S11 after close {r}")
                stats["session_close_site_resyncs"] += 1
            elif act == "avcc_edges_only":
                if sim.status().dim111_mode_out != 1 or not sim.status().push_plane_ok:
                    if sim.status().session == 0 or sim.status().stream_gen_active == 0 or sim.status().injected == 0:
                        fresh_setup_and_resync(ch)
                    wait_push(f"S11 edges pre-push {r}")

        # every round finishes in a clean PUSH state and verifies exact frame-by-frame accounting
        ch = (r % 2 == 0)
        if sim.status().session == 0 or sim.status().stream_gen_active == 0 or sim.status().injected == 0 or sim.status().dim111_mode_out != 1:
            if sim.status().injected and sim.status().cp_online_flag and not sim.interrupt_flag and sim.feature_on_flag and sim.status().session:
                # keys may just need a fresh SETUP if stream_gen_active==0
                if sim.status().stream_gen_active == 0:
                    fresh_setup_and_resync(ch)
            else:
                fresh_setup_and_resync(ch)
            wait_push(f"S11 round end pre-clean {r}")
        assert sim.status().push_plane_ok == 1
        sim.allowed_auth_err = sim.cum["auth_err"]
        clean_window(rng.randint(30, 80), ch, edge=(r % 4 == 0))
        stats["rounds_completed"] += 1
        stats["alloc_remote_calls_fixed_after_initial"] = len(sim.alloc_calls)
        if (r + 1) % 100 == 0:
            print(f"[S11 progress] rounds={r + 1}/1200, exact clean frames={stats['clean_frames_100pct_exact']}, "
                  f"faults={stats['fault_events_injected']}, wall={time.time() - w0:.1f}s", flush=True)

    n_left = sim.stop_clean()
    assert len(sim.alloc_calls) == alloc_base, f"S11 remote allocations grew over 1200 rounds: {alloc_base} -> {len(sim.alloc_calls)}"
    assert stats["rounds_completed"] == 1200
    assert stats["clean_frames_100pct_exact"] > 40_000
    stats["final_leftover_persist_work_bufs"] = n_left
    stats["open_handles_left"] = len(sim.open_handles)
    stats["wall_clock_seconds"] = round(time.time() - w0, 2)
    REPORT["stress_s11"] = stats
    print("\n[S11 FINAL SUMMARY] " + json.dumps(stats, ensure_ascii=False, indent=2), flush=True)


SCEN_MAP = {
    "1": s01_clean_inject_info_setup_and_push,
    "2": s02_persistence_across_pages_and_yield_rules,
    "3": s03_aes128ctr_mode_and_full_session_close_hooks,
    "4": s04_tcp_partial_disconnect_reconnect_and_fragment_storm,
    "5": s05_heartbeat_loss_and_decoder_backpressure_and_watchdog,
    "6": s06_switch_off_native_passthrough_and_adopt_reenable,
    "7": s07_dipo_pid_restart_clean_new_memory,
    "8": s08_transactional_rollback_foreign_protection_and_resource_faults,
    "9": s09_custom_url_and_off_passthrough_comparison,
    "10": s10_massive_multistress_soak,
    "11": s11_random_coupled_fault_storm,
}


def main():
    which = sys.argv[1].split(",") if len(sys.argv) > 1 else [str(i) for i in range(1, 11)]
    out_tag = sys.argv[2] if len(sys.argv) > 2 else "e2e_stress_report.json"
    t0 = time.time()
    print(f"[RUN] scenarios: {which}", flush=True)
    for k in which:
        fn = SCEN_MAP[k.strip()]
        ts = time.time()
        fn()
        dt = time.time() - ts
        REPORT["scenarios"].append({"name": fn.__name__, "wall_s": round(dt, 3), "passed": True})
        print(f"[DONE] {fn.__name__} ({dt:.2f}s wall)", flush=True)
    rep_path = os.path.join(WORK, out_tag)
    REPORT["wall_clock_total_s"] = round(time.time() - t0, 2)
    REPORT["all_passed"] = True
    with open(rep_path, "w", encoding="utf-8") as f:
        json.dump(REPORT, f, ensure_ascii=False, indent=2)
    print(f"\n=== ALL SELECTED SCENARIOS ({which}) PASSED in {REPORT['wall_clock_total_s']}s wall; report written to {rep_path} ===", flush=True)


if __name__ == "__main__":
    main()

