# UX / V39 证据逻辑汇总与 GitHub 最新源码交叉比对报告

## GitHub 最新 commit（在线核验 2026-12-29）
- klusekP / SensusCarPlay-Source: `873b434d97f7d1029bb061bcd6e9daf0b2cb0034`（2026-12-29T13:36:34Z，1.0.14-beta；交叉比对全部基于此最新 commit）
- LIVI: `f-io/LIVI` `40bacfa3ed8f330997cfdb5b993c34f5f6c4930a`（2026-12-28T22:20:20Z）
- DiPlay: `shihabal3amri/DiPlay` `1586afea15f2bf2ee49c5e53e5bcf3747ce707a7`（0.2.23）

## 命题一：是不是原生 CarPlay 在抢？——不是。是我们自己的 Rx 借原厂 MAC 撞车 + 2.5s 打断手机建连
- 实车证据：
  - `wall.h` 出站拦截一直生效（`[wall] stop, protocol 6, far port ...`），原厂 `model=Volvo V90` receiver 只广播未抢走会话。
  - `odbiornik-2.txt`：617ms 自有 MAC `ask` 已回 `200`；6619ms 借原厂 MAC 后 31 秒只有 `map: settings of 0 bytes, not H.264`（0 主屏帧、0 仪表帧），44780ms 退回自有 MAC 恢复。
  - 借/还 MAC 伴随反复 `drop(0); announce()` 和 Bonjour `-65568`（NameConflict）、大量 `-65563` 断链。
- 最新上游源码对照：
  - klusekP `873b434d` `src/finder.h:189-196`：借原厂 MAC 是改内存 `pairing::me.mac` 且永不改回，并中途 `drop(0)/announce()`。
  - klusekP `src/finder.h:201-207`：收到手机 `200` 后 `pause=yes ? 8000 : 1500`（给 8 秒静默建连）；UW 改成 `2500`ms，每 2.5s 打断手机 TCP 握手。
  - 上游原版 `tries<40` 跑满 40 次后会永久停呼；UX 保留重解析 `tries=0` 防永久哑火。
- UX 改动（`src/finder.h`）：永不借原厂 MAC、永不修改 `pairing::me.mac`、绝无中途重复 `drop(0)/announce()`（仅保留 `begin()` 中 `!ref[0]` 时 5s 间隔补注册，与上游原版一致）；`pause` 恢复上游 `yes ? 8000 : 1500`；保留 `wall.h` 阻断原厂出站与网络自愈重解析。

## 命题二：点 Logo 假活 / 主屏被掐死——是我们发 `changeModes resourceID=1` 抢屏幕把 iPhone 逼退的
- 实车毫秒级铁证（`rx1.txt` 两次复现）：`8011ms` `wantMain` 抢屏（`stream open 1`）→ `8028ms` iPhone 报 `of the screen: 2` → `8029ms` `main: closed by the phone`（仅 18ms！）→ `ends stream 110`（首屏只活 76 帧；第二场 14ms 即被手机关闭）。
- `TEARDOWN 110` 只 `screen[0].end()` 不清 `status->now`（音乐可能还在），UW `logoRxAction` 见 `statusNow` 就 KEEP，导致点 Logo 永远假活。
- 上游源码对照：klusekP `873b434d` `session.h:753` 与 LIVI `commands.rs:307` 只在主屏流打开（`screen[0].line!=None` / `main_stream_ready`）时发 `forceKeyFrame`，1s 节流、发完清零；`changeModes` 仅用于音频 `resourceID=2`，绝不发屏幕 `resourceID=1`。
- `suggestUI` 实测全为 83B 空 `urls:[]`（Python `plistlib` 精确验算），放歌 `SETUP 100` 前后出现；LIVI `commands.rs:47-53` 明确 `suggestUI (N urls, not shown)` 忽略。UX 不响应 `suggestUI` 画面切换，二进制不含 `suggestUI` 字符串。
- UX 改动：
  - 彻底删除 `wantScreenResource()`；`changeModes` 在 `session.h` 中只在音频 `change()`（`resourceID=2u`）出现 1 次。
  - `logoRxAction`：`!rxProcessAlive` → 干净重启；`statusNow` 时 `videoOnScreen` 或 `mainIdleMs<10s` → KEEP 拉关键帧（保画面保音乐）；只有 `!videoOnScreen && mainIdleMs>=10s` 的铁证僵尸才干净重启（3s 节流，先优雅等旧进程退出释放互斥锁、必要时强杀并等待消失再启动新 Rx）。
  - 自启 `autoStartAt` 1.5s 去掉 UW 的 `running!=1` 错误门槛（自检未完成时不再漏掉自启），到点走 `userCarPlayRequest(true)` 智能分流。
  - Home 锁存与点图标直进全屏（`layoutFullDecision`）：离开 `FULL(4)` 到任意非全屏（含 `isShown=false` 最小化）且非用户 4s 内主动点击 → 锁 `homeLeft`+`manualStop` 并取消挂起；Home 后 2.5s 内的磁贴弹跳绝不拉回；在桌面停留 >2.5s 后用户重新点应用图标（窗口隐藏变可见进入 `TILE`）→ 自动清锁并直进全屏。

