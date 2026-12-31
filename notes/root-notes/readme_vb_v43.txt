【CarPlay VB / V43 自用修复包（上游实车验证方案对照）— 安装必看】

版本锁定：sw_version = "VB"，ApplicationVersion = 43，BuildVersion = "v1.0.4-VB-V43-UPSTREAM"，启动页右上角显示 V43，商店显示名 carplay ultra，自用沃尔沃原版 Logo 版（brand.ini = SL）。包内仅有 CarPlayVB.exe 与 CarPlayVBRx.exe 两个可执行程序（无任何 *Bt* 程序、无 btapi4.dll，纯有线零蓝牙，不抢原车蓝牙电话）。
状态声明：本包为“离线验证通过、待实车验收”（offline_verified=true，real_car_verified=false）。以下“修复”指源码根因与上游已跑通方案的对应实现及离线验证全部通过，不代表已在你车上实车验证成功；尚未上车前不会宣称“已解决”。

一、音频红线：完全撤回音频改动，一行未动
- 你明确指示音频不再动（高德媒体声道开回后已正常），本包相对 VA/V42 没有修改任何音频代码、注释、格式或参数。
- 可复核证据：session.h 中 format/latency/change/fingers/buttons/Sounds 六个音频函数与类本体、SETUP enabledFeatures、/info 的 audioLatencies/audioFormats、全部 type==100/101 行与 VA 逐字节一致；voice.h、lent.h、route.h、mix.h 四个音频头文件与 UZ/VA 哈希完全一致（080438fd…/ee34c124…/b29ba6ad…/c92ff00c…）；真实编译执行 info() 生成二进制 plist 后解析，音频 audioLatencies（8 项）与 audioFormats 与 UZ 逐项深度相等。
- 不改 Area 布局、不改映射名 SensusCarPlayArea22、不引入蓝牙/RGI 元数据通道、不发 VA 包，也不改动 VA/UZ/UY/UQ 原目录与原安装包（历史 UN/UQ/UV/UW/UX/UY 包与 VA 包打包前后 SHA256 均复核未变）。

二、针对 VA 实测三项问题的根因对照与 VB 改法（以跑通的开源上游案例和代码为主，本车数据/实拍作验证）

