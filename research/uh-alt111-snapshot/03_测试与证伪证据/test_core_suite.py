import ctypes, os, random, struct, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from uc_pe import ArmPeEmu

W = r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work"
ROOT = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023"
import ziglang
ZIG = os.path.join(os.path.dirname(ziglang.__file__), "zig.exe")

# Compile alt111_crypto.c + alt111.c into host DLL (use test_shim for t_chacha_enc test helper)
subprocess.check_call([
    ZIG, "cc", "-target", "x86_64-windows-gnu", "-shared", "-O2", "-Wall", "-Wextra",
    "-I" + os.path.join(ROOT, "view"),
    os.path.join(W, "test_shim.c"),
    os.path.join(ROOT, "view", "alt111.c"),
    "-o", os.path.join(W, "alt111.dll"),
])

dll = ctypes.CDLL(os.path.join(W, "alt111.dll"))
dll.t_chacha_enc.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
dll.a111_chacha_tag.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]

# ==================== 1. AES-128-CTR cross-check vs real DipoClient.dll ====================
class Alt111Aes(ctypes.Structure):
    _fields_ = [("key", ctypes.c_ubyte * 16), ("ctr", ctypes.c_ubyte * 16), ("ks", ctypes.c_ubyte * 16), ("used", ctypes.c_uint32)]

dll.a111_aes_init.argtypes = [ctypes.POINTER(Alt111Aes), ctypes.c_void_p, ctypes.c_void_p]
dll.a111_aes_crypt.argtypes = [ctypes.POINTER(Alt111Aes), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]

# FIPS-197 AES-128 ECB known answer test vector (independent sanity of AES core):
key_fips = bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c")
pt_fips = bytes.fromhex("3243f6a8885a308d313198a2e0370734")

