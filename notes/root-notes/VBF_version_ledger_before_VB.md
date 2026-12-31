# VBF 版本后缀台账（PackageID=0x000000B9，部署零件号 sw_part_number="31667039"）

## 用户明确指定的版本规则（2026-12-28）
1. **不跳号、不跨号**：后缀按顺序递增，不浪费可用字母。用户从对话里直接下载文件放平板 U 盘，桌面旧同名文件不影响用户，不用为避开桌面文件名而跳字母。
2. 车机升级判重只看**包内** `sw_part_number="31667039"` + `sw_version` 两字母（必须严格高于车上已装的那个版本），不看文件名；清单 `ApplicationVersion`（app.conf `Version`）同步递增。
3. 只有**确认要交付装车的版本**才占用一个字母；如果某版没装上、下一版紧接它后面一位即可。已经装上车的字母绝不重用来做下一次新构建（会被车机跳过）。
4. 文件名统一 `31667039<XX>.vbf`。自 `UC` 起移除采集器；自 `UE` 起彻底取消运行日志、U 盘诊断导出和三指手势。当前版本铁证为：**Lysview 中文界面右上角常驻 `<XX>-V<N>` 角标 + 包内 `sw_version/ApplicationVersion` + 新 EXE 文件名**。历史版本中的日志描述仅作档案，不再作为后续版本要求。

## 版本记录
| sw_version | Version (ApplicationVersion) | VersionName | 状态 | 说明 |
|---|---|---|---|---|
| UA | 17 | 0.3.9-cp | 已装车、已退休（不再复用） | 首趟采集版，`Version=17` |
| UB | 18 | 0.4.2-ub | **用户车上已实装运行、已退休（不再复用）** | 防锁死 `LysviewApp.exe` + USB 自动采集（`UB-V18`）；用户实车确认装上并回传了 `00_DONE.txt` / `dim-probe.txt` 等采集文件，`Version=18` |
| UC | 19 | 0.5.0-uc | **本轮正式稳定版交付装车（`31667039UC.vbf`）** | 严格 `UA→UB→UC` 不跳号；`Version=19`；标记 `UC-V19` |
| UD | 20 | 0.5.0-ud | **个人 Volvo 车标版已装车、待替换（`31667039UD.vbf`）** | `Version=20`；标记 `UD-V20`；实车出现原生 CarPlay 绿屏、Lysview 请求画面无图及自启失效 |
| UE | 21 | 0.5.0-ue | **已装车、实车验收失败、禁止继续作为稳定版测试（`31667039UE.vbf`）** | 严格 `UD→UE`；`Version=21`；标记 `UE-V21`；实车中控可出图，但仪表布局不符，连续操作后中控与仪表共同卡死且 Home 无法返回 |
| UF | 22 | 0.6.0-uf | **一次性只读 CarPlay 组件提取验证版（`31667039UF.vbf`）** | 严格 `UE→UF`；含 OMX 跨代回调修复；默认关闭自启；用户明确发起一次性真实组件复制，不采运行日志；尚未证明真实 DiPO 支持 111 独立仪表流 |

下一轮规则（严格执行）：
- 用户车上已装 `UE`（`Version=21`）且实车验收失败；本次一次性只读验证版因此使用 **`UF`（`Version=22`）**。UF 若实际装车，后续正式修复版固定用 **`UG`（`Version=23`）**；绝不因桌面已有文件跳号，也不把 UF 描述为已完成仪表修复。
- 先确认车上实际装到哪个 `sw_version`（UE 及以后看 Lysview 中文界面右上角 `<XX>-V<Version>` 角标，并结合包内参数），取其下一个顺序字母构建，`Version` 整数 +1。UF 仍不生成运行日志；本次用户明确同意的一次性真实组件复制不等于恢复运行采集。
- 桌面上曾有一个旧目录 `CarPlay_v0.3.7-cp_修复连接卡片小窗_UC`（包内也是 `sw_version=UC`，139,908 B），与本次正式版 `31667039UC.vbf`（142,580 B）同名不同内容，只以本台账登记的 SHA-256 为准。

## UC 正式稳定版记录（当前最新交付，版本标记 `UC-V19`）
- 交付文件：`<LOCAL_USER>\Desktop\CarPlay仪表大图正式版_UC_Ver19\31667039UC.vbf`（目录内仅此一个裸 `.vbf`，无 zip）
- 大小：`142,580` 字节；SHA-256：`dd910c083e9e6b0dbf59a2448affabc54318b5edde546d366f6920c9bbb9d435`
- 版本参数：`sw_version="UC"`、`sw_part_number="31667039"`、`PackageID=0x000000B9`、`ApplicationVersion=19`、`BuildVersion="v0.5.0-uc"`（`app.conf VersionName=0.5.0-uc`）
- 进程命名（新文件名避免覆盖车上正在运行的旧进程锁死）：`ViewProcessName="LysviewUC.exe"`、`ServiceProcessName1="LysviewBootUC.exe"`（不打包旧名 `Lysview.exe`/`LysviewApp.exe`/`LysviewBoot.exe`）
- 三处版本标记改为无采集器方案：
  1. `LysviewUC.exe` 运行日志启动行带 `UC-V19`；
  2. 中文界面右上角常驻绿色角标 `UC-V19`；
  3. `LysviewBootUC.exe` 的 `data\boot.log` / `data\autostart-try` 标记带 `UC-V19`。
- 核心实现：
  - 彻底移除诊断采集器（不编译 `dimprobe.c`，二进制无 `dim-probe` / `probeText` / `probeBanner`，有 U 盘或 `dim-probe.on` 也不会采集、不写绿框）；
  - 仪表 plane 2 策略：默认自动巡航大图（预设 0：`y0=48/48, crop_h=561`，完整保留 CarPlay 顶部转向横幅 + 全宽 4:3 不裁左右）→ 导航大图优先 → 放歌保持地图大图（`media_mode=2` 共存）→ CarPlay 不存活/退出/用户退回时立即释放归还沃尔沃原生仪表地图；3 档构图按钮实时生效并存盘（保留 `win=` 配置）；
  - 倒车影像/通话：中控窗口立即隐藏让位给原车倒车/通话（不抢 STATUS），DIM 仪表大图不中断，倒车结束后立即重校准尺寸恢复全屏（模拟器实测 250 ms 恢复）；
  - 三指同按在“退回车机界面（隐藏窗口+释放推流与仪表 plane+暂停自动重开）”与“进入全屏 CarPlay（请求全屏+恢复推流与大图）”间切换，与面板两个主按钮共用同一逻辑；
  - 车辆启动自动开启 CarPlay：短寿命 `boot.c` 在开机 60 s 后请求激活 `0x000000B9`（最多 10 次、90 s 截止，随后进程退出绝不常驻；`boot.off` 可关、安全标记防崩溃循环、主程序运行稳定 60 s 自动清标记并持有 `LysviewUC_Alive` 事件）。
- 验证结果（同一最终构建全部 `rc=0`）：
  - `tests/test_unit.py`（Unicorn 跑真实 ARM 机器码）：38 个场景、476 项断言全过（含无采集器、原生兜底、3 档构图存盘、Map 底图按钮三态、倒车让位与恢复、自启标记清理、三指手势、防越界写与日志零异常错误）；
  - `tests/test_host_logic.py`：66 项包完整性/纯逻辑断言全过，解包 17 个 `app` 文件逐字节一致；
  - `tests/test_boot_exec.py`：7 个 `boot.c` 真实执行场景全过（进程不驻留验证）；
  - `tests/test_page.py`（PySide6）：22 个中文版面全过（0 重叠/0 截断/0 QML warning），肉眼核查主面板截图排版清晰美观。
- 边界说明：`WX` 商店包内装路径是 `HDD3\Qt\0x000000C1`（Homebrew 商店自身包），与 Lysview `0x000000B9` 不是同一应用槽位；Lysview 槽位车上最高已装为 `UB`，故 `UC` 严格递增合法。

## UD 个人 Volvo 车标版记录（待用户实车测试，版本标记 `UD-V20`）
- 交付文件：`<LOCAL_USER>\Desktop\CarPlay仪表大图正式版_UD_Ver20\31667039UD.vbf`（目录内仅此一个裸 `.vbf`，无 zip）
- 大小：`171,917` 字节；SHA-256：`61421cca82de58d062337fd22d5d767ddd314229cbb20d6811a924149f64a818`
- 版本参数：`sw_version="UD"`、`sw_part_number="31667039"`、`PackageID=0x000000B9`、`ApplicationVersion=20`、`VersionName`（`app.conf`）=`0.5.0-ud`、界面与日志标记 `UD-V20`
- 进程命名：`ViewProcessName="LysviewUD.exe"`（`LysviewUD_Alive` 事件防二次拉起）、`ServiceProcessName1="LysviewBootUD.exe"`（20 KB 无 Qt 依赖短寿命自启器，不常驻）；包内不含旧名 `Lysview.exe`/`LysviewApp.exe`/`LysviewBoot.exe`
- 四项核心收敛（超速红条明确不做，交由高德地图原生红光）：
  1. **三指切换=物理 Home 效果**：DiPO 触摸环 + QML `MultiPointTouchArea` 双通道识别三指同按，在全屏 CarPlay 与车机界面间来回切换；退出置 `userPaused=1, paused=1` 只释放 CID 画面、`screen_place(0,0,0,0)` 并调用 `requestPageGroupView(true)`（判空降级 `pgpSupported=0`）与还原触摸框归属 `area_own/in38_own`，不断流、不发 `say(6)`、不释放仪表 plane 2、不黑屏；`layoutState` 外部切走同步 `userPaused`，HMI 回到 `ls=4` 自动恢复 CarPlay。
  2. **仪表持续高德大图 + 转向提醒**：独立 `dimmap` worker（≥33ms 节拍、目标 30fps），退出/主页/放歌均保持 plane 2 大图；默认裁剪预设 0 改为 `cruise_y0=32 / nav_y0=32 / crop_h=561` 完整保留夜间顶部转向卡（原 `38..147`），`cfg_rev=2` 自动迁移车上旧 `dim-big.cfg`（保留 `win_lock/win/media_mode` 等其它项）；转向卡识别阈值与紫卡 Dashboard 分类修复；非 `view=2` 底图时提供一键“开启仪表大框地图”与手动路径提示。
  3. **开机自启直进全屏 CarPlay**：`LysviewBootUD.exe` 在开机 ≥60s（<180s 非升级窗口）激活 `0x000000B9`（`value=0` 官方激活语义，最多 10 次、90s 截止、2s 退避且每次重试前检查 `view_alive()` 防双开，成功后进程立即退出）；`LysviewUD.exe` 启动及 `carplay_link` 连上上升沿自动 `enterCarPlayView()`；`carplay.c` 修复 `due` 状态门控、移除 `player_gets` 覆盖、DiPO 不应答退避固定 2s 不永久放弃。
  4. **帧率与实车只读读数面板**：主屏优化显示与触摸框即时同步（目标 60fps）、仪表独立 worker 目标 30fps；控制面板新增 4 行实时只读读数（`读数①` 布局/流/中控画/仪表画/触摸，`读数②` DiPO 状态/归属/流/会话/已取，`读数③` 中控帧率/仪表帧率/底图 view/裁剪，`读数④` Qt 键码/`pgpSupported`/窗口隐藏次数），方便直接拍照带回数据，无需另做日志采集版；`command(15)` 支持导出应用 `data` 目录 `ud-diag.txt`（纯 ASCII，绝不写 U 盘）。
- 品牌与声明：本包为 **用户自用 Volvo 原版铁标 Logo**（4 个图标 + `qml/brand_logo.png`），`brandNotice`/`fullNoticeText`/`disclaimerTextContent` 三个属性均为 `""`，QML 源码与界面上均无“开源免费/禁止倒卖/免责声明”字样（干净自用）。包内 `licenses/NOTICE.txt` 附带正式中英文非商业与免责声明文本。**群友 Jason 签名版按用户最新要求推迟到本 Volvo 版实车测试通过后再构建**：预留群友版在签名下方显示“开源免费版 · 禁止售卖倒卖  |  UD-V20 (0.5.0-ud)”金色标注、图标底部“免费开源”标识带、主页 5 行免责卡片、全屏底部风险提示及 `NOTICE.txt` 完整声明。
- 离线验证结果（对最终交付二进制直接执行，全部通过）：
  - `tests/test_page.py`：24 个中文布局渲染 0 失败（0 重叠/0 截断/0 QML warning，并断言 Volvo 版标注与免责控件全部隐藏）；
  - `tests/test_boot_exec.py`：真实编译执行 `boot.c` 9 个场景全过（含防二次拉起 `view_alive()` 中断重试、`value=0`、升级窗口与崩溃循环跳过）；
  - `tests/test_host_logic.py`：79 项断言全过（VBF 解包 17 个 app 文件 + 3 个安装器附加文件 = 20 个全部逐字节一致；`sw_version="UD"`、夜间转向卡与紫卡分类 11 组合成图+实车照片原图像素断言全过）；
  - `tests/test_unit.py`（Unicorn 直接加载 `build/pkg/LysviewUD.exe` 执行真实 ARM 机器码）：40/40 故事全过（`rc=0 fails=0`，含新增 `dim_ud_exit_home_keep`、`dim_ud_pgv_fallback` 两个 UD 专项故事）。最终交付包内 EXE 哈希：`LysviewUD.exe` SHA-256 `f2843f4fadd5b0d2202d97056b1f8d311c3aeb273bb34b882039f04324b02f4f`、`LysviewBootUD.exe` SHA-256 `8fdc4076261d195ce8e22f349dbbbb9e7c9b0c901192013a327a1f74138b275b`，即上述 40/40 测试直接加载执行的同一二进制。
- 回滚包核验：UC 正式回滚包 `<LOCAL_USER>\Desktop\CarPlay仪表大图正式版_UC_Ver19\31667039UC.vbf` 保持原样未动，SHA-256 `dd910c083e9e6b0dbf59a2448affabc54318b5edde546d366f6920c9bbb9d435` 一致。
- 未实车验证项（用户限号暂未路测，如实记录，不作已验证承诺）：
  1. `requestPageGroupView(true)` 实车落到 `layoutState=5` 还是 `3` 或 `2/6` 及实际视觉；三指双通道手势手感/误触率与物理 Home 键码透传（`读数④` 可看 `Qt键`）。
  2. 冷启动自启实际拉起耗时（HMI 历史曾见 WILL→DID 延时 20.7s）及是否一次直进全屏 CarPlay 而非原生“通过 Apple CarPlay 连接电话”页。
  3. 主屏实际能否稳定 60fps、仪表独立 worker 实际 30fps 与长期后台保流/倒车让位恢复稳定性；仪表非 Map 底图（`view≠2`）需确认一键开启或手动「设置→我的汽车→显示屏→驾驶员显示屏信息→导航」后大框生效。
  4. 夜间不同路口深色转向卡与 Dashboard 紫卡在实车不同光照下的识别误判率（离线合成+实拍像素仿真与 C 函数级测试已通过）。
  5. 在原生车机界面（Lysview 非前台窗口）下三指/物理 Home 触摸归属与手机误触隔离的实车表现。

