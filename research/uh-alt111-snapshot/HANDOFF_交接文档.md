# Lysview 仪表独立 `type=111` 方案 — 核心代码与发现交接文档（UH / 2026-12-28）

## 0. 本次构建产物（可直接核验）

- 构建命令（工作目录 `<LOCAL_USER>\AppData\Local\Temp\lys_work_023`）：
  `$env:LYSVIEW_LOGO = "volvo"` 后执行 `python -B build.py usb UH`（Python venv：`<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe`）。
- 构建退出码：**0**（构建日志 `03_测试与证伪证据/build_uh_rebuild.log`，无编译 warning）。
- 构建时间线（如实说明）：用户批准的前台重编开始于 `23:37:39.892`、于 `23:37:44.093` 完成（rc=0）；此前曾被新消息打断的一次同命令后台子进程在同一源码上晚约 9.8 秒跑完第二轮 `package()+usb()`，于 `2026-12-28 23:37:53.905` 最后写入 `build\usb` 产物。两次运行均在全部源码修复（最后 C 修改 `23:06:17`）之后，源码完全相同；最终 VBF 内 `LysviewUG.exe` 哈希与 `build/pkg` 一致。已确认无残留后台编译进程，以下三份副本均为该 `23:37:53.905` 最终文件且字节完全一致。另实测最终 VBF 解包出的 `LysviewUG.exe`（大小 147456，SHA256 `e23593311e233a86a2e02e088fd4d231519eff730ff1ce2263df4f4451c86ad6`）与 `build\pkg\LysviewUG.exe` 完全一致，且 `build\pkg` EXE 落盘 `23:37:53.414` 与该 VBF 落盘 `23:37:53.905` 仅差 0.49 秒，证明二者出自同一轮完整 `package()+usb()`，非跨轮拼接。
- 原始产物路径：`<LOCAL_USER>\AppData\Local\Temp\lys_work_023\build\usb\Lysview_v0.6.2-uh.vbf`
- 文件大小：**203092 bytes**
- 文件生成时间（mtime）：**2026-12-28 23:37:53.905**
- SHA256：**`dc1b477e6db357231992304c9e92a0bf370b4323c907f25d129cc3a367e67d85`**
- VBF 头（`vbf.py info` 实测）：`sw_part_number = 31667039`、`sw_version = "UH"`（`part 31667039UH`），checksums / offsets / sizes 自检全部一致，payload 共 **21 个文件**（`app` 目录 18 个 + `placeholder.txt` 1 个 + 商店 APPICON/OTAICON 图标 2 个，详见 `03_测试与证伪证据/package_verification_uh.json`）。
- `ManifestFile.ini` 关键值：`Version = 24`、`VersionName = 0.6.2-uh`、`PackageID = 0x000000B9`、`ViewProcess = LysviewUG.exe`、`ServiceProcess1 = LysviewBootUG.exe`（`app.conf` 内 `PartNumber = 49000185AA` 与 VBF 外部 `--part 31667039` 是两套不同字段，不要混淆）。
- `data/boot.off` 解包实测字节：`b"UG validation: manual start only\n"`（**自启关闭，手动启动**）。
- 品牌：默认 `volvo` 铁标版；解包后 `qml/main.qml` 中 `brandNotice`/`fullNoticeText`/`disclaimerTextContent` 三个空 marker 各保留 1 处，未混入 Jason 群友版免费声明。
- 禁用串检查：源码 C/C++/H 与包内 QML 中 `ttt_step`、`threeFingerArea`、`carplay_qml_three`、`command(14`、`LysviewDiag`、`exportDiag`、`ud-diag`、`ue-diag`、`command(15`、`boot.log`、`view-%04d.log` **全部 0 命中**，包内无含 `diag` 的新文件名。
- 包内 `LysviewUG.exe` 为 32 位 ARM PE（`machine=0x1c2` `IMAGE_FILE_MACHINE_ARMNT` Thumb-2，PE32 `Magic=0x10b`），实测包含 111 UUID `b7e6c5a0-2222-4000-8000-000000000002`、`maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user`、`showUI`/`stopUI`/`forceKeyFrame` 字符串，证明新 111 代码已链入交付二进制。

## 1. 离线测试状态（覆盖当前源码，S10/S11 未跑）

