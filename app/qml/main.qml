import QtQuick 2.0

Item {
    id: root
    width: 768
    height: 1024

    // Properties written by the unmodified upstream shell.cpp
    property int safeX: 10
    property int safeY: 56
    property int safeWidth: 748
    property int safeHeight: 856
    property int freeY: 56
    property int layoutState: 4
    property int car: 0
    property int sum: 0
    property int size: 0
    property int live: 0
    property int pictureHeight: 0
    property int under: 0
    property int dim: 0
    property int dimRate: 0
    property int cpActive: 0
    property int dimChip: 0
    property int route: 0
    property int lent: 0
    property int pinch: 0
    property string appVersion: "WN-V80"

    // Upstream CarPlay-Core example interaction model (IHU 3.2 never stops/rejoins the session)
    property bool shown: layoutState === 3 || layoutState === 4
    property bool full: layoutState === 4
    property bool showing: full && cpActive === 1 && live === 2
    property bool wantPicture: full && cpActive === 1   /* CarPlay picture only after logo tap */

    property bool mapOffByUser: false

    signal fullScreenAsked()
    signal command(int what, int value)

    onWantPictureChanged: command(2, root.wantPicture ? 1 : 0)
    onCarChanged: if (car === 2 && root.wantPicture) root.command(2, 1)

    function tapLogo() {
        // User tap: ask shell.cpp for full view (it retries until state 4, never stuck in half-screen);
        // once in full view, wantPicture pulls the stream; if already in full view without picture, retry stream here.
        root.fullScreenAsked();
        if (root.car === 2 && root.live < 2) {
            if (root.size === 0) root.command(1, 1);
            root.command(2, 1);
        }
    }

    function toggleMap() {
        var onNow = (root.dimRate > 0 && !root.mapOffByUser);
        if (onNow) {
            root.mapOffByUser = true;
            root.command(4, 0);
        } else {
            root.mapOffByUser = false;
            root.command(4, 30);
        }
    }

    Component.onCompleted: {
        root.command(4, 30);
    }

    // Signals to shell.cpp are connected AFTER QML Component.onCompleted (in shell_qml_loaded after setSource).
    // Run boot sync 200 ms later so command/fullScreenAsked reliably reach shell.cpp.
    Timer {
        id: bootSync
        objectName: "bootSync"
        interval: 200
        repeat: false
        running: true
        onTriggered: {
            root.command(2, root.wantPicture ? 1 : 0);
            root.command(4, root.mapOffByUser ? 0 : 30);
        }
    }

    Rectangle {
        id: box
        objectName: "box"
        visible: root.safeWidth > 0
        x: root.safeX
        y: root.safeY
        width: root.safeWidth
        height: root.safeHeight
        color: root.showing && root.under ? "transparent" : "#000000"

        MouseArea {
            objectName: "touch"
            anchors.fill: parent
            onPressed: if (root.showing && root.full) root.command(3, 1)
            onClicked: if (!root.showing) root.tapLogo()
        }
    }

    // Use only QtQuick 2.0 features available on Sensus Qt 5.1.
    Item {
        id: stage
        objectName: "stage"
        x: root.safeX
        y: root.safeY
        width: root.safeWidth
        height: root.safeHeight
        visible: root.shown && !root.showing && width > 0 && height > 0
        property real factor: Math.min(width / 748, height / 600, 1)
        property bool introduced: false

        function showOnce() {
            if (visible && !introduced) {
                introduced = true;
                intro.start();
            }
        }
        Component.onCompleted: showOnce()
        onVisibleChanged: {
            if (visible) {
                showOnce();
            } else {
                hold.stop();
                notice.stop();
            }
        }

        Item {
            id: carArt
            objectName: "mainLogo"
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.verticalCenter: parent.verticalCenter
            anchors.verticalCenterOffset: -Math.round(stage.height * 0.073)
            width: Math.round(560 * stage.factor)
            height: Math.round(106 * stage.factor)

            Image {
                id: body
                objectName: "body"
                anchors.fill: parent
                source: "s60.png"
                opacity: 0
            }
            Image {
                id: lamps
                objectName: "lamps"
                anchors.fill: parent
                source: "lamps.png"
                opacity: 0
            }
            MouseArea {
                id: logoTouch
                objectName: "logoTouch"
                anchors.fill: parent
                anchors.margins: -12
                // Qt 5.1 has no pressAndHoldInterval. A consumed hold must
                // never turn into a fullscreen request when the finger lifts.
                onPressed: hold.restart()
                onReleased: {
                    if (hold.running) {
                        hold.stop();
                        root.tapLogo();
                    }
                }
                onExited: hold.stop()
                onCanceled: hold.stop()
            }
        }
        Timer {
            id: hold
            interval: 1500
            repeat: false
            onTriggered: {
                if (stage.visible && logoTouch.pressed && logoTouch.containsMouse) {
                    root.toggleMap();
                    notice.restart();
                }
            }
        }
        Timer {
            id: notice
            interval: 1500
            repeat: false
        }

        Item {
            id: caption
            objectName: "caption"
            width: parent.width
            y: Math.round(stage.height / 2 + 59 * stage.factor)
            height: Math.round(82 * stage.factor)
            opacity: 0
            Row {
                id: title
                objectName: "title"
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Math.round(10 * stage.factor)
                Text {
                    text: "VOLVO"
                    color: "#FFFFFF"
                    font.pixelSize: Math.round(31 * stage.factor)
                    font.letterSpacing: 4 * stage.factor
                    font.bold: true
                }
                Text {
                    text: "CarPlay"
                    color: "#FFFFFF"
                    font.pixelSize: Math.round(31 * stage.factor)
                    font.letterSpacing: 1.6 * stage.factor
                }
            }
            Text {
                id: verText
                objectName: "verText"
                text: "WN · V80"
                anchors.horizontalCenter: parent.horizontalCenter
                y: Math.round(48 * stage.factor)
                font.pixelSize: Math.round(19 * stage.factor)
                font.letterSpacing: 1.6 * stage.factor
                color: "#FFFFFF"
                visible: !notice.running
            }
            Text {
                objectName: "mapNotice"
                text: root.mapOffByUser ? "仪表地图已关闭" : "仪表地图已开启"
                anchors.horizontalCenter: parent.horizontalCenter
                y: verText.y
                font.pixelSize: verText.font.pixelSize
                color: "#FFFFFF"
                visible: notice.running
            }
        }

        ParallelAnimation {
            id: intro
            NumberAnimation { target: body; property: "opacity"; from: 0; to: 1; duration: 500; easing.type: Easing.InOutSine }
            SequentialAnimation {
                PauseAnimation { duration: 300 }
                NumberAnimation { target: lamps; property: "opacity"; from: 0; to: 1; duration: 700; easing.type: Easing.InOutSine }
            }
            SequentialAnimation {
                PauseAnimation { duration: 600 }
                NumberAnimation { target: caption; property: "opacity"; from: 0; to: 1; duration: 600; easing.type: Easing.InOutSine }
            }
        }
    }
}
