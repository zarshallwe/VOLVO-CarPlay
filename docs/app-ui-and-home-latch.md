# 群友版 UI 与物理 Home 防拉回机制（`app/shell.cpp` + `app/qml/main.qml`）

本文专门讲群友版 App 层（与 C 核心同级编译）的两个核心能力：
1. 极简、不会被半屏裁切的 VoCao 品牌启动页；
2. **用户点 Logo 进全屏、按物理 Home 退出后绝不强制跳回**的稳定状态机。

## 1. 品牌规范（用户既定硬约束）

群友版与自用版严格分开：
- **群友版（本仓库 `app/` 与开源 Release）**：
  - 软件名：**`VoCao Carplay`**（大小写精确：`V` 大写、`C` 和 `P` 大写、`oCao` 与 `arplay` 小写，中间有空格）；
  - 商店图标 `app/icon.png`：**“JL”** 标识；
  - 启动页车标 `app/qml/vocao_logo.png`：**`VoCao`** 铁标（**不使用沃尔沃车标**）；
  - 必须包含：开源免费说明、非官方声明、风险自担免责声明。
- **自用版（不在本仓库 `main` 发布）**：名称 `CarPlay Ultra`，保留沃尔沃车标与个人签名。两套 QML 与 `app.conf` 分开维护，绝不混进同一个目录靠编译开关临时换名。

## 2. QML 布局与安全区（`app/qml/main.qml`）

车机有两种常见显示形态：
- **全屏 App 视图**：整个中控屏（物理画布 `748×856` 坐标空间）可用；
- **半屏 / 卡片视图**：App 只占屏幕上半或一块区域，`viewArea`/`safeArea` 会变窄、高度变小。若把按钮写死在 `y = 780`，半屏时按钮和签名就会被切到屏外或压在底下。

`main.qml` 的做法：
- 所有位置与尺寸都基于车机传进来的 `safeX`、`safeY`、`safeWidth`、`safeHeight` 计算（`safeX/safeY` 是当前可见安全区左上角，`safeWidth/safeHeight` 是安全区宽高）。
- 居中 Logo 组：正中间放 `vocao_logo.png`，用 QML 动画做**呼吸缩放/透明度动效**（用户喜欢的“黑白帅气简洁界面”），下方文字 `VoCao Carplay` 与三行说明。
- 三行说明文字包含：
  - `开源免费软件 · 仅供交流 · 严禁转卖`（关于该声明与 GPLv2 法律边界的关系，见 [license-and-boundaries.md](license-and-boundaries.md)）；
  - 非沃尔沃官方出品声明；
  - 风险自担提示。
- **右上角版本号**：`id: verText`（`objectName: "verText"`），`text: "XL · V90"`，同时根属性 `property string appVersion: "XL-V90"`（当前默认群友版；每次发布用 `tools/build_group.py` 同步）。后者供外部脚本/测试核对版本一致性，前者直接肉眼可见。**改版本必须同步改这两处和 `app.conf`**（脚本 `tools/build_group.py` 已自动完成）。
- **左下角仪表地图开关**：`56×56` 圆角/圆形触摸区，图标为 `qml/map_on.png` / `map_off.png`，在 `safeX` 内侧下方；`Component.onCompleted` 默认发 `command(4, 30)` 打开仪表 30fps 地图，点击切换发 `command(4, 0)` 关闭或 `command(4, 30)` 开启。这里的 `command(4, ...)` 对应 C 层暴露给 QML 的命令通道中的仪表地图开关类型。

## 3. C++ 窗口层：`shell.cpp` 为什么手写 meta-object

车机 Qt 是 **Qt 5.1**，且本项目的交叉编译环境不依赖 Qt 完整头文件目录和 `moc` 元对象编译器，因此 `shell.cpp`/`qt_min.h`/`view.h` 采用**手写 Qt 静态元对象表**的方式声明：
- 类继承 `QObject`（通过最小化声明的 Qt 符号链接车机 `Qt5Core.dll`）；
- 手写 `QMetaObject` 字符串表（类名、方法签名串、属性表偏移）、`qt_metacall` 分发函数，把 QML 里调用的 `command(int, int)`、`text`/`property` 等映射到 C++ 成员函数；
- 用 `QQuickView`/`QQuickItem` 加载 QML，并用 C++ 控制窗口在 CarPlay 屏幕栈中的放置位置。

**改 `shell.cpp` 函数签名的高风险坑**：
- 手写 meta-object 字符串里的方法签名（如 `"command(int,int)"`）必须与 `qt_metacall` 里的分支索引、参数类型解包严格一致。改了函数名或参数个数而忘了改字符串表或索引，运行时 QML 调不动 C++，或者调用串到别的槽函数。
- 只使用 `QtQuick 2.0`（QML 首行 `import QtQuick 2.0`）与 Qt 5.1 已支持的属性/动画语法，不要写 Qt 5.8+/Qt 6 的新 QML 属性（如某些新的 `anchors` 便利属性或 `font` 新特性），否则车机 QML 引擎加载报错白屏。

## 4. 状态机详解：怎么做到“点 Logo 全屏、Home 退出不跳回”

### 4.1 用户明确的交互要求（按优先级）

