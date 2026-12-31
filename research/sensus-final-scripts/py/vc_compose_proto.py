# -*- coding: utf-8 -*-
# Reference prototype for VC dim_compact.h (NV12 compositor logic verified on real 640x480 cluster frame).
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

R = r"<LOCAL_USER>\AppData\Local\Temp\sensus_final"


def luma(a):
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def local_hmin(A, rad=8):
    h, w = A.shape
    out = np.empty_like(A)
    for x in range(w):
        out[:, x] = A[:, max(0, x - rad):min(w, x + rad + 1)].min(axis=1)
    return out


def clusters_from_bool(act, y0, min_hits_unused=0, max_gap=5, min_h=10):
    res = []
    n = len(act)
    y = 0
    while y < n:
        while y < n and not act[y]:
            y += 1
        if y >= n:
            break
        s = y
        last = y
        gap = 0
        yy = y
        while yy < n:
            if act[yy]:
                last = yy
                gap = 0
            else:
                gap += 1
                if gap > max_gap:
                    break
            yy += 1
        if last - s + 1 >= min_h:
            res.append((y0 + s, y0 + last))
        y = last + gap + 1
    return res


def to_bw_luma(rgb_patch, lo=180.0, hi=204.0):
    yl = luma(rgb_patch)
    out = np.empty_like(yl)
    m1 = yl <= lo
    m3 = yl >= hi
    m2 = ~(m1 | m3)
    out[m1] = 6.0
    out[m3] = 246.0
    out[m2] = 6.0 + (yl[m2] - lo) * 240.0 / (hi - lo)
    return np.clip(np.stack([out, out, out], axis=-1), 0, 255)


