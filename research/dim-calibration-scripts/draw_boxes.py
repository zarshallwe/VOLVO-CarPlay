import os
from PIL import Image, ImageDraw, ImageFont

d = os.path.join(os.environ["TEMP"], "dim_analysis")
im = Image.open(os.path.join(d, "analysis.png")).convert("RGB")
# crop around 01 panel screenshot with some margin
crop = im.crop((20, 380, 600, 1030))
scale = 1.4
crop = crop.resize((int(crop.width*scale), int(crop.height*scale)), Image.LANCZOS)
dr = ImageDraw.Draw(crop)
font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 20)

ox, oy = 20, 380
# Source screen mapped rect in original image: x0=60, y0=424, w=484, h=554 for 748x856
sx0, sy0, sw, sh = 60, 424, 484, 554
def rect_src(x0, y0, x1, y1, color, label, label_above=True):
    X0 = (sx0 + x0*(sw/748) - ox)*scale
    X1 = (sx0 + x1*(sw/748) - ox)*scale
    Y0 = (sy0 + y0*(sh/856) - oy)*scale
    Y1 = (sy0 + y1*(sh/856) - oy)*scale
    for off in range(3):
        dr.rectangle([X0-off, Y0-off, X1+off, Y1+off], outline=color)
    ly = Y0 - 30 if label_above else Y1 + 8
    dr.rectangle([X0, ly-2, X0+dr.textlength(label, font=font)+10, ly+26], fill=(15,20,30))
    dr.text((X0+5, ly), label, fill=color, font=font)

# 0.2.0: 640x480 centered -> x=54..694, y=188..668
rect_src(54, 188, 694, 668, (255, 210, 60), "0.2.0: x54-694, y188-668 (640x480)")
# Proposed for 340x300 (1.133): full width 748, h=660, y=38..698
rect_src(0, 38, 748, 698, (60, 255, 150), "For 340x300: x0-748, y38-698 (748x660)")
# Others inferred: 748 wide x ~570 tall (for 1.3:1 target)
rect_src(0, 130, 748, 700, (80, 200, 255), "Others inferred: y130-700 (h~570)", label_above=False)

out = os.path.join(r"<LOCAL_USER>\Doubao\chats\2026-12-28\new-chat", "取景框参数对比.png")
crop.save(out)
print("saved:", out, crop.size)
