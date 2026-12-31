import os
import numpy as np
from PIL import Image

d = os.path.join(os.environ["TEMP"], "dim_analysis")
im = np.array(Image.open(os.path.join(d,"other1.jpg")).convert("RGB")).astype(int)

for label, (x1,y1,x2,y2) in [
    ("main map left", (610,150,700,230)),
    ("main map mid", (780,250,860,320)),
    ("arc inside right ring", (945,275,985,340)),
    ("right dial center-right", (1100,250,1150,320)),
    ("right dial bottom-left outer", (890,360,915,390)),
    ("left dial left-inner", (300,250,340,320)),
    ("left dial right-inner", (490,280,520,330)),
]:
    sub = im[y1:y2, x1:x2].reshape(-1,3)
    print(label, "median RGB:", np.median(sub,axis=0), "mean:", sub.mean(axis=0).round(1))

# print raw pixels along y=290 for x 900..1060 every 4
for x in range(900, 1064, 4):
    r,g,b = im[290, x]
    print(f"{x}:({r},{g},{b})", end="  ")
    if (x-900)//4 % 6 == 5: print()
print()
