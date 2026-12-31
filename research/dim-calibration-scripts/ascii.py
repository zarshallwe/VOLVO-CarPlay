import os
import numpy as np
from PIL import Image

d = os.path.join(os.environ["TEMP"], "dim_analysis")

def ascii_map(name, box, bw=8, bh=8):
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    x1,y1,x2,y2 = box
    sub = im[y1:y2, x1:x2]
    R,G,B = sub[:,:,0],sub[:,:,1],sub[:,:,2]
    mx=np.maximum(np.maximum(R,G),B); mn=np.minimum(np.minimum(R,G),B)
    blue = (B>85)&(B-R>35)
    white = (mn>110)&(mx-mn<50)
    W = (x2-x1)//bw; H=(y2-y1)//bh
    print(f"=== {name} box={box} cell={bw}x{bh} (x labels every 10 cols = {10*bw}px)")
    # header x hundreds
    hdr1 = "".join(str(((x1 + i*bw)//100)%10) if (i*bw+x1)%100< bw else " " for i in range(W))
    print("    " + hdr1)
    for r in range(H):
        line=[]
        for c in range(W):
            bs = blue[r*bh:(r+1)*bh, c*bw:(c+1)*bw].mean()
            ws = white[r*bh:(r+1)*bh, c*bw:(c+1)*bw].mean()
            if bs > 0.45: ch='#'
            elif bs > 0.18: ch='+'
            elif ws > 0.15: ch='o'
            elif ws > 0.04: ch='.'
            else: ch=' '
            line.append(ch)
        print(f"{y1+r*bh:4d}" + "".join(line))

ascii_map("other1.jpg", (440, 100, 1080, 430), bw=8, bh=8)
ascii_map("mine_cluster.jpg", (300, 980, 780, 1280), bw=8, bh=8)