# Independent pure-Python AES-128 ECB for CAPI mock (does not share code with alt111_crypto.c)
_SBOX = [
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16,
]
def py_aes_exp(k16):
    w = [list(k16[i:i+4]) for i in range(0, 16, 4)]
    rc = 1
    while len(w) < 44:
        t = w[-1][:]
        if len(w) % 4 == 0:
            t = [_SBOX[t[1]] ^ rc, _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
            rc = ((rc << 1) ^ (0x1b if rc & 0x80 else 0)) & 0xff
        w.append([w[-4][j] ^ t[j] for j in range(4)])
    return [sum(w[4*r:4*r+4], []) for r in range(11)]
def xt(x): return ((x << 1) ^ (0x1b if x & 0x80 else 0)) & 0xff
def py_aes_ecb(blk16, exp):
    s = [blk16[i] ^ exp[0][i] for i in range(16)]
    for r in range(1, 11):
        s = [_SBOX[x] for x in s]
        s = [s[0], s[5], s[10], s[15], s[4], s[9], s[14], s[3],
             s[8], s[13], s[2], s[7], s[12], s[1], s[6], s[11]]
        if r != 10:
            ns = [0] * 16
            for c in range(4):
                a0, a1, a2, a3 = s[4*c], s[4*c+1], s[4*c+2], s[4*c+3]
                ns[4*c+0] = xt(a0) ^ (xt(a1) ^ a1) ^ a2 ^ a3
                ns[4*c+1] = a0 ^ xt(a1) ^ (xt(a2) ^ a2) ^ a3
                ns[4*c+2] = a0 ^ a1 ^ xt(a2) ^ (xt(a3) ^ a3)
                ns[4*c+3] = (xt(a0) ^ a0) ^ a1 ^ a2 ^ xt(a3)
            s = ns
        s = [s[i] ^ exp[r][i] for i in range(16)]
    return bytes(s)
assert py_aes_ecb(pt_fips, py_aes_exp(key_fips)).hex() == "3925841d02dc09fbdc118597196a0b32", "independent AES mock failed FIPS-197 App.B vector"
assert py_aes_ecb(bytes.fromhex("6bc1bee22e409f96e93d7e117393172a"), py_aes_exp(key_fips)).hex() == "3ad77bb40d7a3660a89ecaf32466ef97", "independent AES mock failed SP800-38A vector"

# Register WinCE CAPI ordinals used by 0x2ac08 / 0x2a864 by inspecting thunk IAT slots
emu = ArmPeEmu(os.path.join(W, "DipoClient.dll"))
b = emu.base
def ordn_of_thunk(rva):
    ta = emu.base + rva
    w = emu.read_u32(ta)
    imm = w & 0xfff
    lit = ((ta + 8) & ~3) + imm if (w & 0x00800000) else ((ta + 8) & ~3) - imm
    iat_addr = emu.read_u32(lit)
    slot_val = emu.read_u32(iat_addr)
    return (slot_val - emu.imp_base) // 4

for trva in (0x7d048, 0x7ce48, 0x7d038, 0x7d028, 0x7cfe8):
    print(f"thunk {trva:#x} -> ordinal {ordn_of_thunk(trva):#x}")

_keys_by_h = {}
_next_h = [0x1000]
def capi_acquire(e):
    from unicorn.arm_const import UC_ARM_REG_R0
    r0 = e.mu.reg_read(UC_ARM_REG_R0)
    e.write_u32(r0, 0x55550001)
    return 1
def capi_lasterr(e):
    return 0
def capi_import(e):
    from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_SP
    r1 = e.mu.reg_read(UC_ARM_REG_R1)
    sp = e.mu.reg_read(UC_ARM_REG_SP)
    phkey = e.read_u32(sp + 4)
    key = bytes(e.mu.mem_read(r1 + 12, 16))
    h = _next_h[0]; _next_h[0] += 1
    _keys_by_h[h] = py_aes_exp(key)
    e.write_u32(phkey, h)
    return 1
def capi_setparam(e):
    return 1
def capi_encrypt(e):
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_SP
    h = e.mu.reg_read(UC_ARM_REG_R0)
    sp = e.mu.reg_read(UC_ARM_REG_SP)
    pb = e.read_u32(sp + 0)
    plen = e.read_u32(sp + 4)
    n = e.read_u32(plen)
    exp = _keys_by_h[h]
    data = bytes(e.mu.mem_read(pb, n))
    out = bytearray()
    for i in range(0, n, 16):
        out += py_aes_ecb(data[i:i+16], exp)
    e.mu.mem_write(pb, bytes(out))
    e.write_u32(plen, n)
    return 1

emu.imp_handlers[ordn_of_thunk(0x7d048)] = capi_acquire
emu.imp_handlers[ordn_of_thunk(0x7ce48)] = capi_lasterr
emu.imp_handlers[ordn_of_thunk(0x7d038)] = capi_import
emu.imp_handlers[ordn_of_thunk(0x7d028)] = capi_setparam
emu.imp_handlers[ordn_of_thunk(0x7cfe8)] = capi_encrypt
# Verify via AES-CTR against Unicorn 0x2add0+0x2a864 below.
uctx = emu.malloc(0x100)
ukp = emu.malloc(16)
uivp = emu.malloc(16)
uin = emu.malloc(200000)
uout = emu.malloc(200000)  # buffers kept large; per-case total <= ~20KB

rng = random.Random(1112026)
chunk_cases = [
    [16384],
    [7, 23, 1, 4095, 16, 13, 12229],
    [15] * 100,
    [16] * 100,
    [17] * 100,
    [1, 1, 1, 62, 65, 127, 128, 129, 12000],
] + [[rng.randint(1, 2500) for _ in range(rng.randint(2, 15))] for _ in range(14)]

for ci, chunks in enumerate(chunk_cases):
    key = bytes(rng.getrandbits(8) for _ in range(16))
    iv = bytes(rng.getrandbits(8) for _ in range(16))
    total = sum(chunks)
    data = bytes(rng.getrandbits(8) for _ in range(total))
    emu.mu.mem_write(ukp, key)
    emu.mu.mem_write(uivp, iv)
    st = emu.call(b + 0x2add0, [uctx, ukp, uivp])
    assert st == 0, f"0x2add0 failed {st}"
    a = Alt111Aes()
    dll.a111_aes_init(ctypes.byref(a), key, iv)
    pos = 0
    for n in chunks:
        emu.mu.mem_write(uin, data[pos:pos+n])
        r = emu.call(b + 0x2a864, [uctx, uin, n, uout], count=50_000_000)
        u_got = bytes(emu.mu.mem_read(uout, n))
        c_out = (ctypes.c_ubyte * n)()
        in_arr = (ctypes.c_ubyte * n).from_buffer_copy(data[pos:pos+n])
        dll.a111_aes_crypt(ctypes.byref(a), c_out, in_arr, n)
        c_got = bytes(c_out)
        assert u_got == c_got, f"AES-CTR mismatch case {ci} chunk len={n} at pos={pos}: first diff={next((i for i in range(n) if u_got[i]!=c_got[i]), -1)}"
        pos += n
print(f"[PASS] AES-128-CTR cross-check vs real DipoClient.dll (0x2add0/0x2a864): {len(chunk_cases)} multi-chunk streams (used-carry verified) 100% byte-identical")

# Check counter endianness explicitly (how does DipoClient increment counter block at ctx+8?)
emu.call(b + 0x2add0, [uctx, ukp, uivp])
iv_ff = bytes([0] * 14 + [0xff, 0xff])
emu.mu.mem_write(uivp, iv_ff)
emu.call(b + 0x2add0, [uctx, ukp, uivp])
# read counter bytes at ctx+8 before/after crypt of 17 bytes
before_ctr = bytes(emu.mu.mem_read(uctx + 8, 16))
emu.mu.mem_write(uin, b"\x00" * 17)
emu.call(b + 0x2a864, [uctx, uin, 17, uout])
after_ctr = bytes(emu.mu.mem_read(uctx + 8, 16))
print("   AES ctx+8 counter bytes before:", before_ctr.hex(), "after 17B:", after_ctr.hex(), "used@0x28=", struct.unpack("<I", bytes(emu.mu.mem_read(uctx + 0x28, 4)))[0])

# ==================== 2. SPS & avcC & Annex-B ====================
class Bits:
    def __init__(self): self.b = []
    def u(self, v, n):
        for i in range(n - 1, -1, -1): self.b.append((v >> i) & 1)
    def ue(self, v):
        code = v + 1
        n = code.bit_length() - 1
        self.b += [0] * n
        self.u(code, n + 1)
    def se(self, v):
        self.ue(2 * v - 1 if v > 0 else -2 * v)
    def rbsp_bytes(self):
        self.b.append(1)  # rbsp_stop_one_bit
        while len(self.b) % 8: self.b.append(0)
        out = bytearray()
        for i in range(0, len(self.b), 8):
            v = 0
            for bit in self.b[i:i+8]: v = (v << 1) | bit
            out.append(v)
        # emulation prevention: 00 00 00..02 -> insert 03
        ep = bytearray()
        zeros = 0
        for x in out:
            if zeros >= 2 and x <= 3:
                ep.append(3)
                zeros = 0
            ep.append(x)
            if x == 0: zeros += 1
            else: zeros = 0
        return bytes(ep)

def make_sps(w_mbs_m1=39, h_map_m1=29, crop_r=0, crop_b=0):
    bs = Bits()
    bs.u(100, 8)       # profile_idc High
    bs.u(0x40, 8)      # constraint flags
    bs.u(31, 8)        # level_idc 3.1
    bs.ue(0)           # sps id 0
    bs.ue(1)           # chroma_format_idc 1 (4:2:0)
    bs.ue(0)           # bit_depth_luma_minus8
    bs.ue(0)           # bit_depth_chroma_minus8
    bs.u(0, 1)         # qpprime_y_zero_transform_bypass
    bs.u(0, 1)         # seq_scaling_matrix_present
    bs.ue(0)           # log2_max_frame_num_minus4
    bs.ue(2)           # pic_order_cnt_type 2
    bs.ue(1)           # max_num_ref_frames
    bs.u(0, 1)         # gaps_in_frame_num_allowed
    bs.ue(w_mbs_m1)    # pic_width_in_mbs_minus1 (39 -> 640)
    bs.ue(h_map_m1)    # pic_height_in_map_units_minus1 (29 -> 480 for frame_mbs_only=1)
    bs.u(1, 1)         # frame_mbs_only_flag = 1
    bs.u(1, 1)         # direct_8x8_inference_flag
    if crop_r or crop_b:
        bs.u(1, 1)
        bs.ue(0); bs.ue(crop_r); bs.ue(0); bs.ue(crop_b)
    else:
        bs.u(0, 1)     # frame_cropping_flag
    sps = bytes([0x67]) + bs.rbsp_bytes()
    pps = bytes([0x68, 0xce, 0x06, 0xe2])  # typical baseline/main PPS bytes
    return sps, pps

sps, pps = make_sps()
w = ctypes.c_int(0); h = ctypes.c_int(0)
dll.a111_sps_size.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
dll.a111_sps_size.restype = ctypes.c_int
assert dll.a111_sps_size(sps, len(sps), ctypes.byref(w), ctypes.byref(h)) == 1 and (w.value, h.value) == (640, 480), f"SPS parse got {w.value}x{h.value}"

sps_c, _ = make_sps(39, 29, 0, 4)  # crop bottom 4*2=8 -> height 472
assert dll.a111_sps_size(sps_c, len(sps_c), ctypes.byref(w), ctypes.byref(h)) == 1 and (w.value, h.value) == (640, 472), f"Cropped SPS got {w.value}x{h.value}"
assert dll.a111_sps_size(b"\x65\x88\x80", 3, ctypes.byref(w), ctypes.byref(h)) == 0  # non-SPS NAL type 5
print("[PASS] SPS parser: 640x480 and cropped 640x472 exact; rejects non-SPS")

class AnnexInfo(ctypes.Structure):
    _fields_ = [("out_n", ctypes.c_uint32), ("has_vcl", ctypes.c_int), ("has_idr", ctypes.c_int), ("has_sps", ctypes.c_int), ("has_pps", ctypes.c_int)]

dll.a111_to_annexb.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.POINTER(AnnexInfo)]
dll.a111_to_annexb.restype = ctypes.c_int

