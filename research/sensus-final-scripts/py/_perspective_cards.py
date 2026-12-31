from PIL import Image
import numpy as np
import pathlib

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")

def find_quad_and_rect(path, name, top_y_guess, bot_y_guess):
    im = Image.open(path).convert("RGB")
    a = np.asarray(im, dtype=np.float32)
    lum = a.mean(axis=2)
    H, W = lum.shape
    # Scan horizontal extent of CarPlay bright map near top (map is bright, car bezel is black)
    # Find leftmost and rightmost bright pixels at several rows in the map area
    print(f"=== {name} ({W}x{H}) ===")
    pts_top = []
    for y in range(int(top_y_guess), int(top_y_guess + (bot_y_guess-top_y_guess)*0.4), 40):
        row = lum[y]
        # map area luminance > 150
        xs = np.where(row > 150)[0]
        if len(xs) > 200:
            # take longest contiguous run allowing small gaps
            runs = []
            for x in xs:
                if not runs or x > runs[-1][1] + 15: runs.append([int(x), int(x)])
                else: runs[-1][1] = int(x)
            longest = max(runs, key=lambda r: r[1]-r[0])
            print(f"  map row y={y}: bright x {longest[0]}..{longest[1]} (w={longest[1]-longest[0]})")

if __name__ == "__main__":
    find_quad_and_rect(ROOT / "img4954.jpg", "IMG_4954 (UQ)", 1300, 2800)
    find_quad_and_rect(ROOT / "ref_good.jpg", "ref_good (11:49)", 200, 800)
