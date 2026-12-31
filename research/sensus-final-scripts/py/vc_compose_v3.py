# -*- coding: utf-8 -*-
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


def clusters_from_bool(act, y0, max_gap=5, min_h=10):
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


def bw_lut(yl, lo, hi, peak=246.0):
    out = np.empty_like(yl)
    m1 = yl <= lo
    m3 = yl >= hi
    m2 = ~(m1 | m3)
    out[m1] = 6.0
    out[m3] = peak
    out[m2] = 6.0 + (yl[m2] - lo) * (peak - 6.0) / (hi - lo)
    return out


def to_bw(rgb_patch, lo=180.0, hi=204.0):
    g = bw_lut(luma(rgb_patch), lo, hi)
    return np.clip(np.stack([g, g, g], axis=-1), 0, 255)


def detect_boxes(arr):
    Y = luma(arr)
    Yhmin = local_hmin(Y, 8)
    glyphStrong = (Y >= 192) & (Yhmin <= 145)
    glyphWide = (Y >= 182) & ((Y - Yhmin) >= 38)
    glyphE = (Y >= 214) & (Yhmin <= 175)

    mapL = float(Y[195:330, 210:430].mean())
    cutT = min(172.0, mapL - 36.0)
    bfrac = (Y[34:240, 180:460] < cutT).mean(axis=1)
    runs = clusters_from_bool(bfrac >= 0.60, 34, max_gap=6, min_h=40)
    if not runs:
        return None
    cy0, cy1 = runs[0]
    colfrac = (Y[cy0 + 8:cy1 - 6, 120:520] < cutT).mean(axis=0)
    xs = np.where(colfrac >= 0.65)[0] + 120
    if len(xs) == 0:
        return None
    cx0, cx1 = int(xs.min()), int(xs.max())
    # Always draw strip starting at y=34, but source card top may be < cy0; use strip top = cy0 (34)
    top0 = max(34, cy0 + 2)
    top1 = min(238, cy1 - 4)
    cnt_top = glyphStrong[:, cx0 + 8:cx1 - 7].sum(axis=1)[top0:top1 + 1]
    top_clusters = clusters_from_bool(cnt_top >= 4, top0, max_gap=5, min_h=10)
    if not top_clusters:
        return None

    # ETA glyph cluster bottom-most in [310..411]
    ec = clusters_from_bool(glyphE[310:412, 185:455].sum(axis=1) >= 6, 310, max_gap=4, min_h=12)
    if not ec:
        return None
    eg0, eg1 = ec[-1]
    # ETA glass horizontal span using median across rows [eg0-10 .. 408] where row is glass
    g_rows = []
    for yy in range(max(330, eg0 - 12), 409):
        rowdark = Y[yy, 125:515] < (mapL - 20)
        idx = np.where(rowdark)[0] + 125
        if len(idx) and (idx.max() - idx.min() > 200):
            # longest contiguous run of dark allowing 4px gaps
            s = idx[0]
            p = idx[0]
            best = (s, s)
            for v in idx[1:]:
                if v - p > 5:
                    if p - s > best[1] - best[0]:
                        best = (s, p)
                    s = v
                p = v
            if p - s > best[1] - best[0]:
                best = (s, p)
            g_rows.append(best)
    if g_rows:
        glassX0 = int(np.percentile([r[0] for r in g_rows], 25))
        glassX1 = int(np.percentile([r[1] for r in g_rows], 75))
    else:
        glassX0, glassX1 = eg0 - 10 + 320 - 160, 480
    # ETA glass vertical top: scan up from eg0 while row mean < mapL - 18
    ey0 = eg0
    for yy in range(eg0, 330, -1):
        if Y[yy, 210:430].mean() < mapL - 18:
            ey0 = yy
        else:
            break

    return {
        "mapL": mapL, "card": (cx0, cy0, cx1, cy1),
        "top_clusters": top_clusters, "glyph": glyphWide, "glyphE": glyphE,
        "eta_glyph": (eg0, eg1), "eta_glass_x": (glassX0, glassX1), "eta_top": ey0,
        "Y": Y,
    }


