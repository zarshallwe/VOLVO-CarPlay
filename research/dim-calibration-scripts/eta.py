import os
import numpy as np
from PIL import Image

d = os.path.join(os.environ["TEMP"], "dim_analysis")

# 1. ETA bar height in other1: find rows of light text inside ETA card area x 640..930
im = np.array(Image.open(os.path.join(d,"other1.jpg")).convert("RGB")).astype(int)
# ETA card background is dark translucent slate over blue map: look at column strip x=860..900 average RGB by row for y 345..405
for y in range(348, 406, 2):
    rgb = im[y, 880:910].mean(axis=0).round(0)
    print(f"y={y}: {rgb}")

# 2. Source ETA card height from analysis.png 01 CID screenshot
an = np.array(Image.open(os.path.join(d,"analysis.png")).convert("RGB")).astype(int)
R,G,B = an[:,:,0],an[:,:,1],an[:,:,2]
blue = (B>90)&(B-R>40)
# CID screenshot area in 01 panel: find blue bounding
sub = blue[400:980, 40:570]
ys, xs = np.where(sub)
print("analysis 01 blue box: x", xs.min()+40, xs.max()+40, "y", ys.min()+400, ys.max()+400)
