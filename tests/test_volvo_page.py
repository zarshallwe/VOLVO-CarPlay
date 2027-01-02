"""Run after tools/build_group.py. Optional argument is the directory for preview PNGs."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
from PySide6.QtCore import QPoint, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView, QQuickItem
from PySide6.QtTest import QTest

base = Path(__file__).resolve().parents[1] / "app"
conf = dict(tuple(v.strip() for v in line.split("=", 1))
            for line in (base / "app.conf").read_text().splitlines() if "=" in line)
version = " · ".join(conf["VersionName"].split("-")[-2:])
app = QGuiApplication(sys.argv[:1])
view = QQuickView()
view.setSource(QUrl.fromLocalFile(str(base / "build/pkg/qml/main.qml")))
assert view.status() == QQuickView.Ready, view.errors()
root = view.rootObject()
calls, full = [], []
root.command.connect(lambda what, arg: calls.append((what, arg)))
root.fullScreenAsked.connect(lambda: full.append(True))
view.show()
wait = QTest.qWait
left = Qt.LeftButton
no = Qt.NoModifier


def item(name):
    found = root.findChild(QQuickItem, name)
    assert found is not None, name
    return found


def point():
    logo = item("mainLogo")
    return logo.mapToScene(logo.boundingRect().center()).toPoint()


def check_frame(label, status=None):
    stage = item("stage")
    rect = stage.mapRectToScene(stage.boundingRect()).toRect()
    assert stage.isVisible() and item("verText").isVisible() == (status is None)
    assert item("mapNotice").isVisible() == (status is not None)
    detail = item("mapNotice" if status else "verText")
    assert detail.property("text") == (status or version)
    assert detail.property("color").name() == "#ffffff"
    assert [i.property("text") for i in item("title").childItems()] == ["VOLVO", "CarPlay"]
    for obj in [item("title"), item("mainLogo"), detail]:
        r = obj.mapRectToScene(obj.boundingRect()).toRect()
        assert rect.contains(r) and abs(r.center().x() - rect.center().x()) <= 1, r
    assert detail.y() > item("title").height()
    if len(sys.argv) > 1:
        out = Path(sys.argv[1])
        out.mkdir(parents=True, exist_ok=True)
        assert view.grabWindow().copy(rect).save(str(out / (label + ".png")))
    print("OK", label, detail.property("text"), flush=True)


wait(150)
assert item("body").opacity() > 0 and item("lamps").opacity() == 0
QTest.mouseClick(view, left, no, QPoint(56, 90))
assert len(full) == 1
wait(470)
assert 0 < item("lamps").opacity() < 1
assert (4, 30) in calls
root.setProperty("dimRate", 30)
wait(700)
assert all(item(k).opacity() == 1 for k in ("body", "lamps", "caption"))
check_frame("startup")
QTest.mouseClick(view, left, no, point())
assert len(full) == 2
for state, value, msg in (("map-off", 0, "仪表地图已关闭"), ("map-on", 30, "仪表地图已开启")):
    calls.clear()
    QTest.mousePress(view, left, no, point())
    wait(1350)
    assert not calls and len(full) == 2
    wait(320)
    assert calls == [(4, value)], calls
    check_frame(state, msg)
    QTest.mouseRelease(view, left, no, point())
    wait(1400)
    assert len(full) == 2 and calls == [(4, value)]
    assert item("verText").isVisible() and not item("mapNotice").isVisible()
calls.clear()
QTest.mousePress(view, left, no, point())
wait(150)
root.setProperty("layoutState", 1)
wait(1550)
QTest.mouseRelease(view, left, no, point())
assert not calls and len(full) == 2
for k, v in dict(safeX=8, safeY=320, safeHeight=576, layoutState=3).items():
    root.setProperty(k, v)
wait(70)
check_frame("tile")
QTest.mouseClick(view, left, no, point())
assert len(full) == 3
root.setProperty("layoutState", 4)
root.setProperty("live", 2)
root.setProperty("cpActive", 1)
wait(60)
assert not item("stage").isVisible()
QTest.mouseClick(view, left, no, point())
assert calls[-1] == (3, 1) and len(full) == 3
# Simulate an early frame from the shell, before the startup animation completes.
view.setSource(QUrl.fromLocalFile(str(base / "build/pkg/qml/main.qml")))
root = view.rootObject()
wait(100)
assert item("stage").isVisible() and item("caption").opacity() < 1
root.setProperty("cpActive", 1)
root.setProperty("live", 2)
assert not item("stage").isVisible()
wait(1350)
assert not item("stage").isVisible()
root.setProperty("live", 0)
assert item("stage").isVisible() and item("caption").opacity() == 1
print("PASS animation, tap, holds, cancellation, map feedback, layouts, early CarPlay handover")