def restore_from_pool(dst, src, x0, x1, y0, y1, pool, map_yd_base, map_span, orig_rows=None):
    """Fill rectangle [y0..y1]x[x0..x1] using unified vertical row mapping srcY(yd) from clean pool."""
    if y1 < y0 or x1 < x0 or not pool:
        return
    npool = len(pool)
    # precompute ys per yd so all x use same source row (no mirroring, no repeated text chunks)
    ys_map = {}
    for yd in range(map_yd_base, map_yd_base + map_span):
        idx = ((yd - map_yd_base) * npool) // map_span
        ys_map[yd] = pool[max(0, min(npool - 1, idx))]
    for yd in range(y0, y1 + 1):
        ys = ys_map.get(yd)
        if ys is None:
            # outside base span: nearest pool row contiguously after/before
            ys = pool[0] if yd < map_yd_base else pool[-1]
            ys = max(0, min(479, ys + (yd - (map_yd_base if yd < map_yd_base else map_yd_base + map_span - 1))))
        dst[yd, x0:x1 + 1] = src[ys, x0:x1 + 1]
    # Light 3-row vertical crossfade ONLY on rows where ys_map jumps by >2 rows, to hide row-skip seams without blurring fine detail
    prev_ys = None
    for yd in range(max(y0, map_yd_base), min(y1, map_yd_base + map_span - 1) + 1):
        ys = ys_map[yd]
        if prev_ys is not None and abs(ys - prev_ys) > 2:
            # crossfade using ys_prev and ys over 4 rows centered at yd-1..yd
            yp = ys_map[max(y0, yd - 2)]
            yc = ys
            for k in range(4):
                dy = yd - 2 + k
                if y0 <= dy <= y1:
                    a = (k + 1) / 5.0
                    dst[dy, x0:x1 + 1] = (1 - a) * src[yp, x0:x1 + 1] + a * src[yc, x0:x1 + 1]
        prev_ys = ys


