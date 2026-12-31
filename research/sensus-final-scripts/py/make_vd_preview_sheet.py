import pathlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont

R = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
OUT = R / "vd_nv12_verify"


def split_nv12(buf):
    raw = np.frombuffer(buf, dtype=np.uint8)
    y = raw[:640 * 480].reshape(480, 640)
    uv = raw[640 * 480:].reshape(240, 640)
    u = np.repeat(np.repeat(uv[:, 0::2], 2, axis=0), 2, axis=1)
    v = np.repeat(np.repeat(uv[:, 1::2], 2, axis=0), 2, axis=1)
    return y, u, v


def nv12_to_rgb(y, u, v):
    yf = y.astype(np.float32); uf = u.astype(np.float32) - 128; vf = v.astype(np.float32) - 128
    rr = np.clip(yf + 1.402 * vf, 0, 255)
    gg = np.clip(yf - 0.344 * uf - 0.714 * vf, 0, 255)
    bb = np.clip(yf + 1.772 * uf, 0, 255)
    return np.stack([rr, gg, bb], axis=-1).astype(np.uint8)


def lens_with_bars(raw):
    y, u, v = split_nv12(raw)
    rgb = nv12_to_rgb(y, u, v)
    rgb[:34, :] = 8
    rgb[414:, :] = 8
    return Image.fromarray(rgb)


vc_raw = (OUT / "vc_old_on_base_out.nv12").read_bytes()
vd_raw = (OUT / "vd_real_4986_opt.nv12").read_bytes()
im_vc = lens_with_bars(vc_raw)
im_vd = lens_with_bars(vd_raw)

font_path = r"C:\Windows\Fonts\msyh.ttc"
if not pathlib.Path(font_path).exists():
    font_path = r"C:\Windows\Fonts\simhei.ttf"
f_title = ImageFont.truetype(font_path, 28)
f_sub = ImageFont.truetype(font_path, 21)
f_small = ImageFont.truetype(font_path, 18)

W, H = 760, 1440
s = Image.new("RGB", (W, H), (24, 26, 30))
d = ImageDraw.Draw(s)

d.text((W // 2, 26), "VD / V45  转向卡「刘海屏」效果预览", font=f_title, fill=(245, 245, 245), anchor="ma")
d.text((W // 2, 68), "真 C++ NV12 引擎在实车帧上的离线渲染（非实车实拍）", font=f_small, fill=(175, 180, 190), anchor="ma")

# 1. Full VD view
d.text((W // 2, 110), "① 新版完整仪表可视区（顶部刘海 + 底部配套圆角胶囊）", font=f_sub, fill=(150, 235, 175), anchor="ma")
s.paste(im_vd.crop((50, 0, 590, 450)), (W // 2 - 270, 146))   # 540x450 clean framing
d.text((W // 2, 608), "上下成对、宽度一致，两侧各留地图边距；原生黑栏（时间/温度/里程）不动", font=f_small, fill=(190, 195, 205), anchor="ma")

# 2. Old vs new notch zoomed crops (stacked vertically, non-overlapping)
d.text((W // 2, 656), "② 新旧同帧放大对比（转向图标从碎点 → 完整圆环）", font=f_sub, fill=(235, 225, 180), anchor="ma")
crop = (130, 28, 510, 212)  # 380x184
z_old = im_vc.crop(crop)
z_new = im_vd.crop(crop)
s.paste(z_old, (W // 2 - 190, 696))
d.text((W // 2, 892), "旧版 VC：440px 超宽扁条、1:1 大字、左下角圆环碎成点", font=f_small, fill=(235, 150, 150), anchor="ma")

s.paste(z_new, (W // 2 - 190, 932))
d.text((W // 2, 1128), "新版 VD：268px 刘海圆角、图标与字协调、底部圆角黑胶囊", font=f_small, fill=(150, 235, 175), anchor="ma")

# 3. Single-line auto shrink
d.text((W // 2, 1182), "③ 只有一行提示时：刘海自动收矮，上下留白对称、不留空腔", font=f_sub, fill=(210, 210, 220), anchor="ma")
im_r1 = Image.open(OUT / "vd_row1_only_card_out.png")
s.paste(im_r1.crop((140, 28, 500, 132)), (W // 2 - 180, 1222))

d.text((W // 2, 1396), "注：底图蓝点为高德当前输出；仪表路线视角见正文说明", font=f_small, fill=(150, 155, 165), anchor="ma")

out_png = OUT / "VD_V45_notch_preview.png"
s.save(out_png)
print("Saved clean preview:", out_png, out_png.stat().st_size)
