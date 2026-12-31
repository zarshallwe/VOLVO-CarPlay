【CarPlay VA / V42 自用修复包（纯上游对照方案）— 安装必看】

版本锁定：sw_version = "VA"，ApplicationVersion = 42，BuildVersion = "v1.0.4-VA-V42-UPSTREAM"，启动页右上角显示 V42，商店显示名 carplay ultra，自用沃尔沃原版 Logo 版（brand.ini = SL）。包内仅有 CarPlayVA.exe 与 CarPlayVARx.exe 两个可执行程序（无任何 *Bt* 程序、无 btapi4.dll，纯有线零蓝牙，不抢原车蓝牙电话）。
状态声明：本包为“离线验证通过、待实车验收”。离线单测（含 UBSan 与 20 万次随机模糊）、真实 /info 二进制编解往返、ARM 交叉编译、VBF 校验与三次独立解包、QML 渲染测试均已通过，但不能替代实车验收。

一、音频红线说明（按你的最新要求：音频不管、一行不动）
你后来明确说“没有，音频不管了，我把高德媒体声道开回来正常了。你把剩下三个修复好”。
因此本包对音频代码与配置零改动：
- session.h 中全部音频相关区段（音频格式/延迟、changeModes/owner_/music/buttons、Sounds 声道结构、音频 SETUP/TEARDOWN、feedback、/info 的 audioLatencies/audioFormats 含 media 0x8000）与 UZ 逐字节一致；机器比对确认全部改动的 37 行中，落在 192 行受保护音频代码内的行数为 0（连原注释都一字未动）。
- voice.h、lent.h、route.h、mix.h 四个音频头文件与 UZ 哈希完全一致。
- 真实编译运行 info() 后做二进制 plist 解析，音频 audioLatencies（8 项）与 audioFormats 与 UZ 原版 info() 输出逐项深度相等。
- 也没有回退参考 v38/v40 的任何代码。若装后听感再有变化，请检查手机端高德媒体声道开关和原车音效设置，本包没有改动任何音频参数。

二、三项有效修复：全部对照跑通的开源上游源码，不自创协议模板
对照对象只有两个官方上游：
- klusekP SensusCarPlay 官方 commit 998f5f5e（有线 CarPlay 会话发现/三段式引导 finder.h 官方原版）。
- luka-dev（mib2q-carplay-rgi）官方 altscreen_hook.c（副屏 /info 字典契约、Right→Center 两步 showUI、safeArea 与仪表场景）。V38 及你自己的插拔/点按记忆均不作为模板。

1. 第 1 项：Logo 点击进入全屏 & 不插拔手机冷启动点 Logo 连上全屏 CarPlay
（1）为什么“不锁车点 Logo 能进，冷启动点 Logo 无效”？冷启动到底关闭了什么？
- 不锁车/热态时，手机端 CarPlay 服务（carplayd）的空闲会话是热的，能看到我们发出的 mDNS 广播并主动连接我们的 52100 端口。你自己的真车日志 rx1.txt 记录过：5318ms 发现设备 → 5484ms 手机主动连入（仅 166ms）→ 6011ms 仪表流 111 → 6015ms modesChanged → 6026ms disableBluetooth → 6434ms 中控首帧。
- 锁车深度休眠（冷启动）后，“停掉/冷却”的是手机一侧 carplayd 的热会话状态：手机重新绑定到 USB iAP2 通道下发的车机原厂标识 deviceid（对应原厂 DiPO 监听端口 7000，而 7000 按上游 wall.h 规则本来就是封死入站的，防止手机直接连进原厂通道）。这时我们仍用自己的随机 MAC 发 Bonjour 并 ask 手机，手机只会回一个 HTTP 200（界面显示“手机已应答，正在快速接入 CarPlay…”），但手机端的主会话目标仍指向原厂 deviceid，不会触发 modesChanged，也不会给我们推 110 主屏视频流。另外 status.now==1 也可能是旧会话留下的僵尸标志（原代码收到 TEARDOWN 时只关屏幕句柄、没清 now），所以“等一会/重新插拔”有时能好、有时点 Logo 卡在“已应答”。
- 为什么拔插手机常常能解？拔插强制 USB iAP2 / NCM 网络重枚举、重新广播 _carplay-ctrl 并重新解析地址端口，相当于把手机 carplayd 从“只认原厂 deviceid”的僵住状态里推出来重走发现流程。我们要做的是让点 Logo 本身就能在软件里完成这件事，不再依赖插拔线。

