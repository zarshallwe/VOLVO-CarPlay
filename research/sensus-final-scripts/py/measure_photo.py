from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

p = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\user_car_photos')
im = Image.open(p / 'shot1_logo.jpg')
arr = np.asarray(im, dtype=np.uint8)
H, W, _ = arr.shape
print('original size:', W, H)

# Draw a coarse full-screen coordinate grid downscaled to 900x1200 so we can read exact LCD corners
full_small = im.resize((900, 1200))
d = ImageDraw.Draw(full_small)
for x in range(0, 900, 50):
    d.line([(x, 0), (x, 1200)], fill=(0, 220, 0) if x % 100 == 0 else (0, 100, 0))
    if x % 100 == 0:
        d.text((x + 2, 2), str(x * 3024 // 900), fill=(255, 255, 0))
for y in range(0, 1200, 50):
    d.line([(0, y), (900, y)], fill=(0, 220, 0) if y % 100 == 0 else (0, 100, 0))
    if y % 100 == 0:
        d.text((2, y + 2), str(y * 4032 // 1200), fill=(255, 255, 0))
full_small.save(p / 'shot1_full_grid.png')

# Find bright white connected components-ish bounding boxes in rough regions
gray = arr.mean(axis=2)
bright = gray > 200

# Region of logo (middle of screen)
# Let's find all bright pixels in y range [1800, 2600], x range [1100, 2300]
sub = bright[1700:2500, 1100:2300]
ys, xs = np.nonzero(sub)
if len(xs):
    print('Logo bright bbox (orig px): x', xs.min() + 1100, xs.max() + 1100, 'y', ys.min() + 1700, ys.max() + 1700)
    print('Logo center:', (xs.min() + xs.max()) / 2 + 1100, (ys.min() + ys.max()) / 2 + 1700, 'w,h:', xs.max() - xs.min(), ys.max() - ys.min())

# Signature region y [2600, 2900], x [1200, 2200]
sub2 = bright[2600:2900, 1200:2200]
ys2, xs2 = np.nonzero(sub2)
if len(xs2):
    print('Signature bbox: x', xs2.min() + 1200, xs2.max() + 1200, 'y', ys2.min() + 2600, ys2.max() + 2600)
    print('Signature center:', (xs2.min() + xs2.max()) / 2 + 1200, (ys2.min() + ys2.max()) / 2 + 2600)

# Version text region y [1450, 1600], x [1750, 2200]
sub3 = bright[1450:1600, 1750:2200]
ys3, xs3 = np.nonzero(sub3)
if len(xs3):
    print('Version text bbox: x', xs3.min() + 1750, xs3.max() + 1750, 'y', ys3.min() + 1450, ys3.max() + 1450)

# Time text 09:39 region y [1350, 1470], x [1850, 2250]
sub4 = bright[1340:1465, 1850:2250]
ys4, xs4 = np.nonzero(sub4)
if len(xs4):
    print('Time 09:39 bbox: x', xs4.min() + 1850, xs4.max() + 1850, 'y', ys4.min() + 1340, ys4.max() + 1340)

# Scan vertical brightness profile along x=1650 (through logo/screen) to find screen top and bottom borders
col = gray[:, 1650]
bright_rows = np.nonzero(col > 30)[0]
print('screen vertical span rough at x=1650 (rows with gray>30 in 1200..3400):',
      [r for r in range(1200, 3400) if col[r] > 30][:1], [r for r in range(1200, 3400) if col[r] > 30][-1:])
# Print brightness every 20px vertically at x=1500..1600 mean
for y in range(1320, 3300, 40):
    m = gray[y:y+40, 1500:1600].mean()
    if y % 200 == 0 or m > 15:
        pass
