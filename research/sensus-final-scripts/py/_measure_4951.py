from PIL import Image
import numpy as np
import pathlib

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
for name in ["img4951.jpg"]:
    p = ROOT / name
    if not p.exists():
        print(name, "missing")
        continue
    im = Image.open(p).convert("RGB")
    print("=== ", name, "size", im.size)
    a = np.asarray(im, dtype=np.float32)
    # find bright map area (lum > 180) in left half
    lum_all = a.mean(axis=2)
    # find top status bar 12C and bottom 位置 etc by vertical profile near cluster x center
    # scan x 700..1500 for strong bright map band
    for y in range(1000, 2300, 20):
        row = lum_all[y, 750:1450]
        print(f"y={y}: meanLum={row.mean():.0f}, frac>170={(row>170).mean():.2f}, meanRGB={tuple(a[y,750:1450].mean(axis=0).astype(int))}")
