from PIL import Image
import numpy as np
import pathlib

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
a = np.asarray(Image.open(ROOT / "img4954.jpg").convert("RGB"), dtype=np.float32)

# 1. Find card horizontal extents at clean rows (y=3120 inside turn card near text? use y=3070 and y=3750)
for y in [3020, 3070, 3650, 3780, 4050]:
    row = a[y, 450:3400]
    lum = row.mean(axis=1)
    # card bg has lum ~ 40..62 (grey-blue), black gap lum < 28
    is_card = lum > 31
    xs = np.where(is_card)[0] + 450
    cl = []
    for x in xs:
        if not cl or x > cl[-1][1] + 4: cl.append([int(x), int(x)])
        else: cl[-1][1] = int(x)
    print(f"y={y} card runs (lum>31): {[c for c in cl if c[1]-c[0]>25]}")

# 2. Find album cover bright square in top-right of music card (around x 2300..2750, y 3050..3550)
sub = a[3000:3600, 2200:2800].mean(axis=2)
# bright pixels > 190
rows = (sub > 180).sum(axis=1)
cols = (sub > 180).sum(axis=0)
ry = np.where(rows > 120)[0] + 3000
cx = np.where(cols > 120)[0] + 2200
print("album cover bright bbox approx: x", cx.min(), cx.max(), "y", ry.min(), ry.max(), "w,h:", cx.max()-cx.min(), ry.max()-ry.min())

# Also precise row/col extent of cover by scanning where bright cover region starts/ends
# Print top/bottom cover edge at x center of cover
xc = int((cx.min() + cx.max()) / 2)
for y in range(ry.min()-25, ry.min()+25, 4):
    print(f"cover top y={y}: lum={a[y, xc-10:xc+10].mean():.1f}")
for y in range(ry.max()-25, ry.max()+25, 4):
    print(f"cover bot y={y}: lum={a[y, xc-10:xc+10].mean():.1f}")
yc = int((ry.min() + ry.max()) / 2)
for x in range(cx.min()-25, cx.min()+25, 4):
    print(f"cover left x={x}: lum={a[yc-10:yc+10, x].mean():.1f}")
for x in range(cx.max()-25, cx.max()+25, 4):
    print(f"cover right x={x}: lum={a[yc-10:yc+10, x].mean():.1f}")
