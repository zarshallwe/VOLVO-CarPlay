# 构建、U 盘安装、回滚与版本号规范

> **适用对象**：沃尔沃 Sensus 车机（本分支主要在 **2019 V90CC T5 / IHU 3.2、纯有线 CarPlay** 上实测；IHU 3.0 主屏路径在源码中保留但**本分支不支持 IHU 3.0 仪表地图**）。
> 当前仓库默认版本：**群友版 `XL/V90`**（核心基线 = 自用版 `V89`，VBF 头部 `sw_part_number="31667039"`、`sw_version="XL"`）。

---

## 1. 刷机前必须知道的 4 条铁律（血泪教训）

1. **CarPlay 连着苹果手机时，绝对不要插 U 盘刷机！**
   - 车机/协议栈在 CarPlay 会话中插入 U 盘会直接报错、导致全屏 CarPlay 异常退出或“无法读取”。
   - 正确做法二选一：
     - **刷 VBF 时**：拔掉 iPhone 数据线，只插装有 VBF 的 U 盘；
     - **日常用 CarPlay 时**：插苹果手机，拔掉 U 盘。
2. **Sensus 会跳过“已经安装过的 `sw_part_number` + `sw_version`（件号 8 位 + 两位字母）”的 VBF。**
   - 例如车上已经装过 `31667039XL`，你再拿同一个 `XL` 包去刷，进度条可能一闪而过或直接跳过，系统并没有重新写入。
   - **只改 zip 文件名或 U 盘里的 `.vbf` 文件名没有用！** 真正起决定作用的是 VBF 头部的 `sw_part_number`（如 `31667039`）和 `sw_version`（如 `XL`）字段。
   - **换包必须换两位字母后缀**（如 `XL` → `XM` → `XN`...），而且以**你车上当前已装的字母**为准（取字母序上界），不是看电脑桌面上最后一个文件名。历史发布已占用到 `XJ`，建议新包一律先查自己的台账。
3. **VBF 升级默认保留 App 的 `data/` 目录（这是双刃剑）。**
   - `ihu/vbf.py` 在打包时在数据区放入 `placeholder.txt`，安装升级时保留 App 的持久化数据 `data/` 不被清空（注释原文：`Keeps ... data in place.`）。
   - 好处：左下角仪表地图开关状态保留；坏处：如果之前某次测试触发过 `map.c` 自动关图的 `key-bad` 标记，升级新包后 `key-bad` 可能**还在**（表现：刷完还是不出仪表地图，直到在车机界面上重新打开仪表地图开关或清除 `data`）。详见 `troubleshooting-and-pitfalls.md`。
4. **本分支按既定设计不写可导出的运行日志，也没有 U 盘导出日志按钮。**
   - 排障靠：① 屏显状态读数/右上角版本小字；② U 盘取证模式（仅插 U 盘抓文件，不插手机）；③ 先拿上一版 Release 做对照回滚，确认是不是本次修改引入的回归。

---

## 2. 官方 Release 直接安装（无需编译）

从仓库 **Releases** 页面下载最新群友版安装包（当前为 `v1.0.4-XL-V90-group`）：

1. 下载 `VoCaoCarplay_XL-V90_group_install_bundle.zip`（内含 VBF + `VBF_SHA256.txt` + 《安装与回滚必读.txt》 + 《更新说明.txt》）或单独的 `31667039XL.vbf` 并解压。
2. 核对 `SHA256SUMS.txt`：
   - `31667039XL.vbf`：710,514 字节，SHA256 `ac1def23798a8910f3edf34181c21383205fa0b0753ee9b30120a6c67f4a3ffe`
   - `VoCaoCarplay_XL-V90_group_install_bundle.zip`：693,916 字节，SHA256 `3b3117d61ef36596e943b56f4ece5bca3a4f64b8b55174e056cac407d5a4d48f`
   - Windows PowerShell：`Get-FileHash .\31667039XL.vbf -Algorithm SHA256`
3. 准备一个格式化为车机可识别格式（通常 FAT32 / exFAT，车机说明书要求）的干净 U 盘：
   - 把 `31667039XL.vbf` 放到 U 盘**根目录**（不要套多层文件夹；文件名保留 `.vbf` 扩展名即可，车机识别以 VBF 头为准）。
