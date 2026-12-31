from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

p = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\user_car_photos')
im = Image.open(p / 'shot1_logo.jpg')

# LCD corners in original photo coordinates (top-left, top-right, bottom-right, bottom-left)
src_pts = np.array([
    [888, 1385],
    [2112, 1378],
    [2128, 3100],
    [965, 3145],
], dtype=float)

W, H = 768, 1024
dst_pts = np.array([[0, 0], [W, 0], [W, H], [0, H]], dtype=float)

# Compute homography H_mat mapping dst -> src (for PIL perspective transform, which needs inverse mapping coeffs)
# Solve src = Hm @ dst homogeneous
A = []
B = []
for (dx, dy), (sx, sy) in zip(dst_pts, src_pts):
    A.append([dx, dy, 1, 0, 0, 0, -sx*dx, -sx*dy])
    B.append(sx)
    A.append([0, 0, 0, dx, dy, 1, -sy*dx, -sy*dy])
    B.append(sy)
coeffs = np.linalg.solve(np.array(A, dtype=float), np.array(B, dtype=float))
rect = im.transform((W, H), Image.PERSPECTIVE, coeffs, Image.BICUBIC)

d = ImageDraw.Draw(rect)
# Draw center crosshair (red dashed) and thirds
cx, cy = W // 2, H // 2
for x in range(0, W, 16):
    d.line([(x, cy), (x + 8, cy)], fill=(255, 60, 60), width=1)
for y in range(0, H, 16):
    d.line([(cx, y), (cx, y + 8)], fill=(255, 60, 60), width=1)
# Draw bounding rect margin markers
d.rectangle([1, 1, W-2, H-2], outline=(0, 255, 0), width=2)

out = p / 'shot1_rectified.png'
rect.save(out)

arr = np.asarray(im, dtype=np.uint8)
# Also compute rectified coordinates of measured features by forward homography
Hf = np.array([
    [coeffs[0], coeffs[1], coeffs[2]],
    [coeffs[3], coeffs[4], coeffs[5]],
    [coeffs[6], coeffs[7], 1.0]
])
# Hf maps dst -> src; invert to map src -> dst
Hinv = np.linalg.inv(Hf)
def to_rect(x, y):
    v = Hinv @ np.array([x, y, 1.0])
    return v[0] / v[2], v[1] / v[2]

print('Rectified logo center (from raw bbox center 1471, 2118):', to_rect(1471, 2118))
# Measure logo bbox in rectified image directly
rarr = np.asarray(rect).mean(axis=2) > 200
sub = rarr[200:800, 50:650]
ys, xs = np.nonzero(sub)
print('Rectified Logo bbox x:', xs.min()+50, xs.max()+50, 'center x:', (xs.min()+xs.max())/2+50, '(expected 384)')
print('Rectified Logo bbox y:', ys.min()+200, ys.max()+200, 'center y:', (ys.min()+ys.max())/2+200, '(expected 512)')
print('Rectified Logo width:', xs.max()-xs.min(), 'height:', ys.max()-ys.min())

# Signature (left of x=450 in rectified coords)
sub2 = rarr[750:980, 150:500]
ys2, xs2 = np.nonzero(sub2)
if len(xs2):
    print('Rectified Signature bbox x:', xs2.min()+150, xs2.max()+150, 'center x:', (xs2.min()+xs2.max())/2+150, 'y:', (ys2.min()+ys2.max())/2+750)

# Version text
sub3 = rarr[0:180, 500:768]
ys3, xs3 = np.nonzero(sub3)
if len(xs3):
    print('Rectified Version bbox x:', xs3.min()+500, xs3.max()+500, 'y:', ys3.min(), ys3.max(), '(right margin:', 768-(xs3.max()+500), ')')
print('Saved rectified:', out)
