# UH 首次包“数据无法读取”根因与改名修复说明（以此版为准）

## 结论
首版交付的 `Lysview_v0.6.2-uh.vbf`（SHA256 `dc1b477e6db357231992304c9e92a0bf370b4323c907f25d129cc3a367e67d85`，203092 B）**已作废、勿装**。
它沿用了车上正在运行的 UG 进程名 `LysviewUG.exe` / `LysviewBootUG.exe`：
- `LysviewBootUG.exe` 是 QtArbiter 常驻服务（`service/boot_qt.cpp` 主线程 `QCoreApplication::exec()` 不退出，即使 `boot.off` 让 `boot_run()` 返回）；
- 按 `vbf.py` 字母序打包时 `LysviewBootUG.exe` 排第 1 个写入；车机原厂 software download 覆盖正在运行的 exe 时失败，报 `"could not be read, check the USB memory"`（中文“数据无法读取”），排在后面的 `ManifestFile.ini` 与 `qml\main.qml` 完全不写盘（与 SPAppstore `docs/car-install.md:157-160` 实测记录一致，也符合本项目 `VBF版本后缀台账.md:28` “每版更换新 exe 文件名避免旧进程锁死”的既有规则）。
- 这也证明车里始终跑 `UG-V23` 不是 UH 逻辑问题，而是 UH 从未被写进磁盘。

## 修复后正式包（唯一推荐装车文件）
- 文件名：`31667039UH.vbf`（纯英文名，符合台账统一命名 `31667039<XX>.vbf`）
- 路径①（桌面交付夹）：`<LOCAL_USER>\Desktop\UH_Ver24\31667039UH.vbf`
- 大小：**203089** 字节
- SHA-256：`a3877744a541d1779eddd9e5511726291117823fab3f73ada0864fc679e67456`
- 生成/落盘时间：`2026-12-29 00:05:18.333`
- VBF 头：`sw_part_number="31667039"`、`sw_version="UH"`（车上仍是 `UG`，UH 未写盘成功，按台账“未装上不跳号、紧接下一顺位”规则继续用 `UH`）
- 清单（UTF-16LE）：`ApplicationVersion = 24`、`ViewProcessName = "LysviewUH.exe"`、`ServiceProcessName1 = "LysviewBootUH.exe"`、`BuildVersion = "v0.6.2-uh"`
- Alive 互斥事件：`main.cpp` 与 `boot.c` 同步改为 `LysviewUH_Alive`（二进制实测含 `LysviewUH_Alive` 且不含 `LysviewUG_Alive`）
- 包内 **完全不含** `LysviewUG.exe` / `LysviewBootUG.exe`（旧 UG 文件留在磁盘但不再被新 Manifest 引用，新 EXE 均为磁盘上不存在的新文件名，安装时不存在覆盖运行中 exe 的锁冲突；其余文件均为非内存映射锁定的数据/QML/图片/ini）
- `data\boot.off` 保留（自启关闭）；Volvo 铁标 Logo；无 5 行群友免责文字；无运行日志/诊断导出/三指手势。

## 本次验证结果（全绿）
- `build.py usb UH` 退出码 0，构建后 1.5s 两次哈希一致，无后台写入。
- 最终交付文件 `31667039UH.vbf` 独立 `vbf.check()` + 解包断言全过（共 21 个解包文件 = 18 app + 1 data placeholder + 2 图标；全部 CRC16/CRC32/偏移校验通过；两个 EXE 均为 PE32 ARM Thumb-2 `0x1c2`）。
- 离线套件：`test_host_logic.py`、`test_boot_exec.py`、`test_core_suite.py`、`test_stub_unicorn.py`、`test_paint111_pixels.py` 全部退出码 0。
- 111 真机 DLL Unicorn 端到端 S1–S9（显式只跑 1–9，不含 S10/S11）全过，报告：`03_测试与证伪证据\e2e_s1_s9_uh_renamed.json`（`all_passed=true`）。

## 装车与回滚要点
- 安装：U 盘根目录只放这一个 `31667039UH.vbf`（FAT32，移走其它所有 `.vbf` 及隐藏 `._*.vbf`），在车机原生桌面下插 U 盘走软件下载/安装。
- **装完后务必重启一次车机（IHU 断电重启）再手动点 Lysview 图标**：让 QtArbiter 重新读取新 `ManifestFile.ini`，释放并停掉内存里旧 `LysviewUG.exe` / `LysviewBootUG.exe` 进程。
- 成功标志：面板右上角 **`UH-V24`**，按钮为 `111独立流·不改仪表设置` / `自启已关闭（手动启动）`，下方有 `111读数①②③` 卡片，`读数③` 末尾为 `111画=`（不再是 `裁剪=`）。
- 日常使用：手动点开 Lysview 看到 `UH-V24` 后，点面板 `"退回车机界面"` 回原生桌面，再手动点开原生 `CarPlay` 地图；此时中控不走 Lysview 小窗（不会出现“较小画面”提示和灰边）。倒车/来电让位保留未动；`user_paused_dim` 恒为 0（`plane_user_pause()` 全工程无调用点），退回车机界面不会把 111 卡在让位。
- 回滚：在面板点 `"退回车机界面"` 或物理 Home（倒车/来电本身即 YIELD 让位）；如需彻底回到 UG，卸载 `Lysview`（`PackageID=0x000000B9`）或重装原厂卸载/商店原版即可（所有补丁只在 `DiPO.exe` 运行内存，不改磁盘原厂 DLL/EXE；本包自启关闭，重启车机后旧内存补丁自然清零）。不要点 `"只读提取 CarPlay 组件到 U 盘"` 旧按钮。
