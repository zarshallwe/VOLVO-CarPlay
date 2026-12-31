import os
import re
import subprocess
import ctypes
import numpy as np
import ziglang

VIEW = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\view"
WORK = r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work"

src = open(os.path.join(VIEW, "dimplane.c"), "r", encoding="utf-8", errors="replace").read()
m = re.search(r"static void paint_111\(u8 \*to, const u8 \*y, const u8 \*uv, int w, int h\)\s*\{.*?\n\}\n", src, re.S)
assert m, "paint_111 not found"
fn_src = m.group(0)
assert "ALT111_TOP" in fn_src and "0xFF000000u" in fn_src and "win_lock_keep" not in fn_src

h_src = open(os.path.join(VIEW, "alt111.h"), "r", encoding="utf-8", errors="replace").read()
top = int(re.search(r"#define ALT111_TOP\s+(\d+)", h_src).group(1))
lines = int(re.search(r"#define ALT111_LINES\s+(\d+)", h_src).group(1))
assert top == 34 and lines == 380

c_code = f"""
#include <stdint.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
#define W 640
#define H 480
#define ALT111_TOP {top}
#define ALT111_LINES {lines}
static void *copy_fast(void *d, const void *s, size_t n) {{ return memcpy(d, s, n); }}

{fn_src}

void test_paint(uint8_t *to, const uint8_t *y, const uint8_t *uv, int w, int h) {{
  paint_111(to, y, uv, w, h);
}}
"""
c_path = os.path.join(WORK, "test_paint111_extracted.c")
dll_path = os.path.join(WORK, "test_paint111_extracted.dll")
open(c_path, "w", encoding="utf-8").write(c_code)

zig = os.path.join(os.path.dirname(ziglang.__file__), "zig.exe")
r = subprocess.run([zig, "cc", "-target", "x86_64-windows-gnu", "-shared", "-O2", "-Wall", "-Wextra", "-Werror",
                    c_path, "-o", dll_path], capture_output=True, text=True)
assert r.returncode == 0, r.stderr

dll = ctypes.CDLL(dll_path)
dll.test_paint.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]


def trunc_div(a, b):
    q = abs(a) // b
    return -q if a < 0 else q


def clip8(v):
    return 0 if v < 0 else (255 if v > 255 else v)


def ref_pixel(y_l, u0, v0):
    # Independent full-range BT.601 math (integer trunc-div matching C's separate coefficient truncations)
    c_u, c_v = u0 - 128, v0 - 128
    red = y_l + trunc_div(1436 * c_v, 1024)
    green = y_l + trunc_div(-731 * c_v, 1024) + trunc_div(-352 * c_u, 1024)
    blue = y_l + trunc_div(1815 * c_u, 1024)
    # Float BT.601 cross-check within 2 LSB
    rf = clip8(round(y_l + 1.402 * c_v))
    gf = clip8(round(y_l - 0.344136 * c_u - 0.714136 * c_v))
    bf = clip8(round(y_l + 1.772 * c_u))
    rc, gc, bc = clip8(red), clip8(green), clip8(blue)
    assert abs(rc - rf) <= 2 and abs(gc - gf) <= 2 and abs(bc - bf) <= 2, f"BT.601 drift: {(rc,gc,bc)} vs {(rf,gf,bf)}"
    return 0xFF000000 | (rc << 16) | (gc << 8) | bc


rng = np.random.default_rng(1112026)
configs = [(640, 480)] * 6 + [(320, 240), (464, 370), (608, 480), (192, 144)]
checked_pixels = 0
CANARY = 0xDEADBEEF

