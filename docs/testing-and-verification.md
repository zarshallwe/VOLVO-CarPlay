# 测试与验证结果实录（不美化、不刷绿、明确区分离线模拟与实车）

> 本文记录开源整理完成后，在**当前公开源码工作树**上真实运行的测试结果。
> 环境：Windows（x86_64），Python 3.12（独立 venv），`ziglang==0.17.1`，`unicorn==2.1.4`，PySide6，Pillow。
> **核心声明**：除文首标为“实车已验证”的项目外，其余全部属于**离线编译/模拟器/页面仿真验证**。模拟器全过不能替代上车验证。

---

## 1. 实车验证结论汇总（来自车主真实装车反馈）

| 项目 | 状态 | 证据与边界 |
|---|---|---|
| 点 VoCao Logo 进入全屏 CarPlay（纯有线） | **实车通过** | WH/V75 群友版车主确认“其它都完美” |
| 物理 Home 退出后不自动跳回全屏 CarPlay | **实车通过** | `shell.cpp` 的 `homeLeft` 锁存与取消重试逻辑在 WH/V75 上实车稳定 |
| 高德地图仪表盘原生 3D 导航画面 | **实车通过（有手机门槛）** | 换 **iPhone 17 Air** 后进入红色路线 + 终点“终”标 + 顶部转向卡导航态；**iPhone 11 只出蓝水滴“位置”图**（高德官方要求 iPhone 12+ 且 iOS 17.4+） |
| V62 缩放（960×720→640×480）铺满无上下黑边 | **实车通过** | 用户指定复用 V62 缩放后实车认可 |
| 原生转向卡紧贴上方黑框、固定深色 | **实车通过** | WH/V75 方案为原生卡 + V62 缩放 + 固定深色（非自绘遮罩） |
| 方向盘播放/暂停键 | **实车未完全通过（已知缺陷）** | WH/V75 走 DiPO 原生按键链：短按偶发无反应、时好时坏、有时长按有效；WI/WJ/WK 实验均未解决，WL 未装车 |

---

## 2. 群友版仓库自检与 VBF 打包验证（`main` 直接 CI 必过项）

在仓库根目录直接运行：

### 2.1 `python tools/verify_repo.py`
- **本地结果**：`rc = 0`（通过）。
- **检查内容**：
  - `core/` 关键文件存在，且不残留旧自绘实验临时文件；
  - `app/app.conf` 的 `ApplicationName == "VoCao Carplay"`、`PartNumber == "31667039" + 当前后缀`、`ViewProcess` 与 `VersionName` 后缀一致、QML 两处版本字符串一致；
  - 必需许可证与声明文件齐全（`LICENSE`、`NOTICE.txt`、`app/NOTICE.txt`、`ihu/openihu/LICENSE`、FFmpeg LGPL 文本、`AGENTS.md`）；
  - 全仓（排除 `.git` 与构建目录）**0 个** `.exe/.dll/.pdb/.lib/.o/.obj` 闭源或编译二进制（上游自带唯一测试样本 `tests/data/map.h264` 除外），无本机用户名残留；
  - 不含自用版沃尔沃车标品牌字段混入 `app/`。

### 2.2 `python tools/build_group.py`
- **本地结果**：`rc = 0`（通过）。
- 构建产物参数（在最终源码上干净重编后）：
  - 文件名：`VoCaoCar_v1.0.4-WH-V75.vbf`
  - 外层 `sw_part_number = "31667039"`，`sw_version = "WH"`
  - 包内 `app.conf PartNumber = 31667039WH`、`ViewProcess = VoCaoCarplayWH.exe`
  - VBF 文件项：模块 0 共 18 个文件（17 个 App 包内文件 + `data/placeholder.txt`）+ 模块 1 的 2 个商店图标文件（脚本内解包比对覆盖全部 17 个 App 包文件）
- **三层校验全部通过**：
  1. `ihu/vbf.py` 的 `check()` 校验 VBF 头部、偏移、大小与每段校验和；
  2. 从 VBF 解出的每一个 App 文件与 `app/build/pkg` 里的对应文件**逐字节 100% 相等**；
  3. 包内 `licenses/` 确认含 `GPL-2.0.txt`、`carplay-core.txt`、`openihu.txt`、FFmpeg LGPL 文本和 `NOTICE.txt`。
