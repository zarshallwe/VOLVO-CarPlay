# Lysview 111 路线对照与最小证伪证据包 — AI 交接说明

本目录为只读证据与核心源码快照备份（生成时间：2026-12-28），供后续 AI 或开发者审计、复现与接手，**不是可直接安装的 VBF 包目录**。

## 目录内容与用途

1. `00_路线对照一页与证伪结论.md`
   - SensusCarPlay（`klusekP/SensusCarPlay-Source`，commit `7438005`）与本车 `DipoClient.dll` 逐项路线对照表（目标平台/固件、进程与 `DiPO.exe` 内存补丁关系、那条 `GET /ctrl-int/1/connect HTTP/1.1` 明文请求的层位/报文字段/目的端口/前置握手与鉴权、重试与抢身份三阶段、111 激活链与流加密、仪表显示方式）。
   - 三组最小证伪实验的方法、精确响应字节、状态码、日志与结论，以及“已实证 vs 未实证”边界清单。
   - 仓库地址：`https://github.com/klusekP/SensusCarPlay-Source`（打包发行仓库：`https://github.com/klusekP/SensusCarPlay`）。本地未改动源码副本：`<LOCAL_USER>\AppData\Local\Temp\sensus_cp_ref\klusekP-SensusCarPlay-Source-7438005\`。

2. `01_最小证伪脚本\`
   - `falsify_rtsp_uc.py`：Unicorn 2.1.4 跑本车真机 `DipoClient.dll` 服务端 RTSP/HTTP 分发机器码（`VA 0x10008400`）的 7 组用例（含 `GET /ctrl-int/1/connect HTTP/1.1`、RTSP 版、POST 版、未配对 403 分支，及 `OPTIONS *`、`/info`、`/command` 三个正向对照）。
   - `falsify_streams_uc.py`：Unicorn 跑 `DipoClient.dll` 流 SETUP 类型分派机器码（`0x10015F04..0x10015FD4`），验证 `type=100/101/102/110` 命中 handler，而 `type=111/113` 打 `### Unsupported stream type: %d\n` 直接跳过。
   - `ctrl_falsify.cpp`：S1–S5 场景测试源码（在 Linux 上 `#include "receiver_linux.cpp"`，实际运行的是 SensusCarPlay **未改动**的 `src/session.h`、`src/pairing.h` 等）。
   - `receiver_linux.cpp`：SensusCarPlay `tests/receiver.cpp` 的 Linux 适配副本（**仅**去掉 macOS/BSD `sin_len`/`sin6_len` 字段赋值、`arc4random_buf` 改为 `getrandom`；`src/` 零改动）。
   - **复跑方式**（Windows）：
     - Python 解释器用 `<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe -B`（含 `unicorn==2.1.4`、`capstone==5.0.7`）。
     - 脚本内读取 DLL 路径为 `<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll` 与同目录 `uc_pe.py`（ArmPeEmu 仿真框架）。直接运行脚本即可，无需修改 `uc_pe.py` 全局 ordinal 表（两个 falsify 脚本内部已自行补充所需 ordinal 桩）。
     - 注意 Unicorn 回调铁律：`UC_HOOK_CODE` 内**不要嵌套 `emu.call`**；短路返回设 `R0=ret, PC=LR`；结束切片设 `PC=emu.ret_sentinel`。

