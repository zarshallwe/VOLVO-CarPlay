CarPlay Ultra — VE / V46 自用沃尔沃原版 Logo 版（离线验证通过，待实车测试）
安装前请通读（2 分钟）

一、版本与品牌识别（大小写已核验）
- 包内固件文件：31667039VE.vbf（sw_version = "VE"，ApplicationVersion = 46，BuildVersion = "v1.0.4-VE-V46"，part = 31667039，PackageID = 0x000000B9，与 UY/VD 同一安装位置）。
- 商店磁贴 / Manifest / 应用显示名统一正规写作：CarPlay Ultra（C、P、U 大写，中间一个半角空格；全包代码、Manifest、QML、二进制均已断言不含小写 carplay ultra）。
- 启动页右上角小字版本号：V46（代码内版本日志标识同步为 VE/V46，文件名 CarPlayVE.exe / CarPlayVERx.exe）。
- 纯有线版本：包内只有 CarPlayVE.exe（界面 View）与 CarPlayVERx.exe（协议接收 Rx）两个 EXE，不含任何 Bt.exe / btapi4.dll、PE 导入表无蓝牙 DLL，纯有线链路（收到 disableBluetooth 直接放行）。音频 4 个头文件 SHA256 未变，session.h 的 5 个音频函数块与 3 段音频配置与 UZ/V41 逐字节一致，全程不发 setNightMode。
- 自用版外观：保留沃尔沃原版车标（brand_logo.png 校验一致）与底部个人小签名（qml/brand.ini = SL），右上角小字 V46，无日志导出 / 取证等多余按钮。群友版不在本包内。

二、这版到底是什么（范围锁定：UY/V40 生命周期 + VD/V45 未验收 Rx 功能 + 选项 2 纯通知）
1. View（界面 main.cpp）100% 回到 UY/V40 稳定生命周期基座：
   - 46 个函数中 45 个与 UY/V40 逐字节一致（含 listReceiverPids、restartReceiverClean、rxProcessAlive、tickTakeover、自动拉起、物理 Home 退出不强拉回等）。唯一改动的 userCarPlayRequest 也只加了下述非阻塞事件通知。
   - VD/V45 实车“点开卡死、整机重启”的 View 私货已全部清零（源码与编译后的 ARM EXE 双重验证均无）：
     * Process32Next 循环里 memset(&p,0,...) 清空 Toolhelp 游标导致的 UI 线程死循环（已用真实游标模型对比实验实证：UY 循环正常终止，VD 循环超 5000 次不终止）；
     * 自创 LogoGate（45s/15s 门控）、workerBusy、explicitKickPending；
     * 后台 workerRun / postWorkerJob 杀进程线程及“异版进程名”筛查逻辑（不再误伤或混匹配原厂 SensusCarPlayReceiver.exe）；
     * UI 线程同步调 RequestActivate 强激活。
2. 保留 VD/V45 尚未实车验收的全部 Rx（协议与仪表画面）改动（非注释代码与 VD 完全一致，仅改版本标识与注释标签）：
   - /info：仪表 111 640×480@30fps、物理 110×83mm、safeArea = (88,42,464,370)、showsInstruments + Instrument Cluster（displayLocation=0 视角契约）、displayPanels / uid / initialVideoStreams 真实 uuid、initialURL = maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user。
   - suggestUI（控制线与 Events 线双通道）触发 showUI：单飞行 + 意图水位合并，不跟 forceKeyFrame，不打乱 URL/ETA，不改日夜模式；12 秒无真实握手进展的非 owner 僵尸线自动回收（只刷 OPTIONS 的半开连接占不住连接池）。
   - 仪表紧凑视图 dim_compact（高德深蓝转向卡识别门控 bluePct/cardU、刘海与底部 ETA 处理；苹果地图、纯底图、噪声等负样本严格不改像素）。
3. 你拍板的“选项 2”：点 Logo 进全屏 CarPlay 不用插拔手机（纯通知，不杀活进程、不插拔模拟、不碰主会话）：
   - View 端：点 Logo 走 UY 原版流程进入全屏 CarPlay；当接收器活着（正在会话或正在握手 Keep 分支）时，额外只做一次非阻塞 SetEvent(CarPlayVELogoKick)（CreateEvent 打开/创建后立即 SetEvent 并 CloseHandle，UI 线程 0 Sleep）。只有接收器已死/状态需要重启时才走 UY 原版 restartReceiverClean（且保留 UY 原版 3 秒节流）。
   - Rx 端：收到 CarPlayVELogoKick 后只做两件事：
     (a) session::closeStalledPreSetup(4000)：只关闭【非主控 owner 且 >=4 秒没有真实握手进展】的预握手 TCP 线，绝不关闭 owner（当前主控线），也不碰共享监听口；
     (b) finder::kick = 1：仅当 mDNS 已发现手机（stage==5）且当前【没有已建立的正式 RECORD 会话（status->now==0）】时，清掉当前退避立即发【一次】 HTTP /connect 邀请，随后恢复正常 8s/1.5s 节奏。若手机已有正式会话（status->now!=0），绝不打断、绝不重邀。
   - 两端共用同名自动复位事件（两端 CreateEventW 参数完全一致 bManualReset=0，View 用后置 CloseHandle 不影响 Rx 已打开的句柄）。

