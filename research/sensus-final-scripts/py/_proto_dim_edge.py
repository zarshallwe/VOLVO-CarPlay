import numpy as np
from PIL import Image
import pathlib

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
raw = (ROOT / "recon_4953_src.nv12").read_bytes()
W, H = 640, 480
orig = np.frombuffer(raw, dtype=np.uint8).copy()
Y0 = orig[:W*H].reshape(H, W).astype(np.int32)
UV0 = orig[W*H:].reshape(H//2, W).copy()

# 19x19 box mean via integral image (exact match to separable sliding window mean)
# separable: horizontal window radius 9 (width 19), then vertical radius 9 (height 19) -> box 19x19
def box_mean(Y, r=9):
    # horizontal mean rounded to int
    Hm, Wm = Y.shape
    cs = np.zeros((Hm, Wm + 1), dtype=np.int64)
    cs[:, 1:] = np.cumsum(Y, axis=1)
    hsum = np.empty((Hm, Wm), dtype=np.int32)
    for x in range(Wm):
        a = max(0, x - r); b = min(Wm, x + r + 1)
        hsum[:, x] = (cs[:, b] - cs[:, a]) / (b - a)
    cs2 = np.zeros((Hm + 1, Wm), dtype=np.int64)
    cs2[1:, :] = np.cumsum(hsum, axis=0)
    M = np.empty((Hm, Wm), dtype=np.int32)
    for y in range(Hm):
        a = max(0, y - r); b = min(Hm, y + r + 1)
        M[y, :] = (cs2[b, :] - cs2[a, :]) / (b - a)
    return M

M = box_mean(Y0, 9)

def extract_alpha(y_lo, y_hi, x_lo, x_hi, mode):
    alpha = np.zeros((H, W), dtype=np.uint8)
    subY = Y0[y_lo:y_hi+1, x_lo:x_hi+1]
    subM = M[y_lo:y_hi+1, x_lo:x_hi+1]
    if mode == "top":
        m = (subY >= 168) & (subM <= 136)
        a = np.clip((subY - subM - 22) * 255 // 90, 0, 255).astype(np.uint8)
        a[~m] = 0
        a[a < 30] = 0
    else:
        m = (subY >= 190) & ((subY - subM) >= 20)
        a = np.clip((subY - subM - 15) * 255 // 28, 0, 255).astype(np.uint8)
        a[~m] = 0
        a[a < 30] = 0
    alpha[y_lo:y_hi+1, x_lo:x_hi+1] = a
    return alpha

def bbox_from_alpha(alpha, y_lo, y_hi, x_lo, x_hi, row_min, col_min, bridge_y, bridge_x, min_w, max_w, min_h, max_h, min_cnt):
    strong = (alpha[y_lo:y_hi+1, x_lo:x_hi+1] >= 40)
    rc = strong.sum(axis=1)
    rows_ok = rc >= row_min
    # find runs with bridge
    runs = []
    n = len(rows_ok)
    i = 0
    while i < n:
        if not rows_ok[i]: i += 1; continue
        last = i; gap = 0; j = i
        while j < n:
            if rows_ok[j]: last = j; gap = 0
            else:
                gap += 1
                if gap > bridge_y: break
            j += 1
        runs.append((i, last, int(strong[i:last+1].sum())))
        i = last + gap + 1
    if not runs: return None
    best = max(runs, key=lambda r: r[2])
    ry0 = y_lo + best[0]; ry1 = y_lo + best[1]
    sub = alpha[ry0:ry1+1, x_lo:x_hi+1] >= 40
    cc = sub.sum(axis=0)
    cols_ok = cc >= col_min
    cruns = []
    n = len(cols_ok); i = 0
    while i < n:
        if not cols_ok[i]: i += 1; continue
        last = i; gap = 0; j = i
        while j < n:
            if cols_ok[j]: last = j; gap = 0
            else:
                gap += 1
                if gap > bridge_x: break
            j += 1
        cruns.append((i, last))
        i = last + gap + 1
    if not cruns: return None
    cbest = max(cruns, key=lambda r: r[1]-r[0])
    gx0 = x_lo + cbest[0]; gx1 = x_lo + cbest[1]
    # exact y min/max of strong pixels inside gx0..gx1
    sub2 = alpha[ry0:ry1+1, gx0:gx1+1] >= 40
    yy = np.where(sub2.any(axis=1))[0]
    if len(yy) == 0: return None
    gy0 = ry0 + int(yy[0]); gy1 = ry0 + int(yy[-1])
    gw = gx1 - gx0 + 1; gh = gy1 - gy0 + 1
    cnt = int(alpha[gy0:gy1+1, gx0:gx1+1].__ge__(40).sum())
    print(f"bbox: x {gx0}..{gx1} (w={gw}), y {gy0}..{gy1} (h={gh}), strong_px={cnt}")
    if not (min_w <= gw <= max_w and min_h <= gh <= max_h and cnt >= min_cnt):
        return None
    return (gx0, gy0, gx1, gy1)

print("=== TOP detect ===")
ta = extract_alpha(4, 236, 30, 610, "top")
tb = bbox_from_alpha(ta, 4, 236, 30, 610, 4, 2, 6, 10, 50, 500, 18, 150, 90)

print("=== BOTTOM detect ===")
ba = extract_alpha(264, 475, 40, 600, "bot")
bb = bbox_from_alpha(ba, 264, 475, 40, 600, 3, 2, 5, 8, 40, 500, 12, 90, 50)

outY = Y0.copy()
outUV = UV0.copy()

def draw_scaled_glyph(alpha_full, box, outX0, outY0, outW, outH):
    gx0, gy0, gx1, gy1 = box
    gw = gx1 - gx0 + 1; gh = gy1 - gy0 + 1
    srcA = alpha_full[gy0:gy1+1, gx0:gx1+1].astype(np.float32)
    # bilinear resize
    dstA = np.zeros((outH, outW), dtype=np.float32)
    for oy in range(outH):
        fy = (oy + 0.5) * gh / outH - 0.5
        y0 = int(np.floor(fy)); wy = fy - y0
        y0c = np.clip(y0, 0, gh-1); y1c = np.clip(y0+1, 0, gh-1)
        for ox in range(outW):
            fx = (ox + 0.5) * gw / outW - 0.5
            x0 = int(np.floor(fx)); wx = fx - x0
            x0c = np.clip(x0, 0, gw-1); x1c = np.clip(x0+1, 0, gw-1)
            v = (srcA[y0c,x0c]*(1-wx)*(1-wy) + srcA[y0c,x1c]*wx*(1-wy) +
                 srcA[y1c,x0c]*(1-wx)*wy + srcA[y1c,x1c]*wx*wy)
            dstA[oy, ox] = v
    yy, xx = np.where(dstA > 8)
    for y, x in zip(yy, xx):
        yv = int(round(dstA[y, x] * 245.0 / 255.0))
        outY[outY0 + y, outX0 + x] = yv

topBandBot = 0
if tb:
    gx0, gy0, gx1, gy1 = tb
    # probe down from gy1+24 for dark card bottom in [gx0+20, gx1-20]
    b1 = max(112, gy1 + 24)
    ty1 = b1
    for y in range(b1, 176):
        if (Y0[y, gx0+20:gx1-20] < 135).mean() < 0.45:
            ty1 = y - 1
            break
        ty1 = y
    bandBot = min(176, max(b1, ty1 + 6))
    bandBot += bandBot & 1  # make even
    topBandBot = bandBot
    print(f"TOP band: y=0..{bandBot-1} (height={bandBot}), orig capsule bottom probe ty1={ty1}, b1={b1}")
    # fill black Y=0 UV=128 in [0, bandBot)
    outY[0:bandBot, :] = 0
    outUV[0:bandBot//2, :] = 128
    outW = (gx1 - gx0 + 1) * 72 // 100
    outH = (gy1 - gy0 + 1) * 72 // 100
    ox0 = 320 - outW // 2
    oy0 = (bandBot - outH) // 2
    draw_scaled_glyph(ta, tb, ox0, oy0, outW, outH)
    print(f"TOP scaled glyph: {outW}x{outH} at x {ox0}..{ox0+outW-1}, y {oy0}..{oy0+outH-1}")

botBandTop = 480
if bb:
    gx0, gy0, gx1, gy1 = bb
    bandTop = min(gy0 - 22, 384)
    bandTop = max(352, min(392, bandTop))
    bandTop &= ~1  # even
    botBandTop = bandTop
    print(f"BOTTOM band: y={bandTop}..479 (height={480-bandTop})")
    outY[bandTop:480, :] = 0
    outUV[bandTop//2:240, :] = 128
    outW = (gx1 - gx0 + 1) * 72 // 100
    outH = (gy1 - gy0 + 1) * 72 // 100
    ox0 = 320 - outW // 2
    oy0 = bandTop + (480 - bandTop - outH) // 2
    draw_scaled_glyph(ba, bb, ox0, oy0, outW, outH)
    print(f"BOT scaled glyph: {outW}x{outH} at x {ox0}..{ox0+outW-1}, y {oy0}..{oy0+outH-1}")

# Verify middle corridor byte-identical
midY_same = np.array_equal(outY[topBandBot:botBandTop, :], Y0[topBandBot:botBandTop, :])
midUV_same = np.array_equal(outUV[topBandBot//2:botBandTop//2, :], UV0[topBandBot//2:botBandTop//2, :])
print("middle corridor Y identical:", midY_same, "UV identical:", midUV_same)
# Residual navy check just below top band
navy_below = ((outY[topBandBot:topBandBot+8, :] < 90).mean())
print("mean dark fraction just below top band (0..8 rows):", round(float(navy_below), 4))

# Save before/after side-by-side image (map from NV12 to RGB for visual check)
def nv12_to_rgb(Y, UV):
    u = UV[:, 0::2].repeat(2,0).repeat(2,1).astype(float) - 128.0
    v = UV[:, 1::2].repeat(2,0).repeat(2,1).astype(float) - 128.0
    y = Y.astype(float)
    R = y + 1.402*v
    G = y - 0.344*u - 0.714*v
    B = y + 1.772*u
    return np.clip(np.stack([R,G,B], axis=-1), 0, 255).astype(np.uint8)

rgb_before = nv12_to_rgb(Y0, UV0)
rgb_after = nv12_to_rgb(outY, outUV)
comp = np.concatenate([rgb_before, rgb_after], axis=0)
Image.fromarray(comp).save(ROOT / "recon_4953_before_after.png")

# ASCII of AFTER at fine vertical resolution (10px per row, 16px per col) to inspect glyph placement
print("\n=== AFTER ASCII (12 cols chars per 192px? full width 640 / 16 = 40 cols, 12px height) ===")
chars = " .:-=+*#%@"
for y in range(0, 480, 12):
    line = ""
    for x in range(0, 640, 16):
        v = int(outY[y:y+12, x:x+16].mean() / 256 * len(chars))
        line += chars[min(len(chars)-1, v)]
    print(f"{y:3d}: {line}")
