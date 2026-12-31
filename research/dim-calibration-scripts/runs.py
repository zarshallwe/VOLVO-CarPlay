import os
import numpy as np
from PIL import Image

d = os.path.join(os.environ["TEMP"], "dim_analysis")
im = np.array(Image.open(os.path.join(d,"other1.jpg")).convert("RGB")).astype(int)
R,G,B = im[:,:,0],im[:,:,1],im[:,:,2]
blue = (B>85)&(B-R>35)

def runs1d(arr, coords):
    out=[]; i=0; n=len(arr)
    while i<n:
        if arr[i]:
            j=i
            while j<n and arr[j]: j+=1
            out.append((int(coords[i]), int(coords[j-1])))
            i=j
        else: i+=1
    return out

ys = np.arange(110, 420)
for x in [545, 560, 580, 600, 650, 750, 850, 920, 960, 990, 1005, 1015]:
    rs = runs1d(blue[110:420, x], ys)
    rs = [r for r in rs if r[1]-r[0] >= 3]
    print(f"x={x}: blue y-runs = {rs}")

xs = np.arange(500, 1040)
for y in [136, 150, 200, 250, 300, 350, 395, 402]:
    rs = runs1d(blue[y, 500:1040], xs)
    rs = [r for r in rs if r[1]-r[0] >= 5]
    print(f"y={y}: blue x-runs = {rs}")
