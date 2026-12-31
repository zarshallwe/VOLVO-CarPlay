CarPlay Ultra — VD / V45 自用沃尔沃原版 Logo 版
安装前请通读（2 分钟）

一、版本识别
- 包内文件：31667039VD.vbf（sw_version = "VD"，ApplicationVersion = 45，包名 31667039，与之前版本同位置 PackageID = 0x000000B9）。
- 商店 / 磁贴 / 应用显示名统一正规写作：CarPlay Ultra（首字母大写、中间空格，不再写小写 carplay ultra）。
- 启动页右上角小字版本号：V45（代码内版本标识同步为 VD/V45）。
- 纯有线版本：包内只有 CarPlayVD.exe（界面）与 CarPlayVDRx.exe（协议接收）两个 EXE，不含 CarPlayVDBt.exe / btapi4.dll、不建立任何蓝牙链路；音频代码块与参数和 UZ/V41 逐字节一致（5 个函数块 + 3 段配置逐字节比对通过，4 个音频头文件 SHA256 未变）。
- 自用版外观：保留沃尔沃原版车标（启动页中央呼吸动效）与底部个人小签名，右上角小字 V45，无日志/导出/取证多余按钮。
- 品牌说明：群友版不在本包内（后续单独制作：商店图标 JL、车标 VoCao、软件名 VoCao Carplay，并附开源免费说明与风险免责声明）。

二、安装与回滚（与 VC / UY 相同的方法）
1. 安装：解压 CarPlay_ULTRA_VD_V45.zip 取出其中的 31667039VD.vbf，放进 U 盘按你平时刷 VBF 的同一方式安装，安装完重启车机生效。
   注意：刷 U 盘 VBF 时不要同时插着 CarPlay 手机（CarPlay 会话下插 U 盘容易冲突报错），刷完重启后再连手机。
2. 回滚：若不满意或出现异常，直接刷回稳定基线 UY/V40（31667039UY.vbf）。
   云端 UY/V40 回滚 ZIP 备份：https://aka.doubaocdn.com/s/zxfzTPEIXE

三、你提出的三个问题，本版改了什么 + 诚实边界

问题 1：点 Logo 进不去 / 插着 USB 要一直等很久才进
已消除的车机侧根因（共 6 处，全部源码级修复）：
- 新旧版本进程与共享内存/互斥锁冲突：所有版本共用 SensusCarPlayArea22 共享内存与 SensusCarPlayReceiverRun 互斥锁。旧版 Rx 还在占锁时新版 Rx 启动会因 GetLastError()==183 直接秒退（根本走不到写日志）。本版进程识别精确到本版 CarPlayVDRx.exe，不再把别的版本 Rx 或原厂 SensusCarPlayReceiver.exe 当成自己的进程；需要重启接收器时在后台 worker 线程先清理并确认所有 Rx 进程数归零后才启动 CarPlayVDRx.exe，绝不杀错 View/原厂进程。
- 点 Logo 原地在 UI 线程强睡最多约 4.1 秒并强杀正在配对的 Rx：现在点 Logo 零 Sleep，立即激活本版窗口（PackageID 0x000000B9 一致）并发出本版 LogoKick 事件；后台能不打断正在正常进展的握手就不重启。
- LogoKick 立即邀请：原先 finder 看到已有预连接 TCP（joined）就抑制 HTTP /connect 邀请，导致手机握着半开连接不来正式连。本版 LogoKick 清除 finder 退避，在“当前没有已出画面的正式会话（status.now==0）”时立即发一次 HTTP /connect 邀请，并立即关闭停滞超过 4 秒的非主控预 SETUP 连接。
- 僵尸预 SETUP 连接压住邀请（拔插 USB 第二次才快的原因）：iOS 周期性 OPTIONS 请求不断刷新旧清理计时器，僵尸预 SETUP 连接永不被关。本版只对真实握手进展计时：非主控线 12 秒无真实握手进展、或 30 秒完全静默即关闭（主控 owner 线永不超时）；finder 的 joined 判定改为“主控线 / 已有 status.now / 12 秒内新鲜握手中”才算占用。
- WinCE bind 无 SO_REUSEADDR：Rx 被杀或重启后 52100+ 端口残留 TIME_WAIT 导致 bind 失败；本版 WinCE bind 前设置 SO_REUSEADDR（setsockopt 0xffff/4）。
- 开机满 180 秒永久禁止重试：原 early() 满 3 分钟永久拒绝开墙/配对端口。本版删掉 180 秒封顶，改为 openDoors/openWall 最多 20 次、每次间隔 1.5 秒的可中断重试（按 Home 或 stop 时 100ms 内停止），不再受开机时长限制。