4. **确保苹果手机数据线已拔掉**（车机不在 CarPlay 连接状态）。
5. 车辆通电（建议挂 P 档、保持点火通电或发动机运转防止刷机中途断电），插入 U 盘，按车机弹出的软件更新提示操作，或进入 **设置 → 软件更新（Software Update）** 选择 U 盘中的 VBF。
6. 安装过程中不要断电、不要拔出 U 盘。安装完成后按提示重启车机或等待 HMI 重启完成。
7. 重启后进应用列表找到 **`VoCao Carplay`**（JL 图标），点击图标打开 App：
   - 左下角小圆图标（`map_on.png` / `map_off.png`）：仪表地图开关，先确认是开启状态；
   - 点页面中央的 **VoCao** Logo：握手并进入全屏 CarPlay（物理 Home 退出后不会自动拉回，再点 App 图标回到 Logo 页后点 Logo 即可）。

### 已装过同字母后缀怎么办？

- 如果车上装的是 `31667039XL`（当前群友版 XL/V90），不需要重复刷。
- 如果车上装的是上一个群友版 `WH/V75`，`XL` 字母更高，可直接按第 2 节刷入 `XL`（无需卸载）。
- 如果你拿的是自己改过的代码想刷上车，必须递增后缀（见第 3 节）。

---

## 3. 从源码构建群友版 VBF（Windows）

### 3.1 环境依赖

- Python **3.12**（或 3.11+）；
- 依赖包（推荐在独立 venv 中安装）：
  ```powershell
  python -m venv .venv
  .venv\Scripts\activate
  python -m pip install --upgrade pip
  pip install ziglang==0.17.1 pillow "unicorn>=2" PySide6
  ```
  - `ziglang==0.17.1`：C 交叉编译器（编译 ARM Thumb 核心代码）；版本尽量保持 `0.17.1`，其它版本编译产物行为可能有差异；
  - `pillow`：图标/资源处理与 `build_group.py` 的 VBF 回读校验；
  - `unicorn`：离线 ARM 模拟测试用（仅构建不跑测试可不装）；
  - `PySide6`：运行 `test_page.py` 做 QML 页面仿真测试用（仅构建 VBF 可不装）。
- 不需要本机 Visual Studio，也不需要 Docker。

### 3.2 标准构建命令（在仓库根目录执行）

`tools/build_group.py` 会自动完成：同步版本号（`app.conf` 与 `main.qml`）→ 交叉编译核心与 App → 生成 VBF → 内存中 `check()` 校验头和校验和 → 解包逐字节比对包内每个文件 → 校验 `licenses/` 许可证文件齐备 → EXE 品牌/PE 导入审计 → Manifest / QML 免责声明 / 图标校验。

```powershell
# 0) 仓库一致性/隐私红线自检（不构造产物，出错即非零退出）
python tools/verify_repo.py

# 1) 原样构建当前仓库默认版本（XL-V90，群友件号 31667039）
python tools/build_group.py

# 2) 改代码后要刷上车：递增两位字母后缀与版本号，一次改齐所有位置
python tools/build_group.py --suffix XM --num 91

# 3) 发布打包：额外在 app/build/release/ 生成可上传 GitHub Release 的三个文件
python tools/build_group.py --suffix XL --num 90 --release
```

`--release` 生成的 `app/build/release/` 内容：

| 文件 | 说明 |
|---|---|
| `31667039<XX>.vbf` | 裸安装包（与 `app/build/usb/VoCaoCar_v1.0.4-<XX>-V<N>.vbf` 同内容） |
| `VoCaoCarplay_<XX>-V<N>_group_install_bundle.zip` | 群友安装包：内含 `31667039<XX>.vbf`、`VBF_SHA256.txt`、`安装与回滚必读.txt`、`更新说明.txt`（中文，来自 `build_group.py` 内置模板） |
| `SHA256SUMS.txt` | 上述两个文件的 SHA256 清单 |

> 预构建 VBF / ZIP **不要提交进 git 历史**，只上传到 GitHub Release 附件（`.gitignore` 已忽略 `app/build/`）。