- 源码最后修改时间（`alt111.c` `23:02:06`、`alt111.h` `23:01:52`、`alt111_host.c` `23:06:17`、`dimplane.c` `22:47:29`）均**早于** PC 测试 DLL 重编与 E2E S1–S9 干净跑完成时间。
- E2E 报告：`<LOCAL_USER>\AppData\Local\Temp\lys_111_work\e2e_s1_s9_clean.json`（本备份在 `03_测试与证伪证据/e2e_s1_s9_clean.json`），mtime `2026-12-28 23:10:53`，`wall_clock_total_s = 24.05`，`all_passed = true`，S1–S9 共 9 个场景 `passed=true`。
  - 覆盖要点：干净注入 `/info`+SETUP 出流推送（S1）、跨 6 页面含负一屏/分屏/全屏 60s 持续保持 `dim111_mode_out=1`（S2a）、倒车/来电立即 YIELD（`dim111_mode_out=2`）与恢复 PUSH（S2b）、AES128-CTR 模式与三类会话关闭钩全触发（S3）、TCP 半断/重连与分片风暴（S4）、心跳丢失/解码背压/watchdog（S5）、关闭开关原生透传与重新收养（S6）、`DiPO.exe` PID 重启干净重注入（S7）、事务回滚与外来字保护（S8）、自定义 URL 与关闭对照（S9）。
- 其他已通过：`test_core_suite.py` 9/9（AES-CTR 对拍真 DLL、严格 AVCC 两遍原子转换 1/2/4 与畸形拒绝、1 字节碎片 15,892 分片 0 认证错、10 万步策略机不变量 0 违反）；`test_stub_unicorn.py`（`0x10000000`/`0x18000000` 两基址 × 13 组钩桩 PASS）；`test_paint111_pixels.py`（走廊 alpha、BT.601、123 万像素映射核对 PASS）。
- **S10（30 分钟压测）与 S11 按用户指令不跑，本版 0 压测时长数据。** S11 先前中止属测试脚本 `allowed_auth_err` 记账漏算问题，不是已证实产品崩溃，重开前须先修脚本记账。

## 2. 本次包含的 5+1 处源码修复（PC 已测，现已首次编入本 UH ARM 包）

1. `dimplane.c` `paint_111` 行指针越界写修复。
2. `dimplane.c` 色度表双重偏移 + 负下标越界读修复。
3. `dimplane.c` `plane_draw_111` 尺寸/偶数守卫收紧。
4. `alt111.c` `a111_to_annexb` 严格 AVCC 两遍原子转换（消除 NAL 长度 256–511 字节时前 3 字节恰为 `00 00 01` 被误判为 AnnexB 直通的 bug）。
5. `alt111_host.c` 密钥同步门禁：`stream_gen_active==0` 时不 accept、不读 TCP（字节留内核缓冲）；session/stream gen 变化或 `session==0` 时关闭旧 client socket。
6. `alt111_host.c` `stream_gen` 激活条件补 `rem.session!=0`；新 TCP accept 后立即 `q_push KEYFRAME`（防黑屏等慢周期 IDR）。

**重要警告**：在这台 PC 上，`build/usb` 于 `23:37:44` 之前的同名 UH 文件是**不含上述修复的旧二进制**，绝对不可装车。本备份根目录和交付目录中的 `Lysview_v0.6.2-uh.vbf`（SHA256 `dc1b477e6db357231992304c9e92a0bf370b4323c907f25d129cc3a367e67d85`）才是重编验证版。

## 3. 证伪实验封存结论（用户已核过接受，不再做实验）

- SensusCarPlay `GET /ctrl-int/1/connect HTTP/1.1`（`src/finder.h:119–123`、`src/session.h:247`）是**接收器作为客户端发往 iPhone `_carplay-ctrl._tcp` 端口的出站 HTTP 请求**，作用是让 iPhone 回拨接收器的 RTSP 服务端口，不是发往车机 7000 服务端的指令，也不携带 111 流参数/密钥。`DipoClient.dll` 自带 `0x1001BCE0`（`0x1001BEA8` 用 `/ctrl-int/1/%s`+`GET`+`HTTP/1.1` 构造）也证明这是原厂栈既有的“车机呼叫手机回连”机制。
- 对本车真机 `DipoClient.dll` 7000 主分发函数 `0x10008400` 在 Unicorn 跑真机器码（脚本 `falsify_7000_3states.py`，结果 `falsify_7000_3states.json`）：
  - S1 未配对 PIN 门禁开（`ctx+0x1d0=0, srv+0x9c=0, gate+0x9d=1`）：**403**，无 handler 命中（同态 `GET /info` = 200，命中 `0x7730`）。
  - S2 会话鉴权标志开（`0, 1, 1`）：**403**，走 `0x5D4C` 后 `0x8728` 硬编码 `0x193`（同态 `GET /info` 也 = 403）。
  - S3 已配对正常会话（`1, 0, 0` 与 `0, 0, 0`）：**404**（`0x8C6C` `mov r4,#0x194`），0 handler 命中（同态 `GET /info` = 200；`POST` 变体也 = 404）。
  - 日志说明：仿真里日志使能桩 `0x5A33C` 返回 0，使 `0x5A824` 调用被 `beq` 跳过，实测 `logs=[]`；静态格式串 S1 `0x1007F7FC` `'### Unverified RTSP request in PIN mode denied: %.*s %.*s\n'`，S2 `0x1007F844` `'### Unverified RTSP request denied: %.*s %.*s\n'`。
