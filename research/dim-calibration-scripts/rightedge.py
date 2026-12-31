import os
import numpy as np
from PIL import Image

d = os.path.join(os.environ["TEMP"], "dim_analysis")

def runs_of(pred, coords):
    out=[]; i=0; n=len(pred)
    while i<n:
        if pred[i]:
            j=i
            while j<n and pred[j]: j+=1
            out.append((int(coords[i]), int(coords[j-1])))
            i=j
        else: i+=1
    return out

for name, xr in [("other1.jpg",(880,1260)), ("other2.jpg",(960,1300))]:
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    R,G,B = im[:,:,0],im[:,:,1],im[:,:,2]
    mx=np.maximum(np.maximum(R,G),B); mn=np.minimum(np.minimum(R,G),B)
    white = (mn>110)&(mx-mn<50)
    blue = (B>85)&(B-R>35)
    xs = np.arange(xr[0], xr[1])
    print("====", name)
    for y in range(150, 460, 20):
        w = runs_of(white[y, xr[0]:xr[1]], xs)
        b = [s for s in runs_of(blue[y, xr[0]:xr[1]], xs) if s[1]-s[0]>20]
        print(f"y={y}: long blue={b}  white={w[:12]}")
