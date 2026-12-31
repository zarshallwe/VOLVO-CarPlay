#!/usr/bin/env python3
"""Drives the packaged page on a PC the way view/shell.cpp does on the unit.

  python build.py && python tests/test_page.py [folder for screenshots]

Needs PySide6. A PC has Qt 6, the unit Qt 5.1. test_unit.py runs the program itself."""
import os
import sys
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
from PySide6.QtCore import QPoint, Qt, QUrl, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickView  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

PKG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "pkg")
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
warnings, failed, commands, full = [], [], [], []


def broken(*what):                                             # else Qt keeps the program alive after an error
    traceback.print_exception(*what); sys.stdout.flush(); os._exit(1)


sys.excepthook = broken


def check(what, ok, seen=""):
    print(("ok    " if ok else "FAILED") + " " + what + ("" if ok else "   " + str(seen)))
    if not ok:
        failed.append(what)


app = QGuiApplication(sys.argv[:1])
qInstallMessageHandler(lambda kind, where, text: warnings.append(text))
view = QQuickView()
view.setResizeMode(QQuickView.SizeRootObjectToView)
view.resize(768, 1024)
view.setSource(QUrl.fromLocalFile(os.path.join(PKG, "qml", "main.qml")))
view.show()
root = view.rootObject()


def part(name, among=None):
    """by its name, also inside a Repeater, which findChild does not see"""
    for item in [root] if among is None else among.childItems():
        found = item if item.objectName() == name else part(name, item)
        if found: return found


root.command.connect(lambda what, value: commands.append((what, value)))
root.fullScreenAsked.connect(lambda: full.append(1))


def tell(**values):
    for k, v in values.items():
        root.setProperty(k, v)
    QTest.qWait(60)


def place(state):
    """what the test car's unit said for the home screen and for full view"""
    x, y, w, h, free = (8, 320, 748, 576, 499) if state == 3 else (10, 56, 748, 856, 56)
    tell(safeX=x, safeY=y, safeWidth=w, safeHeight=h, freeY=free, layoutState=state)


def look(name):
    """a screenshot, and whether every visible text and button is inside the app's place and clear of the others"""
    box, areas = part("box"), []
    inside = box.mapRectToScene(box.boundingRect())

    def walk(item):
        if not item.isVisible():
            return
        text = item.property("text")
        if text or item.property("label"):
            r = item.mapRectToScene(item.boundingRect())
            r.setWidth(min(r.width(), item.property("contentWidth") or r.width()))
            check("%s: inside: %s" % (name, text or item.property("label")), inside.contains(r) and not item.property("truncated"), r)
            areas.append((r, text or item.property("label")))
        if not item.property("label"):
            for c in item.childItems():
                walk(c)
    walk(box)
    for i, (a, s) in enumerate(areas):
        for b, t in areas[i + 1:]:
            if a.intersects(b):
                check("%s: '%s' and '%s' are apart" % (name, s, t), False, (a, b))
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        view.grabWindow().save(os.path.join(SHOTS, name + ".png"))


def tap(name):
    item = part(name)
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, item.mapToScene(QPoint(int(item.width() / 2), int(item.height() / 2))).toPoint())
    QTest.qWait(30)


def did(what, *expected):
    """the commands since the last time"""
    check(what, commands == list(expected), commands); commands.clear()


def asked(what, times):
    """how often full view was asked for since the last time"""
    check(what, len(full) == times, full); full.clear()


says = lambda: part("says").property("text") if part("says").isVisible() else ""
button = lambda: part("again").property("label") if part("again").isVisible() else ""
wait = QTest.qWait

says = lambda: part("says").property("text") if part("says").isVisible() else ""
place(3); look("tile, nothing yet"); did("opened: CarPlay is wanted", (2, 1)); check("no program yet", "Looking for" in says(), says())
tell(car=1); look("tile, no iPhone"); check("no iPhone", says() == "Connect the iPhone.", says()); tap("touch"); did("a tap tells the core nothing"); asked("but leads to full view", 1)
tell(car=2); did("an iPhone comes: once more", (2, 1)); tell(live=1); look("asking"); check("it says so", says() == "Opening CarPlay.", says())
tell(live=2, size=2, pictureHeight=856); look("tile, live"); check("the page makes room", not says())
tap("touch"); asked("a tap on the picture in the tile leads to full view", 1); did("and is not told as a finger on the picture")
place(4); look("full"); did("CarPlay goes on in full view"); tap("touch"); did("there a finger on the picture is told", (3, 1)); asked("and is nothing else", 0)
tell(live=0, pictureHeight=0); look("given back"); check("the iPhone gave the screen back", "Tap to open" in says()); tap("touch"); did("a tap opens it", (2, 1))
for live in (-1, -2, -3, -4): tell(live=live); look("ended %d" % live); check("it ended", "(%d)" % live in says(), says())
tell(car=1, live=-5); look("not back"); check("the iPhone did not come back: what to do", "Unplug" in says(), says())
tell(live=3); look("connects once more"); check("it connects once more", "once more" in says(), says()); tell(car=2, live=-4); did("with the iPhone there again it is to be shown", (2, 1))
tell(size=0); tap("touch"); did("a tap sets the size too, if it is not", (1, 1), (2, 1))
for car, why in ((-1, "out of reach"), (-2, "another CarPlay program"), (-3, "Only one can")): tell(car=car); look("car %d" % car); check(why, why in says(), says())
tell(car=-2, sum=0xD9E75D0D - (1 << 32)); check("with its number", "D9E75D0D" in says(), says())
clear = lambda: part("box").property("color").alpha() == 0
tell(car=2, size=2, live=2, pictureHeight=856); did("an iPhone comes in full view: once more", (2, 1)); check("the core draws over the page, which is not see-through", not clear())
tell(under=1); look("full, an IHU 3.0"); check("on an IHU 3.0 the picture is under the page, which lets it through", clear() and not says(), says())
place(3); look("tile, an IHU 3.0"); check("in the tile there is none: nothing shows through, and the page leads to full view", not clear() and "full view" in says(), says()); tell(under=0)
place(2); did("closed: no more CarPlay", (2, 0))
warnings = [w for w in warnings if "Injection of parameters" not in w]      # Qt 6 wants another way to write it, which Qt 5.1 does not know
check("no warnings from the page", not warnings, warnings)
sys.exit(1 if failed else 0)
