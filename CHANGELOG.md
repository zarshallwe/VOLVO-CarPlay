# 更新记录（CHANGELOG）

> 每个条目对应一个 GitHub Release / git tag；预构建 VBF 与安装包 ZIP 只作为 Release 附件提供，不进 git 历史。

---

## `v1.0.4-XL-V90-group` — 2027-01-02

**群友版 VoCao Carplay `XL/V90`：基于作者自用版 `V89`（`WV/V89`）核心移植，并合入方向盘播放/暂停键修复与新的发布打包流程。**

### 1. 核心变化（相对上一版 `v1.0.4-WH-V75-group`）

- **方向盘“播放/暂停”键修复（最终 V89 双路径方案）** — `core/into.c`、`core/inside.c`、`core/inside.h`、`app/shell.cpp`
  - FDB 原生按键通道（DiPO `UserInput::notifyKeyEvent`，VA `0x37828`）改为 **100% 透传原厂 `key_orig`**：不拦截、不吞键，Next/Prev/Siri 等按键完全不变；
  - App 窗口 Qt `eventFilter` 只处理媒体键 `Play 0x01000080` / `Pause 0x01000085` / `TogglePlayPause 0x01000086`：忽略 `autoRepeat`，`KeyPress` 生效一次，孤立 `KeyRelease` 也生效一次，其余按键/非按键事件一律原样放行；
  - Qt 线程只**非阻塞**递增 DiPO 内存中的邮箱计数 `key_qt_seq`（`carplay_pp_tap()`）；DiPO 进程内常驻 worker 线程（`inside_key_worker`，5ms 轮询）经 DipoClient 原生 `dipo_notify_ui_button_state`（RVA `0x72F44`）发出 `button=4` 的按下/松开一对，中间间隔 40ms；
  - 去重与保护：FDB 路径刚发过 300ms 内丢弃 Qt 重复、Qt 连发 120ms 防抖、DipoClient 会话门禁（`client+0x68==2`、`+4`、`+0x34`）不满足时安全丢弃、入队失败重试（down 5 次 / up 20 次，每次间隔 10ms）；
  - `INSIDE_MAGIC` 升至 `0x50414D41`（`sizeof(inside)=2292`，`key_qt_seq` 偏移 2268）；`DOES` 表新增 `Sleep`（`coredll.dll`）。
  - 离线验证（自用版 V89 发布的 `verify_wv.py` / `verify_wv.log`）：25 项机器码、Unicorn 闭环与 VBF 校验全部通过，含 T1–T14、R1–R2、C1–C5、D0（含 200 次闭环按压、5 小时+ 模拟无衰减、其他按键 0 误发）。**仓库如实标注 `real_car_verified=false`（待实车长时 soak）**，不把它写成“实车验收通过”。
- **仪表地图参数同步到 V89** — `core/map.c`
  - 物理尺寸：`960×720 @ 210×158 mm`（WH/V75 为 `165×124 mm`），`display.c` 仍按 3×3→2×2 缩回 640×480 满铺；
  - `safeArea = {258, 54, 444, 570}`（WH/V75 为 `{252, 54, 456, 560}`），映射到 640×480 层约 `x=172..468, y=36..416`；
  - `/info` 的仪表屏幕字典新增 `initialURL` = 与 `showUI` 相同的仪表 URL（V84 起）。
  - 原生深色转向卡（`nightMode` + `setNightMode`，仅仪表 UUID）、底图自动日夜、首帧 UI 最多 3 次重发保持不变。
- **发布打包流程重写** — `tools/build_group.py`、`tools/verify_repo.py`
  - `--suffix <XX> --num <N>`：一次同步 `app.conf` 的 `ViewProcess` / `Version` / `VersionName` / `PartNumber=31667039XX` 与 `app/qml/main.qml` 的 `appVersion` / `verText`；
  - 构建后自动校验：VBF 头 `sw_part_number` / `sw_version`、`ihu/vbf.py check()`、解包与 `app/build/pkg` 逐字节比对、许可证文件、EXE 品牌字符串与 PE 导入审计、Manifest（`ApplicationName="VoCao Carplay"`、`ViewProcessName`、`ApplicationVersion`、`BuildVersion`、无 `ServiceProcessName`）、QML 免责声明、JL 图标与 `vocao_logo.png`、禁止 `brand_logo.png`；
  - 新增 `--release`：在 `app/build/release/` 生成 `31667039<XX>.vbf`、`VoCaoCarplay_<XX>-V<N>_group_install_bundle.zip`（内含 VBF、`VBF_SHA256.txt`、`安装与回滚必读.txt`、`更新说明.txt`）与 `SHA256SUMS.txt`，并回读校验 ZIP 与哈希。
