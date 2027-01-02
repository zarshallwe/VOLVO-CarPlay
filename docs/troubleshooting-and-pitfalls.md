# 坑与陷阱大全：症状 → 真实原因 → 验证过的处理办法

本文件汇总本项目从 UQ/V32 一路做到 V89（当前 `main` 基线；群友版默认打包 `XL/V90`）过程中踩过的真实坑。每条都标明了证据来源（实车现象 / 源码行号 / 反汇编验证）。

---

## 1. 协议与 DiPO 二进制注入类陷阱

### 1.1 UH 码 12（`NO_BASE`）/ 拒绝写入 DipoClient.dll
- **原因**：车机里的 `DipoClient.dll` 版本指纹与代码中 `into.c` 的 `SUM_32`（IHU 3.2 为 `0xFFAB90C8`）或 `carplay.c` 中 `DiPO.exe` 代码段 FNV-1a 不匹配。
- **本项目做过的保护（不要绕开）**：绕过 `NO_BASE` 强写不是靠硬编码基址，而是按导出/特征函数指纹反推 `DipoClient.dll` 基址，**写入前必须校验代码段 FNV**。FNV 不对就停止写入——宁可地图不亮，也绝不往陌生版本 DLL 的错误地址乱写导致车机重启。
- **陷阱**：只匹配了 `CODE_32` 代码段 FNV，却忘了 **`0xA1630` 是 `CFBoolean` True 指针单元的数据地址，不在代码段里**，换 DLL 版本后它可能已经移位。换 DLL 必须手动复核 `0xA1630` 与 `LIBRARY` 里每一个函数偏移（如 `0x74540`、`0x74E2C`、`0x7956C` 等）。

### 1.2 跳转地址把 Thumb bit 清掉 → 车机 HardFault / 重启
- **症状**：Hook 装上了，首次触发钩子就死机或黑屏。
- **原因**：ARM/Thumb 混合模式下，奇数地址表示 Thumb 态指令。在 `into.c` 中 `HOOK[i]` 是 Thumb C 函数指针（bit0=1），thunk 的 `ldr pc, [pc]` 会加载带 bit0 的目标地址并切到 Thumb 态执行。
- **绝对禁止**：给 thunk 目标、`p->reader` 或回调函数指针加 `& ~1u`。`from`（内存分配基址）清 bit0 是对的，但函数指针本身不能清 bit0。

### 1.3 把 `inside.c` 的 hook 当成“拦截掉 SETUP” → 握手失败连不上 CarPlay
- **原因**：`inside_on_setup` 不是吞掉车机的 SETUP 响应，而是：
  1. 校验 `r[12] == LIB(0x1622C)`、`kept[8] == LIB(0x8080)`（`kept = r + 13 + 0x8C/4`）确认是目标 SETUP；
  2. `open_stream` 在本进程打开 TCP 监听端口和读线程；
  3. 用 `ADD_STREAM` 往**原 SETUP 回应 `answer` 的 `streams` 数组里追加**一项 `{type: 111, port: p->port}`；
  4. 返回 `LIB(p->at.setup)`（`0x74E2C`）让 DiPO 的原始 SETUP 函数继续正常执行并发送回应。
- **注意 `HOOK` 裸函数的跳转约定**（`inside.c` 汇编）：
  - 入栈保护 `{r0-r11, lr}`、8 字节对齐栈后，`r1 = 原栈 r0 槽指针`、`r0 = r12 (inside* p)` 调 `does(p, r, ...)`；
  - 若 `does` 返回**非 0 的 `go_on`**：`pop {r0-r11, lr}` 后 `bx r12` 跳到 `go_on`（比如 `info` 的原实现 `0x74540`，或 SETUP 原实现 `0x74E2C`），把控制权交回原函数；
  - 若 `does` 返回 **0**：`pop {r0-r11, pc}` 直接把原来的 `lr` 弹进 `pc` 返回到**外层调用者**（跳过原函数）。因此 `inside_on_session` 在 C 代码里**自己先调用了**原函数 `LIB(p->at.made)=0x7956C`，把 `session+0x48` 从 `0x74E2C` 换成 `thunk[HOOK_SETUP]` 后才返回 `0` 截断原函数——照抄这个模式时千万别漏掉“返回 0 前自己已经调过原函数”这个前提。

