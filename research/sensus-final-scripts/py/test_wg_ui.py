import json, os, sys
from pathlib import Path
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtCore import QUrl, QPointF
from PySide6.QtGui import QGuiApplication, QFont
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PIL import Image

app_dir = Path(sys.argv[1]).resolve()
out_dir = Path(sys.argv[2]).resolve()
edition = sys.argv[3]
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
    raise SystemExit('QML LOAD FAILED: %s' % warnings)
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

def nonblack(png, box):
    im = Image.open(png).convert('RGB')
    x, y, w, h = [round(v) for v in box]
    crop = im.crop((max(0, x), max(0, y), min(im.width, x + w), min(im.height, y + h)))
    return sum(1 for r, g, b in crop.getdata() if max(r, g, b) > 120)

results = {}
for label, safe_height in (('full', 856), ('half', 400)):
    root.setProperty('safeX', 10); root.setProperty('safeY', 56)
    root.setProperty('safeWidth', 748); root.setProperty('safeHeight', safe_height)
    root.setProperty('layoutState', 4); root.setProperty('cpActive', 0); root.setProperty('live', 0)
    QTest.qWait(180)
    logo = find(root, 'mainLogo'); sig = find(root, 'signature'); ver = find(root, 'verText')
    assert logo is not None and sig is not None, [logo, sig]
    assert logo.isVisible() and sig.isVisible()
    want_logo = 'brand_logo.png' if edition == 'self' else 'vocao_logo.png'
    assert want_logo in str(logo.property('source')), logo.property('source')
    items = [('logo', logo), ('signature', sig)]
    if edition == 'self':
        assert str(root.property('appVersion')) == 'WG-V74', root.property('appVersion')
    else:
        assert ver is not None and ver.isVisible() and ver.property('text') == 'WG · V74', ver.property('text') if ver else None
        items.append(('version', ver))
    mb = find(root, 'mapBtn')
    if mb is not None and mb.isVisible():
        items.append(('map', mb))
    assert any(n == 'map' for n, _ in items), 'mapBtn should be visible'
    counts = {}
    for name, it in items:
        rr = rect(it, root)
        assert rr[0] >= -1 and rr[1] >= -1 and rr[0]+rr[2] <= 769 and rr[1]+rr[3] <= 1025, (edition, label, name, rr)
    png = out_dir / f'{edition}_{label}.png'
    assert view.grabWindow().save(str(png))
    for name, it in items:
        rr = rect(it, root)
        counts[name] = nonblack(png, rr)
        assert counts[name] > 10, (edition, label, name, counts)
    results[label] = counts
assert not warnings, warnings
print('WG_UI_RENDER_OK', edition, json.dumps(results, ensure_ascii=False))