（2）官方模板是什么？（真车日志已实证）
klusekP 官方 finder.h 的三段式发现/引导流程就是现成模板（官方原版 find step 三步逐级替换 deviceid）：
- Part 1（最初用自己 MAC）：mDNS 用自己标识并 ask(ownMac)。热态手机直接主动连入。
- Part 2（HTTP 头换用原厂 factory deviceid）：手机收到以原厂 deviceid 为目标的 HTTP 连接请求后，会把 carplayd 的目标端点指向原厂标识（这一步是把手机引导回“认车机”的轨道上）。
- Part 3（mDNS 广播里的 deviceid 也换成原厂 factory deviceid 并重新 announce）：此时我们在 Bonjour 里宣告的就是手机想要找的那个原厂 deviceid，但服务端口指向我们的 52100！手机按原厂 deviceid 来查找时就会主动连到我们的 52100，随后走完整 modesChanged → disableBluetooth（仅释放手机 CarPlay 对蓝牙音频的占用，绝不动原车蓝牙电话）→ 111/110 流建立 → 首帧画面。
- 官方原版在你车上的实测完整成功日志（odbiornik.txt，作为真车机制证据而非代码模板）：
  797ms 首次 ask 返回 200 → 40806ms 进入 Part 2（换 HTTP 头 factory）→ 三次 ask(factory) 仍 200 没来 → 66047ms 进入 Part 3（mDNS 换 factory 并 announce）→ 66740ms（693ms 后）手机主动 joins 连入 → 67427ms modesChanged → 67434ms disableBluetooth → 68001ms screen:1 → 68112ms 中控首帧。证明 Part 3 广播原厂 factory deviceid 后，手机确实会在 1 秒内主动来连 52100。
- 同时纠正此前一个误判：UW 的 rx2.txt 曾“提前 6 秒借 mDNS MAC”，日志里虽然出现 part3=1、joins=1、111 流建立，但持续 37 秒 modesChanged=0、disableBluetooth=0、110 主屏流=0——那只是建立了 111 仪表流的空会话，不是成功模板！所以本包严格走完整 Part 1 → Part 2 → Part 3 顺序，绝不提前跳步借 MAC。

（3）本包逐字采用与仅调整的时间参数
- src/finder.h 直接整文件覆盖为 klusekP 官方 998f5f5e 原版，只把定时枚举由官方 `Second=40000, Third=65000` 改为 `Second=10000, Third=35000`：
  - Part 1 热窗 10 秒（热态手机实测 0.2~1 秒内主动连入，10 秒足够，砍掉热态下死等自己 MAC 的 30 秒无效等待）。
  - Part 2 持续时长 = 35-10 = 25 秒，与官方 65-40 = 25 秒完全相等（不缩短手机切换 deviceid 所需的官方窗口）。
  - 预期时间（离线推算，待实车验证）：锁车冷启动首次建立会话约 35~40 秒出主画面；一旦进入过 Part 3，part 状态在 Rx 进程内粘滞保持（Rx 不重启就一直保留 Part 3 的 factory mDNS 身份），同进程后续重连/重新插线预期 <1~3 秒。全程只在内存改 deviceid（pairing::me.mac 与 macText），绝不写入 identity.bin，不污染持久配对身份。
  - 同时随官方原版覆盖移除了此前补丁引入的会话中途 bonjourFatal 误清 mDNS（你的 rx3.txt 日志 ~31.9s 曾因此中断）等问题；wall.h 与官方完全一致未改。

（4）点 Logo 为什么不杀正在握手的进程、晚到画面为什么能自动进全屏？
这是 host（界面进程 main.cpp/cpflow.h）侧的调用保护，不碰任何协议：
- 旧逻辑看到 Rx 已运行但还没出画面就可能清理重启 Rx——一旦杀掉 Rx，三段式的 part 进度会被清零、MAC 退回自己的 MAC，越点 Logo 越永远进不了 Part 3！
- VA 规则（已通过全组合单测）：
  - 已经有主画面在屏（videoOnScreen）→ 永不重启 Rx，只请求全屏。
  - Rx 存活且尚未建会话（status.now==0，正在跑三段式）且进程启动未满 90 秒 → 一律保留 Rx 继续跑（90 秒覆盖 35 秒三段式 + 充足 Bonjour 余量），连续点 Logo 也不会把它杀回第 0 步。90 秒仍未建会话才允许清理重启（冷却 45 秒限流）。
  - status.now==1（已建会话）但 30 秒内还有主画面活动或会话刚建立未满 30 秒 → 保留（绝不误杀正在建 110 流的会话）；只有主画面空闲 ≥30 秒的残留僵尸态才允许清理重启（45 秒冷却限流，冷却期间只做非破坏性的“解除手动停止 + 请求全屏”）。
  - 同一次点 Logo，QML 会发出 probe(1) 和 wantsFullScreen() 两个信号，VA 加了 600ms 同次点击合并窗口，第二次信号只补发全屏请求、不重复执行重启决策。
