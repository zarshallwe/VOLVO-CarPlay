import numpy as np
from PIL import Image, ImageDraw
from pathlib import Path

p = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
raw = (p / "recon_4953_src.nv12").read_bytes()
W, H = 640, 480
Y = np.frombuffer(raw[:W*H], dtype=np.uint8).reshape(H, W).astype(np.int32)
UV = np.frombuffer(raw[W*H:], dtype=np.uint8).reshape(H//2, W)
U = np.repeat(np.repeat(UV[:, 0::2], 2, axis=1), 2, axis=0)
V = np.repeat(np.repeat(UV[:, 1::2], 2, axis=1), 2, axis=0)

# Integral image helper (int64)
def box_sum(mask, r):
    ii = np.zeros((H + 1, W + 1), dtype=np.int64)
    ii[1:, 1:] = np.cumsum(np.cumsum(mask.astype(np.int64), axis=0), axis=1)
    ys0 = np.clip(np.arange(H) - r, 0, H)
    ys1 = np.clip(np.arange(H) + r + 1, 0, H)
    xs0 = np.clip(np.arange(W) - r, 0, W)
    xs1 = np.clip(np.arange(W) + r + 1, 0, W)
    out = ii[ys1[:, None], xs1[None, :]] - ii[ys0[:, None], xs1[None, :]] - ii[ys1[:, None], xs0[None, :]] + ii[ys0[:, None], xs0[None, :]]
    cnt = ((ys1 - ys0)[:, None] * (xs1 - xs0)[None, :]).astype(np.int64)
    return out, cnt

# White candidate: high luminance and neutral chroma
wmask = (Y >= 198) & (np.abs(U - 128) <= 24) & (np.abs(V - 128) <= 24)
# Dark capsule-body / background pixels (for top dark-blue capsule Y~45, bottom capsule background Y~182)
dark_top = (Y <= 98)
w_cnt, area = box_sum(wmask, 30)      # 61x61 window
d_cnt, _ = box_sum(dark_top, 30)
w_frac = w_cnt / area
d_frac = d_cnt / area

# Criteria for top white glyph on dark background:
# 1) pixel is white, 2) local window has both white strokes (2%..55%) and substantial dark body (>=22%), 3) inside plausible top card zone
ok_top = wmask & (w_frac >= 0.02) & (w_frac <= 0.55) & (d_frac >= 0.22)
ok_top[:4, :] = False
ok_top[170:, :] = False
ok_top[:, :40] = False
ok_top[:, 600:] = False

def report(name, m):
    ys, xs = np.where(m)
    if len(xs) == 0:
        print(name, "EMPTY")
        return
    print(f"{name}: n={len(xs)} bbox x=[{xs.min()}..{xs.max()}] (w={xs.max()-xs.min()+1}), y=[{ys.min()}..{ys.max()}] (h={ys.max()-ys.min()+1})")
    # Row profile summary
    rc = m.sum(axis=1)
    rows = np.where(rc >= 12)[0]
    print("  rows with >=12 white px:", (int(rows.min()), int(rows.max())) if len(rows) else None)

report("TOP ok_top", ok_top)

# Bottom: ETA capsule body is blue-lavender (U~150, V~96, Y~182). White text inside has high local chroma difference vs surroundings:
# Local background chroma: average U,V of NON-white pixels in 31x31 window; inside ETA capsule bg has (U-128) > 12 and (V-128) < -12
# and brightness contrast Y - local_mean_Y >= 25 OR pixel Y>=228 while local non-white mean Y < 195.
nonw = ~wmask
nw_cnt, area31 = box_sum(nonw, 15)
y_nw_sum, _ = box_sum(Y * nonw, 15)
u_nw_sum, _ = box_sum(U * nonw, 15)
v_nw_sum, _ = box_sum(V * nonw, 15)
mean_y = y_nw_sum / np.maximum(nw_cnt, 1)
mean_u = u_nw_sum / np.maximum(nw_cnt, 1)
mean_v = v_nw_sum / np.maximum(nw_cnt, 1)
# Inside blue-lavender capsule: local non-white bg is bluish (mean_u >= 134, mean_v <= 112) and bright-ish (mean_y in 155..205)
ok_bot = wmask & (nw_cnt >= 30) & (mean_u >= 132) & (mean_v <= 114) & ((Y - mean_y) >= 26)
ok_bot[:270, :] = False
ok_bot[472:, :] = False
ok_bot[:, :60] = False
ok_bot[:, 580:] = False
report("BOT ok_bot", ok_bot)

# Save visualization overlay on RGB
im = Image.open(p / "recon_4953_src_rgb.png").convert("RGB")
arr = np.array(im)
out1 = arr.copy()
out1[ok_top] = [255, 0, 0]
out1[ok_bot] = [255, 0, 0]
Image.fromarray(out1).resize((960, 720), Image.Resampling.NEAREST).save(p / "_detect_overlay.png")

# Extract just masks on black bg to check glyphs
vis = np.zeros((H, W, 3), dtype=np.uint8)
vis[ok_top] = [255, 255, 255]
vis[ok_bot] = [255, 255, 255]
Image.fromarray(vis).save(p / "_detect_masks.png")