## UE 个人 Volvo 铁标修复版记录（待用户实车验收，版本标记 `UE-V21`）
- 交付文件：`<LOCAL_USER>\Desktop\CarPlay仪表大图正式版_UE_Ver21\31667039UE.vbf`（目录内仅此一个裸 `.vbf`）。
- 大小：`164,847` 字节；SHA-256：`b29131744b7f8157ebfe9dc0fc9b8697b253b217db1bdc984848ee132d65440f`。
- 版本参数：`sw_version="UE"`、`sw_part_number="31667039"`、`PackageID=0x000000B9`、`ApplicationVersion=21`、`VersionName=0.5.0-ue`；进程为 `LysviewUE.exe` / `LysviewBootUE.exe`。
- 自启：服务使用 `QCoreApplication::exec()` 完成 QtArbiter 注册；开机 35 s 后开始、约 3 s 间隔、最多 50 次/240 s 截止；`rc==0` 不再误判成功，只有 `LysviewUE_Alive` 连续两次确认才停止。已存活时不重复激活，旧 `autostart-try` 只清理、不再隔次跳过。
- 不抢屏：只有车机 HMI 已确认 `layoutState=4` 才接管 DiPO；物理 Home、退回车机、隐藏页 `2/6` 或等待期间切走都会取消后续自动全屏重试。非全屏只读 DiPO，零写入、零尺寸/菜单/ring 操作；原生收回画面后暂停，直到用户/HMI 明确重新进入。
- 原生冲突修复：离开全屏即停流、释放解码器、恢复 `player_gets=ALL`、原生触摸框与 `748×480`；唤醒原生播放器处理停止记录，重新开流使用恢复后的小尺寸帧。失败重试真正停止旧流并重新请求 SPS+IDR，不再只清计数空等。
- 三指与日志：`gesture.c/.h`、QML 三指区域、`command(14)` 和多点合成全部删除；`view-*.log`、`boot.log`、诊断导出、`command(15)` 与 U 盘写入口径全部删除。仅用户主动切换自启开关时写 `data\boot.off` 配置，屏幕实时读数保留。
- 最终离线验证：真实 ARM 机器码 Unicorn **36 个场景、426 项断言全过**；`boot.c` 真实执行 **8 场景全过**；主机逻辑/VBF/实车照片分类 **73 项全过**；QML **24 个布局全过**。最终桌面 VBF 再次独立解包，17 个 app 文件逐字节一致，另 3 个安装器附加文件齐全，共 20 文件；无日志/诊断路径、无 WebKit、无旧 UC/UD EXE。
- 未实车确认项：QtArbiter 是否在刷入后的当次启动读取新服务名，以及实车原生 AirPlay 会话在退出/重进时的实际重协商时序，仍需用户装车验证；离线通过不等于实车验收完成。
- 仪表“复用主页小地图块并固定”的新设想本版未改动，保持现有大图策略，待本修复版实车结果后另行研究。
- **实车失败补记**：UE 已装车并能显示全屏高德、Dashboard 与音乐页，但仪表仍不符合用户要求；用户连续操作后中控黑屏卡死、仪表同时卡住且物理 Home 无法返回。离线全过不再视为实车稳定证据，UE 不再作为可测试稳定版。
- 卡死链路的代码级复现：UE 在 Home 后销毁旧 OMX 解码器，重新进入后旧解码器已排队的输出回调可把已释放的旧缓冲区交给新解码器。新增异步迟到回调用例在原 UE 二进制上稳定失败；修复回调所属代次与销毁/取用互斥后，中控 8 轮及中控+DIM 8 轮压力通过。该项为已复现缺陷的离线修复，不冒充实车验收。

## UF 一次性只读组件提取验证版记录（版本标记 `UF-V22`）
- 交付文件（纯英文路径重发版，内容与中文目录副本一致）：`<LOCAL_USER>\Desktop\UF_Ver22\31667039UF.vbf`。
- 大小：`168,530` 字节；SHA-256：`9052894655378dba2a4a5c53af56e87b8738724ccc0089889fe50d795882138e`。
  （注：UF 从未装车，用户首次下载转圈未拿到；随后复查真机 ABI 修正了提取代码后仍按车上已装 `UE` 的下一顺位用 `UF / Version=22` 重建，SHA 较首版草稿变化。）
