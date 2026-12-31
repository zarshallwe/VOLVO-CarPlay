import os
import numpy as np
from PIL import Image, ImageDraw

d = os.path.join(os.environ["TEMP"], "dim_analysis")

# Save smaller JPGs for visual check
for n in ["grid_other1.png","grid_other2.png","grid_mine_cluster.png"]:
    im = Image.open(os.path.join(d,n))
    im.save(os.path.join(d, n.replace(".png",".jpg")), quality=82)

def analyze(name, roi, y_bands=None):
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    x1,y1,x2,y2 = roi
    sub = im[y1:y2, x1:x2]
    R,G,B = sub[:,:,0],sub[:,:,1],sub[:,:,2]
    mx = np.maximum(np.maximum(R,G),B)
    mn = np.minimum(np.minimum(R,G),B)
    blue = (B > 90) & (B - R > 45) & (B - G > 25)
    white = (mn > 120) & (mx - mn < 45)
    green = (G > 110) & (G - R > 40) & (G - B > 15)
    graybar = (mn > 65) & (mx < 155) & (mx - mn < 25)
    print("=== ", name)
    # map blue per-row extents
    rows = np.where(blue.mean(axis=1) > 0.2)[0]
    print("map rows(y):", rows.min()+y1, rows.max()+y1, "height=", rows.max()-rows.min()+1)
    for frac in [0.1, 0.3, 0.5, 0.7, 0.9]:
        r = rows[int((len(rows)-1)*frac)]
        xs = np.where(blue[r])[0]
        # take longest contiguous run
        runs = []
        start = xs[0]; prev = xs[0]
        for x in xs[1:]:
            if x != prev+1:
                runs.append((start,prev)); start = x
            prev = x
        runs.append((start,prev))
        lr = max(runs, key=lambda t: t[1]-t[0])
        print(f"  row y={r+y1}: longest blue run x={lr[0]+x1}..{lr[1]+x1} width={lr[1]-lr[0]+1}")
    # left/right edge profile by columns
    cols = np.where(blue.mean(axis=0) > 0.2)[0]
    print("map cols(x) with >20% blue:", cols.min()+x1, cols.max()+x1, "width=", cols.max()-cols.min()+1)
    # for each such column find vertical blue extent
    cvals = []
    for c in cols:
        ys = np.where(blue[:,c])[0]
        cvals.append((c+x1, ys.min()+y1, ys.max()+y1))
    cvals = np.array(cvals)
    print("  left 10 cols top/bottom:", cvals[:10].tolist())
    print("  right 10 cols top/bottom:", cvals[-10:].tolist())
    return blue, white, green, graybar

analyze("other1.jpg", (200, 60, 1250, 500))
analyze("other2.jpg", (200, 100, 1280, 600))
analyze("mine_cluster.jpg", (30, 930, 1050, 1330))