def run_frame(arr, mode="B1"):
    b = detect_boxes(arr)
    if b is None:
        return arr.copy(), {"ok": False}
    Y = b["Y"]
    cx0, cy0, cx1, cy1 = b["card"]
    tcs = b["top_clusters"]
    glyph, glyphE = b["glyph"], b["glyphE"]
    mapL = b["mapL"]

    # Blue marker main cluster (largest contiguous blue run)
    bblue = arr[..., 2] - arr[..., 0]
    blue_cnt = ((bblue > 85) & (arr[..., 2] > 150))[:, 155:485].sum(axis=1)
    runs_b = clusters_from_bool(blue_cnt[cy1 + 5:356] >= 8, cy1 + 5, max_gap=4, min_h=6)
    main_b = max(runs_b, key=lambda r: r[1] - r[0]) if runs_b else (cy1 + 75, cy1 + 102)
    yb_lo, yb_hi = max(cy1 + 6, main_b[0] - 16), min(352, main_b[1] + 18)

    # Clean map pool rows: in [cy1+5 .. min(362, eta_top-4)], excluding blue band and text-heavy rows (road labels / watermark)
    # Text density = pixels with horizontal jump |Y[x]-Y[x-3]| > 26 inside x in [185..455]
    rowEdges = (np.abs(Y[:, 188:455] - Y[:, 185:452]) > 26).sum(axis=1)
    eta_top_bound = min(362, max(cy1 + 80, b["eta_top"] - 4))
    pool = []
    for yy in range(cy1 + 5, eta_top_bound):
        if yy <= yb_lo or yy >= yb_hi:
            # avoid rows heavy in small label text (labels create >22 strong edge jumps in center)
            if rowEdges[yy] <= 24:
                pool.append(yy)
    # If label filter was too strict (e.g. dark mode), relax to blue-only rows
    if len(pool) < 20:
        pool = [yy for yy in range(cy1 + 5, eta_top_bound) if yy <= yb_lo or yy >= yb_hi]
    if len(pool) < 12:
        pool = list(range(cy1 + 4, min(410, cy1 + 110)))

    dst = arr.copy()
    src = arr.copy()

    # Build stripA
    (a0, a1) = tcs[0]
    subA = glyph[a0:a1 + 1, cx0 + 5:cx1 - 5].sum(axis=0)
    axs = np.where(subA >= 2)[0] + (cx0 + 5)
    ax0, ax1 = int(axs.min()), int(axs.max())
    bandA_top = max(cy0, a0 - 4)
    bandA_bot = min(a1 + 5, (tcs[1][0] - 6 if len(tcs) >= 2 else a1 + 8))
    stripA = to_bw(src[bandA_top:bandA_bot + 1, ax0:ax1 + 1])
    hA, wA = stripA.shape[:2]

    yd_top = 34
    if mode == "B1" and len(tcs) >= 2:
        (b0, b1) = tcs[1]
        subB = glyph[b0:b1 + 1, cx0 + 5:cx1 - 5].sum(axis=0)
        bxs = np.where(subB >= 2)[0] + (cx0 + 5)
        bx0, bx1 = int(bxs.min()), int(bxs.max())
        bandB_top = max(b0 - 5, a1 + 3)
        bandB_bot = min(b1 + 5, cy1 - 3)
        stripB = to_bw(src[bandB_top:bandB_bot + 1, bx0:bx1 + 1])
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
    restore_y1 = max(cy1, strip_bot)
    restore_x0, restore_x1 = max(90, cx0 - 2), min(549, cx1 + 2)
    # One unified mapping over [cy0 .. restore_y1]
    restore_from_pool(dst, src, restore_x0, restore_x1, cy0, restore_y1, pool, cy0, restore_y1 - cy0 + 1)

    # Paste top black strip
    dst[yd_top:strip_bot + 1, xs_dst:xs_dst + total_w] = 6.0
    if mode == "B1" and len(tcs) >= 2:
        offA = (Hstrip - hA) // 2
        offB = (Hstrip - hB) // 2
        dst[yd_top + offA:yd_top + offA + hA, xs_dst + padx:xs_dst + padx + wA] = stripA
        xB = xs_dst + padx + wA + gap
        dst[yd_top + offB:yd_top + offB + hB, xB:xB + wB] = stripB
    else:
        dst[yd_top:yd_top + hA, xs_dst + padx:xs_dst + padx + wA] = stripA

    # ETA clean bar flush to row 413
    (eg0, eg1) = b["eta_glyph"]
    glassX0, glassX1 = b["eta_glass_x"]
    gx0i, gx1i = glassX0 + 8, glassX1 - 8
    ecols = np.where(glyphE[eg0:eg1 + 1, gx0i:gx1i + 1].sum(axis=0) >= 3)[0] + gx0i
    egx0, egx1 = (int(ecols.min()), int(ecols.max())) if len(ecols) else (gx0i + 20, gx1i - 20)
    cs0 = max(gx0i, egx0 - 22)
    cs1 = min(gx1i, egx1 + 22)
    ys0 = max(b["eta_top"] + 2, eg0 - 9)
    ys1 = min(412, eg1 + 9)
    patch = src[ys0:ys1 + 1, cs0:cs1 + 1]
    bw = to_bw(patch, lo=176.0, hi=202.0)
    bh, bwi = bw.shape[:2]
    edst_top = 413 - bh + 1
    # Erase entire old glass capsule footprint rows [min(eta_top, edst_top)..413] over [glassX0-6 .. glassX1+6]
    erase_y0 = min(b["eta_top"], edst_top) - 1
    erase_x0, erase_x1 = max(90, glassX0 - 6), min(549, glassX1 + 6)
    # Clean map rows just above erase_y0 (same y phase is not critical for narrow bottom strip; use clean pool contiguous ending above erase_y0)
    e_pool = [yy for yy in pool if yy < erase_y0 - 2]
    if len(e_pool) < 30:
        e_pool = [yy for yy in range(max(cy1 + 6, erase_y0 - 90), erase_y0 - 2) if yy <= yb_lo or yy >= yb_hi]
    if len(e_pool) < 12:
        e_pool = pool
    restore_from_pool(dst, src, erase_x0, erase_x1, erase_y0, 413, e_pool, erase_y0, 413 - erase_y0 + 1)

    ex_dst = int(round((glassX0 + glassX1) / 2.0 - bwi / 2.0))
    ex_dst = max(92, min(548 - bwi, ex_dst))
    dst[edst_top:414, ex_dst:ex_dst + bwi] = bw

    dst[:34, :] = 6.0
    dst[414:, :] = 6.0
    return dst, {
        "ok": True, "card": [int(cx0), int(cy0), int(cx1), int(cy1)],
        "strip": [int(xs_dst), int(yd_top), int(total_w), int(Hstrip)],
        "eta": [int(ex_dst), int(edst_top), int(bwi), int(bh)],
        "pool_len": int(len(pool)),
    }