- 流 SETUP 类型分派 `0x10015F04..0x15FD0` 实测：`type=110` 进 `0x13150`；`type=111` 命中 `0x15FB4` 日志分支（格式串 `0x10081CC4` `'### Unsupported stream type: %d\n'`，`r4=111`）并跳过、无 handler（`handlers_hit=[]`）。**证明原厂代码不认 111，必须叠加桩接管，不能发 `/ctrl-int/1/connect` 改道。**
- PC 当时未接车机 USB-CarPlay 网络（仅 Realtek `192.168.50.26` Up），未向实车/手机发线上 TCP 包；实验已封存，不再追加。

## 4. 架构与关键位置速查（供下一位 AI 接手）

- 目标车/环境：用户 2019 Volvo V90CC T5 **纯油**（非 T8/HYBRID，无 HYBRID 窄框特征），Sensus IHU 3.2，Windows CE 7 ARM，12.3 英寸仪表（物理 1280×480，流画布 640×480）。`DipoClient.dll` ImageBase `0x10000000`（运行时以实际模块基址重定位，见 `test_stub_unicorn.py` 两套基址验证）。
- 路线：原厂 `DiPO.exe` / `DipoClient.dll` 完整保留管 110 主屏、音频 `100/101/102`、通话、麦克风、Siri、HID 按键/旋钮、倒车影像与 CarPlay 会话；我们在 `DipoClient.dll` 协议层叠加仪表 `type=111` 屏与流处理，外部进程收流/解密/`vid2` 解码后画 **DIM plane 2**（640×480 画布中央走廊 `[34, 414)` 宽 380 × 480 高，1:1 像素，走廊外 alpha=0 透出双表与行程栏，见 `dimplane.c:894–898`）。
- 6 个 `DipoClient.dll` 钩点 RVA（thunk 注意 select IAT RVA `0xA12DC` → thunk `0x1007DB04`）：
  - `0x2030`：`/info` 响应追加显示项处（`0x10001FB8` 内 `0x10002028` 调 `CFArrayAppendValue` 处），OFF 时保持 `[100,110]` 原样。
  - `0x15D88`：会话 SETUP 调 `0x10010A94` 处（补 `enabledFeatures` 的 `altScreen`/`viewAreas` 等，OFF 透传）。
  - `0x15F24`：流 SETUP `cmp r4, #0x6e`（110）后的 `bne`（接管 `type=111` 的端口回包、记录会话与流 gen、回传建流成功）。
  - `0xE8DC`、`0x10C58`、`0x14A78`：3 个会话关闭清理点（清 session gen / 关旧 socket / 复位流状态）。
- 关键标识与报文：
  - 本工程 `ALT_UUID = "b7e6c5a0-2222-4000-8000-000000000002"`（**与 SensusCarPlay 的 `MapId="4d6f1f5e-5a0c-4c57-9d5b-0c1b7e2a0002"` 不同，各自用自己的 UUID 发 `showUI` 即可，不要混用**）。
  - 111 `initialURL` / `showUI` URL：`maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user`。
  - 111 显示声明：`widthPixels=640, heightPixels=480`（`widthPhysical`/`heightPhysical`/`safeArea`/`features=0`/`primaryInputDevice=0` 纯显示无输入，符合用户“111 只显示不操控”的要求；具体字段见 `alt111.c` / `alt111.h`）。
  - 控制命令走原厂 `DipoClient.dll` `0x1000E470`（`AirPlayReceiverSessionSendCommand`）：内部 worker `0x1000E218` 发 `POST /command RTSP/1.0`、`Content-Type: application/x-apple-binary-plist`（`0x1000E2BC/0x2C0/0x2C4/0x318` 实证），发 `showUI`（uuid+url）与 `forceKeyFrame`，与 SensusCarPlay `session.h:346–356,431–438` 线格式一致。
