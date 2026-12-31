from PIL import Image
import numpy as np
import pathlib, urllib.request, zipfile, io

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
im = Image.open(ROOT / "img4953.jpg").convert("RGB")
W, H = im.size
a = np.asarray(im, dtype=np.float32)
print("img4953 size", W, H)
# In user preview (approx 4100x3070 display), cluster map was around x 600..1500, y 480..1330 on ~4080 wide -> scale to 5712:
s = W / 4100.0
x_lo, x_hi = int(400*s), int(1700*s)
y_lo, y_hi = int(350*s), int(1450*s)
sub = a[y_lo:y_hi, x_lo:x_hi]
lum = sub.mean(axis=2)
print("crop region lum max/mean:", lum.max(), lum.mean())
# bright map pixels: lum > 170
rows = (lum > 170).mean(axis=1)
cols = (lum > 170).mean(axis=0)
ry = np.where(rows > 0.25)[0] + y_lo
cx = np.where(cols > 0.25)[0] + x_lo
print("bright map y range:", ry.min(), ry.max(), "x range:", cx.min(), cx.max())

# Scan vertical profile at x center of map (avoid text if possible, use two columns: x_left and x_mid)
ymid0, ymid1 = int(ry.min())-40, int(ry.max())+60
for y in range(ymid0, ymid1, 12):
    px = a[y, cx.min()+120:cx.max()-120].mean(axis=0)
    # also fraction of purple-ish mid-tone (blue>red+15 and lum in 90..200)
    band = a[y, cx.min()+120:cx.max()-120]
    b, g, r = band[:,0], band[:,1], band[:,2]
    purp = ((b - r) > 8) & (b > 110) & (r > 80) & (r < 190)
    print(f"y={y:4d}: RGB=({px[0]:.0f},{px[1]:.0f},{px[2]:.0f}) purple_frac={purp.mean():.2f}")

# Horizontal extent of purple turn capsule & ETA capsule
# Find rows with highest purple_frac
band_all = a[ry.min():ry.max(), cx.min():cx.max()]
r_,g_,b_ = band_all[:,:,0], band_all[:,:,1], band_all[:,:,2]
pmask = ((b_-r_)>8) & (b_>110) & (r_>80) & (r_<200)
pf = pmask.mean(axis=1)
best_rows = np.argsort(pf)[-40:] + ry.min()
print("rows with max purple fraction:", sorted(best_rows.tolist()))
# group consecutive rows into turn cluster (top) and eta cluster (bottom)
srows = sorted(best_rows.tolist())
groups = []
for y in srows:
    if not groups or y > groups[-1][1]+5: groups.append([y,y])
    else: groups[-1][1] = y
for gy0, gy1 in groups:
    my = (gy0+gy1)//2
    rowp = pmask[my-ry.min()]
    xs = np.where(rowp)[0] + cx.min()
    # longest cluster
    cl = []
    for x in xs:
        if not cl or x > cl[-1][1]+6: cl.append([int(x),int(x)])
        else: cl[-1][1] = int(x)
    cl = [c for c in cl if c[1]-c[0] > 50]
    print(f"purple group y={gy0}..{gy1}, max_frac={pf.max():.2f}, x clusters: {cl}")
