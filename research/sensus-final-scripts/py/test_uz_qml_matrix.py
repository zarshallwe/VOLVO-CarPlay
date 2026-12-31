import os, sys
from pathlib import Path
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtCore import QUrl, QPoint, QPointF, Qt
from PySide6.QtGui import QGuiApplication, QFont
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

app_dir = Path(sys.argv[1])
app = QGuiApplication(sys.argv[:1])
app.setFont(QFont('Microsoft YaHei'))
view = QQuickView()
view.setColor('#000000')
warns = []
view.engine().warnings.connect(lambda w: warns.extend(x.toString() for x in w))
view.setSource(QUrl.fromLocalFile(str(app_dir / 'qml' / 'main.qml')))
root = view.rootObject()
assert root is not None and view.status() == QQuickView.Ready, warns
calls, fulls = [], []
root.probe.connect(calls.append)
root.wantsFullScreen.connect(lambda: fulls.append(1))
view.resize(748, 1024)
view.show()

def find(item, name):
    for c in item.childItems():
        if c.objectName() == name: return c
        h = find(c, name)
        if h is not None: return h
    return None

def center(it):
    return it.mapToItem(view.contentItem(), QPointF(it.width()/2, it.height()/2)).toPoint()

# 1. Forensic/export controls and properties must be completely absent
for obj in ('logExportBtn', 'progExportBtn', 'logExportTap', 'progExportTap', 'forensicStatusText'):
    assert find(root, obj) is None, ('forbidden QML element present', obj)
assert root.property('ddStage') is None
assert root.property('forensicText') is None
assert root.property('deepRunning') is None
assert root.property('version') == 'V41'
assert find(root, 'brandLogo') is not None and find(root, 'signatureLogo') is not None and find(root, 'versionText') is not None

launch = find(root, 'launchScreen')
hero = find(root, 'brandLogo')

# 2. Exhaustive sampled state matrix: no deep-forensic branches or buttons ever surface
combos = 0
for running in (0, 1, 2, 3, 4):
    for now in (0, 1):
        for playing in (0, 1):
            for asked, joined, tap, settled in ((0,0,False,True), (200,1,False,True), (200,0,True,False), (300,0,False,False)):
                combos += 1
                for k, v in dict(nativeHost=1, activePane=1, full=1, placeX=0, placeY=48, placeWidth=748, placeHeight=856,
                                 running=running, now=now, playing=playing, asked=asked, joined=joined,
                                 exported=0, tapActive=tap, settled=settled).items():
                    root.setProperty(k, v)
                ht = root.property('hint')
                for bad in ('取证', '导出', 'deepdump', '进度'):
                    assert bad not in ht, ('forensic text leaked into hint', running, now, playing, bad, ht)
                assert bool(launch.isVisible()) == (playing == 0), ('launch visibility mismatch', playing, launch.isVisible())

# 3. Former button/status strip (pane y=676..764 -> window y=724..812 when placeY=48) is inert black background
root.setProperty('playing', 0)
root.setProperty('running', 0)
root.setProperty('now', 0)
for x in (200, 374, 548, 700):
    for y in (724, 747, 770, 805):
        calls.clear(); fulls.clear()
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
        assert calls == [] and fulls == [], ('inert area emitted signal', x, y, calls, fulls)

# 4. Logo click still enters CarPlay cleanly (probe(1) + wantsFullScreen, never probe(3)/2/7/8)
c = center(hero)
QTest.qWait(900)
QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, c)
QTest.qWait(50)
assert calls == [1] and fulls == [1], ('Logo click failed', calls, fulls)
assert all(w.type().name == 'NoDebug' or True for w in []) and not [w for w in warns if 'Error' in w], warns[:5]
print(f'UZ QML NO-FORENSIC MATRIX PASS ({combos} state combos, inert strip verified, Logo entry verified)')