- 状态与让位（倒车/来电让位按用户最新指令**保留不动**）：
  - `ui111_dimplane_mode()`（`ui111.c:584–` / `unit.h:102`）返回：`0=旧 plane-2 路径`、`1=画 111`、`2=让位交还原生 plane 2`（状态变量 `dim111_mode_out`）。
  - `ui111.c:207–210` `op_interrupt` = `carplay_interrupt_active() || plane_user_paused()`；面板 `"退回车机界面"` 按钮（`main.qml:180–185`）发 `plane.paused = true; plane.command(12, 0)` 与物理 Home 让位，触发 YIELD（`dim111_mode_out=2`），`dimplane.c:1030–1033` 执行 `plane_close(); plane_forget()` 交还 plane 2，不碰主屏 110。
  - 注意区分 `m111==2`（让位关 plane 2，原生显示）与 `m111==0`（`ui111_set_user_enabled(0)` → `alt111_host_set_enabled(0)`，`dimplane.c:1038–1044` 会落回**旧 110 裁切底图** `dim_plane_tick`/`plane_draw`）。当前 QML 的 `"111独立流·不改仪表设置"` 按钮 `enabled: false`（纯标签），`command(17)` 运行开关在界面上没有可用入口，**不要用“关闭 111 开关”当回滚手段，用“退回车机界面”/物理 Home/重启车机**。
  - QML 里残留的 `"只读提取 CarPlay 组件到 U 盘"`（`main.qml:205–212`，发 `command(16,1)`）是旧 UF 功能，与 111 无关，上车验证不要点。

## 5. 为什么不整套替换为 SensusCarPlay（源码行号证据）