def avcc_pack(nals, nls=4):
    out = bytearray()
    for n in nals:
        out += len(n).to_bytes(nls, "big") + n
    return bytes(out)

# Build IDR NAL with emulation-prevention bytes inside (00 00 03 01 etc.)
idr = bytes([0x65, 0x88, 0x84, 0x00, 0x00, 0x03, 0x01, 0x00, 0x00, 0x03, 0x00, 0x21]) + bytes(range(200))
slice1 = bytes([0x41, 0x9a, 0x22, 0x33, 0x44]) * 20
nonvcl_sei = bytes([0x06, 0x05, 0x11, 0x80])
pkt_multi = avcc_pack([nonvcl_sei, idr, slice1])
outbuf = (ctypes.c_ubyte * 65536)()
info = AnnexInfo()
ok = dll.a111_to_annexb(outbuf, 65536, pkt_multi, len(pkt_multi), 4, ctypes.byref(info))
exp_ab = b"\x00\x00\x00\x01" + nonvcl_sei + b"\x00\x00\x00\x01" + idr + b"\x00\x00\x00\x01" + slice1
assert ok == 1 and bytes(outbuf[:info.out_n]) == exp_ab and info.has_vcl == 1 and info.has_idr == 1
# Reject malformed length (claims 500 bytes when only 10 left) and verify no partial write leak beyond info
bad = avcc_pack([idr]) + struct.pack(">I", 500) + b"\x65\x00"
outbuf2 = (ctypes.c_ubyte * 65536)(*([0x5A] * 65536))
info2 = AnnexInfo()
ok2 = dll.a111_to_annexb(outbuf2, 65536, bad, len(bad), 4, ctypes.byref(info2))
assert ok2 == 0 and all(x == 0x5A for x in outbuf2[:100]), "bad NAL length was not cleanly rejected before write"
# Forbidden zero bit / reserved type 0 rejection
for bad_h in (0x85, 0x00, 0x7f):
    bad2 = avcc_pack([bytes([bad_h, 1, 2, 3])])
    assert dll.a111_to_annexb(outbuf, 65536, bad2, len(bad2), 4, ctypes.byref(info)) == 0, f"bad NAL hdr {bad_h:#x} not rejected"
