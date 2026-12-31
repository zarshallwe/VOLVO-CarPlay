import os, math
import numpy as np
from PIL import Image

d = os.path.join(os.environ["TEMP"], "dim_analysis")

def load(n):
    return np.array(Image.open(os.path.join(d,n)).convert("RGB")).astype(int)

def col_profile(im, x_from, x_to, y1, y2, label):
    R,G,B = im[y1:y2, x_from:x_to, 0], im[y1:y2, x_from:x_to, 1], im[y1:y2, x_from:x_to, 2]
    br = (B - R).mean(axis=0)
    # find where br crosses 25 (up and down) -> segments longer than 15px
    above = br > 25
    segs=[]; i=0
    while i < len(above):
        if above[i]:
            j=i
            while j < len(above) and above[j]: j+=1
            if j-i >= 10: segs.append((i+x_from, j-1+x_from, round(float(br[i:j].mean()),1)))
            i=j
        else:
            i+=1
    print(label, "blue segments (x_start,x_end,mean B-R):", segs)

def row_profile(im, y_from, y_to, x1, x2, label):
    R,G,B = im[y_from:y_to, x1:x2, 0], im[y_from:y_to, x1:x2, 1], im[y_from:y_to, x1:x2, 2]
    br = (B - R).mean(axis=1)
    above = br > 25
    segs=[]; i=0
    while i < len(above):
        if above[i]:
            j=i
            while j < len(above) and above[j]: j+=1
            if j-i >= 5: segs.append((i+y_from, j-1+y_from, round(float(br[i:j].mean()),1)))
            i=j
        else:
            i+=1
    print(label, "blue row segments (y_start,y_end,mean B-R):", segs)

# outer tick ring radius via angular coverage without moving center
def ring_scan(im, cx, cy, side):
    R,G,B = im[:,:,0], im[:,:,1], im[:,:,2]
    mx = np.maximum(np.maximum(R,G),B); mn = np.minimum(np.minimum(R,G),B)
    white = (mn > 100) & (mx - mn < 50)
    wd = white.copy()
    for dy in range(-2,3):
        for dx in range(-2,3):
            wd |= np.roll(np.roll(white, dy, axis=0), dx, axis=1)
    if side == "left":
        th = np.linspace(math.radians(125), math.radians(235), 400)
    else:
        th = np.linspace(math.radians(-55), math.radians(55), 400)
    out=[]
    for r in range(115, 210, 3):
        xs = np.round(cx + r*np.cos(th)).astype(int)
        ys = np.round(cy + r*np.sin(th)).astype(int)
        out.append((r, round(float(wd[ys,xs].mean()),2)))
    peaks = sorted(out, key=lambda t:-t[1])[:5]
    print(f"ring scan {side} c=({cx},{cy}) top5 (r,cov):", peaks)

im_o1 = load("other1.jpg")
im_o2 = load("other2.jpg")
im_m = load("mine_cluster.jpg")

ring_scan(im_o1, 400, 292, "left")
ring_scan(im_o1, 1075, 280, "right")
ring_scan(im_o2, 405, 360, "left")
ring_scan(im_o2, 1155, 350, "right")
ring_scan(im_m, 238, 1125, "left")
ring_scan(im_m, 830, 1148, "right")

col_profile(im_o1, 480, 1080, 160, 380, "other1")
col_profile(im_o2, 500, 1100, 210, 465, "other2")
col_profile(im_m, 320, 760, 1040, 1220, "mine")

row_profile(im_o1, 100, 430, 650, 900, "other1")
row_profile(im_o2, 150, 520, 660, 960, "other2")
row_profile(im_m, 990, 1280, 450, 620, "mine")
