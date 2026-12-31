from PIL import Image
import numpy as np
import pathlib

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
im = Image.open(ROOT / "img4953.jpg").convert("RGB")
a = np.asarray(im, dtype=np.float32)
lum = a.mean(axis=2)

# 1. Turn capsule dark-navy mask in region x 650..1350, y 1290..1480
# navy: lum < 80 and B - R > 20
R, G, B = a[..., 0], a[..., 1], a[..., 2]
navy = (lum < 85) & ((B - R) > 22)
print("=== Turn capsule navy rows (x 680..1320) ===")
for y in range(1280, 1470, 6):
    xs = np.where(navy[y, 680:1340])[0] + 680
    if len(xs) > 30:
        # longest contiguous run allowing small text gaps
        runs = []
        for x in xs:
            if not runs or x > runs[-1][1] + 18: runs.append([int(x), int(x)])
            else: runs[-1][1] = int(x)
        best = max(runs, key=lambda r: r[1] - r[0])
        print(f"y={y}: count={len(xs):3d} best_run={best} w={best[1]-best[0]} center={(best[0]+best[1])/2:.1f}")

# 2. Top native black bar: scan at x=1150 (inside turn capsule x range, above capsule) from y=1220 to 1310
print("\n=== Vertical RGB at x=1180 around top bar & window top ===")
for y in range(1220, 1330, 3):
    c = a[y, 1170:1190].mean(axis=0)
    print(f"y={y}: RGB={c.round(1).tolist()} lum={c.mean():.1f}")

# 3. Bottom of 111 window & bottom native bar: scan at x=1050 from y=1860 to 1960
print("\n=== Vertical RGB at x=1050 around bottom window ===")
for y in range(1850, 1980, 4):
    c = a[y, 1040:1060].mean(axis=0)
    print(f"y={y}: RGB={c.round(1).tolist()} lum={c.mean():.1f}")

# 4. ETA light blue-purple bbox: around y 1750..1900, x 750..1220
# light blue-purple: B - R > 30, G - R > 30, R > 105, lum > 140
eta_mask = ((B - R) > 30) & ((G - R) > 30) & (R > 105) & (lum > 140)
print("\n=== ETA light-blue rows (x 700..1250) ===")
for y in range(1750, 1910, 5):
    xs = np.where(eta_mask[y, 700:1250])[0] + 700
    if len(xs) > 30:
        runs = []
        for x in xs:
            if not runs or x > runs[-1][1] + 22: runs.append([int(x), int(x)])
            else: runs[-1][1] = int(x)
        best = max(runs, key=lambda r: r[1] - r[0])
        print(f"y={y}: count={len(xs):3d} best_run={best} w={best[1]-best[0]} center={(best[0]+best[1])/2:.1f}")