### 1.4 111 仪表流加密：Settings 明文与 Picture 加密别搞反
- 流连接建立后首条 `OP_SETTINGS (1)` 是**明文**；`OP_PICTURE (0)` 才是**加密帧**。
- 已配对安全通道（`sealed = 2`）：用 `KEY_NEW (0xC248)` 派生 **32 字节 key + 8 字节 nonce**，算法为 **ChaCha20-Poly1305**（128 字节帧头作为 AAD，末尾 16 字节为 tag）。每成功处理一帧后 nonce 按**小端序自增**（不是大端序！nonce 递增错 1 次后面全解密失败）。
- 未配对（`sealed = 1`）走 `KEY_OLD (0x18580)` + `AES_*` 分支。
- 环形缓冲区条目格式为 **8 字节头 `{n, kind}` + 数据按 4 字节向上对齐**（`whole = (n+3) & ~3u`），写完数据再更新 `put` 指针；顺序反了消费者线程会读到半包数据。

### 1.5 `showUI` / `updateViewArea` / `setNightMode` 重发必须“最多 3 次后停手”
- 在 `inside.c:388-396` 的 `inside_reader` 中，这三个动作位于**同一个 if 块**：
  `if (!ui_sent_cnt || (ui_sent_cnt < 3 && now_ms - last_ui_ms >= 1200))`。
- 含义：首帧到来立即发 1 次，之后每隔至少 1.2s 最多补发 2 次（合计最多 3 次），此后彻底停手。
- **为什么**：无限循环发 `showUI` 或 `setNightMode(true)` 会：
  - 和手机/车机自己的夜间模式切换、主屏 UI 路由打架（出现反复跳屏或卡片闪烁）；
  - 早期版本“物理 Home 退出又自动跳回全屏”部分就与 UI 持续强推有关。黑夜模式只在启动初期随 111 卡片设定固定黑，底图仍保持高德自动日夜切换（**卡片黑 ≠ 整屏强制夜间**）。

---

## 2. 仪表地图画面与转向卡类陷阱

### 2.1 手机不支持高德 CarPlay 仪表 → 仪表只有“蓝水滴位置图”
- **实车对照铁证**（2026-12-31 同一 VP/V57 包）：
  - 车载常驻 **iPhone 11**：高德在仪表只显示蓝水滴“位置”图，用户感知为“不导航”；
  - 换 **iPhone 17 Air**：同一包仪表立刻进入高德 3D 导航态（红色路线、终点“终”标、顶部转向卡、高德水印）。
- **根因**：高德官方 CarPlay 仪表门槛是 **iPhone 12 及以上 + iOS 17.4 及以上**（且高德 App 最新）。手机端高德 App「更多」里没有“CarPlay 仪表盘投屏”开关时，大概率是手机未识别到满足条件的仪表副屏能力或机型被门槛挡住。
- **教训**：排查“高德仪表只显示位置图”时，**先用 iPhone 12+（iOS 17.4+）对照测试**，确认手机支持条件后再怀疑车机代码。iPhone 11 常驻车内跑自动化脚本方案，若要实现高德 3D 仪表导航必须换 iPhone 12/13 及以上机型。

### 2.2 苹果地图与高德地图的 URL、画面和卡片严格分离
- 用户多次纠正混淆苹果地图与高德地图的问题。
- 本分支 `maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no`（79 字节含 NUL，小于 `inside.h` 里 `url[96]` 上限）是 CarPlay 仪表 URL 机制，高德在识别该副屏能力后渲染高德自己的 3D 地图与原生卡片。
- **iAP2 转向元数据（RGI）≠ 111 仪表视频地图**：iAP2 转向元数据里没有红绿灯字段；仪表上若要显示红绿灯，必须由高德 App 把灯**画进 111 视频流**里，车机端不能靠 `showETA` 凭空变出红绿灯。
- 巡航态读秒灯限制：非导航巡航时，即使中控有红绿灯读秒，截至本项目检索结束也**未找到 iPhone CarPlay 在沃尔沃仪表非导航巡航态稳定显示红绿灯读秒的明确开源正面案例**（宝马导航态有灯不能外推到巡航，Android 端 `amap-companion` 的巡航红绿灯广播方案无法移植到 iPhone CarPlay）。

