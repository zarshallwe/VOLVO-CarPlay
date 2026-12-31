from pathlib import Path
from PIL import Image
import numpy as np
import hashlib

wf = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_final')
out_dir = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
offsets = [(dx, dy) for dx in range(-2, 3) for dy in range(-2, 3) if dx * dx + dy * dy <= 6]

for src, dst in [('brand_volvo.png', 'brand_volvo_centered.png'), ('brand_vocao.png', 'brand_vocao_centered.png')]:
    im = Image.open(wf / 'assets' / src).convert('RGBA')
    a = np.asarray(im).copy()
    H, W = a.shape[:2]
    solid = a[:, :, 3] >= 128
    near = np.zeros_like(solid)
    for dx, dy in offsets:
        y0_src, y1_src = max(0, -dy), min(H, H - dy)
        x0_src, x1_src = max(0, -dx), min(W, W - dx)
        near[y0_src + dy:y1_src + dy, x0_src + dx:x1_src + dx] |= solid[y0_src:y1_src, x0_src:x1_src]
    dust = (a[:, :, 3] > 0) & (~near)
    dust_count = int(dust.sum())
    a[dust, 3] = 0

    ys, xs = np.nonzero(a[:, :, 3] >= 128)
    minx, maxx, miny, maxy = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    dx = int(round((im.width - 1) / 2.0 - (minx + maxx) / 2.0))
    dy = int(round((im.height - 1) / 2.0 - (miny + maxy) / 2.0))
    clean_im = Image.fromarray(a, 'RGBA')
    out = Image.new('RGBA', im.size, (0, 0, 0, 0))
    out.paste(clean_im, (dx, dy))

    o = np.asarray(out)
    ys2, xs2 = np.nonzero(o[:, :, 3] >= 128)
    cx, cy = (xs2.min() + xs2.max()) / 2.0, (ys2.min() + ys2.max()) / 2.0
    assert abs(cx - 219.5) <= 0.5 and abs(cy - 219.5) <= 0.5, (src, cx, cy)

    crop_orig = np.asarray(im.crop((minx, miny, maxx + 1, maxy + 1)))
    crop_new = np.asarray(out.crop((minx + dx, miny + dy, maxx + 1 + dx, maxy + 1 + dy)))
    orig_solid = crop_orig[:, :, 3] >= 128
    assert np.array_equal(crop_orig[orig_solid], crop_new[orig_solid]), 'solid pixel changed!'

    dst_p = wf / 'assets' / dst
    out.save(dst_p)
    print(dst, 'dust removed:', dust_count, 'solid bbox:', (int(xs2.min()), int(ys2.min()), int(xs2.max()), int(ys2.max())),
          'center:', (cx, cy), 'sha256:', hashlib.sha256(dst_p.read_bytes()).hexdigest())
    bg = Image.new('RGBA', out.size, (0, 0, 0, 255))
    Image.alpha_composite(bg, out).convert('RGB').save(out_dir / (dst + '.black.png'))
    bg2 = Image.new('RGBA', im.size, (0, 0, 0, 255))
    Image.alpha_composite(bg2, im).convert('RGB').save(out_dir / (src + '.orig.black.png'))
