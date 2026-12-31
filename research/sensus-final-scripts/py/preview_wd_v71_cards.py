from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
SOURCE = ROOT / "v63_eta_reference_1219.jpg"
OUTPUT = ROOT / "wd_v71_card_preview_aligned.png"

img = Image.open(SOURCE).convert("RGB").resize((1428, 1071), Image.Resampling.LANCZOS)

# Layout simulation only: hide the photographed grey native card in its own
# footprint. The rest of the photographed map and its geometry are untouched.
patch = img.crop((650, 470, 1074, 556))
img.paste(patch, (650, 378))

d = ImageDraw.Draw(img)
FONT_LIGHT = r"C:\Windows\Fonts\msyhl.ttc"
FONT_REGULAR = r"C:\Windows\Fonts\msyh.ttc"


def font(size, regular=False):
    return ImageFont.truetype(FONT_REGULAR if regular else FONT_LIGHT, size)


def top_notch(box, radius, fill):
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, radius=radius, fill=fill)
    d.rectangle((x0, y0, x1, y0 + radius), fill=fill)


def bottom_notch(box, radius, fill):
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, radius=radius, fill=fill)
    d.rectangle((x0, y1 - radius, x1, y1), fill=fill)


def thin_turn_icon(cx, cy, size):
    # Icon diameter matches the 29 px distance font; the font itself is unchanged.
    r = size // 2
    line = (232, 235, 232)
    d.arc((cx - r, cy - r, cx + r, cy + r), 36, 328, fill=line, width=2)
    d.line((cx - r // 2, cy + r // 3, cx + r // 2, cy - r // 2), fill=line, width=2)
    d.line((cx, cy - r // 2, cx + r // 2, cy - r // 2, cx + r // 2, cy), fill=line, width=2, joint="curve")


def tw(text, f):
    return int(round(d.textlength(text, font=f)))


d.text((46, 34), "WD/V71 窄薄黑框布局模拟（非实车效果）", font=font(30, True), fill=(245, 246, 243))
d.text((46, 82), "框按内容收紧、字号不变｜转向图标与文字同高｜仅原生灰卡区域做隐藏示意", font=font(21), fill=(183, 195, 196))
d.text((46, 120), "卡片文字与 ETA 数字均为布局示例", font=font(20), fill=(112, 203, 165))

black = (3, 5, 6)
white = (232, 235, 232)

# Both frames share the same 360 px width and centre. Fonts remain unchanged.
frame_w, frame_cx = 360, 860

# Top: wider than the cramped draft, with comfortable gaps between icon and text.
f_distance = font(29)
f_instruction = font(25)
icon_size = 29
gap_a, gap_b = 20, 24
top_content = icon_size + gap_a + tw("52 米", f_distance) + gap_b + tw("进入数码街", f_instruction)
top_x0 = frame_cx - frame_w // 2
top_x1 = top_x0 + frame_w
top_y0, top_y1 = 378, 426
top_notch((top_x0, top_y0, top_x1, top_y1), 12, black)
cy = (top_y0 + top_y1) // 2
x = frame_cx - top_content // 2
thin_turn_icon(x + icon_size // 2, cy, icon_size)
x += icon_size + gap_a
d.text((x, cy), "52 米", font=f_distance, fill=white, anchor="lm")
x += tw("52 米", f_distance) + gap_b
d.text((x, cy), "进入数码街", font=f_instruction, fill=white, anchor="lm")

# ETA: same left/right edges as the top frame, same 25 px font and 42 px height.
f_eta = font(25)
eta_items = ("14:22 到达", "55 分钟", "48 公里")
eta_gap = 16
eta_content = sum(tw(t, f_eta) for t in eta_items) + eta_gap * 2
eta_x0, eta_x1 = top_x0, top_x1
eta_y0, eta_y1 = 732, 774
bottom_notch((eta_x0, eta_y0, eta_x1, eta_y1), 11, black)
cy = (eta_y0 + eta_y1) // 2
x = frame_cx - eta_content // 2
for i, text in enumerate(eta_items):
    d.text((x, cy), text, font=f_eta, fill=white, anchor="lm")
    x += tw(text, f_eta)
    if i + 1 < len(eta_items):
        x += eta_gap

img.save(OUTPUT)
print(OUTPUT)
print(f"top_frame={top_x1-top_x0}x{top_y1-top_y0}, eta_frame={eta_x1-eta_x0}x{eta_y1-eta_y0}")
