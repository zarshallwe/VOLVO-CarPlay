import os
import numpy as np
from PIL import Image

d = os.path.join(os.environ["TEMP"], "dim_analysis")

def patch_color(name, x1, y1, x2, y2, label):
    im = np.array(Image.open(os.path.join(d,name)).convert("RGB")).astype(int)
    sub = im[y1:y2, x1:x2].reshape(-1,3)
    med = np.median(sub, axis=0)
    print(f"{name} {label} ({x1},{y1})-({x2},{y2}): median RGB = {med}")

for args in [
    (520, 180, 545, 220, "between L dial and map (gap)"),
    (480, 240, 515, 280, "inside L dial right area"),
    (380, 240, 430, 300, "inside L dial center (speed digit area)"),
    (960, 235, 990, 255, "between L-ring and D letter (right dial left-inner)"),
    (1090, 230, 1120, 260, "right of D letter inside R dial"),
    (1045, 350, 1085, 380, "below D inside R dial (0 area)"),
    (1018, 150, 1045, 175, "just above-right of map rect"),
]:
    patch_color("other1.jpg", *args)

# Find map rectangle straight edges: left edge x of blue in 95% of rows, top edge etc.
im = np.array(Image.open(os.path.join(d,"other1.jpg")).convert("RGB")).astype(int)
R,G,B = im[:,:,0],im[:,:,1],im[:,:,2]
blue = (B>85)&(B-R>35)
# For candidate vertical edges: count blue pixels in column for y in 140..390
colcount = blue[140:390, :].sum(axis=0)
# print colcount around transitions
for x in range(530, 560, 2):
    print(f"col {x}: blue count/250 = {colcount[x]}")
print("right side:")
for x in range(990, 1030, 2):
    print(f"col {x}: blue count/250 = {colcount[x]}")
rowcount = blue[:, 600:880].sum(axis=1)
print("top rows:")
for y in range(122, 140, 1):
    print(f"row {y}: blue count/280 = {rowcount[y]}")
print("bottom rows:")
for y in range(396, 414, 1):
    print(f"row {y}: blue count/280 = {rowcount[y]}")