- **二进制隐私扫描**：对最终 VBF 原始字节与内部 `VoCaoCarplayWH.exe`（880,640 字节）做子串扫描，`jasonliu`、`C:\Users`、`C:/Users` 均为 **0 命中**。
- **可复现性说明（真实发现）**：在源码前部仅增删注释后，由于 C 日志宏 `__LINE__` 把行号编进机器码，VBF 字节数可能变化（实测曾差 4 字节）。因此**正式 Release 上传的 VBF 一律取自发布前最后一次干净源码构建**，并以该文件实测 SHA256 写入 `SHA256SUMS.txt` 与 Release 说明。

### 2.3 上游 `example/` 构建与专项测试（本机隔离副本实测）

| 测试项 | 命令 | 本机结果 | 说明 |
|---|---|---|---|
| 构建主包 | `python build.py` | **通过（rc=0）** | `example/` 核心与示例 App 交叉编译成功 |
| 构建 IHU 3.0 假 30fps 包 | `python build.py --fake30` | **通过（rc=0）** | 编译通过 |
| 音频/采样相关测试 | `python tests/test_a9.py` | **通过（rc=0）** | |
| H.264 解码测试 | `python tests/test_h264.py` | **通过（rc=0）** | |
| 跟踪/记录测试 | `python tests/test_trace.py` | **通过（rc=0）** | |
| QML 页面测试 | `python tests/test_page.py`（设 `QT_QPA_FONTDIR=C:\Windows\Fonts`） | **通过（rc=0）** | 不设该环境变量时唯一失败是 Windows PySide6 报 `QFontDatabase: Cannot find font directory .../PySide6/lib/fonts` 字体警告（Ubuntu CI 自带系统字体不受影响）；窗口布局、交互断言本身全部 `ok` |

---

## 3. 上游回归测试中**已知未全过**的项目（如实公开，未改阈值作弊）

以下三项在 GitHub Actions `docs/ci/tests.yml` 中配置为 **`continue-on-error: true`（advisory 提示性检查）**：CI 日志会完整打印差异，但不会因为已知分支差异把整个 PR 卡死。**我们绝没有通过 `--accept` 覆盖 `speed.json` 或修改 `test_unit.py` 期望值来伪造全绿。**

### 3.1 `tests/test_speed.py`（吞吐预算基线）
- **本机结果**：rc=1（失败）。
- **差异内容**：主屏路径的每帧代码执行字节数比上游 `main` 的 `speed.json` 基线高约 21%–23%、每帧读 DiPO 内存次数高约 33%、日志字节数高约 82%。
- **原因**：本分支 WH 源自较早的上游快照（主屏声明 45fps、`into.c` 轮询与日志实现不同于上游当前 main），而 `speed.json` 是上游针对最新 main 标定的预算基线。此差异与仪表 111 缩放路径无关。

### 3.2 `tests/test_graph30.py`（IHU 3.0 绘图测试）
- **本机结果**：rc=1（失败）。
- **分项详情**：
  - 本机 Windows 没有 `qemu-arm` / Docker，Thumb ARM 段未运行；
  - x86 段多数子套件通过（0 failed 的有 32/39/34/9/78 checks 多个子套件），但 `graph30` 子套件 97 checks 中 9 failed，`direct` 子套件中“60 a second, each one directly”吞吐检查 34 checks 中 1 failed。
- **原因**：WH 分支 `into.c` 对 IHU 3.0 `CODE_30.map = 0` 且本就未适配 IHU 3.0 仪表地图；吞吐检查同样受 45fps 声明影响。

### 3.3 `tests/test_unit.py`（默认参数全量跑 `example/` 故事池）
- **本机完整跑完结果**（无卡死、无超时，全部故事跑完，耗时约 88.6s）：
  - 总故事数（按日志 `---- <story>` 分块精确统计）：**242 个**
  - **全部检查通过的故事**：**179 个**
  - **含至少 1 个失败断言的故事**：**63 个**
  - 断言检查点层面：**通过 2,006 项，失败 78 项**（统计口径：行首精确为 `FAILED` 的检查输出行；日志内部被仿真程序自己打印的调试字符串中的 `FAILED` 不计入）。
- **典型首败与根因核实**：
  1. `the size is set`：测试里 `Car.OURS = (748, 856, 134, 153, 8, RATE)` 且 `tests/test_unit.py:545` 写死 `RATE = 60`；而 WH 分支 `core/carplay.c` 的 `our_size` 最后一项是 **45**（`our_size = {748, 856, 134, 153, 8, 45}`），实测打印元组 `(748, 856, 134, 153, 8, 45)`。仅此一个 fps 字段差异就让 `picture_size() == Car.OURS` 判假。
  2. `show` 故事的 `every picture reaches the decoder...` 与 `60 a second on the screen...`：测试在 `test_unit.py:1736-1737` 写死期望 20 秒模拟窗口内收到 `n > 1100` 帧（即 60fps 应有 1200 帧、留余量写 1100），而 WH 声明 45fps 实测解码收到 **`n = 902` 帧（且解码发送 = 接收 902/902，零丢帧）**。`902` 与 45fps × 20 秒的理论值精确吻合。
  3. 大量后续故事（如 `menu`/`own`/`map`/`share` 系列中的连锁检查）依赖前置 `the size is set` 或 `show` 阶段建立的全屏窗口状态，前置因 fps 元组不相等失败后产生**级联连带失败**（典型如 `map`/`mapother`/`maptries` 只剩少量断言未过）。