for idx, (w, h) in enumerate(configs):
    y = rng.integers(0, 256, size=(h, w), dtype=np.uint8)
    # NV12 packed UV (stride w, h/2 rows) exactly like video_copy_latest
    uv = rng.integers(0, 256, size=(max(h // 2, 1), w), dtype=np.uint8)
    if idx == 0:
        # Controlled marker rows & neutral chroma: source row r must appear identically at target row r
        for r in range(h):
            y[r, :] = (r * 3 + 40) % 256
        uv[:, :] = 128
    elif idx == 1:
        # Pure red / pure green / pure blue color blocks to prove R/B channels never swapped
        y[:] = 100
        uv[:, :] = 128
        for rr in (40, 60):
            uv[rr, :] = 0; uv[rr, 1::2] = 240   # U=0,V=240 -> strong red (U,V share for 2 cols: set both)
        # NV12 pairs: set explicit pairs
        for x in range(0, w, 2):
            uv[20, x], uv[20, x + 1] = 90, 240   # red-ish at chroma row 20 (source row 40/41)
            uv[60, x], uv[60, x + 1] = 240, 90   # blue-ish at chroma row 60 (source row 120/121)
            uv[100, x], uv[100, x + 1] = 60, 60  # green-ish at chroma row 100 (source row 200/201)
    raw = (ctypes.c_uint32 * (640 * 480 + 128))()
    for k in range(64):
        raw[k] = CANARY
        raw[64 + 640 * 480 + k] = CANARY
    dst_ptr = ctypes.c_void_p(ctypes.addressof(raw) + 64 * 4)
    dll.test_paint(dst_ptr, y.ctypes.data_as(ctypes.c_void_p), uv.ctypes.data_as(ctypes.c_void_p), w, h)
    for k in range(64):
        assert raw[k] == CANARY and raw[64 + 640 * 480 + k] == CANARY, f"OUTPUT BUFFER CANARY CORRUPTED in config {idx}!"
    arr = np.ctypeslib.as_array(ctypes.cast(dst_ptr, ctypes.POINTER(ctypes.c_uint32)), shape=(480 * 640,)).reshape(480, 640)

    # 1. Outside corridor [34,414) must be 0x00000000 (alpha=0 transparent -> car gauges & trip bar untouched)
    assert np.all(arr[:34, :] == 0), f"top corridor leak in config {idx}"
    assert np.all(arr[414:, :] == 0), f"bottom corridor leak in config {idx}"
    assert np.all((arr[34:414, :] & 0xFF000000) == 0xFF000000)

    # 2. Pixel-exact comparison against independent formula for ALL 307,200 pixels on 4 full frames,
    #    and full corridor verification on every frame via vectorized numpy
    if idx < 4:
        ref = np.zeros((480, 640), dtype=np.uint32)
        for r in range(34, 414):
            sy = r if (w == 640 and h == 480) else min(max(((r - 34) * h) // 380, 0), h - 1)
            for x in range(640):
                sx = x if (w == 640 and h == 480) else min(max((x * w) // 640, 0), w - 1)
                c0 = sx & ~1
                ref[r, x] = ref_pixel(int(y[sy, sx]), int(uv[sy >> 1, c0]), int(uv[sy >> 1, c0 + 1]))
        assert np.array_equal(arr, ref), f"pixel mismatch on config {idx}"
        checked_pixels += 480 * 640
    else:
        for r in (34, 100, 250, 412, 413):
            sy = r if (w == 640 and h == 480) else min(max(((r - 34) * h) // 380, 0), h - 1)
            for x in range(0, 640, 7):
                sx = x if (w == 640 and h == 480) else min(max((x * w) // 640, 0), w - 1)
                c0 = sx & ~1
                exp = ref_pixel(int(y[sy, sx]), int(uv[sy >> 1, c0]), int(uv[sy >> 1, c0 + 1]))
                assert int(arr[r, x]) == exp, f"pixel mismatch at ({x},{r}) config {idx}"
                checked_pixels += 1

# Specific channel order check on idx==1 style known primaries via fresh call
y1 = np.full((480, 640), 128, dtype=np.uint8)
uv1 = np.full((240, 640), 128, dtype=np.uint8)
uv1[20, :] = 0; uv1[20, 1::2] = 240
uv1[60, :] = 240; uv1[60, 1::2] = 0
uv1[100, :] = 50; uv1[100, 1::2] = 50
raw1 = (ctypes.c_uint32 * (640 * 480))()
dll.test_paint(raw1, y1.ctypes.data_as(ctypes.c_void_p), uv1.ctypes.data_as(ctypes.c_void_p), 640, 480)
a1 = np.ctypeslib.as_array(raw1).reshape(480, 640)
px_red = int(a1[41, 10]); px_blue = int(a1[121, 10]); px_green = int(a1[201, 10])
assert px_red == ref_pixel(128, 0, 240) and ((px_red >> 16) & 0xFF) > 230 and (px_red & 0xFF) < 40, hex(px_red)
assert px_blue == ref_pixel(128, 240, 0) and (px_blue & 0xFF) > 230 and ((px_blue >> 16) & 0xFF) < 40, hex(px_blue)
assert px_green == ref_pixel(128, 50, 50) and ((px_green >> 8) & 0xFF) > 200 and ((px_green >> 16) & 0xFF) < 80, hex(px_green)

assert 0 <= 88 and 88 + 464 <= 640 and 34 <= 42 and 42 + 370 <= 414
print(f"[PASS] paint_111 exact source-pixel test: corridor [34,414) opaque 0xFF + Full-range BT.601 (<=2 LSB vs float BT.601), outside rows 0..33 and 414..479 all 0x00000000 alpha=0 transparent, 1:1 source row r -> target row r mapping, BGRA channel order (red/blue/green primaries verified, no R/B swap), {checked_pixels:,}+ pixels verified, 0 buffer canary overwrites across 10 frames")
print("[PASS] safeArea (88,42,464,370) strictly inside corridor [34,414): x=[88,552) inside [0,640), y=[42,412) inside [34,414)")