- 自动拉全屏窗口延长到请求后 90 秒：只要车机 HMI 把 CarPlay 放进了磁贴态（TILE）且用户没有按过物理 Home，就会自动重发全屏请求，直到第 35~40 秒晚到的 110 主画面弹出并进入全屏；用户一旦按物理 Home 退出全屏，立即停止自动拉回（Home 保护逻辑原样保留）。

（5）点哪里连接全屏 CarPlay？
- 启动页：点屏幕正中央的沃尔沃 Logo（带呼吸动效的那个车标）。
- 磁贴/非全屏态：点整屏 CarPlay 磁贴区域。
- 两者都汇入同一个 userCarPlayRequest 入口（明确清掉手动停止标志并请求全屏）。背景自启（1.5 秒自启）、后台死进程重试只在你没按过物理 Home/手动停止时才自动触发。

2. 第 2 项：高德仪表盘导航与巡航（官方 maps:/car/instrumentcluster 场景，非联动导航）
为什么 UZ/V41 里直接发 Center URL 会丢转向卡、或者高德不进仪表导航/巡航？对照 luka-dev 官方源码（altscreen_hook.c L3518–3624）找到三个直接原因：
- 原因 A（#212 根因，luka-dev L3541–3550）：iOS 的 CARInstrumentClusterController 对 URL 字符串做精确 strcmp 匹配：
  - 右侧对齐 URL（Right）：maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no
  - 居中目标 URL（Center）：maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no
  如果首次直接发 Center URL，iOS 会走 initWithLayout:（flag 0）整体替换自动布局对象，丢失 showETAWithTurnCard=1（只剩地图或丢卡）；正确顺序是 initialURL 先声明 Right（改自动布局对象）做 prime，再发 Center 得到 topAligned 目标布局。
- 原因 B（副屏 display 字典缺关键字段，luka-dev build_stream L613–635 与 build cluster dict L707–872）：
  - CARDisplayInfo（initWithPhysicalScreenDictionary）强依赖每个 display 有非空 initialVideoStreams（且元素 uuid 必须等于该屏真实 uuid），以及 uid 字段（缺 uid 会让 CarKit 解析返回 nil 拒掉整个 displays）；并且 uid/displayPanels 是 CarKit 读取物理屏描述的入口。luka-dev 在副屏省略 primaryInputDevice 与 features（避免虚拟旋钮 HID 把按键路由到仪表场景去控制错屏——旋钮继续控制主屏 CarPlay，主屏的 features=10 与 primaryInputDevice=1 原样保留不动）。
  - properties 必须写 ["Instrument Cluster", "showsInstruments"]：showsInstruments 在 CarKit 里默认 NO，一旦省略，displayLocation = showsInstruments ^ 1 = 1（变成中控镜像视角）；写上后 displayLocation = 0，才是仪表 3D/overview 场景视角（巡航/导航地图视角）！
