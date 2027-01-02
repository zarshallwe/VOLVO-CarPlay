# 测试与验证结果实录（不美化、不刷绿、明确区分离线模拟与实车）

> 本文记录在**当前公开源码工作树**上真实运行的测试结果。
> 环境：Windows（x86_64），Python 3.12（独立 venv），`ziglang==0.17.1`，`unicorn==2.1.4`，PySide6，Pillow。
> **核心声明**：除文首标为“实车已验证”的项目外，其余全部属于**离线编译/模拟器/页面仿真验证**。模拟器全过不能替代上车验证。
> **最后一次全量更新**：2027-01-02，对应群友版 `v1.0.4-XL-V90-group`（核心基线 = 自用版 `V89`/`WV`）。第 2.3、3 节的上游 `example/` 测试数据采集于 2026-12-31 的 `WH/V75` 时期，本次发布未重跑上游全量套件（如实标注，不冒充本次结果）。

---

## 1. 验证结论汇总（实车 vs 离线，严格区分）

| 项目 | 状态 | 证据与边界 |
|---|---|---|
| 点 VoCao Logo 进入全屏 CarPlay（纯有线） | **实车通过** | WH/V75 群友版车主确认“其它都完美”；V89 未改该逻辑（`shell.cpp` 的 Home/全屏代码自 WH 起未动） |
| 物理 Home 退出后不自动跳回全屏 CarPlay | **实车通过** | `shell.cpp` 的 `homeLeft` 锁存与取消重试逻辑在 WH/V75 上实车稳定 |
| 高德地图仪表盘原生 3D 导航画面 | **实车通过（有手机门槛）** | 换 **iPhone 17 Air** 后进入红色路线 + 终点“终”标 + 顶部转向卡导航态；**iPhone 11 只出蓝水滴“位置”图**（高德官方要求 iPhone 12+ 且 iOS 17.4+） |
| V62 缩放（960×720→640×480）铺满无上下黑边 | **实车通过** | 用户指定复用 V62 缩放后实车认可 |
| 原生转向卡紧贴上方黑框、固定深色 | **实车通过** | WH/V75 方案为原生卡 + V62 缩放 + 固定深色（非自绘遮罩） |
| `safeArea {258,54,444,570}` 与 `210×158 mm` 物理尺寸微调 | **离线验证（实车观感待车主实测确认）** | V84（WQ）改动，台账记载 WQ/V84 已实车安装、WS/V86 以其为基线；独立的实拍对照记录未入库 |
| 方向盘播放/暂停键（V89 双路径方案） | **离线 25 项全部通过；`real_car_verified=false`（待实车长时 soak）** | `verify_wv.log`（R1–R2、C1–C5、D0、T1–T14、VBF1–VBF4，含 T2 300 次 Qt 按压 / T11 200 次闭环按压，模拟 5 小时+ 无衰减）；此前 WI/WJ/WK 实车失败、WL 未装车，见 `docs/steering-media-keys.md` |

---

## 2. 群友版仓库自检与 VBF 打包验证（`main` 直接 CI 必过项）

在仓库根目录直接运行：

### 2.1 `python tools/verify_repo.py`
- **本地结果**：`rc = 0`（通过）。
- **检查内容**：
  - `core/` 关键文件存在，且不残留旧自绘实验临时文件；
  - `app/app.conf` 的 `ApplicationName == "VoCao Carplay"`、`PartNumber == "31667039" + 当前后缀`（当前 `XL` → `31667039XL`）、`ViewProcess` 与 `VersionName` 后缀一致、QML 两处版本字符串一致（`XL-V90` / `XL · V90`）；
  - 必需许可证与声明文件齐全（`LICENSE`、`NOTICE.txt`、`app/NOTICE.txt`、`ihu/openihu/LICENSE`、FFmpeg LGPL 文本、`AGENTS.md`）；
  - 全仓（排除 `.git` 与构建目录）**0 个** `.exe/.dll/.pdb/.lib/.o/.obj` 闭源或编译二进制（上游自带唯一测试样本 `tests/data/map.h264` 除外），无本机用户名残留；
  - 不含自用版沃尔沃车标品牌字段混入 `app/`。