【第 1 项：点 Logo 还是进不去，插拔也无效，是插上过一会才进去】
1. VA 根因（源码+上游对比实证，不参考 V38、不拿插拔/点按记忆当模板）：
- klusekP 上游三段式引导里，内部 part=1（上游日志 Part 2）HTTP connect 头换成原厂 factory deviceid，但 mDNS 广播的 deviceid 仍是本机随机 MAC me.mac——手机按广播里的 deviceid 找不到我们。真正起作用的是内部 part=2（上游日志 Part 3，“we take the number of the car's own receiver”）：mDNS 与 HTTP 统一用原厂 factory deviceid 重新 announce 后由手机主动连我们的端口。
- VA 照搬上游 Second=10000、Third=35000，且计时起点 since 挂在 Part 0 首次拿到 HTTP 2xx 的时刻上：Part 0 拿不到 200 就永远卡在 part=0；拿到了也要再等 10 s 进 Part 2、再 25 s（累计 35 s）才进 Part 3——这就是“插上过一会才进去”。而上游实车日志显示进入 Part 3 后手机约 0.7 s 即主动连接。
- “插拔也无效”的两个叠加原因：① tries 只在 stage==0 或 joined 时清零，一旦会话标志卡住导致 stage 没回 0，重插后 tries>=40 永久不再 ask；② finder.h 的 onReceiver 不去重，原厂 receiver 重复广播几次就把 receivers[4] 占满，导致原厂 receiver TXT 解析不到、factory MAC 学不到。
- “点 Logo 反而更差/进不去”的原因：VA 的 logoRxAction 传入的是 Rx 进程运行总时长 st.ms 与无会话空闲时长，Rx 常驻几分钟后 st.ms 必然大于 90 s 且无新帧，用户点一次 Logo 就触发 LogoRestartClean 把本来正在正常握手/即将连上的健康 Rx 杀掉重启，finder 内存里的 part 清零重爬；外层 45 s 冷却只能把误杀降频成“每 45 s 杀一次”。
2. VB 改法（动作全部取上游已验证的 Part 3 原块与端口行为，只收敛时机与去重/防误杀）：
- 跳过 mDNS/HTTP 标识不一致的 part=1，直接收敛到上游原版 Part 3 动作（part=2；日志 "[bonjour] VB/V43 part 3: we take the number of the car's own receiver"；drop(0)；memcpy(me.mac,factory,6)；makeMac()；announce()；Sleep(1000)，随后立即用 factory 发起 ask）。
- 自动宽限 Second=8000 ms（原厂 TXT 学到 factory 且 stage==5 后给本机 MAC 8 s 机会；一旦手机连过再断开，重新从断开时刻计 8 s 宽限，不乱跳 MAC）；宽限到期未连上自动进入 Part 3。
- Logo 点击/View wantMain=1 且当前未连接时，View/Rx 通过原子变量 finder::boost（4 s 去抖）请求立即进入 Part 3；boost 未就绪（factory 尚未解析到）时锁存最长 60 s（BoostHoldMs），factory 一解析出来立即执行；connected 时绝不清空或重启会话。
- part=2 粘滞保持，USB 重插 stage 回 0 时只清 tries/asked/pause，不清 part——重插后直接以 Part 3（factory MAC）询问，不再爬 35 s 三阶段；tries>=40 且未连接时 FinderGate 自动下发 ResetBackoff 清零退避，根除“永久哑火”。
- onReceiver 按 (card, 名称) 去重，避免广播重复占满 4 个槽位；学不到 factory（!hasFactory）超过 15 s 自动重扫 receiver TXT。
- logoRxAction 第三个参数改为 statusProblem（st.problem）：仅 Rx 进程已死，或进程内不可自愈的自检硬故障 problem=1/2/3（no sockets / no random / no door）才允许 LogoRestartClean（仍受 45 s 冷却约束）；status->now 或视频在屏时保持 LogoKeepLive；其余（含 Bonjour problem=4 的 5 s 自动重试、握手途中、运行时长/空闲再久）一律保持 LogoKeepHandshaking，绝不因“运行超过 90 s/空闲超过 30 s”误杀健康 Rx。Home 物理键与 manualStop 不强拉的全局规则保持不变。
- wall.h 防火墙高权重 permit（本地源端口 52280..52295）核实未动，自身 ask 不被封。

【第 2 项：高德仪表盘依然不导航不巡航，蓝箭头还在默认地图状态】
1. 关于“去高德看看有没有说明和代码”的实事回答：
- 高德 iOS 端 CarPlay 代码闭源，官方没有公开第三方车机接入仪表的说明文档或示例代码；公开可见的官方设置只有高德 App 内 CarPlay 相关开关（你已开启「CarPlay 自动进入巡航」）。
- 可参考的是开源社区对高德解密 IPA 的逆向结论（luka-dev 仓库 THIRD_PARTY_NAV_APPS.md）：高德通过 -[CPSNavigator setAppSupportsInstrumentCluster:] 注册 maps:/car/instrumentcluster 与 .../map，没有自己的专属仪表 URL 协议——maps: 是苹果地图与高德等第三方导航共享的命名空间，谁在 CarPlay 会话前台产生导航/巡航状态，系统就把哪家的界面与卡片交给副屏。所以不存在“高德专属 URL”可抄。
- 重要识别提醒：国区苹果地图底图本身也是高德，左下角同样印“高德地图”水印——不能凭左下角水印判断仪表画的是高德还是苹果地图；要看“蓝圆点默认全览是否切成了跟随车头/路线的巡航或导航视角”以及转向卡是否跟随高德路线。
2. VA 根因与 kamgurgul 实车闭环方案（harman-f gen2 后续 fork，1.4 引入后 1.4.1～1.9 从未回退）：
- kamgurgul issue #35 实车结论：App 开始导航/巡航时 iOS 会发 suggestUI 把副屏 UI 交给 App，但实测“重发完全相同的 URL（甚至先 stopUI 再 showUI）在车上不够，只有内容改过的 URL 才够”，且实际车机日志里 suggestUI 的 urls: 往往为空 []。VA 只回 200 和简单 5 s/首帧 showUI，从未做“变体 URL 翻转重夺”，因此仪表停在默认地图/蓝圆点画面。
- URL 模板用 kamgurgul 默认（libaltscreen111_gen2.c active_alt_url_copy L1309）：
  正式 URL：maps:/car/instrumentcluster?showETA=yes&showSpeedLimit=no&showCompass=no
  翻转 URL：maps:/car/instrumentcluster?showETA=no&showSpeedLimit=no&showCompass=no（严格对应上游 alt111_profile.c alt111_url_eta_off 语义：仅把 showETA 值改为 no）
  用根路径（itemType 3 = 地图+转向卡+ETA），绝不用 /map（itemType 1 mapOnly 会丢转向卡）；不写 maneuverLayout（交给 iOS 自动布局）；initialURL 也用正式 URL（去掉 VA 的 MapUrlPrime/rightAligned）。
