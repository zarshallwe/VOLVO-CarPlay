import os
from PIL import Image, ImageDraw, ImageFont
import numpy as np

d = os.path.join(os.environ["TEMP"], "dim_analysis")

def grid_img(name, box=None, scale=1, step=50):
    im = Image.open(os.path.join(d, name)).convert("RGB")
    if box:
        im = im.crop(box)
        ox, oy = box[0], box[1]
    else:
        ox, oy = 0, 0
    if scale != 1:
        im = im.resize((int(im.width*scale), int(im.height*scale)), Image.LANCZOS)
    dr = ImageDraw.Draw(im)
    W, H = im.size
    x0 = (ox // step) * step
    for x in range(x0, ox + int(W/scale) + step, step):
        if x < ox: continue
        px = int((x - ox)*scale)
        dr.line([(px,0),(px,H)], fill=(255,255,0), width=1)
        dr.text((px+2, 2), str(x), fill=(255,255,0))
    y0 = (oy // step) * step
    for y in range(y0, oy + int(H/scale) + step, step):
        if y < oy: continue
        py = int((y - oy)*scale)
        dr.line([(0,py),(W,py)], fill=(255,255,0), width=1)
        dr.text((2, py+2), str(y), fill=(255,255,0))
    out = os.path.join(d, "grid_" + name.replace(".jpg",".png"))
    im.save(out)
    return out

print(grid_img("other1.jpg", scale=1, step=50))
print(grid_img("other2.jpg", scale=1, step=50))
print(grid_img("mine_cluster.jpg", box=(0,900,1080,1360), scale=1, step=50))

# Blue map mask measurement
for name, roi in [("other1.jpg",(350,80,1120,500)), ("other2.jpg",(400,130,1150,560)), ("mine_cluster.jpg",(250,950,800,1300))]:
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    x1,y1,x2,y2 = roi
    sub = im[y1:y2, x1:x2]
    R,G,B = sub[:,:,0], sub[:,:,1], sub[:,:,2]
    mask = (B > 90) & (B - R > 45) & (B - G > 25)
    colfrac = mask.mean(axis=0)
    rowfrac = mask.mean(axis=1)
    cols = np.where(colfrac > 0.25)[0]
    rows = np.where(rowfrac > 0.25)[0]
    print(name, "blue cols", (cols.min()+x1, cols.max()+x1) if len(cols) else None, "rows", (rows.min()+y1, rows.max()+y1) if len(rows) else None)
    # per-row extent at middle band
    if len(rows):
        ym = rows[len(rows)//2]
        c2 = np.where(mask[ym])[0]
        print("  mid row y=", ym+y1, "blue x span:", c2.min()+x1, c2.max()+x1, "frac cols>0.25 range:", cols.min()+x1, cols.max()+x1)
