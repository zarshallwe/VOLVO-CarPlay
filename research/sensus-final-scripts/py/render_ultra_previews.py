"""Run preview.py --test in a fresh subprocess against each unpacked VBF's app dir,
then grab real QQuickView frames from each unpacked VBF QML and compose visual preview sheets."""
import os
import statistics
import subprocess
import sys
from pathlib import Path

VPY = sys.executable

BASE = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
WF = BASE / 'work_final'
UB = BASE / 'ultra_build'
SHOTS = BASE / 'ultra_shots'
SHOTS.mkdir(exist_ok=True)

preview_src = (WF / 'preview.py').read_text(encoding='utf-8')

# 1. Run full test suite separately inside each unpacked VBF directory
for tag in ('UL', 'UM'):
    app_dir = UB / 'unpack' / tag / 'HDD3' / 'Qt' / '0x000000B9' / 'app'
    shot_dir = SHOTS / f'{tag.lower()}_shots'
    shot_dir.mkdir(parents=True, exist_ok=True)
    code = preview_src.replace(
        'base = Path(__file__).resolve().parent',
        f'base = Path(r"{app_dir}")',
        1,
    ).replace(
        "(base / 'out').mkdir(exist_ok=True)",
        f"out_dir = Path(r'{shot_dir}'); out_dir.mkdir(parents=True, exist_ok=True)",
        1,
    ).replace(
        "base / f'out/test_{mode}_launch_mid.png'",
        "out_dir / f'test_{mode}_launch_mid.png'",
        1,
    ).replace(
        "str(base / 'out/test_tile.png')",
        "str(out_dir / 'test_tile.png')",
        1,
    )
    wrap = SHOTS / f'run_{tag}_test.py'
    wrap.write_text(code, encoding='utf-8')
    r = subprocess.run([VPY, '-X', 'utf8', str(wrap), '--test'], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (tag, r.returncode, r.stdout, r.stderr)
    print(f'{tag} unpacked-VBF independent subprocess preview.py --test PASSED (rc=0, OK)')

# 2. Render real QML frames in one clean Qt process
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication, QFont, QFontDatabase, QImage
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PIL import Image, ImageDraw, ImageFont

app2 = QGuiApplication(sys.argv[:1])
fid = QFontDatabase.addApplicationFont(r'C:\Windows\Fonts\msyh.ttc')
fams = QFontDatabase.applicationFontFamilies(fid)
print('msyh registered families:', fams)
assert fams, 'failed to register msyh font for offscreen preview'
app2.setFont(QFont(fams[0]))

FONT_REG = r'C:\Windows\Fonts\msyh.ttc'
FONT_BOLD = r'C:\Windows\Fonts\msyhbd.ttc'


def font(sz, bold=False):
    return ImageFont.truetype(FONT_BOLD if bold and Path(FONT_BOLD).exists() else FONT_REG, sz)


def render_frame(app_dir: Path, brand_mode: int, qwait_ms: int, w: int = 748, h: int = 856) -> Image.Image:
    view = QQuickView()
    view.setColor('#000000')
    warns = []
    view.engine().warnings.connect(lambda lst: warns.extend(x.toString() for x in lst))
    view.setSource(QUrl.fromLocalFile(str(app_dir / 'qml' / 'main.qml')))
    root = view.rootObject()
    assert root is not None and view.status() == QQuickView.Ready, warns
    view.resize(w, h)
    for k, v in dict(nativeHost=1, activePane=1, full=1, placeX=0, placeY=0, placeWidth=w, placeHeight=h,
                     brandMode=brand_mode, playing=0, running=0, libraries=0, problem=0).items():
        root.setProperty(k, v)
    view.show()
    QTest.qWait(120 + qwait_ms)
    grab = view.grabWindow()
    img = grab.convertToFormat(QImage.Format_RGB32) if isinstance(grab, QImage) else grab.toImage().convertToFormat(QImage.Format_RGB32)
    assert not warns, warns
    b = bytes(img.bits())
    pil = Image.frombytes('RGBA', (img.width(), img.height()), b, 'raw', 'BGRA', 0, 1).convert('RGB')
    view.setSource(QUrl())
    view.close()
    view.deleteLater()
    app2.processEvents()
    return pil


specs = [
    ('UL', 0, '自用版  ·  V28', '中央大 Volvo 原版铁标 · 点一下呼吸 Logo 进全屏', 'carplay ultra（自用版）.vbf',
     UB / 'unpack' / 'UL' / 'HDD3' / 'Qt' / '0x000000B9' / 'app', BASE / 'ultra_preview_self.png'),
    ('UM', 1, '群友稳定版  ·  V29', '中央大 vocao 徽标 · 已去掉免责声明与沃尔沃元素', 'carplay ultra（群友稳定版）.vbf',
     UB / 'unpack' / 'UM' / 'HDD3' / 'Qt' / '0x000000B9' / 'app', BASE / 'ultra_preview_group.png'),
]

for tag, bmode, title, subtitle, fname, app_dir, out_png in specs:
    im_peak = render_frame(app_dir, bmode, 20)
    im_trough = render_frame(app_dir, bmode, 1780)

    crop_box = (170, 190, 578, 598)
    m1 = statistics.mean(im_peak.crop(crop_box).convert('L').get_flattened_data())
    m2 = statistics.mean(im_trough.crop(crop_box).convert('L').get_flattened_data())
    print(f'{tag} logo-region mean luma peak={m1:.2f} trough={m2:.2f}')
    assert m1 - m2 > 4 and 0.45 < (m2 / m1) < 0.88, ('breathing brightness ratio out of range', m1, m2)

    W, H = 1520, 1120
    sheet = Image.new('RGB', (W, H), (24, 27, 31))
    d = ImageDraw.Draw(sheet)

    d.text((44, 26), f'carplay ultra  |  {title}', font=font(34, True), fill=(245, 247, 250))
    d.text((44, 76), subtitle, font=font(22), fill=(180, 188, 198))
    d.text((44, 112), f'安装包：{fname}', font=font(18), fill=(130, 140, 152))

    scale = 0.56
    fw, fh = int(748 * scale), int(856 * scale)
    x1, x2, y0 = 56, 520, 205
    for xx, im, cap in [(x1, im_peak, '呼吸高点（亮 / 原大）'), (x2, im_trough, '呼吸谷底（稍暗 / 微放大）')]:
        d.rounded_rectangle([xx - 4, y0 - 4, xx + fw + 4, y0 + fh + 4], radius=10, outline=(68, 75, 86), width=2)
        sheet.paste(im.resize((fw, fh), Image.Resampling.LANCZOS), (xx, y0))
        d.text((xx + 20, y0 + fh + 18), cap, font=font(20), fill=(190, 198, 208))

    ny = 770
    d.rounded_rectangle([52, ny, 940, 1066], radius=14, fill=(32, 36, 42), outline=(58, 65, 75), width=1)
    notes = [
        '画面元素仅 3 个：中央呼吸 Logo、右上角小版本号、底部正中 <local-user> 小签名',
        '点 Logo：未连接自动拉起并全屏；已后台运行直接拉回全屏（绝不误触停止）',
        '进入全屏 CarPlay 后：Logo、版本号、签名全部自动隐藏，画面零按钮遮挡',
        '已删除：进入/停止圆钮、右上角齿轮、设置、状态测试、日志、U盘导出、免责声明',
    ]
    for i, t in enumerate(notes):
        d.text((76, ny + 22 + i * 64), '• ' + t, font=font(20), fill=(214, 220, 228))

    rx = 1000
    d.rounded_rectangle([rx - 24, 168, 1480, 1066], radius=16, fill=(30, 34, 40), outline=(58, 65, 75), width=1)
    d.text((rx, 192), '车机商店 / 桌面图标（实包原图）', font=font(24, True), fill=(236, 240, 245))
    d.text((rx, 248), '应用磁贴模拟：', font=font(18), fill=(170, 178, 188))

    tile176 = Image.open(app_dir / 'tile.png').convert('RGBA')
    tile_bg = Image.new('RGB', (300, 300), (44, 48, 54))
    tile_bg.paste(tile176, ((300 - 176) // 2, 28), tile176)
    td = ImageDraw.Draw(tile_bg)
    tname = 'carplay ultra'
    bb = td.textbbox((0, 0), tname, font=font(24))
    tw = bb[2] - bb[0]
    td.text(((300 - tw) // 2, 226), tname, font=font(24), fill=(232, 236, 240))
    sheet.paste(tile_bg, (rx + 70, 286))

    y_ic = 650
    d.text((rx, y_ic), '包内图标核验（下方等大显示）：', font=font(18), fill=(170, 178, 188))
    for j, (fn, sz, desc) in enumerate([
        ('app_pane.png', 84, '84×84 列表图'),
        ('mini.png', 80, '80×80 小图标'),
        ('icon.png', 84, '84×84 商店图'),
    ]):
        im = Image.open(app_dir / fn).convert('RGBA')
        assert im.size == (sz, sz)
        bx = rx + 10 + j * 152
        by = y_ic + 44
        boxbg = Image.new('RGB', (140, 210), (50, 54, 60))
        bdr = ImageDraw.Draw(boxbg)
        bdr.rectangle([0, 0, 139, 209], outline=(76, 84, 94))
        boxbg.paste(im, ((140 - im.width) // 2, 24), im)
        sheet.paste(boxbg, (bx, by))
        d.text((bx, by + 175), desc, font=font(15), fill=(196, 204, 212))

    sheet.save(out_png)
    print('SAVED preview sheet:', out_png, out_png.stat().st_size)