- suggestUI 状态机（kamgurgul alt111_control.c 参数照搬：TimeoutMs=1500、RetryMs=1000、Attempts=3、ReshowDelayMs=1000）：
  ① 车机 /command 收到 suggestUI 先同步回 HTTP 200 OK（同上游先应答原则），只置位 suggestPending 与时刻，不在 HTTP 回调里同步发 RTSP showUI，也不立即发 mapNight；
  ② 1 s 合并窗口：窗口内再来新的 suggestUI 只刷新计时，以最后一次 suggestUI 满 1 s 为准只应答一轮（对应 G2_RESHOW_DELAY_MS=1000，实测“1 s 内连发 3 次只触发一轮”）；
  ③ 到期触发 flip 重夺：先发翻转 URL（showETA=no）的 showUI，flip 命令完成（无论 ACK 或超时完成）后允许发正式 URL（showETA=yes）——形成“改过内容 → 再改回正式内容”的有效变更序列，让 iOS 真正把副屏渲染切到 App 的导航/巡航视图并挂出卡片；
  ④ 非 flip 的 showUI 收到匹配 CSeq 的成功 ACK 后（且 shownAck 成立）补一次 setNightMode（mapNight(true)）与一次 forceKeyFrame（keyframeWanted 合并只补一次，对应上游 mapNight + forceKeyFrame）；
  ⑤ 全程单命令在途（single-flight，同一线程泵发不并发），超时按失败计 failures 并 1 s 后重试，连续 3 次失败 exhausted 停止自动重试（新 suggestUI/新 reshow 到来时 cancel 解除 exhausted 复活）；CSeq 严格匹配才认 ACK，旧代次/重复 ACK 忽略，TEARDOWN/endSession 走 endGeneration() 彻底失活不发幽灵命令。
- 保留 /info 的 showsInstruments（Instrument Cluster 独立视角，displayLocation=0 不镜像中控）与 altScreenSuggestUIURLs 根键 4 项；不加 uiContext（SETUP enabledFeatures 仍为 viewAreas + altScreen 两项），不加 approvedClusterURLs、nextGenHostedContent:，不加蓝牙/RGI 通道。
- 诚实说明：以上是源码级上游实车案例与状态机的严格移植并通过离线测试，但你车上的 iOS 版本 + 高德版本组合尚未实车验证；若上车后仍不出巡航/导航视角，Rx 内部日志含 "VB/V43" 与 "suggestUI (urls=...): 200 OK, reshow in 1s" 调度记录可用于下一步对照，但本包按你要求默认不导出 U 盘日志（status.exported=0）。

