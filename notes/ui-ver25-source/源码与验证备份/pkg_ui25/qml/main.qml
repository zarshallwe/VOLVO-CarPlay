import QtQuick 2.0

Item {
    id: root
    width: 768; height: 1024
    property int placeX: 0
    property int placeY: 0
    property int placeWidth: 0
    property int placeHeight: 0
    property int banner: 0
    property int full: 0
    property string version: "1.0.4-UI-V25"
    property int activePane: 0
    property int nativeHost: 0
    property int running: 0
    property int ms: 0
    property int step: 0
    property int problem: 0
    property int wall: 0
    property int shownToPhone: 0
    property int phone: 0
    property int asked: 0
    property int joined: 0
    property int paired: 0
    property int verified: 0
    property int chip: 0
    property int session: 0
    property int offers: 0
    property int live: 0
    property int mainPictures: 0
    property int mainWidth: 0
    property int mainHeight: 0
    property int mapPictures: 0
    property int mapWidth: 0
    property int mapHeight: 0
    property int exported: 0
    property int now: 0
    property int playing: 0
    property int mainError: 0
    property int mapDecoder: 0
    property int mapDrawn: 0
    property int mapDisplay: 0
    property int soundKind: 0
    property int sounded: 0
    property int saving: 0
    property int wiped: 0
    property int sure: 0
    // Copying the radio's libraries: 1 it goes on, 2 done, 3 no stick, 4 failed
    property int libraries: 0
    property int libraryDone: 0
    property int libraryCount: 0
    property int libraryKept: 0
    property int libraryCopying: 0
    property string libraryGuide: libraries===1 ? (libraryCopying ? "正在复制到 U 盘" : "正在读取屏幕程序")+(libraryCount ? ": 第 "+libraryDone+" / "+libraryCount : " 个")+"。请保持 U 盘连接并停留在此页。" :
        libraries===2 ? "已保存 "+libraryKept+" / "+libraryCount+" 个文件，现在可拔出 U 盘。" :
        libraries===3 ? "未找到 U 盘，请插入后重新点击。" : "无法复制屏幕程序，详见 U 盘报告。"
    // CarPlay without a cable: 1 it works, 2 it is over, 3 it broke off. How far it came over Bluetooth;
    // the car's hotspot: 1 ready, 2 not told, 3 it does not go on; knocks: 1 our answer is lost, 2 the phone got through;
    // far: 1 a guest of the hotspot answers the radio, 2 the iPhone was found there, 4 it agreed to connect
    property int blue: 0
    property int blueStep: 0
    property int blueError: 0
    property int hotspot: 0
    property int knocks: 0
    property int far: 0
    property string blueGuide: "无线测试（实验）："+(blue===1 ?
        (now ? (mainPictures ? "无线 CarPlay 已正常运行。" : "iPhone 已连接，等待画面。") : live ? "iPhone 已断开，可能再次连接。" : joined ? "iPhone 已连到本机 Wi-Fi，请解锁并允许 CarPlay。" :
         blueStep<2 ? "正在启动。" : blueStep===2 ? "请在手机上关闭再开蓝牙；若无反应，请忽略此车后重配。" :
         blueStep<7 ? "iPhone 正在与本机通信，请稍候。" :
         blueStep===7 ? (hotspot===2 || hotspot===3 ? "请开启车机的 Wi-Fi 热点。" : "iPhone 正在请求 Wi-Fi，正在准备热点。") :
         far>=4 ? "iPhone 已同意连接，请解锁稍候。" : far>=2 ? "已在热点找到 iPhone，请求连接中。" : "请确认 iPhone 已连上车机热点，稍候。") :
        (mainPictures ? "已成功：无线 CarPlay 运行过。" : live ? "iPhone 已连接，但未收到画面。" : joined ? "iPhone 已通过 Wi-Fi 接入，但未完成握手。" :
         blue===3 ? "意外停止。" :
         blueStep<2 ? "车机拒绝接入，错误 "+blueError+"." : blueStep===2 ? "iPhone 未发起连接。" :
         blueStep<5 ? "iPhone 已连接，但未接受配对。" : blueStep===5 ? "iPhone 接受了配对，但未通过签名。" :
         blueStep===6 ? "iPhone 已接受配对，但未请求 CarPlay。" : blueStep===7 ? "车机未提供热点信息。" :
         knocks===1 ? "iPhone 已呼叫本机，但回包未送达（热点未放行）。" : far>=4 ? "iPhone 同意连接，但未到达接收器。" : far>=2 ? "找到 iPhone，但未同意连接。" : far===1 ? "热点有设备应答，但非 CarPlay iPhone。" : "热点无设备应答车机。")+(exported===1 ? " 报告已存到 U 盘。" : " 可在齿轮「测试」页存报告。"))
    Timer { running: !!sure; interval: 5000; onTriggered: sure=0 }
    onRunningChanged: sure=0
    signal wantsFullScreen()
    signal probe(int what)
    property bool over: running>1
    property string guide: running===4 ? "连接程序未能启动，请重新点「开始连接」或重启车机。" :
        running===3 ? "连接程序意外停止，可在右上角齿轮「测试」页保存报告或重连。" :
        running===2 ? (problem ? "连接程序无法启动。" : live ? "已断开连接。" : joined ? "iPhone 已接入但未完成连接。" : phone ? "已发现 iPhone，但未建立连接。" : "车机未检测到 iPhone。")+(exported===1 ? " 报告已存到 U 盘。" : " 可在「测试」页存报告。") :
        running===1 ? (saving ? "正在保存诊断报告，请勿拔出 U 盘。" : step<2 ? "正在准备接收器，请先不要插 iPhone（已插请先拔掉）。" :
                       now ? (mainError ? "iPhone 已连接但中控画面异常，请点「停止」。" : "iPhone 已连接。") :
                       live ? "iPhone 已断开连接，请重新插线或点「停止」。" :
                       joined ? "iPhone 正在接入，请解锁手机并点「允许」CarPlay。" :
                       phone ? "正在呼叫 iPhone，请解锁屏幕并留意「允许」弹窗。" :
                               "接收器已就绪：请现在解锁 iPhone 并插入数据线，手机上点「允许」。") :
        "拔掉 iPhone 线，点「开始连接」，按提示插线。"
    // 0 waiting, 1 good, 2 bad
    function none(text) { return over ? text : "等待中" }
    function row(name,good,bad,yes,no) { return [name, good ? yes : bad ? no : none("未到达"), good ? 1 : bad ? 2 : 0] }
    property var rows: [
        row("车机防火墙", wall===1, wall, "已放行", "错误 "+(wall&65535)),
        row("接收服务广播", shownToPhone===1, shownToPhone || problem, "已广播", "错误 "+(problem || (shownToPhone&65535))),
        row("iPhone 响应", asked>=200 && asked<300, asked, "已应答", asked===1 ? "无应答" : "拒绝: "+asked),
        row("连接到我们", joined, false, "已建立", ""),
        row("配对验证", verified===1, verified===2 || paired===2, "已完成", "被拒绝"),
        row("苹果授权签名", chip>0 && chip<65536, chip>=65536, "签名成功", "芯片未签名"),
        row("声音", sounded, false, soundKind===1 ? "音乐" : soundKind===2 ? "语音" : "已接收", ""),
        row("中控画面", mainPictures && !mainError, mainError, mainWidth+" × "+mainHeight+"  •  "+mainPictures, "错误 "+mainError),
        row("仪表地图", mapDrawn && !mapDecoder && !mapDisplay, mapDecoder || mapDisplay, "已绘制 · "+mapDrawn, mapDisplay ? "显示错误 "+mapDisplay : "解码错误 "+(mapDecoder&65535))
    ]
    property bool big: !!full || !nativeHost
    property int page: 0                                 // 0 the first screen, 1 settings, 2 test
    property bool settings: big && page>0
    onNowChanged: if(now) page=0                         // when the phone has gone, the first screen is there again
    property string words: libraries && running!==1 && blue!==1 ? libraryGuide : blue ? blueGuide : guide
    Rectangle {
        id: pane
        visible: activePane || !nativeHost
        x: placeX; y: placeY
        width: placeWidth || root.width; height: placeHeight || root.height
        color: "#07131d"; clip: true
        Text {
            id: title
            visible: big
            x: 28; y: 24; font.pixelSize: 32; color: "white"; text: settings ? "设置" : "SensusCarPlay"
        }
        // Settings, while no phone is connected, and the way back
        Item {
            objectName: "gear"
            visible: big && (!now || !!mainError || page>0)
            width: 84; height: 84; anchors.right: parent.right; anchors.rightMargin: 8; y: 2
            Repeater {
                model: settings ? 0 : 4
                Rectangle { anchors.centerIn: parent; width: 40; height: 9; radius: 2; color: "#c9dbe5"; rotation: index*45 }
            }
            Rectangle { visible: !settings; anchors.centerIn: parent; width: 29; height: 29; radius: 15; color: "#c9dbe5" }
            Rectangle { visible: !settings; anchors.centerIn: parent; width: 13; height: 13; radius: 7; color: "#07131d" }
            Repeater {
                model: settings ? 2 : 0
                Rectangle { anchors.centerIn: parent; width: 38; height: 5; radius: 2; color: "#c9dbe5"; rotation: index ? 45 : -45 }
            }
            MouseArea { anchors.fill: parent; onClicked: page=page ? 0 : 1 }
        }
        // ---- the tile: how it stands, and below it the way to the whole screen. The picture is only there.
        Column {
            visible: !big
            anchors.centerIn: parent; width: parent.width-56; spacing: 22
            Text {
                visible: !banner && pane.height>300
                width: parent.width; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 32; color: "white"; text: "SensusCarPlay"
            }
            Text {
                objectName: "tileWords"
                width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight
                font.pixelSize: 26; color: running===3 || running===4 ? "#ffca81" : "#77e4d3"
                text: running || blue || libraries===1 ? words : "未连接 CarPlay"
            }
            Rectangle {
                objectName: "wide"
                anchors.horizontalCenter: parent.horizontalCenter
                width: 320; height: 88; radius: 44; color: larger.pressed ? "#36b8a3" : "#44dec4"
                Text { objectName: "wideText"; anchors.centerIn: parent; font.pixelSize: 34; color: "#07131d"; text: "进入全屏" }
            }
        }
        // ---- the first screen
        Item {
            visible: big && page===0
            anchors.fill: parent
            Rectangle {
                objectName: "connect"
                anchors.horizontalCenter: parent.horizontalCenter; y: Math.floor(parent.height/2)-190
                width: 264; height: 264; radius: 132
                color: !start.enabled ? "#2b4352" : running===1 ? "#12303f" : start.pressed ? "#36b8a3" : "#44dec4"
                border.width: running===1 ? 4 : 0; border.color: "#44dec4"
                Text {
                    anchors.centerIn: parent; font.pixelSize: 40; color: !start.enabled ? "#9db6c4" : running===1 ? "white" : "#07131d"
                    text: running===1 ? "停止" : running ? "重新连接" : "开始连接"
                }
                MouseArea {
                    id: start
                    anchors.fill: parent; enabled: libraries!==1 && blue!==1 && (running!==1 || step>1)
                    onClicked: { libraries=0; root.probe(running===1 ? 3 : 1) }
                }
            }
            Text {
                objectName: "words"
                anchors.horizontalCenter: parent.horizontalCenter; y: Math.floor(parent.height/2)+112; width: parent.width-120
                horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; font.pixelSize: 27
                color: running===3 || running===4 ? "#ffca81" : "#77e4d3"; text: words
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 28
                font.pixelSize: 20; color: "#7f98a6"; text: root.version
            }
        }
        // ---- the two tabs
        Row {
            visible: settings
            x: 28; y: 84; spacing: 12
            Repeater {
                model: 2
                Rectangle {
                    objectName: "tab"+index
                    width: (pane.width-68)/2; height: 58; radius: 12; color: page===index+1 ? "#1f4a5c" : "#0f2431"
                    Text { anchors.centerIn: parent; font.pixelSize: 25; color: page===index+1 ? "white" : "#9db6c4"; text: index ? "测试" : "设置" }
                    MouseArea { anchors.fill: parent; onClicked: page=index+1 }
                }
            }
        }
        Item {
            visible: big && page===1
            x: 28; y: 166; width: parent.width-56; height: parent.height-166
            Rectangle {
                width: parent.width; height: explain.y+explain.height+24; radius: 14; color: "#0f2431"
                Text { id: what; x: 24; y: 28; font.pixelSize: 28; color: "#7f98a6"; text: "随车自动启动（已禁用）" }
                Rectangle {
                    objectName: "switch"
                    anchors.right: parent.right; anchors.rightMargin: 24; y: 20; width: 96; height: 52; radius: 26
                    color: "#1b2f3b"
                    Rectangle { x: 4; y: 4; width: 44; height: 44; radius: 22; color: "#4a606d" }
                }
                Text {
                    id: explain
                    objectName: "explain"
                    x: 24; y: 88; width: parent.width-48; wrapMode: Text.WordWrap; font.pixelSize: 23; color: "#7f98a6"
                    text: "此功能尚未完成，已固定关闭（开启会导致打不开）。请每次手动打开本应用，点「开始连接」。"
                }
            }
            Text {
                anchors.bottom: parent.bottom; anchors.bottomMargin: 28; width: parent.width; wrapMode: Text.WordWrap; font.pixelSize: 19; color: "#7f98a6"
                text: "SensusCarPlay "+root.version+"\nBased on LIVI by Lasse Heitgres (https://github.com/f-io/LIVI). GPL-3.0, no warranty."
            }
        }
        // ---- the test: how far it has come, and the reports
        Item {
            visible: big && page===2
            anchors.fill: parent
            Text {
                id: help
                x: 28; y: 158; width: parent.width-56; height: 90
                wrapMode: Text.WordWrap; font.pixelSize: 23; color: running===3 || running===4 ? "#ffca81" : "#77e4d3"; text: words
            }
            Text {
                anchors.right: parent.right; anchors.rightMargin: 28; anchors.bottom: rowsList.top; anchors.bottomMargin: 2
                font.pixelSize: 19; color: "#9db6c4"; text: running===1 ? Math.floor(ms/1000)+" s" : ""
            }
            Column {
                id: rowsList
                x: 28; y: 262; width: parent.width-56
                Repeater {
                    model: 9
                    Item {
                        width: parent.width; height: 44
                        Rectangle { width: parent.width; height: 1; color: "#1d3444" }
                        Text { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 24; color: "white"; text: rows[index][0] }
                        Text {
                            objectName: "row"+index
                            anchors.verticalCenter: parent.verticalCenter; anchors.right: parent.right; font.pixelSize: 24
                            color: ["#9db6c4","#44dec4","#ffca81"][rows[index][2]]; text: rows[index][1]
                        }
                    }
                }
            }
            Rectangle {
                objectName: "button4"
                anchors.bottom: parent.bottom; anchors.bottomMargin: 104; x: 28; width: parent.width-56; height: 56; radius: 12
                color: copying.enabled ? "#c9b8ff" : "#2b4352"
                Text {
                    anchors.centerIn: parent; font.pixelSize: 21; color: copying.enabled ? "#07131d" : "#9db6c4"
                    text: libraries===1 ? "正在复制…" : "提取屏幕程序到 U 盘（调试专用，一般不用点）"
                }
                MouseArea { id: copying; anchors.fill: parent; enabled: running!==1 && blue!==1 && libraries!==1; onClicked: root.probe(6) }
            }
            Row {
                anchors.bottom: parent.bottom; anchors.bottomMargin: 24; x: 28; spacing: 12
                Repeater {
                    model: 4
                    Rectangle {
                        objectName: "button"+index
                        width: (pane.width-92)/4; height: 68; radius: 12
                        color: !tap.enabled ? "#2b4352" : index===3 ? "#8fc7ff" : index===2 ? (sure ? "#ff9b8a" : "#9db6c4") : index ? "#ffe494" : "#44dec4"
                        Text {
                            anchors.centerIn: parent; font.pixelSize: 21; color: tap.enabled ? "#07131d" : "#9db6c4"
                            text: index===3 ? (blue===1 ? "停止无线测试" : "无线测试") : index===2 ? (sure ? "再点确认删除" : ["清除数据","已清除","未清净"][wiped]) : index ? ["保存报告到U盘","已保存到U盘","未找到U盘","保存失败"][exported] : running===1 ? "停止" : running ? "重新连接" : "开始连接"
                        }
                        MouseArea { id: tap; anchors.fill: parent; 
                            enabled: libraries!==1 && (index===3 ? running!==1 || blue===1 : blue!==1 && (index===2 ? running!==1 : index ? over || blue>1 : running!==1 || step>1))
                            onClicked: {
                                if(index!==1) libraries=0;
                                if(index===3) root.probe(5);
                                else if(index!==2) root.probe(index ? 2 : running===1 ? 3 : 1);
                                else if(sure) { sure=0; root.probe(4) }
                                else sure=1;
                            }
                        }
                    }
                }
            }
        }
        // The host draws the phone's picture over this.
        Rectangle {
            objectName: "carplay"
            anchors.fill: parent; visible: !!playing && big; z: 1; color: "black"
            Text { anchors.centerIn: parent; font.pixelSize: 26; color: "#9db6c4"; text: "正在等待 CarPlay 画面" }
            MouseArea {
                id: finger
                anchors.fill: parent; enabled: !!full; preventStealing: true
                // One number: x, y, 1 the finger is down, 2 it moves
                function tell(m,bits) {
                    var x=Math.max(0,Math.min(747,Math.floor(m.x*748/width))), y=Math.max(0,Math.min(855,Math.floor(m.y*856/height)));
                    root.probe(0x1000000+x+y*1024+bits*0x100000);
                }
                property int lastX: 0
                property int lastY: 0
                onPressed: { lastX=mouse.x; lastY=mouse.y; tell(mouse,1) }
                onPositionChanged: { lastX=mouse.x; lastY=mouse.y; tell(mouse,3) }
                onReleased: tell(mouse,0)
                onCanceled: tell({x:lastX,y:lastY},0)
            }
        }
        // A touch anywhere in the tile opens the whole screen, nothing else.
        MouseArea { id: larger; anchors.fill: parent; z: 3; enabled: !full && !!nativeHost; onClicked: root.wantsFullScreen() }
    }
}
