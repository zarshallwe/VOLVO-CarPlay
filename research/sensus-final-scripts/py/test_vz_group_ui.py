"""Render the unpacked VoCao VZ QML with real Qt and check layout/assets in full and half height."""
import json
import os
import sys
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtCore import QUrl, QPointF
from PySide6.QtGui import QGuiApplication, QFont
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PIL import Image

app_dir = Path(sys.argv[1]).resolve()
out_dir = Path(sys.argv[2]).resolve()
out_dir.mkdir(parents=True, exist_ok=True)
app = QGuiApplication([])
app.setFont(QFont('Microsoft YaHei'))
view = QQuickView()
view.setColor('#000000')
warnings = []
view.engine().warnings.connect(lambda ws: warnings.extend(x.toString() for x in ws))
view.setSource(QUrl.fromLocalFile(str(app_dir / 'qml/main.qml')))
root = view.rootObject()
if not root or view.status() != QQuickView.Ready:
    raise SystemExit(f'QML LOAD FAILED: {warnings}')
view.resize(768, 1024)
view.show()
QTest.qWait(300)


def find(item, name):
    for child in item.childItems():
        if child.objectName() == name:
            return child
        hit = find(child, name)
        if hit:
            return hit
    return None


def rect(item, parent):
    p = item.mapToItem(parent, QPointF(0, 0))
    return (float(p.x()), float(p.y()), float(item.width()), float(item.height()))


def intersects(a, b):
    return a[0] < b[0] + b[2] and a[0] + a[2] > b[0] and a[1] < b[1] + b[3] and a[1] + a[3] > b[1]


def nonblack(png, box):
    im = Image.open(png).convert('RGB')
    x, y, w, h = [round(v) for v in box]
    crop = im.crop((max(0, x), max(0, y), min(im.width, x + w), min(im.height, y + h)))
    return sum(1 for r, g, b in crop.getdata() if max(r, g, b) > 120)


results = {}
for label, safe_height in (('full', 856), ('half', 400)):
    root.setProperty('safeX', 10)
    root.setProperty('safeY', 56)
    root.setProperty('safeWidth', 748)
    root.setProperty('safeHeight', safe_height)
    root.setProperty('layoutState', 4)
    root.setProperty('cpActive', 0)
    root.setProperty('live', 0)
    QTest.qWait(180)
    stage = find(root, 'stage')
    logo = find(root, 'mainLogo')
    sig = find(root, 'signature')
    ver = find(root, 'verText')
    map_btn = find(root, 'mapBtn')
    col = find(root, 'centerCol')
    assert all(x is not None for x in (stage, logo, sig, ver, map_btn, col))
    assert stage.isVisible() and logo.isVisible() and sig.isVisible() and ver.isVisible() and map_btn.isVisible()
    assert ver.property('text') == 'VZ · V67'
    assert 'vocao_logo.png' in str(logo.property('source'))
    sr, cr = rect(stage, root), rect(col, stage)
    lr, gr, vr, mr = rect(logo, stage), rect(sig, stage), rect(ver, stage), rect(map_btn, stage)
    assert 0 <= cr[1] and cr[1] + cr[3] <= sr[3] - 65, (label, cr, sr)
    for name, rr in (('logo', lr), ('signature', gr), ('version', vr), ('map', mr)):
        assert rr[0] >= -1 and rr[1] >= -1 and rr[0] + rr[2] <= sr[2] + 1 and rr[1] + rr[3] <= sr[3] + 1, (label, name, rr, sr)
    assert not intersects(lr, gr) and not intersects(cr, gr) and not intersects(cr, mr), label
    png = out_dir / f'vz_v67_group_{label}.png'
    assert view.grabWindow().save(str(png))
    root_rect = rect(stage, root)
    def to_view(rr):
        return (root_rect[0] + rr[0], root_rect[1] + rr[1], rr[2], rr[3])
    counts = {name: nonblack(png, to_view(rr)) for name, rr in (('logo', lr), ('signature', gr), ('version', vr), ('map', mr))}
    assert all(v > 10 for v in counts.values()), (label, counts)
    results[label] = {'safe_height': safe_height, 'pixels': counts, 'screenshot': str(png)}

assert not warnings, warnings
assert not (app_dir / 'qml/brand_logo.png').exists()
print(json.dumps(results, ensure_ascii=False, indent=2))
print('VZ_GROUP_QML_RENDER_OK')