- 原因 C（luka-dev 精确两步 showUI 链与 suggestUI 处理，L3049–3105、L3589–3624、L3688–3745）：
  - /info 根 extendedFeatures 追加 "altScreen"、"viewAreas"（保留原 vocoderInfo、enhancedRequestCarUI；控制通道 SETUP 响应的 enabledFeatures 仍严格只有 viewAreas + altScreen 两项，与 luka-dev L2594–2595 一致，不加 uiContext）。/info 里 displays 和 displayPanels 各自独立建树（不共享内存节点），初始 initialURL 在副屏设为 Right URL，altScreenSuggestUIURLs 保持原 4 项不动。
  - showUI 严格两步：Step 1 发 Right URL（prime，带本 CSeq 记录 pendingChain），收到该 CSeq 的 HTTP 响应后才发 Step 2 Center URL（chain=0，其响应绝不再触发下一步——链深严格 ≤2）。Step 1 非 200 也回退发一次 Center；Step 1 同步发送失败立即发一次 Center；同一时刻只允许一个 prime 在途防重入；5 秒没收到 ACK 只释放槽位绝不自动重发；代次（111 SETUP 提交新 gen、111 TEARDOWN/endSession 清 gen）变化后旧 CSeq 响应一律作废。
  - 触发点严格对齐上游三处：111 首帧触发一次（先发 showUI 链，再发带副屏 uuid 的 setNightMode{nightMode:true}，顺序同 luka-dev first-IDR）；手机在 /command 发来 suggestUI 时先同步回 HTTP 200 OK，再在已有已提交 111 会话时立即执行一次 Right→Center（luka-dev force_reprime 语义），未提交 111 时记下延后标记等 first-IDR 补发；suggestUI 分支本身不发 setNightMode。111 断开重建后新代次重新具备首帧触发资格。没有自创的盲补次数、没有循环重发定时器（仅保留 UZ 原有的关键帧节流循环不动）。
  - 苹果地图与高德共享同一个 maps: 命名空间（CPSNavigator setAppSupportsInstrumentCluster:）：车端对副屏 uuid 发 maps:/car/instrumentcluster... 的 showUI，由手机当前前台的导航 App 负责画仪表内容——天然是谁在前台导航/巡航就出谁的画面，不共存、不串台。

3. 第 3 项：苹果地图与高德各自的转向卡 + ETA 卡（大小一致、贴上下可见框、不省略成 ...）
- 卡位置与宽度参数：副屏 viewAreas[0].safeArea = (originX=168, originY=34, width=304, height=380)，drawUIOutsideSafeArea=false。顶在 y=34（可见上沿）、底在 34+380=414（可见下沿），与 UZ 实车贴顶贴底的位置完全一致；safeH=380 > 202 满足 iOS Layout 1 的 ETA 显示高度门槛。
- 为什么宽度从 UZ 的 165 改回 304（用你两张实车照片交叉标定，不靠猜）：
  - UQ 标杆（area(168,8,304,414)，宽 304）实拍 IMG_4953：卡盘宽度被 iOS Layout 1 公式 clamp(safeW, 165, 300) 算为 300 源像素，实测画面卡盘宽正好 300 源像素，“← 128米”与“14:07 到达 18 分钟”完整单行显示、无省略号。
  - UZ 坏卡（area(238,34,165,380)，宽 165）实拍 IMG_4979：纵向位置极好（上卡距可见顶仅约 0.9 源像素、ETA 距可见底约 4.2 源像素），唯一死因是宽 165 触发公式下限 clamp(165,165,300)=165，把卡盘压成 165 像素细条，只剩橙色 i 和“...”。
  - 所以 VA 横向取 UQ 验证过的 304（得到 300 源像素卡盘宽），纵向保留 UZ 验证过贴框的 y=34 / h=380。卡盘中心 x = 168+152 = 320（正好在 640 宽仪表中央），300 宽卡盘实际落在 x≈170..470，而仪表可见区域横向是 x=88..552，左右各留约 82 像素余量，完全不碰两侧表盘。
  - 转向卡与 ETA 由 iOS 在同一个 platter（卡盘容器）里上下排布，天然同宽、大小一致。卡片 100% 由 iPhone 原生绘制（车端 dim.h/cluster_cards.h 等自绘文件完全未接入也未改动）。
- 深色与协议边界（如实说明，不做像素染色 hack）：副屏 nightMode=true 并在首帧后对副屏 uuid 发 setNightMode（主屏根 nightMode 保持 false，中控白天/黑夜不被强制改黑）。苹果地图在协议深色下是深黑底白字；高德深色卡实测像素为深石板灰底白字（RGB 约 100,101,114），协议无法强制把高德自绘像素底改成纯 #000，字体/字号/圆角也由 iPhone 端绘制。
- 边界预期：高德“纯巡航、未设目的地”时本身没有转向和 ETA 数据，仪表显示巡航地图画面而不出转向/ETA 小卡是正常现象；发起导航后才会出现转向卡与 ETA 卡。