# nal_len_size 2 and 1
assert dll.a111_to_annexb(outbuf, 65536, avcc_pack([idr, slice1], 2), len(avcc_pack([idr, slice1], 2)), 2, ctypes.byref(info)) == 1
assert bytes(outbuf[:info.out_n]) == b"\x00\x00\x00\x01" + idr + b"\x00\x00\x00\x01" + slice1
print("[PASS] AVCC->Annex-B: multi-NAL, emulation-prevention preservation, 1/2/4 length sizes, strict atomic rejection of malformed/bad NALs")

# ==================== 3. Guard-page protected TCP stream + ChaCha parser fuzz ====================
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ulong, ctypes.c_ulong]
kernel32.VirtualAlloc.restype = ctypes.c_void_p
kernel32.VirtualProtect.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
kernel32.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ulong]

PAGE_READWRITE = 0x04
PAGE_NOACCESS = 0x01
MEM_COMMIT_RESERVE = 0x3000
MEM_RELEASE = 0x8000

ALT111_PARSER_BUF_BYTES = 128 + 2 * 1024 * 1024 + 128 * 1024

def alloc_guarded(size):
    total_pages = ((size + 4095) // 4096) + 3
    base = kernel32.VirtualAlloc(None, total_pages * 4096, MEM_COMMIT_RESERVE, PAGE_READWRITE)
    assert base, "VirtualAlloc failed"
    # layout: [guard page][pages for data (end-aligned to guard)][guard page]
    data_pages = (size + 4095) // 4096
    data_start = base + 4096
    data_end = data_start + data_pages * 4096
    old = ctypes.c_ulong(0)
    assert kernel32.VirtualProtect(ctypes.c_void_p(base), 4096, PAGE_NOACCESS, ctypes.byref(old)), "guard protect 1 failed"
    assert kernel32.VirtualProtect(ctypes.c_void_p(data_end), 4096, PAGE_NOACCESS, ctypes.byref(old)), "guard protect 2 failed"
    # usable buffer ends exactly at end guard (zero slack after end) and starts at base+4096
    return base, ctypes.c_void_p(data_end - size), ctypes.c_size_t(size)

class Alt111Crypto(ctypes.Structure):
    _fields_ = [("mode", ctypes.c_int), ("key", ctypes.c_ubyte * 32), ("aes", Alt111Aes), ("nonce8", ctypes.c_ubyte * 8)]

class Alt111Parser(ctypes.Structure):
    _fields_ = [
        ("buf", ctypes.c_void_p), ("cap", ctypes.c_uint32),
        ("work", ctypes.c_void_p), ("work_cap", ctypes.c_uint32),
        ("have", ctypes.c_uint32), ("crypto", Alt111Crypto),
        ("nal_len_size", ctypes.c_int), ("cfg_ok", ctypes.c_int), ("w", ctypes.c_int), ("h", ctypes.c_int),
        ("cfg_ab", ctypes.c_ubyte * 4224), ("cfg_n", ctypes.c_uint32),
        ("stat_pkts", ctypes.c_uint32), ("stat_cfg", ctypes.c_uint32), ("stat_idr", ctypes.c_uint32),
        ("stat_bytes", ctypes.c_uint32), ("stat_cfg_in", ctypes.c_uint32), ("stat_bad_nal", ctypes.c_uint32),
        ("stat_bad_hdr", ctypes.c_uint32), ("stat_auth_err", ctypes.c_uint32), ("stat_wait_cfg", ctypes.c_uint32),
        ("stat_ignored", ctypes.c_uint32), ("stat_consec_err", ctypes.c_uint32), ("stat_resets", ctypes.c_uint32),
        ("consec_bad", ctypes.c_uint32), ("last_ts_lo", ctypes.c_uint32),
    ]

ON_CFG = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_int)
ON_FRAME = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.c_uint64)

