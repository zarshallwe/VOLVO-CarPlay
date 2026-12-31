import os

p = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\qml\main.qml"
raw = open(p, "rb").read()
bom = raw.startswith(b"\xef\xbb\xbf")
t = raw.decode("utf-8-sig" if bom else "utf-8")

old_hdr = "// Lysview UG (0.6.1-ug / UG-V23) - read-only CarPlay component validation; no runtime log export."
assert t.count(old_hdr) == 1
t = t.replace(old_hdr, "// Lysview UH (0.6.2-uh / UH-V24) - independent type=111 CarPlay cluster map stream; no runtime log export.")

old_tag = '    property string buildTag: "UG-V23"'
assert t.count(old_tag) == 1
t = t.replace(old_tag, '    property string buildTag: "UH-V24"')

anchor = '    property string componentText: ""\n'
assert t.count(anchor) == 1
props_add = anchor + (
    '    property string a111StatusText: "独立111仪表流：就绪，未连接 iPhone 时不改仪表"\n'
    '    property string a111Line1: "111读数① 会话=0 信息钩=0 加111=0 特性=0 流见=0 流成=0"\n'
    '    property string a111Line2: "111读数② 端口=0 连接=0 加密=0 收包=0 出图=0 推帧=0"\n'
    '    property string a111Line3: "111读数③ 模式=0 队列=0 已发令=0 超时=0 解密错=0 心跳龄=0"\n'
    '    property int a111Drawing: 0\n'
    '    property int a111UserOn: 1\n'
)
t = t.replace(anchor, props_add)

start_m = '            Rectangle {\n                id: carCard\n'
end_m = '        }\n\n        Item {\n            id: tilePanel\n'
s = t.index(start_m)
e = t.index(end_m, s)
assert s < e

new_block = r'''            Rectangle {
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
'''

t = t[:s] + new_block + t[e:]
out = (b"\xef\xbb\xbf" if bom else b"") + t.encode("utf-8")
open(p, "wb").write(out)
print("QML updated OK, length =", len(out))