## 命题三：仪表盘不跟随导航和巡航状态（核心问题）——三重根因闭环
1. **URL 语义（决定 iPhone 内部是否自动跟随）**：
   - LIVI `carplay.rs:548-565`：`ClusterContent::Auto` 是 `maps:/car/instrumentcluster`（根路径）；`Map` 是 `.../map`；`Maneuver` 是 `.../instructioncard`。
   - LIVI `events.rs:242` / `stack.rs:659`：`follow_cluster_url` 只在用户手动改设置时调用，从不按导航状态切 URL。
   - DiPlay `CarPlayClusterDisplay.kt:19-29`：`INSTRUMENTS`（根路径）与 `TURN_CARD` 的 `usesOfficialTurnCard=true`；`MAP`（`/map` 后缀）为 `false`（锁死纯地图、无官方转向卡）。
   - klusekP `session.h:25` 也是无后缀根路径（`maps:/car/instrumentcluster?...`）。
   - **UX 固定 URL（UQ 13:49 实车跟随正常且用户最满意的样式）**：`maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no&maneuverLayout=topAligned`。绝不切 `/map` 或 `/instructioncard`，绝不接 `suggestUI`，绝不用 `map_link`/`changeMapZoomLevel`。
2. **拉流时机（主屏未就绪拉 111 导致锁在初始占位视图）**：
   - 实车证据：UW 在 `RECORD` 后 15ms（主屏 0 帧、`screen:2` 屏幕仍归车机时）拉 111，随后抢屏逼退主屏；111 流本身 122s 收了 4437 帧（约 25fps 未断），但画面 138s 不变。
   - 上游对照：LIVI `setup.rs:198-201` / `commands.rs:329` 明确 `main_stream_ready` 后才激活 111；klusekP `session.h:747` 要求 `status->now && screen[0].wanted`。
   - UX：`mapWake.tick(events.line!=None && status->now && status->main>0, ...)` 严格主屏首帧门控。
3. **假确认与残留 `count`（误判已确认后 138s 再不 `showUI`）**：
   - 实车证据：`Stream::end()` 不清 `count`，新会话出现 `map frames 622` 旧计数残留；初始占位帧让 `MapWake` 误判 confirmed。
   - UX：`Stream::end()` 清 `count=0`；新 `src/mapwake.h` 纯状态机：首次发一次目标 URL `AskTarget`，绝不因旧 `count` 确认；未收到新帧按 5s 间隔最多重试 4 次后停止打扰；收到新帧确认后持续推流 0 打扰，只有连续 45s 无帧且距上次询问 ≥60s 才补拉一次；110 主屏流重建（`mainStreamSerial` 变化）后自动补一次 `showUI` 对齐。
   - 111 参数采用 UQ 13:49 实车最满意组合：`640×480`（`plane.h` 纯 1:1 零缩放，逐字节未改）+ `110×83mm` + `safeArea(168,8,304,414)`（居中转向卡+底部居中 ETA，不压左下原生速度表）+ `features=0, primaryInputDevice=0`。

## 命题四：主屏“扁平字小”——物理 mm 改大虚报 PPI 导致 iOS 缩字号
- UW 用 `748×856 @ 138×158mm`（比 klusekP 原版 `129×148mm` 物理宽虚增 7%，PPI 从 147 降到 137.7）。
- UX 采用 V35 17:01 实车验证满幅清晰字适中的 `work_UT_V35_from_V32` 全套：`896×1024 @ 175×200mm`（`Width`/`Height`/`widthPhysical`/`heightPhysical`、`decoder.h` `Motion Width`、`main.cpp` `SCREEN_W=896` 完全一致），`fitVideo()` 等比 contain 不拉伸不裁切。

## 音频、UI 与“最终版去取证/导出”硬要求（自动化断言）
- `voice.h` / `lent.h` / `mix.h` / `receiver.cpp` / `plane.h` / `export.h` 与 UW SHA256 逐字节一致：音频优化 100% 保留，仪表 1:1 映射不动。
- QML 保留：原版 Volvo Logo（`brand_logo.png`）、黑白启动页、右上 `V39`、呼吸与点击缩放动画、居中中文状态提示 `hintText`、底部 `signature.png` 署名、触摸映射。
- 按用户最新要求删除一切导出日志与深度挖数据：
  - 删除 `logBtn`（导出日志到U盘）、`progBtn`（全量深度取证）、`forensicStatusText` 及 `forensicText()`/`deepRunning()`/`dd*` 属性；
  - `main.cpp` `onProbe` 白名单仅放行 `what==1`（启动 CarPlay）和 `0x1000000<=what<0x2000000`（触摸），移除 `2/3/4/5/6/7/8` 所有隐藏探针与夜间模式探针；
  - 删除源码 `src/deepdump.h`、`src/dump_safe.h`、`src/libraries.h`（进程内存镜像拷 U 盘）、`src/wipe.h`，清除全部 `deepdump::`/`libraries::`/`stick::`/`wipe::` 调用及 `saveForensicNote`/`copyExtraToStick`；
  - `receiver.cpp` 原本写死 `status.exported=0` 不往 U 盘写导出文件，仅保留车机内部 `data` 目录的滚动调试日志，无任何 U 盘写入导出通道。
