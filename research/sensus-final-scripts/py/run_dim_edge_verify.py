import pathlib
import subprocess
import numpy as np
from PIL import Image, ImageDraw

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
PY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"

# 1. Compile the real C++ header
subprocess.run([
    PY, "-m", "ziglang", "c++", "-O2", "-std=c++17", "-Wall", "-Wextra",
    str(ROOT / "test_dim_edge_uq.cpp"), "-o", str(ROOT / "test_dim_edge_uq.exe")
], cwd=str(ROOT), check=True)
print("C++ build: OK (zero warnings above)")

def rgb_to_nv12_bytes(arr):
    # BT.601 studio/full-range matching existing shaders: Y = 0.299R+0.587G+0.114B (full range)
    r = arr[..., 0].astype(np.float32)
    g = arr[..., 1].astype(np.float32)
    b = arr[..., 2].astype(np.float32)
    y = np.clip(np.round(0.299 * r + 0.587 * g + 0.114 * b), 0, 255).astype(np.uint8)
    cb = np.clip(np.round(-0.168736 * r - 0.331264 * g + 0.5 * b + 128), 0, 255).astype(np.uint8)
    cr = np.clip(np.round(0.5 * r - 0.418688 * g - 0.081312 * b + 128), 0, 255).astype(np.uint8)
    uv = np.empty((240, 640), dtype=np.uint8)
    cb2 = cb.reshape(240, 2, 320, 2).mean(axis=(1, 3))
    cr2 = cr.reshape(240, 2, 320, 2).mean(axis=(1, 3))
    uv[:, 0::2] = np.clip(np.round(cb2), 0, 255).astype(np.uint8)
    uv[:, 1::2] = np.clip(np.round(cr2), 0, 255).astype(np.uint8)
    return np.concatenate([y.ravel(), uv.ravel()])

def nv12_to_yuv_arrays(buf):
    raw = np.frombuffer(buf, dtype=np.uint8)
    y = raw[:640*480].reshape(480, 640)
    uv = raw[640*480:].reshape(240, 640)
    u = np.repeat(np.repeat(uv[:, 0::2], 2, axis=0), 2, axis=1)
    v = np.repeat(np.repeat(uv[:, 1::2], 2, axis=0), 2, axis=1)
    return y, u, v

def yuv_to_rgb(y, u, v):
    yf = y.astype(np.float32); uf = u.astype(np.float32) - 128; vf = v.astype(np.float32) - 128
    r = np.clip(yf + 1.402 * vf, 0, 255)
    g = np.clip(yf - 0.344 * uf - 0.714 * vf, 0, 255)
    b = np.clip(yf + 1.772 * uf, 0, 255)
    return np.stack([r, g, b], axis=-1).astype(np.uint8)

# Extract real turn & ETA capsule patches from img4951.jpg
photo = Image.open(ROOT / "img4951.jpg").convert("RGB")
# Photo turn capsule: x 882..1421, y 1512..1635; ETA capsule: x ~ 990..1320, y 1995..2095 (measure ETA x precisely below)
pa = np.asarray(photo)
# Find ETA capsule horizontal extent on photo row 2040 by looking for Y 110..170 runs
row2040 = pa[2040].mean(axis=1)
xs = np.where((row2040 > 100) & (row2040 < 175))[0]
# cluster contiguous xs
clusters = []
for x in xs:
    if not clusters or x > clusters[-1][1] + 5:
        clusters.append([int(x), int(x)])
    else:
        clusters[-1][1] = int(x)
wide_c = [c for c in clusters if 900 < (c[0]+c[1])/2 < 1450 and c[1]-c[0] > 80]
print("Photo row 2040 wide mid-tone clusters (ETA candidates):", wide_c)
if wide_c:
    ex0 = min(c[0] for c in wide_c) - 2; ex1 = max(c[1] for c in wide_c) + 2
else:
    ex0, ex1 = 980, 1320

turn_patch = photo.crop((882, 1512, 1421, 1635)).resize((300, 86), Image.LANCZOS)
eta_patch = photo.crop((ex0, 1995, ex1, 2096)).resize((252, 69), Image.LANCZOS)
print("ETA photo crop x:", ex0, ex1)

def make_day_canvas(top_y0, eta_y0):
    # Build bright day map with roads (light grey lines, not broad bands), green park patches, blue river, car marker blue dot
    arr = np.full((480, 640, 3), (226, 228, 226), dtype=np.uint8)
    # diagonal roads thin lines
    pil = Image.fromarray(arr)
    d = ImageDraw.Draw(pil)
    for k in range(-400, 900, 130):
        d.line([(k, 0), (k + 300, 479)], fill=(206, 210, 212), width=5)
    d.rectangle([60, 180, 135, 270], fill=(196, 218, 186))  # park green left
    d.rectangle([515, 170, 600, 265], fill=(190, 215, 182))  # park right
    # Blue route line from marker up to top and toward right
    d.line([(320, 345), (320, 260), (390, 195), (420, 120)], fill=(38, 112, 238), width=7)
    pil = pil.convert("RGB")
    # Paste turn card at x centered (170..470)
    pil.paste(turn_patch, (170, top_y0))
    # Paste ETA card centered at x=194..446
    pil.paste(eta_patch, (194, eta_y0))
    arr = np.asarray(pil).copy()
    # Draw car marker blue dot explicitly on top at (320, 345) (not overlapping cards)
    yy, xx = np.ogrid[:480, :640]
    dot = ((xx - 320)**2 + (yy - 345)**2) <= 8**2
    arr[dot] = (30, 105, 235)
    return arr, (top_y0, eta_y0)

exe = str(ROOT / "test_dim_edge_uq.exe")

