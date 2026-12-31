from PIL import Image
import numpy as np
import pathlib

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
a = np.asarray(Image.open(ROOT / "img4953.jpg").convert("RGB"), dtype=np.float32)
lum = a.mean(axis=2)

print("=== Top native status bar in IMG_4953 (y 1220..1262) bright runs (lum>105) ===")
# Note top status bar is on dark background; find bright text/icon columns over y=1222..1258
strip = lum[1222:1258, 600:1450]
colmax = strip.max(axis=0)
xs = np.where(colmax > 105)[0] + 600
runs = []
for x in xs:
    if not runs or x > runs[-1][1] + 8: runs.append([int(x), int(x)])
    else: runs[-1][1] = int(x)
for r in runs:
    print(f"x {r[0]}..{r[1]} (w={r[1]-r[0]+1}, center={(r[0]+r[1])/2:.1f})")

# Group runs into elements (gap < 25 = same element like 13:49 or 12C; gap >= 25 = separate element)
groups = []
for r in runs:
    if not groups or r[0] - groups[-1][1] > 28: groups.append([r[0], r[1]])
    else: groups[-1][1] = r[1]
print("=== Status bar element groups (gap<=28 merged) ===")
p_per_src = (1908.0 - 1296.5) / (471.0 - 9.0)
print(f"scale photo_px per src_px = {p_per_src:.4f}")
for g in groups:
    w_ph = g[1] - g[0] + 1
    print(f"elem photo x {g[0]}..{g[1]}: photo_w={w_ph}, src_w_equiv={w_ph/p_per_src:.1f} src px, center_src_equiv={(g[0]+g[1])/2:.0f} photo")

# Now inspect reconstructed src frame ETA capsule interior text lines
raw = (ROOT / "recon_4953_src.nv12").read_bytes()
W, H = 640, 480
Y0 = np.frombuffer(raw[:W*H], dtype=np.uint8).reshape(H, W).astype(np.int32)
print("\n=== ETA region y=370..465 bright pixel counts per row (thresholds) ===")
for y in range(370, 466, 2):
    row = Y0[y, 120:540]
    c210 = int((row >= 210).sum())
    c225 = int((row >= 225).sum())
    # also list x span of >=215 pixels
    xs2 = np.where(row >= 215)[0] + 120
    span = f"x {xs2.min()}..{xs2.max()}" if len(xs2) else ""
    print(f"y={y:3d}: cnt(Y>=210)={c210:3d}, cnt(Y>=225)={c225:3d}  {span}")

# Turn card interior bright pixels (inside capsule x 120..520, y 25..132): find arrow and text x extents
print("\n=== Turn card interior bright (Y>=180) columns distribution ===")
sub = Y0[25:133, 105:535] >= 180
colcnt = sub.sum(axis=0)
xs3 = np.where(colcnt >= 2)[0] + 105
runs3 = []
for x in xs3:
    if not runs3 or x > runs3[-1][1] + 6: runs3.append([int(x), int(x)])
    else: runs3[-1][1] = int(x)
print("bright glyph/arrow column clusters inside turn card:", [(r[0], r[1], r[1]-r[0]+1) for r in runs3])
yy = np.where(sub.any(axis=1))[0] + 25
print("turn glyph/arrow y span:", yy.min(), yy.max(), "overall x span:", xs3.min(), xs3.max(), "width:", xs3.max()-xs3.min()+1)