- 纯有线零蓝牙：`air.on=0`、无蓝牙探测分支、包内仅 `CarPlayUX.exe` 与 `CarPlayUXRx.exe` 两个 EXE、无 `*Bt*`、PE 无 `btapi4.dll`。

---

## 最终封包与离线验证回执（2026-12-29，UX / V39）

- 版本：`sw_version=UX`，`part=31667039`，`ApplicationVersion=39`，`app.conf Version=39`，QML `version="V39"`，`ViewProcessName=CarPlayUX.exe`，Rx=`CarPlayUXRx.exe`，`BuildVersion=v1.0.4-UX-V39-FIX`，磁贴名 `carplay ultra`，`PackageID=0x000000B9`，`PartNumber=49000185AA`。
- 相对 UW/V38 源码差异：仅新增 `src/mapwake.h`；删除 `src/deepdump.h`、`src/dump_safe.h`、`src/libraries.h`、`src/wipe.h`；修改 `app.conf`、`preview.py`、`qml/main.qml`、`src/cpflow.h`、`src/decoder.h`、`src/finder.h`、`src/main.cpp`、`src/session.h`（8 个）。`voice.h`、`lent.h`、`mix.h`、`receiver.cpp`、`plane.h`、`export.h`、`dim.h`、`programs.h`、`wall.h`、`bluetooth.cpp`、`crypto.c` 均与基准逐字节一致。
- 交叉编译与二进制门禁：ARM Thumb-2 `CarPlayUX.exe` = 81,920 B（SHA256 `f97fda1df0707bce5f2cbc247bee7161ce01bf67b36acb7bb27f9e9eda4c2079`），`CarPlayUXRx.exe` = 352,256 B（SHA256 `0b5fa86ee9f9f292c68dcb57c305c4c38ae94d28311aa86ae2f2b41cfe4d9660`），PE Machine 均 `0x01c2`；View 仅导入 `COREDLL.dll, Qt5Core.dll, Qt5Gui.dll, Qt5Quick.dll`，Rx 仅导入 `COREDLL.dll`；无任何 `*Bt*` 文件或蓝牙 DLL，无 `wantScreenResource`/`suggestUI`/借 MAC part2/3 日志字符串，含固定 Auto URL `maneuverLayout=topAligned`，二进制与 QML 均不含深抓/导出文案。
- 单元与内存安全：C++ 纯逻辑单测 6,415 项全部通过；ASan + UBSan（`-fsanitize=address,undefined -fno-sanitize-recover=all`）下同样 6,415 项全过、零内存越界与未定义行为。
- 封包三重解包验证：`raw` VBF、桌面裸 VBF、桌面 ZIP 内解压出的 VBF 逐一解包验证全过——`vbf.py check`/`info` 校验和偏移全对、总 21 文件 / app 18 文件逐字节等于 staging、14 个非代码文件与干净 V35 基线一致、原版 Volvo `brand_logo.png`（SHA256 前缀 `4f40985233e62b9c`）与 `brand.ini=b'SL'` 不变、Manifest UTF-16LE 带 BOM 无 CR 且 38 处 `"carplay ultra"`；每个解包目录均通过 `preview.py --test`（Logo 像素中心 373.5,475.5）与新增 `test_ux_qml_matrix.py`（80 组运行状态组合无深抓文案/控件残留、原按钮区域纯惰性无响应、点 Logo 精确发 `probe(1)` + `wantsFullScreen()`）。历史 UN、UQ/V32、UV/V37、UW/V38 四个包 SHA256 复核全部未变。
- 产物：VBF `31667039UX.vbf`（`376303` B，SHA256 `a5992cf70c57e91049cb913754e90dfef96cf1b7845ea09bdc3525795b35bea5`）；ZIP `CarPlay_ULTRA_UX_V39.zip`（`359914` B，SHA256 `45f331f018d66849819e620c68a11fc84ad3d29129f1949f34e3796c1a1b588e`，包内仅根目录 `31667039UX.vbf` 一个文件）。云端备份：`https://aka.doubaocdn.com/s/bg60OrSP0k`（已从云端重新下载回核，ZIP 与内部 VBF SHA256 均逐字节一致）。离线验证全部通过，实车待验证。