三、其他保持不变的红线
- 中控主屏 Lysview 参数完全不动：748×856 @ 134×153mm、maxFPS=50、features=10、primaryInputDevice=1（与物理比例误差 <0.3%，卡片不被压扁）；仪表 640×480 @ 110×83mm、30fps。dim.h、dim_edge.h、plane.h、wall.h、full.h、status.h、decoder.h、plist.h 与 UZ 逐字节一致。
- 绝不发送 resourceID=1 的屏幕 changeModes（全文件 changeModes 仅 1 处音频 resourceID=2）。
- 物理 Home 退出全屏后不强制拉回；物理 Home 在冷启动三段式进行中按下也受尊重（后台自动重试不会越过 Home 把你的页面抢回来）。
- 纯有线零蓝牙：不动原车蓝牙电话（disableBluetooth→letGo 逻辑保留），包内零 *Bt*、零 btapi4.dll。
- 界面保留沃尔沃原版车标 brand_logo.png（sha256 前缀 4f40985233e62b9c）、呼吸动效、底部个人签名、右上角版本号 V42、brand.ini=b'SL'，无任何日志导出/测试/取证按钮或深度转储代码（QML 除版本号一行外与 UZ 零差异）。

四、离线验证记录（全部通过后才打包）
- Host 单测（普通 -O2 与 UBSan -fsanitize=undefined 两种模式全过）：
  - logoRxAction 280 组全组合真值表 + 模拟冷启动 0~89s 每秒连点一次共 90 次连点（0 次杀活 Rx）+ Home/回弹/去抖/自动重试门禁。
  - MapShowUi 确定性场景 A–F（Right→Center 只链一次、非 200 兜底、同步发送失败兜底、跨代次/TEARDOWN 后旧 ACK 作废、5s 超时释放不重发、超时后迟到旧 ACK 被忽略）+ 200,000 次随机模糊测试（混入随机同步发送失败）：严格验证“任何 ACK 最多触发 1 次发送且必为 Center，非在途 Step 1 的 ACK 绝不触发任何发送”。
  - 真实 info() 二进制 bplist 编解往返：编码 9095 字节、对象+键总数 577（上限 1280，余量充足），用真实 plist::Reader 解析核对 displays 与 displayPanels 两棵独立树的所有尺寸/UUID/uid/initialVideoStreams/safeArea/properties/initialURL 字段，并与 UZ info() 对拍音频段完全一致。
- 静态红线审计：session.h 全部改动行 0 触碰 192 行受保护音频行；QML 仅版本号 1 行变化；app.conf 仅 Version = 42 一行变化；voice/lent/route/mix 四个头文件哈希与 UZ 相同。
- ARM 交叉编译：CarPlayVA.exe（81920 B，machine=0x01c2）与 CarPlayVARx.exe（352256 B，machine=0x01c2）全新编译（已先删除 out 目录清掉 UZ 旧缓存）；PE 字符串与导入表核验：Rx 导入 DLL 仅 COREDLL.dll，View 导入表无任何蓝牙 DLL；Rx 内确认编入 part 2/part 3 三段式日志、Center/Right 完整 URL、displayPanels/initialVideoStreams/showsInstruments；二进制内无 CarPlayVABt/btapi4.dll/uiContext/deepdump/CarPlayUZ 残留。
- 打包核验：vbf.py check + info（checksums, offsets and sizes all agree）；从原始 VBF、桌面最终 VBF、桌面 ZIP 内解出的 VBF 三处独立解包各 21 个文件、app 内 18 个文件逐字节相等；三处 QML 均跑过 preview.py --test（Logo 像素居中/呼吸/点击）与 80 组状态矩阵测试；桌面历史 UN/UQ/UV/UW/UX/UY 包 SHA256 前后不变。

五、U 盘准备与最短安装步骤（防止旧包残留顶掉）
1. 在电脑上把 U 盘根目录及所有子目录里旧的 .vbf 文件全部删除，一个不留。
2. 解压本 ZIP，只把 31667039VA.vbf 放进 U 盘根目录（确认全 U 盘只有这一个 .vbf），安全弹出 U 盘。
3. 上车通电，按物理 Home 退回车机原生主页（不要停在 CarPlay 全屏），先不插 iPhone。
4. 插入 U 盘，在车机「设置 → 软件更新 / 安装应用」里找到 31667039VA.vbf 确认安装，中途不断电、不拔 U 盘。
5. 提示安装完成可移除 U 盘后，拔出 U 盘。
6. 彻底断电休眠（这一步同时也是冷启动测试的标准前置条件）：熄火、下车、锁车，等 2~3 分钟让车机与手机端 CarPlay 连接完全休眠。

六、上车前 1 项手机设置 + 必观察的 3 个现象
【手机设置检查（第 2 项的前提）】
- iPhone 已升级到你常用的高德最新版本；确认高德「设置 → 导航设置 → CarPlay 设置」里的「CarPlay 自动进入巡航」已开启（你说已经开了，上车前再瞄一眼没被系统更新重置）；顺带确认「CarPlay / 车载仪表」相关开关开启。手机用原装/可靠数据线插在车机 USB 口。