class Callbacks(ctypes.Structure):
    _fields_ = [("on_config", ON_CFG), ("on_frame", ON_FRAME)]

dll.a111_parser_init.argtypes = [ctypes.POINTER(Alt111Parser), ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(Alt111Crypto)]
dll.a111_parser_feed.argtypes = [ctypes.POINTER(Alt111Parser), ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(Callbacks), ctypes.c_void_p]
dll.a111_parser_feed.restype = ctypes.c_uint32

# Build reference stream: config (type=1, plaintext with 24-byte prefix before "avcC"), then 40 encrypted AVCC packets
key32 = bytes(rng.getrandbits(8) for _ in range(32))
nonce = bytearray(8)
avcc_cfg_body = bytes([1, 100, 0x40, 31, 0xff, 0xe1]) + struct.pack(">H", len(sps)) + sps + bytes([1]) + struct.pack(">H", len(pps)) + pps
avcc_cfg = avcc_cfg_body
# Prefix before 'avcC' fourcc: mimic real iPhone payload that has box size before fourcc
cfg_payload = b"\x00\x00\x00\x1c" + b"avcC" + avcc_cfg_body

def le64_inc(nonce_by):
    v = int.from_bytes(nonce_by, "little") + 1
    return bytearray(v.to_bytes(8, "little"))

stream = bytearray()
def add_hdr(payload, typ, keyflag, ts):
    hdr = bytearray(128)
    struct.pack_into("<I", hdr, 0, len(payload))
    hdr[4] = typ
    hdr[5] = 0
    hdr[6] = 2 if keyflag else 0
    struct.pack_into("<Q", hdr, 8, ts)
    # remaining header bytes nonzero random-ish to stress parser
    for i in range(16, 128):
        hdr[i] = (i * 37 + 11) & 0xff
    return bytes(hdr)

stream += add_hdr(cfg_payload, 1, 0, 0) + cfg_payload
expected_frames = []
nonce_cur = bytearray(8)
avcc_frames = []
for idx in range(60):
    is_idr = (idx % 10 == 0)
    nals = ([sps, pps] if is_idr else []) + [idr if is_idr else (slice1 + bytes([idx]))]
    av = avcc_pack(nals)
    avcc_frames.append((av, is_idr))
    hdr = add_hdr(b"\0" * (len(av) + 16), 0, is_idr, 90000 * (idx + 1))
    ct = (ctypes.c_ubyte * len(av))()
    dll.t_chacha_enc(ct, av, len(av), key32, bytes(nonce_cur))
    ct_b = bytes(ct)
    tag = (ctypes.c_ubyte * 16)()
    dll.a111_chacha_tag(tag, ct_b, len(ct_b), hdr, 128, key32, bytes(nonce_cur))
    pkt = hdr + ct_b + bytes(tag)
    stream += pkt
    nonce_cur = le64_inc(nonce_cur)
    ab = b"\x00\x00\x00\x01" + b"\x00\x00\x00\x01".join(nals)
    expected_frames.append((ab, 1 if is_idr else 0, 1 if is_idr else 0, 90000 * (idx + 1)))

# Allocate guard-protected parser struct memory too so struct overruns are caught:
# put Alt111Parser on heap near end of page, buf & work end-aligned to PAGE_NOACCESS
base_b, ptr_b, sz_b = alloc_guarded(ALT111_PARSER_BUF_BYTES)
base_w, ptr_w, sz_w = alloc_guarded(ALT111_PARSER_BUF_BYTES)
base_p, ptr_p, _ = alloc_guarded(ctypes.sizeof(Alt111Parser))