### 2.3 `VR/V59` `/map` 纯场景 URL 路线已实车否决
- 曾尝试 `/map` 场景 URL 希望只拿干净地图不显示原生卡。实车结果：**巡航时无图或异常退回**。
- 最终实车验证通过的方案是保留标准 `car/instrumentcluster?showETA=yes...` URL，让原生转向卡自然显示在 111 画面里，再通过 V62 缩放把原生卡片贴合到仪表上方黑框下沿并配深色样式。

### 2.4 V62 缩放参数与黑卡几何（乱调前先读）
- 111 画布：**`960 × 720`**，帧率声明 `fps = 30`。物理尺寸声明：WH/V75 为 `165 × 124 mm`（像素物理间距约 `0.172 mm/px`，与原生 `640×480 @ 110×83 mm` 一致，实车通过）；**V84/V89 起改为 `210 × 158 mm`**（离线微调项，台账记载 WQ/V84 已实车安装）。
- `safeArea`：WH/V75 为 `SAFE_X = 252, SAFE_Y = 54, SAFE_W = 456, SAFE_H = 560`（640×480 层 `x=168..472` 宽 304、`y=36..409` 高 373）；**V84/V89 起为 `SAFE_X = 258, SAFE_Y = 54, SAFE_W = 444, SAFE_H = 570`**（640×480 层 `x=172..468` 宽 296、`y=36..416` 高 380），仍避开约 `y=34` 的上黑框，底边按源码注释压入 `y=414` 下框约 2px。
- V84/V89 起 `/info` 仪表屏字典新增 `initialURL = p->url`（与 `showUI` 同一 URL），避免进流前初始场景退回裸 `altScreenURLs`。
- `display.c` 的 `row_of_960` 使用 3×3 块到 2×2 像素、权重和为 9 的面积均值把 960×720 缩回 640×480 显示画布；`top_of()` 返回 0 实现**满铺、上下不留黑边**。非 960×720 的普通 640×480 流走 1:1 直通，不缩放不误涂。
- 黑卡位置：不另画一套自创卡片，而是把缩放后的原生黑卡顶部对齐到上方黑框下沿、固定深色（`nightMode=true` 随初期最多 3 次发送），白字清晰。
- **缩放前出预览确认的习惯**：调卡片比例/位置之前，先基于实车照片出比例模拟预览图给用户确认再写代码编译，能省掉十几轮“太宽/太窄/上下不同宽”的无效刷机。

### 2.5 自绘黑卡路线（WD/V71、WE/V72、WG/V74 等）为什么最终放弃
- 自绘方案试图用程序画框去“盖住”原生卡，实车遇到：
  - 高德原生深蓝/浅蓝/毛玻璃卡底色识别不全（深蓝卡与灰蓝卡色差、白天夜间主题切换）；
  - 卡片隐藏依赖生产路径（如 `make_ready()` vs 实际车机走 `aside_show()`）——WE/V72 离线像素验证全过，但**实车根本没进生产绘制路径**（黑卡和缩放代码只挂在 `make_ready()` 上，而车机实际走 `aside_show()`），最终实车只验证了点 Logo 进全屏 CarPlay 正常，其余全没生效；
  - 自绘 A/B 预览与真车 NV12 输出在光影、圆角、边缘羽化上有差距。
- **最终拍板**：WH/V75 放弃自绘涂卡，改用**原生卡 + V62 缩放 + 固定深色**，反而实现了用户评价的“其他全部完美”。**集成改动后一定要验证生产调用链真的执行了**（源码哈希一致 ≠ 运行时走到了那条分支）。

---

## 3. App 窗口、物理 Home 与手机交互类陷阱

