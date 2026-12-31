import pathlib, subprocess, re
import numpy as np
from PIL import Image, ImageDraw

R = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
PY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"
VC = R / "work_VC_V44_final"
OUT = R / "vc_nv12_verify"
OUT.mkdir(parents=True, exist_ok=True)

for mode, flags in [("opt", ["-O2"]), ("ubsan", ["-O1", "-g", "-fsanitize=undefined", "-fno-sanitize-recover=all"])]:
    exe = OUT / f"dim_compact_{mode}.exe"
    cmd = [PY, "-m", "ziglang", "c++"] + flags + [
        "-std=c++17", "-Wall", "-Wextra", "-Werror", "-Wframe-larger-than=3900",
        "-I", str(VC / "src"), str(R / "test_vc_dim_compact.cpp"), "-o", str(exe)
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if p.returncode != 0:
        raise SystemExit(f"COMPILE FAIL {mode}:\n{p.stdout}\n{p.stderr}")
    print(f"C++ dim_compact {mode} compiled clean (-Werror -Wframe-larger-than=3900)")


def rgb_to_nv12(arr):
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


def split_nv12(buf):
    raw = np.frombuffer(buf, dtype=np.uint8)
    y = raw[:640 * 480].reshape(480, 640)
    uv = raw[640 * 480:].reshape(240, 640)
    u = np.repeat(np.repeat(uv[:, 0::2], 2, axis=0), 2, axis=1)
    v = np.repeat(np.repeat(uv[:, 1::2], 2, axis=0), 2, axis=1)
    return y, u, v, uv


def nv12_to_rgb(y, u, v):
    yf = y.astype(np.float32); uf = u.astype(np.float32) - 128; vf = v.astype(np.float32) - 128
    r = np.clip(yf + 1.402 * vf, 0, 255)
    g = np.clip(yf - 0.344 * uf - 0.714 * vf, 0, 255)
    b = np.clip(yf + 1.772 * uf, 0, 255)
    return np.stack([r, g, b], axis=-1).astype(np.uint8)


base_img = Image.open(R / "rect_4986_base.png").convert("RGB")
base_arr = np.asarray(base_img)

cases = {}
cases["real_4986"] = base_arr

# Shift card/platter inside lens down by 14 px (simulate new safeArea moving content)
sh = base_arr.copy()
sh[34 + 14:414, 88:552] = base_arr[34:414 - 14, 88:552]
sh[34:34 + 14, 88:552] = base_arr[200:200 + 14, 88:552]
cases["shift_down14"] = sh

# Row-1-only card (replace line 2 rows 102..146 with clean glass color)
r1 = base_arr.copy()
glass_rgb = np.median(r1[94:102, 200:440].reshape(-1, 3), axis=0).astype(np.uint8)
r1[102:146, 185:455] = glass_rgb
cases["row1_only_card"] = r1

# Night dark map (gY < 90 -> untouched)
cases["night_dark_map"] = (base_arr.astype(np.float32) * 0.20).clip(0, 255).astype(np.uint8)

# No-card plain map -> untouched
nc = base_arr.copy()
patch = base_arr[212:326, 120:520]
for yy in range(34, 414, patch.shape[0]):
    hh = min(patch.shape[0], 414 - yy)
    nc[yy:yy + hh, 120:520] = patch[:hh]
nc[34:414, 88:120] = base_arr[34:414, 88:120]
nc[34:414, 520:552] = base_arr[34:414, 520:552]
cases["no_card_plain_map"] = nc

# Random noise (bounds stress)
rng = np.random.default_rng(12345)
cases["random_noise"] = rng.integers(0, 256, size=(480, 640, 3), dtype=np.uint8)


def parse_plan(text):
    line = [l for l in text.splitlines() if l.startswith("PLAN ")][0]
    kv = {}
    for part in line[5:].split():
        k, v = part.split("=")
        kv[k] = [int(x) for x in v.replace("..", ",").split(",")]
    return kv


results = {}
for name, arr in cases.items():
    nv = rgb_to_nv12(arr).tobytes()
    fin = OUT / f"{name}_in.nv12"
    fin.write_bytes(nv)
    outs = {}
    plans = {}
    for mode in ("opt", "ubsan"):
        exe = OUT / f"dim_compact_{mode}.exe"
        fout = OUT / f"{name}_{mode}.nv12"
        r = subprocess.run([str(exe), str(fin), str(fout), "probe"], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, f"driver failed {name} {mode}: rc={r.returncode} {r.stdout} {r.stderr}"
        assert "OK canaries intact" in r.stdout
        outs[mode] = fout.read_bytes()
        plans[mode] = parse_plan(r.stdout)
    assert outs["opt"] == outs["ubsan"], f"opt vs ubsan byte mismatch on {name}"
    assert plans["opt"] == plans["ubsan"], f"plan opt vs ubsan mismatch on {name}"
    results[name] = (nv, outs["opt"], plans["opt"])
    print(f"[{name}] plan: {plans['opt']}")
    yo, uo, vo, _ = split_nv12(outs["opt"])
    Image.fromarray(nv12_to_rgb(yo, uo, vo)).save(OUT / f"{name}_out.png")

print("\nAll 6 inputs: canaries intact + non-640x480 guard OK + opt/ubsan byte-identical")

for neg in ("night_dark_map", "no_card_plain_map"):
    i_nv, o_nv, _ = results[neg]
    assert i_nv == o_nv, f"{neg} was modified but must pass through unchanged!"
print("Negative pass-through tests (night_dark_map, no_card_plain_map): 100% byte-identical PASS")

# ---- Real frame 4986 assertions on exact C++ Plan rects ----
in_nv, out_nv, P = results["real_4986"]
iy, iu, iv, iuv = split_nv12(in_nv)
oy, ou, ov, ouv = split_nv12(out_nv)

assert P["ok"][0] == 1 and P["drawTop"][0] == 1 and P["drawEta"][0] == 1, "real 4986 must draw both strips!"
assert P["twoB"][0] == 1, "real 4986 must keep both text bands on one row!"

# Exact 1:1 pixel-level verification against exact integer bwLut formula from C++ header
def bw_lut_ref(v, lo, hi):
    v = np.asarray(v, dtype=np.int64)
    out = 6 + (v - lo) * (246 - 6) // (hi - lo)
    out = np.where(v <= lo, 6, np.where(v >= hi, 246, out))
    return out.astype(np.uint8)


# 1. Native bars 100% unchanged (Y and UV)
assert np.array_equal(iy[:34], oy[:34]), "top native status bar Y modified!"
assert np.array_equal(iy[414:], oy[414:]), "bottom native black bar Y modified!"
assert np.array_equal(iuv[:17], ouv[:17]), "top native status bar UV modified!"
assert np.array_equal(iuv[207:], ouv[207:]), "bottom native UV modified!"
print("[1] Native bars y=0..33 and y=414..479: Y and UV 100% unchanged PASS")

# 2. Top strip exact geometry
sx0, sy0, sdw, sdh = P["sd"]
sx1 = sx0 + sdw - 1
sy1 = sy0 + sdh - 1
print(f"[2] Top strip rect: x=[{sx0}..{sx1}] (w={sdw}), y=[{sy0}..{sy1}] (h={sdh})")
assert sy0 == 34, f"top strip does not touch native y=33 bar (top at {sy0})"
assert 38 <= sdh <= 56, f"top strip height {sdh} outside slim target 38..56 px"
assert sx0 >= 88 and sx1 <= 552, "top strip exceeds lens horizontal window"

# Verify strip is solid neutral black+white: every pixel in strip has U==128 & V==128 (pure neutral!)
sub_u = ou[sy0:sy1 + 1, sx0:sx1 + 1]
sub_v = ov[sy0:sy1 + 1, sx0:sx1 + 1]
# Subsample UV rows/cols inside strip: pure black bg UV=128, white glyph UV=128, anti-aliased Y between -> UV also 128!
# Note: 2x2 chroma blocks on outer border of strip share row/col outside? No: sy0=34 even, sy1 odd, sx0 even, sx1 odd -> exact 2x2 block alignment!
assert (sub_u == 128).all() and (sub_v == 128).all(), "top strip has non-neutral chroma tint!"

# Exact separation: pure black band between band 0 dest end and band 1 dest start, plus outer black padding >=12px
b0_dx_end = P["b0"][4] + P["b0"][2]
b1_dx0 = P["b1"][4]
inter_gap = b1_dx0 - b0_dx_end
assert inter_gap >= 10, f"inter-band black gap too small: {inter_gap}px"
gap_slice = oy[sy0:sy1 + 1, b0_dx_end:b1_dx0]
assert (gap_slice == 6).all(), "inter-band gap is not 100% pure black Y=6!"
w_all_xs = np.where((oy[sy0:sy1 + 1, sx0:sx1 + 1] >= 230).any(axis=0))[0] + sx0
left_pad = int(w_all_xs.min()) - sx0
right_pad = sx1 - int(w_all_xs.max())
print(f"[3] Band separation: pure-black inter-band gap = {inter_gap}px (cols {b0_dx_end}..{b1_dx0-1} all Y=6), outer left pad={left_pad}px, outer right pad={right_pad}px (rightmost white glyph at x={int(w_all_xs.max())}, strip right edge at x={sx1})")
assert left_pad >= 12 and right_pad >= 12, "outer black padding too narrow (glyph touching/crossing strip edge risk)"

# 1:1 exact per-pixel preservation (bit-exact, zero scaling):
exp_strip = np.full((sdh, sdw), 6, dtype=np.uint8)
for key in ("b0", "b1"):
    bsx, bsy, bw, bh, bdx, bdy = P[key]
    assert bw > 20 and bh > 10
    assert bdx >= sx0 and bdx + bw <= sx1 + 1, f"{key} outside strip x bounds"
    assert bdy >= sy0 and bdy + bh <= sy1 + 1, f"{key} outside strip y bounds"
    patch_exp = bw_lut_ref(iy[bsy:bsy + bh, bsx:bsx + bw], 180, 204)
    exp_strip[bdy - sy0:bdy - sy0 + bh, bdx - sx0:bdx - sx0 + bw] = patch_exp
assert np.array_equal(oy[sy0:sy1 + 1, sx0:sx1 + 1], exp_strip), "top strip pixels are not exact 1:1 mapping of source bands!"
# Non-overlap between the two bands on the row:
b0_r = P["b0"][4] + P["b0"][2]
b1_l = P["b1"][4]
assert b1_l >= b0_r, f"bands overlap or inverted: b0 ends {b0_r}, b1 starts {b1_l}"
print(f"[4] Top strip 100% pixel-exact 1:1 mapping verified ({sdw}x{sdh} px, 0 scaled/lost pixels); band1 dx=[{P['b0'][4]}..{b0_r}) band2 dx=[{b1_l}..{P['b1'][4]+P['b1'][2]})")

# 4. Old card footprint below strip completely erased (no residual dark glass):
below = oy[sy1 + 3:172, 175:465]
dark_frac_below = (below < 40).mean()
print(f"[5] Old card region below strip y={sy1+3}..171 dark(Y<40) fraction = {dark_frac_below:.4f}")
assert dark_frac_below < 0.01, "old dark-blue card body still visible below new top strip!"

# 5. ETA strip exact geometry & pixels
ex0, ey0, edw, edh = P["ed"]
ex1 = ex0 + edw - 1
ey1 = ey0 + edh - 1
print(f"[6] ETA strip rect: x=[{ex0}..{ex1}] (w={edw}), y=[{ey0}..{ey1}] (h={edh})")
assert ey1 == 413 and ey1 - ey0 + 1 == edh, f"ETA bottom {ey1} != 413 or rect mismatch"
assert ex0 >= 88 and ex1 <= 552
eta_u = ou[ey0:414:2, ex0:ex1:2]
eta_v = ov[ey0:414:2, ex0:ex1:2]
assert (eta_u == 128).all() and (eta_v == 128).all(), "ETA strip has non-neutral chroma!"
eta_bg_black_frac = float((oy[ey0:ey1 + 1, ex0:ex1 + 1] <= 12).mean())
src_eta_white = int((iy[383:408, 185:455] >= 235).sum())
dst_eta_white = int((oy[ey0:ey1 + 1, ex0:ex1 + 1] >= 235).sum())
print(f"    ETA white glyph pixels src~={src_eta_white} dst={dst_eta_white}, ETA pure-black bg fraction={eta_bg_black_frac:.3f}")
assert dst_eta_white >= 0.85 * src_eta_white, "ETA lost white glyph pixels!"
assert eta_bg_black_frac >= 0.55, f"ETA background not dominantly pure black ({eta_bg_black_frac})"

# Exact ETA 1:1 pixel mapping check (note chroma written at block granularity; compare interior Y rows/cols offset from odd origin):
esx0, esy0 = P["es"]
exp_eta = bw_lut_ref(iy[esy0:esy0 + edh, esx0:esx0 + edw], 186, 212)
actual_eta = oy[ey0:ey1 + 1, ex0:ex1 + 1]
diffs = int((exp_eta != actual_eta).sum())
print(f"    ETA exact 1:1 pixel diffs vs expected bwLut: {diffs} / {exp_eta.size}")
assert diffs == 0, "ETA pixels not exact 1:1 mapping!"

# Check old ETA glass above new ETA strip erased (row mean Y inside old glass footprint dropped to map level):
efx0, efy0, efx1, efy1 = P["e"]
old_glass_zone = oy[efy0:ey0, max(140, efx0 + 20):min(500, efx1 - 20)]
residual_white_frac = float((old_glass_zone >= 228).mean())
print(f"    Old ETA zone above new ETA y={efy0}..{ey0-1} mean Y = {old_glass_zone.mean():.1f} (bright map ground restored; gray glass gone), residual bright-pixel ratio = {residual_white_frac:.4f}")
assert old_glass_zone.mean() > 190, "old ETA area not restored to map ground luminance!"
assert residual_white_frac < 0.02, "old ETA white characters still remain above the new strip!"

# ---- Shifted & row1-only sanity ----
for nm in ("shift_down14", "row1_only_card"):
    _, _, Pm = results[nm]
    ym, um, vm, uvm = split_nv12(results[nm][1])
    assert np.array_equal(split_nv12(results[nm][0])[0][:34], ym[:34])
    assert np.array_equal(split_nv12(results[nm][0])[0][414:], ym[414:])
    print(f"[{nm}] native bars untouched, strips drawn: twoB={Pm['twoB']} sd={Pm['sd']} ed={Pm['ed']}")
    if nm == "row1_only_card":
        assert Pm["twoB"][0] == 0, "row1-only card should fall back to single-band strip (twoB=0), not draw an empty second band!"

# ---- Visual inspection sheets ----
out_rgb = nv12_to_rgb(oy, ou, ov)
comp = Image.new("RGB", (640 * 2 + 20, 480 + 30), (30, 30, 30))
comp.paste(Image.fromarray(base_arr), (0, 30))
comp.paste(Image.fromarray(out_rgb), (660, 30))
d = ImageDraw.Draw(comp)
d.text((10, 8), "BEFORE (VB real-car IMG_4986 rectified)", fill=(255, 255, 255))
d.text((670, 8), "AFTER VC dim_compact (C++ NV12)", fill=(255, 255, 255))
comp.save(OUT / "compare_4986_before_after.png")

z1 = Image.fromarray(out_rgb[max(0, sy0 - 4):sy1 + 5, sx0 - 8:sx1 + 9]).resize(((sx1 - sx0 + 17) * 2, (sdh + 8) * 2), Image.NEAREST)
z1_src = Image.fromarray(base_arr[30:180, 90:550]).resize((460 * 2, 150 * 2), Image.NEAREST)
z2 = Image.fromarray(out_rgb[max(0, ey0 - 8):414, ex0 - 8:ex1 + 9]).resize(((ex1 - ex0 + 17) * 2, (edh + 8) * 2), Image.NEAREST)
z2_src = Image.fromarray(base_arr[355:418, 90:550]).resize((460 * 2, 63 * 2), Image.NEAREST)
Htot = 30 + z1.size[1] + 30 + z1_src.size[1] + 30 + z2.size[1] + 30 + z2_src.size[1] + 20
zimg = Image.new("RGB", (max(z1.size[0], z1_src.size[0]) + 20, Htot), (20, 20, 20))
zd = ImageDraw.Draw(zimg)
yy = 8
zd.text((10, yy), "TOP strip AFTER (2x nearest zoom):", fill=(255, 255, 0)); yy += 22
zimg.paste(z1, (10, yy)); yy += z1.size[1] + 8
zd.text((10, yy), "TOP card BEFORE (2x nearest zoom):", fill=(200, 200, 200)); yy += 22
zimg.paste(z1_src, (10, yy)); yy += z1_src.size[1] + 8
zd.text((10, yy), "ETA strip AFTER (2x nearest zoom, bottom pixel y=413):", fill=(255, 255, 0)); yy += 22
zimg.paste(z2, (10, yy)); yy += z2.size[1] + 8
zd.text((10, yy), "ETA BEFORE (2x nearest zoom):", fill=(200, 200, 200)); yy += 22
zimg.paste(z2_src, (10, yy))
zimg.save(OUT / "zoom_strips_detail.png")

for nm in ("shift_down14", "row1_only_card"):
    y2, u2, v2, _ = split_nv12(results[nm][1])
    y1, u1, v1, _ = split_nv12(results[nm][0])
    side = np.concatenate([nv12_to_rgb(y1, u1, v1), nv12_to_rgb(y2, u2, v2)], axis=1)
    Image.fromarray(side).save(OUT / f"{nm}_side_by_side.png")

print("\nALL VC NV12 REAL-FRAME C++ QUANTITATIVE ASSERTIONS PASSED")
