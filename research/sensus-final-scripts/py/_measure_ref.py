from PIL import Image
import numpy as np
import pathlib

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
a4 = np.asarray(Image.open(ROOT / "img4954.jpg").convert("RGB"), dtype=np.float32)

# Find exact album cover left/right edges at y=3100 (near top of cover, inside bright area?) -> scan multiple y
for y in [3060, 3120, 3180, 3480, 3540]:
    xs = np.where(a4[y, 2300:3050].mean(axis=1) > 150)[0] + 2300
    if len(xs):
        print(f"cover row y={y}: bright x {xs.min()}..{xs.max()} (w={xs.max()-xs.min()})")

# Measure ref_good layout
r = Image.open(ROOT / "ref_good.jpg").convert("RGB")
ar = np.asarray(r, dtype=np.float32)
print("\n=== ref_good.jpg size:", r.size)
for x in [400, 640, 900]:
    print(f"-- col x={x}")
    prev = None
    for y in range(0, 1707, 15):
        lum = ar[y, x-8:x+8].mean()
        if prev is None or abs(lum - prev) > 22:
            print(f"  y={y:4d}: RGB={ar[y,x-4:x+4].mean(axis=0).round(0).tolist()} lum={lum:.1f} JUMP")
        prev = lum
# horizontal runs at card mid height in ref_good (find from profile first)