### 3.3 为什么不能手工只改文件名或只改 `app.conf`？

因为版本标识分散在 **5 个必须一致的位置**，错一个就会出现“车机跳过安装”或“屏上小字对不上包”：

| 位置 | 示例（XM/V91） | 校验者 |
|---|---|---|
| VBF 头部 `sw_version`（命令行参数） | `XM` | `build_group.py` 传给 `build.py` 的参数 |
| `app/app.conf` 的 `PartNumber` | `31667039XM` | 必须与 `31667039` + 当前后缀完全一致 |
| `app/app.conf` 的 `ViewProcess` | `VoCaoCarplayXM.exe` | 必须与后缀一致，否则车机启动错进程名 |
| `app/app.conf` 的 `Version` / `VersionName` | `91` / `1.0.4-XM-V91` | `verify_repo.py` 与 `build_group.py` 双重校验 |
| `app/qml/main.qml` 的 `appVersion`、`verText.text` | `"XM-V91"` / `"XM · V91"` | 同上（`build_group.py --suffix --num` 会一并写入） |

如果你**手动**改了 `app/app.conf` 的 `VersionName`，却忘了改 `main.qml` 的 `appVersion` 或 `ViewProcess`，直接运行 `python tools/verify_repo.py` 或 `tools/build_group.py` 会立刻报出全部不一致项（退出码 1），不会静默放行。

`build_group.py` 还会在打包后强制核对：VBF 头 `sw_part_number="31667039"` / `sw_version=<XX>`、解包 17 个 App 文件与 `app/build/pkg` 逐字节一致、EXE 只导入 `COREDLL.dll`+`Qt5*` 且不含 `WH-V75`/`WV-V89`/`CarPlayWV`/`CarPlay Ultra` 等旧版或自用版字符串（含 UTF-16LE）、`qml/vocao_logo.png` 存在且不得存在 `qml/brand_logo.png`、`icon.png`/`app_pane.png`/`mini.png`/`tile_icon.png` 均为合法 PNG、Manifest 的 `ApplicationName` 全部为 `"VoCao Carplay"` 且无 `ServiceProcessName`、QML 含三句免责声明。构建脚本打包时还会自动放入 `licenses/` 下的 GPL-2.0、LGPLv2.1、OpenIHU MIT、上游 NOTICE 文本——**GPL 合规必需，切勿删除**。

---

## 4. 回滚方案（出问题怎么退回稳定车机状态）

如果你刷了自编译版本后出现：方向盘失灵加重、全屏乱跳、仪表黑屏、触摸异常或死机重启，按下面顺序回滚：

### 情况 A：只是仪表地图不出/位置不对，但 CarPlay 主屏正常

1. 先检查 App 左下角仪表地图开关是否处于开启（`map_on.png`）；
2. 若开关打开了仍不出图：点一次开关关掉、再点一次打开，然后**完全退出 CarPlay（拔手机线或按物理 Home）并重新插手机连接**（触发重新走握手与 111 流协商）；
3. 检查手机与高德：
   - 高德 CarPlay 仪表**官方门槛是 iPhone 12 及以上 + iOS 17.4 及以上**，且高德 App 为最新版；
   - 本项目实测：**iPhone 11（即使 iOS 版本够）连接同一包，仪表只显示蓝水滴“位置”图不进入导航**；换 **iPhone 17 Air** 后同一包立即进入高德红色路线导航态（带转向卡与“终”字标）。这是手机端高德官方限制，**改车机代码无法让 iPhone 11 解锁高德原生 3D 仪表导航**。可用 iPhone 12/13（iOS 17.4+）替代，但最稳是 iPhone 12 以上。

### 情况 B：必须退回上一版车机安装包

因为 Sensus 跳过同后缀，回滚到“旧的 VBF 文件”时有两种可能：

