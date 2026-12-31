import os, random, math
import numpy as np
from PIL import Image

d = os.path.join(os.environ["TEMP"], "dim_analysis")
random.seed(42)

def fit_circle(pts):
    # algebraic least squares circle fit: x^2+y^2 = a*x + b*y + c
    x = pts[:,0].astype(float); y = pts[:,1].astype(float)
    A = np.stack([x, y, np.ones_like(x)], axis=1)
    b = x*x + y*y
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    a, bb, c = sol
    cx, cy = a/2, bb/2
    r = math.sqrt(c + cx*cx + cy*cy)
    return cx, cy, r

def ransac_circle(pts, iters=3000, tol=3.0, r_range=(100,260)):
    best = None; best_in = -1
    n = len(pts)
    for _ in range(iters):
        idx = np.random.choice(n, 3, replace=False)
        p = pts[idx].astype(float)
        # circumcircle
        (x1,y1),(x2,y2),(x3,y3) = p
        temp = x2*x2 + y2*y2
        bc = (x1*x1 + y1*y1 - temp) / 2
        cd = (temp - x3*x3 - y3*y3) / 2
        det = (x1 - x2)*(y2 - y3) - (x2 - x3)*(y1 - y2)
        if abs(det) < 1e-3: continue
        cx = (bc*(y2 - y3) - cd*(y1 - y2)) / det
        cy = ((x1 - x2)*cd - (x2 - x3)*bc) / det
        r = math.hypot(cx-x1, cy-y1)
        if not (r_range[0] <= r <= r_range[1]): continue
        dist = np.abs(np.hypot(pts[:,0]-cx, pts[:,1]-cy) - r)
        inl = (dist < tol).sum()
        if inl > best_in:
            best_in = inl; best = (cx, cy, r)
    cx, cy, r = best
    dist = np.abs(np.hypot(pts[:,0]-cx, pts[:,1]-cy) - r)
    inl_pts = pts[dist < tol+1.5]
    return fit_circle(inl_pts), len(inl_pts)

def find_dials(name, left_box, right_box, r_range):
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    R,G,B = im[:,:,0], im[:,:,1], im[:,:,2]
    mx = np.maximum(np.maximum(R,G),B); mn = np.minimum(np.minimum(R,G),B)
    white = (mn > 115) & (mx - mn < 45)
    res = []
    for box in (left_box, right_box):
        x1,y1,x2,y2 = box
        ys, xs = np.where(white[y1:y2, x1:x2])
        pts = np.stack([xs+x1, ys+y1], axis=1)
        (cx,cy,r), nin = ransac_circle(pts, r_range=r_range)
        print(f"{name} dial box {box}: center=({cx:.1f},{cy:.1f}) r={r:.1f} inliers={nin}/{len(pts)}")
        res.append((cx,cy,r))
    return res

d1 = find_dials("other1.jpg", (250,130,560,460), (920,130,1220,460), (130,210))
d2 = find_dials("other2.jpg", (240,150,540,540), (1000,150,1280,540), (130,220))
dm = find_dials("mine_cluster.jpg", (70,970,400,1260), (660,980,1000,1300), (110,170))
