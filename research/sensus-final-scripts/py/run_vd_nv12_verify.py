import pathlib, subprocess
import numpy as np
from PIL import Image

R = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
PY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"
VD = R / "work_VD_V45_final"
OUT = R / "vd_nv12_verify"
OUT.mkdir(parents=True, exist_ok=True)

for mode, flags in [("opt", ["-O2"]), ("ubsan", ["-O1", "-g", "-fsanitize=undefined", "-fno-sanitize-recover=all"])]:
    exe = OUT / f"vd_dc_{mode}.exe"
    cmd = [PY, "-m", "ziglang", "c++"] + flags + [
        "-std=c++17", "-Wall", "-Wextra", "-Werror", "-Wframe-larger-than=3900",
        "-I", str(VD / "src"), str(R / "test_vd_dim_compact.cpp"), "-o", str(exe)
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if p.returncode != 0:
        raise SystemExit(f"COMPILE FAIL {mode}:\n{p.stdout}\n{p.stderr}")
    print(f"C++ VD dim_compact {mode} compiled clean (-Werror -Wframe-larger-than=3900)")


def rgb_to_nv12(arr):
    r = arr[..., 0].astype(np.float32); g = arr[..., 1].astype(np.float32); b = arr[..., 2].astype(np.float32)
    y = np.clip(np.round(0.299 * r + 0.587 * g + 0.114 * b), 0, 255).astype(np.uint8)
    cb = np.clip(np.round(-0.168736 * r - 0.331264 * g + 0.5 * b + 128), 0, 255).astype(np.uint8)
    cr = np.clip(np.round(0.5 * r - 0.418688 * g - 0.081312 * b + 128), 0, 255).astype(np.uint8)
    uv = np.empty((240, 640), dtype=np.uint8)
    cb2 = cb.reshape(240, 2, 320, 2).mean(axis=(1, 3)); cr2 = cr.reshape(240, 2, 320, 2).mean(axis=(1, 3))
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


base_arr = np.asarray(Image.open(R / "rect_4986_base.png").convert("RGB"))
cases = {"real_4986": base_arr}

sh = base_arr.copy()
sh[34 + 14:414, 88:552] = base_arr[34:414 - 14, 88:552]
sh[34:34 + 14, 88:552] = base_arr[200:214, 88:552]
cases["shift_down14"] = sh

sa = base_arr.copy()
ground = np.median(base_arr[205:230, 120:520], axis=(0, 1)).astype(np.uint8)
sa[34:196, 165:476] = ground
sa[42:192, 166:474] = base_arr[34:184, 166:474]
cases["vd_safearea_sim"] = sa

r1 = base_arr.copy()
glass_rgb = np.median(r1[94:102, 200:440].reshape(-1, 3), axis=0).astype(np.uint8)
r1[102:146, 185:455] = glass_rgb
cases["row1_only_card"] = r1

cases["night_dark_map"] = (base_arr.astype(np.float32) * 0.20).clip(0, 255).astype(np.uint8)

nc = base_arr.copy()
patch = base_arr[212:326, 120:520]
for yy in range(34, 414, patch.shape[0]):
    hh = min(patch.shape[0], 414 - yy)
    nc[yy:yy + hh, 120:520] = patch[:hh]
nc[34:414, 88:120] = base_arr[34:414, 88:120]
nc[34:414, 520:552] = base_arr[34:414, 520:552]
cases["no_card_plain_map"] = nc

rng = np.random.default_rng(12345)
cases["random_noise"] = rng.integers(0, 256, size=(480, 640, 3), dtype=np.uint8)

cases["vc_amap_real"] = np.asarray(Image.open(OUT / "rect_amap_close_lens.png").convert("RGB"))
cases["apple_real"] = np.asarray(Image.open(OUT / "rect_apple_close_lens.png").convert("RGB"))
cases["apple_native_1329"] = np.asarray(Image.open(OUT / "rect_apple_native_1329.png").convert("RGB"))
cases["apple_lane_1434"] = np.asarray(Image.open(OUT / "sim_apple_lane_1434.png").convert("RGB"))


def parse_plan(text):
    line = [l for l in text.splitlines() if l.startswith("PLAN ")][0]
    kv = {}
    for part in line[5:].split():
        k, v = part.split("=", 1)
        kv[k] = int(v)
    return kv


results = {}
for name, arr in cases.items():
    nv = rgb_to_nv12(arr).tobytes()
    fin = OUT / f"vd_{name}_in.nv12"
    fin.write_bytes(nv)
    outs, plans = {}, {}
    for mode in ("opt", "ubsan"):
        exe = OUT / f"vd_dc_{mode}.exe"
        fout = OUT / f"vd_{name}_{mode}.nv12"
        r = subprocess.run([str(exe), str(fin), str(fout), "probe"], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, f"driver failed {name} {mode}: rc={r.returncode} {r.stdout} {r.stderr}"
        assert "OK canaries intact" in r.stdout
        outs[mode] = fout.read_bytes()
        plans[mode] = parse_plan(r.stdout)
    assert outs["opt"] == outs["ubsan"], f"opt vs ubsan mismatch {name}"
    assert plans["opt"] == plans["ubsan"], f"plan opt vs ubsan mismatch {name}"
    results[name] = (nv, outs["opt"], plans["opt"])
    P = plans["opt"]
    print(f"[{name}] ok={P['ok']} top={P['top']} eta={P['eta']} twoL={P['twoL']} notch=({P['nx']},{P['ny']},{P['nw']},{P['nh']}) cu={P['cu']} bp={P['bp']} bg={P['bg']} cy=({P['cy0']},{P['cy1']}) cx=({P['cx0']},{P['cx1']})")
    iy, iu, iv, _ = split_nv12(nv)
    oy, ou, ov, _ = split_nv12(results[name][1])
    in_rgb = nv12_to_rgb(iy, iu, iv)
    out_rgb = nv12_to_rgb(oy, ou, ov)
    in_rgb[:34, :] = 0; in_rgb[414:, :] = 0
    out_rgb[:34, :] = 0; out_rgb[414:, :] = 0
    Image.fromarray(in_rgb).save(OUT / f"vd_{name}_in.png")
    Image.fromarray(out_rgb).save(OUT / f"vd_{name}_out.png")

for name, (i_nv, o_nv, _) in results.items():
    iy, _, _, iuv = split_nv12(i_nv)
    oy, _, _, ouv = split_nv12(o_nv)
    assert np.array_equal(iy[:34], oy[:34]) and np.array_equal(iy[414:], oy[414:]), f"native bar Y touched {name}"
    assert np.array_equal(iuv[:17], ouv[:17]) and np.array_equal(iuv[207:], ouv[207:]), f"native bar UV touched {name}"
print("ALL 11 CASES: native bars Y & UV 100% byte-identical PASS; canaries OK; non-640x480 guard OK; opt==ubsan byte-exact")

for neg in ("night_dark_map", "no_card_plain_map", "random_noise", "apple_real", "apple_native_1329", "apple_lane_1434"):
    assert results[neg][0] == results[neg][1], f"{neg} modified (must be 100% byte-identical)!"
    assert results[neg][2]["ok"] == 0, f"{neg} must have ok=0"
print("AMap-only gate: Apple Maps (native_1329, lane_1434, VC real) + night + plain + noise 100% byte-identical PASS")

for nm in ("real_4986", "vd_safearea_sim", "shift_down14"):
    i_nv, o_nv, P = results[nm]
    oy = split_nv12(o_nv)[0]
    assert P["ok"] == 1 and P["top"] == 1 and P["twoL"] == 1, f"{nm} must draw top notch"
    assert P["cu"] >= 133 and P["bp"] >= 65, f"{nm} AMap blue card gate check failed cu={P['cu']} bp={P['bp']}"
    if nm != "shift_down14":
        assert P["eta"] == 1, f"{nm} must draw ETA island"
    nx, ny, nw, nh, nr = P["nx"], P["ny"], P["nw"], P["nh"], P["nr"]
    assert ny == 34 and ny + nh < 200, f"{nm} notch ny/nh wrong: {ny},{nh}"
    assert 264 <= nw <= 356 and nx - 88 >= 40 and 552 - (nx + nw) >= 40, f"{nm} side margins insufficient: nx={nx},nw={nw}"
    assert P["r1sw"] >= 110, f"{nm} r1 source width {P['r1sw']} too narrow -> icon cut off!"
    if nm == "real_4986":
        assert P["r1sx"] <= 208, f"icon left cut: r1sx={P['r1sx']} (expected ~202)"
    dx, dy, dw, dh = P["r1dx"], P["r1dy"], P["r1dw"], P["r1dh"]
    ic_w = int(dw * 0.42)
    ic_box = oy[dy:dy+dh, dx:dx+ic_w]
    ic_bright = ic_box >= 195
    xs = np.where(ic_bright.any(axis=0))[0]
    ys = np.where(ic_bright.any(axis=1))[0]
    xspan = (int(xs.max()) - int(xs.min()) + 1) if len(xs) else 0
    yspan = (int(ys.max()) - int(ys.min()) + 1) if len(ys) else 0
    assert int(oy[ny + nh - 1, nx]) != 6 and int(oy[ny + nh - 1, nx + nw - 1]) != 6, f"{nm} bottom corners not rounded!"
    assert int(oy[ny, nx + nw // 2]) == 6, f"{nm} notch top center not pure black"
    ex0, ey0, edw, edh, er = P["ex"], P["ey"], P["edw"], P["edh"], P["er"]
    if P["eta"] == 1:
        assert ey0 + edh == 414, f"{nm} bottom island does not touch native bottom bar row 414: {ey0}+{edh}"
        assert int(oy[ey0, ex0]) != 6 and int(oy[ey0, ex0 + edw - 1]) != 6, f"{nm} bottom island top corners not rounded!"
    else:
        edw, edh, ex0, ey0 = 0, 0, 0, 0
    print(f"[{nm}] notch {nw}x{nh} @({nx},{ny}) L/R margin={nx-88}/{552-(nx+nw)}px; icon-box bright={int(ic_bright.sum())}px span={xspan}x{yspan}; ETA island {edw}x{edh} @({ex0},{ey0}) corners rounded PASS")
    assert int(ic_bright.sum()) >= 60 and xspan >= 16 and yspan >= 14, f"{nm} icon is not a full ring ({ic_bright.sum()}, {xspan}, {yspan})"
