// Lysview UH (0.6.2-uh / UH-V24) - independent type=111 CarPlay cluster map stream; no runtime log export.
import QtQuick 2.0
import "Theme.js" as T

Item {
    id: plane
    width: 768; height: 1024

    property int safeX: 0
    property int safeY: 0
    property int safeWidth: 0
    property int safeHeight: 0
    property int freeY: 0
    property int layoutState: 0
    property int car: 0
    property int size: 0
    property int live: 0
    property int streamLive: 0
    property int cidShowing: 0
    property int pictureHeight: 0
    property int dimView: -1
    property int dimMode: 0
    property int camOn: 0
    property bool paused: false
    property bool autoBoot: true
    property int cropPreset: 0
    property string mapViewMsg: ""
    property string buildTag: "UH-V24"
    property string brandNotice: ""
    property string fullNoticeText: ""
    property string disclaimerTextContent: ""

    property int pgpSupported: 1
    property int pgLastReq: 0
    property int pgReqCount: 0
    property int lastKey: 0
    property int winHides: 0
    property int cidFps: 0
    property int dimFps: 0
    property int touchMapped: 0
    property int dipoStatus: 0
    property int dipoOwner: 0
    property int dipoStream: 0
    property int dipoSess: 0
    property int dipoTaken: 0
    property int cropY0: 32
    property int cropNavY0: 32
    property int cropH: 561
    property int dimDrawing: 0
    property int componentRunning: 0
    property string componentText: ""
    property string a111StatusText: "独立111仪表流：就绪，未连接 iPhone 时不改仪表"
    property string a111Line1: "111读数① 会话=0 信息钩=0 加111=0 特性=0 流见=0 流成=0"
    property string a111Line2: "111读数② 端口=0 连接=0 加密=0 收包=0 出图=0 推帧=0"
    property string a111Line3: "111读数③ 模式=0 队列=0 已发令=0 超时=0 解密错=0 心跳龄=0"
    property int a111Drawing: 0
    property int a111UserOn: 1

    signal fullScreenAsked()
    signal command(int what, int value)

    property bool large: size === 1 || size === 2
    property bool full: layoutState === 4
    property bool showing: full && live === 2 && !paused && camOn === 0
    property bool autoCar: true
    property bool autoPending: false
    property bool waiting: false

    property string cropLabel: {
        if (cropPreset === 1) return "构图：均衡视野"
        if (cropPreset === 2) return "构图：纯地图视野"
        if (cropPreset < 0) return "构图：自定义（点按恢复）"
        return "构图：转向提醒优先"
    }
    property string carplayDetail: {
        if (car === -2) return "本车有其他 CarPlay 程序，未做改动。"
        if (car === -1) return "车机 CarPlay 服务无响应，请稍后重试。"
        if (streamLive === 1 || live === 1) return "正在向 iPhone 请求画面…（首次约数秒）"
        if (streamLive < 0 || live < 0) return "连接尚未完成，正在自动重试…"
        if (car === 0) return "正在检测车机 CarPlay 服务。"
        if (car === 1) return "未连接 iPhone：请连接 USB 1 数据口。"
        if (car === 2) return "iPhone 已连接 · 点按进入全屏"
        return "等待车机 CarPlay 服务就绪。"
    }
    property string dimStatusLine: {
        if (camOn === 1) return "倒车影像/通话让位中"
        if (paused) return "已退回车机 · 原生 CarPlay 不受干扰"
        if (dimMode === 1) return "仪表大图：转向提醒模式"
        return "仪表大图：有地图就显示，无图交还原生"
    }

    function enterCarPlay() {
        plane.paused = false
        plane.command(12, 1)
    }

    Rectangle {
        id: box
        objectName: "box"
        visible: plane.safeWidth > 0
        x: plane.safeX; y: plane.freeY
        width: plane.safeWidth; height: plane.safeY + plane.safeHeight - plane.freeY
        clip: true
        color: T.surface

        Item {
            id: fullPanel
            visible: plane.full && !plane.showing && plane.camOn === 0
            x: 0; y: 0; width: box.width; height: box.height

            Image {
                id: brandLogo
                objectName: "brandLogo"
                x: 28; y: 8; width: 84; height: 36
                source: "brand_logo.png"
                fillMode: Image.PreserveAspectFit
                smooth: true
            }
            Text {
                id: titleText
                objectName: "titleText"
                x: 120; y: 8; width: box.width - 286; height: 34
                text: "Lysview CarPlay"
                color: T.text; font.pixelSize: 28; font.bold: true
                wrapMode: Text.NoWrap
            }
            Text {
                id: tagText
                objectName: "tagText"
                x: box.width - 152; y: 10; width: 124; height: 30
                text: plane.buildTag
                color: T.good; font.pixelSize: 22; font.bold: true
                horizontalAlignment: Text.AlignRight
                wrapMode: Text.NoWrap
            }
            Text {
                id: brandNotice
                objectName: "brandNotice"
                visible: plane.brandNotice.length > 0
                x: 28; y: 44; width: box.width - 56; height: 22
                text: plane.brandNotice
                color: "#f5c542"; font.pixelSize: 16; font.bold: true
                wrapMode: Text.NoWrap
            }

            Rectangle {
                id: carCard
                objectName: "carplayTile"
                x: 28; y: 72; width: box.width - 56; height: 96; radius: 16; color: T.card
                property alias detail: carDetail.text
                signal tapped()
                enabled: plane.car > 0
                onTapped: plane.enterCarPlay()
                Text {
                    x: 16; y: 4; width: parent.width - 32; height: 22
                    text: "CarPlay 状态"
                    color: T.text2; font.pixelSize: 19; wrapMode: Text.NoWrap
                }
                Text {
                    id: carDetail
                    objectName: "carDetailText"
                    x: 16; y: 28; width: parent.width - 32; height: 64
                    text: plane.carplayDetail
                    color: T.text; font.pixelSize: 20; wrapMode: Text.WordWrap
                }
                MouseArea { anchors.fill: parent; enabled: parent.enabled; onClicked: parent.tapped() }
            }

            Key {
                id: btnFullCar
                objectName: "btnFullCar"
                x: 28; y: 176; width: (box.width - 72) / 2; height: 52
                strong: false; fontSize: 20
                label: "无需进入全屏"
                enabled: false
                onTapped: { }
            }
            Key {
                id: btnGoHome
                objectName: "btnGoHome"
                x: 44 + (box.width - 72) / 2; y: 176; width: (box.width - 72) / 2; height: 52
                fontSize: 20
                label: "退回车机界面"
                onTapped: { plane.paused = true; plane.command(12, 0) }
            }
            Key {
                id: btnMapView
                objectName: "btnMapView"
                x: 28; y: 236; width: (box.width - 72) / 2; height: 52
                fontSize: 20
                label: "111独立流·不改仪表设置"
                enabled: false
                onTapped: { }
            }
            Key {
                id: btnAutoBoot
                objectName: "btnAutoBoot"
                x: 44 + (box.width - 72) / 2; y: 236; width: (box.width - 72) / 2; height: 52
                fontSize: 20
                label: "自启已关闭（手动启动）"
                enabled: false
                onTapped: { }
            }
            Key {
                id: btnComponents
                objectName: "btnComponents"
                x: 28; y: 296; width: box.width - 56; height: 52
                fontSize: 20
                label: plane.componentRunning ? "正在只读提取，请稍候…" : "只读提取 CarPlay 组件到 U 盘"
                enabled: !plane.componentRunning
                onTapped: plane.command(16, 1)
            }

            Rectangle {
                id: dimCard
                objectName: "dimCard"
                x: 28; y: 356; width: box.width - 56; height: 134; radius: 16; color: T.card
                Text {
                    id: dimStateText
                    objectName: "dimStateText"
                    x: 16; y: 4; width: parent.width - 32; height: 26
                    text: plane.dimStatusLine
                    color: T.good; font.pixelSize: 20; wrapMode: Text.NoWrap
                }
                Text {
                    id: dimViewHint
                    objectName: "dimViewHint"
                    x: 16; y: 32; width: parent.width - 32; height: 24
                    text: "111独立流嵌入双表走廊 · 当前底图 view=" + plane.dimView
                    color: T.text; font.pixelSize: 17; wrapMode: Text.NoWrap
                }
                Text {
                    id: mapMsgText
                    objectName: "mapMsgText"
                    x: 16; y: 58; width: parent.width - 32; height: 72
                    text: plane.componentText !== "" ? plane.componentText : (plane.mapViewMsg !== "" ? plane.mapViewMsg : "独立111仪表：无需进全屏也保持高德地图。提取组件请断开 iPhone、插 U 盘点上方按钮（存入 LysviewUG-components）")
                    color: T.text2; font.pixelSize: 16; wrapMode: Text.WordWrap
                }
            }

            Rectangle {
                id: card111
                objectName: "card111"
                x: 28; y: 498; width: box.width - 56; height: 132; radius: 16; color: T.card
                Text {
                    id: a111StatusItem
                    objectName: "a111StatusItem"
                    x: 14; y: 4; width: parent.width - 28; height: 26
                    text: plane.a111StatusText
                    color: T.good; font.pixelSize: 17; font.bold: true; wrapMode: Text.NoWrap
                }
                Text {
                    id: a111L1
                    objectName: "a111L1"
                    x: 14; y: 34; width: parent.width - 28; height: 28
                    text: plane.a111Line1
                    color: T.text; font.pixelSize: 16; wrapMode: Text.NoWrap
                }
                Text {
                    id: a111L2
                    objectName: "a111L2"
                    x: 14; y: 68; width: parent.width - 28; height: 28
                    text: plane.a111Line2
                    color: T.text; font.pixelSize: 16; wrapMode: Text.NoWrap
                }
                Text {
                    id: a111L3
                    objectName: "a111L3"
                    x: 14; y: 102; width: parent.width - 28; height: 28
                    text: plane.a111Line3
                    color: T.text2; font.pixelSize: 16; wrapMode: Text.NoWrap
                }
            }

            Rectangle {
                id: diagCard
                objectName: "diagCard"
                x: 28; y: 638; width: box.width - 56; height: 128; radius: 16; color: T.card
                Text {
                    objectName: "diagLine1"
                    x: 14; y: 3; width: parent.width - 28; height: 28
                    text: "读数① 布局=" + plane.layoutState + " 流=" + plane.streamLive + " 中控画=" + plane.cidShowing + " 仪表画=" + plane.dimDrawing + " 触摸=" + plane.touchMapped
                    color: T.text; font.pixelSize: 16; wrapMode: Text.NoWrap
                }
                Text {
                    objectName: "diagLine2"
                    x: 14; y: 34; width: parent.width - 28; height: 28
                    text: "读数② DiPO: 状态=" + plane.dipoStatus + " 归属=" + plane.dipoOwner + " 流=" + plane.dipoStream + " 会话=" + plane.dipoSess + " 已取=" + plane.dipoTaken
                    color: T.text; font.pixelSize: 16; wrapMode: Text.NoWrap
                }
                Text {
                    objectName: "diagLine3"
                    x: 14; y: 65; width: parent.width - 28; height: 28
                    text: "读数③ 帧率: 中控=" + plane.cidFps + " 仪表=" + plane.dimFps + " 底图view=" + plane.dimView + " 111画=" + plane.a111Drawing
                    color: T.text; font.pixelSize: 16; wrapMode: Text.NoWrap
                }
                Text {
                    objectName: "diagLine4"
                    x: 14; y: 96; width: parent.width - 28; height: 28
                    text: "读数④ Qt键=" + plane.lastKey + "(0x" + plane.lastKey.toString(16) + ") 库视图=" + plane.pgpSupported + " 窗隐=" + plane.winHides
                    color: T.text2; font.pixelSize: 16; wrapMode: Text.NoWrap
                }
            }

            Text {
                id: fullNotice
                objectName: "fullNotice"
                visible: plane.fullNoticeText.length > 0
                x: 28; y: 770; width: box.width - 56; height: 24
                text: plane.fullNoticeText
                color: T.text2; font.pixelSize: 14
                wrapMode: Text.NoWrap
            }
            Text {
                id: gestureHint
                objectName: "gestureHint"
                x: 32; y: 798; width: box.width - 64; height: 26
                text: "物理 Home 键退出回车机 · 点应用图标或按钮再进全屏"
                color: T.text2; font.pixelSize: 16
                wrapMode: Text.NoWrap
            }
        }

        Item {
            id: tilePanel
            visible: !plane.full && plane.camOn === 0
            x: 0; y: 0; width: box.width; height: box.height
            Text {
                id: tileTitle
                objectName: "tileTitle"
                x: 28; y: 12; width: box.width - 170; height: 36
                text: "Lysview CarPlay"
                color: T.text; font.pixelSize: 28; font.bold: true
                wrapMode: Text.NoWrap
            }
            Image {
                x: box.width - 116; y: 12; width: 88; height: 40
                source: "brand_logo.png"; fillMode: Image.PreserveAspectFit; smooth: true
            }
            Rectangle {
                id: disclaimerCard
                objectName: "disclaimerCard"
                visible: plane.disclaimerTextContent.length > 0
                x: 28; y: 156; width: box.width - 56; height: 108; radius: 12
                color: "#2a2114"; border.color: "#6e5626"; border.width: 1
                Text {
                    id: disclaimerText
                    objectName: "disclaimerText"
                    visible: plane.disclaimerTextContent.length > 0
                    x: 12; y: 5; width: parent.width - 24; height: 98
                    text: plane.disclaimerTextContent
                    color: "#e8c36a"; font.pixelSize: 15; lineHeight: 19; lineHeightMode: Text.FixedHeight
                    wrapMode: Text.NoWrap
                }
            }
            Text {
                id: tileSub
                objectName: "tileSub"
                x: 28; y: 58; width: box.width - 56; height: 34
                text: plane.paused ? "已退回车机 · 点下方重新进入全屏" : (plane.car === 2 ? "iPhone 已连接 · 点下方进全屏" : "插 USB 1 连 iPhone，可自动进全屏")
                color: T.text2; font.pixelSize: 20; wrapMode: Text.NoWrap
            }
            Text {
                objectName: "tileDiag"
                x: 28; y: 100; width: box.width - 56; height: 28
                text: "读数：布局=" + plane.layoutState + " 流=" + plane.streamLive + " 仪表画=" + plane.dimDrawing + " DiPO=" + plane.dipoStatus
                color: T.text2; font.pixelSize: 18; wrapMode: Text.NoWrap
            }
            Key {
                id: openKey
                objectName: "open"
                x: 28; y: box.height - 100; width: box.width - 56; height: 80
                label: "全屏 CarPlay"
                strong: true; fontSize: 24
                onTapped: { plane.paused = false; plane.command(12, 1) }
            }
        }

        Text {
            objectName: "again"
            x: 40; width: box.width - 80
            anchors.bottom: parent.bottom; anchors.bottomMargin: 36
            visible: plane.showing && plane.large && plane.pictureHeight > 0 && plane.pictureHeight < 600
            color: T.text2; font.pixelSize: 24; wrapMode: Text.WordWrap
            text: "当前为较小画面：拔掉 iPhone 重插一次即可切换全尺寸画面。"
        }
        MouseArea { objectName: "touch"; anchors.fill: parent; enabled: plane.showing && plane.camOn === 0; onPressed: plane.command(3, 1) }
    }
}