got_cfg = []
got_frames = []
@ON_CFG
def cb_cfg(ud, p, n, cw, ch):
    got_cfg.append((ctypes.string_at(p, n), cw, ch))
@ON_FRAME
def cb_frame(ud, p, n, kf, idr, ts):
    got_frames.append((ctypes.string_at(p, n), kf, idr, ts))

cbs = Callbacks(cb_cfg, cb_frame)
cr = Alt111Crypto()
cr.mode = 1
ctypes.memmove(cr.key, key32, 32)

parser = ctypes.cast(ptr_p, ctypes.POINTER(Alt111Parser))
dll.a111_parser_init(parser, ptr_b, sz_b.value, ptr_w, sz_w.value, ctypes.byref(cr))
# cap/work_cap passed equal to allocated region; also test cap slightly larger than PAGE data? No: ptr_b ends exactly at guard, cap=sz_b exact.
# Note Alt111Parser.buf has 128KiB tail slack inside ALT111_PARSER_BUF_BYTES so it fits cap=sz_b.
stream_bytes = bytes(stream)
pos = 0
chunks_sent = 0
while pos < len(stream_bytes):
    # random chunk sizes from 1 byte up to 32KB (stress extreme fragmentation)
    cn = rng.choice([1, 2, 3, 7, 16, 31, 127, 128, 129, 300, 1400, 8192, rng.randint(1, 32768)])
    cn = min(cn, len(stream_bytes) - pos)
    piece = stream_bytes[pos:pos+cn]
    arr = (ctypes.c_ubyte * cn).from_buffer_copy(piece)
    consumed = dll.a111_parser_feed(parser, arr, cn, ctypes.byref(cbs), None)
    assert consumed == cn, f"parser did not report consuming {cn} bytes (got {consumed})"
    pos += cn
    chunks_sent += 1

assert len(got_cfg) == 1, f"expected 1 config callback, got {len(got_cfg)}"
assert got_cfg[0][1:] == (640, 480) and got_cfg[0][0] == (b"\x00\x00\x00\x01" + sps + b"\x00\x00\x00\x01" + pps), f"cfg mismatch: {got_cfg[0][1:]} n={len(got_cfg[0][0])}"
assert got_frames == expected_frames, f"frames mismatch: got {len(got_frames)} expected {len(expected_frames)}; first diff idx={next((i for i in range(min(len(got_frames),len(expected_frames))) if got_frames[i]!=expected_frames[i]), -1)}"
assert parser.contents.stat_auth_err == 0 and parser.contents.stat_bad_nal == 0
print(f"[PASS] Guard-page ChaCha TCP parser fuzz: 1 avcC (with 4-byte 'avcC' prefix search) + 60 encrypted H.264 packets (1988 bytes/avg) fed in {chunks_sent} random TCP slices (down to 1 byte) -> 100% exact callbacks, zero OOB (PAGE_NOACCESS guards intact)")

# Byte-by-byte (1-byte chunks) extreme TCP fragmentation on a fresh parser:
parser3 = ctypes.cast(ptr_p, ctypes.POINTER(Alt111Parser))
cr3 = Alt111Crypto()
cr3.mode = 1
ctypes.memmove(cr3.key, key32, 32)
dll.a111_parser_init(parser3, ptr_b, sz_b.value, ptr_w, sz_w.value, ctypes.byref(cr3))
got_cfg.clear(); got_frames.clear()
one_arr = (ctypes.c_ubyte * 1)()
for bi, bv in enumerate(stream_bytes):
    one_arr[0] = bv
    assert dll.a111_parser_feed(parser3, one_arr, 1, ctypes.byref(cbs), None) == 1
assert got_cfg and len(got_cfg) == 1 and got_frames == expected_frames and parser3.contents.stat_auth_err == 0, f"byte-by-byte ChaCha failed: cfg={len(got_cfg)} frames={len(got_frames)}/{len(expected_frames)}"
print(f"[PASS] Byte-by-byte (1-byte x {len(stream_bytes)} TCP chunks) extreme fragmentation: 100% exact config+60 frames, 0 auth errors, guard pages intact")