- 仓库：`klusekP/SensusCarPlay-Source`（上游协议参考 `f-io/LIVI`），本机参考副本在 `<LOCAL_USER>\AppData\Local\Temp\sensus_cp_ref\klusekP-SensusCarPlay-Source-7438005\`。
- 它是**替换整个车机 CarPlay 接收器进程**：独立 `SensusCarPlayReceiver.exe` 常驻、自己管 Bonjour 宣告 `_airplay._tcp` 与浏览 `_carplay-ctrl._tcp`（`finder.h:43–50`）、自己配对加密、MFi 芯片 `/auth-setup`（`session.h:649–655`，芯片两次签名需间隔 300ms）、音流 100/101、通话、HID、WFP 防火墙封堵原厂 TCP 7000（`how-it-works.md:18–22`、`session.h:16,27–36`），超时后甚至封手机到原厂端口的回连并改 MAC 冒充原厂（`finder.h:167–186`），还要按内存偏移 `0xD03F9` 与 FNV-1a 校验和 `4971FD1F` 匹配特定 `DiPO.exe` 才能压掉原厂饥饿报错（`how-it-works.md:110–112`，本车 `DiPO.exe` 未验证匹配）。
- 作者 README 自认风险/未完成（alpha，仅作者本人一台 V90CC 测过，`README.md:3,24,49`）：通话“对方可能听不到”（`README.md:42`，0.15.0 改法 `how-it-works.md:100` 未上车试）、收音选择后 CarPlay 音乐被拒未试（`README.md:44`）、无线 CarPlay 未通（`README.md:46`/`how-it-works.md:129`）、**倒车摄像头与夜间模式仍在待办**（`README.md:129`）；另有开启此类地图几秒后收音机重启的未解案例记录（`how-it-works.md:66`）。直接改 `DTD1:` 寄存器 `0x1B6/0x1B7` 画自有缓冲（`how-it-works.md:58–66`），与本车纯油仪表和原厂 CarPlay 稳定性冲突风险高。
- 可借鉴而未纳入本最小版的 SensusCarPlay 保活逻辑：`session.h:728` 的“地图未出帧、首拉或距上次 `askMap` >5000ms 且 `mapTries<4` 自动重发 `askMap`”看门狗。当前 UH 未实现这套 4 次重试计数器（有 `showUI`/`forceKeyFrame` 与现有重拉/心跳逻辑），留作首测观察项之后的候选优化，不阻塞最小上车。

## 6. 上车最小验证、回滚与未决风险（给下一位 AI 的边界）

1. 版本号铁律（经验 `volvo-vbf-sw-version-letters`）：后缀以**车上实际已装**为准递增。本包 `UH` 假设车上当前为 `UG`。上车前让用户确认车机应用信息已装后缀：若已是 `UH`，下一版须改 `UI` 且 `app.conf` 的 `Version` 递增为 `25`（同步 `VersionName` 与构建参数 `build.py usb UI`），不得因电脑桌面同名文件跳号，也不得装回已装过的字母。
2. 硬红线：禁三指手势；禁运行日志/U盘导出；物理 Home 正常退出回车机不抢页面；自启保持关闭（手动点 Lysview 图标启动）；默认品牌 Volvo。
3. 真机未验证项（离线测试不能替代）：iPhone 是否在原厂 `DiPO` 会话基础上接受我们注入的 `/info` 111 与 `enabledFeatures` 并主动发起 111 流 SETUP 连 `dataPort`；`showUI`/`forceKeyFrame` 是否被接受；111 真机流 ChaCha20-Poly1305/AES-CTR 派生密钥与包格式对账；`vid2` 真机解码；DIM plane 2 在负一屏（小组件页）/非地图页/倒车/通话下的真实层级、手机是否停推 111 以及返回地图后恢复时间。
4. 最小安装：停车 P 档，正常 FAT32/exFAT U 盘根目录放本 VBF 覆盖安装，核对版本 `0.6.2-uh` 后拔 U 盘；有线连 iPhone 确认主屏 CarPlay 正常 → 应用抽屉手动点一次 Lysview → 不点“只读提取组件”按钮 → 记录面板中文读数（`111读数①②③`、`读数①②③`）。
5. 回滚三级：① 面板点 `"退回车机界面"` 或按物理 Home（进入 YIELD `模式=2` 交还 plane 2 给原生仪表，不落旧 110 底图）；② 异常未消则正常重启 IHU 车机（清空 `DiPO.exe` 内存钩字，自启关闭不会自动拉起）；③ 车机应用管理中卸载 `Lysview`（`PackageID=0x000000B9`）。
6. 车上 3 个观察项：① 主屏 CarPlay 画面/触控/音乐、倒车与通话在主屏完全正常、无掉线报错弹窗（安全底线）；② 仪表双表走廊是否出现独立 111 地图且 `流见/流成/收包/出图/推帧` 增长、`解密错` 不涨、`模式=1/111画=1`（失败按 `流见=0` / `解密错` 涨 / `出图>0` 但不出画三分支定位）；③ 全屏↔分屏地图切换、负一屏小组件页与非地图页停留后返回的恢复表现，以及倒车/来电让位 `模式` 在 `1↔2` 正常切换、挂断/回 D 后自动恢复出图。最小验证经用户确认前不跑 S10/S11。


---

## 【最新更新，优先看本节】UH 独立新进程名重打完成（替代首版 `Lysview_v0.6.2-uh.vbf`）

- 首版 `Lysview_v0.6.2-uh.vbf`（SHA256 `dc1b477e...67d85`）因漏改 `app.conf` 进程名（仍为 `LysviewUG.exe`/`LysviewBootUG.exe`）覆盖车上运行中的常驻 QtArbiter 服务失败，车机报“数据无法读取”，一个字节都没写入车机磁盘（详见根目录《UH_安装失败根因与修复说明.md》）。
- 现正式包统一命名 **`31667039UH.vbf`**：SHA256 `a3877744a541d1779eddd9e5511726291117823fab3f73ada0864fc679e67456`，大小 `203089` 字节，`sw_version="UH"`、`ApplicationVersion=24`、`ViewProcessName="LysviewUH.exe"`、`ServiceProcessName1="LysviewBootUH.exe"`，Alive 事件改为 `LysviewUH_Alive`。包内已完全不包含 UG 两个旧 EXE 文件名。
- 最终包独立解包核验 + `test_host_logic`/`test_boot_exec`/`test_core_suite`/`test_stub_unicorn`/`test_paint111_pixels` 全过；111 E2E S1–S9 全过，新报告 `03_测试与证伪证据/e2e_s1_s9_uh_renamed.json`（S10/S11 未跑）。
- 安装后**必须重启一次车机**让 QtArbiter 读新 Manifest 并释放旧进程，首开确认面板为 `UH-V24` + `111读数①②③`。