### 2.2 `python tools/build_group.py --suffix XL --num 90 --release`
- **本地结果**：`rc = 0`（通过）。
- 构建产物参数（在最终源码上干净重编后）：
  - 文件名：`VoCaoCar_v1.0.4-XL-V90.vbf`（裸包）/ `31667039XL.vbf`（Release 附件）
  - 外层 `sw_part_number = "31667039"`，`sw_version = "XL"`
  - 包内 `app.conf PartNumber = 31667039XL`、`ViewProcess = VoCaoCarplayXL.exe`、`ApplicationVersion = 90`、`BuildVersion = "v1.0.4-XL-V90"`
  - VBF 文件项：模块 0 共 18 个文件（17 个 App 包内文件 + `data/placeholder.txt`）+ 模块 1 的 2 个商店图标文件（脚本内解包比对覆盖全部 17 个 App 包文件）
- **三层校验全部通过**：
  1. `ihu/vbf.py` 的 `check()` 校验 VBF 头部、偏移、大小与每段校验和；
  2. 从 VBF 解出的每一个 App 文件与 `app/build/pkg` 里的对应文件**逐字节 100% 相等**（17 个 App 文件）；
  3. 包内 `licenses/` 确认含 `GPL-2.0.txt`、`carplay-core.txt`、`openihu.txt`、FFmpeg LGPL 文本和 `NOTICE.txt`。
- **品牌与 PE 审计（本次 `build_group.py` 内建）**：
  - EXE 只导入 `COREDLL.dll`（39 项）与 `Qt5Core.dll`（27）/`Qt5Gui.dll`（13）/`Qt5Quick.dll`（7），无蓝牙/iPod/其它 DLL；
  - EXE 不含 `WH-V75`、`WV-V89`、`CarPlayWV`、`CarPlay Ultra`（含 UTF-16LE）；
  - Manifest（UTF-16）中 `ApplicationName` 全部为 `"VoCao Carplay"`，`ViewProcessName = "VoCaoCarplayXL.exe"`，`ApplicationVersion = 90`，`BuildVersion = "v1.0.4-XL-V90"`，无 `ServiceProcessName`；
  - QML 含三句免责声明（“开源免费软件 · 仅供交流 · 严禁转卖”“一切风险由使用者自行承担”“与沃尔沃汽车公司无关”），版本串 `XL-V90` / `XL · V90`；
  - 包内有 `qml/vocao_logo.png`、无 `qml/brand_logo.png`，`icon.png`/`app_pane.png`/`mini.png`/`tile_icon.png` 均为合法 PNG。
- **与自用版 V89 的同源核对（本次发布新增）**：
  - `core/` 29 个源文件与自用版 V89（`WV/V89`）逐文件 SHA256 相同；
  - `app/shell.cpp` 与自用版 V89 `shell.cpp` 同为 479 行，仅 4 行注释文案不同；其余 App 源文件（`main.cpp`/`args.h`/`view.h`/`qt_min.h`/`qt.imports`）与 V89 逐字节相同；`icon.png` 为群友 JL 图标（与上游 main 一致），QML 为群友品牌版；
  - 编译产物对比：群友包 `VoCaoCarplayXL.exe`（884,736 字节，SHA256 `06d119ae2355e698bee38e61aee42ccc613f0e141684b2a32e672954e78bbf60`）与自用版 `CarPlayWV.exe` 的 `.text` 段（733,184 字节）仅 131 字节不同（分布在 19 个 4K 页，均为随源文件路径/字符串地址产生的常量偏移，无逻辑差异）；`inside_key_worker`、`inside_on_key`、`ViewShell::eventFilter`、`carplay_pp_tap` 在相同 VA 逐字节一致。
