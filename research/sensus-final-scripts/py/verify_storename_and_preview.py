"""Independently unpack the delivered carplay vocao group VBF, print exact store-name fields from ManifestFile.ini,
and render its real unpacked QML + store tile preview with 'carplay vocao' label."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

VPY = sys.executable
VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
BASE = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
DELIV_VBF = Path(r'<LOCAL_USER>\Desktop\CarPlay_Vocao_群友稳定版\carplay vocao（群友稳定版）.vbf')
PROOF_UN = BASE / 'vocao_storename_proof'

if PROOF_UN.exists():
    shutil.rmtree(PROOF_UN)
r = subprocess.run([VPY, '-B', VBF_PY, 'unpack', str(DELIV_VBF), str(PROOF_UN)], capture_output=True, text=True)
assert r.returncode == 0, (r.stdout, r.stderr)

app_dir = PROOF_UN / 'HDD3' / 'Qt' / '0x000000B9' / 'app'
mraw = (app_dir / 'ManifestFile.ini').read_bytes()
assert mraw[:2] == b'\xff\xfe' and b'\r' not in mraw
mtxt = mraw[2:].decode('utf-16-le')

appname_vals = re.findall(r'^\s*ApplicationName\s*=\s*(".*")', mtxt, re.M)
assert len(appname_vals) == 38 and set(appname_vals) == {'"carplay vocao"'}, set(appname_vals)

def get_key(sec, key):
    in_sec = False
    for ln in mtxt.split('\n'):
        s = ln.strip()
        if s.startswith('[') and s.endswith(']'):
            in_sec = (s[1:-1] == sec)
            continue
        if in_sec and re.match(r'^\s*' + re.escape(key) + r'\s*=', ln):
            return ln.split('=', 1)[1].strip()
    return None

print('=== ManifestFile.ini store display fields read from delivered VBF ===')
print('Common ApplicationName           :', get_key('Common', 'ApplicationName'))
print('CHINESE_SIMPLIFIED ApplicationName:', get_key('ApplicationNameCHINESE_SIMPLIFIED', 'ApplicationName'))
print('ENG_US ApplicationName           :', get_key('ApplicationNameENG_US', 'ApplicationName'))
print('ApplicationName value count      :', len(appname_vals), 'unique:', set(appname_vals))
print('ApplicationVersion               :', get_key('Common', 'ApplicationVersion'))
print('BuildVersion (Framework)         :', get_key('Framework', 'BuildVersion'))
print('LegacyName (kept for install)    :', get_key('Common', 'LegacyName'))
print('ViewProcessName                  :', get_key('Common', 'ViewProcessName'))
print('PackageID                        :', get_key('Common', 'PackageID'))

# Render real QML from THIS unpacked VBF + store tile mock with 'carplay vocao'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication, QFont, QFontDatabase, QImage
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PIL import Image, ImageDraw, ImageFont

app2 = QGuiApplication(sys.argv[:1])
fid = QFontDatabase.addApplicationFont(r'C:\Windows\Fonts\msyh.ttc')
fams = QFontDatabase.applicationFontFamilies(fid)
assert fams
app2.setFont(QFont(fams[0]))

def font(sz, bold=False):
    p = r'C:\Windows\Fonts\msyhbd.ttc' if bold else r'C:\Windows\Fonts\msyh.ttc'
    return ImageFont.truetype(p if Path(p).exists() else r'C:\Windows\Fonts\msyh.ttc', sz)

view = QQuickView()
view.setColor('#000000')
warns = []
view.engine().warnings.connect(lambda lst: warns.extend(x.toString() for x in lst))
view.setSource(QUrl.fromLocalFile(str(app_dir / 'qml' / 'main.qml')))
root = view.rootObject()
assert root is not None and view.status() == QQuickView.Ready, warns
view.resize(748, 856)
for k, v in dict(nativeHost=1, activePane=1, full=1, placeX=0, placeY=0, placeWidth=748, placeHeight=856,
                 brandMode=1, playing=0, running=0, libraries=0, problem=0).items():
    root.setProperty(k, v)
view.show()
QTest.qWait(200)
grab = view.grabWindow()
qimg = grab.convertToFormat(QImage.Format_RGB32) if isinstance(grab, QImage) else grab.toImage().convertToFormat(QImage.Format_RGB32)
assert not warns, warns
im_qml = Image.frombytes('RGBA', (qimg.width(), qimg.height()), bytes(qimg.bits()), 'raw', 'BGRA', 0, 1).convert('RGB')

W, H = 1520, 1120
sheet = Image.new('RGB', (W, H), (24, 27, 31))
d = ImageDraw.Draw(sheet)
d.text((44, 26), 'carplay vocao  |  群友稳定版  ·  V29', font=font(34, True), fill=(245, 247, 250))
d.text((44, 76), '商店与应用列表显示名已改为：carplay vocao（左：车机启动页实渲，右：商店磁贴名称预览）', font=font(21), fill=(180, 188, 198))
d.text((44, 112), '安装包：carplay vocao（群友稳定版）.vbf', font=font(18), fill=(130, 140, 152))

scale = 0.58
fw, fh = int(748 * scale), int(856 * scale)
x1, y0 = 88, 195
d.rounded_rectangle([x1 - 4, y0 - 4, x1 + fw + 4, y0 + fh + 4], radius=10, outline=(68, 75, 86), width=2)
sheet.paste(im_qml.resize((fw, fh), Image.Resampling.LANCZOS), (x1, y0))
d.text((x1, y0 + fh + 22), '启动页实包渲染（无按钮 / 无免责声明）', font=font(20), fill=(190, 198, 208))
d.text((x1, y0 + fh + 60), '右上角小字仍为 V29（群友稳定版）', font=font(18), fill=(140, 150, 164))

rx = 680
d.rounded_rectangle([rx - 24, 168, 1480, 1066], radius=16, fill=(30, 34, 40), outline=(58, 65, 75), width=1)
d.text((rx, 192), '商店 / 应用列表显示名预览（取实包 Manifest 字段）', font=font(24, True), fill=(236, 240, 245))

# Two realistic HMI list tiles side by side: old name vs new name comparison so user sees exact difference
for idx, (label, nm, is_new) in enumerate([('上一版显示名（作废）', 'carplay ultra', False), ('现在商店显示名（本次交付）', get_key('Common', 'ApplicationName').strip('"'), True)]):
    bx = rx + 10 + idx * 385
    by = 286
    card = Image.new('RGB', (355, 420), (44, 48, 54))
    tile176 = Image.open(app_dir / 'tile.png').convert('RGBA')
    card.paste(tile176, ((355 - 176) // 2, 36), tile176)
    cd = ImageDraw.Draw(card)
    f_name = font(26, True) if is_new else font(26)
    bb = cd.textbbox((0, 0), nm, font=f_name)
    tw = bb[2] - bb[0]
    cd.text(((355 - tw) // 2, 240), nm, font=f_name, fill=(248, 250, 252) if is_new else (165, 172, 180))
    # bottom badge
    badge = '已改为这个' if is_new else '不再使用'
    bb2 = cd.textbbox((0, 0), badge, font=font(18))
    bw = bb2[2] - bb2[0]
    cd.text(((355 - bw) // 2, 308), badge, font=font(18), fill=(130, 225, 165) if is_new else (220, 130, 130))
    d.text((bx, by - 32), label, font=font(19), fill=(150, 240, 180) if is_new else (175, 180, 188))
    sheet.paste(card, (bx, by))

ny = 756
d.rounded_rectangle([rx, ny, 1456, 1046], radius=14, fill=(34, 38, 45), outline=(62, 70, 82), width=1)
lines = [
    f"• ManifestFile.ini 中 38 处 ApplicationName 全部 = \"{get_key('Common', 'ApplicationName').strip(chr(34))}\"",
    '• [Common] + 37 个语言段（含简体中文、英文等）全部统一改名',
    f"• 内部安装标识 LegacyName 保持 {get_key('Common', 'LegacyName')}（保证正常覆盖安装）",
    '• 界面右上角小字仍为 V29（群友稳定版），其余内容与上一版 UM 逐字节一致',
]
for i, t in enumerate(lines):
    d.text((rx + 22, ny + 20 + i * 62), t, font=font(20), fill=(214, 222, 232))

out_png = BASE / 'vocao_group_storename_preview.png'
sheet.save(out_png)
print('SAVED:', out_png, out_png.stat().st_size)
