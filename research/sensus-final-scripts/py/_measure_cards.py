from PIL import Image
import numpy as np
import pathlib

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")

# 1. Analyze ref_good.jpg (the comfortable reference)
ref = Image.open(ROOT / "ref_good.jpg").convert("RGB")
W, H = ref.size
print("ref_good size", W, H)
ra = np.asarray(ref, dtype=np.float32)
# Downsample ASCII map of ref_good to understand layout
bh, bw = H // 64, W // 48
for by in range(0, H - bh + 1, bh):
    line = ""
    for bx in range(0, W - bw + 1, bw):
        b = ra[by:by+bh, bx:bx+bw].reshape(-1, 3).mean(axis=0)
        lum = b.mean()
        if lum < 32: ch = " "
        elif lum < 65: ch = "."      # dark grey card
        elif lum < 120: ch = ":"
        elif lum < 180: ch = "+"
        else: ch = "#"               # bright map / white
        line += ch
    print(f"{by:4d} |{line}")

# 2. Analyze IMG_4954 (center screen close-up)
im4 = Image.open(ROOT / "img4954.jpg").convert("RGB")
W4, H4 = im4.size
print("img4954 size", W4, H4)
a4 = np.asarray(im4, dtype=np.float32)
bh, bw = H4 // 80, W4 // 56
for by in range(0, H4 - bh + 1, bh):
    line = ""
    for bx in range(0, W4 - bw + 1, bw):
        b = a4[by:by+bh, bx:bx+bw].reshape(-1, 3).mean(axis=0)
        lum = b.mean()
        if lum < 32: ch = " "
        elif lum < 62: ch = "."      # dark grey dashboard cards
        elif lum < 110: ch = ":"
        elif lum < 175: ch = "+"
        else: ch = "#"
        line += ch
    print(f"{by:4d} |{line}")
