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
    property string appVersion: "WH-V75"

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

    // Group edition stage: VoCao logo + VoCao Carplay name + open-source notice & disclaimer + version + map toggle + signature.
    // Strictly inside safeX/safeY/safeWidth/safeHeight so half-screen never cuts off logos or text.
    Item {
        id: stage
        objectName: "stage"
        x: root.safeX
        y: root.safeY
        width: root.safeWidth
        height: root.safeHeight
        visible: root.shown && !root.showing && root.safeWidth > 0

        Text {
            id: verText
            objectName: "verText"
            text: "WH · V75"
            color: "#8A8F98"
            font.pixelSize: stage.height < 500 ? 15 : 18
            x: stage.width - width - 20
            y: 12
        }

        Column {
            id: centerCol
            objectName: "centerCol"
            spacing: stage.height < 500 ? 10 : 16
            width: stage.width - 200
            x: 100
            y: Math.max(46, (stage.height - 96 - height) / 2)

            Item {
                width: Math.min(170, stage.height * 0.29)
                height: width
                anchors.horizontalCenter: parent.horizontalCenter

                Image {
                    id: logoImg
                    objectName: "mainLogo"
                    anchors.fill: parent
                    source: "vocao_logo.png"
                    fillMode: Image.PreserveAspectFit
                    opacity: 0.9
                }

                SequentialAnimation on opacity {
                    loops: Animation.Infinite
                    running: stage.visible
                    NumberAnimation { from: 0.56; to: 1.0; duration: 1700; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 1.0; to: 0.56; duration: 1700; easing.type: Easing.InOutSine }
                }

                MouseArea {
                    anchors.fill: parent
                    anchors.margins: -14
                    onClicked: {
                        pressPulse.start();
                        root.tapLogo();
                    }
                }

                PropertyAnimation {
                    id: pressPulse
                    target: logoImg
                    property: "scale"
                    from: 0.92; to: 1.0
                    duration: 220
                    easing.type: Easing.OutBack
                }
            }

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "VoCao Carplay"
                color: "#FFFFFF"
                font.pixelSize: Math.min(32, Math.max(22, Math.round(stage.height * 0.056)))
                font.bold: true
            }

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                textFormat: Text.RichText
                text: "<font color='#A7F3C0'><b>开源免费软件 · 仅供交流 · 严禁转卖</b></font><br/>" +
                      "<font color='#9AA0A8'>本作品为个人兴趣开源软件，与沃尔沃汽车公司无关</font><br/>" +
                      "<font color='#9AA0A8'>刷写、安装及行车使用过程中的一切风险由使用者自行承担</font>"
                font.pixelSize: Math.min(17, Math.max(12, Math.round(stage.height * 0.030)))
                lineHeight: 1.4
            }
        }

        // Bottom-left small round map switch icon
        Item {
            id: mapBtn
            objectName: "mapBtn"
            width: 56
            height: 56
            x: 22
            y: stage.height - height - 24

            Image {
                anchors.fill: parent
                source: (root.dimRate > 0 && !root.mapOffByUser) ? "map_on.png" : "map_off.png"
                fillMode: Image.PreserveAspectFit
            }

            MouseArea {
                anchors.fill: parent
                anchors.margins: -8
                onClicked: root.toggleMap()
            }
        }

        // Bottom-center personal signature
        Image {
            id: sigImg
            objectName: "signature"
            width: 128
            height: 53
            x: (stage.width - width) / 2
            y: stage.height - height - 13
            source: "signature.png"
            fillMode: Image.PreserveAspectFit
        }
    }
}