- **交付哈希（`app/build/release/SHA256SUMS.txt`）**：
  - `31667039XL.vbf`：710,514 字节，SHA256 `ac1def23798a8910f3edf34181c21383205fa0b0753ee9b30120a6c67f4a3ffe`
  - `VoCaoCarplay_XL-V90_group_install_bundle.zip`：693,916 字节，SHA256 `3b3117d61ef36596e943b56f4ece5bca3a4f64b8b55174e056cac407d5a4d48f`
  - 解包 ZIP 确认 4 个条目：`31667039XL.vbf`、`VBF_SHA256.txt`、`安装与回滚必读.txt`、`更新说明.txt`；ZIP 内 VBF 与 Release 裸 VBF 逐字节一致。
- **可复现性说明（真实发现）**：C 日志宏 `__LINE__`/`__FILE__` 会把行号与源文件路径常量（或其字符串地址偏移）编进机器码，源码增删行数（哪怕只是注释）或构建目录路径变化都会改变 VBF 字节与 SHA256。本次 XL/V90 发布前几次干净重编（逻辑相同、仅 `app/shell.cpp` 注释行数不同）得到的 VBF 为 710,513–710,515 字节、SHA256 各不相同；与自用版 V89 的两个 EXE 对比也因此有 131 字节 `.text` 差异（见上文同源核对）。因此**正式 Release 上传的 VBF 一律取自发布前最后一次干净源码构建**（本次为 710,514 字节 / `ac1def23…`，EXE 884,736 字节 / `06d119ae…`），并以该文件实测 SHA256 写入 `SHA256SUMS.txt`、`CHANGELOG.md` 与 Release 说明。

### 2.3 上游 `example/` 构建与专项测试（2026-12-31 WH/V75 时期在本机隔离副本实测，本次未重跑）

| 测试项 | 命令 | 结果（WH/V75 时期） | 说明 |
|---|---|---|---|
| 构建主包 | `python build.py` | **通过（rc=0）** | `example/` 核心与示例 App 交叉编译成功 |
| 构建 IHU 3.0 假 30fps 包 | `python build.py --fake30` | **通过（rc=0）** | 编译通过 |
| 音频/采样相关测试 | `python tests/test_a9.py` | **通过（rc=0）** | |
| H.264 解码测试 | `python tests/test_h264.py` | **通过（rc=0）** | |
| 跟踪/记录测试 | `python tests/test_trace.py` | **通过（rc=0）** | |
| QML 页面测试 | `python tests/test_page.py`（设 `QT_QPA_FONTDIR=C:\Windows\Fonts`） | **通过（rc=0）** | 不设该环境变量时唯一失败是 Windows PySide6 报 `QFontDatabase: Cannot find font directory .../PySide6/lib/fonts` 字体警告（Ubuntu CI 自带系统字体不受影响）；窗口布局、交互断言本身全部 `ok` |

> V89 相对 WH/V75 只改了 `carplay.c`/`display.c`/`inside.c`/`inside.h`/`into.c`/`map.c` 与 `shell.cpp`（其中 `display.c` 仅注释差异），上游 `example/` 测试的结论（如 45fps 声明优于/异于上游 60fps 的差异）预计不变，但**本次未在 V89 源码上重跑这些套件**，故不把旧结果当作 V89 结果。

---

## 3. 上游回归测试中**已知未全过**的项目（WH/V75 时期实测记录，如实公开，未改阈值作弊）

以下三项在 GitHub Actions `docs/ci/tests.yml` 中配置为 **`continue-on-error: true`（advisory 提示性检查）**：CI 日志会完整打印差异，但不会因为已知分支差异把整个 PR 卡死。**我们绝没有通过 `--accept` 覆盖 `speed.json` 或修改 `test_unit.py` 期望值来伪造全绿。**

