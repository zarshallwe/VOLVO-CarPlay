import os, math
import numpy as np
from PIL import Image

d = os.path.join(os.environ["TEMP"], "dim_analysis")

def ring_radius(im, cx0, cy0):
    R,G,B = im[:,:,0], im[:,:,1], im[:,:,2]
    mx = np.maximum(np.maximum(R,G),B); mn = np.minimum(np.minimum(R,G),B)
    white = (mn > 100) & (mx - mn < 50)
    best = (0,0,0,0)
    # angles on right side of left dial (facing map) or left side of right dial: use full circle but only outer ring angles where map doesn't block -> use angles 100..260 deg (left half) for left dial
    th = np.linspace(0, 2*np.pi, 720, endpoint=False)
    for cx in np.arange(cx0-8, cx0+9, 4):
        for cy in np.arange(cy0-8, cy0+9, 4):
            for r in np.arange(110, 235, 1.0):
                xs = np.round(cx + r*np.cos(th)).astype(int)
                ys = np.round(cy + r*np.sin(th)).astype(int)
                # score by fraction of 3px ring thickness hits (dilate white slightly)
                cov = white[np.clip(ys,-0,ys.max()), np.clip(xs,0,xs.max())].mean()
                if cov > best[0]:
                    best = (cov, cx, cy, r)
    return best

def refine_ring(im, cx0, cy0, r0, side):
    R,G,B = im[:,:,0], im[:,:,1], im[:,:,2]
    mx = np.maximum(np.maximum(R,G),B); mn = np.minimum(np.minimum(R,G),B)
    white = (mn > 95) & (mx - mn < 55)
    # dilate by 2 px
    wd = white.copy()
    for dy in range(-2,3):
        for dx in range(-2,3):
            wd |= np.roll(np.roll(white, dy, axis=0), dx, axis=1)
    if side == "left":
        th = np.linspace(math.radians(115), math.radians(245), 360)  # left side of left dial, away from map
    else:
        th = np.linspace(math.radians(-65), math.radians(65), 360)    # right side of right dial
    best = (0,cx0,cy0,r0)
    for cx in np.arange(cx0-15, cx0+16, 2):
        for cy in np.arange(cy0-15, cy0+16, 2):
            for r in np.arange(r0-40, r0+45, 1.0):
                xs = np.round(cx + r*np.cos(th)).astype(int)
                ys = np.round(cy + r*np.sin(th)).astype(int)
                cov = wd[ys, xs].mean()
                if cov > best[0]:
                    best = (cov, cx, cy, r)
    return best

def map_rect(im, roi):
    x1,y1,x2,y2 = roi
    sub = im[y1:y2, x1:x2]
    R,G,B = sub[:,:,0], sub[:,:,1], sub[:,:,2]
    blue = (B > 85) & (B - R > 40) & (B - G > 20)
    # vertical extent of blue per column (max contiguous run)
    vlen = np.zeros(blue.shape[1], dtype=int)
    for j in range(blue.shape[1]):
        col = blue[:,j]
        ys = np.where(col)[0]
        if len(ys)==0: continue
        # max run allowing gaps <= 3
        runs=[]; s=ys[0]; p=ys[0]
        for y in ys[1:]:
            if y > p+4:
                runs.append(p-s); s=y
            p=y
        runs.append(p-s)
        vlen[j] = max(runs)
    maxv = np.percentile(vlen[vlen>50], 80) if (vlen>50).any() else 100
    cols = np.where(vlen > maxv*0.8)[0] + x1
    L, R = cols.min(), cols.max()
    # horizontal blue run per row within L..R
    hlen = []
    for i in range(blue.shape[0]):
        row = blue[i, L-x1:R-x1+1]
        xs = np.where(row)[0]
        if len(xs)==0:
            hlen.append(0); continue
        hlen.append(xs.max()-xs.min()+1)
    hlen = np.array(hlen)
    good = np.where(hlen > (R-L)*0.55)[0] + y1
    T, Bt = good.min(), good.max()
    return L, R, T, Bt

for name, lbox, rbox, mroi in [
    ("other1.jpg", (399.9,293.7), (1070.3,275.2), (515,110,1010,415)),
    ("other2.jpg", (410.6,361.2), (1162.1,347.1), (545,165,1040,505)),
    ("mine_cluster.jpg", (239.6,1121.3), (832.6,1150.8), (375,1000,695,1260)),
]:
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    _, lx, ly, lr = refine_ring(im, *lbox, 160, "left")
    _, rx, ry, rr = refine_ring(im, *rbox, 160, "right")
    L, R, T, B = map_rect(im, mroi)
    Dl, Dr = 2*lr, 2*rr
    outer_left = lx - lr
    outer_right = rx + rr
    total_w = outer_right - outer_left
    inner_gap = (rx - rr) - (lx + lr)
    print(f"=== {name}")
    print(f"left dial: c=({lx},{ly}) r_ring={lr}  right dial: c=({rx},{ry}) r_ring={rr}")
    print(f"map rect: L={L} R={R} T={T} B={B} -> W={R-L}, H={B-T}, W/H={(R-L)/(B-T):.3f}")
    print(f"dial outer span: {outer_left}..{outer_right} (W={total_w:.0f}); inner gap at centerline: {inner_gap:.0f} ({lx+lr:.0f}..{rx-rr:.0f})")
    print(f"map W / outer span = {(R-L)/total_w:.3f}; map W / inner gap = {(R-L)/inner_gap:.3f}; map H / dial diameter = {(B-T)/((Dl+Dr)/2):.3f}")
    # corner distances to dial centers
    for label, (px,py), (cx,cy), rr0 in [
        ("TL-left",(L,T),(lx,ly),lr), ("BL-left",(L,B),(lx,ly),lr),
        ("TR-right",(R,T),(rx,ry),rr), ("BR-right",(R,B),(rx,ry),rr)]:
        dist = math.hypot(px-cx, py-cy)
        print(f"  corner {label}: dist to dial center = {dist:.1f} vs ring r={rr0} -> {'INSIDE ring by '+str(round(rr0-dist,1)) if dist < rr0 else 'outside ring by '+str(round(dist-rr0,1))}")
