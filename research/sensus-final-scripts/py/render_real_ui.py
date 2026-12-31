# -*- coding: utf-8 -*-
import os, re, shutil, hashlib

SF = r'<LOCAL_USER>\AppData\Local\Temp\sensus_final'
WF = os.path.join(SF, 'work_final')
RP = os.path.join(SF, 'render_preview')
if os.path.exists(RP):
    shutil.rmtree(RP)
os.makedirs(os.path.join(RP, 'qml'))

# Verify PROD_CANON of work_final matches VM-verified d469e4b1...
entries = []
for dp, dn, fn in os.walk(os.path.join(WF, 'src')):
    for f in fn:
        entries.append(os.path.relpath(os.path.join(dp, f), WF).replace(os.sep, '/'))
entries.append('qml/main.qml')
entries.sort()
lines = [rel + ':' + hashlib.sha256(open(os.path.join(WF, rel), 'rb').read()).hexdigest() for rel in entries]
dig = hashlib.sha256(('\n'.join(lines)).encode('utf-8')).hexdigest()
print('work_final PROD_CANON:', len(entries), dig)
assert len(entries) == 49 and dig == 'd469e4b1ec1b3df609f4d4db0696a2577d5c8e13eb81b87a54f358d4dd8c8f73'

mc = open(os.path.join(WF, 'src', 'main.cpp'), encoding='utf-8').read()
for m in re.finditer(r'(?:SCREEN_W|SCREEN_H)\s*(?:=|,)[^;\n]*|#define\s+SCREEN_[WH]\s+\d+|enum[^;]*SCREEN_[WH][^;]*;', mc):
    print('SCREEN CONST:', m.group(0)[:200])
for m in re.finditer(r'place\.[xywh]\s*=\s*[^;]+;', mc):
    print('place set:', m.group(0))

shutil.copyfile(os.path.join(WF, 'out', 'package', 'qml', 'main.qml'), os.path.join(RP, 'qml', 'main.qml'))
volvo = r'<LOCAL_USER>\AppData\Local\Temp\sp_wrap_carplay\assets_editions\brand_volvo.png'
jason = r'<LOCAL_USER>\AppData\Local\Temp\lys_jason_full\build\pkg\qml\brand_logo.png'
for p, exp in ((volvo, 'f2e8ca339592151292ffb7e55956f879d026fda5129e80eaa2fe3c389344640c'),
               (jason, 'c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c')):
    h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    print('Logo', os.path.basename(os.path.dirname(p)), 'sha match:', h == exp, 'size:', os.path.getsize(p))
    assert h == exp

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtCore import QUrl, QPointF, QRectF
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView

app = QGuiApplication([])

def run_case(tag, logo_src, brand, page, w, h):
    d = os.path.join(RP, tag)
    os.makedirs(os.path.join(d, 'qml'), exist_ok=True)
    shutil.copyfile(os.path.join(RP, 'qml', 'main.qml'), os.path.join(d, 'qml', 'main.qml'))
    shutil.copyfile(logo_src, os.path.join(d, 'qml', 'brand_logo.png'))
    view = QQuickView()
    view.setColor('#000000')
    problems = []
    view.engine().warnings.connect(lambda ws: problems.extend(x.toString() for x in ws))
    view.setSource(QUrl.fromLocalFile(os.path.join(d, 'qml', 'main.qml')))
    root = view.rootObject()
    assert root is not None
    view.resize(w, h)
    root.setProperty('nativeHost', 1)
    root.setProperty('activePane', 1)
    root.setProperty('full', 1)
    root.setProperty('placeX', 0); root.setProperty('placeY', 0)
    root.setProperty('placeWidth', w); root.setProperty('placeHeight', h)
    root.setProperty('brandMode', brand)
    root.setProperty('page', page)
    root.setProperty('running', 1)
    root.setProperty('step', 2)
    root.setProperty('wall', 1); root.setProperty('shownToPhone', 1)
    root.setProperty('phone', 1); root.setProperty('libraries', 0); root.setProperty('blue', 0)
    view.show()
    app.processEvents()
    from PySide6.QtCore import QCoreApplication
    QCoreApplication.processEvents()
    out = os.path.join(RP, tag + '.png')
    ok = view.grabWindow().save(out)
    assert ok
    # geometry overlap check
    def find_item(it, name):
        for c in it.childItems():
            if c.objectName() == name:
                return c
            r = find_item(c, name)
            if r is not None:
                return r
        return None
    def rect(name):
        it = find_item(root, name)
        if it is None or not it.isVisible():
            return None
        p = it.mapToItem(root, QPointF(0, 0))
        return QRectF(p.x(), p.y(), it.width(), it.height())
    lb = rect('brandLogo'); tr = rect('title')
    assert lb is not None and tr is not None and not lb.intersects(tr), (tag, lb, tr)
    if brand == 1 and page == 0:
        dc = rect('disclaimerCard'); dt = find_item(root, 'disclaimerText'); wd = rect('words')
        assert dc is not None and dt.property('lineCount') == 5, (tag, dt.property('lineCount'))
        dtr = QRectF(dc.x() + 12, dc.y() + 10, dt.width(), dt.height())
        # line count 5 * 13px * 1.2 = 78px inside 134px card, check card vs words & bottom
        assert wd is None or not dc.intersects(wd), (tag, 'words overlaps disclaimerCard', wd, dc)
        print(f'[{tag}] {w}x{h} dc={dc} words={wd} brandLogo={lb} title={tr} lineCount={dt.property("lineCount")} OK')
    else:
        print(f'[{tag}] {w}x{h} brandLogo={lb} title={tr} OK')
    assert not problems, (tag, problems)
    view.close()

W, H = 1280, 720
run_case('uj_home', volvo, 0, 0, W, H)
run_case('uk_home', jason, 1, 0, W, H)
run_case('uk_settings', jason, 1, 1, W, H)
# Also check compact portrait box 748x856 used in tests
run_case('uk_home_748', jason, 1, 0, 748, 856)
print('RENDER_DONE dir=' + RP)