【第 3 项：转向卡变黑但太大、字折行，下面 ETA 卡没了；上下变窄字拉不下就拉宽】
1. 版式原则已照你说的落实——纵向紧凑成一排，横向拉宽到协议允许的最大宽度放下整句字：
- 宽度直接拉满：副屏 safeArea 恢复 UQ 实车验证原值 area(168,8,304,414)。iOS 自动布局卡盘宽度公式为 clamp(safeW,165,300)，safeW=304 使卡盘宽拉满协议上限 300 px（320 中心、卡盘横向 x≈170..470；仪表两侧表盘遮挡区为 x<88 与 x>552，两侧各留约 82 px 余量不压表盘）。300 px 下中文转向整句单行显示，不再出现 VA 大卡那种折行成两行或省略号。
2. VA 为什么又大又丢 ETA：
- VA 用了 area(168,34,304,380) 加 initialURL/rightAligned prime。抄 luka-dev 的 Right→Center prime 时漏了前提：luka-dev 的自动布局本身 safeArea 很宽（W=780）属于 Right 场景，Right→Center 才成立；在 VA 本来就窄居中的 safeArea 里强发 rightAligned 是非自动布局覆盖，触发 luka-dev issue #212 的 viewDidLayoutSubviews 用 initWithLayout: 重建卡片而丢掉 showETAWithTurnCard=1，于是 ETA 消失/只剩扁条，转向卡也变成约 163 px 高的双行大卡。
3. VB 卡高与位置的实车标尺（UQ 标杆实拍校准）：
- 像素坐标基准（dim.h 未改）：源画面 640x480 贴仪表屏，y=0..33 这 34 px 黑条是你看到的“11°C / 10:32”——它是沃尔沃原生顶栏状态条（车机自己画的，不是 CarPlay 转向卡！），CarPlay 源行只有 y=34..413（共 380 行）落在可见透镜窗内。
- UQ 实车标杆实拍量测：在 safeArea=area(168,8,304,414) 下，顶部单排转向卡实测约 y≈49..127（高约 78 px），底部单排 ETA 条约 y≈344..402（高约 58 px），两者完整落在 34..413 可见窗内且互不重叠、不碰 34 px 原生状态栏。VB 的 originY=8、safeH=414、不写 maneuverLayout（自动居中 Layout 1，safeH=414>202 允许 ETA）完全复现这一排布，底部 ETA 卡恢复。
4. 必须如实告诉你的物理/协议边界（不夸大）：
- 卡盘高度由 iOS 系统模板 CPSInstrumentClusterCardViewController 固定排版决定，车机协议里的 safeArea 只能调卡盘宽度（最大 300 px）和纵向偏移，不能把 iOS 单排卡压到只有 34 px 的“11°C/10:32”原生状态条那么薄。VB 做到的是 UQ 那种紧凑单排（顶卡约 78 px、底 ETA 条约 58 px）+ 横向拉满 300 px 不折行不省略 + 恢复底部 ETA——会比 34 px 时间栏略高一些，实车观感是否满意请你上车看。
- 伪造 widthPhysical 去“骗扁”卡片属于自创 hack 且会扭曲字体与地图比例，明确不采用；转向卡+ETA 是 iOS 一块合体卡盘（platter），VA 那种“只剩一张或扁条”是非自动布局异常，不是正常形态。

三、离线验证清单（全部通过后本包才写出）
- 纯字节级清单重放证明：8 个改动文件（app.conf、preview.py、qml/main.qml、src/{cpflow.h,finder.h,session.h,main.cpp,receiver.cpp}）均由 VA 纯净原文按白名单替换重放生成且与磁盘一致；音频 6 个函数/类与 SETUP、/info 音频段与 VA 逐字节相等；4 个音频头文件哈希匹配；SETUP enabledFeatures 与 UZ 完全一致。
- Host 测试（普通 -O2 与 UBSan 双模式共 4 个可执行文件全过，-Wall -Wextra -Werror 零警告）：logoRxAction 全枚举真值表 1920 组；FinderGate 冷启动 boost/8 s 宽限/断开后重计宽限/Part 3 粘滞/40 次退避复位/rescan/uint32 回绕边界及 5 万次随机模糊；MapShowUi 对照 kamgurgul alt111_control 移植逻辑 M1–M8（ETA flip 序列 showETA=no→yes、1 s 连发合并只出一次、在途 flip 排队、超时/重试/3 次耗尽与 suggestUI 复活、CSeq 隔离与重复 ACK 忽略、teardown 零幽灵命令、单/双 viewArea 分支、跨 32 位回绕）与 30 万次模糊测试；真实 info() 编译切片 bplist 编解往返（9069 B，577 对象+键，上限 1280）核验全部副屏键值与音频对 UZ 深度相等。
- ARM 交叉编译：CarPlayVB.exe（81920 B）与 CarPlayVBRx.exe（356352 B）均 machine=0x01c2（ARM WinCE）；Rx 导入表精确等于 ['COREDLL.dll']，View/Rx 均无任何蓝牙 DLL 或 btapi4.dll、无蓝牙辅助 exe 字符串；二进制内确认含新 MapUrl/MapUrlFlip、不含任何 maneuverLayout 参数串、不含旧 Part 2 "part 2: the phone is sent" 日志（证明新代码确实编进固件）。
- VBF 与桌面/ZIP 三重验证：vbf.py check/info 校验通过；原始 VBF、桌面 VBF、桌面 ZIP 内 VBF 三处独立解包均为 21 个文件（app 目录 18 个）且逐字节一致；ManifestFile.ini UTF-16 LE 无 CR、ApplicationVersion=43、ViewProcessName="CarPlayVB.exe"、PackageID=0x000000B9、PartNumber="49000185AA"；QML 离屏 preview.py --test 与无取证矩阵测试在三处解包上全过（Logo 居中与点击正常）。