三、安装步骤（最短安全路径）
1. 刷包前先拔掉 iPhone 数据线（CarPlay 会话下插 U 盘容易冲突或导致 CarPlay 报错）。把 31667039VE.vbf 拷入 U 盘根目录，按你平时刷 VBF 的方式刷入。
   - VE 的 sw_version（VE）高于 VD（VD）与 UY（UY），且 PackageID 同为 0x000000B9，正常可直接覆盖 VD 或 UY。
   - 若车机版本检查拒绝直接覆盖（例如当前停在原生版本或校验异常），先刷一次稳定包 UY/V40，再刷 VE。
2. 刷完后让车机完整断电重启（按平时习惯锁车休眠或重启 CEM/中控屏），先确认应用磁贴名为 CarPlay Ultra、启动页右上角小字为 V46。
3. 确认 V46 后，再插上 iPhone 有线 CarPlay 进行测试。
4. 特别提醒：如果你之前在 VD 里开启过“开机自动启动 CarPlay”，而车上现在装的仍是 VD，刷完 VE 前请留意开机行为；若担心 VD 自启导致反复重启，请先在车上手动关闭自启或直接先刷 UY/V40 再刷 VE（VE 与 VD 同为 PackageID 0x000000B9，覆盖后配置文件为同一应用目录，请上车留意）。

四、回滚方案（出问题随时退回稳定包）
- 回滚稳定基线 UY/V40（31667039UY.vbf）：
  云端 UY/V40 ZIP：https://aka.doubaocdn.com/s/zxfzTPEIXE
  刷前拔手机线、刷完完整重启、确认右上角 V40 后再插手机。
- 不要再安装或留存旧 VD/V45（31667039VD.vbf），它是已实车证实会卡死重启的失败版。

五、上车建议按顺序观察的 4 个现象（先最小验证，别急着压测）
1. 基础稳定与点 Logo 进全屏：启动后点 Volvo 圆标 / 磁贴 CarPlay Ultra 能进全屏有线 CarPlay；之后按物理 Home 退出，不被强行拉回，再点 Logo 能再次进入，界面不卡死、车机不重启。
2. 不插拔手机恢复测试（本版选项 2 核心）：在车机 CarPlay 退出、后台挂起或仪表连接卡住但没建立正式画面时，点一下 Logo（或启动页圆标）——不用拔插 iPhone 数据线，观察是否自动重新发起连接并恢复全屏/仪表画面；连续多点几次也不应杀崩正在正常握手的连接。
3. 高德/苹果地图仪表形态与跟随：
   - 导航中仪表能否进入导航/巡航地图画面（而非纯全览或纯黑）；safeArea 宽度恢复后地图是否横向铺满无异常裁剪。
   - 高德深蓝转向大卡下：顶部是否显示紧凑刘海式转向条、底部是否贴底紧凑 ETA（苹果地图或纯地图底不应被误裁成刘海）。
4. 僵尸连接自愈：多次插拔/快速进退 CarPlay、切换导航后，观察还能否正常连入（不再因 3 个半开僵尸连接占满而永远搜不到/进不去），且声音仍保持纯有线 16bit/48kHz、无蓝牙声音抢连。

六、诚实边界（离线验证已通过什么，没验证什么）
- 离线已验证（全部实测通过）：
  * 全源码静态门禁与逆还原（main.cpp 逆还原字节级等于 UY；Rx 侧非注释代码与 VD 一致；UY/VD/VC 母本 434 文件哈希保护未动）。
  * 本机 C++ 单测（opt + UBSan 共 8 次全过）：logoRxAction 192 组、/info bplist 541 节点契约、Process32First/Next 游标终止与 VD 死循环对照、userCarPlayRequest 三分支事件通知/重启互斥。
  * NV12 12 组像素测试（opt + UBSan）：6 组高德正样本/深色形态与 6 组苹果/纯底/噪声负样本不变量、原生上下栏像素 100% 不变。
  * Linux ASan+UBSan 真实 socket + 真实 SRP 配对 + ChaCha20 加密端到端测试：/info 线上 bplist、控制线/Events 线 suggestUI→200→单条 showUI、6 连 suggestUI 单飞行防风暴、12s 僵尸 OPTIONS 线准点回收（实测 11.985s）、owner 纯 OPTIONS 存活 >15s 且 stepAt 不变。
  * ARM 交叉编译、PE 导入表与字符串红线、VBF check/info 三重解包（原包/桌面/桌面 ZIP）21 文件逐字节一致、QML 离屏渲染与矩阵测试全过。
- 尚未做：实车测试。以上所有结论均为离线验证结论，最终效果与稳定性必须以上车实测为准，未实车验证前不宣称实车修复完成。
