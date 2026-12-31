from pathlib import Path
from PIL import Image
import numpy as np
import hashlib

wf = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_final')
for src_name, dst_name in [('brand_volvo.png', 'brand_volvo_centered.png'), ('brand_vocao.png', 'brand_vocao_centered.png')]:
    im = Image.open(wf / 'assets' / src_name).convert('RGBA')
    arr = np.asarray(im)
    ys, xs = np.nonzero(arr[:, :, 3] > 0)
    minx, maxx, miny, maxy = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    dx = int(round((im.width - 1) / 2.0 - (minx + maxx) / 2.0))
    dy = int(round((im.height - 1) / 2.0 - (miny + maxy) / 2.0))
    out = Image.new('RGBA', im.size, (0, 0, 0, 0))
    out.paste(im, (dx, dy))  # paste outside canvas is clipped cleanly, never wraps around
    arr2 = np.asarray(out)
    ys2, xs2 = np.nonzero(arr2[:, :, 3] > 0)
    cx = (xs2.min() + xs2.max()) / 2.0
    cy = (ys2.min() + ys2.max()) / 2.0
    assert abs(cx - (im.width - 1) / 2.0) <= 0.5, (src_name, cx)
    assert abs(cy - (im.height - 1) / 2.0) <= 0.5, (src_name, cy)
    # Verify pixels themselves are unchanged, just translated: compare cropped region content
    crop_orig = im.crop((minx, miny, maxx + 1, maxy + 1))
    nminx, nminy = minx + dx, miny + dy
    crop_new = out.crop((nminx, nminy, nminx + crop_orig.width, nminy + crop_orig.height))
    assert np.array_equal(np.asarray(crop_orig), np.asarray(crop_new)), 'pixel content altered!'
    dst = wf / 'assets' / dst_name
    out.save(dst)
    print(dst_name, 'size:', out.size, 'orig bbox:', (minx, miny, maxx, maxy), 'shift:', (dx, dy),
          'new center:', (cx, cy), 'expected:', ((im.width - 1) / 2, (im.height - 1) / 2),
          'sha256:', hashlib.sha256(dst.read_bytes()).hexdigest())
