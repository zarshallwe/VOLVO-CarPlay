import os
import numpy as np
from PIL import Image

d = os.path.join(os.environ["TEMP"], "dim_analysis")

def prof(name, roi):
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    x1,y1,x2,y2 = roi
    sub = im[y1:y2, x1:x2]
    R,G,B = sub[:,:,0],sub[:,:,1],sub[:,:,2]
    mx = np.maximum(np.maximum(R,G),B); mn = np.minimum(np.minimum(R,G),B)
    white = (mn > 130) & (mx - mn < 40)
    print("===", name)
    # column white counts in left dial zone and right dial zone
    for label, (cx1, cx2) in [("left dial", (x1, (x1+x2)//2)), ("right dial", ((x1+x2)//2, x2))]:
        l1, l2 = cx1-x1, cx2-x1
        wc = white[:, l1:l2].sum(axis=0)
        xs = np.where(wc > 15)[0] + cx1
        if len(xs):
            print(label, "white active x range:", xs.min(), xs.max())
    # horizontal scan at dial mid-height to find dial tick rings: find peaks of whiteness along a few rows
    for y in range(y1+20, y2-20, 40):
        row = white[y-y1]
        xs = np.where(row)[0] + x1
        # group contiguous
        groups = []
        if len(xs):
            s = xs[0]; p = xs[0]
            for x in xs[1:]:
                if x > p+2:
                    if p-s >= 1: groups.append((s,p))
                    s = x
                p = x
            groups.append((s,p))
        # filter outer tick marks: print groups outside center map
        print(f"y={y} white groups (len>=2):", [(a,b) for a,b in groups if b-a>=1][:40])
        if y > y1+120: break

prof("other1.jpg", (230, 90, 1240, 450))
prof("other2.jpg", (200, 130, 1280, 540))
prof("mine_cluster.jpg", (40, 960, 1040, 1300))

# Route line width measurement: sample green pixels, estimate thickness via vertical/horizontal runs
def green_width(name, box):
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    x1,y1,x2,y2 = box
    sub = im[y1:y2, x1:x2]
    R,G,B = sub[:,:,0],sub[:,:,1],sub[:,:,2]
    green = (G > 120) & (G - R > 50) & (G - B > 25)
    print(name, "green px:", green.sum(), "in box", box)
    # horizontal runs of green length 3..60
    hlens = []
    for row in green:
        xs = np.where(row)[0]
        if len(xs)==0: continue
        s=xs[0]; p=xs[0]
        for x in xs[1:]:
            if x != p+1:
                hlens.append(p-s+1); s=x
            p=x
        hlens.append(p-s+1)
    hlens = [h for h in hlens if 2<=h<=80]
    if hlens:
        print("  horizontal green run lengths: median", np.median(hlens), "p25", np.percentile(hlens,25), "p75", np.percentile(hlens,75), "n", len(hlens))

green_width("other1.jpg", (560, 135, 980, 395))
green_width("other2.jpg", (575, 190, 1015, 480))
green_width("mine_cluster.jpg", (400, 1020, 660, 1235))

# ETA bar detection in bottom part of map
def eta_bar(name, box):
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    x1,y1,x2,y2 = box
    sub = im[y1:y2, x1:x2]
    R,G,B = sub[:,:,0],sub[:,:,1],sub[:,:,2]
    mx = np.maximum(np.maximum(R,G),B); mn = np.minimum(np.minimum(R,G),B)
    bar = (mn > 55) & (mx < 140) & (mx - mn < 30)
    rowfrac = bar.mean(axis=1)
    rows = np.where(rowfrac > 0.35)[0]
    if len(rows):
        print(name, "gray bar rows:", rows.min()+y1, rows.max()+y1, "height:", rows.max()-rows.min()+1)
        mid = rows[len(rows)//2]
        xs = np.where(bar[mid])[0]
        print("  bar x at mid:", xs.min()+x1, xs.max()+x1, "width:", xs.max()-xs.min()+1)

eta_bar("other1.jpg", (590, 340, 980, 410))
eta_bar("other2.jpg", (620, 430, 1020, 500))