### 3.1 物理 Home 退出后 1 秒又弹回全屏 CarPlay
- 根因（按 HMI 事件序列）：
  1. 按一次物理 Home，HMI 可能连续发两次 `notifyDidSetWidgetState`（例如第一次 `4 → 3`，紧接着又补发一次 `3 → 3`）；
  2. 若代码写成“每次收到 place=3 就重新武装重试，或发固定 N 次全屏请求不管期间用户有没有再按 Home”，在两次通知的间隙或 1 秒心跳时又把 `requestFullScreenView()` 发出去了。
- WH/V75 起沿用、V89 未改的解法（`app/shell.cpp`）：
  - `applyLayout()` 一旦检测到从全屏掉出（`prevPlace == 4 && newS != 4`）或进入后台（`newS` 为 1/2），立即 `homeLeft = true; cpActive = 0; fullTries = 0`；
  - `onDid()` 不重置 `homeLeft`，且当 `fullTries > 0` 但当前 `layoutState != 4` 时直接取消剩余重试并锁 `homeLeft = true`；
  - `onBeat()` 发现 `homeLeft == true` 绝不发全屏请求。
- **红线**：以后无论改什么（按键、冷启动、推流），都**不许顺手改 `shell.cpp` 的 Home 锁存状态机**。

### 3.2 从后台重按 App 图标为什么不直接弹 CarPlay 画面？
- 这是设计如此（用户拍板）：`applyLayout()` 里 `!prevVis && nowVis` 分支明确设 `cpActive = 0` 并把群友 App 窗口（Logo 页）拉回前台；只有**点页面中央的 VoCao Logo**（`onFull()`）才把 `cpActive` 设为 `1` 拉出 CarPlay 全屏画面。

### 3.3 `userEvent` 4004 与“iPhone 反向抢触摸/焦点”
- 在车机 HMI 与用户窗口之间，`userEvent` 类型 `4004`（焦点/激活相关事件）如果处理不当，会出现：
  - 页面看似在前台但触摸没反应，或触摸被 iPhone CarPlay 窗口抢走；
  - 半屏（place 3）与全屏（place 4）切换瞬间手指按下状态没清掉（stuck finger），之后整个触摸失效。
- `shell.cpp` / `into.c` 在布局切换和 `onWill()` 路径中要及时释放触摸状态（避免残留手指 id），并以 `carplay_place(PLACE_FULL/PLACE_NONE, ...)` 明确告知 DiPO 当前 CarPlay 画面的实际占位。

### 3.4 `maps` 画面与方向盘快捷键 / 车机媒体卡争抢
- 原生媒体卡片或方向盘控制有时会切到 Sensus 原生播放器而不是 CarPlay 播放器（用户实测过“方向盘键控制到了车机 FM 而不是 CarPlay 歌曲”）。
- 这与 DiPO 的 `button` 通知类型（UI button vs Consumer HID report）密切相关：某些通知只切了车机 UI 层媒体源，没触发 iPhone 的媒体控制命令。不要为了修播放/暂停去粗暴强制把车机媒体源全部硬改成 CarPlay（会破坏倒车提示音、收音机正常使用）。
- V89 的最终按键方案（FDB 原样透传 + Qt 媒体键由 DiPO 常驻 worker 发原生 `button=4` 成对）与踩坑史见 `steering-media-keys.md` 第 6 节。

---

## 4. 打包、构建与 GitHub 开源类陷阱

### 4.1 Sensus 版本跳过与包内 `PartNumber` 不一致
- 已在 `build-install-rollback.md` 详述：外层 `sw_version` 后缀、`app.conf` 的 `PartNumber` 与 `ViewProcess`、QML 角标四处必须同步。
- 本仓库曾因 `app.conf` 手工改过一个 `31667039AA`，后缀却是 `WH`——正则在 `A-Z{2}` 匹配下不报错。现已把 `build_group.py` 与 `verify_repo.py` 的校验改为 **`PartNumber == "31667039" + 当前后缀`** 精确相等，杜绝此类静默不一致。

