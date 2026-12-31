from PIL import Image
import numpy as np
import pathlib

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
im4 = Image.open(ROOT / "img4954.jpg").convert("RGB")
a = np.asarray(im4, dtype=np.float32)
W, H = im4.size

# Vertical profiles at several x positions inside the screen
for x in [900, 1300, 1800, 2300, 2700]:
    print(f"=== vertical profile at x={x} ===")
    prev = None
    for y in range(900, 4900, 20):
        c = a[y-4:y+4, x-10:x+10].reshape(-1, 3).mean(axis=0)
        lum = c.mean()
        # print transitions and every 40px
        tag = ""
        if prev is not None and abs(lum - prev) > 18:
            tag = " <== JUMP"
        if y % 40 == 0 or tag:
            print(f"y={y:4d}: RGB=({c[0]:5.1f},{c[1]:5.1f},{c[2]:5.1f}) lum={lum:5.1f}{tag}")
        prev = lum