### 3.1 `tests/test_speed.py`（吞吐预算基线）
- **当时结果**：rc=1（失败）。
- **差异内容**：主屏路径的每帧代码执行字节数比上游 `main` 的 `speed.json` 基线高约 21%–23%、每帧读 DiPO 内存次数高约 33%、日志字节数高约 82%。
- **原因**：本分支源自较早的上游快照（主屏声明 45fps、`into.c` 轮询与日志实现不同于上游当前 main），而 `speed.json` 是上游针对最新 main 标定的预算基线。此差异与仪表 111 缩放路径无关。

### 3.2 `tests/test_graph30.py`（IHU 3.0 绘图测试）
- **当时结果**：rc=1（失败）。
- **分项详情**：
  - 当时 Windows 环境没有 `qemu-arm` / Docker，Thumb ARM 段未运行；
  - x86 段多数子套件通过（0 failed 的有 32/39/34/9/78 checks 多个子套件），但 `graph30` 子套件 97 checks 中 9 failed，`direct` 子套件中“60 a second, each one directly”吞吐检查 34 checks 中 1 failed。
- **原因**：本分支 `into.c` 对 IHU 3.0 `CODE_30.map = 0` 且本就未适配 IHU 3.0 仪表地图；吞吐检查同样受 45fps 声明影响。

### 3.3 `tests/test_unit.py`（默认参数全量跑 `example/` 故事池）
- **当时完整跑完结果**（无卡死、无超时，全部故事跑完，耗时约 88.6s）：
  - 总故事数（按日志 `---- <story>` 分块精确统计）：**242 个**
  - **全部检查通过的故事**：**179 个**
  - **含至少 1 个失败断言的故事**：**63 个**
  - 断言检查点层面：**通过 2,006 项，失败 78 项**（统计口径：行首精确为 `FAILED` 的检查输出行；日志内部被仿真程序自己打印的调试字符串中的 `FAILED` 不计入）。
- **典型首败与根因核实**：
  1. `the size is set`：测试里 `Car.OURS = (748, 856, 134, 153, 8, RATE)` 且 `tests/test_unit.py:545` 写死 `RATE = 60`；而本分支 `core/carplay.c` 的 `our_size` 最后一项是 **45**（`our_size = {748, 856, 134, 153, 8, 45}`），实测打印元组 `(748, 856, 134, 153, 8, 45)`。仅此一个 fps 字段差异就让 `picture_size() == Car.OURS` 判假。
  2. `show` 故事的 `every picture reaches the decoder...` 与 `60 a second on the screen...`：测试在 `test_unit.py:1736-1737` 写死期望 20 秒模拟窗口内收到 `n > 1100` 帧（即 60fps 应有 1200 帧、留余量写 1100），而本分支声明 45fps 实测解码收到 **`n = 902` 帧（且解码发送 = 接收 902/902，零丢帧）**。`902` 与 45fps × 20 秒的理论值精确吻合。
  3. 大量后续故事（如 `menu`/`own`/`map`/`share` 系列中的连锁检查）依赖前置 `the size is set` 或 `show` 阶段建立的全屏窗口状态，前置因 fps 元组不相等失败后产生**级联连带失败**。
- **为什么不直接把这些断言改成 45？**
  因为部分故事还混有上游 main 后续新增的窗口状态机假设，在没逐条做完差异归因之前，贸然批量改测试期望就是在“作弊刷绿”。把失败清单和 fps 主因如实公开，比假绿更有价值。

### 3.4 为什么不用上游 `test_unit.py` 去测群友 `app/build/pkg` 并要求全绿？

`tests/test_unit.py` 第 3 行注释写得很清楚——它测试别的 App 的前提是 *“if that has the example's window and kept the names of the page's properties and commands”*。
群友 App 的窗口语义刻意不同：**群友启动和从后台重按图标时 `cpActive=0`（只停在 VoCao Logo 页，不主动推 CarPlay 画面），只有用户点 Logo 才把 `cpActive` 设为 1**；QML 根对象暴露的属性和 `command` 编号也是群友自己的。因此拿 `example` 的“自动弹 CarPlay”脚本去考群友 App，大量失败是必然的预期行为，**不构成群友 App 的缺陷证据**。群友包的正确性由 `tools/build_group.py` 的包级审计与 V89 离线闭环（第 2.2 节与 `verify_wv.log`）保证。