四、最短安装与回滚步骤
安装：
1. 车上先确认当前装的是 VA/V42 还是更早版本都不影响直接覆盖刷写；本包 sw_version 为 "VB"（后缀顺序 UZ→VA→VB 递增，未跳号）。
2. 按你平时刷 VBF 的同一流程刷入 31667039VB.vbf（或用 ZIP 内解压出的同一文件，两者 SHA256 完全一致）；不要同时混刷其他后缀包。
3. 刷完车机重启后，先插着手机确认 CarPlay 起来、进入应用列表看到商店显示名 carplay ultra、图标右上角 V43、沃尔沃原版 Logo。
回滚（如本版实车不如 UY/V40 稳定或你不满意）：
- 直接刷回你认可的最稳定基线 UY/V40 原包：<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包\31667039UY.vbf（云端 ZIP https://aka.doubaocdn.com/s/zxfzTPEIXE，SHA256 e0a5acda10d7202b999146defefad5d4068846526a21ddc695fd666a4d6f99fb）；或以 UQ/V32 为回退基准（原包同样未做任何改动）。回滚不影响音频设置之外的个人数据，高德媒体声道保持你当前已调好的设置即可。

五、上车必须观察的 3 个现象（按顺序看，便于一眼定位）
1. Logo 与冷启动/插拔进入：插着手机不锁车冷启动（或按物理 Home 回 Logo 页后再点 Logo）——看点 Logo 是否几秒内直接进入全屏 CarPlay（不再等 35 s 左右）；再按 Home 回 Logo 再点几次（间隔大于 1 s）——看后台 Rx 是否不再被杀重启、每次都能进；最后做一次 USB 拔插（不拔 U 盘/不影响刷机件，只拔苹果手机线再插回）——看是否不用手动干预就能自动重连进 CarPlay。
2. 高德巡航/导航切换：手机保持连接并打开高德（确认手机高德「CarPlay 自动进入巡航」开着），先在仪表默认地图上观察，再在高德里发起一条路线导航——看仪表画面是否从蓝圆点全览/默认地图态切换为跟随路线的导航视角或巡航态，同时仪表转向卡是否跟随高德路线（不要看左下角“高德地图”水印，苹果地图也是高德底图；认准 11°C/10:32 原生状态栏下方居中的卡片与画面视角变化）。
3. 转向卡与底部 ETA 形态：导航中看 11°C/10:32 原生时间栏下方那张转向卡——是否是“小的一排”单行中文（整句显示、不再折成两行、不省略成 ...、不压左右转速/时速表盘）；同时看靠近底部行程栏上方是否重新出现底部 ETA 卡（到达时间/剩余里程一排）。也请顺便如实反馈：顶部单排卡高度（预计约 78 px，比 34 px 时间栏略高）在你的观感上能不能接受，或者还需要在哪个方向继续收。