- **为什么不直接把这些断言改成 45？**
  因为部分故事还混有上游 main 后续新增的窗口状态机假设（上游 main 还在演进其它逻辑），在没逐条做完差异归因之前，贸然批量改测试期望就是在“作弊刷绿”。把失败清单和 fps 主因如实公开，比假绿更有价值。若未来有人把本分支主屏帧率恢复为 60fps 并同步上游窗口契约，可重新跑上游原样测试看真实通过率。

### 3.4 为什么不用上游 `test_unit.py` 去测群友 `app/build/pkg` 并要求全绿？

我们也试过给 `test_unit.py` 传环境变量 `APP_PKG=app/build/pkg` 跑群友真实编译包：
- 它在启动阶段能正常拉起群友进程（`ok VoCaoCarplayWH.exe starts`），但大量窗口故事快速失败，典型如 `show` 里 `Car.says` 为 `[]`、`pictureHeight: 0`、`live: 0`。
- **源码与测试契约对照解释**：`tests/test_unit.py` 第 3 行注释写得很清楚——它测试别的 App 的前提是 *“if that has the example's window and kept the names of the page's properties and commands”*（必须拥有 example 的窗口语义并保持页面属性和命令名不变）。
- 群友 App 的窗口语义刻意不同：**群友启动和从后台重按图标时 `cpActive=0`（只停在 VoCao Logo 页，不主动推 CarPlay 画面），只有用户点 Logo 才把 `cpActive` 设为 1**（这是车主实车拍板防自拉的需求）；QML 根对象暴露的属性和 `command` 编号也是群友自己的。因此拿 `example` 的“自动弹 CarPlay”脚本去考群友 App，大量失败是必然的预期行为，**不构成群友 App 的缺陷证据**，也不能拿它给群友 App 判死刑或刷绿。

---

## 4. CI 工作流配置逻辑（`docs/ci/tests.yml`）

> 说明：完整 CI 工作流原样保存在 `docs/ci/tests.yml`。因开源发布所用的 OAuth 令牌未额外申请 `workflow` 权限（GitHub 强制拒绝无该权限令牌推送 `.github/workflows/` 下的文件），故不直接放在 `.github/workflows/` 目录；仓库拥有者只需执行 `mkdir -p .github/workflows && cp docs/ci/tests.yml .github/workflows/tests.yml` 并提交即可正式启用。

- `build` job：安装 `ziglang==0.17.1`、`pillow`、`unicorn>=2` → 运行 `python build.py`（example 构建）→ 上传 `build/` 构件。
  - 另含（或独立步骤运行）群友仓库自检 `python tools/verify_repo.py` 与群友打包 `python tools/build_group.py`（这两个都是硬门禁，必须全绿）。
- `unit` job（6 分片）：运行 `python tests/test_unit.py --shard i/6`，当前标记 **`continue-on-error: true`** 并附注释指向本文第 3.3 节。
- `page` job：运行 `python tests/test_page.py`（Ubuntu 有系统字体目录，本地 Windows 需 `QT_QPA_FONTDIR`）。
- `test_speed.py`、`test_graph30.py`：均带说明注释地标记 `continue-on-error: true`。

## 5. 离线验证与实车之间的真实鸿沟（复盘三条铁律）

1. **离线渲染像素正确 ≠ 实车函数被调用**：WE/V72 离线黑卡像素输出全过，但代码挂在 `make_ready()` 而车机实际走 `aside_show()`，实车根本没画出来。
2. **离线包构建通过 ≠ 车机允许安装**：VBF 内部数据一致不代表 `sw_version` 后缀没被车机用过；同后缀会被 Sensus 静默跳过。
3. **模拟器 HID 字节通过 ≠ iPhone 在真实会话中接受**：WK/V78 模拟里报告格式正确，实车完全没反应；U10 的按键稳定依赖它自己的 `/info` HID 注册和 Events socket 全链路，不能脱离链路单搬一个字节。