3. `02_证伪实测原始输出\`
   - `uc_rtsp_运行stdout.txt` / `uc_streams_运行stdout.txt`：两组 Unicorn 脚本本机复跑的原始完整 stdout（复跑退出码均为 0）。
   - `sensus_session_ctrl_falsify_完整运行.log`：VM Linux `g++` 编译后真实 loopback TCP socket 运行的原始完整日志（VM 上最新一次复跑 `exit code = 0`；日志开头数字是 `ihu_log` 毫秒时间戳）。

4. `03_哈希与版本核验\`
   - `hash_and_link_check.txt`：
     - `src/session.h` SHA256（Windows 原文件 == Linux 实跑文件）= `6c89cf7a68ebe46be921a60272f9ed89dce9651337dc5b808614da15991396b8`。
     - 本车 `DipoClient.dll` SHA256 = `2486083652949008e9c586c3ea1ca363134650aab9e57b21a05f06ac9ae87533`；`DiPO.exe`（799,232 B，ImageBase `0x10000`）SHA256 = `a4044e12f5fd21c9e59ebbe81852e8d0c8c90868ee44f911db14710f5bffffa1`。
     - **重要发现**：本车 `DiPO.exe` 按 SensusCarPlay `quiet.h:80,88–92` 规则（小端 uint32 word-FNV-1a，VA `[0x1e000,0x38000)`）计算结果 = `0x4971fd1f`，与 `quiet.h` 硬编码 `Sum` 完全一致；`Switch` 字节 VA `0xd03f9` 在 `.data` BSS 尾部（运行时赋值）。说明 SensusCarPlay 的原厂报错静默补丁在二进制版本层面适用于本车 `DiPO.exe`（但不代表整套接收器替代路线与 UH 路线兼容）。
     - PC 当前物理网卡状态记录（证明 PC 未连接车机/iPhone CarPlay 物理链路，故未向车机物理 IP 发包）。
   - `session_h_参照原文件.txt`：SensusCarPlay 原 `src/session.h` 只读副本（sha256 同上）。

5. `04_UH核心源码快照\`
   - UH 当前工程（`<LOCAL_USER>\AppData\Local\Temp\lys_work_023\`）中 111 核心文件快照：
     - `alt111.h` / `alt111.c`：128 字节头解析、ChaCha20-Poly1305 / AES-128-CTR 解密、严格 AVCC→AnnexB 两遍原子转换（`ALT111_UUID_STR`、`ALT111_URL_STR` 在 `alt111.h:11-12`）。
     - `alt111_crypto.c`：加解密原语与 AES-CTR（与 `DipoClient.dll` `0x2add0`/`0x2a864` 机器码对拍过）。
     - `alt111_host.c`：宿主侧状态机、DIM 宿主协作、TCP 收流 accept/recv 门禁（含代次变化关连接/重置 parser/置 `need_idr` 等已修复逻辑）。
     - `alt111_stub.c`：ARM 注入桩源码（`/info` 111 字典 `build_display_111()` 见 `:121` 起，含 `features=0, primaryInputDevice=0` 纯显示声明，`safeArea=(88,42,464,370)`）。
     - `dimplane.c`：DIM plane 2 绘制（含 `paint_111` 行基址、色度偏移、`160<=w<=640, 120<=h<=480` 偶数守卫等已修复逻辑；走廊 `[34,414)`）。
     - `ui111.c`：Lysview 中文只读面板读数与开关（UI 不操纵 111）。

## 接手 UH 主线必须知道的当前状态（防踩坑）

- **S10（30 分钟综合压测）已被用户明确叫停**，未经用户重新同意**严禁开跑**（当前 S10 0 有效结果）。
- **S11 未跑通**：此前在 `test_host_e2e.py` 约 1984 行 `fresh_setup_and_resync` 断言 `auth_err 4 > injected 1` 失败，属测试脚本 `allowed_auth_err` 预算记账不足，无 S11 通过报告；用户当前未要求优先修它。
- **不要交付旧包**：`<LOCAL_USER>\AppData\Local\Temp\lys_work_023\build\usb\Lysview_v0.6.2-uh.vbf` 是 5 个 C 缺陷修复**之前**打的旧二进制，禁止直接交付。`04_UH核心源码快照` 中的 5 项 C 修复已进源码，且 `WORK\alt111_host.dll` / `alt111.dll` 已用 zig 重编含修复，但 **ARM VBF 尚未重新构建打包**。
- **已通过的离线测试**（可复跑引用，均在 `<LOCAL_USER>\AppData\Local\Temp\lys_111_work\`）：
  - `test_core_suite.py`：9/9 PASS（含 AES-128-CTR 与 `DipoClient.dll` 真机码 20 条流逐字节对拍、严格 AVCC、ChaCha fuzz、1 字节碎片 15,892 分片 60 帧 0 错、明文 mode 0、策略 10 万步 0 不变量违反）。
  - `test_stub_unicorn.py`：两套基址 13 组 ARM 桩全部 PASS。
  - `test_paint111_pixels.py`：PASS（走廊 alpha、BT.601 ≤2 LSB、123 万像素核对、safeArea 在走廊内）。
  - `test_host_e2e.py` S1–S9：单进程全 PASS（24.05s），报告 `e2e_s1_s9_clean.json`（`all_passed: True`）。
- **用户偏好与硬约束**：先核实再改（严禁未核实直接做方案）；排障以日志/机器码/源码为据，区分“已离线验证”与“需上车首测”；保持物理 Home 正常退出不抢页面；保持自启关闭（`data/boot.off` 手动启动模式）；禁止三指、运行日志/U盘日志导出、诊断导出及对应违禁字符串；屏幕只显示中文只读读数供拍照排障。版本后缀按车上已装版本递增（当前车上 UG → 未上车包 UH `Version=24, 0.6.2-uh`；若车上已装 UH 则下一版 UI）。