- 版本参数：`sw_version="UF"`、`sw_part_number="31667039"`、`PackageID=0x000000B9`、`ApplicationVersion=22`、`VersionName=0.6.0-uf`；进程为 `LysviewUF.exe` / `LysviewBootUF.exe`。
- 用途与实车 ABI 复查修正（首次交付前的草稿未装车即作废）：
  - **真机 bug 自查修正**：初稿模块快照误用桌面 `TH32CS_SNAPMODULE32=0x10`，而本车为 Windows CE，`TH32CS_SNAPMODULE=0x08`（已用 CE SDK/PInvoke 交叉核实，`SNAPNOHEAPS=0x40000000`、`GETALLMODS=0x80000000` 与 `carplay.c` 实车跑通的 `0x40000000` 一致）；旧模拟器因用 `flags & 0x10` 分支而假通过。现已改为 `0x08 | 0x80000000`，并将模拟器改为严格按 CE 常量分发，旧代码在新模拟器下确定性失败（红灯），新代码通过（绿灯）。
  - **覆盖重试修正**：`CopyFileW(..., TRUE)` 改为 `FALSE`，重跑/断点重试可覆盖 U 盘上已有或残缺的同名文件。
  - **U 盘位置**：不再写死 `\UH1`，优先 `\UH1`、否则枚举根目录下 `UH0~UH9` 目录（沿用 `dimprobe.c` 实车验证过的枚举方式），插 USB 1 或 USB 2 都能识别。
  - **双通道只读来源 + 跨进程模块发现**：直接只读扫描 `\SD2\APL\`（OpenIHU 实车确认的 app 分区挂载点）与 `\Windows\`（ROM 文件）下文件名含 `dipo`/`carplay`/`airplay` 的组件；同时遍历全部进程的模块列表按模块名匹配（可抓到挂在其他进程里的 `DipoSourceFilter.dll`），即使拔掉 iPhone 后某进程未运行或模块快照被限制也能从磁盘兜底复制。明确排除 `.log/.txt/.dmp/.bak` 与 Qt/coredll 等无关 DLL，按源路径去重后平铺存为 `序号_文件名`。
  - **防误触**：除手动按钮外，面板禁用“进入全屏 CarPlay”（`无需进入全屏`）、“开启仪表大框”（`本版不改仪表设置`）与自启（`本验证版自启已关闭`）；保留安全的“退回车机界面”和实时只读读数。无需进入全屏 CarPlay、无需连接 iPhone。
- 安全约束：包内带 `data\boot.off` 默认关闭自启；`carplay_link == LINK_PHONE`（CarPlay 会话已连接）时拒绝开始或立即中止；源文件只读，唯一写入位置为 U 盘 `\UHx\LysviewUF-components`。
- 验证结果：严格 CE 快照模拟器下红灯复现旧 bug、修复后绿灯；连续 5 轮重复/覆盖/损坏恢复测试零抖动；`component_copy` / `component_reject` / `component_disk_only` 全过；完整 ARM Unicorn 全 41 个故事通过（含中控/DIM 各 8 轮迟到回调压力）；`boot.c` 8 场景通过；QML 25 个布局通过并肉眼核对截图；主机逻辑/VBF 78 项通过；桌面最终包独立解包 18 个 app 文件逐字节一致（含 `data\boot.off`）。
- 尚未完成：真实 DiPO 能否声明/接收 111 流、高德是否实际提供独立仪表导航流均未证明；UF 不是正式仪表布局修复版。UF 装车后下一版按规则为 `UG / Version=23 / UG-V23`。



## UG 一次性只读组件提取验证版记录（版本标记 `UG-V23`）
- **前置实车状态**：`UF / Version=22 / UF-V22`（SHA `90528946...`）已成功装车并在实车打开运行（实车照片右上角 `UF-V22`，读数② DiPO `状态=6 会话=1`，未连接 iPhone，未卡死）。因此 `UF` 字母已正式占用，绝不重用；本节 UG 严格顺位递增到 `23`。
- 交付文件（纯英文路径避免下载转圈）：`<LOCAL_USER>\Desktop\UG_Ver23\31667039UG.vbf`。
- 大小：`169,240` 字节；SHA-256：`7fb6dac9324c1cc05c4127cd26d4bff58b3c0d12a5306f8a129b95e289b64762`。
- 版本参数：`sw_version="UG"`、`sw_part_number="31667039"`、`PackageID=0x000000B9`、`ApplicationVersion=23`、`VersionName=0.6.1-ug`；进程为 `LysviewUG.exe` / `LysviewBootUG.exe`；Alive 事件 `LysviewUG_Alive`；包内 `data\boot.off`（`UG validation: manual start only\n`），默认不自启。
- **UF 实车“未找到 U 盘”根因（证据 + 红灯复现）**：
  - UF 的 `stick_root()` 只查 `\UH1` 或 `UH` 后**严格一位数字**（`!fd.cFileName[3]`），且测试里 `USB_WRITE_RE` 同样只放行 `\UH单数字\`。
  - 开源实车代码交叉核实真实挂载名规则：SPAppstore `core/store/usb.c` `sticks_find` 规则为 `UH` 后第 3 个字符是数字即收（`UH10` 合法、`UHU` 排除），其测试 `part_store.py` 直接用 `\UH10` 作 U 盘；`sls13n` ProcessRunner 在本车使用的路径为 `\UH10` / `\UH50`。因此 U 盘挂在 `\UH10` 等两位编号下会被 UF 主动漏掉。
  - 严格 Unicorn 红灯测试：新增 `component_uh10`（`\UH10` + 干扰项 `\UHU`）在 UF 二进制上原样复现车机报错 `未找到 U 盘：请插好 U 盘后重试（USB 口均可）。`；`component_usbhd` 同样失败。
- **UG 修复内容**：
  - 按 `UH` + 任意位数数字识别 U 盘（`\UH1`、`\UH10`、`\UH50` 等，排除 `\UHU`），并兼容 WinCE 默认挂载名 `\USBHD`；同时直接兜底探测 `\UH10`/`\UH50`/`\UH2` 防止根目录枚举差异漏项。
  - 仅对白名单候选盘符尝试创建 `LysviewUG-components` 并以目录真实存在验证“可写”；遇到只读盘自动跳过下一个候选，绝不写 `\SD`/`\SD2`/`\HDD3`/`\Windows` 等内置位置。
  - 若仍失败，屏幕仅显示只读诊断（不写日志/文件）：区分 `U盘不可写(盘符)` 与 `未找到U盘：根目录[当前可见根目录...]`，拍照即可判断是未挂载还是写保护/格式问题。
- 验证结果（全过才交付）：
  - ARM Unicorn `test_unit.py` **45 个故事全过 rc=0**：新增 `component_uh10`、`component_usbhd`、`component_readonly_skip`（跳过只读 `\UH10` 写入可写 `\UH50`；全部只读则零写入并报不可写）、`component_no_usb_diag`（无任何盘时屏幕显示 `SD2` 等根目录名，全盘扫描确认零 `LysviewUG-components` 目录创建、`\UHU` 零触碰），原 `component_copy`（含覆盖重跑）、`component_reject`、`component_disk_only`、`switch_storm`、`dim_switch_storm` 等全部通过。
  - `test_boot_exec.py` 8 场景通过 rc=0；`test_page.py` **26 个布局 0 失败**（含最长根目录诊断与只读诊断 `truncated is False`），已肉眼核对 `UG-V23` 截图；`test_host_logic.py` **79 项全过**（含 CE `0x08` 模块快照、覆盖复制、`LysviewUG-components` 与 USBHD 源码断言）。
  - 最终桌面文件独立解包：21 个 VBF 文件（18 个 app 文件逐字节一致），头信息 `sw_version="UG"`、校验和全部一致。
- 下一版规则：仅当 `UG` 已在车上装好后，下一顺位为 `UH / Version=24 / UH-V24`（装过的字母绝不复用）。

## UH `type=111` 独立高德仪表流版记录（版本标记 `UH-V24`）
- **前置实车状态**：车上实际安装并运行的是 `UG / Version=23 / UG-V23`（面板右上角 `UG-V23`、按钮“本版不改仪表设置”/“本验证版自启已关闭”、读数③末尾 `裁剪=32/561` 已实车照片核实）。
- **首版 UH 包安装失败根因（已源码+车机报错闭环证实，作废勿装）**：
  - 首版包 `Lysview_v0.6.2-uh.vbf`（203,092 B，SHA-256 `dc1b477e6db357231992304c9e92a0bf370b4323c907f25d129cc3a367e67d85`）`app.conf` 漏改 EXE 名，仍为 `LysviewUG.exe` / `LysviewBootUG.exe`。
  - 车上旧 `LysviewBootUG.exe` 常驻 `QCoreApplication::exec()`、`LysviewUG.exe` 点“退回车机界面”或物理 Home 只隐藏窗口不退进程，运行映像锁死磁盘 EXE；包内按 `sorted` 写入第 1 个文件就是 `LysviewBootUG.exe`，覆盖失败 → 车机中止报“数据无法读取”（`could not be read, check the USB memory`），排在后面的 `ManifestFile.ini`、`main.qml` 一字节未写。`UH` 未写入车机登记，不占 `sw_version`。
- 本次有效交付包（改名重打）：`<LOCAL_USER>\Desktop\UH_Ver24\31667039UH.vbf`（同步副本 `<LOCAL_USER>\Doubao\chats\2026-12-28\new-chat-54\31667039UH.vbf`，均已解包逐字节核验）。
- 大小：`203,089` 字节；SHA-256：`a3877744a541d1779eddd9e5511726291117823fab3f73ada0864fc679e67456`（构建生成时间 2026-12-29 00:05:18）。
- 版本参数：`sw_version="UH"`、`sw_part_number="31667039"`、`PackageID=0x000000B9`、`ApplicationVersion=24`、`VersionName=0.6.2-uh`；**新进程名 `LysviewUH.exe` / `LysviewBootUH.exe`**（包内绝无旧 `LysviewUG.exe`/`LysviewBootUG.exe`，不再覆盖运行中旧 EXE）；**新 Alive 事件 `LysviewUH_Alive`**（`view/main.cpp`、`service/boot.c` 同步改名）；包内 `data\boot.off`（33 字节）保持默认不自启。
- 111 逻辑与让位：证伪封存不再跑，维持旁路注入 iPhone `/info` + SETUP 111 流；面板显示 `UH-V24` 与 `111独立流·不改仪表设置` / `自启已关闭（手动启动）` 及 `111读数①②③`；倒车/来电让位与物理 Home 退出行为保留不动；无三指手势、无运行日志/U 盘诊断导出；默认 Volvo 铁标版（`LYSVIEW_LOGO=volvo`）。
- 离线验证结果（2026-12-29 00:05 全过才交付，`all_green=true`）：VBF `check()` CRC/偏移/长度一致，独立解包 21 文件（18 app 文件相对路径集合及逐字节 SHA-256 与 `build/pkg` 完全一致）且无 `LysviewUG.exe`/`LysviewBootUG.exe`；`test_host_logic.py` 81 项、`test_boot_exec.py` 8 场景、`test_core_suite.py`、`test_stub_unicorn.py`（两基址×13）、`test_paint111_pixels.py` 全 rc=0；E2E S1–S9 9 场景全过（报告 `e2e_s1_s9_uh_renamed.json`，S10/S11 未跑）。
- 实车待验证项（离线通过 ≠ 实车已验收）：装包完成后需**重启一次车机（IHU）**让 QtArbiter 按新 `ManifestFile.ini` 拉起 `LysviewBootUH.exe` 并结束内存旧 UG 进程，再手动点 Lysview 图标核对 `UH-V24` 与 `111读数①②③`；iPhone 是否接受并输出 111 独立流待实车确认。当前实装仍为 `UG`，`UH` 装成后才正式占用 `UH` 字母。


---

## UH 实车结果补记（2026-12-29 00:12–00:13 实测）与路线切换

- `UH` / `Version=24` / `sw_version="UH"`（`31667039UH.vbf`，203,089 B，SHA256 `a3877744a541d1779eddd9e5511726291117823fab3f73ada0864fc679e67456`）**已成功装车运行**，面板右上角显示 `UH-V24`，`PackageID=0x000000B9`。
- 实车结果：111 注入卡死在 `码12`（`ALT111_RS_NO_BASE`）尝试 49→66→76 次递增，`111读数` 全 0；中控首屏 `布局=4` 因 `paused=1`（已退回车机保护态）未拉起视频，点 CarPlay 卡片进入视频态后显示“当前为较小画面”并带灰边（110 当前已协商流仍为 748×480，`carplay_resize` 只改下次连接协商值，`480<600` 触发较小画面提示，且仪表因 111 未注入仍为 110 裁切）。
- 码 12 机器码根因（已反汇编本车原厂 `DipoClient.dll` 证实）：原厂调 `CreateToolhelp32Snapshot` 传 `flags=0x80000008, pid=0`，且 `MODULEENTRY32` 的 `dwSize=0x434 (1076)`、`modBaseAddr` 偏移 +20、`szModule` 偏移 +32；而 `ui111.c` 传 `pid=DiPO PID` 且 `m.size=1064`，导致 WinCE `Module32First` 因结构体尺寸不符直接返回 FALSE（循环一次未执行）。
- 用户决策：**放弃 Lysview 自研 111 注入路线**，改用 klusekP 开源 SensusCarPlay 官方 1.0.4-beta 包原位覆盖本槽位。

## UI / UI-V25（当前最新，覆盖 0xB9）

- 版本代号：`UI`；`ApplicationVersion = 25`；`sw_part_number = "31667039"`；`sw_version = "UI"`；VBF 文件名：`31667039UI.vbf`。
- 基线：klusekP/SensusCarPlay `1.0.4-beta`（commit `be23a72`），对应官方商店包 `0x000000E9-1.0.4-beta.zip`（SHA256 `a9d2e5cc8bd0aa589cd381092ca00e6ff75790400d041cca4afb382023cdd9e8`）。
- 安装参数：`PackageID=0x000000B9`（原位覆盖 Lysview，不新增图标）、`PartNumber="49000185AA"`、`VersionName="1.0.4-UI-V25"`、`ApplicationName="SensusCarPlay"`、`ViewProcessName="SensusCarPlay.exe"`、**无 `ServiceProcessName1`**（不自启）。
- C++ 改动：`src/reopen.h` 两处 `L"0x000000e9"`→`L"0x000000b9"`（仪表列表点 CarPlay 重开窗口指向本槽位）、`src/boot.h` 一处 `0x000000E9.zip`→`0x000000B9.zip`。二进制与官方对比：`SensusCarPlay.exe` 与 `SensusCarPlayBluetooth.exe` 仅差 2 字节 PE 时间戳；`SensusCarPlayReceiver.exe` 仅差 4 字节（2 字节时间戳 + 大写 `E→B` 1 字节 + 小写 `e→b` 1 字节，小写两处合并常量池）。
- 本车 DiPO 兼容性：真机 `DiPO.exe` `0x1E000..0x38000` FNV 校验和实测 `0x4971FD1F`，与作者 `quiet.h` 错误抑制开关联动要求完全一致。
- QML：只汉化显示文本并将 `version` 改为 `"1.0.4-UI-V25"`，去字符串骨架、`objectName` 集合与官方 100% 相同；保留原版蓝青色 `icon.draw` 图标。
- 验证：`preview.py --test`（仅注入微软雅黑字体）rc=0 输出 `OK`；6 张截图云端 OCR 与坐标重叠/越界检查全过；VBF `check` + 独立 `unpack` 逐文件 SHA256 比对 100% 一致。
- 产物路径：`<LOCAL_USER>\Desktop\SensusCarPlay_UI_Ver25\31667039UI.vbf`
- 文件大小：**382450 B**；SHA256：`7261db302b996539e623cbc573ba22df5a6380f86070e99183eb32be289f229e`
- 状态：**离线全部门禁验证通过（ALL_GREEN_VERIFIED），已交付用户，待 U 盘上车覆盖安装后重启车机实测**（注意：1.0.4-beta 新增的通话前蓝牙释放等待最多 2.5s 作者注明尚未实车测过 1.0.4；无线 CarPlay 仍为实验功能未成功；自启未实现保持关闭）。

---

## UJ / UJ-V26（车主自用 Volvo 原版铁标黑白版，覆盖 0xB9）

- 版本参数：`sw_version="UJ"`、`ApplicationVersion=26`、`sw_part_number="31667039"`、`PackageID=0x000000B9`、`PartNumber="49000185AA"`、`BuildVersion="v1.0.4-UJ-V26"`；`ViewProcessName="SensusCarPlay.exe"`、无 `ServiceProcessName`、无自启、无三指。
- 基线：klusekP/SensusCarPlay `1.0.4-beta`（commit `be23a72`）深度逻辑改造；`reopen.h` 两处 `0x000000b9`、`boot.h` 为 `0x000000B9.zip`（二进制已核实无 `E9` 残留）。
- 交付文件：`<LOCAL_USER>\Desktop\SensusCarPlay_UJ_UK\31667039UJ.vbf`；大小 403,418 B；SHA-256 `8d9df2f6d948719a38fe4e38145e044f6462fe461db1ff514d1be4ca7a8dc5f1`。
- 外观：黑白灰单色界面，`qml/brand_logo.png` 为原版沃尔沃纯白铁标原图（SHA-256 `f2e8ca339592151292ffb7e55956f879d026fda5129e80eaa2fe3c389344640c`），`qml/brand.ini` 为 `UJ`（`brandMode=0`，不显示免责声明卡），`tile_icon.png`/`store.json`/Manifest 对齐 UI25 金标准（Manifest 仅 `ApplicationVersion` 与 `BuildVersion` 两行差异）。
- 核心逻辑：① iPhone 插线不拔插、点图标自动接管原厂会话并有界重试进全屏，物理 Home 离开不抢回；② 仪表 `type=111` `/info` `widthPhysical/heightPhysical` 改 `160×120 mm`（像素仍 `640×480`、`safeArea (88,42,464,370)` 与 DiPO SetSize 不动）使转向卡与字体缩小；主屏 `type=110` 等比 letterbox 纯黑边 + 触摸精确映射回 `748×856`；③ 音频 Catmull-Rom 插值、欠载淡出与导航闪避残留修复、48k 位掩码与丢包补偿修复，设置页可选 `iPod 原生 USB 音乐` 模式（默认关，`data/settings.cfg` 持久化，切换自动重连会话）；④ 昼夜模式读 `DiPO.exe 0xd03d0` 实时跟随 + 跟随车机/白天/夜间三档设置（原厂 `setNightMode` + `/info nightMode` 实时推送）。
- 离线验证：Linux VM ASan/UBSan 21 项测试（含 `mix`）全 `ok` `SUITE_BAD=0` 零 sanitizer 命中；生产 49 文件规范化 SHA-256 `d469e4b1ec1b3df609f4d4db0696a2577d5c8e13eb81b87a54f358d4dd8c8f73` 与 VM 测试树一致；ARM `build.py` 编译链接通过；VBF `check()`/`info` 全过、独立 `unpack` 21 文件逐字节 SHA-256 一致。
- 状态：**离线门禁全过已交付，待 U 盘上车覆盖安装并重启 IHU 后实车验收**。

## UK / UK-V27（群友测试 <local-user> 签名 + 5 行免责声明版，覆盖 0xB9）

- 版本参数：`sw_version="UK"`、`ApplicationVersion=27`、`sw_part_number="31667039"`、`PackageID=0x000000B9`、`PartNumber="49000185AA"`、`BuildVersion="v1.0.4-UK-V27"`；与 `UJ` 同槽位后刷覆盖先刷，想留自用 `UJ` 最后刷 `UJ`。
- 交付文件：`<LOCAL_USER>\Desktop\SensusCarPlay_UJ_UK\31667039UK.vbf`；大小 394,201 B；SHA-256 `a69ddbcf5b3f2076ae9305f06de269602c69cebc6b4bc1b1f5f0be00bb2ec444`。
- 外观与免责声明：3 个 exe 与 `qml/main.qml` 和 `UJ` 逐字节相同；`qml/brand.ini` 为 `UK`（`brandMode=1`），左上角放 <local-user> 手写签名 Logo（SHA-256 `c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c`）、无 Volvo 图标（仅第 2 行法律原文含“沃尔沃”字样），首页底部固定卡片完整显示 5 行逐字免责声明，底部版本行 `v1.0.4-UK-V27 · GPL-3.0`。
- 核心功能、二进制程序、离线验证结果与 `UJ` 完全一致（VBF `check()`/`info` 全过、独立 `unpack` 21 文件逐字节 SHA-256 一致，Manifest 与 UI25 仅 2 行差异）；UI25 原包未修改。
- 状态：**离线门禁全过已交付，待实车覆盖安装验收**。

### UL（`ApplicationVersion = 28`，`v1.0.4-UL-V28` 自用版） / UM（`ApplicationVersion = 29`，`v1.0.4-UM-V29` 群友稳定版）
- 基线：klusekP `1.0.4-beta`（`be23a72`）+ 车主定制黑白/免插拔非音频冻结基线，本轮专注修复 CarPlay 音频（16bit/48kHz `media`=`0x8000` 原生直通、音乐改走 `Compress Audio Output` 并带 `mediaBad` 自动回退与内盘 `data\music-old` 手动回退、彻底清除 iPod `disable_audio_output` 路径）；版本号直接越过 UJ/UK（26/27），用户未装 UJ/UK。
- `PackageID = 0x000000B9`（两版同槽位 `0x000000B9`，互相覆盖；后刷覆盖先刷，最后刷想留的版本并重启一次 IHU）。`brand.ini`：UL 为 `SL`（`brandMode=0`，Volvo 白铁标），UM 为 `GM`（`brandMode=1`，<local-user> 手写签名 + 原 5 行免责声明逐字，无 Volvo 车标）；群友版界面与文档括号均写“群友稳定版”。
- 交付文件：`<LOCAL_USER>\Desktop\SensusCarPlay_48k_Final\SensusCarPlay（自用版）.vbf`（`UL`，SHA-256 `5dd4027c457c97ac7f37e736aedd83ef0fb5def7c1d265637d780192db78d553`，403832 字节）；`<LOCAL_USER>\Desktop\SensusCarPlay_48k_Final\SensusCarPlay（群友稳定版）.vbf`（`UM`，SHA-256 `456aedac172f7eead1da49be1e367e4fbce40471dc56f09d7ac814c4c2a2e09e`，394609 字节）；同目录附《安装与验证说明.md》与两版解包目录渲染的界面预览图。
- 离线门禁：VM ASan/UBSan 22 项测试 + `phone.py`（普通 / `FOUR=1`，含 48k 加密 RTP 端到端与旧 `ipod=1` 忽略）`OVERALL BAD=0`、多线程音频测试连跑 3 轮通过；ARM `build.py` 编译通过且 EXE 含新代码特征字符串；`preview.py --test` OK、解包目录渲染预览人工目检过；VBF `check`/`info`/`unpack` 21 文件逐字节 SHA-256 一致，Manifest 与 UI25 仅版本 2 行差异；旧 UJ/UK/UI25 SHA-256 未变。
- 状态：**离线门禁全过已交付，待实车覆盖安装验收（重点确认 iPhone 实回 `0x8000`、固件 `Compress Audio Output` 是否放行 48k 出声、实车混音焦点）**。1.0.6/1.0.8–1.0.11 的非音频卡片/源列表改动与 Issue #9（CarPlay 桌面设置图标未实现）未纳入，详见安装说明。

---

## UL / UM（2026-12-29 未装车复用重建）— `carplay ultra` 极简黑白呼吸 Logo 最终测试版（当前交付版）

- **复用依据**：用户明确确认 `UJ`、`UK`、上一轮 `UL`、`UM` 均未装上车，车上仍为 `UI`（ApplicationVersion=25）。按台账规则“只须严格高于车上已装版本、未装车字母可复用”，本次继续用 `UL`（自用，ApplicationVersion=28）与 `UM`（群友稳定版，ApplicationVersion=29）。
- **重要作废旧包**：上一轮同字母但不同内容的 `SensusCarPlay_48k_Final\SensusCarPlay（自用版）.vbf`（SHA256 `5dd4027c457c97ac7f37e736aedd83ef0fb5def7c1d265637d780192db78d553`）与 `SensusCarPlay（群友稳定版）.vbf`（SHA256 `456aedac172f7eead1da49be1e367e4fbce40471dc56f09d7ac814c4c2a2e09e`）以及更早未装的 `UJ`/`UK` **全部作废、不要上车安装**。因 `sw_version` 相同，混装同字母不同内容包会被安装器按同版本处理；两版本次安装包统一放在桌面新文件夹 `CarPlay_Ultra_最终测试包` 中，旧文件夹原样保留未覆盖。
- **自用版**：文件名 `carplay ultra（自用版）.vbf`，大小 `397615` B，SHA256 `6920e5ba179185a4791418e2d999ed407add18919c6aefbfe353b890076d4671`；`sw_version="UL"`、`sw_part_number="31667039"`、`ApplicationVersion=28`、`BuildVersion="CarPlayUltra-UL-V28"`、`brand.ini=b"SL"`、`brand_logo.png` 为原版 Volvo 白铁标（440×440，SHA256 `f2e8ca339592151292ffb7e55956f879d026fda5129e80eaa2fe3c389344640c`）。
- **群友稳定版**：文件名 `carplay ultra（群友稳定版）.vbf`，大小 `443700` B，SHA256 `c48b0e414a2aa7494652455e35a983a8da690e76a98bb9f9c83124d9edc09647`；`sw_version="UM"`、`sw_part_number="31667039"`、`ApplicationVersion=29`、`BuildVersion="CarPlayUltra-UM-V29"`、`brand.ini=b"GM"`、`brand_logo.png` 为 `vocao` 专属徽标（440×440，SHA256 `bf739b9ed94b224457d84b2509dd10ff06cf2069e89e8062324fbbd99479df02`），QML 源码已完全移除免责声明及 Volvo/沃尔沃 字样。
- **商店与图标**：GOLD B9 模板全部 38 处 `ApplicationName`（`[Common]` + 37 语言段）均改为 `"carplay ultra"`；`LegacyName="SensusCarPlay"`、`ViewProcessName="SensusCarPlay.exe"`、`PackageID=0x000000B9`、`PartNumber="49000185AA"`、TTS 段保持不变。`app_pane.png`/`icon.png`（84×84）、`mini.png`（80×80）、`tile.png`/`tile_icon.png`（176×176）与 SD `APPICON`/`OTAICON` 全部替换为官方 CarPlay 矢量原图生成的纯黑白图标（`colored_px=0`，保留 Sensus 120/176 透明边距），不再含旧灰绿加号。
- **极简启动页**：纯黑底 `#000000`；仅 3 个视觉元素——中央大呼吸 Logo（1.8s+1.8s InOutSine，opacity 1.0↔0.62 + scale 1.0↔1.055，`playing` 或切后台即停并复位 1.0）、右上角小灰版本号（自用 `V28（自用版）`、群友 `V29（群友稳定版）`）、底部正中 <local-user> 手写小签名 `qml/signature.png`（358×148，宽 108，SHA256 `c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c`）。无进入/停止钮、无齿轮、无设置页、无状态测试页、无日志/U盘导出/无线测试/清数据/复制组件/昼夜/音频切换按钮。点 Logo 发 `probe(1)+wantsFullScreen()` 并带 500ms 防抖（绝不含 `probe(3)` 停止或 `probe(2/4/5/6)`）。正常静置页仅在 `libraries=1` 首装拷库、`running=4` 启动失败、`problem!=0` 未连接时显示一行小灰提示，平时完全隐藏。
- **内核零改动证明**：`work_final` 下全部 `.cpp/.h` 源码 SHA256 与上一轮 VM `OVERALL BAD=0` 48k 音频验证版 `applied_fingerprints.json` 一致；重编的 3 个 ARM EXE 与上轮 UL 的 EXE 从偏移 `0x200` 起所有代码/数据段字节 100% 相同（仅 PE COFF `TimeDateStamp` 4 字节随编译时间不同）。非全屏小窗触摸映射 `0x1000000+x+y*1024+bits*0x100000` 原样保留。
- **验证结果**：`preview.py --test` 源码级全过；两版 VBF `vbfmod.check`、`vbf.py info`（`checksums, offsets and sizes all agree`）、独立目录 `vbf.py unpack` 精确 22 文件、逐文件哈希/Manifest UTF-16LE 无 CR/无 E9/SD 图标一致/占位文件精确内容全部通过；在桌面交付 `.vbf` 全新解包目录内再次独立子进程跑 `preview.py --test`（含两版 `brandMode` 切换、呼吸动画实测变化与停复位、点 Logo 防抖与运行中不发停止码、非 Logo 区域乱点零响应、playing 后无覆盖物、无引擎告警、触摸 letterbox 映射）全部 `OK`；VBF 解包目录真实 `QQuickView` 渲染两相位预览图人工目检通过。仅能实车确认项：商店名称与图标缓存刷新（必要时重启车机/休眠刷新）、呼吸帧感与 48k 实听。