【第 0 步：先核对版本号】
点开车机 carplay ultra 图标：启动页右上角必须显示 V42！若显示 V41/V40 或其他版本号，说明装到了旧包，立刻停止测试并重新检查 U 盘。

【现象 1：Logo 点击进入全屏 + 不插拔手机冷启动点 Logo】
(a) 热态测试（车已醒着、不锁车）：
    在启动页点中央沃尔沃 Logo（或磁贴页点磁贴）：预期 1~3 秒内直接进入全屏 CarPlay，不再卡在“手机已应答”或要点好几次。可以故意在连接途中再连点 2~3 下 Logo：预期不会闪退重启黑屏重来（正在握手的 Rx 不会被杀掉）。
(b) 冷启动测试（锁车休眠 2~3 分钟后重新上车点火）：
    关键动作：iPhone 在锁车前就已经插在线上，整个冷启动过程绝对不要拔插手机！点火回到主页后点一次启动页中央的沃尔沃 Logo（点一下即可，之后耐心等，别频繁点）：
    - 前 35 秒左右处于三段式引导窗口（界面可能还在启动页或磁贴页，这是预期过程，不是卡死）。
    - 预期在约 35~40 秒时手机主动连入我们的 52100 端口，并自动弹出进入全屏 CarPlay（无需插拔手机、无需再点第二下）。
    - 请记录：从点 Logo 到出现全屏 CarPlay 画面大概用了多少秒，以及仪表有没有一起出画面。
    - 若 40 秒左右已经看到画面出现在小窗/磁贴里但没自动铺满全屏，也请先别按 Home、等到第 45 秒观察是否自动拉进全屏，并把这个现象如实记下来。

【现象 2：高德仪表导航与巡航（maps:/car/instrumentcluster）】
(a) 全屏 CarPlay 下在手机上用高德发起一次导航：观察仪表盘是否进入高德官方仪表导航场景（仪表视角地图/导航画面，而不是镜像中控小窗，也不是一直停在默认初始地图）。
(b) 结束导航后手动开启高德的「巡航」（你手机已开自动进入巡航，也可观察自动触发）：观察仪表盘是否跟随切到高德巡航视图。注意：纯巡航无目的地时显示巡航地图、没有转向/ETA 小卡是正常的。
(c) 切到苹果地图导航/巡航一次：确认苹果地图在仪表盘依然正常（苹果仪表没坏是底线）。

【现象 3：苹果与高德各自的转向卡 + ETA 卡】
分别在“苹果地图导航中”和“高德导航中”观察仪表中央区域：
- 宽度和文字：卡片不再是 UZ 那种 165px 细条（只剩橙色 i 和“...”），预期卡盘宽约 300 源像素（与 UQ 标杆同宽），完整显示转向方向+距离文字和下方到达时间/剩余时间，不出现“...”省略号。
- 位置与一致感：上转向卡贴近仪表可见上沿（y≈34），下 ETA 贴近可见下沿（y≈414），左右居中落在两块表盘中间（不压表盘刻度），上下两张卡宽度一致。
- 谁导航出谁卡：苹果导航时只出苹果的卡，高德导航时只出高德的卡，不叠加共存。
- 颜色：苹果预期深黑底白字；高德在深色模式下预期是深灰底白字（高德自身绘制的底色，不是纯黑属正常）。同时确认中控主屏没有被强制变成夜间黑模式、主屏地图比例依然舒展。

七、回滚方法
若出现任何异常（例如苹果仪表也坏了、画面卡死、长时间黑屏），随时 1 分钟回滚到稳定版 UY/V40：
1. 把 U 盘里所有 .vbf 清空，只放入稳定版 UY/V40 的 31667039UY.vbf（桌面路径：<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包\31667039UY.vbf，SHA256：e0a5acda10d7202b999146defefad5d4068846526a21ddc695fd666a4d6f99fb）。
2. 手机可下载的 UY/V40 回滚 ZIP 云端地址（下载后电脑解压拷入 U 盘根目录）：
   https://aka.doubaocdn.com/s/zxfzTPEIXE
3. 按上面同样步骤安装并锁车休眠 2~3 分钟即可。
4. 若遇中控界面完全卡死，长按物理 Home 键 10 秒强制重启 IHU（不影响已安装的 VBF，重启后再走正常回滚流程）。