1. 冷启动/正常启动时，如果用户还没主动点进全屏 CarPlay，可以停在 App 自己的简洁 Logo 页，不要粗暴抢屏；
2. 用户点 Logo 后进入全屏 CarPlay（握手建立与全屏推流衔接）；
3. **用户按物理 Home 回车机桌面后，绝不允许过 1 秒或几秒又自动弹回全屏 CarPlay**（这是此前多版实车最恼人的 bug 之一）；
4. 用户之后再次点击车机桌面上的 App 图标（从后台切回）时，群友 App 窗口可以回到前台（Logo 页），再点 Logo 即进入全屏 CarPlay。

### 4.2 核心状态变量与不变量

| 变量 | 含义 | 何时置位 / 清零 |
|---|---|---|
| `homeLeft` | **Home 锁存位**：用户主动离开了全屏 | 离开全屏（`prevPlace==4 && newS!=4`）或进入后台（place 1/2 等）时置 `true`；仅在**点 Logo (`onFull`)** 或 **App 从不可见重新变可见（`!prevVis && nowVis`）** 时清 `false` |
| `cpActive` | 用户当前是否希望全屏 CarPlay 保持激活 | 点 Logo 时置 `1`；Home 离开或进入后台时清 `0` |
| `fullTries` | 剩余的延迟补发次数（不含已经立即发出的那一次请求） | `beginFull(1, 350)` 把剩余补发数设为 1，即立即请求 1 次 + 350ms 后最多补发 1 次；`fullNextAt` 记录下次可发时间戳；任何 Home/离开事件立即清 `0` 取消重试 |
| `prevVis` / `prevPlace` | 上一次回调时的可见性与位置状态 | 每次状态更新末尾记录，用来区分“状态没变”与“真实切换” |

### 4.3 关键代码路径

1. **启动（`start()`）**：窗口 QML 加载后设 `cpActive = 0; lastWantShow = -1`（`shell.cpp:224`），停在 VoCao Logo 页，不自动推 CarPlay 画面。`applyLayout()` 开头若检测到可见性变化先请求一次窗口全屏，但 `cpActive` 仍为 0，`show()` 里 `wantPic = (last.layoutState == 4 && cpActive)` 为假，不拉出 CarPlay 视频画面。
2. **点 Logo（`onFull()`，`shell.cpp:184-195`）**：
   - 立即 `homeLeft = false; cpActive = 1;` 并同步 QML 属性；
   - 若 `last.layoutState != 4`，立即调 `requestFullScreenView()` 并 `beginFull(1, 350u)`（设置 350ms 后最多 1 次重试）；
   - 调 `show()`：当 `layoutState == 4 && cpActive` 成立且 `carplay_live == LIVE_YES` 时放置 `PLACE_FULL` CarPlay 画面。
3. **从后台/隐藏重按车机 App 图标（`applyLayout()`，`shell.cpp:244-249`）**：
   - 判定条件 `!prevVis && nowVis`（`prevPlace` 不在 `{3,4}` 而 `newS` 在 `{3,4}`）：设 `homeLeft = false; cpActive = 0;`，调一次 `requestFullScreenView()` + `beginFull(1, 350)`。
   - 注意：**这里的 `cpActive` 明确设为 `0`**——所以重按图标只是把群友 App 窗口（Logo 页）拉回前台，**不会**不经点 Logo 就自动弹出 CarPlay 视频画面；要进全屏 CarPlay 仍需点页面中央的 VoCao Logo。这正是“CarPlay 画面只在点 Logo 后全屏拉出”的实车拍板行为。
4. **物理 Home / 离开全屏（`applyLayout()`，`shell.cpp:240-243`）**：
   - 若 `(prevPlace == 4 && newS != 4)`（从全屏掉到非全屏）或 `newS == 1 || newS == 2`（进入后台/关闭）：立即 `fullTries = 0; homeLeft = true; cpActive = 0;`，`show()` 关闭 CarPlay 画面（`wantPic = 0`）。
5. **`onDid()` 二次通知加固（`shell.cpp:142-157`）**：
   - HMI 按一次物理 Home 可能发两次 `notifyDidSetWidgetState`，第二次到来时 `layoutState` 已是 `3`，`l` 与 `last` 相同不会触发 `applyLayout` 的位置变化分支；旧代码在这里看到 `3->3` 又重设 15 次全屏请求，导致“按 Home 又跳回全屏”。
   - 群友版 `onDid()` 不重置 `homeLeft`，并且只要 `fullTries > 0` 且稳定后的 `layoutState != 4`，立即 `fullTries = 0; homeLeft = true; cpActive = 0;` 取消一切未发出的补发。
6. **定时器兜底（`onBeat()`，`shell.cpp:307-315`）**：
   - 若 `last.layoutState == 4` 已全屏：`fullTries = 0`；
   - 若 `fullTries > 0` 但处于非全屏且（非状态 3 或 `homeLeft == true`）：直接清零重试（后台或按过 Home 绝不重试）；
   - 只有剩余重试次数 >0、未锁 Home、且时间到达 `fullNextAt` 才再发一次 `requestFullScreenView()` 并 `--fullTries`。

## 5. 与方向盘按键改动的边界（反复强调的红线）

- `shell.cpp` 的 `homeLeft` / `fullTries` / `applyLayout()` 是为物理 Home 专门打磨稳定的逻辑。
- 历史上多次出现“修方向盘按键时顺手改了 Home 或推流状态机，结果按键没修好、Home 又乱跳”的事故。因此本仓库 `AGENTS.md` 与贡献指南明确规定：**修方向盘媒体播放/暂停键只允许改按键处理相关文件/代码块，不得改动 `shell.cpp` 的 Home 锁存逻辑与 `map.c`/`display.c` 已实车通过的视觉参数。**