---

## UM 未装车再次复用（2026-12-29 群友版改名 `carplay vocao`）— 群友版最新有效包

- 原因：用户担心苹果商标，要求把群友版软件显示名由 `carplay ultra` 改为 `carplay vocao`（按用户指定字面保留 `carplay` 前缀）。仅改群友版，自用版 `carplay ultra（自用版）.vbf`（SHA256 `6920e5ba179185a4791418e2d999ed407add18919c6aefbfe353b890076d4671`）完全不变。
- **作废声明**：上一轮刚交付、同样未装车的 `carplay ultra（群友稳定版）.vbf`（SHA256 `c48b0e414a2aa7494652455e35a983a8da690e76a98bb9f9c83124d9edc09647`）作废，请不要再发群。它与本包同为 `sw_version="UM"`、`ApplicationVersion=29`，只能装本新包。
- **新群友稳定版**：独立放在桌面新文件夹 `CarPlay_Vocao_群友稳定版`（文件夹内仅此一个 VBF 安装包），文件名 `carplay vocao（群友稳定版）.vbf`，大小 `443692` B，SHA256 `44f14a007299a612b315b2ca0306a68ce7ed6dc32dae6b327ad68077dad92b2c`；`sw_version="UM"`、`sw_part_number="31667039"`、`ApplicationVersion=29`、`BuildVersion="CarPlayVocao-UM-V29"`、`brand.ini=b"GM"`。
- **变更范围核对**：VBF 独立解包 22 个文件中，除 `ManifestFile.ini`（38 处 `ApplicationName` 全为 `"carplay vocao"`，`BuildVersion` 同步改为 `CarPlayVocao-UM-V29`）外，其余 21 个文件（3 个 EXE、`main.qml`、`brand.ini`、`vocao` 徽标、签名、5 个黑白图标、`store.json`、许可证、占位文件、SD 图标）与上一轮 UM **逐字节 SHA256 相同**。右上角小字仍为 `V29（群友稳定版）`，界面与 `main.qml` 无需改动。
- **验证**：`vbfmod.check`、`vbf.py info`、独立目录 `unpack` 22 文件断言、非 Manifest 文件与上一版 UM 逐字节一致断言、解包目录内独立子进程 `preview.py --test` 全部通过；桌面成品复制后 SHA256 复核一致。旧桌面文件（自用版、上一版群友版、UI25/UJ/UK、48k 旧 UL/UM）均原样保留且哈希未变。
- **未改动提醒（已向用户说明）**：新名称 `carplay vocao` 内仍含 `carplay` 字样，商店图标目前仍是黑白 CarPlay 标志；若用户后续希望连苹果元素一起去干净，可再将名称前缀去掉并换纯 `vocao` 图标。

---

## 安装失败（“老问题”）修复包：全新专属 EXE 名 + 纯 ASCII 文件名（2026-12-29）— UL / UM 最新有效安装包

- **旧包作废提醒（仅限安装用途）**：上一轮的 `carplay ultra（自用版）.vbf`（`UL`，SHA256 `6920e5ba179185a4791418e2d999ed407add18919c6aefbfe353b890076d4671`）与 `carplay vocao（群友稳定版）.vbf`（`UM`，SHA256 `44f14a007299a612b315b2ca0306a68ce7ed6dc32dae6b327ad68077dad92b2c`）实车安装失败（用户报“老问题，车机无法安装”），**作废不再安装，请改用本条目下的两个纯 ASCII 文件**。文件保留在桌面原处未删改，哈希校验未变。
- **根因取证**：对比装成功的 `31667039UI.vbf` 与失败包，`vbf.py info` 容器字段（`sw_part_type=EXE`、`data_format_identifier=0x10`、`ecu_address=0x1201`、`M/W/V/B/S/A/P`、模块路径写法）100% 同构，排除 VBF 格式损坏。真正根因为 WinCE 运行映像锁死（同台账 UH 首版 `LysviewUG.exe` 锁死原理，原作者 `src/boot.h:12` 注释亦明确写明 `It cannot replace programs that run.`）：车上正在运行的 `UI` 常驻 `SensusCarPlay.exe`/`SensusCarPlayReceiver.exe`/`SensusCarPlayBluetooth.exe` 三个同名 EXE，退回 Home 仅隐藏窗口不退进程，覆盖写运行中 EXE 失败即中止报“数据无法读取 / could not be read”；同时交付文件名含中文、空格、全角括号（历史所有装成功包均为纯 ASCII `<part><sw_version>.vbf`）构成额外兼容风险。另注意上次失败若已先写入 `ManifestFile.ini`，重启 IHU 也能清理内存旧进程并加载一致状态。
- **双保险修复方案**（完全复刻已实车验证的 UH 改名装成功机理，并加纯 ASCII 文件名）：
  1. **3 个 EXE 全部改为全新文件名**，安装时全部为“新建文件”，**不覆盖车上任何正在运行的旧 EXE**：
     - 自用版 `UL`（`31667039UL.vbf`）：`CarPlayUL.exe` / `CarPlayULRx.exe` / `CarPlayULBt.exe`；
     - 群友稳定版 `UM`（`31667039UM.vbf`）：`CarPlayUM.exe` / `CarPlayUMRx.exe` / `CarPlayUMBt.exe`（两版 EXE 名也互不覆盖，互相刷机也不会锁对方进程）。
  2. **同步链路闭环**：`src/main.cpp` 两处子进程 `wsprintfW` 路径改为编译宏 `CP_RX_EXE`/`CP_BT_EXE`（默认宏值仍为原文件名，向后兼容）；`ManifestFile.ini` 仅额外改 `ViewProcessName` 为对应新 View EXE（已核对全清单唯一 `.exe` 引用，无 `ServiceProcessName`）。窗口标识 `wall.h` 的 `L"SensusCarPlay"`、互斥体 `SensusCarPlayReceiverRun`/`SensusCarPlayBluetoothRun`、共享内存 `SensusCarPlayArea22` 及 `data` 目录全部保持不变（保证 HMI/DiPO 识别不变、单实例互斥仍防双开、配对配置不丢）。已全局排查源码无按自身 EXE 名匹配进程快照的逻辑，`libraries.h`/`boot::update()` 与 EXE 文件名无关。
  3. **纯 ASCII 标准文件名**：`31667039UL.vbf`、`31667039UM.vbf`（正则 `^31667039[A-Z]{2}\.vbf$`，与实车装成功的 `31667039UI.vbf` 命名格式完全一致）。交付目录桌面 `CarPlay_安装修复_UL_UM`。
  4. **`sw_version` 复用依据**：沿用未装上车的 `UL`（`ApplicationVersion=28`）/ `UM`（`ApplicationVersion=29`）。依据台账 UH 首版“数据无法读取”失败后未写入车机版本登记、复用 `UH` 改名重打后一次装车成功的实车先例；同时遵从用户“没装上的字母不要跳号”的明确要求。
- **验证证据（全部通过后交付）**：
  - **默认构建回归**：不设 `CP_EXE_TAG` 时编译出的 `SensusCarPlay.exe`/`Receiver`/`Bluetooth` 与改动前 48k 基线**除 COFF `TimeDateStamp` 外逐字节相同（0 字节差异）**。
  - **专属名构建二进制闭环**：`UL`/`UM` 各自 `build.py` 全流程退出码 0；`out/package` 仅有对应 3 个新名 EXE；`CarPlayULRx.exe`/`CarPlayULBt.exe` 及 UM 对应版与 48k 基线 Receiver/Bluetooth **除时间戳外逐字节一致**（证明音频/接收/蓝牙逻辑分毫未动）。
  - **汇编级差分（`.s`）**：`main.cpp` 默认宏 vs UL 宏、默认宏 vs UM 宏的 clang `-O2 -S` 汇编 diff 中，**0 条汇编指令变化**，差异仅限那两个格式字符串字面量的 `.short` 字符值及对应符号名/调试记录长度。
  - **VBF 解包与启动闭环**：`vbfmod.check`、`vbf.py info`（`checksums, offsets and sizes all agree`）、全新目录 `unpack` 精确 **22 文件**（app 19 + SD 3）全部通过；`app/` 内**不含任何一个旧名 `SensusCarPlay*.exe`**；解包出的 `ManifestFile.ini` 的 `ViewProcessName` 指向的 EXE 真实存在于包内，该 View EXE 内嵌 UTF-16LE 拉起的 `Rx`/`Bt` 文件名也真实存在于包内；清单 38 处 `ApplicationName` 自用全为 `"carplay ultra"`、群友全为 `"carplay vocao"`，`PackageID=0x000000B9`、`PartNumber="49000185AA"`、`LegacyName="SensusCarPlay"` 不变，无 `0x000000E9`、无 `ServiceProcessName`；15 个非 EXE 非清单文件与上一轮已确认界面的包逐字节 SHA256 一致（含 `main.qml`、品牌素材、签名、黑白图标、`brand.ini` `SL`/`GM`）。
  - **成品独立实测**：对**桌面最终交付的 VBF 文件本身**在独立进程里再次解包并运行 `preview.py --test`，两版均输出 `OK` 通过；复制后 SHA256 与打包原始字节一致。
- **必做安装后操作（已明确告知用户）**：U 盘 FAT32、根目录每次**只放一个** `.vbf`（删除/移走其它旧 `.vbf`），纯 ASCII 文件名原样拷入、不要改名；建议安装时先拔 iPhone 线；**装完必须完整重启一次车机（IHU）**再点图标启动，让内存旧 `SensusCarPlay*` 进程退出并由 QtArbiter 按新 `ViewProcessName` 启动新 EXE（与当年 UH 改名装完重启经验一致）。
- **成品哈希**：
  - `31667039UL.vbf`（自用版）：`397597` B，SHA256 `a07774b2da31409ba947be7b4f1f896f1e075d110d5fab519d914d105fc70d41`。
  - `31667039UM.vbf`（群友稳定版）：`443683` B，SHA256 `5ceb746588c03a949e2bcff90c68ad0ae757962e0efaa6ea76962304469eabc0`。

## UN / V30（自用版回滚基线，车上当前在跑）
- **状态**：已实车安装，作为当前唯一稳定的回滚包保留在桌面 `CarPlay_4点修复_UN_UP\31667039UN.vbf`（SHA256 `a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2`，400118 B）。
- **实车已知现象（UP 要修的问题来源）**：主屏点图标再点一下偶发进全屏纯黑（冷启动不插拔线时 110 首帧未出）；仪表 111 定格在初始概览小地图（五里堆南路、无转向卡/ETA、带淡透明圆角外框）；主屏 Dashboard 下方回家/公司与音乐卡片偏大、地图显扁，外圈大圆角偏大。

## UP / V31（自用版 V31，2026-12-29 打包，群友版继续冻结）
- **版本标识**：`sw_version="UP"`、`ApplicationVersion=31`、`BuildVersion="v1.0.4-UP-V31"`、QML `version: "V31"`、`PackageID=0x000000B9`、ApplicationName/磁贴 `"carplay ultra"`、`ViewProcessName="CarPlayUP.exe"`、`brand.ini=b'SL'`、Volvo 居中白标 logo。历史跳过 `UO`；`UP` 此前从未装过车。
- **EXE 三件套**：`CarPlayUP.exe` / `CarPlayUPRx.exe` / `CarPlayUPBt.exe`（与车上已装的 `CarPlayUN*` 进程名完全不冲突，回滚 UN 不受映像锁影响）。
- **合并修复内容（仅小改问题点，未动 748×856 视频流尺寸/编解码/推流机制，未参考 V28 插线逻辑）**：
  1. **冷启动全屏纯黑三级修复**：`playing` 改为跟随 110 首帧解码 `liveShown`（首帧未出前显示 Logo + "正在唤醒主屏 CarPlay 画面…"，绝不露纯黑矩形）；会话在而主屏未出画面时每 2 秒主动 `forceKeyFrame(MainId)` + `changeModes` 请求主屏资源（去掉 `line!=None` 限制）；20 秒仍无首帧自动清理重启 Receiver 自愈（最多 3 次、间隔 ≥60 秒、成功后重置计数）；`startDecision` 保护窗放宽至 45 秒兼容无线慢握手。
  2. **仪表 111 定格根因修复（`MapWake`）**：根因是初始静态预览帧令 `screen[1].count≥1` 使上游 `!screen[1].count` 永久为假、且 `mapTries<4` 永久放弃，同时 `session::heard` 被心跳刷新导致 3 秒超时永不触发。新增 `MapWake` 按 500ms 采样真实帧数增量（3 秒 ≥6 帧且已请求过才确认实时流并永久静默；确认后 10 秒断流自动重唤醒），未确认时每 3.5 秒重试（12 次后 10 秒低频守候），偶数次先发根 URL `maps:/car/instrumentcluster` 隔 500ms 补发完整 `MapUrl`（含 `showETA=yes&maneuverLayout=topAligned`）双跳绕过 iOS 同 URL 忽略，并配 `forceKeyFrame` 与仪表 `nightMode=true`（转向卡/ETA 黑底白字）。
  3. **仪表铺满与布局**：`plane.h`/`dim.h` 写满 `640×480`（源内缩 `12,9,616,462` 等比过扫描裁掉初始外框且零拉伸、alpha 255 不透明）；`MapUrl` 顶部对齐紧凑转向卡；`safeArea=area(168,56,304,344)` 避开顶部原生时间/温度和底部原生里程细线；关闭非安全区绘制、焦点转移、视角过渡与圆角遮罩。
  4. **主屏比例对标参考图（11:49 舒服比例）**：只改主屏上报物理尺寸 `widthPhysical: 129→175`、`heightPhysical: 148→200`（比值 0.875 与 748/856 仅差 0.14%，按 DiPlay 物理 mm 定 UI 尺寸铁律使 iOS 控件/字号/卡片缩小约 24%，预期地图占比由 52.3% 升至约 56%）；**Dock 位置与存在不动**；`paint.h` UV 改为严格等比 `u0=0.01395778, us=vs=0.97167056, v0=0.01839953`（源 `x 10.44..737.25, y 15.75..847.50`），裁掉外圈大圆角留小微圆角、保留右侧绿条与 Dock 底部图标且零横向拉伸。
- **验证门禁（全部通过后才打包）**：G1 UV 像素仿真（四角亮度 >24 无黑弧、绿条保留、严格 `us==vs`）；G2 `MapWake` 6017 项单测全过；G3 `cpflow` 51 项 + 黑屏 `watch()` 回归全过；G4 zig ARM 交叉编译 3 个新 EXE 零新增 warning、二进制字符串断言通过、UN 回滚包哈希前后不变；G5 `vbf.py info` `checksums, offsets and sizes all agree`、raw 与桌面成品双轮独立解包精确 22 文件（app 19 与 staging 逐字节一致、14 个保留文件与 UN 逐字节一致）、包内真实 Qt 引擎 `preview.py --test` 均输出 `OK`、QML 唤醒状态矩阵（`now=1,playing=0` 显示 Logo 不黑屏，`playing=1` 切全屏）全过。
- **实车待验证边界（如实记录）**：① 主屏 `175×200mm` 为按参考图字号/封面比推算的首次实车物理档位，若比例未完全贴近参考图可按 `widthPhysical` 5mm 步进继续微调；② 仪表转向卡/ETA 开启 `nightMode=true` 后卡片为深色底白字，但仪表地图底色可能同为夜间深色（不承诺黑卡白图）；③ Dashboard 左下卡在巡航未开路线时显示"回家/公司"、开启导航后才会变成转向卡（参考图正处于导航中），协议层不能强制未导航时显示转向卡。
- **群友版状态**：继续冻结不出；后续用户确认自用版修完美后恢复群友版，后缀从 **`UQ`** 顺延。
- **成品哈希与交付目录**（桌面 `CarPlay_画布卡片微调_UP_V31`）：
  - `31667039UP.vbf`：`402962` B，SHA256 `43a64dc0803e70931558762a46d6d5f7e62936ff4ed79c5d318f8106c9a080eb`。
  - `CarPlay_ULTRA_UP_V31.zip`：`386152` B，SHA256 `064773c065306f0eec974892bfb26b09cdc1c884d4637fb42d84b535527e2830`（内含唯一纯 ASCII 文件 `31667039UP.vbf`）。

