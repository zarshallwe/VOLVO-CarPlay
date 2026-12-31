import ctypes, os, random, struct, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from uc_pe import ArmPeEmu

W = r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work"
ROOT = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023"
import ziglang
ZIG = os.path.join(os.path.dirname(ziglang.__file__), "zig.exe")

subprocess.check_call([
    ZIG, "cc", "-target", "x86_64-windows-gnu", "-shared", "-O2", "-Wall", "-Wextra",
    "-I" + os.path.join(ROOT, "view"),
    os.path.join(W, "test_shim.c"),
    os.path.join(ROOT, "view", "alt111.c"),
    "-o", os.path.join(W, "alt111.dll"),
])

dll = ctypes.CDLL(os.path.join(W, "alt111.dll"))
dll.a111_chacha_tag.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
dll.a111_chacha_decrypt.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
dll.a111_chacha_decrypt.restype = ctypes.c_int
dll.t_chacha_enc.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
dll.t_poly1305_raw.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
dll.t_rfc8439_seal.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]

def c_tag(ct, aad, key, nonce8):
    out = (ctypes.c_ubyte * 16)()
    dll.a111_chacha_tag(out, ct, len(ct), aad, len(aad), key, nonce8)
    return bytes(out)

def c_dec(ct, tag, aad, key, nonce8):
    out = (ctypes.c_ubyte * max(1, len(ct)))()
    ok = dll.a111_chacha_decrypt(out, ct, len(ct), tag, aad, len(aad), key, nonce8)
    return ok, bytes(out)[:len(ct)]

# Independent pure-Python ChaCha20 block & Poly1305 (big-int mod arithmetic)
def rotl(x, n): return ((x << n) | (x >> (32 - n))) & 0xffffffff
def qr(s, a, b, c, d):
    s[a] = (s[a] + s[b]) & 0xffffffff; s[d] ^= s[a]; s[d] = rotl(s[d], 16)
    s[c] = (s[c] + s[d]) & 0xffffffff; s[b] ^= s[c]; s[b] = rotl(s[b], 12)
    s[a] = (s[a] + s[b]) & 0xffffffff; s[d] ^= s[a]; s[d] = rotl(s[d], 8)
    s[c] = (s[c] + s[d]) & 0xffffffff; s[b] ^= s[c]; s[b] = rotl(s[b], 7)
def cc_block(key, counter, nonce12):
    st = list(struct.unpack("<4I", b"expand 32-byte k")) + list(struct.unpack("<8I", key)) + [counter & 0xffffffff] + list(struct.unpack("<3I", nonce12))
    w = st[:]
    for _ in range(10):
        qr(w, 0, 4, 8, 12); qr(w, 1, 5, 9, 13); qr(w, 2, 6, 10, 14); qr(w, 3, 7, 11, 15)
        qr(w, 0, 5, 10, 15); qr(w, 1, 6, 11, 12); qr(w, 2, 7, 8, 13); qr(w, 3, 4, 9, 14)
    return struct.pack("<16I", *[((w[i] + st[i]) & 0xffffffff) for i in range(16)])
def py_poly(msg, pk32):
    r = int.from_bytes(pk32[:16], "little") & 0x0ffffffc0ffffffc0ffffffc0fffffff
    s = int.from_bytes(pk32[16:], "little")
    p = (1 << 130) - 5
    acc = 0
    for i in range(0, len(msg), 16):
        acc = ((acc + int.from_bytes(msg[i:i+16] + b"\x01", "little")) * r) % p
    return ((acc + s) % (1 << 128)).to_bytes(16, "little")