### 4.2 注释行号也会改变二进制哈希（`__LINE__`）
- 实测同一 WH/V75 代码，只改动了 `core/inside.c` 与 `app/shell.cpp` 顶部的**纯注释**，重新编译出来的 VBF 字节数变了 4 字节、SHA256 改变；XL/V90 发布前几次重编（`app/shell.cpp` 仅注释行数变化、逻辑未变）得到的 VBF 为 710,513–710,515 字节、SHA256 各不相同，最终以发布前最后一次干净构建（710,514 字节 / `ac1def23…`）为准。
- 原因：C 日志宏中使用的 `__LINE__`（以及文件内行偏移）会作为立即数编译进指令；在文件前面增删几行注释，后面日志语句的行号常量就会变，从而影响编译后机器码与打包字节。
- **教训**：
  1. 不要说“只改了注释所以哈希一定不变”——**以最终实际构建并解包逐字节校验通过的 VBF 和它的 SHA256 为准**；
  2. 发布 Release 前必须在最终提交树上重新跑一次 `python tools/build_group.py`，把输出的 SHA256 写进 Release 说明和 `SHA256SUMS.txt`。
- 二进制中已实测**不包含**本机用户名或 `C:\Users\...` 绝对路径字符串（编译时 `__FILE__` 为相对路径），可放心公开分发。

### 4.3 上游测试（`test_unit.py` / `test_speed.py` / `test_graph30.py`）在本分支不是全绿，且不能靠改阈值装绿
- 如实结果（完整数据与复现命令见 `testing-and-verification.md`）：
  - `test_page.py`：在本机 Windows 上需加环境变量 `QT_QPA_FONTDIR=C:\Windows\Fonts` 消除 PySide6 缺字体目录警告后 **全部通过**（Linux CI 自带字体目录不受影响）；
  - `test_speed.py`：因本分支主屏 45fps 与 `into.c` 旧版轮询/日志实现，与上游为最新 main 标定的 `speed.json` 基线不符而超预算——**未运行 `--accept` 修改基线**，CI 中设为 advisory（`continue-on-error: true`）并在日志公开差异；
  - `test_graph30.py`：Windows 本机无 `qemu-arm`/Docker 无法跑 ARM 段，且 x86 段中 IHU 3.0 `graph30` 子套件有 9 项检查失败（本分支 IHU 3.0 `map=0` 本就不支持 3.0 仪表地图）——CI 设为 advisory；
  - `test_unit.py`（在 `example/` 上跑上游全部 242 个非 shard 故事）：179 个故事完全通过，63 个故事包含共 **78 项断言失败（2006 项通过）**；主因是测试按上游 `60fps`（`RATE=60`、帧数 `>1100`）和最新上游窗口契约编写，而本分支刻意声明 `45fps`（实测模拟输出 `902` 帧、零丢帧）。CI 中 `unit` job 同样设为 advisory 并保留完整失败日志，**绝不篡改测试阈值伪造绿灯**。
- 如果你跑 `test_unit.py` 指向**群友 `app/build/pkg`**（通过环境变量 `APP_PKG`），那更是预期大面积不匹配——因为上游 `test_unit.py` 明确要求 App 采用 `example/` 的窗口和属性/命令约定（开机自动请求 CarPlay 全屏），而群友 App 刻意要求“点 Logo 才拉全屏”（`cpActive` 门控），页面属性和命令也不同。这不代表群友 App 坏了，而是测试契约不同。

### 4.4 公开仓库时的脱敏与机密红线（已用工具执行）
- **严禁上传**的原厂/车机闭源二进制：`DiPO.exe`、`DipoClient.dll`、原厂固件完整镜像、车机 DLL 备份副本。本仓库公开源码中 100% 自包含构建，不依赖原厂二进制；`research/` 归档了逆向分析的 Python 脚本与笔记，但**剔除了所有 `.exe`/`.dll` 二进制文件**。
- 本机用户路径统一替换为 `<LOCAL_USER>`（归档过程中替换 849 处），仓库发布前用 `tools/verify_repo.py` 扫描确认 0 残留。
- 历史笔记中保留的 `aka.doubaocdn.com` 早期分享链接仅作历史证据备查（可能失效），正式安装包一律以 GitHub Releases 页面文件为准。