---

## UQ / V32（2026-12-29，自用纯有线全反馈合并修复版，离线验证通过，待实车验收）

- **版本与交付**：车上已装 `UP / V31`，顺位为 `UQ / V32`（历史跳过 `UO`）。`sw_version="UQ"`、`ApplicationVersion=32`、`BuildVersion="v1.0.4-UQ-V32"`、QML `version="V32"`、`PackageID=0x000000B9`、`sw_part_number="31667039"`、ApplicationName/磁贴 `"carplay ultra"`、`ViewProcessName="CarPlayUQ.exe"`；保留 `brand.ini=b"SL"`、Volvo 居中白铁标与 <local-user> 签名，无三指、无日志/U盘导出、群友版继续冻结。交付目录：`<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32`。
- **纯有线**：包内只有 `CarPlayUQ.exe` 与 `CarPlayUQRx.exe` 两台 EXE，不含 `CarPlayUQBt.exe`；View 不拉起无线/Bt，只保留精确匹配并清理旧 `SensusCarPlayBluetooth.exe` / `CarPlay*Bt.exe` 残留进程的能力。移除借原厂 DiPO MAC 的无线接管分支，始终以本机配对 MAC 呼叫；`readBlue()` 不写蓝牙心跳或 `shared::area->stop`，干净重启强制 `air.on=0`。
- **启动/重连/音频**：以真实状态机修复 `running==1` 被 45 秒保活与 `s.ms` 假进展掩盖的问题：新启动 18 秒点击保护，退出/停滞/失败可干净重启；后台 20/25 秒冷却，`manualStop`、物理 Home 离开和库工作一票否决。`readStatus()` 只认真实协议状态进展，25 秒无进展且未上线才转停滞。音乐流重连前 4.5 秒每 900ms 解除媒体静音，窗口后不再覆盖用户手动静音。
- **1:1 渲染与帧率**：110 主屏流保持 `748×856`，shader 恢复完整 UV，`GL_NEAREST`，布局可容纳时按原生像素居中；触摸映射恒等。111 仪表源/物理 plane 改为 `640×480` 全幅逐像素映射，`SrcX0=SrcY0=0, SrcW=640, SrcH=480`，不裁切、不拉伸、不抽样放大。`/info` 明确声明 **主屏 `maxFPS=50`、仪表 `maxFPS=30`**；接收与绘制链路无第二处 30fps 限帧。
- **仪表卡片与地图**：`safeArea=area(168,8,304,414)`；新增 `dim_edge.h`，在卡片胶囊区域固定深色近黑底/白字，转向卡向上桥接贴齐上黑框、ETA 向下桥接贴齐下黑框，只处理卡片区域，车辆蓝点与中间地图不变；夜间低亮度地图整帧直通。删除 per-map `nightMode`、appearance 强制字段和周期夜间请求，地图仍由 iOS/高德自动日夜。统一完整地图 URL 参数，处理手机 `suggestUI`（先 200 应答，约 350ms 后合并请求自己的完整参数 URL），MapWake 以帧计数增长确认活性，低帧率不洗相机、不交替裸 Root URL。
- **离线验证证据**：主屏 `748×856` 与仪表 `640×480` 数值映射 1:1、触摸恒等；真实 C++ 卡片像素测试中两种实测位置的原胶囊底 100% 转黑、白字亮部 p99.2=248、上下桥接行 Y≤6、蓝点/中间地图最大亮度差 0、夜间整帧字节一致；`cpflow` 52 项、`MapWake` 32013 项全过；真实 `watch()`/半开自愈仿真通过（20/80/140 秒最多 3 次，首帧到即显示）；ARM 交叉编译最终 **0 条 warning**，UN/UP 旧包哈希未变。
- **封包复验**：raw 与桌面最终 VBF 各独立 `check/info/unpack`，校验和/偏移/长度一致；整包精确 **21 文件**（app 18 = 14 个保留文件 + 2 个 EXE + Manifest + QML），14 个保留文件与 UN 逐字节一致，Manifest UTF-16LE BOM/无 CR/无 `ServiceProcessName`/无 E9，包内真实 Qt `preview.py --test` 与 V32 唤醒矩阵均通过。ZIP 仅含 ASCII `31667039UQ.vbf`，CRC 与解压哈希一致。
- **成品哈希**：`31667039UQ.vbf` = **382489 B**，SHA256 `b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b`；`CarPlay_ULTRA_UQ_V32.zip` = **366223 B**，SHA256 `63c00723ecebe728020dc5f470c17e1e49904865298933602cd77597054b46e3`。View SHA256 `2eb325f65728dfcfea51ec2ea4f8504295334855983f670c136b54223d12ee5b`；Rx SHA256 `2ba8d62ef4798add0eae14baab48126483c3b959cf14589625e8405197b9bb3b`。
- **实车边界与验收**：离线全绿不等于实车已验收。高德蓝线、巡航/全览视角最终由 iOS/高德在 111 窗口绘制；卡片所有导航状态的精确位置、上下衔接、50/30fps 实际出流、重启接管时序和重连解除静音仍需实拍/实听。FAT32 U 盘根目录只放本包，安装后完整重启 IHU，数据线保持插着再点图标；重点观察：①中控边缘完整且清晰、仪表无拉伸；②转向卡贴上边、ETA 贴下边且始终黑底白字、地图自动日夜；③仪表蓝线与全览/导航联动；④重启点图标与 Home 行为；⑤重连音乐是否恢复有声。S10/S11 压测继续冻结。
- **回滚**：UN 稳定回滚包仍为 `<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf`，SHA256 `a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2`，原样未改。

---

## UR / V33（2026-12-29，自用纯有线稳定候选版）

- 车上基线 UQ/V32，顺序递增 UR/V33；ApplicationVersion=33，sw_version=UR，BuildVersion=v1.0.4-UR-V33。
- 111 解码后统一像素处理，EGL/plane 两路径同时生效；顶框180x49（仅高度缩20%）、底框122x31，黑底白字刘海式圆角贴边。全幅UV、GL_NEAREST、640x480；plane.h与改码前逐字节一致。
- 中控物理尺寸恢复129x148，像素流748x856不变；111采纳suggestUI真实URL、去抖去重，稳定出帧后每个URL生命周期仅zoomDirection=1一次；safeArea保持UQ，不强制箭头下移。
- 真实重建帧/夜间/无卡/消失恢复及协议状态机测试全过；ARM无新增警告；raw与桌面VBF双解包均21文件、app 18文件，QML预览和唤醒矩阵通过。
- ETA剩余公里数可由独立iAP2 RouteGuidance通道提供，但当前纯有线接收器没有该传输层；用户明确取消蓝牙元数据方案，本包不接入蓝牙、不显示公里数，也不编造数值。蓝线联动、缩放幅度及高德实际表现仍需实车验收，故称稳定候选版。
- VBF `386170` B，SHA256 `b3db43c684a8bf90d8441629456d7dc5031bc181aae7ca1f19d94ca34129cb03`；ZIP `369916` B，SHA256 `e87a85aae2196ec1c2c5c88dfb4caf0226f16468e595c5eb87f1d6a7322e8eec`。

---

## US / V34（2026-12-29，自用纯有线稳定候选版）

- UR/V33被安装器拒绝；递增US/V34并同步全部内部识别，排除登记版本差异；ApplicationVersion=34，sw_version=US，BuildVersion=v1.0.4-US-V34。
- 111 解码后统一像素处理，EGL/plane 两路径同时生效；顶框180x49（仅高度缩20%）、底框122x31，黑底白字刘海式圆角贴边。全幅UV、GL_NEAREST、640x480；plane.h与改码前逐字节一致。
- 中控物理尺寸恢复129x148，像素流748x856不变；111采纳suggestUI真实URL、去抖去重，稳定出帧后每个URL生命周期仅zoomDirection=1一次；safeArea保持UQ，不强制箭头下移。
- 真实重建帧/夜间/无卡/消失恢复及协议状态机测试全过；ARM无新增警告；raw与桌面VBF双解包均21文件、app 18文件，QML预览和唤醒矩阵通过。
- 本包针对安装器拒绝递增并核验全部内部身份；不含蓝牙链路和剩余公里数，不编造数值；蓝线联动、缩放幅度及高德实际表现仍需实车验收，故称稳定候选版。
- VBF `386167` B，SHA256 `db490a0141638bfd137ef8b2ddcac363d05a7e4ab1f08a57c5adf5938817ba4c`；ZIP `369895` B，SHA256 `da3697412f34d1f5b818efb5e9a991d635f641102124fb0a2d9388d659d83cc8`。

---

## US / V34 group vocao（2026-12-29，群友版）

- 基于US/V34纯有线功能包，ApplicationVersion=34与sw_version=US不变；BuildVersion=CarPlayVocao-US-V34。
- Manifest 38处ApplicationName及View内CP_TILE_NAME均为carplay vocao；vocao原版居中Logo（SHA256 a989f7a87e6ea6c243fb1c91516444c1b3128d62fb277bab8387ec999bc22d33），brand.ini=GM。
- icon/app_pane/mini/tile/tile_icon右下角统一加JL标识，SD商店与OTA图标同步；NOTICE加入免费发布、谨防倒卖、许可证与刷写风险声明。
- 仅View因磁贴名称重编，Rx与自用US逐字节一致；不含Bt程序。真实帧、跟随状态机、QML预览/唤醒、raw与桌面VBF双解包均通过。
- VBF `433742` B，SHA256 `11809fd9fc2e85cec3866aefb6759d59753102a29b293f7f15859b8ede62689e`；ZIP `415683` B，SHA256 `674bb315566a5fc8170f52a7e76edbf6a2156682fd87ae1763ac000f33b51353`。自用Volvo US/V34包哈希未变。

---

## UU / V36（2026-12-29，自用全量深度取证 + V35 仪表修正候选包）

