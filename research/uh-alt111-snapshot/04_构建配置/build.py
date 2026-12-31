#!/usr/bin/env python3
"""Lysview - builds the car app.

  python build.py            build/pkg: the app folder as it sits on the unit
  python build.py usb <XX>   the same, then build/usb: the VBF for a USB stick. XX: two capital letters,
                             higher than any that were installed before

Needs `pip install ziglang pillow certifi`."""
import glob
import math
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "ihu"))
import manifest  # noqa: E402
import toolchain  # noqa: E402

SDK = os.path.join(HERE, "ihu", "openihu")
OUT = os.path.join(HERE, "build")
PKG = os.path.join(OUT, "pkg")
CONF = manifest.read_conf(os.path.join(HERE, "app.conf"))


def compile_all(cc, flags, sources, objdir):
    """compiles all of them, several at a time; returns the objects"""
    def one(src):
        obj = os.path.join(objdir, os.path.splitext(os.path.basename(src))[0] + ".o")
        r = subprocess.run(cc + flags + ["-c", "-o", obj, src], capture_output=True, text=True)
        return obj, r.returncode, r.stderr.strip()
    with ThreadPoolExecutor(os.cpu_count() or 4) as pool:
        done = list(pool.map(one, sources))
    for _, _, said in done:
        if said: print(said)
    if any(bad for _, bad, _ in done):
        sys.exit("FAILED")
    return [obj for obj, _, _ in done]


def program():
    """LysviewUG.exe plus a Qt-hosted LysviewBootUG.exe service (SPAppstore registration model)."""
    tc = toolchain.Ihu(SDK, OUT)
    view = os.path.join(HERE, "view")
    tc.imports("coredll", [os.path.join(SDK, "spec", "coredll.spec"), os.path.join(view, "coredll_more.spec")])
    flags = tc.cflags + ["-Wall", "-Wextra", "-Wframe-larger-than=3900", "-I" + os.path.join(HERE, "ihu", "libc"), "-ffile-prefix-map=%s=." % HERE, '-DAPP_VERSION="%s"' % CONF["VersionName"]]
    exes = []
    for exe, folder, libs in ((CONF["ViewProcess"], view, "qt"),):
        tc.cxx_imports(libs, os.path.join(folder, "qt.imports"))
        objdir = os.path.join(OUT, os.path.basename(folder))
        shutil.rmtree(objdir, ignore_errors=True)
        os.makedirs(objdir)
        excluded = {"dimprobe.c", "gesture.c"}
        c_sources = [s for s in sorted(glob.glob(folder + "/*.c")) if os.path.basename(s) not in excluded]
        c = compile_all(tc.cc, flags, c_sources, objdir)
        cxx = compile_all(tc.cxx, flags + tc.cxxflags, sorted(glob.glob(folder + "/*.cpp")), objdir)
        exes.append(tc.link(exe, c + cxx, ["coredll", libs]))
    svc_src = os.path.join(HERE, "service")
    svc_obj = os.path.join(OUT, "service")
    shutil.rmtree(svc_obj, ignore_errors=True)
    os.makedirs(svc_obj)
    tc.cxx_imports("qtcore", os.path.join(svc_src, "qtcore.imports"))
    sflag = [f for f in flags if not f.startswith("-DAPP_VERSION")] + ['-DAPP_VERSION="%s"' % CONF["VersionName"]]
    svc_c = compile_all(tc.cc, sflag, [os.path.join(svc_src, "boot.c")], svc_obj)
    svc_cxx = compile_all(tc.cxx, sflag + tc.cxxflags + ["-I" + view], [os.path.join(svc_src, "boot_qt.cpp")], svc_obj)
    exes.append(tc.link(CONF["ServiceProcess1"], svc_c + svc_cxx, ["coredll", "qtcore"]))
    return exes


def glyph(name, colour="#ffffff"):
    """a picture of 64 x 64 for a tile or a round button, drawn eight times as large"""
    k = 8
    pic = Image.new("RGBA", (64 * k, 64 * k))
    d = ImageDraw.Draw(pic)
    clear = (0, 0, 0, 0)
    def line(*p, w=5, close=False):
        p = [(x * k, y * k) for x, y in p] + ([(p[0][0] * k, p[0][1] * k)] if close else [])
        d.line(p, fill=colour, width=w * k, joint="curve")
        for x, y in p: d.ellipse([x - w * k / 2, y - w * k / 2, x + w * k / 2, y + w * k / 2], fill=colour)
    def ring(x, y, r, w=5): d.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], outline=colour, width=w * k)
    def dot(x, y, r, c=colour): d.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=c)
    def box(x0, y0, x1, y1, r, c=colour): d.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], r * k, fill=c)
    def shape(*p, c=colour): d.polygon([(x * k, y * k) for x, y in p], fill=c)
    if name in ("phone", "phone_dark"):
        box(17, 5, 47, 59, 7); box(21, 12, 43, 48, 2, clear); dot(32, 53.5, 2.5, clear)
    return pic.resize((64, 64), Image.LANCZOS)


GLYPHS = ("phone",)