def main():
    im = Image.open(os.path.join(R, "rect_4986_base.png")).convert("RGB")
    arr = np.asarray(im).astype(np.float32)
    b1, i1 = run_frame(arr, "B1")
    b2, i2 = run_frame(arr, "B2")
    orig = arr.copy()
    orig[:34, :] = 6.0
    orig[414:, :] = 6.0
    print("B1:", i1)
    print("B2:", i2)

    Image.fromarray(np.clip(b1, 0, 255).astype(np.uint8)).save(os.path.join(R, "vc_preview_B1_640x480.png"))
    Image.fromarray(np.clip(b2, 0, 255).astype(np.uint8)).save(os.path.join(R, "vc_preview_B2_640x480.png"))

    sheet = Image.new("RGB", (1340, 1640), (22, 24, 30))
    d = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("C:\\Windows\\Fonts\\msyh.ttc", 20)
    font_s = ImageFont.truetype("C:\\Windows\\Fonts\\msyh.ttc", 16)
    y = 14
    rows_info = [
        ("1. VB 实车现状：双行大卡高 140px（顶被状态栏切掉圆角、ETA 灰蓝胶囊未贴下框）", orig, "top140"),
        (f"2. 方案 B1：你说的「拉宽成一排」——两段字 1:1 原大横排同一黑底白字条（高 {i1['strip'][3]}px）贴顶，下方补真实地图", b1, "B1"),
        (f"3. 方案 B2：极简一排——只留第一行转向+距离（高 {i2['strip'][3]}px）贴顶，下方全露地图，ETA 黑底白字贴下框", b2, "B2"),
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
        yb = 173 if tag == "top140" else (34 + (i1["strip"][3] if tag == "B1" else i2["strip"][3]) - 1)
        d.line([(rx, y + yb), (rx, y + yb + 3)], fill=(80, 200, 255), width=4)
        note = "蓝线：原卡底 y=173" if tag == "top140" else f"蓝线：新窄条底 y={yb}"
        d.text((670, y + 224), f"黄段=34px(与状态栏等高) | {note}", fill=(225, 228, 235), font=font_s)
        d.text((670, y + 248), "绿段=ETA 黑条，底沿 y=413 紧贴 y=414 黑框(零缝隙)", fill=(130, 225, 170), font=font_s)
        d.line([(rx, y + 373), (rx, y + 413)], fill=(80, 220, 130), width=3)
        y += 480 + 20
    sheet.save(os.path.join(R, "vc_card_layout_preview.png"))
    print("Saved v3 OK")


if __name__ == "__main__":
    main()
