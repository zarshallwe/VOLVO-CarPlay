# -*- coding: utf-8 -*-
import os, shutil
RP = r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\render_preview'
os.environ.pop('QT_QPA_PLATFORM', None)
from PySide6.QtCore import QUrl, QPointF, QRectF, QCoreApplication, QTimer
from PySide6.QtGui import QGuiApplication, QFont
from PySide6.QtQuick import QQuickView

app = QGuiApplication([])
app.setFont(QFont('Microsoft YaHei', 10))

volvo = r'<LOCAL_USER>\AppData\Local\Temp\sp_wrap_carplay\assets_editions\brand_volvo.png'
jason = r'<LOCAL_USER>\AppData\Local\Temp\lys_jason_full\build\pkg\qml\brand_logo.png'
src_qml = os.path.join(RP, 'qml', 'main.qml')

def find_item(it, name):
    for c in it.childItems():
        if c.objectName() == name:
            return c
        r = find_item(c, name)
        if r is not None:
            return r
    return None

def run_case(tag, logo_src, brand, page, w, h):
    d = os.path.join(RP, 'w_' + tag)
    os.makedirs(os.path.join(d, 'qml'), exist_ok=True)
    shutil.copyfile(src_qml, os.path.join(d, 'qml', 'main.qml'))
    shutil.copyfile(logo_src, os.path.join(d, 'qml', 'brand_logo.png'))
    view = QQuickView()
    view.setColor('#000000')
    problems = []
    view.engine().warnings.connect(lambda ws: problems.extend(x.toString() for x in ws))
    view.setSource(QUrl.fromLocalFile(os.path.join(d, 'qml', 'main.qml')))
    root = view.rootObject()
    assert root is not None
    view.resize(w, h)
    view.setPosition(-12000, -12000)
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
    QCoreApplication.processEvents()
    QCoreApplication.processEvents()
    out = os.path.join(RP, 'real_' + tag + '.png')
    assert view.grabWindow().save(out)
    def rect(name):
        it = find_item(root, name)
        if it is None or not it.isVisible():
            return None
        p = it.mapToItem(root, QPointF(0, 0))
        return QRectF(p.x(), p.y(), it.width(), it.height())
    if brand == 1 and page == 0:
        dt = find_item(root, 'disclaimerText')
        dc = rect('disclaimerCard'); wd = rect('words')
        print(tag, 'lineCount=', dt.property('lineCount'), 'implicitWidth=', dt.property('implicitWidth'),
              'textW=', dt.width(), 'cardW=', dc.width(), 'dc=', dc, 'words=', wd, 'implicitH=', dt.property('implicitHeight'))
        assert dt.property('lineCount') == 5
        assert dt.property('implicitWidth') < dt.width() - 20, (dt.property('implicitWidth'), dt.width())
        assert dt.property('implicitHeight') <= dc.height() - 20
        assert wd is None or not dc.intersects(wd)
    else:
        tr = find_item(root, 'title')
        print(tag, 'title implicitWidth=', tr.property('implicitWidth'))
    assert not problems, problems
    view.close()

run_case('uj_home', volvo, 0, 0, 1280, 720)
run_case('uk_home', jason, 1, 0, 1280, 720)
run_case('uk_home_768x1024', jason, 1, 0, 768, 1024)
run_case('uk_settings', jason, 1, 1, 1280, 720)
print('REAL_CJK_RENDER_OK')