诚实边界（点 Logo 能不能“保证秒进”）：
车机侧“点了没人理、旧进程占锁新进程秒退、半开 TCP 压住邀请、端口 TIME_WAIT、3 分钟后禁重试”这几类确定性死结已消除；点 Logo 也会立即提窗响应，不再原地假死。
但连接建立仍需 iPhone 11 本机完成配对/SETUP/RECORD/110 视频首帧出流（正常是几秒量级），手机端 iOS 状态、CarPlay 服务繁忙也会影响最终秒数。离线无法替代实车计时，因此不虚报“100% 秒进”。物理 Home 退出绝不强行拉回。

问题 2：转向卡 / ETA 卡改“苹果式刘海屏”，只改高德地图、苹果地图不动
- 造型：高德原生深蓝转向卡时，顶部生成宽 268px、高 92px（单行提示自动收矮到 60px）的圆角黑底刘海，从仪表原生状态栏下沿 y=34 垂下，左右各留约 98px 地图边；转向图标保持完整清晰的圆环（不再碎成白点）、与“1米”等距离字视觉尺寸协调，下方提示文字居中排列、上下留白对称。底部配套同款宽度 268px、高 52px 的圆角黑底 ETA 胶囊（y=362..413 贴合底框上方，不压原生里程/续航字）。顶部时间/温度、底部原生黑栏的像素一律不动。
- 为什么只能按颜色区分高德和苹果：CarPlay 协议不会把车机当前导航 App 的 bundle ID 告诉显示层（modesChanged 只有 resourceID）；而国区苹果地图也用高德底图并印“高德地图”水印，水印不能用来区分。
- 怎么保证苹果地图完全不改：采用 NV12 色度门禁——只处理高德原生转向卡的深蓝色顶块（采样暗部色度 U>=133 且深蓝像素占比 bluePct>=65）。苹果地图深色顶条和车道条是中性的黑灰（实测 U≈128~130、bluePct 仅 0~3%），门禁判定后 p.ok=false，apply() 直接返回：刘海不画、底部不擦、ETA 岛不改，整帧 NV12 逐字节原样输出。
- 诚实边界：若高德某次卡片底色不是深蓝（非深蓝样式），也会因色度门禁保守原样透传——宁可这一次不改，也绝不错改苹果地图。以后苹果侧外观若大改成高饱和深蓝顶卡需重新标定；你提到的苹果当前显示异常先按你的意见不动苹果分支。

问题 3：中控全览 + 仪表盘导航，仪表盘地图是不是原生分辨率了？
- 分工方案（按你拍板的“中控全览，仪表盘导航”）：
  本版恢复上游标准互补仪表属性 properties = ["Instrument Cluster", "showsInstruments"]（iOS CarKit 据此把仪表 displayLocation 置为 0，绑定独立互补镜头，这是苹果原生支持“中控与仪表两套镜头分工”的官方模式）；初始 URL 用 klusekP 上游跑通的自动布局地址 maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user（showETA=yes 显式保留，不再翻转 showETA=no）。
