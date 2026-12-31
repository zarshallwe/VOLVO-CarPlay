from PIL import Image
import numpy as np
import pathlib

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
a = np.asarray(Image.open(ROOT / "img4953.jpg").convert("RGB"), dtype=np.float32)

# Geometry in photo:
# Window quad top y_ptop = 1296.5 corresponds to src row 0.01875*480 = 9.0
# Window quad bot y_pbot = 1908.0 corresponds to src row 0.98125*480 = 471.0
y_ptop, y_pbot = 1296.5, 1908.0
s_top_src, s_bot_src = 9.0, 471.0
# Center x of src x=320 in photo at y_photo: measured turn capsule center ~1010 at y=1380, dx/dy slope ~0.11
# scale in photo px per src px: vertical visible span = (1908.0-1296.5)/(471-9) = 1.3232 photo px per src px
p_per_src_y = (y_pbot - y_ptop) / (s_bot_src - s_top_src)  # 1.3232
# horizontal perspective scale ~ same as vertical (cover/square check earlier gave 1.02)
p_per_src_x = p_per_src_y

def sample_photo(px, py):
    # bilinear sample
    x0 = np.floor(px).astype(np.int32); y0 = np.floor(py).astype(np.int32)
    fx = (px - x0)[..., None]; fy = (py - y0)[..., None]
    x0 = np.clip(x0, 0, a.shape[1]-2); y0 = np.clip(y0, 0, a.shape[0]-2)
    c00 = a[y0, x0]; c10 = a[y0, x0+1]; c01 = a[y0+1, x0]; c11 = a[y0+1, x0+1]
    return (c00*(1-fx) + c10*fx)*(1-fy) + (c01*(1-fx) + c11*fx)*fy

ys = np.arange(480, dtype=np.float32)
xs = np.arange(640, dtype=np.float32)
XX, YY = np.meshgrid(xs, ys)
# map YY (src row) -> photo y
PY = np.where(YY < s_top_src,
              y_ptop + (YY - s_top_src) * ((y_ptop - 1265.0)/s_top_src),  # for unseen top rows 0..8 extrapolate using top bar edge
              np.where(YY <= s_bot_src,
                       y_ptop + (YY - s_top_src) * (y_pbot - y_ptop) / (s_bot_src - s_top_src),
                       y_pbot + (YY - s_bot_src)))
# For unseen rows 0..8: fill from row 9 (same capsule/edge) so we don't sample native bar into src.
PY_clamped = np.clip(PY, y_ptop + (9.0 - s_top_src), y_pbot)
# center line x_src=320 -> photo x_c(Y_src) = 1010 + 0.10*(y_photo - 1380)
Xc = 1010.0 + 0.10 * (PY_clamped - 1380.0)
# horizontal perspective scale slightly grows downward by ~2%: negligible, use linear local scale
PX = Xc + (XX - 320.0) * p_per_src_x

rgb = sample_photo(PX, PY_clamped)
# White balance normalize using bright map reference (~242,252,246) -> neutral 240
gain = np.array([240.0/235.0, 240.0/250.0, 240.0/243.0], dtype=np.float32)
rgb_wb = np.clip(rgb * gain, 0, 255)

# Convert to BT.601 full range NV12 (Y 0..255, U/V 0..255 offset 128)
R, G, B = rgb_wb[..., 0], rgb_wb[..., 1], rgb_wb[..., 2]
Yf = 0.299*R + 0.587*G + 0.114*B
Uf = 128.0 - 0.168736*R - 0.331264*G + 0.5*B
Vf = 128.0 + 0.5*R - 0.418688*G - 0.081312*B

Y = np.clip(np.round(Yf), 0, 255).astype(np.uint8)
# 2x2 average UV
U2 = Uf.reshape(240, 2, 320, 2).mean(axis=(1, 3))
V2 = Vf.reshape(240, 2, 320, 2).mean(axis=(1, 3))
UV = np.empty((240, 640), dtype=np.uint8)
UV[:, 0::2] = np.clip(np.round(U2), 0, 255).astype(np.uint8)
UV[:, 1::2] = np.clip(np.round(V2), 0, 255).astype(np.uint8)
nv12_bytes = Y.tobytes() + UV.tobytes()
out_path = ROOT / "recon_4953_src.nv12"
out_path.write_bytes(nv12_bytes)
print("saved", out_path, len(nv12_bytes), "bytes")

# Verify reconstructed source-frame card positions:
navy_src = (Y < 90) & ((U2.repeat(2,0).repeat(2,1)[:480] - 128) > 12)  # B > R roughly: B-R ~ 2.2*(U-128)? check via UV B-R formula: B-R = 1.772*U + ... simpler use rgb_wb
b_minus_r = rgb_wb[..., 2] - rgb_wb[..., 0]
lum_s = Y.astype(float)
navy_s = (lum_s < 90) & (b_minus_r > 22)
print("=== Reconstructed src: turn navy rows ===")
for y in range(0, 160, 6):
    cols = np.where(navy_s[y, 80:560])[0] + 80
    print(f"y_src={y:3d}: navy_count={len(cols):3d}" + (f" x {cols.min()}..{cols.max()}" if len(cols) else ""))

eta_s = (b_minus_r > 30) & (Y > 150) & (rgb_wb[...,0] < 190)
print("=== Reconstructed src: ETA rows ===")
for y in range(360, 480, 6):
    cols = np.where(eta_s[y, 80:560])[0] + 80
    print(f"y_src={y:3d}: eta_count={len(cols):3d}" + (f" x {cols.min()}..{cols.max()}" if len(cols) else ""))

# Save reconstructed source RGB preview (so we can inspect layout via ascii)
Image.fromarray(rgb_wb.astype(np.uint8)).save(ROOT / "recon_4953_src_rgb.png")
# ASCII overview of luminance (40 cols x 24 rows)
chars = " .:-=+*#%@"
for y in range(0, 480, 20):
    line = ""
    for x in range(0, 640, 16):
        block = lum_s[y:y+20, x:x+16]
        v = int(block.mean() / 256 * len(chars))
        line += chars[min(len(chars)-1, v)]
    print(f"{y:3d}: {line}")