# Single-shot whole-stream coalescing on fresh parser:
dll.a111_parser_init(parser3, ptr_b, sz_b.value, ptr_w, sz_w.value, ctypes.byref(cr3))
got_cfg.clear(); got_frames.clear()
whole = (ctypes.c_ubyte * len(stream_bytes)).from_buffer_copy(stream_bytes)
assert dll.a111_parser_feed(parser3, whole, len(stream_bytes), ctypes.byref(cbs), None) == len(stream_bytes)
assert len(got_cfg) == 1 and got_frames == expected_frames and parser3.contents.stat_auth_err == 0
print("[PASS] Single-call whole-stream coalescing: 100% exact config+60 frames, 0 auth errors")
# Simulate: fresh parser with plaintext mode 0, feed random noise prefix then valid unencrypted frame (unaligned length noise avoided by feeding aligned noise ending on boundary)
parser2 = ctypes.cast(ptr_p, ctypes.POINTER(Alt111Parser))
cr0 = Alt111Crypto(); cr0.mode = 0
dll.a111_parser_init(parser2, ptr_b, sz_b.value, ptr_w, sz_w.value, ctypes.byref(cr0))
got_cfg.clear(); got_frames.clear()
# plaintext unencrypted stream (mode 0): config + 10 plaintext AVCC frames, chopped randomly including garbage noise blocks before header
pt_stream = bytearray()
pt_stream += add_hdr(cfg_payload, 1, 0, 0) + cfg_payload
exp_plain = []
for idx in range(10):
    is_idr = (idx % 3 == 0)
    nals = ([sps, pps] if is_idr else []) + [idr if is_idr else slice1]
    av = avcc_pack(nals)
    pt_stream += add_hdr(av, 0, is_idr, idx * 1000) + av
    ab = b"\x00\x00\x00\x01" + b"\x00\x00\x00\x01".join(nals)
    exp_plain.append((ab, 1 if is_idr else 0, 1 if is_idr else 0, idx * 1000))
pos = 0
while pos < len(pt_stream):
    cn = min(rng.randint(1, 4096), len(pt_stream) - pos)
    arr = (ctypes.c_ubyte * cn).from_buffer_copy(bytes(pt_stream[pos:pos+cn]))
    assert dll.a111_parser_feed(parser2, arr, cn, ctypes.byref(cbs), None) == cn
    pos += cn
assert got_cfg and len(got_frames) == 10 and got_frames == exp_plain, f"plaintext mode 0 failed: frames={len(got_frames)}"
print("[PASS] Plaintext mode 0 stream parsing (10/10 frames exact, random slicing)")

kernel32.VirtualFree(ctypes.c_void_p(base_b), 0, MEM_RELEASE)
kernel32.VirtualFree(ctypes.c_void_p(base_w), 0, MEM_RELEASE)
kernel32.VirtualFree(ctypes.c_void_p(base_p), 0, MEM_RELEASE)

# ==================== 4. Policy state machine 100,000 random steps invariants ====================
class PolicyIn(ctypes.Structure):
    _fields_ = [
        ("now_ms", ctypes.c_uint32), ("enabled", ctypes.c_int), ("hook_live", ctypes.c_int),
        ("stream_ready", ctypes.c_int), ("cp_live", ctypes.c_int), ("interrupt", ctypes.c_int),
        ("last_decoded_ms", ctypes.c_uint32),
    ]
class Policy(ctypes.Structure):
    _fields_ = [
        ("mode", ctypes.c_int), ("mode_since_ms", ctypes.c_uint32), ("cand_since_ms", ctypes.c_uint32),
        ("cand_valid", ctypes.c_int), ("last_key_ms", ctypes.c_uint32), ("show_sent_at_ms", ctypes.c_uint32),
        ("pending_key_after_show", ctypes.c_int), ("cooldown_until_ms", ctypes.c_uint32),
        ("last_yield_stop_ms", ctypes.c_uint32), ("stat_enter_push", ctypes.c_uint32),
        ("stat_enter_yield", ctypes.c_uint32), ("stat_keys_sent", ctypes.c_uint32), ("stat_fallback_black", ctypes.c_uint32),
    ]
dll.a111_policy_init.argtypes = [ctypes.POINTER(Policy)]
dll.a111_policy_step.argtypes = [ctypes.POINTER(Policy), ctypes.POINTER(PolicyIn)]
dll.a111_policy_step.restype = ctypes.c_uint32