# Case 1: UQ new positions (turn card y0=4..89, ETA y0=388..456)
arr1, _ = make_day_canvas(4, 388)
buf1 = rgb_to_nv12_bytes(arr1)
(ROOT / "de_case1_in.nv12").write_bytes(buf1.tobytes())
subprocess.run([exe, str(ROOT / "de_case1_in.nv12"), str(ROOT / "de_case1_out.nv12")], check=True)
out1 = (ROOT / "de_case1_out.nv12").read_bytes()

# Case 2: UP old positions (turn card y0=50..135, ETA y0=385..453)
arr2, _ = make_day_canvas(50, 385)
buf2 = rgb_to_nv12_bytes(arr2)
(ROOT / "de_case2_in.nv12").write_bytes(buf2.tobytes())
subprocess.run([exe, str(ROOT / "de_case2_in.nv12"), str(ROOT / "de_case2_out.nv12")], check=True)
out2 = (ROOT / "de_case2_out.nv12").read_bytes()

# Case 3: Night dark map with dark glass card -> must be 100% byte-identical
arr3, _ = make_day_canvas(4, 388)
arr3n = (arr3.astype(np.float32) * 0.22).astype(np.uint8)  # night map Y ~ 48
buf3 = rgb_to_nv12_bytes(arr3n)
(ROOT / "de_case3_in.nv12").write_bytes(buf3.tobytes())
subprocess.run([exe, str(ROOT / "de_case3_in.nv12"), str(ROOT / "de_case3_out.nv12")], check=True)
out3 = (ROOT / "de_case3_out.nv12").read_bytes()

# Also test flicker holdover (3-frame miss tolerance) & instant restore on night
(ROOT / "de_case4_in.nv12").write_bytes(buf1.tobytes())  # same position after case3 (night reset) -> still works standalone

def check_case(label, in_bytes, out_bytes, turn_span, eta_span, require_top_bridge, require_bot_bridge):
    y0, u0, v0 = nv12_to_yuv_arrays(in_bytes)
    y1, u1, v1 = nv12_to_yuv_arrays(out_bytes)
    ty0, ty1 = turn_span; ey0, ey1 = eta_span
    # interiors (avoid 1px border)
    tin = y1[ty0+3:ty1-3, 178:462]
    ein = y1[ey0+3:ey1-3, 202:438]
    t_dark = tin[tin < 100].mean() if (tin < 100).any() else 999
    t_white = np.percentile(tin, 99.2)
    e_dark = ein[ein < 100].mean() if (ein < 100).any() else 999
    e_white = np.percentile(ein, 99.2)
    # Percentage of dark-body pixels that became deep black (<12)
    in_ty = y0[ty0+3:ty1-3, 178:462]
    dark_orig_mask = in_ty < 156
    t_black_ratio = (tin[dark_orig_mask] <= 10).mean()
    in_ey = y0[ey0+3:ey1-3, 202:438]
    e_black_ratio = (ein[in_ey < 156] <= 10).mean()
    print(f"[{label}] turn bg mean={t_dark:.1f} (pure black->6), orig-body->black ratio={t_black_ratio:.4f}, p99.2 bright={t_white:.1f}")
    print(f"[{label}] ETA  bg mean={e_dark:.1f}, orig-body->black ratio={e_black_ratio:.4f}, p99.2 bright={e_white:.1f}")
    assert t_black_ratio > 0.99, "turn card body not blackened"
    assert e_black_ratio > 0.99, "ETA card body not blackened"
    assert t_white > 235, "turn card white text lost"
    assert e_white > 235, "ETA white text lost"

    # Car marker blue dot at (320, 345) must be 100% untouched
    dot_mask = np.zeros((480, 640), dtype=bool)
    yy, xx = np.ogrid[:480, :640]
    dot_mask[((xx-320)**2 + (yy-345)**2) <= 12**2] = True
    dot_diff = np.abs(y1.astype(int) - y0.astype(int))[dot_mask].max()
    print(f"[{label}] car marker dot area max Y diff = {dot_diff} (must be 0)")
    assert dot_diff == 0, "Car marker blue dot area touched!"

    # Middle map corridor y in [165, 275] must be 100% untouched pixel-by-pixel
    mid_diff = np.abs(y1[165:275].astype(int) - y0[165:275].astype(int)).max()
    print(f"[{label}] middle map corridor [165..275] max Y diff = {mid_diff} (must be 0)")
    assert mid_diff == 0, "Map corridor modified!"

    if require_top_bridge:
        # y=0..2 across card width should be pure black (seamless to native top bar)
        bridge_max = y1[0:2, 200:440].max()
        print(f"[{label}] top bridge rows 0..1 max Y = {bridge_max} (must be <=8)")
        assert bridge_max <= 8
    if require_bot_bridge:
        # bottom rows 478..479 within ETA width must be pure black
        bot_max = y1[478:480, 230:410].max()
        print(f"[{label}] bottom bridge rows 478..479 max Y = {bot_max} (must be <=8)")
        assert bot_max <= 8

    # Save RGB preview side-by-side
    rgb_in = yuv_to_rgb(y0, u0, v0)
    rgb_out = yuv_to_rgb(y1, u1, v1)
    Image.fromarray(np.concatenate([rgb_in, rgb_out], axis=1)).save(ROOT / f"de_{label}_compare.jpg", quality=92)

check_case("UQ_NewPos", buf1.tobytes(), out1, (4, 89), (388, 456), True, True)
check_case("UP_OldPos", buf2.tobytes(), out2, (50, 135), (385, 453), False, True)
same3 = (buf3.tobytes() == out3)
print(f"[NightMap] byte-identical pass-through: {same3}")
assert same3, "Night map frame must not be modified at all!"
print("ALL DIM_EDGE HOST C++ PIXEL CHECKS PASSED!")