def curve(*points, steps=24):
    """a smooth line through the points (Catmull-Rom)"""
    p, out = [points[0], *points, points[-1]], []
    for i in range(1, len(p) - 2):
        for n in range(steps):
            t = n / steps
            out.append(tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - e) * t * t + (3 * b - a - 3 * c + e) * t ** 3) for a, b, c, e in zip(p[i - 1], p[i], p[i + 1], p[i + 2])))
    return out + [points[-1]]


def volvo_logo():
    """Pure white Volvo Iron Mark from the online black-background/white-logo original on transparent background (pure PIL)."""
    src = Image.open(os.path.join(HERE, "assets_src", "volvo_ironmark_bw_source.png")).convert("L")
    alpha = src.point(lambda v: 0 if v <= 28 else (255 if v >= 226 else int((v - 28) * 255.0 / (226 - 28))))
    bx0, by0, bx1, by1 = alpha.getbbox()
    pad = 10
    x0, y0 = max(0, bx0 - pad), max(0, by0 - pad)
    x1, y1 = min(src.width, bx1 + pad), min(src.height, by1 + pad)
    crop = alpha.crop((x0, y0, x1, y1))
    S = max(crop.width, crop.height)
    a_sq = Image.new("L", (S, S), 0)
    a_sq.paste(crop, ((S - crop.width) // 2, (S - crop.height) // 2))
    out = Image.new("RGBA", (S, S), (255, 255, 255, 0))
    out.putalpha(a_sq)
    return out.resize((440, 440), Image.LANCZOS)


def jason_logo():
    """White <local-user> signature extracted from the user's original JPG on transparent background (pure white RGBA)."""
    src = Image.open(os.path.join(HERE, "assets_src", "<local-user>_logo_source.jpg")).convert("L")
    alpha = src.point(lambda v: 0 if v <= 22 else (255 if v >= 205 else int((v - 22) * 255.0 / (205 - 22))))
    bx0, by0, bx1, by1 = alpha.getbbox()
    pad = 4
    crop = alpha.crop((max(0, bx0 - pad), max(0, by0 - pad), min(src.width, bx1 + pad), min(src.height, by1 + pad)))
    out = Image.new("RGBA", crop.size, (255, 255, 255, 0))
    out.putalpha(crop)
    return out


def active_logo():
    if os.environ.get("LYSVIEW_LOGO", "volvo").lower() == "jason":
        return jason_logo()
    return volvo_logo()


JASON_NOTICE_TEXT = "开源免费版 · 禁止售卖倒卖  |  UH-V24 (0.6.2-uh)"
JASON_FULL_NOTICE = "免费开源 · 非官方改装 · 使用风险自负 · 严禁倒卖（完整声明见车机主页卡片及包内 NOTICE）"
JASON_DISCLAIMER = (
    "【免责声明】本软件免费开源，仅供学习交流，严禁售卖、倒卖或捆绑收费。\n"
    "本软件非沃尔沃/苹果官方产品，涉及车机与仪表画面非原厂改动，存在显示异常、卡顿、\n"
    "黑屏重启或兼容性风险，不保证所有固件适用；请停车安装设置，切勿在驾驶中操作。\n"
    "因安装、使用、传播或转售本软件导致的车辆/车机故障、维修费、数据损失、违章或人身\n"
    "财产损害，作者与贡献者概不承担任何法律责任。继续使用即视为知情并自愿承担全部风险。"
)


def bold_font(px):
    for p in (r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.isfile(p):
            return ImageFont.truetype(p, px)
    return ImageFont.load_default()


def is_jason_build():
    return os.environ.get("LYSVIEW_LOGO", "volvo").lower() == "jason"


def icon(side, share):
    """Glossy rounded dark tile carrying the selected brand artwork (Volvo iron mark or <local-user> signature).
    Jason (community) build also carries a clear 'open-source & free' ribbon under the signature so nobody sells it."""
    k, n = 8, 128
    edge = Image.new("L", (n * k, n * k))
    ImageDraw.Draw(edge).rounded_rectangle([0, 0, n * k - 1, n * k - 1], 30 * k, fill=255)
    down = Image.linear_gradient("L").resize((n * k, n * k))
    pic = Image.composite(Image.new("RGB", down.size, "#141416"), Image.new("RGB", down.size, "#6c6c74"), down.point(lambda v: min(255, v * 2))).convert("RGBA")
    pic.putalpha(edge)
    art = active_logo()
    jason = is_jason_build()
    inner = round(side * (min(share, 0.72) if jason else share))
    art2 = art.resize((inner, max(1, round(art.height * inner / art.width))), Image.LANCZOS)
    max_w, max_h = int(side * 0.88), int(side * (0.58 if jason else 0.78))
    if art2.width > max_w or art2.height > max_h:
        art2.thumbnail((max_w, max_h), Image.LANCZOS)
    canvas = Image.new("RGBA", (side, side))
    canvas.paste(pic.resize((side, side), Image.LANCZOS), (0, 0), pic.resize((side, side), Image.LANCZOS))
    cy_art = int(side * 0.34) if jason else side // 2
    canvas.paste(art2, ((side - art2.width) // 2, max(2, cy_art - art2.height // 2)), art2)
    if jason:
        d = ImageDraw.Draw(canvas)
        band_h = int(side * (0.32 if side >= 120 else 0.27))
        y_top = side - band_h
        d.rectangle([3, y_top, side - 4, side - 4], fill=(16, 12, 14, 242))
        d.line([(3, y_top), (side - 4, y_top)], fill=(245, 197, 66, 255), width=max(1, side // 64))
        gold = (245, 197, 66, 255)
        if side >= 120:
            f1, f2 = bold_font(int(side * 0.135)), bold_font(int(side * 0.095))
            for txt, f, yy in (("免费开源", f1, y_top + 3), ("UH-V24", f2, y_top + int(band_h * 0.50))):
                bb = d.textbbox((0, 0), txt, font=f)
                d.text(((side - (bb[2] - bb[0])) // 2 - bb[0], yy - bb[1]), txt, font=f, fill=gold)
        else:
            f1 = bold_font(max(11, int(side * 0.175)))
            txt = "免费开源"
            bb = d.textbbox((0, 0), txt, font=f1)
            d.text(((side - (bb[2] - bb[0])) // 2 - bb[0], y_top + (band_h - (bb[3] - bb[1])) // 2 - bb[1]), txt, font=f1, fill=gold)
    return canvas


def package():
    exes = program()
    shutil.rmtree(PKG, ignore_errors=True)
    shutil.copytree(os.path.join(HERE, "qml"), os.path.join(PKG, "qml"))
    for name, side, share in (("app_pane", 84, 0.68), ("icon", 84, 0.68), ("mini", 80, 0.8), ("tile_icon", 176, 0.8)):
        icon(side, share).save(os.path.join(PKG, name + ".png"))
    for name in GLYPHS:
        glyph(name).save(os.path.join(PKG, "qml", name + ".png"))
    glyph("phone_dark", "#131315").save(os.path.join(PKG, "qml", "phone_dark.png"))
    if os.environ.get("LYSVIEW_LOGO", "volvo").lower() != "jason" and os.path.isfile(os.path.join(HERE, "assets_src", "brand_logo.png")):
        shutil.copyfile(os.path.join(HERE, "assets_src", "brand_logo.png"), os.path.join(PKG, "qml", "brand_logo.png"))
    else:
        active_logo().save(os.path.join(PKG, "qml", "brand_logo.png"))
    if is_jason_build():
        qml_path = os.path.join(PKG, "qml", "main.qml")
        raw_qml = open(qml_path, "rb").read()
        qml_bom = raw_qml.startswith(b"\xef\xbb\xbf")
        qtext = raw_qml.decode("utf-8-sig" if qml_bom else "utf-8")
        for prop, val in (("brandNotice", JASON_NOTICE_TEXT), ("fullNoticeText", JASON_FULL_NOTICE), ("disclaimerTextContent", JASON_DISCLAIMER)):
            marker = 'property string %s: ""' % prop
            assert qtext.count(marker) == 1, "marker count wrong for " + prop
            qtext = qtext.replace(marker, 'property string %s: "%s"' % (prop, val.replace(chr(10), "\\n")))
        open(qml_path, "wb").write((b"\xef\xbb\xbf" if qml_bom else b"") + qtext.encode("utf-8"))
    for exe in exes:
        shutil.copy(exe, PKG)
    os.makedirs(os.path.join(PKG, "licenses"))
    shutil.copy(os.path.join(HERE, "LICENSE"), os.path.join(PKG, "licenses", "GPL-2.0.txt"))
    shutil.copy(os.path.join(HERE, "ihu", "openihu", "LICENSE"), os.path.join(PKG, "licenses", "openihu.txt"))
    shutil.copy(os.path.join(HERE, "NOTICE.txt"), os.path.join(PKG, "licenses"))
    os.makedirs(os.path.join(PKG, "data"))
    shutil.copy(os.path.join(HERE, "data", "boot.off"), os.path.join(PKG, "data", "boot.off"))
    manifest.write_manifest(CONF, os.path.join(PKG, "ManifestFile.ini"))
    print("package folder %s (%d kB)" % (PKG, sum(os.path.getsize(f) for f in glob.glob(PKG + "/**/*.*", recursive=True)) // 1024))


def usb(letters):
    """build/usb: the one file for a USB stick, with the app and its icons"""
    out = os.path.join(OUT, "usb")
    shutil.rmtree(out, ignore_errors=True)
    subprocess.check_call([sys.executable, os.path.join(HERE, "ihu", "vbf.py"), "pack", PKG, out, "--sw-version", letters, "--app-version", CONF["VersionName"]])


if __name__ == "__main__":
    if len(sys.argv) not in (1, 3) or sys.argv[1:2] not in ([], ["usb"]) or (sys.argv[1:] and not re.fullmatch("[A-Z]{2}", sys.argv[2])):
        sys.exit(__doc__)
    package()
    if sys.argv[1:]: usb(sys.argv[2])