- 原生分辨率诚实回答：
  111 仪表视频流声明的分辨率和仪表硬件图层本来就一直是原生 640×480 @30fps（物理尺寸 110×83mm），之前从来没有把视频流降过分辨率。之前看起来地图“变窄、被挤、不是原生比例”的真正原因是 safeArea（允许地图绘制的安全绘制框）被收窄到宽 304px。
  本版把 safeArea 恢复为 area(88,42,464,370)：宽 464px 覆盖左右圆盘之间的全部可见地图镜头宽度（可见镜头范围 x∈[88,552)，中心正好 x=320），底边 412 在原生底栏 y=414 之上、顶边 42 避开原生状态栏 y=34；满足高德居中紧凑 Layout 1 条件（0.3×370=111 > 102.3）且保留 ETA（370>202）。卡盘圆盘直径仍按高德自身上限 clamp(safeW,165,300)=300px 居中（x=170..470），居中圆环不被拉扁。车机硬件图层仍是 640×480 原生画布 1:1 显示，绘制区不再被人为压窄。注意：300px 是高德对仪表卡盘自身的固定尺寸上限，不是屏幕分辨率降低。
- suggestUI 重绑改为纯上游 luka 原版：
  iPhone 切 App（比如苹果切到高德）或发 suggestUI 时，先立即回 200 OK，随后由“单在途意图水位机”立即发 showUI{uuid, url}（chain=0，ACK 后不追加任何 keyframe/night/翻转 URL 动作），用递增意图序号合并突发请求（在途期间新意图只记水位，ACK 后最多补发一次携带最新意图的 showUI；失败 1 秒退避、3 次耗尽后停止空转，下次新 suggestUI 立即恢复重试预算）。
  彻底去掉 VB 的 showETA=yes/no 翻转 + 强制 mapNight 拆场景、VA 的 maneuverLayout URL + Right→Center prime 链、VC 的去掉 showsInstruments（退化为镜像中控）且 suggestUI 只回 200 不发 showUI。

上车配合步骤与诚实边界（问题 3）：
1. 车上实拍证据支持本方向：你这台 iPhone + 高德在 VA 版本（showsInstruments、displayLocation=0）下，10:28 实拍仪表车头朝向旋转地图、10:29 重算路线瞬间仪表清楚画出了绿色导航路线、红绿灯图标、带白箭头的蓝色导航标和到达时间 ETA——证明这套互补模式下高德确实能在仪表画“导航视角路线”。
2. 但协议层没有任何“车机命令高德切全览/切导航镜头”的指令（requestUI 是手机发给车机的方向，严禁发 changeModes resourceID=1，本版代码仅保留 resourceID=2 且只出现 1 处）。
3. 因此装车后请在 D 档导航状态下观察两屏分工：
   - 若直接是“仪表车头导航路线 + 中控路径全览”，即达成目标，不用动；
   - 若两屏恰好相反（仪表全览、中控导航），请在中控高德手动点一次「全览」圆钮互换（该钮紧邻「退出导航」，属于非幂等开关，代码故意不做自动盲点以免误退出导航）。
4. 苹果地图在该互补配置下的仪表表现本版不专门处理（按你的要求忽略苹果侧问题）。

四、上车最短验证步骤与必须观察的 3 个现象（通过前不要跑 S10/S11 压测）
1. 安装刷写：熄火退 CarPlay → 拔手机线 → 用 U 盘刷入 31667039VD.vbf → 按提示重启车机 → 重启完成后确认桌面磁贴/商店名为 CarPlay Ultra、应用启动页右上角为 V45 → 再插 iPhone 11 连有线 CarPlay。
2. 必须观察的 3 个现象：
   - 现象一（Logo 与插线速度 + 物理 Home 红线）：进启动页立刻点中央沃尔沃 Logo，应在数秒内直接进入全屏 CarPlay（点下瞬间窗口立即响应，不再卡 UI 4 秒）；回到桌面再点一次、以及拔插 USB 线观察自动进入耗时。进入后按物理 Home 回车机主页，绝不能被强行拉回 CarPlay。
   - 现象二（高德刘海卡 + 苹果零影响对比）：用高德导航看仪表顶卡是否为宽 268px 圆角刘海（左右各约 98px 地图边、完整圆环图标+协调字号、无碎点），底部是否有配套圆角 ETA 黑胶囊且原生栏文字不被压；再切苹果地图看一眼顶卡与底部是否保持苹果原生样子、无黑框残留/碎图标。如果高德出现非深蓝卡被原样跳过属于色度门禁保守保护，请拍给我看我再标定。
   - 现象三（两屏分工与原生比例）：高德导航中看仪表是否为导航/车头跟随视角（能看到路线）、中控是否为全览，地图是否铺满左右圆盘之间全宽不压扁、转向圆盘居中。若两屏相反，手动点一次中控「全览」钮后拍同框反馈给我。
