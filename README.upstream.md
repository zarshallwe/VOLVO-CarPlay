# VoCao Carplay（沃尔沃 Sensus 纯有线 CarPlay · 群友开源版）

这是面向老款沃尔沃 Sensus 车机（测试车：**2019 V90CC T5，IHU 3.2**）的纯有线 CarPlay 开源版本。
核心 fork 自 [nis057489/Sensus-CarPlay-Core](https://github.com/nis057489/Sensus-CarPlay-Core)（GPLv2），并吸收了
[Lysview](https://github.com/Zephyre195/Lysview)、`klusekP/SensusCarPlay`、`luka-dev/mib2q-carplay-rgi`、`zengchao0215` 等上游的思想与部分代码（详见
[`NOTICE.txt`](NOTICE.txt) 与 [docs/upstreams-and-licenses.md](docs/upstreams-and-licenses.md)）。

**本仓库 `main` 主体全部使用群友版文件**：商店图标 `JL`、启动页车标 `VoCao`、软件名 **`VoCao Carplay`**（C/P 大写），
**不含沃尔沃车标**。自用版 `CarPlay Ultra` 的品牌资产不在 `main` 与 Release 中混用；早期历史版本源码快照若产生于自用版时期，
只放在 `archive/versions` 归档分支并明确标注时代属性。

**最新更新：`v1.0.4-XL-V90-group`（2027-01-02）** —— 把作者自用版 **V89（WV/V89）** 核心移植为群友版，并合入方向盘播放/暂停键修复与新的 `build_group.py --release` 打包流程。
逐条更新说明见 [`CHANGELOG.md`](CHANGELOG.md)。

---

## 一、当前基线与验证状态

`main` 代码基线 = **自用版 `V89`（`WV/V89`）核心 + 群友版 App**；仓库内 `app.conf` / `main.qml` 默认版本为 **`XL/V90`**（可用 `tools/build_group.py --suffix --num` 一键改后缀重打）。

| 功能 / 参数 | V89 基线实现 | 验证状态 |
|---|---|---|
| 进入全屏 CarPlay | 启动落在 VoCao Logo 页；**点 Logo（`onFull`）才拉出全屏 CarPlay 画面**（`cpActive=1`）；从后台重按 App 图标只把群友 App 窗口拉回前台（`cpActive=0`），画面仍需点 Logo；**物理 Home 退出后锁存 `homeLeft`，绝不自动拉回** | 实车验证通过（WH/V75 起沿用；V89 未改该逻辑） |
| 车机主屏画布 | `748×856` px，`134×153 mm`，声明 **45 fps**（与上游 main 的 60fps 不同） | 实车验证通过 |
| 仪表地图流 | 独立第二路 CarPlay 流 `type = 111`（主屏 `110`），`30 fps` | 实车验证通过 |
| 地图请求 URL | `maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no`；V84 起 `/info` 的仪表屏幕字典也写入同一 URL 作为 `initialURL` | 实车验证通过（URL 未变；initialURL 为 V84 新增） |
| 地图缩放（V62 方案） | 向手机申请 `960×720 @ 210×158 mm`（WH/V75 为 `165×124 mm`，均保持与 `640×480@110×83mm` 相同的物理像素密度），在 `display.c` 做 3×3→2×2 面积加权缩回 `640×480` **满铺** | 缩放在实车通过；`210×158 mm` 物理尺寸为 V84 起的微调，离线验证 |
| 转向卡 / ETA 卡 | **原生手机绘制卡**，不画自绘遮罩黑卡；`safeArea = {258, 54, 444, 570}`（WH/V75 为 `{252, 54, 456, 560}`；映射到 640×480 层约为 `x=172..468, y=36..416`）紧贴仪表上黑框下方、避开仪表弧圈 | 定位与深色在 WH/V75 实车通过；V84 起的 `safeArea` 微调为离线验证 |
| 原生卡深色 | cluster 字典写 `uiAppearanceMode=0 / mapAppearanceMode=0`（底图跟随自动日夜），并针对仪表 UUID 发 `setNightMode` + `/info` `nightMode=true` | 实车呈深黑蓝/深海军蓝卡（用户明确认可：“深蓝色也看着很黑，不一定要纯黑”） |
| 首帧 UI 重发 | 收到首帧地图图像后发 `showUI` + `updateViewArea`，最多再以 1.2s 间隔重发 2 次（共 ≤3 次）后停手，不抢用户的全览/缩放点击 | 实车验证通过 |
| **方向盘播放/暂停键** | **V89 双路径方案**：FDB 原生按键通道（DiPO `UserInput::notifyKeyEvent`, VA `0x37828`）100% 透传原厂 `key_orig`；App 窗口 Qt `eventFilter` 只接 Play/Pause 媒体键（`0x01000080/0x01000085/0x01000086`）→ 非阻塞邮箱计数 → DiPO 进程内常驻 worker 线程用原生 `dipo_notify_ui_button_state`（RVA `0x72F44`）发 `button=4` 的按下/松开一对（间隔 40ms），带 300ms FDB 去重 / 120ms 防抖 / 会话门禁 | **离线 25 项机器码/闭环/VBF 校验全部通过**（`real_car_verified=false`，仓库未把该修复标为实车长时 soak 通过）；详细原理与失败史见 [docs/steering-media-keys.md](docs/steering-media-keys.md) |
| 手机门槛 | 高德 CarPlay 仪表原生场景需 **iPhone 12 及以上 + iOS 17.4 及以上**（且高德 App 最新）。实测同包：iPhone 11 只出蓝水滴“位置图”，换 iPhone 17 Air 立刻进入高德仪表导航（红路线+终点“终”+顶部转向卡） | 实车对照验证（`IMG_5020` vs `IMG_5021`，见 `docs/assets/calibration/`） |
| 兼容 BuildID | **仅 `DiPO.exe` 代码校验和 `0x4971FD1F`（IHU 3.2）完整支持仪表地图**。`0F5D5C05` 在本分支 `places.ui=0`（主动禁用仪表地图）；`D9E75D0D`（IHU 3.0）`CODE_30.map=0` | **IHU 3.0 本分支未支持，切勿在 IHU 3.0 上刷入期望仪表地图** |

### 版本演进一句话版（为什么 main 是 V89）

- `WH/V75` 是用户实车确认“其他都完美”的版本，仅余方向盘播放/暂停间歇失灵。
- `WI/V76`（`UserInput` hook + `dipo_notify_ui_button_state`）、`WJ/V77`（新会话清零 held）、`WK/V78`（改发 `"Virtual Consumer Buttons"` HID）在实车上**均未解决**（WK 完全按不动）；`WL/V79` 试图移植 U10 自定义 Media HID 描述符，**未装车验证**，仅归档在 `archive/versions`。
- `WO/V82`（Qt 媒体键 → DiPO 共享 UI_FUNCDB 队列）与 `WQ/V84`（`safeArea`/物理尺寸微调、`/info initialURL`）继续迭代；`WS/V86`（Qt eventFilter → 邮箱 → DiPO 线程直发原生 button 4）验证了发送通道；`WT/V87`（`0x37828` trampoline + 600ms Tap）与 `WU/V88`（按下/松开透传原厂 + 仅补发孤立 release）继续收敛；**`WV/V89` 定稿为双路径方案**：FDB 原样透传原厂，Qt 媒体键由 DiPO 内 worker 成对补发，两条路径 300ms 去重。
- 完整复盘见 [docs/version-history.md](docs/version-history.md) 与 [docs/steering-media-keys.md](docs/steering-media-keys.md)。`main` 即 V89 核心；V80–V88 的自用版中间迭代未逐版归档，职责与差异以文档记录为准。

---

## 二、下载与安装（群友版）

### 1. 直接安装 Release 成品（推荐）

从本仓库 **GitHub Releases** 下载最新 **`v1.0.4-XL-V90-group`** 中的：

- `VoCaoCarplay_XL-V90_group_install_bundle.zip`（**推荐**：内含 VBF、`VBF_SHA256.txt`、中文《安装与回滚必读.txt》、《更新说明.txt》）
- `31667039XL.vbf`（安装包，`part = 31667039XL`；裸刷请自备回滚包）
- `SHA256SUMS.txt`（校验哈希）

**VBF 构建核验记录（仓库代码离线可复现）：**

- 源码：自用版 V89（`WV/V89`）核心原样 + 群友 App（`shell.cpp` 含 V89 的 Play/Pause `eventFilter`，与自用版仅注释差异）；由 `python tools/build_group.py --suffix XL --num 90 --release` 全新编译生成。
- `31667039XL.vbf`：**710,514 字节**，SHA256 `ac1def23798a8910f3edf34181c21383205fa0b0753ee9b30120a6c67f4a3ffe`
- `VoCaoCarplay_XL-V90_group_install_bundle.zip`：**693,916 字节**，SHA256 `3b3117d61ef36596e943b56f4ece5bca3a4f64b8b55174e056cac407d5a4d48f`
- `tools/build_group.py --release` 自动校验全部通过：VBF 头 `sw_part_number="31667039"` / `sw_version="XL"`、`ihu/vbf.py check()`、解包 17 个 App 文件与 `app/build/pkg` 逐字节一致、EXE 品牌/PE 导入审计（仅 `COREDLL.dll` + `Qt5*`）、Manifest（`ApplicationName="VoCao Carplay"`、`ViewProcessName="VoCaoCarplayXL.exe"`、`ApplicationVersion=90`、`BuildVersion="v1.0.4-XL-V90"`、无 `ServiceProcessName`）、QML 免责声明、JL 图标与 `vocao_logo.png`、无 `brand_logo.png`。

> 旧版 `v1.0.4-WH-V75-group` 仍保留在 Releases 供回滚对照：
> `VoCaoCar_v1.0.4-WH-V75.vbf`（708,575 字节，SHA256 `d821e1b8ee4a35d14e8922526723abad7d5e1348cc7f920dd9c2432a70cc2245`）；
> `VoCaoCarplay_WH-V75_group_install_bundle.zip`（SHA256 `6485d3f4daf0344a21ad3b300ecfe1d399de76ff4b0c1ae9ccd471014bab1ddd`）。

### 2. 车机前提条件（必查，少一项仪表地图就出不来）

1. **车机设置打开地图显示**：
   `设置 → 我的车 → 显示 → 驾驶员显示屏信息 → 显示地图`
   （英文对应：`Settings / My Car / Displays / Driver Display Information / Show Map`）。
2. **手机满足高德门槛**：高德原生仪表导航实测需 iPhone 12+、iOS 17.4+、高德最新版。
3. **纯有线、不引蓝牙链路**：用数据线连接 iPhone；本版本不为导航元数据引入蓝牙，也不走 iPod 音频路径。
4. **严格区分插 U 盘与插手机**：
   - **刷 VBF 时**：CarPlay 连接状态下插 U 盘会报 CarPlay 错误。**拔下 iPhone，只插 U 盘**按车机正常路径安装 VBF。
   - **正常使用时**：插 iPhone 连 CarPlay，**不要同时插 U 盘**（本版本按既定设计不写导出运行日志，不靠 U 盘抓日志）。
5. **版本字母不能重刷**：Sensus 跳过已装过的 `part + 两位字母`（如 `31667039WH`）。换包必须递增两位字母，以**车上当前已装字母**为准，不能看桌面有没有旧文件名来决定。
   - 上一个群友 Release 是 `WH`，本次为 `XL`；若你车上已装过更高的字母（例如 `XM` 或 `ZZ` 之前的更高位），请用仓库源码指定更高字母重打包（见第三节）。
6. **VBF 升级默认保留 App `data/` 目录**：`ihu/vbf.py` 写入 `Keeps \HDD3\Qt\... data in place.`。若之前触发过 `map.c` 自动关图的 `key-bad` 标记或保存了左下开关状态，升级后仍在，需要按安装指南清理对应 App 数据（详见 [docs/build-install-rollback.md](docs/build-install-rollback.md)）。

### 3. 最短回滚

- 实车遇到卡死/异常：先按**物理 Home** 回车机桌面，拔插 iPhone 数据线或重启 IHU（长按音量/电源键按原厂方式）。
- 回滚到已知稳定包：车上已装过旧字母会跳过安装，回滚同样需递增两位字母重打包旧源码，**不要**试图改文件名绕过 `sw_version`（步骤见 [docs/build-install-rollback.md](docs/build-install-rollback.md) 第 4 节）。

---

## 三、自己编译与验证

需要 Python 3.12+，依赖 `ziglang==0.17.1`、`pillow`（单元测试另需 `unicorn>=2`，页面测试需 `PySide6`）：

```bash
pip install ziglang==0.17.1 pillow "unicorn>=2" PySide6

# 1. 仓库一致性/隐私红线自检（版本同步、群友品牌、无车机固件、无本机路径）
python tools/verify_repo.py

# 2. 原样构建当前仓库默认版本（XL-V90，群友件号 31667039），并在内存中逐字节回读比对
python tools/build_group.py

# 3. 改代码后要刷上车：递增版本字母/编号（一次同步 app.conf 与 main.qml 的全部版本字段）
python tools/build_group.py --suffix XM --num 91

# 4. 发布打包：额外在 app/build/release/ 生成裸 VBF、中文安装包 ZIP（含 VBF/SHA256/安装与回滚必读/更新说明）与 SHA256SUMS.txt
python tools/build_group.py --suffix XL --num 90 --release

# 5. 官方上游测试（测的是 example/ 默认 App，CI 与 main 的 C 核心共用）
python build.py
python build.py --fake30
python tests/test_unit.py
python tests/test_page.py       # Windows 本机若报 Qt 字体目录警告：设 QT_QPA_FONTDIR=C:\Windows\Fonts
```

`tools/build_group.py` 在构建后会强制校验：VBF 头 `sw_part_number`/`sw_version`、`ihu/vbf.py check()`、解包内容与 `app/build/pkg` 逐字节一致、`licenses/` 许可证齐全、EXE 不含旧版/自用版字符串且只导入 `COREDLL.dll`+`Qt5*`、Manifest 的群友品牌字段、QML 免责声明、JL 图标。任何一项不通过都会非零退出，不会产出可上传的 Release 文件。

关于 `test_speed.py` 与 `test_graph30.py` 在本分支的已知差异（**未改 `speed.json` 阈值作弊**，CI 中如实标为 advisory 并保留日志）：
见 [docs/testing-and-verification.md](docs/testing-and-verification.md)。

---

## 四、目录与完整资料地图

| 位置 | 内容 |
|---|---|
| `core/` | CarPlay 核心（C 源码，ARM Thumb 编译后在车机运行）。`into.c`/`inside.c` 负责仪表 111 流注入、读取与（V89 起）播放/暂停媒体键双路径；`map.c`/`map_video.c`/`display.c` 负责地图解码缩放与上屏；`pinch.c` 负责双指缩放触摸合成 |
| `app/` | **群友版 App 源码**：`main.qml`（极简 UI、左下仪表地图开关、免责声明）、`shell.cpp`（物理 Home 锁存、防拉回状态机、V89 Play/Pause Qt `eventFilter`）、`app.conf`（part `31667039XL`） |
| `tools/` | `build_group.py`（版本号全同步 + 打包 + VBF 回读/品牌审计 + `--release` 发布物生成）、`verify_repo.py`（隐私/二进制/品牌红线） |
| `docs/` | **中文核心文档**：架构、逐文件注释、逆向手册、CarPlay/111 协议、地图缩放与卡片、Home 锁存、方向盘按键专题、上游与许可证、构建安装回滚、踩坑总表、版本史、测试报告 |
| `docs/assets/` | 实车标定网格图、手机门槛对照实拍、历史自绘预览（明确标注“合成预览/已否决”，绝不当真车证据） |
| `notes/` | 原始开发笔记（版本账本、路由证据、上游交叉 grep）、55 份哈希/manifest 回执、桌面各历史版本安装说明原稿、UI Ver25 验证资料（已脱敏本机路径） |
| `research/` | **逆向与证伪一手资料**：`Lysview_111路线对照与证伪备份` 全套、`UH alt111` 独立路线源码快照与根因说明、Unicorn PE 加载与 RTSP/流证伪脚本及原始 `.log/.json`、190 个逆向/标定脚本与 15 个 C++ 主机测试台源码 |
| `history/` | WH 开发过程中留下的 7 份 `test_v*.py` 临时调试副本与 `core/` 旧代码备份（与主线 `tests/`、`core/` 隔离，不参与编译/CI） |
| `CHANGELOG.md` | 面向使用者的版本更新记录（含每个 Release 的文件与 SHA256） |
| **Git 分支 `archive/versions`** | **历史版本源码快照**：早期 UQ/UR… 到 VF–WL（含 V32、V40、V62、V75、V76–V79 等关键节点）的 `core/` 与对应版本 App 源码 + 每个文件 SHA256 清单与实车结论索引，用 Git 增量去重存放，不占主线目录。V89（`WV`）即当前 `main`，不再重复归档 |

> 原始 `sensus_final` 工作目录超过 1.3 GB（含大量 `.o`、FFmpeg 编译树、`.nv12/.rgb` 原始帧）。为控制 Git 仓库体积并符合版权红线：
> 本仓库公开**全部源码文本、脚本、日志、JSON 回执与精选压缩标定图**；**不公开任何车机原厂二进制（`DiPO.exe`、`DipoClient.dll`、Qt/驱动 DLL）、编译产物 `.exe/.o/.pdb/.lib` 或固件包 VBF**（VBF 成品只作为 GitHub Release 附件提供，不进 git 历史）。
> 所有 `.py` 逆向脚本均已保留，拿到你自己车上的只读导出文件、把脚本中的 `<LOCAL_USER>` 路径改为本地目录即可复现分析。

---

## 五、文档导航（中文）

1. [架构总览与模块边界](docs/architecture.md) — 进程模型、`DiPO.exe` 与 App 的分工、内存布局、数据流。
2. [代码注释与关键函数逐文件导览](docs/code-annotations.md) — `inside.c` 自包含约束、`HERE` 段、`HOOK` trampoline、首帧重发、`map.c` 限流、V62 缩放数学。
3. [逆向工程手册](docs/reverse-engineering.md) — BuildID FNV 校验、`DipoClient.dll` `CODE_32`/`SUM_32`、RVA 偏移总表、`0xA1630` 陷阱、Unicorn 分析方法。
4. [CarPlay 协议与 111 仪表流](docs/carplay-protocol-and-111.md) — `/info` `displays` 注入、SETUP 拦截、ChaCha20/AES 解密、`forceKeyFrame` 的 `uuid` 位置事故、iAP2 RGI ≠ 111 视频。
5. [仪表地图缩放与原生深色卡](docs/cluster-map-and-cards.md) — `960×720` 几何、`safeArea` 坐标（含 V84 微调）、日夜与深色卡关系、为何不做自绘黑卡。
6. [群友 UI 与物理 Home 锁存](docs/app-ui-and-home-latch.md) — `shell.cpp` 状态机、双通知 `3->3`、安全区布局、Qt5.1 手写 meta-object 原因。
7. [方向盘播放/暂停键专题](docs/steering-media-keys.md) — 真车链路、WI–WK 失败复盘、WL 断层、**WS→WV/V89 最终双路径方案与离线验证**。
8. [上游来源、借鉴层级与许可证边界](docs/upstreams-and-licenses.md) — GPLv2 主线 vs GPLv3 U10 为什么不能整段混编；各上游抄了哪一层。
9. [构建、打包、安装与回滚指南](docs/build-install-rollback.md) — 版本递增规则、`build.py` / `build_group.py` 参数、`--release` 发布物、VBF 结构、U 盘铁律。
10. [坑与陷阱总表](docs/troubleshooting-and-pitfalls.md) — 50+ 条实车/协议/逆向/打包/UI/许可证坑及正确做法。
11. [版本演化史与实车结论矩阵](docs/version-history.md) — 哪些版本稳定、哪些卡死重启、哪些拒绝连接，V75→V89 按键修复演进与 `archive/versions` 快照索引。
12. [测试说明与本次离线验证报告](docs/testing-and-verification.md) — 测试替身能证明什么、不能证明什么；本次构建/测试真实结果。
13. [许可证说明与边界](docs/license-and-boundaries.md) — 关于界面里“严禁转卖”文案与 GPLv2 第 6 条关系的明确法律边界说明。
14. [贡献指南](docs/contributing.md) — 改动范围纪律、最小复现、实车验证要求。
15. [更新记录 CHANGELOG](CHANGELOG.md) — 每个 Release 的变更摘要与 SHA256。

---

## 六、许可证与免责声明

- 本仓库原创与基于 Sensus-CarPlay-Core 修改的核心代码以 **GNU General Public License v2.0** 发布（见 `LICENSE` 与 `NOTICE.txt`）；上游部分代码为 GPLv2-only 或经作者授权 GPLv2，**严禁将 GPLv3-only（或 GPLv3-or-later 限制下游再许可）的代码直接并入本 GPLv2-only 二进制发行版**。详细边界见 [docs/upstreams-and-licenses.md](docs/upstreams-and-licenses.md) 与 [docs/license-and-boundaries.md](docs/license-and-boundaries.md)。
- FFmpeg 部分按 **LGPLv2.1**；OpenIHU 按 **MIT**（见各自 `LICENSE`/`COPYING` 文件）。
- **与沃尔沃汽车公司、Apple、高德均无官方关系**。本软件通过内存方式与原厂 `DiPO.exe` 交互（不写磁盘上的原厂 `DiPO.exe`），但仍属于非官方逆向工程修改。
- **风险自担**：车机刷写、非原厂代码注入存在导致黑屏、重启、CarPlay 断连甚至需要回滚/刷机的风险。请务必熟悉回滚方法，**驾驶时操作有风险，切勿边开车边调试**。本软件无任何明示或默示担保（GPLv2 第 11–12 条）。
- 启动页保留“开源免费软件 · 仅供交流”与风险自担说明；关于“严禁转卖”四字与 GPL 法律条款的关系，已在 [docs/license-and-boundaries.md](docs/license-and-boundaries.md) 中向所有使用者坦诚说明（代码本身依法按 GPLv2 授权）。
