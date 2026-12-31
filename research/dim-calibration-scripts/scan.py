import os
import numpy as np
from PIL import Image

d = os.path.join(os.environ["TEMP"], "dim_analysis")

def scan_h(name, y, x1, x2, step=3):
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    chars=[]
    for x in range(x1, x2, step):
        r,g,b = im[y, x]
        if b > 85 and b-r > 35: c='B'
        elif g > 120 and g-r > 40: c='G'
        elif r>140 and g>140 and b>140: c='W'
        elif max(r,g,b) < 45: c='.'
        else: c='-'
        chars.append(c)
    # compress into runs
    runs=[]; s=x1; pc=chars[0]
    for i,c in enumerate(chars[1:],1):
        if c!=pc:
            runs.append(f"{pc}:{s}-{x1+i*step-1}({(i)*step}px)" if i*step>6 else f"{pc}@{s}")
            s = x1+i*step; pc=c
    runs.append(f"{pc}:{s}-{x2}({(x2-s)}px)")
    print(f"{name} H y={y}:")
    print("  " + " ".join(runs))

def scan_v(name, x, y1, y2, step=3):
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    chars=[]
    for y in range(y1, y2, step):
        r,g,b = im[y, x]
        if b > 85 and b-r > 35: c='B'
        elif g > 120 and g-r > 40: c='G'
        elif r>140 and g>140 and b>140: c='W'
        elif max(r,g,b) < 45: c='.'
        else: c='-'
        chars.append(c)
    runs=[]; s=y1; pc=chars[0]
    for i,c in enumerate(chars[1:],1):
        if c!=pc:
            runs.append(f"{pc}:{s}-{y1+i*step-1}({i*step}px)" if i*step>6 else f"{pc}@{s}")
            s = y1+i*step; pc=c
    runs.append(f"{pc}:{s}-{y2}({y2-s}px)")
    print(f"{name} V x={x}:")
    print("  " + " ".join(runs))

scan_h("other1.jpg", 200, 460, 1080, 2)
scan_h("other1.jpg", 350, 460, 1080, 2)
scan_v("other1.jpg", 700, 90, 440, 2)
scan_h("other2.jpg", 336, 500, 1100, 2)
scan_v("other2.jpg", 750, 150, 530, 2)
scan_h("mine_cluster.jpg", 1120, 300, 760, 2)
scan_v("mine_cluster.jpg", 540, 980, 1290, 2)