1. **旧版本的两位字母后缀在车上没有被标记为“已装同版本跳过”**时，Sensus 通常允许装更早字母的 VBF（实测中退回早期字母版通常可装）。
2. **如果车机明确拒绝安装更早字母的 VBF（跳过或提示无需更新）**：
   - 把你想回滚到的**稳定源码基线**（例如 `git checkout v1.0.4-WH-V75-group` 或 `v1.0.4-XL-V90-group`）重新编译，但**指定一个车上从未装过的两位字母后缀**（例如 `--suffix XP --num 95`）。这样 VBF 内部的代码逻辑 100% 是目标基线，只是外层 `sw_version` 变成了未装过的字母，车机必定当作新版本正常刷入。
   - 示例（在稳定 tag 干净工作树上）：
     ```powershell
     python tools/build_group.py --suffix XP --num 95
     ```
     把生成的 `VoCaoCar_v1.0.4-XP-V95.vbf` 按第 2 节流程（**只插 U 盘不插手机**）刷入即可。

> 建议车主平时在电脑/网盘里常备一份**原厂/未改的稳定备份**与上一版 Release 包（`v1.0.4-WH-V75-group` 与 `v1.0.4-XL-V90-group`）。一旦出现实车不稳定回归，优先回退到实车确认稳定的版本，**不要在坏包上继续叠加新功能试图“负负得正”**（这是本项目多次踩坑换来的最高原则）。

---

## 5. 刷机后“车上必须观察的 3 个现象”（最小验收清单）

不要一刷上车就去跑高速或长时间测试，停车安全状态下先看这 3 件事：

1. **冷启动与点 Logo**：车辆冷启动/重启后打开 `VoCao Carplay`，是否落在 VoCao Logo 页、右上角小字是否为你刚刷的版本号（如 `XL · V90`）？点 Logo 后是否一次握手进入全屏 CarPlay（不卡死、不闪退）？连按物理 Home 是否干净退回车机主页且**10 秒内绝不自动拉回**？
2. **仪表地图与卡片**：手机插线连接 CarPlay 后（建议直接用 iPhone 12+ / iOS 17.4+ 测试），高德地图打开（未导航时看巡航底图，设目的地导航后看 3D 路线）：
   - 仪表盘是否出现地图画面且铺满无上下黑边、不被刘海区域挡住关键信息？
   - 原生转向卡是否紧贴在仪表上方黑框下沿、深色白字？退出导航后转向卡是否正常消失或恢复巡航态？
   - 高德与苹果地图各自显示各自的画面，不互相串图。
3. **方向盘媒体键（V89 方案，实车状态如实标注）**：按 10–50 次播放/暂停（短按、长按、高德播报中、倒车退出后、半屏切回全屏后都试），并检查 Next/Prev/Siri/音量键与原厂一致。
   - 离线 25 项验证通过，但仓库记录为 `real_car_verified=false`（待实车长时 soak）；若你刷后出现**按一次跳两次**或**完全无响应**，或比旧包明显更差，说明遇到了回归，按第 4 节回滚，并把现象（FDB 还是 Qt 路由、多少次中几次、是否有高德播报）反馈到 Issue。

---

## 6. 维护者发布流程（本次 XL/V90 实际使用）

1. 从干净工作树开始：`python tools/verify_repo.py` 必须通过；
2. 用目标后缀与编号执行 `python tools/build_group.py --suffix <XX> --num <N> --release`，确认退出码 0 并记录 `app/build/release/SHA256SUMS.txt`；
3. 更新 `CHANGELOG.md`、`README.md`、`docs/version-history.md`、`docs/steering-media-keys.md`、`docs/build-install-rollback.md`、`docs/cluster-map-and-cards.md`、`docs/testing-and-verification.md`、`app/README.md` 中的版本号、参数与哈希；
4. 提交源码到 `main`（**不含** `app/build/` 任何产物），打 tag `v1.0.4-<XX>-V<N>-group`；
5. 在 GitHub Releases 以该 tag 创建 Release，上传 `app/build/release/` 里的 `31667039<XX>.vbf`、`VoCaoCarplay_<XX>-V<N>_group_install_bundle.zip`、`SHA256SUMS.txt` 三个附件，Release 正文使用 `CHANGELOG.md` 对应条目；
6. 发布后公开核对：仓库 `main` 的 `app/app.conf` 与 `main.qml` 版本号、Release 附件大小与 SHA256 与本地一致。