def run_on_frame(arr, mode="B1"):
    Y = luma(arr)
    Yhmin = local_hmin(Y, 8)
    glyph = (Y >= 182) & ((Y - Yhmin) >= 38)
    glyphStrong = (Y >= 192) & (Yhmin <= 145)
    glyphE = (Y >= 214) & (Yhmin <= 175)

    # Map brightness reference in mid corridor
    mapL = float(Y[195:330, 210:430].mean())
    cutT = min(172.0, mapL - 36.0)
    bfrac = (Y[34:240, 180:460] < cutT).mean(axis=1)
    runs = clusters_from_bool(bfrac >= 0.60, 34, max_gap=6, min_h=40)
    if not runs:
        return arr.copy(), {"ok": False}
    cy0, cy1 = runs[0]
    colfrac = (Y[cy0 + 8:cy1 - 6, 120:520] < cutT).mean(axis=0)
    xs = np.where(colfrac >= 0.65)[0] + 120
    if len(xs) == 0:
        return arr.copy(), {"ok": False}
    cx0, cx1 = int(xs.min()), int(xs.max())

    cnt_top = glyphStrong[:, cx0 + 8:cx1 - 7].sum(axis=1)[max(34, cy0 + 2):min(238, cy1 - 4) + 1]
    top_clusters = clusters_from_bool(cnt_top >= 4, max(34, cy0 + 2), max_gap=5, min_h=10)
    if not top_clusters:
        return arr.copy(), {"ok": False}

    # Main blue marker row band (largest blue cluster in map corridor)
    bblue = arr[..., 2] - arr[..., 0]
    blue_cnt = ((bblue > 85) & (arr[..., 2] > 150))[:, 155:485].sum(axis=1)
    runs_b = clusters_from_bool(blue_cnt[cy1 + 5:351] >= 8, cy1 + 5, max_gap=4, min_h=6)
    main_b = max(runs_b, key=lambda r: r[1] - r[0]) if runs_b else (cy1 + 75, cy1 + 100)
    yblue_lo, yblue_hi = max(cy1 + 6, main_b[0] - 18), min(352, main_b[1] + 20)

    clean_src_rows = [yy for yy in range(cy1 + 6, 362) if yy < yblue_lo or yy > yblue_hi]
    if len(clean_src_rows) < 24:
        clean_src_rows = list(range(cy1 + 6, min(362, cy1 + 90)))

    # ETA glyph line (bottom-most in [310..411])
    ec = clusters_from_bool(glyphE[310:412, 185:455].sum(axis=1) >= 6, 310, max_gap=4, min_h=12)

    dst = arr.copy()
    turn_src = arr.copy()

    # Build top strip A (line 1)
    (a0, a1) = top_clusters[0]
    subA = glyph[a0:a1 + 1, cx0 + 5:cx1 - 5].sum(axis=0)
    axs = np.where(subA >= 2)[0] + (cx0 + 5)
    ax0, ax1 = int(axs.min()), int(axs.max())
    bandA_top = max(cy0, a0 - 4)
    bandA_bot = min(a1 + 5, (top_clusters[1][0] - 6 if len(top_clusters) >= 2 else a1 + 8))
    stripA = to_bw_luma(turn_src[bandA_top:bandA_bot + 1, ax0:ax1 + 1])
    hA, wA = stripA.shape[:2]
    yd_top = 34

    if mode == "B1" and len(top_clusters) >= 2:
        (b0, b1) = top_clusters[1]
        subB = glyph[b0:b1 + 1, cx0 + 5:cx1 - 5].sum(axis=0)
        bxs = np.where(subB >= 2)[0] + (cx0 + 5)
        bx0, bx1 = int(bxs.min()), int(bxs.max())
        bandB_top = max(b0 - 5, a1 + 3)
        bandB_bot = min(b1 + 5, cy1 - 3)
        stripB = to_bw_luma(turn_src[bandB_top:bandB_bot + 1, bx0:bx1 + 1])
        hB, wB = stripB.shape[:2]
        Hstrip = max(hA, hB)
        padx = 20
        maxW = 440
        gap = 8
        for g_try in (26, 22, 18, 14, 10, 6):
            gap = g_try
            if wA + gap + wB + 2 * padx <= maxW:
                break
        total_w = wA + gap + wB + 2 * padx
        xs_dst = max(90, min(550 - total_w, 320 - total_w // 2))
    else:
        Hstrip = hA
        padx = 22
        total_w = wA + 2 * padx
        xs_dst = max(92, min(548 - total_w, 320 - total_w // 2))

    strip_bot = yd_top + Hstrip - 1

    # Restore old turn card box [cx0-2..cx1+2] x [cy0..cy1] with ONE unified vertical row map
    span = cy1 - cy0 + 1
    npool = len(clean_src_rows)
    for yd in range(cy0, cy1 + 1):
        ys = clean_src_rows[((yd - cy0) * npool) // span]
        dst[yd, cx0 - 2:cx1 + 3] = turn_src[ys, cx0 - 2:cx1 + 3]

    # Draw top strip on top
    dst[yd_top:strip_bot + 1, xs_dst:xs_dst + total_w] = 6.0
    if mode == "B1" and len(top_clusters) >= 2:
        offA = (Hstrip - hA) // 2
        offB = (Hstrip - hB) // 2
        dst[yd_top + offA:yd_top + offA + hA, xs_dst + padx:xs_dst + padx + wA] = stripA
        xB = xs_dst + padx + wA + gap
        dst[yd_top + offB:yd_top + offB + hB, xB:xB + wB] = stripB
    else:
        dst[yd_top:yd_top + hA, xs_dst + padx:xs_dst + padx + wA] = stripA

    # ETA flush to row 413
    if ec:
        eg0, eg1 = ec[-1]
        ecols = np.where(glyphE[eg0:eg1 + 1, 190:450].sum(axis=0) >= 3)[0] + 190
        egx0, egx1 = (int(ecols.min()), int(ecols.max())) if len(ecols) else (215, 425)
    else:
        eg0, eg1, egx0, egx1 = 382, 407, 215, 425
    eh_src_top = max(330, (eg0 + eg1) // 2 - 20)
    eh_src_bot = eh_src_top + 40
    ex_crop0 = max(90, egx0 - 24)
    ex_crop1 = min(550, egx1 + 24)
    bw_e = to_bw_luma(turn_src[eh_src_top:eh_src_bot + 1, ex_crop0:ex_crop1 + 1])
    he, we = bw_e.shape[:2]
    edst_top = 413 - he + 1
    erase_top = edst_top
    for yy in range(eg0 - 1, 335, -1):
        if turn_src[yy, 200:440].mean() < mapL - 22:
            erase_top = yy
        else:
            break
    clean_eta_src = [yy for yy in range(max(cy1 + 6, erase_top - 55), erase_top - 2) if yy < yblue_lo or yy > yblue_hi]
    if len(clean_eta_src) < 20:
        clean_eta_src = clean_src_rows[-min(30, len(clean_src_rows)):]
    ne = len(clean_eta_src)
    rows_needed_e = 413 - erase_top + 1
    for yd in range(erase_top, 414):
        ys = clean_eta_src[((yd - erase_top) * ne) // rows_needed_e]
        dst[yd, ex_crop0 - 4:ex_crop1 + 5] = turn_src[ys, ex_crop0 - 4:ex_crop1 + 5]
    ex_dst = int(round(320 - we / 2.0))
    dst[edst_top:414, ex_dst:ex_dst + we] = bw_e

    # Native top/bottom black bars untouched
    dst[:34, :] = 6.0
    dst[414:, :] = 6.0
    info = {
        "ok": True,
        "card_box": [int(cx0), int(cy0), int(cx1), int(cy1)],
        "strip": [int(xs_dst), int(yd_top), int(total_w), int(Hstrip)],
        "eta": [int(ex_dst), int(edst_top), int(we), int(he)],
    }
    return dst, info


def main():
    im = Image.open(os.path.join(R, "rect_4986_base.png")).convert("RGB")
    arr = np.asarray(im).astype(np.float32)
    b1, info1 = run_on_frame(arr, "B1")
    b2, info2 = run_on_frame(arr, "B2")
    orig = arr.copy()
    orig[:34, :] = 6.0
    orig[414:, :] = 6.0
    print("B1:", info1)
    print("B2:", info2)

    Image.fromarray(np.clip(b1, 0, 255).astype(np.uint8)).save(os.path.join(R, "vc_preview_B1_640x480.png"))
    Image.fromarray(np.clip(b2, 0, 255).astype(np.uint8)).save(os.path.join(R, "vc_preview_B2_640x480.png"))

    sheet = Image.new("RGB", (1340, 1640), (22, 24, 30))
    d = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("C:\\Windows\\Fonts\\msyh.ttc", 20)
    font_s = ImageFont.truetype("C:\\Windows\\Fonts\\msyh.ttc", 16)
    y = 14
    rows_info = [
        ("1. VB 实车现状：双行大卡高 140px（顶被状态栏切掉圆角、ETA 灰蓝胶囊未贴下框）", orig, "top140"),
        (f"2. 方案 B1：你说的「拉宽成一排」——两段字 1:1 原大横排同一黑底白字条（高 {info1['strip'][3]}px）贴顶，下方补真实地图", b1, "B1"),
        (f"3. 方案 B2：极简一排——只留第一行转向+距离（高 {info2['strip'][3]}px）贴顶，下方全露地图，ETA 黑底白字贴下框", b2, "B2"),
    ]
    for title, c, tag in rows_info:
        d.text((16, y), title, fill=(238, 240, 248), font=font)
        y += 32
        pic = Image.fromarray(np.clip(c, 0, 255).astype(np.uint8), "RGB")
        sheet.paste(pic, (16, y))
        crop = pic.crop((70, 0, 570, 220))
        sheet.paste(crop, (670, y))
        rx = 658
        d.line([(rx, y + 34), (rx, y + 68)], fill=(255, 210, 60), width=3)
        yb = 173 if tag == "top140" else (34 + (info1["strip"][3] if tag == "B1" else info2["strip"][3]) - 1)
        d.line([(rx, y + yb), (rx, y + yb + 3)], fill=(80, 200, 255), width=4)
        note = "蓝线：原卡底 y=173" if tag == "top140" else f"蓝线：新窄条底 y={yb}"
        d.text((670, y + 224), f"黄段=34px(与状态栏等高) | {note}", fill=(225, 228, 235), font=font_s)
        d.text((670, y + 248), "绿段=ETA 黑条(41px)，底沿 y=413 紧贴 y=414 黑框(零缝隙)", fill=(130, 225, 170), font=font_s)
        d.line([(rx, y + 373), (rx, y + 413)], fill=(80, 220, 130), width=3)
        y += 480 + 20
    sheet.save(os.path.join(R, "vc_card_layout_preview.png"))
    print("Saved all OK")


if __name__ == "__main__":
    main()
