from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

OUT_DIR = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\apple_icons')
OUT_DIR.mkdir(parents=True, exist_ok=True)


def cubic(p0, p1, p2, p3, n=90):
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def make_apple_icon(out_px: int) -> Image.Image:
    S = out_px * 8
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)

    pad = S * 27.0 / 176.0
    rad = S * 22.0 / 176.0
    dr.rounded_rectangle([pad, pad, S - pad, S - pad], radius=rad, fill=(0, 0, 0, 255))

    cx = S * 0.495
    cy = S * 0.560
    u = S * 0.226  # body half-width unit: full width ~ 2.04*u = 0.46*S (~67% of black tile width)

    top_hollow = (cx, cy - 0.40 * u)
    seg1 = cubic(top_hollow, (cx + 0.48 * u, cy - 0.78 * u), (cx + 1.03 * u, cy - 0.72 * u), (cx + 1.02 * u, cy - 0.22 * u))
    seg2 = cubic(seg1[-1], (cx + 1.06 * u, cy + 0.22 * u), (cx + 0.86 * u, cy + 0.74 * u), (cx + 0.55 * u, cy + 0.87 * u))
    seg3 = cubic(seg2[-1], (cx + 0.30 * u, cy + 0.97 * u), (cx + 0.14 * u, cy + 0.85 * u), (cx, cy + 0.83 * u))
    right_half = seg1 + seg2[1:] + seg3[1:]
    left_half = [(2 * cx - x, y) for (x, y) in reversed(right_half[:-1])]
    dr.polygon(right_half + left_half, fill=(255, 255, 255, 255))

    # Short curved stem
    stem_pts = cubic((cx - 0.015 * u, cy - 0.41 * u), (cx + 0.0 * u, cy - 0.60 * u), (cx + 0.03 * u, cy - 0.72 * u), (cx + 0.08 * u, cy - 0.83 * u), n=30)
    sw = 0.052 * u
    stem_left = [(x - sw, y) for (x, y) in stem_pts]
    stem_right = [(x + sw, y) for (x, y) in reversed(stem_pts)]
    dr.polygon(stem_left + stem_right, fill=(255, 255, 255, 255))

    # Plump curved leaf on upper right
    leaf_base = (cx + 0.03 * u, cy - 0.70 * u)
    leaf_tip = (cx + 0.64 * u, cy - 1.06 * u)
    leaf_upper = cubic(leaf_base, (cx + 0.18 * u, cy - 1.06 * u), (cx + 0.50 * u, cy - 1.12 * u), leaf_tip, n=45)
    leaf_lower = cubic(leaf_tip, (cx + 0.50 * u, cy - 0.74 * u), (cx + 0.20 * u, cy - 0.58 * u), leaf_base, n=45)
    dr.polygon(leaf_upper + leaf_lower[1:], fill=(255, 255, 255, 255))

    return im.resize((out_px, out_px), Image.Resampling.LANCZOS)


for name, sz in [('tile.png', 176), ('tile_icon.png', 176), ('icon.png', 84), ('app_pane.png', 84), ('mini.png', 80)]:
    make_apple_icon(sz).save(OUT_DIR / name)

make_apple_icon(256).save(OUT_DIR / 'preview_large.png')

# Verify solid white pixel ratio on black tile for 176 icon and check symmetry of apple body width
a = np.asarray(Image.open(OUT_DIR / 'tile.png').convert('RGBA'))
white = (a[:, :, 3] > 200) & (a[:, :, 0] > 200)
ys, xs = np.nonzero(white)
print('tile white shape bbox:', (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())),
      'width frac of 176 canvas:', round((xs.max() - xs.min() + 1) / 176, 3),
      'width frac of black tile (122px):', round((xs.max() - xs.min() + 1) / 122, 3))
for n in ['tile.png', 'icon.png', 'mini.png', 'app_pane.png', 'tile_icon.png']:
    arr = np.asarray(Image.open(OUT_DIR / n).convert('RGBA'))
    assert np.array_equal(arr[:, :, 0], arr[:, :, 1]) and np.array_equal(arr[:, :, 0], arr[:, :, 2])
print('OK: all 5 icons generated and pure grayscale.')