- 严格在 UT/V35 之后递增为 UU/V36（未跳 UV）：sw_version=UU，part=31667039，ApplicationVersion=36，ViewProcessName=CarPlayUU.exe，Rx=CarPlayUURx.exe，磁贴名 carplay ultra；PackageID 保持 0x000000B9（沿用 UN/V35 底包 Manifest 体系）。纯有线，包内无任何 *Bt.exe（staging 清掉底包全部 exe 后仅放回 View 与 Rx 两个 EXE），bluetooth.cpp 与 crypto.c 相对 V32 逐字节未动。
- 定位：全量深度取证 + 顺带实车验证本次 V35 仪表修正的一次性候选包；后续长期正式仪表版仍回到干净 UQ/V32 基线重做，不在取证/叠补丁包上直接演进为正式版。
- 全量深度取证（deepdump.h + main.cpp + QML）：启动页右钮“全量深度取证”（probe(7)）先同步最近日志与 forensic_state.txt，随后仅只读抓取进程/模块清单与内存 .mem 镜像（DiPO/DIMManager/HMIManager/Navi/QtArbiter 等优先）、磁盘原始 PE、ROM 保护库与系统图形库、所有 Qt 应用 QML/JS/ini/json/xml 配置与程序二进制到 U 盘 `\UH<数字>\SensusCarPlay\deepdump\`；检测到 CarPlay 活跃自动暂停保护，右钮运行中变“取消深度取证”（probe(8)，发 vCancel 优雅收尾），阶段码 5=完成 / 98=已取消 / 99=未识别到可写 U 盘，界面实时显示文件数、MB 与秒数；深抓期间禁止自动拉起 CarPlay 与左钮日志导出，完成后点 Logo 发 probe(1) 复位 manualStop 正常进 CarPlay。修复了 WinCE 下不存在的 wsprintfA（改用自带限长零 libc 的 BufA）、mkdirs(文件路径) 导致建目录占住目标路径（改 mkdirParent）、%ls 混用及 wsprintfW 多参数签名错误。
- 111 仪表按用户 V35 实车反馈修正：① 保留 V35 已居中的位置——像素画布 768x576 提到 896x672（精确 7/6 等比，且严格在 decoder.h/plane.h 的 w<=896, h<=1024 偶数硬上限内，避免 code 139 拒解码），safeArea 同步按 7/6 映射为 area(236,12,424,578)，左右边距均 236 精确对称；② 卡片黑框黑底白字与缩小——plane.h 在 paint() 写完离屏行之后、show() 翻页之前调用 cluster_cards::apply（仅作用仪表 640x480 ARGB 离屏缓冲，不碰 motion.pixels 解码缓冲与 GL 路径，也不碰中控主屏），白天亮地图下画 R=12 圆角纯黑外框、黑底并映射中性白字，蓝箭头高色度像素原值保留；同时修正 paint() 里 blue 误取 V 分量（bu[c[cc+1]]）导致蓝变绿的 bug（改 bu[c[cc]]+256）；夜间暗地图（mapLum<112）按安全策略直通不刷黑。白字缩小走双通道：画布 896x672（相对 640 输出 1.4 倍）+ widthPhysical/heightPhysical 110x83 改 144x108（精确 4:3），估算 640x480 输出字高缩小约 23.6%~28.6%；③ 原生状态跟随——cluster_follow.h 解析 suggestUI（仅接受 maps:/car/instrumentcluster 前缀，350ms 防抖、同 URL 不重发 showUI 保相机视角、不同 URL 冷却 3s、instructioncard 只刷关键帧不遮地图），去掉 V35 的 status->main>0 唤醒首帧门槛；中控主屏参数 896x1024 与 175x200mm 完全未动。
- 离线验证记录：ARM build.py ExitCode=0，CarPlayUU.exe=102,400 B、CarPlayUURx.exe=360,448 B（PE Machine 均 0x1c2，与已验 V35 一致），新增三模块 0 编译告警（findCard 栈帧经 static blv 调整低于 3900 B）；PC 上 test_cluster_cards / test_cluster_follow / BufA 实头文件单测全 0 失败；QML 原版 preview.py（仅改 expected_ver='V36'，Logo 像素中心 373.0,475.0）与新增取证真实鼠标点击矩阵全过；raw 与桌面 ZIP 内 VBF 双解包均为 21 文件/app 18 文件、与干净 V35 文件清单完全一致、逐字节匹配 staging、check/info 校验通过、无全角括号、原版 Volvo Logo 哈希 4f409852... 不变；UN 与 UQ 历史原包哈希复核未变。
- 云端备份 ZIP：https://aka.doubaocdn.com/s/l6nBuOXTK5 。主开发电脑本地目录：<LOCAL_USER>\Desktop\CarPlay_UU_V36取证与仪表\ 。本次因车上笔记本没电离线且 U 盘未插主开发电脑，未直接写入 U 盘（交由用户取 ZIP 内 VBF 拷入根目录或插回 U 盘后写入）。实车安装与仪表/取证效果待车上验证。
- VBF `396429` B，SHA256 `6ca9cc56b8e77840961af95bd9fa51f6a42858b821c4ef9c49c036a802df3ff7`；ZIP `379691` B，SHA256 `bfbd642064a4c2159adbfe1a4002038594ea35532d0006f412263ea75e22bd76`。

---

## UV / V37（2026-12-29，自用纯有线 CarPlay 修复 + 防重启安全深抓候选包）

- 严格在 UU/V36 之后递增为 UV/V37（未跳号）：sw_version=UV，part=31667039，ApplicationVersion=37，ViewProcessName=CarPlayUV.exe，Rx=CarPlayUVRx.exe，BuildVersion=v1.0.4-UV-V37-FIX，磁贴名 carplay ultra；PackageID 保持 0x000000B9（干净 UN 底包 Manifest 体系，app.conf 内 Version=37）。纯有线：包内只有 CarPlayUV.exe 与 CarPlayUVRx.exe，无任何 *Bt* 文件、无 btapi4.dll 导入/字符串；wall.h 与上游逐字节一致，bluetooth.cpp 与 crypto.c 相对 V32 未动。
- UU/V36 实车问题复盘（基于用户回传 14 个文件按 URL 独立下载核验）：① odbiornik*.txt 全部为 asked=200（手机 HTTP 200 应答）但 joined=0 即终止（最短 2.1s 结束，主文件 10791ms stopped by the app），View 侧仍对接收器做破坏性重启/停拉且 UU finder.h 非上游原版，未完成上游 Part1/2/3 借号接力；仪表相关仅有 map 0 (0x0)、second screen 0、map drawn=0，没有任何 111 流建立或 [dim] 帧日志。② probe(7) 深抓并发写 U 盘且未确保接收器退出即读拷（并存在深抓代码内误用带长度参数的 wsprintfW 调用风险），view.log 末三行出现两次 [stick] UH10: takes files 夹 [forensic] deepdump requested 后 IHU 重启。
- 本版修复：① finder.h 逐字节恢复上游原版（Part1 自有 deviceid → Part2 借原厂接收器 deviceid 引导手机 → Part3 借原厂 MAC 尾号广播，运行期 RAM 换 MAC 绝不写回磁盘 identity.bin）；View 对存活接收器绝不杀/不清状态/不重拉（shouldAutoRetryRx 仅在接收器进程真正退出且距上次启动 ≥20s 冷却才重拉），去掉破坏性 halfHeals，主屏无帧仅非破坏性 wantMain/forceKeyFrame/wantScreenResource 唤醒（不碰手动 Home 退出保护）。② deepdump.h 重写为纯磁盘直读采集器（删除全部 wsprintfW 改自带 wPut/join3W/wPutHex8 定长宽字符拼接；零 OpenProcess/ReadProcessMemory/TerminateProcess/stick::run 并发调用；CreateThread 独立 128KB 栈线程；先置 stop=1 纯内核进程表最多等 8s+500ms 确认接收器退出后才首次碰 U 盘；U 盘根 \SensusCarPlay\deepdump\ 输出 logs/binaries/sources/processes_modules.txt/filesystem_tree.txt/checkpoint.txt/README_RESULT.txt，支持 probe(8) 取消、增量续拷、256MB 低盘保护、仅跳过 \UH<纯数字> 自身输出目录；模块快照只针对白名单 DiPO/DIMManager/HMIManager/Navi/QtArbiter/CarPlay*Rx 等，绝不抓 filesys.exe/NK.exe）。③ 主屏恢复物理比例参数 748x856 px / 210x240mm（7:8 物理比，像素比偏差 <0.14%，decoder.h 上限 768x1024），使 iOS 主屏地图框纵向拉高、底部原生卡片占比缩小；仪表保留 V35 居中卡片位置 640x480 px / 144x108mm（4:3）、safeArea area(160,12,320,400)，黑底白字缩小、蓝转向箭头原样保留（夜间不刷黑），MapUrl 带 showSpeedLimit=no&maneuverLayout=topAligned 并保留原生 suggestUI 跟随与 cluster_follow/cluster_cards。
- 离线验证：ARM build.py 通过（CarPlayUV.exe=126976 B SHA256 de8f87fb...、CarPlayUVRx.exe=360448 B SHA256 d162beb3...，Machine 均 0x1c2）；Windows 主机 C++ 深抓沙盒 50/50、策略 18/18、卡片几何与 suggestUI 跟随测试 0 失败；Linux vm（g++ 11.4，ASan+UBSan 全开零报错）receiver 五模式 programs/yes/no/silent/air 全过（silent 实测 Part2 在 48.3s、Part3 在 73.2s 触发且 identity.bin 未被改写），phone.py 两阶段端到端全过（双屏 H.264 各 10 帧 + ffprobe 核验、44.1k/48kHz 音频加解密与丢包补偿、HID、日夜模式、屏幕/音频资源切换）；QML preview.py（expected_ver=V37，像素检测限定 brandLogo 矩形内并加圆形宽高比校验，实测中心 373.5,475.5 vs 期望 374,476 偏差 0.5px）与取证交互矩阵在 raw 与桌面 VBF 双解包目录各跑一遍全过；VBF check/info、21/app 18 文件逐字节、Manifest 版本与编码、原版 Volvo Logo 4f409852... 全过；UN 与 UQ/V32 历史包哈希未变。
- 云端备份 ZIP：https://aka.doubaocdn.com/s/NMKtNR4Fj5 。本地目录：<LOCAL_USER>\Desktop\CarPlay_UV_V37修复包\ 。离线验证通过，实车待验证（用户自行用 FAT32 U 盘单放 31667039UV.vbf 走原厂安装，装完完整重启 IHU 后测试）。
- VBF `415668` B，SHA256 `ee66fc642c9e8fab72f799f49657e7f752a53035765bf91ba6744688ba541cac`；ZIP `398687` B，SHA256 `521cb454fb34d949fefa7efe0fb50ac48260c21863bde4ccc5aff091f6da4949`。

---

## UW / V38（2026-12-29，自用纯有线 CarPlay 修复包：主屏字号、原生仪表恢复与首连/Logo/Home/残留四修）

- 严格在 UV/V37 之后递增为 UW/V38（未跳号）：sw_version=UW，part=31667039，ApplicationVersion=38，app.conf Version=38，QML version="V38"，ViewProcessName=CarPlayUW.exe，Rx=CarPlayUWRx.exe，BuildVersion=v1.0.4-UW-V38-FIX，磁贴名 carplay ultra；PackageID 保持 0x000000B9，PartNumber=49000185AA。纯有线零蓝牙：包内只有 CarPlayUW.exe 与 CarPlayUWRx.exe（无任何 *Bt* 文件），PE 导入表 View 仅 COREDLL/Qt5Core/Qt5Gui/Qt5Quick、Rx 仅 COREDLL.dll（无 btapi4.dll 导入），air.on=0，QML 无无线 probe(5)，无 map_link/缩放 hack、无三指手势；wall.h 与上游逐字节一致，dim.h 与 UV/V35 一致，bluetooth.cpp/crypto.c 与 V32 一致，deepdump.h/dump_safe.h/decoder.h 与 UV 一致（保留安全深抓 probe(7)/(8)/probe(2) 与取证页），接收器退出绝不自动写 U 盘日志（status.exported=0）。
- UV/V37 实车问题复盘（基于 U 盘深抓 9 日志 + 实车进程/端口证据，与用户上传 9 附件 SHA256 完全一致）：① 主屏物理参数 210×240mm（DPI 90.5）导致 748×856 像素满幅下字过小；② UV 自行改为 640×480/144×108mm + topAligned URL + cluster_cards/mapFollow/suggestUI 动态换 URL，导致巡航无卡片与仪表版式不对（plane.h 蓝通道 bu[c[cc]] 已正确，UV 巡航无卡片并非蓝通道错）；会话死后（status.now=0）CarPlayUVRx.exe 仍存活续推旧帧且持有 WFP 7000 入站阻断，造成仪表地图残留且后续点 Logo 连不进；③ 首连耗时约 65s（自有 MAC 阶段手机不认领原厂接收器），退出后点 Logo 卡 KEEP，物理 Home 后 1ms 内被磁贴回流 put()/wantFull/fullAgain 自动拉回全屏。
- 本版修复（相对 UV 仅改动 12 个文件：app.conf、preview.py、qml/main.qml、src/cpflow.h、src/finder.h、src/main.cpp、src/plane.h、src/receiver.cpp、src/session.h、tests/phone.py、tests/plane.cpp、tests/receiver.cpp）：
  1. 主屏保留 748×856 像素满幅 1:1（place 10,56 748×856）与正确蓝通道，物理参数从 210×240mm 改为 138×158mm（像素/物理宽高比误差 0.047%；相比 11:49 满意参考图 129×148mm 字号约为 93.7%，只缩小一点点，比 UV 明显放大）。
  2. 仪表完整恢复 V35 原生几何与 URL：768×576 px、110×83 mm、safeArea=area(202,10,364,496)，MapUrl 恢复 maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no（去掉 &maneuverLayout=topAligned）；删除 cluster_cards 黑白化贴片与 mapFollow/suggestUI 动态换 URL，保留 plane.h 正确蓝通道 blue=bu[c[cc]]+256 与双线性满幅缩放；receiver.cpp 仅在 status.now 为真时给 dim::lastAt 续命。说明：仪表左下角“位置”为车机原生图层，本包不删除。
  3. 连接与交互状态机（新 src/cpflow.h 纯函数，main.cpp/receiver.cpp/finder.h 统一调用）：首连 finder.h 先跑 6s 自有 MAC 窗口，未连上再借原厂 MAC（仅改 RAM，绝不写回磁盘 identity.bin，Linux silent 模式实测磁盘字节未变且结束时 Bonjour 引用清零），并增加连续 3 次 TCP connect 失败时的网络断链/重解析自愈（不误清 status->asked 最近 HTTP 应答码）。点 Logo 纯函数 logoRxAction 区分：活会话 KEEP、新握手 20s 内（status.ms<20000）KEEP、僵尸或超时干净重启（3s 防连点节流），清理后台旧 CarPlay*Rx.exe 不误伤 View/Bt/DiPO。物理 Home 保护：homeLeft 抑制标志 + layoutFullDecision + askFull() 总出口闸门覆盖全部后台计时器/wantFull/fullAgain/automatic()/whole.touched/restartingForAudio 自动全屏路径（对 UV 实车 view.log 2073–2082 行 Home 后 1ms 磁贴回流序列验证绝不拉回；仅点 Logo 或隐藏 ≥1.5s 后再点应用图标才恢复全屏）。会话退出兜底：曾建立过活会话且 status.now==0 持续 15s（endedRxShouldExit 14999/15000ms 边界验证）未恢复 → 走正常清理路径退出接收器以释放 WFP 7000 端口阻断与互斥体（不写 U 盘日志），让下次点 Logo 能干净重连。
- 离线验证（全部通过，实车待验证）：
  - Windows ARM build.py 交叉编译 rc=0，CarPlayUW.exe=126976 B（SHA256 b69c60630c280583b61453d01069ef4690270651f74f97f2a2ca015eae5784c7）、CarPlayUWRx.exe=352256 B（SHA256 593ea59b56cae8c2ca6496fccf71912c4f0d74fc5fe38e003b2d84572342e10d），PE Machine 均 0x01c2，所有源码 mtime 早于双 EXE。
  - Windows 本机 cpflow 单测 41/41 全过；Linux vm（g++ 11，ASan+UBSan 全开、串行零告警）通过：plane（含新增 768×576 输入缩放与纯蓝 ff2800ff/纯红 ffda0028 通道断言、显示平面安全归还/拒占保护）、cpflow 41 项、receiver 五模式 programs/yes/no/silent/air（silent 验证 6s 借号窗口、RAM 借原厂 MAC、磁盘 identity.bin 不变、refs 清零）、phone.py 有线 IPv6 与热点 IPv4（FOUR=1）两阶段端到端全过（验证 768×576 与 748×856 声明、safeArea、V35 原生仪表 URL、showUI+forceKeyFrame、640×480 SPS 流解析、48kHz/44.1kHz 音频与蓝牙来电声道切换）。
  - QML：preview.py --test（expected_ver='V38'，Logo 像素中心 373.5,475.5 对期望 374.0,476.0）与 test_uu_qml_forensic3.py 取证交互矩阵在 raw 与桌面最终 VBF 双解包目录各跑一遍全过。
  - VBF 结构：vbf.py check/info 通过，sw_version="UW"，raw 与桌面 VBF 双解包均 21 文件/app 18 文件、14 个非代码文件与干净 V35 基线逐字节一致、品牌品牌 Logo SHA256 前缀 4f40985233e62b9c 与 qml/brand.ini=b'SL' 不变、Manifest 仅 41 行改动且 UTF-16LE 无 CR、PackageID=0x000000B9、PartNumber=49000185AA、无 0x000000E9 与 ServiceProcessName；历史 UN、UQ/V32、UV/V37 三包哈希复核未变。
- 云端交付 ZIP（根目录仅 1 个 31667039UW.vbf，已下载回核 SHA256 一致）：https://aka.doubaocdn.com/s/IpdQ5dDIzq 。本地目录：<LOCAL_USER>\Desktop\CarPlay_UW_V38修复包\（含 31667039UW.vbf 与 CarPlay_ULTRA_UW_V38.zip）。安装方式：FAT32 U 盘根目录只放 1 个 31667039UW.vbf，走车机原厂“软件下载/安装”（安装时不插 iPhone，不用 Homebrew USB 安装器与 32218469 DATA 包），装后按常规重启 IHU 再测。离线验证通过，实车待验证。
- VBF `409665` B，SHA256 `41f7ec65c361a508548567ff4f65066e65b498dc012adf8e18574fec5b990146`；ZIP `393270` B，SHA256 `13c1246c9735dbe8e775efed6443b44b8f7cd23094984d3be4396f32462b8872`。


---

## UX / V39（2026-12-29，自用准最终版纯有线 CarPlay 修复包：点 Logo/首连自伤根治、仪表 Auto 跟随、彻底去除深抓与日志导出）

- 严格在 UW/V38 之后递增为 UX/V39（未跳号）：sw_version=UX，part=31667039，ApplicationVersion=39，app.conf Version=39，QML version="V39"，ViewProcessName=CarPlayUX.exe，Rx=CarPlayUXRx.exe，BuildVersion=v1.0.4-UX-V39-FIX，磁贴名 carplay ultra；PackageID 保持 0x000000B9，PartNumber=49000185AA。纯有线零蓝牙：包内只有 CarPlayUX.exe 与 CarPlayUXRx.exe（无任何 *Bt* 文件），PE 导入表 View 仅 COREDLL/Qt5Core/Qt5Gui/Qt5Quick、Rx 仅 COREDLL.dll（无 btapi4.dll 导入），air.on=0，wall.h 与上游逐字节一致。
- 最新上游源码在线交叉比对基准（2026-12-29 在线拉取，非本地旧源码）：klusekP/SensusCarPlay-Source `873b434d97f7d1029bb061bcd6e9daf0b2cb0034`（1.0.14-beta）、f-io/LIVI `40bacfa3ed8f330997cfdb5b993c34f5f6c4930a`、shihabal3amri/DiPlay `1586afea15f2bf2ee49c5e53e5bcf3747ce707a7`（0.2.23）。详细行号证据报告：`UX_V39_根因与最新源码交叉比对报告.md`。
- 问题一“是不是原生 CarPlay 在抢”定案：不是原厂 CarPlay 抢赢（wall.h 出站拦截一直生效），而是我们自己的 Rx 借原厂 MAC 撞车 + UW 把上游 pause=yes?8000:1500 改坏成 2500ms 反复打断建连 + 自研 changeModes resourceID=1 抢屏把 iPhone 逼退关闭主屏 110 流（UW 实车两次复现：抢屏后 14ms/18ms `main: closed by the phone`）。UX 修复：finder.h 永久纯自有 MAC（pairing::me.mac 只在 ask 中只读使用 1 次、绝不改写，无 part2/part3 借号、绝不 drop(0) 注销自有广播 ref[0]、announce() 仅在 !ref[0] 时补一次，与上游一致），恢复上游 pause=yes?8000:1500，保留网络异常自愈（connFails>=4 或 tries>=40 重解析、stage 2..4 卡 20s 重 browse）；彻底删除 wantScreenResource 与 resourceID=1 抢屏，全文件 changeModes 只剩音频 resourceID=2u；主屏 forceKeyFrame 按 klusekP session.h:753 对齐（screen[0].line!=None && wantMain && 1s 节流），不处理 suggestUI（实车 6 次 suggestUI 均为 83B 放歌空 URLs 通知，二进制不含 suggestUI）；点 Logo 按 logoRxAction 区分真活画面/新握手（保留 20s 内握手中会话与在显画面/音乐）与假活死会话（无主屏画面且 10s 无主屏帧则干净重启 Rx 后进全屏）。
- 问题二“仪表盘不跟随导航和巡航”（用户最优先）定案三重根因与修复：① 自动跟随发生在 iPhone 的 Auto 根路径内部，LIVI/DiPlay 最新源码证实 /map 锁死纯地图（DiPlay MAP 的 usesOfficialTurnCard=false）、instructioncard 只是转向卡页；UX 固定 MapUrl/MapUrlRoot 均为 `maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no&maneuverLayout=topAligned`（根路径无后缀），永不切换 URL，源码与 Rx 二进制均不含 instructioncard 或 /map 路径。② 拉流时机过早（UW 在屏幕归车机 screen:2、主屏 0 帧时拉 111 导致 iPhone 锁定浅蓝胶囊占位视图）：恢复 `status->now && status->main>0`（主屏已有画面帧）门控后才唤醒 111，与上游 main_stream_ready 对齐。③ 假确认（Stream::end 不清 count 残留跨会话帧数 + 初始占位帧误判）：新增 `src/mapwake.h`（纯 C++ 状态机），Stream::end() 清零 count，新主屏 111 流递增 mainStreamSerial 触发重置确认，`MapWake` 只认当前会话建流后新增的帧数确认，未确认每 5s 最多重试 4 次 showUI + forceKeyFrame，已确认后 45s 无帧且 60s 未请求才补一次；永不返回切 URL 动作。111 参数对齐用户最满意的 UQ 13:49（IMG_4953）：640×480 px、110×83mm、safeArea area(168,8,304,414)（转向卡顶部居中，不压左下原生速度表），plane.h 逐字节未动保持纯 1:1 零缩放拷贝；左下角原生“位置”属车机原生图层不承诺删除。
- 主屏扁平字小与 UI/音频保留：主屏恢复 V35 实车验证（17:01 满幅高德、字卡适中）的 `896×1024 px @ 175×200mm`（像素与物理宽高比误差 0.0000%，物理尺寸不落在 iOS 缩字号区间），decoder.h Motion 上限 Width=896 同步对齐，平面 1:1 或等比 contain 显示。音频优化完整保留（voice.h/lent.h/mix.h/receiver.cpp 与 UW 逐字节 SHA256 一致，音频 resourceID=2 切换未动）；UI 完整保留原版 Volvo 铁标（SHA256 4f40985233e62b9c...）、纯黑启动页、右上 V39 版本号、<local-user> 署名、中文状态提示与触摸、点 Logo 进入全屏。
- 彻底去除导出日志与深度挖数据（用户最终版硬指令）：QML 删除左钮“导出日志到U盘”（logExportBtn/probe(2)）、右钮“全量深度取证”（progExportBtn/probe(7)(8)）和 forensicStatusText 状态行及相关属性/文案；main.cpp 的 onProbe 收敛为仅放行 `1`（点 Logo 进入）和 `0x1000000..0x2000000`（CarPlay 画面触摸），其余全部直接 return——连同隐藏的 probe(3) 停止、probe(4) wipe 擦除、probe(5) 蓝牙测试、隐藏 probe(6)/libraries.h 抓取 HMIManager.exe/DIMManager.exe 进程内存 .bin 镜像并拷 U 盘、夜间模式内部探针及 forensic_state.txt/car_main.qml 导出、stick::run 拷 U 盘全部物理移除；删除 `src/deepdump.h`、`src/dump_safe.h`、`src/libraries.h`、`src/wipe.h` 四个头文件。Rx 仍保持 `status.exported=0` 退出绝不写 U 盘日志，日志仅写车机内部 data 目录并自动截断。启动自启保留（开机 1.5s 后若用户未主动按 Home/停止且非音频重启中则直接进入）；物理 Home 保留不拉回（4s 内非用户点击离开全屏立即锁 homeLeft，桌面磁贴回流在 Home 后 2.5s 内不拉回；用户在桌面停留超 2.5s 后重新点应用图标才直接进全屏）。
- 相对 UW 源码差异：仅新增 `src/mapwake.h`；删除 4 个深抓头文件；修改 8 个文件（`app.conf`、`preview.py`、`qml/main.qml`、`src/cpflow.h`、`src/decoder.h`、`src/finder.h`、`src/main.cpp`、`src/session.h`）；其余全部源码与 UW 逐字节一致。纯有线无三指手势，identity.bin 只读不改，S10/S11 压测永久冻结未做。
- 离线验证（全部通过，实车待验证）：
  - Windows ARM build.py 交叉编译 rc=0：CarPlayUX.exe=81920 B（SHA256 `f97fda1df0707bce5f2cbc247bee7161ce01bf67b36acb7bb27f9e9eda4c2079`）、CarPlayUXRx.exe=352256 B（SHA256 `0b5fa86ee9f9f292c68dcb57c305c4c38ae94d28311aa86ae2f2b41cfe4d9660`），PE Machine 均 0x01c2，源码 mtime 均早于 EXE；View/Rx 二进制与包内 QML 无深抓导出字符串、无 CarPlayUXBt 字符串、无借 MAC 日志字符串。
  - C++ 纯逻辑单测（logoRxAction、layoutFullDecision、shouldAutoRetryRx、nameIsReceiverProcess、endedRxShouldExit、MapWake）6,415 项断言全过；zig `-fsanitize=address,undefined` 下 6,415 项同样全过零内存错误。
  - QML：preview.py --test（expected_ver='V39'，Logo 像素中心 373.5,475.5 vs 期望 374.0,476.0，断言取证按钮对象不存在、原按钮区域真实鼠标点击零信号）与 test_ux_qml_matrix.py（80 组运行状态组合无深抓文案、原按钮区域惰性、Logo 点击发 probe(1)+wantsFullScreen）在 raw、桌面 VBF、桌面 ZIP 提取 VBF 三处解包目录各跑一遍全过且未污染目录文件数。
  - VBF 三重解包验证：vbf.py check/info 通过（sw_version="UX"），21 文件/app 18 文件与 staging 逐字节一致，14 个非代码文件与干净 V35 基线一致，Manifest UTF-16LE 无 CR、38 处 carplay ultra、ApplicationVersion=39、PackageID=0x000000B9；历史 UN、UQ、UV、UW 四个包哈希复核未变。
- 云端交付 ZIP（根目录仅 1 个 31667039UX.vbf，已从云端 URL 下载回核 ZIP 与 VBF 哈希完全一致）：https://aka.doubaocdn.com/s/bg60OrSP0k 。本地目录：`<LOCAL_USER>\Desktop\CarPlay_UX_V39修复包\`（含 31667039UX.vbf、CarPlay_ULTRA_UX_V39.zip 与 UX_V39_根因与最新源码交叉比对报告.md）。安装方式：FAT32 U 盘根目录只放 1 个 31667039UX.vbf，走车机原厂“软件下载/安装”（安装时不插 iPhone，不用 Homebrew USB 安装器与 32218469 DATA 包），装后完整重启 IHU 再测。回滚：用同流程安装 UQ/V32 稳定包（或 UW/V38）覆盖即可。离线验证通过，实车待验证（先出自用版，群友版等自用实车验收后再出）。
- VBF `376303` B，SHA256 `a5992cf70c57e91049cb913754e90dfef96cf1b7845ea09bdc3525795b35bea5`；ZIP `359914` B，SHA256 `45f331f018d66849819e620c68a11fc84ad3d29129f1949f34e3796c1a1b588e`。

---

## UY / V40（2026-12-29，自用稳定版纯有线 CarPlay 修复包：三家上游源码对比后彻底回归 klusekP 原版路线）

- 严格在 UX/V39 之后递增为 UY/V40（未跳号，且高于用户车上实际误留的 UW/V38）：sw_version=UY，part=31667039，ApplicationVersion=40，app.conf Version=40，QML version="V40"，ViewProcessName=CarPlayUY.exe，Rx=CarPlayUYRx.exe，BuildVersion=v1.0.4-UY-V40-UPSTREAM，磁贴名 carplay ultra；PackageID 保持 0x000000B9，PartNumber=49000185AA。纯有线零蓝牙：包内只有 CarPlayUY.exe 与 CarPlayUYRx.exe（无任何 *Bt* 文件），PE 导入表 View 仅 COREDLL.dll/Qt5Core.dll/Qt5Gui.dll/Qt5Quick.dll、Rx 仅 COREDLL.dll（无 btapi4.dll 导入），disableBluetooth→letGo=1 释放逻辑保留。
- 上车“上次 UX 实测问题依旧”的真实根因核查（来自用户实车 view.log 与 22:15–22:18 照片交叉证据）：22:15–22:18 日志无 V39/zombie 指纹、反而含 UW 专属 `probe(1): stale/ended/dead receiver` 与 `screen resource` 记录，解码帧为 748×856（UW 参数）而非 UX 的 896×1024——**车上当时实际运行的是 UW/V38，桌面 UX 包根本没在车上生效**（疑似 U 盘残留多个 .vbf 被安装器连续安装回滚）。UY 所有点 Logo/探活日志统一加上唯一指纹 `UY/V40 probe(1):`，Rx 启动打印 `UY/V40 upstream-klusekP`，方便任何日志一眼确认是否真跑 UY；同时在安装说明中强令 U 盘根目录只保留唯一一个 `31667039UY.vbf`。
- 三家已跑通上游源码级对比结论：① **klusekP/SensusCarPlay**（commit `873b434d`，C++，同平台 Sensus IHU 3.2，本项目代码同源 fork）：仪表走 Auto 根路径 `maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user`，巡航/导航切换与转向卡全部交给 iPhone 原生绘制；`display` 声明 `uiAppearanceMode/uiAppearanceSetting/mapAppearanceMode/mapAppearanceSetting` 四键全 0 + `nightMode=false` + 从不主动发 `setNightMode`。② **LIVI**（Rust，commit `40bacfa3`）：默认拉 `/map` 纯地图 + 车机自绘卡片，转向数据来自 iAP2 主机导航路由通道（纯有线 AirPlay 接收器无此已跑通数据链路，移植风险极高）；对 `suggestUI` 仅打印忽略。③ **DiPlay**（Kotlin，commit `1586afea`）：自绘卡转向数据来自比亚迪仪表总线（离开比亚迪无数据源），但其 `AirPlayConfig.kt:115-121` 源码注释明确证实：声明四键全 0 自动外观后，部分 iOS 版本 CarPlay 会**不响应手动 `setNightMode`**——交叉印证 klusekP“四键全 0 + 不主动发 setNightMode”比自创手动日夜切换更稳定。故 UY 选择 klusekP 原版路线作为主干，彻底放弃自创参数与状态机。
- UY 具体修复（逐项对应用户反复提出的问题）：
  1. **仪表盘导航与巡航/自动切换**：`src/dim.h`、`src/plane.h` **整文件与 klusekP 逐字节相等**（恢复上游 Top=34/Lines=380/Scissor(0,66,640,380)、`area(88,42,464,370)` 几何绑定、仅对 640×480 帧 1:1 像素拷贝 NV12→ARGB 且严格拒绝非 640×480 分辨率帧，删除 UX 任意分辨率双线性拉伸）；`session.h` 的 `display()`、`askMap()`、`onEvents()` 与 `step()` 拉流段**与上游逐字相等**；固定 MapUrl 为根路径 Auto URL，删除 `MapUrlRoot`/`askMapTarget`/`mapwake.h`（整文件删除）/`maneuverLayout`/`mainStreamSerial`/`MapWake` 重试唤醒/`suggestUI` 去抖刷新——仪表流拉起后不再由车机侧任何自创逻辑改 URL 或乱发命令，完全交 iPhone 在根路径内自动跟随巡航/导航（官方实车验证对象为 Apple Maps / Google Maps，高德在退出导航时能否完全自动切回巡航以实车表现为准，已在交付说明如实标注）。
  2. **点 Logo 回不来、误杀活 Rx、Rx 自杀**：删除 UX 自创 `endedRxShouldExit` 与 `EndedRxExitMs`（Rx 后台 `status.now==0` 永不 15s 自杀）；`logoRxAction` 只看 `rxProcessAlive` 与 `statusNow`（进程活着绝不走 RestartClean，`LogoKeepLive` 与 `LogoKeepHandshaking` 两分支都置 `wantMain=1; resumed=true;` 并拉全屏 `state(1)`）；保留 `shouldAutoRetryRx`（仅在 Rx 真退出且过冷却期后自动重生）与 `layoutFullDecision`/`homeLeft` 物理 Home 锁存防强拉回保护。
  3. **Bonjour 卡死需插拔 iPhone**：`finder.h` 删除 `begins>=120` 十分钟硬上限；新增 `-65563/-65568/-65570` 致命 mDNS 错误触发的 `bonjourFatal` 一次性整体清理所有 `ref` 引用、清零 `stage/tries/asked/began/begins` 并置 `status->problem=4` 的干净重建机制（配合上游 `begins` 5s 节流避免每 100ms 刷屏）；保持上游邀请节奏 `pause=yes?8000:1500`、`if(joined) tries=1,pause=3000`、`connFails>=4 || tries>=40` 重解析与 stage 2..4 卡 20s 安全网；**严禁借原厂 MAC**（`pairing::me.mac` 只在 `ask(pairing::me.mac)` 中只读出现 1 次，从不改写）、**严禁 `changeModes` 抢屏幕 `resourceID=1`**（全文件 `command("changeModes"` 仅音频 `change()` 中 1 处且 `"resourceID",2u`）。
  4. **主屏字小/比例扁/黑框**：主屏参数恢复上游 `748×856 px @ 129×148 mm`（像素/物理宽高比误差 0.2536%），`decoder.h` 缓冲上限回到上游 `Width=768, Height=1024`；彻底删除 `main.cpp` 的 `fitVideo()` 及 `set("videoX"/"videoW"/...)` 内缩黑框逻辑，恢复上游 `hw::where = hw::Rect{ place.x, SCREEN_H-place.y-place.h, place.w, place.h }`；QML `carplay` 在 `videoW=0` 下满铺 `place` 且触摸 `m.x*mainWidth/width` 严格 1:1 映射（`preview.py --test` 触摸与 letterbox 映射断言全过）。
  5. **日夜异常**：外观四键全 0 交 iPhone 自动跟随日夜，删除 `night`/`nightFlag`/`wantNight`/`nightSent` 及 `receiver.cpp` 中 `quiet::night()` 强写 `session::wantNight` 的所有代码，二进制中不含 `setNightMode` 字符串（主动发送为 0）。
- 保留项：原版黑白 Volvo Logo（`brand_logo.png` SHA256 前缀 `4f40985233e62b9c`）、`brand.ini=b'SL'`、<local-user> 手写署名、右上角纯版本号 `V40`、无任何多余按钮/三指手势/U盘日志导出/取证；14 个非代码资源文件与干净 V35 基线逐字节一致；音频 `voice.h`/`lent.h`/`mix.h`/`export.h`/`programs.h` 与 UX 母本逐字节一致。
- 相对 UX 源码差异：删除 `src/mapwake.h`（无新增文件）；修改 11 个文件（`app.conf`、`preview.py`、`qml/main.qml`、`src/cpflow.h`、`src/decoder.h`、`src/dim.h`、`src/finder.h`、`src/main.cpp`、`src/plane.h`、`src/receiver.cpp`、`src/session.h`）。
- 离线验证（全部通过，实车待验证）：
  - Windows ARM `build.py` 全量干净交叉编译 rc=0（12.8s）：`CarPlayUY.exe`=81920 B（SHA256 `94a1c93608bcbdb90793d57e6e6837ebb14b5aaa16e77ddde0707f06aed0a772`）、`CarPlayUYRx.exe`=344064 B（SHA256 `5102d123b9b5bc1706a462337d15406e6baeec0ecb835074be95dd575465d964`），PE Machine 均 0x01c2，源码 mtime 均早于双 EXE；View/Rx 二进制均含 `UY/V40` 唯一指纹、不含 `btapi4.dll`、无 `CarPlayUYBt` 字符串、无 `maneuverLayout`/`instructioncard`/`/instrumentcluster/map`/`setNightMode`/借 MAC 字符串，且 `maps:/car/instrumentcluster` URL 字面量在 Rx 中仅 1 处。
  - C++ 纯逻辑单测（`logoRxAction` 全 1024 组合穷举、`layoutFullDecision` Home 锁存/bounce/超时恢复、`shouldAutoRetryRx`、`nameIsReceiverProcess` 等）1,563 项断言全过；zig `-fsanitize=undefined -fno-sanitize-recover=all` UBSan 下 1,563 项同样全过。S10/S11 压测持续冻结未做。
  - QML：`preview.py --test` 与 `test_uy_qml_matrix.py`（80 组状态组合、无取证导出按钮、`version == 'V40'`、Logo 点击发 `probe(1)`+`wantsFullScreen`）在 raw、桌面 VBF、桌面 ZIP 提取 VBF 三处解包目录各跑一遍全过且不污染目录（保持 21 文件）。注：本机沙箱离屏 Qt `QFontDatabase` 可用字体数为 0，截图文字均回退为方框字形，QML `versionText.text` 已断言等于 `'V40'`。
  - VBF 三重解包验证：`vbf.py check/info` 通过（`sw_version="UY"`、`sw_part_number="31667039"`，checksums/offsets/sizes all agree），21 文件/app 18 文件与 staging 逐字节一致，Manifest UTF-16LE 无 CR、38 处 `carplay ultra`、`ApplicationVersion=40`、`ViewProcessName="CarPlayUY.exe"`、`PackageID=0x000000B9`、`PartNumber=49000185AA`；历史 UN、UQ、UV、UW、UX 五个包哈希复核未变。
- 云端交付 ZIP（含 `31667039UY.vbf` 与 `安装必看.txt`，已从云端 URL 实际下载回核 ZIP 与内部 VBF SHA256 与本地完全一致）：https://aka.doubaocdn.com/s/zxfzTPEIXE 。本地目录：`<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包\`（含 `31667039UY.vbf`、`CarPlay_ULTRA_UY_V40.zip`、`安装必看.txt`）。安装关键：U 盘根目录必须删除全部旧 `.vbf` 只放唯一一个 `31667039UY.vbf`，退到车机原生主页（不处于 CarPlay 全屏）走原厂软件安装，装后彻底断电锁车休眠 2–3 分钟再上车，先看右上角 `V40` 再测。回滚：U 盘清空后只放 UQ/V32 稳定包走同流程覆盖。离线验证通过，实车待验证（先出自用版，群友版待自用实车验收后再出）。
- VBF `373726` B，SHA256 `e0a5acda10d7202b999146defefad5d4068846526a21ddc695fd666a4d6f99fb`；ZIP `359727` B，SHA256 `d86cf3654355ac409440f5beb3065abafaef75238e94216d619434c28584a7fc`。

---

## UZ / V41

- **状态**：重做定稿（2026-12-30 上午，纯上游 `luka-dev` 逐字逻辑），覆盖桌面旧 UZ 文件但**尚未实车安装**（车上仍为 UY / V40）。
- **作废旧包说明**：2026-12-30 00:33 曾产出同名 UZ/V41 包（内含自创 `MapClusterPolicy` 状态机，VBF SHA256 `b91752a1...`、ZIP `0b18d04a...`，旧云端链接 `https://aka.doubaocdn.com/s/HE7pJpRQcy`）。**该旧包永久作废、禁止安装**。因它从未装上车，按“车上已装 UY/V40、未上车字母可复用不跳号”规则沿用 UZ / V41。
- **最终包 BuildVersion**：`v1.0.4-UZ-V41-LUKADEV`（`ApplicationVersion=41`，`sw_version=UZ`，启动页右上角 `V41`）。
- **最终包哈希**：
  - `31667039UZ.vbf`（375024 B）SHA256 `56a956fa63ad4f3438b0e042c382be91f648d722278473da3b7d2b5265f2bdc8`
  - `CarPlay_ULTRA_UZ_V41.zip`（363899 B）SHA256 `fc106247176aaaf25a3e97c01d3bcabfd1a7cf50e58ae54af5560d20786f0b93`
  - `CarPlayUZ.exe` SHA256 `dd0a16ac1e53afe814de3d1a410f4bf334f70d945484a391faa651d90602e80d`；`CarPlayUZRx.exe` SHA256 `b590b81d42dd6a652b175242e246b7d7823b8091bd5db278d537ead44c745791`。
- **核心逻辑（零自创状态机/定时器，全部删除 `MapClusterPolicy` 及其 600ms 延迟、3 次盲补、400ms 消抖、2000ms 节流）**：
  1. `/info` 根字典 `altScreenSuggestUIURLs` 4 项（`maps:/car/instrumentcluster`、`.../map`、`.../instructioncard`、`maps:/`），照抄 `luka-dev` `build_suggest_urls`；副屏 `display()` 内不写该键。`enabledFeatures` 仅 `viewAreas` + `altScreen`（无 `uiContext`）。
  2. `/command` 控制通道 `suggestUI`（对应 `luka-dev` `alt_on_control` L3688-3745 / `AirPlayReceiverSessionControl`）：先同步回 HTTP 200，再判断 `committed`（`events.line!=None && status->now && screen[1].line!=None && screen[1].wanted`，对应上游 `gen!=0` 111 代次已建立，**不要求已出首帧、不自加 count 限制**），满足即调 V40 原生 `askMap()`（`showUI{uuid,url}` + `forceKeyFrame{uuid}`），无消抖/无 15s 抑制，上游来几次发几次；未建流只记日志 `deferred to first-IDR`，`suggestUI` 分支不发 `setNightMode`。
  3. `first-IDR`（`screen[1].count` 由 0 变正触发一次，`count==0` 重新武装，`endSession` 复位 `mapKicked`）：按 `luka-dev` L2033→L2035 严格顺序先 `askMap()`（`showUI`）后 `mapNight(true)`（带副屏 uuid 的 `setNightMode`，CFBoolean）。
  4. 场景 URL：`maps:/car/instrumentcluster?showSpeedLimit=no&showCompass=no&showETA=yes&maneuverLayout=topAligned`（itemType 3 地图+卡片，`topAligned` 上转向下 ETA，苹果/高德各自导航各自出卡、不共存）。副屏 `safeArea=area(238,34,165,380)`（顶贴上框 y=34、底贴下框 y=414、宽 165px 协议最小卡盘、两卡同宽，窄框居中 Layout 1 门槛 `0.3*380=114>102.4` 验算达标），副屏 `nightMode` 为 CFBoolean `true`、根 `nightMode` 为 `false`（只让仪表走深色白字主题，不强制中控变黑；高德自绘底色/字体/圆角框型属协议边界）。
  5. 中控主屏：`134×153mm` 物理、`748×856` 像素、`maxFPS=50`；仪表 `640×480 @ 110×83mm`、`maxFPS=30`。`dim.h`/`plane.h`/`wall.h` 与 klusekP 上游和 V40 逐字节一致，不抢 `resourceID=1` 屏幕资源（`changeModes` 仅音频 `resourceID=2`）。
  6. 纯有线零蓝牙：包内仅 `CarPlayUZ.exe`、`CarPlayUZRx.exe`（无任何 `*Bt*`、`btapi4.dll`），无 U 盘日志导出/取证功能，点 Logo 进全屏、物理 Home 退出不强拉回，保留沃尔沃原版 Logo 与自用 `brand.ini=b'SL'`。
- **离线验证**：源码门禁、从 `session.h` 提取真实代码块编译的 Host 单测（plain + UBSan，7 场景 + 60000 次随机模糊测试）、`cpflow` 1563 项回归、PE 导入表/字符串检查、三处独立解包（raw/桌面/ZIP）21 文件逐字节一致与 `vbf.py info` 校验、三处 QML `preview.py --test` 与 80 组矩阵、UN/UQ/UV/UW/UX/UY 历史包 SHA256 保护，全部 PASS（`real_car_verified=false`）。
- **回滚**：UY / V40 原包未变（`31667039UY.vbf` SHA256 `e0a5acda...`，云端 `https://aka.doubaocdn.com/s/zxfzTPEIXE`）。

---

## VA / V42

- **包名与版本标识**：`31667039VA.vbf`（桌面目录 `<LOCAL_USER>\Desktop\CarPlay_VA_V42修复包\31667039VA.vbf`，SHA256 `a4ccd32ccc298e2e8675852f9249473e9777d931f90d1006665bdabdec1edd08`，376695 字节）；ZIP `CarPlay_ULTRA_VA_V42.zip`（SHA256 `536306e4973712755fd408534b5c58fec805542902a38fe276e23a0b00722872`）。`sw_version = "VA"`，`ApplicationVersion = 42`，`BuildVersion = "v1.0.4-VA-V42-UPSTREAM"`，QML `version: "V42"`，包内 `CarPlayVA.exe`（SHA256 `f1cb62c35ce441d4c382f3348c5cef1c547fd48da297ff252e6b059ec5c771a6`）+ `CarPlayVARx.exe`（SHA256 `b2ee9890a058d783648bf4b369fcbf0d3ee23d31f6bf768b6b8a4ad0fb141691`），自用沃尔沃原版 Logo 版（`brand.ini=b'SL'`，`brand_logo.png` sha256 前缀 `4f40985233e62b9c`），商店名 `carplay ultra`。
- **相对 UZ/V41 修改范围**：仅 8 个文件变化（`app.conf` 仅 `Version=42`、`preview.py` 仅 `expected_ver='V42'`、`qml/main.qml` 仅 `version: "V42"`，以及 `src/finder.h`、`src/cpflow.h`、`src/main.cpp`、`src/receiver.cpp` 版本串、`src/session.h`）；相对 UY/V40 无新增/删除工程文件，其余 `src`/`qml` 文件与 UZ 逐字节一致。
- **有效修复 3 项（用户明确撤回音频项，音频零改动）**：
  1. **Logo 进全屏 & 不插拔冷启动点 Logo**：`src/finder.h` 直接覆盖为 klusekP 官方 `998f5f5e` 原版，仅 `Second/Third` 由 `40000/65000` 改为 `10000/35000`（Part 2 时长仍为官方 25 s，Part 3 起 mDNS 换 `factory` 并 `announce()` 引导手机主动连 52100，part 在进程内粘滞保持、只改内存 `pairing::me.mac`/`macText` 不写 `identity.bin`；移除补丁期 `bonjourFatal`/`connFails` 改动；`wall.h` 未动）。`main.cpp`/`cpflow.h`：活 Rx 未出画面且启动未满 90 s 绝不因点 Logo 被杀（`LogoKeepHandshaking`），`status.now` 且主画面 30 s 内有活动也保留，僵尸（空闲 ≥30 s）或超 90 s 无会话才允许清理重启（冷却 20 s/45 s），同次点击 600 ms 去抖，`autoFullUntil` 延长至 90 s 使晚到的 110 自动拉全屏；自动路径（1.5 s 自启、死进程重试）传 `explicitUser=false` 并尊重 `homeLeft/manualStop`，物理 Home 不强制拉回。
  2. **高德仪表导航与巡航（luka-dev 官方 `altscreen_hook.c` 对照）**：`/info` `extendedFeatures` 加 `altScreen`/`viewAreas`（SETUP `enabledFeatures` 仍严格只有 `viewAreas`+`altScreen`，无 `uiContext`），`displays` 与 `displayPanels` 各自独立建树、`uuid`/`uid` 一致、补非空 `initialVideoStreams`（真实 `uuid`、`zIndex=0`）、副屏加 `name="Instrument Cluster"`、`properties=["Instrument Cluster","showsInstruments"]`（`displayLocation=0` 仪表视角）、副屏按上游省略 `primaryInputDevice`/`features`（主屏 `features=10`/`primaryInputDevice=1` 原样不动），副屏 `initialURL` 为 Right URL。`showUI` 严格两步：先发 Right URL `maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no`（prime），收到本 CSeq 响应（或同步失败/5 s 超时后由后续触发）后链一次 Center URL `maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no`（链深 ≤2，CSeq 精确匹配、代次 `gen` 在 111 SETUP 提交与 TEARDOWN/endSession 隔离）。`/command` 的 `suggestUI` 先回 200 再 `onSuggestUI`（不发 `mapNight`），first-IDR 首帧触发一次 `onFirstFrame` 后 `mapNight(true)`（副屏深色、根 `nightMode=false`）。苹果/高德共享 `maps:` 命名空间，前台谁导航出谁卡、不共存。
  3. **转向卡与 ETA 卡（苹果与高德各自导航各自出卡）**：副屏 `safeArea = area(168,34,304,380)`（`viewAreas[0].safeArea` 槽位，`drawUIOutsideSafeArea=false`）。纵向沿用 UZ 实车贴顶（y=34）贴底（底 414）实测位置且 `safeH=380>202` 满足 ETA 门；横向 304 使 iOS Layout 1 卡盘宽 `clamp(304,165,300)=300`（与 UQ 实拍 IMG_4953 实测 300 源像素一致、完整文字无 `...`，对比 UZ `area(238,34,165,380)` 被钳到 165 只剩橙色 `i` 与省略号），中心 x=320、卡盘 x≈170..470 位于可见 `x=88..552` 内不压两侧表盘。转向卡与 ETA 同一卡盘同宽同大小。协议边界：副屏 `nightMode=true` 深色下苹果深底白字，高德深色卡为深石板灰底白字（协议无法强制纯黑像素底）；纯巡航无目的地时无转向/ETA 卡属正常。
- **音频零改动证明**：`session.h` 改动的 37 行中 0 行落入 192 行受保护音频代码区间（音频段连注释逐字节与 UZ 相同），`voice.h`/`lent.h`/`route.h`/`mix.h` 与 UZ 哈希一致（`080438fd…`/`ee34c124…`/`b29ba6ad…`/`c92ff00c…`），真编译 `info()` 输出音频段与 UZ `info()` 深度相等（`audioOutputFormats=0x8000` 保留）。
- **离线验证**：Host 单测（普通 `-O2` + UBSan 全过：`logoRxAction` 280 组网格与 90 次冷启动连点风暴、Home/去抖/自动重试、`MapShowUi` 场景 A–F 与 200,000 次含随机同步失败的模糊测试严格验证 ACK 至多触发 1 条 Center 且非在途 chain=1 绝不触发；真实 `info()` bplist 9095 B 编解往返共 577 对象+键（上限 1280）并逐项核验字段与音频对拍）；ARM PE（machine `0x01c2`）与导入表检查（Rx 仅 `COREDLL.dll`，View 无蓝牙 DLL）；`vbf.py` `check`/`info` 通过；原始 VBF、桌面 VBF、ZIP 内 VBF 三处独立解包各 21 文件（`app` 18 个）逐字节一致、无 `*Bt*`/`btapi4.dll`；三处 QML `preview.py --test`（Logo 像素居中偏差 ≤0.5 px）与 80 组无取证矩阵 + Logo 点击测试全过；历史 UN/UQ/UV/UW/UX/UY 包 SHA256 与 UZ/UY 基线工程未变。状态：`offline_verified=true`，`real_car_verified=false`（离线验证通过、待实车验收）。
- **回滚**：UY / V40 原包未变（桌面 `<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包\31667039UY.vbf`，SHA256 `e0a5acda10d7202b999146defefad5d4068846526a21ddc695fd666a4d6f99fb`；云端 ZIP `https://aka.doubaocdn.com/s/zxfzTPEIXE`）。