- **文档**：README、`docs/version-history.md`、`docs/steering-media-keys.md`、`docs/build-install-rollback.md`、`docs/cluster-map-and-cards.md`、`docs/testing-and-verification.md`、`app/README.md` 已按 V89 基线更新，并新增本 `CHANGELOG.md`。

### 2. 品牌与代码同源核对

- `core/` 与自用版 V89 的 `core/` 逐文件 SHA256 相同；
- `app/shell.cpp` 与自用版 V89 的 `shell.cpp` 行数相同（479 行），仅有 4 行注释文案不同；
- 编译产物对比：群友包 `VoCaoCarplayXL.exe` 与自用版 `CarPlayWV.exe` 的 `.text` 段（733,184 字节）仅 131 字节不同（均为字符串地址偏移），V89 按键修复的关键函数 `inside_key_worker`、`inside_on_key`、`ViewShell::eventFilter`、`carplay_pp_tap` 在相同 VA 逐字节一致；
- 群友包内仅含群友品牌：`VoCao Carplay`、`JL` 商店图标、`VoCao` 车标、开源免费与风险免责声明；不含 `brand_logo.png` 与自用版界面/安装包。

### 3. 文件与 SHA256

| 文件 | 大小（字节） | SHA256 |
|---|---:|---|
| `31667039XL.vbf` | 710,514 | `ac1def23798a8910f3edf34181c21383205fa0b0753ee9b30120a6c67f4a3ffe` |
| `VoCaoCarplay_XL-V90_group_install_bundle.zip` | 693,916 | `3b3117d61ef36596e943b56f4ece5bca3a4f64b8b55174e056cac407d5a4d48f` |
| `SHA256SUMS.txt` | 192 | （内容即上面两行哈希清单） |

包内主程序：`VoCaoCarplayXL.exe`（884,736 字节，SHA256 `06d119ae2355e698bee38e61aee42ccc613f0e141684b2a32e672954e78bbf60`）。

### 4. 已知边界

- 仪表地图仅面向 `DiPO.exe` 校验和 `0x4971FD1F`（IHU 3.2）；IHU 3.0 / `0F5D5C05` 不支持仪表地图；
- 高德 CarPlay 仪表原生导航需 iPhone 12+ 且 iOS 17.4+，iPhone 11 只出蓝水滴位置图；
- VBF 升级保留 App `data/` 目录，旧的 `key-bad` 标记或开关状态可能延续；
- 刷机前请确保已有可回滚方案（见 `docs/build-install-rollback.md`）。

---

## `v1.0.4-WH-V75-group` — 2026-12-31

首个群友开源版：`main` = `WH/V75` 群友核心 + 群友 App，`archive/versions` 归档早期源码快照。

| 文件 | 大小（字节） | SHA256 |
|---|---:|---|
| `VoCaoCar_v1.0.4-WH-V75.vbf` | 708,575 | `d821e1b8ee4a35d14e8922526723abad7d5e1348cc7f920dd9c2432a70cc2245` |
| `VoCaoCarplay_WH-V75_group_install_bundle.zip` | 689,932 | `6485d3f4daf0344a21ad3b300ecfe1d399de76ff4b0c1ae9ccd471014bab1ddd` |

- 特性：高德仪表原生地图 + V62 缩放 + 原生深色转向卡 + 点 Logo 进全屏 / 物理 Home 锁存；README 当时描述为“方向盘播放/暂停偶发失灵仍存在”。
- 已知失败实验只归档在 `archive/versions`：WI/V76、WJ/V77、WK/V78 实车失败；WL/V79 未装车验证。