---

## 4. V89 自用版离线校验摘要（`verify_wv.py` / `verify_wv.log`，当时环境为独立临时目录）

25 项全部通过：R1–R2（`inside.o` `.text$in_m` 自包含重定位、`INSIDE_MAGIC=0x50414D41` 与偏移探针）、C1–C5（`installEventFilter` thunk、`ViewShell` vtable 槽位、`into.o` 对 `inside_key_worker` 的重定位）、D0（实车 `DipoClient.dll` Media HID 描述符 `LogicalMin=1 Max=4`，index 2 = `0xCD` Play/Pause）、T1–T14（Qt 邮箱→worker 40ms 成对 button=4；300 次按压/5 小时+ 无衰减；300ms FDB 去重与 120ms 防抖；门禁不满足安全丢弃；重试；FDB 0x37828 全部按键 100% 透传；闭环按压 1 次 tap；孤立 release 1 次 tap；autoRepeat 0 次；其它键 0 误发；200 次闭环按压；EXE 导入表；去掉 WV 新增后 `shell.cpp` 与 WU 逐字节一致）、VBF1–VBF4（包内 EXE SHA256、17 文件解包一致、Manifest、QML 版本）。
**状态：`ALL 25 WV MACHINE-CODE, CLOSED-LOOP & VBF CHECKS PASSED (real_car_verified=false, pending on-car soak test).`**
（该脚本路径写死当时的临时目录，未放入本仓库 `tests/`；其结论与关键断言已抄录在 `docs/steering-media-keys.md` 第 6.4 节。）

---

## 5. CI 工作流配置逻辑（`docs/ci/tests.yml`）

> 说明：完整 CI 工作流原样保存在 `docs/ci/tests.yml`。因开源发布所用的 OAuth 令牌未额外申请 `workflow` 权限（GitHub 强制拒绝无该权限令牌推送 `.github/workflows/` 下的文件），故不直接放在 `.github/workflows/` 目录；仓库拥有者只需执行 `mkdir -p .github/workflows && cp docs/ci/tests.yml .github/workflows/tests.yml` 并提交即可正式启用。

- `build` job：安装 `ziglang==0.17.1`、`pillow`、`unicorn>=2` → 运行 `python build.py`（example 构建）→ 上传 `build/` 构件。
  - 另含（或独立步骤运行）群友仓库自检 `python tools/verify_repo.py` 与群友打包 `python tools/build_group.py`（这两个都是硬门禁，必须全绿）。
- `unit` job（6 分片）：运行 `python tests/test_unit.py --shard i/6`，当前标记 **`continue-on-error: true`** 并附注释指向本文第 3.3 节。
- `page` job：运行 `python tests/test_page.py`（Ubuntu 有系统字体目录，本地 Windows 需 `QT_QPA_FONTDIR`）。
- `test_speed.py`、`test_graph30.py`：均带说明注释地标记 `continue-on-error: true`。

## 6. 离线验证与实车之间的真实鸿沟（复盘三条铁律）

1. **离线渲染像素正确 ≠ 实车函数被调用**：WE/V72 离线黑卡像素输出全过，但代码挂在 `make_ready()` 而车机实际走 `aside_show()`，实车根本没画出来。
2. **离线包构建通过 ≠ 车机允许安装**：VBF 内部数据一致不代表 `sw_version` 后缀没被车机用过；同后缀会被 Sensus 静默跳过。
3. **模拟器 HID 字节通过 ≠ iPhone 在真实会话中接受**：WK/V78 模拟里报告格式正确，实车完全没反应；U10 的按键稳定依赖它自己的 `/info` HID 注册和 Events socket 全链路，不能脱离链路单搬一个字节。V89 的 25 项离线通过同理仍标 `real_car_verified=false`。