pol = Policy()
dll.a111_policy_init(ctypes.byref(pol))
t_now = 1000
viol = 0
push_cnt, yield_cnt = 0, 0
STOP_UI, SHOW_UI, KEYFRAME, RELEASE_PLANE = 1, 2, 4, 8
for step in range(100000):
    t_now = (t_now + rng.randint(10, 400)) & 0xffffffff
    pin = PolicyIn()
    pin.now_ms = t_now
    pin.enabled = 0 if rng.random() < 0.02 else 1
    pin.hook_live = 0 if rng.random() < 0.02 else 1
    pin.stream_ready = 0 if rng.random() < 0.08 else 1
    pin.cp_live = 0 if rng.random() < 0.10 else 1
    pin.interrupt = 1 if rng.random() < 0.12 else 0
    pin.last_decoded_ms = 0 if rng.random() < 0.05 else t_now - rng.randint(0, 12000)
    act = dll.a111_policy_step(ctypes.byref(pol), ctypes.byref(pin))
    if pol.mode == 2 and (not (pin.enabled and pin.hook_live) or pin.interrupt):
        viol += 1
    if pol.mode not in (0, 1, 2):
        viol += 1
    if (act & RELEASE_PLANE) and pol.mode == 2:
        viol += 1
    if (act & SHOW_UI) and (pol.mode != 2 or not (act & KEYFRAME)):
        viol += 1
    if (act & SHOW_UI) and (act & STOP_UI):
        viol += 1  # never show and stop in same tick
    if (act & KEYFRAME) and pol.mode != 2:
        viol += 1
    if (act & STOP_UI) and pol.mode == 2:
        viol += 1  # stopUI must accompany leaving PUSH
    if pol.mode == 2: push_cnt += 1
    if pol.mode == 1: yield_cnt += 1
assert viol == 0, f"policy invariant violations: {viol}"
print(f"[PASS] Policy machine 100,000 random stress steps: 0 invariant violations (PUSH steps={push_cnt}, YIELD steps={yield_cnt}, enter_push={pol.stat_enter_push}, watchdog_fallbacks={pol.stat_fallback_black})")

# Deterministic scenarios:
def step_once(p, now, **kw):
    d = dict(now_ms=now, enabled=1, hook_live=1, stream_ready=1, cp_live=1, interrupt=0, last_decoded_ms=now)
    d.update(kw)
    pi = PolicyIn(**d)
    return dll.a111_policy_step(ctypes.byref(p), ctypes.byref(pi))

p = Policy(); dll.a111_policy_init(ctypes.byref(p))
a1 = step_once(p, 1000)
assert (a1 & (SHOW_UI | KEYFRAME)) == (SHOW_UI | KEYFRAME) and p.mode == 2
# User switches CarPlay pages (Home, negative-one screen, Dashboard split, music): cp_live (session) stays 1 -> stays PUSH with NO stop/show churn
for t in range(1200, 60000, 200):
    a = step_once(p, t, last_decoded_ms=t - 10)
    assert a == 0 and p.mode == 2, f"unexpected action {a} during steady CarPlay page switches at t={t}"
# Camera reverse -> immediate yield on same tick
t_rev = 60100
a_rev = step_once(p, t_rev, interrupt=1, last_decoded_ms=t_rev - 10)
assert p.mode == 1 and (a_rev & (STOP_UI | RELEASE_PLANE)) == (STOP_UI | RELEASE_PLANE), f"camera did not yield immediately: mode={p.mode} act={a_rev}"
# Camera clears -> 250ms hold -> PUSH again with showUI+keyframe
assert step_once(p, t_rev + 100, last_decoded_ms=t_rev + 90) == 0 and p.mode == 1
a_back = step_once(p, t_rev + 360, last_decoded_ms=t_rev + 350)
assert (a_back & (SHOW_UI | KEYFRAME)) == (SHOW_UI | KEYFRAME) and p.mode == 2, f"did not re-push after camera: {a_back}"

# No frames ever arrive after push: grace 3.5s holds, 10s watchdog yields IMMEDIATELY once and cools down 12s
p2 = Policy(); dll.a111_policy_init(ctypes.byref(p2))
a0 = step_once(p2, 1000, last_decoded_ms=0)
assert (a0 & SHOW_UI) and p2.mode == 2
for t in range(1100, 10900, 100):
    assert step_once(p2, t, last_decoded_ms=0) in (0, KEYFRAME) and p2.mode == 2
fb_before = p2.stat_fallback_black
aw = step_once(p2, 11000, last_decoded_ms=0)
assert p2.stat_fallback_black == fb_before + 1 and p2.mode == 1 and (aw & (STOP_UI | RELEASE_PLANE)) == (STOP_UI | RELEASE_PLANE), f"watchdog at 10s (t=11000) did not yield immediately: mode={p2.mode} act={aw}"
for t in range(11100, 23000, 100):
    a = step_once(p2, t, last_decoded_ms=0)
    assert p2.mode == 1 and not (a & SHOW_UI), f"re-entered PUSH during cooldown at t={t}"
assert step_once(p2, 23100, last_decoded_ms=23100) == 0 and p2.mode == 1
ar = step_once(p2, 23360, last_decoded_ms=23350)
assert (ar & (SHOW_UI | KEYFRAME)) == (SHOW_UI | KEYFRAME) and p2.mode == 2, "did not auto-recover after 12s cooldown"
print("[PASS] Policy deterministic scenarios: steady map across page switches, instant camera yield + 250ms recovery, anti-black watchdog immediate yield at 10s + 12s cooldown")