3. 回滚：任何时候出现异常，刷回 UY/V40（云端回滚包 https://aka.doubaocdn.com/s/zxfzTPEIXE ）。

五、打包前已完成的离线验证清单（全部真实执行通过，非纸面声明）
1. 全文审计与死代码清理：删除旧 logoRxAction / allowLogoRestart / 非 Rx shouldAutoRetry / startDecision 等 0 引用死函数、main.cpp 的 saveSettings / restartingForAudio 死分支与 7 个只写不读字段、receiver.cpp 永假 USB 导出分支；修复 LogoGate 漏字段编译错、Logo SPAWN 日志 7 个 %u 只传 6 参的栈越界、Toolhelp 跨线程 static Ent 竞争与 DLL 句柄引用泄漏、LogoGate 误把“进程年龄>=45s”当“卡死 45s”的逻辑缺陷、MapShowUi 自创去抖定时器改为纯 luka 水位机。
2. Host C++ 测试（-O2 与 -O1 UBSan 双模式，-Wall -Wextra -Werror -Wframe-larger-than=3900 零警告）：
   - test_vd_cpflow：进程名精确匹配与短字符串边界 UBSan 越界检查、preSetup 计时与 2^32 回绕、LogoGate 全矩阵（Home 拦截、workerBusy 防连点重 Spawn、活会话保护、15s/45s 无进展阈值、2 小时长寿进程 2 秒前有进展绝不杀、致命 problem 区分、自动路径不抢窗、2^32 回绕）、MapShowUi 全场景 + 20 万次随机事件不变量压测、物理 Home 布局决策。
   - test_vd_info_plist：用真实 VD session.h 生成 /info 二进制 plist（8467 字节、541 个对象+键，低于 iOS 1280 上限），验证 displays/displayPanels、showsInstruments=YES 时 displayLocation=0、safeArea 底 412 右 552、卡盘 300 居中 x=170..470、initialURL 标准地址，音频 bplist 与现场提取的 UZ 音频逐对象深度相等。
3. NV12 像素 11 用例验证（-O2 与 UBSan 双编译逐字节一致）：4 个高德深蓝卡用例生成圆角刘海与圆角 ETA 胶囊（圆环图标亮点 377px、35×27 完整保留）；7 个负样本（含苹果 13:29 原生实拍透视矫正帧 U=128 bp=3、苹果 14:34 车道条样本 U=130 bp=0、夜景、无卡、随机噪声等）整帧 NV12 100% 逐字节相等，前后 canary 哨兵无越界。
4. ARM WinCE 真实交叉编译通过：CarPlayVD.exe（80KB，导入仅 COREDLL.dll 与 Qt5Core/Qt5Gui/Qt5Quick）与 CarPlayVDRx.exe（352KB，导入仅 COREDLL.dll）均机器码 0x01c2、零超 3900B 栈帧警告；不含任何 CarPlayVDBt / btapi4.dll 字符串与依赖；正式 VBF 打包阶段不放入 Bt.exe。
5. 打包保护：UN/UQ/UV/UW/UX/UY/VB/VA/VC 历史包 SHA256 打包前后不变；VC 母本 434 个源文件快照哈希不变；VD 相对 VC 仅修改 10 个预期文件、0 新增 0 删除；VBF 原始包 / 桌面 VBF / 桌面 ZIP 内 VBF 三重解包逐字节一致，sw_version="VD"、PackageID=0x000000B9、ViewProcessName="CarPlayVD.exe"、38 处 "CarPlay Ultra"、brand.ini='SL' 与沃尔沃原版车标哈希、QML 预览与矩阵测试全部通过。