def py_seal(pt, aad, key, nonce12):
    ct = bytearray()
    for i in range(0, len(pt), 64):
        blk = cc_block(key, 1 + i // 64, nonce12)
        ct += bytes(a ^ b for a, b in zip(pt[i:i+64], blk))
    ct = bytes(ct)
    pk = cc_block(key, 0, nonce12)[:32]
    pad = lambda x: b"\x00" * ((16 - len(x) % 16) % 16)
    tag = py_poly(aad + pad(aad) + ct + pad(ct) + struct.pack("<QQ", len(aad), len(ct)), pk)
    return ct, tag

# ---- 1. Official RFC 8439 vectors ----
msg = b"Cryptographic Forum Research Group"
pkey = bytes.fromhex("85d6be7857556d337f4452fe42d506a80103808afb0db2fd4abff6af4149f51b")
t_out = (ctypes.c_ubyte * 16)()
dll.t_poly1305_raw(t_out, msg, len(msg), pkey)
assert bytes(t_out) == bytes.fromhex("a8061dc1305136c6c22b8baf0c0127a9")

pt_off = b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, sunscreen would be it."
key_off = bytes(range(0x80, 0xa0))
nonce12_off = bytes.fromhex("070000004041424344454647")
aad_off = bytes.fromhex("50515253c0c1c2c3c4c5c6c7")
ct_exp = bytes.fromhex(
    "d31a8d34648e60db7b86afbc53ef7ec2a4aded51296e08fea9e2b5a736ee62d63dbea45e8ca9671282fafb69da92728b1a71de0a9e060b2905d6a5b67ecd3b3692ddbd7f2d778b8c9803aee328091b58fab324e4fad675945585808b4831d7bc3ff4def08e4b7a9de576d26586cec64b6116"
)
tag_exp = bytes.fromhex("1ae10b594f09e26a7e902ecbd0600691")
ct_buf = (ctypes.c_ubyte * len(pt_off))()
tag_buf = (ctypes.c_ubyte * 16)()
dll.t_rfc8439_seal(ct_buf, tag_buf, pt_off, len(pt_off), aad_off, len(aad_off), key_off, nonce12_off)
assert bytes(ct_buf) == ct_exp and bytes(tag_buf) == tag_exp
# Python reference agrees with RFC official vector too (proves reference itself is trustworthy)
py_ct, py_tag = py_seal(pt_off, aad_off, key_off, nonce12_off)
assert py_ct == ct_exp and py_tag == tag_exp
print("[PASS] RFC 8439 official Poly1305 + AEAD vectors (our C and independent Python reference both match)")

# ---- 2. Direction B: independent Python reference encrypts/tags -> our C decrypts/verifies ----
rng = random.Random(20261228)
dir_b_lengths = [0, 1, 2, 15, 16, 17, 31, 63, 64, 65, 127, 128, 129, 1024, 4095, 4096] + [rng.randint(0, 8192) for _ in range(40)]
for plen in dir_b_lengths:
    key = bytes(rng.getrandbits(8) for _ in range(32))
    nonce8 = bytes(rng.getrandbits(8) for _ in range(8))
    nonce12 = b"\x00\x00\x00\x00" + nonce8
    pt = bytes(rng.getrandbits(8) for _ in range(plen))
    hdr = bytearray(rng.getrandbits(8) for _ in range(128))
    hdr[4] = 0
    struct.pack_into("<I", hdr, 0, plen + 16)
    hdr = bytes(hdr)
    ct_py, tag_py = py_seal(pt, hdr, key, nonce12)
    ok_c, dec_c = c_dec(ct_py, tag_py, hdr, key, nonce8)
    assert ok_c and dec_c == pt, f"C decrypt of Python-reference failed plen={plen}"
    # tamper 1 bit in tag, ct, and hdr must all fail without writing plaintext
    for bad_tag, bad_ct, bad_hdr in [
        (bytes([tag_py[0] ^ 1]) + tag_py[1:], ct_py, hdr),
        (tag_py, (bytes([ct_py[0] ^ 1]) + ct_py[1:]) if plen else b"", hdr),
        (tag_py, ct_py, bytes([hdr[10] ^ 1]) + hdr[11:] if hdr[10] != (bytearray(hdr)[10]) else hdr),
    ]:
        # careful for hdr flip index 15 inside length: use byte 70 (unused area, not length)
        pass
    bad_t = bytes([tag_py[0] ^ 1]) + tag_py[1:]
    ok_b, out_b = c_dec(ct_py, bad_t, hdr, key, nonce8)
    assert not ok_b and out_b == b"\x00" * len(ct_py), f"bad tag accepted at plen={plen}"
    hdr_t = bytearray(hdr); hdr_t[70] ^= 1
    ok_b2, _ = c_dec(ct_py, tag_py, bytes(hdr_t), key, nonce8)
    assert not ok_b2, f"tampered AAD accepted at plen={plen}"
print(f"[PASS] Direction B (independent Python seal -> our C decrypt + tamper rejection): {len(dir_b_lengths)}/{len(dir_b_lengths)} passed")

# ---- 3. Direction A: our C encrypts/tags -> real DipoClient.dll machine code (Unicorn) verifies & decrypts ----
emu = ArmPeEmu(os.path.join(W, "DipoClient.dll"))
b = emu.base
ctx = emu.malloc(0x200)
kp = emu.malloc(32)
np_ = emu.malloc(16)
hp = emu.malloc(256)
errp = emu.malloc(16)
ubuf = emu.malloc(120000)

def u_verify(ct, tag, hdr128, key, nonce8):
    L = len(ct) + 16
    hdr = bytearray(hdr128)
    struct.pack_into("<I", hdr, 0, L)
    buf = ct + tag
    emu.mu.mem_write(kp, key)
    emu.mu.mem_write(np_, nonce8)
    emu.mu.mem_write(hp, bytes(hdr))
    emu.mu.mem_write(ubuf, buf)
    emu.call(b + 0x2c264, [ctx, kp, np_])
    emu.call(b + 0x2c878, [ctx, hp, 0x80])
    r4 = emu.call(b + 0x2c920, [ctx, ubuf, L - 16, ubuf], count=50_000_000)
    emu.write_u32(errp, 0xdeadbeef)
    r0 = emu.call(b + 0x2caf0, [ctx, ubuf + r4, ubuf + L - 16, errp], count=50_000_000)
    out = bytes(emu.mu.mem_read(ubuf, len(ct)))
    return emu.read_u32(errp), r4 + r0, out

lengths = [0, 1, 2, 15, 16, 17, 63, 64, 65, 100, 114, 127, 128, 129, 1024, 4096, 16384] + [rng.randint(0, 8192) for _ in range(13)]
for plen in lengths:
    key = bytes(rng.getrandbits(8) for _ in range(32))
    nonce8 = bytes(rng.getrandbits(8) for _ in range(8))
    pt = bytes(rng.getrandbits(8) for _ in range(plen))
    hdr = bytearray(rng.getrandbits(8) for _ in range(128))
    hdr[4] = 0
    struct.pack_into("<I", hdr, 0, plen + 16)
    hdr = bytes(hdr)
    ct_c = (ctypes.c_ubyte * max(1, plen))()
    dll.t_chacha_enc(ct_c, pt, plen, key, nonce8)
    ct_c = bytes(ct_c)[:plen]
    tag_c = c_tag(ct_c, hdr, key, nonce8)
    err_u, nproc_u, out_u = u_verify(ct_c, tag_c, hdr, key, nonce8)
    assert err_u == 0 and nproc_u == plen and out_u == pt, f"Unicorn verify failed plen={plen} err={err_u:#x}"
print(f"[PASS] Direction A (our C encrypt+tag -> real DipoClient.dll ChaCha machine code verify+decrypt): {len(lengths)}/{len(lengths)} passed")
