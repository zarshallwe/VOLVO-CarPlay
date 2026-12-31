【CarPlay UZ / V41 自用修复包（重做版，纯上游 luka-dev 方案）— 安装必看】

⚠️ 重要：本包替换 12-30 凌晨 00:33 发过的同名旧 UZ/V41 包！那个旧包用了自创状态机，请不要再下载或安装旧链接（https://aka.doubaocdn.com/s/HE7pJpRQcy 作废）。只装本次新发给你的 ZIP 里的包。Manifest 内 BuildVersion 为 v1.0.4-UZ-V41-LUKADEV，启动页右上角显示 V41。

一、为什么选这套方案（全部来自成熟上游源码，零自创协议、零自创状态机）
1. 母本保持你车上验证最稳定的 UY/V40（klusekP SensusCarPlay 同源 fork）框架不动，只改仪表会话相关代码；苹果的仪表导航保持原有跑通路径，绝不动 display() 的基础 schema（不抄奥迪 MHI 那套 uid/displayPanels 改动，避免弄坏已正常的苹果仪表）。
2. 核心照抄 luka-dev（mib2q-carplay-rgi）原版机制——该上游有车主实测确认“高德开启 CarPlay 引导设置后在仪表正常工作”（其文档 THIRD_PARTY_NAV_APPS.md L12 及 2026-09-25 车主记录），且明确记录了高德通过 CPSNavigator setAppSupportsInstrumentCluster: 共享 maps:/car/instrumentcluster 命名空间。
   横向排除了其他路线：
   - harman-f 的 suggestUI NOOP：依赖奥迪原厂 CarKit 替它切场景，我们自己写 socket 栈照抄 NOOP 就等于什么都不做（V40 就是这样只回 200 不切场景的）。
   - DiPlay 路线：不响应 suggestUI，且 MAP_WITH_CUSTOM_CARD 是靠车机自绘卡片叠加，不是你要求的原生跟随卡片，故不采用。
   - xcertplay_alt 路线：依赖额外开启 uiContext 特性才响应 suggestUI，多引入一套未验证特性协商，故不采用。
   - 历史 UV/UW/UX/V40 在你车上实测都“只有转向卡/不联动”，不作为参考标杆。

二、具体改了什么（对照 luka-dev 源码行号）
1. 修高德仪表不导航、不巡航：
   - 根因（结合你的真机日志 odbiornik.txt 验证）：
     (a) 你的日志里 iPhone 发来 9 次 suggestUI 都在控制通道 POST /command（83 字节 = params.urls 为空数组 urls:[]），因为旧 /info 没声明根 altScreenSuggestUIURLs，被手机 CarKit CARHandleSuggestUI 三方交集过滤成空。
     (b) V40 收到 111 首帧后（screen[1].count>0）就再也不发 showUI，对控制通道的 suggestUI 只回 200 不处理，所以仪表盘一直停在初始默认视图/转向卡。
   - 修法（逐字对齐 luka-dev altscreen_hook.c）：
     ① /info 根字典加 altScreenSuggestUIURLs 4 项（maps:/car/instrumentcluster、/map、/instructioncard、maps:/），对应 luka-dev build_suggest_urls L328-360；不在副屏 display 字典里重复写。
     ② enabledFeatures 仍只写 viewAreas + altScreen（luka-dev L2594-2595，不引入 uiContext）。
     ③ 在控制通道 /command 监听 suggestUI（luka-dev 钩的正是 AirPlayReceiverSessionControl，hook_framework.h L81-84；你的日志也证实 suggestUI 在这条线）：先回 HTTP 200 OK（同步写完 socket），再按 luka-dev L3735-3744 判断：111 流已建立连接（对应上游 gen!=0，不要求已出首帧、不自加帧数条件）就立即调 V40 原生的 askMap() 发 showUI{uuid,url} + forceKeyFrame{uuid}（与 DiPlay showClusterUrl L289-295 一致）；111 还没建流则只记日志等首帧触发，不瞎发。
     ④ 首帧触发一次（luka-dev first-IDR L2025-2035）：按上游 L2033→L2035 严格顺序先发 showUI、再发副屏 setNightMode。111 流断开重建后再触发一次。除此之外没有任何定时器、没有盲补、没有消抖、没有节流。
   - 彻底清除了上一版自创的 MapClusterPolicy（600ms 首发延迟、最多 3 次盲补、3 秒窗帧数差判断、400ms 消抖、2000ms 节流全部删除）。真机上高德每次发 suggestUI，车机都会像上游一样立即重声明正确的 maps 仪表场景，触发 iPhone 把高德导航/巡航切到仪表流。
2. 转向卡与 ETA 卡（各自导航时各自按你的要求修好，不做卡片共存）：
   - 场景 URL 固定 maps:/car/instrumentcluster?showSpeedLimit=no&showCompass=no&showETA=yes&maneuverLayout=topAligned（itemType 3 地图+卡片，topAligned 上转向、下 ETA）。苹果导航时是苹果的卡、高德导航/巡航时是高德的卡，谁导航就按谁的来。
   - 位置与大小：safeArea 顶贴 y=34（仪表上框线）、底贴 y=414（34+380，下框线），水平居中，宽度设为协议 Layout 1 允许的最小宽 165px（比 V40 的 300px 卡盘缩小 45%，两张卡宽度严格一致）。已按 luka-dev 反编译公式验算：窄框（safeW 165 < 588）+ 居中布局高度门槛 0.3×380=114 > 102.4 达标（不会掉成隐藏卡片布局），ETA 显示高度 380 > 202 达标。
   - 黑底白字：副屏单独声明 nightMode（CFBoolean true）并在首帧后发带副屏 uuid 的 setNightMode{uuid, nightMode:true}（luka-dev L3242-3278 与 CFBoolean 要求），根 nightMode 保持 false，只把仪表主题切深色，中控主屏白天/黑夜不被强制改黑。
   - 协议边界（如实说明）：字体、字号、圆角框型、以及高德 App 自己画进视频流的部分底色（例如高德蓝紫色 ETA 块）是 iPhone 端高德进程直接绘制成 H.264 画面的，车机协议无法指定 RGB 色号；我们能控制的位置、宽度、上下对齐、以及苹果原生卡的深色白字主题都已按上游实现。
3. 中控主屏（你已拍板的 Lysview 方案，保持不动）：
   - 物理尺寸 134×153mm（像素仍 748×856，比例误差 <0.3%，卡片不会被压扁），主屏 maxFPS=50，仪表保持 640×480 @ 110×83mm、30fps。
4. 硬约束保持不变：
   - 纯有线零蓝牙：包内只有 CarPlayUZ.exe 和 CarPlayUZRx.exe 两个可执行文件，绝无 *Bt* 程序和 btapi4.dll；点 Logo 进全屏、物理 Home 退出后不强制拉回；不抢屏幕资源 resourceID=1（changeModes 仅剩音频 resourceID=2）；无 U 盘日志导出/取证功能；保留沃尔沃 Logo 和 brand.ini 自用版签名。

三、U盘准备（极其重要，防止被残留旧包顶掉！）
1. 在电脑上把 U 盘根目录（含子目录）所有旧的 .vbf 文件全部删除，一个不留。
2. 解压本 ZIP，只把 31667039UZ.vbf 放进 U 盘根目录，确认根目录只有这一个 .vbf，拔出 U 盘。

四、最短安装与彻底重启步骤
1. 上车通电，按物理 Home 退回车机原生主页（不要停在 CarPlay 全屏界面），先不插 iPhone。
2. 插入 U 盘，在车机「设置 → 软件更新/安装应用」里找到 31667039UZ.vbf 确认安装，中途不断电、不拔 U 盘。
3. 提示安装完成可移除 U 盘后，拔出 U 盘。
4. 彻底断电重启：熄火、下车、锁车，等 2~3 分钟让车机完全休眠后，再上车点火（不要只按屏幕重启）。

五、上车前手机检查 1 项 + 上车必观察的 3 个现象
【手机必查（上游实测高德可用的硬性前提）】
在 iPhone 打开「高德地图 → 我的 → 设置（右上角齿轮）→ 导航设置」：确认「CarPlay / 车载仪表 / 仪表导航引导」相关开关处于开启状态（luka-dev 文档明确记录：AMap 在开启其 CarPlay guidance 设置后车主实测可用；若该开关关着，高德不会把仪表场景交给 CarPlay）。同时确保高德是最新版本、iPhone 保持有线连接。
【第 0 步先核对版本】点开车机 carplay ultra 图标：启动页右上角必须显示 V41！若显示 V40/V38 等说明装到了旧包，立刻停止测试。
现象 1（高德仪表导航与巡航联动 + 苹果仪表不坏）：
  (a) 用高德发起一次路线导航：观察仪表盘是否从初始默认地图/单转向卡，变成高德的导航地图画面（带转向与路况联动）；
  (b) 结束导航后手动点高德的「巡航」：观察仪表盘是否跟随切到高德巡航画面，不再一直停在默认初始地图；
  (c) 切到苹果地图导航/巡航一次：确认苹果地图在仪表盘依然正常（若之前苹果正常、装后苹果也坏了，立刻回滚）。
现象 2（各自导航时转向卡与 ETA 卡位置/大小/颜色）：
  分别在苹果导航时、高德导航/巡航时看仪表盘中央：上面转向卡是否贴近仪表上边框（y=34 附近）、下面 ETA 是否贴近下边框（y=414 附近），两张卡是否同宽、明显变小（宽约为 V40 的 55%），苹果卡是否为深黑底白字；中控主屏不能被强制变成夜间黑模式。
现象 3（中控地图与下方卡片比例）：
  看全屏 CarPlay 主屏（134×153mm @ 50fps）：地图区域是否比之前舒展（不再被底部卡片挤矮），底部卡片比例自然不压扁，整体像你满意的 Lysview 时期一样协调。

六、回滚方法（保留你车上稳定的 UY/V40 原包）
若高德仪表未达预期或出现任何异常，随时可以 1 分钟回滚：
把 U 盘里所有 .vbf 清空，只放入稳定版 UY/V40 的 31667039UY.vbf，按上面同样步骤安装并锁车休眠 2~3 分钟即可。
UY/V40 稳定包云端下载地址（手机可下载后解压到电脑再拷 U 盘）：
https://aka.doubaocdn.com/s/zxfzTPEIXE
如遇到中控界面卡死，长按物理 Home 键 10 秒强制重启 IHU。
说明：离线源码交叉对比、单测、VBF 校验、解包完整性、QML 渲染测试均已通过；实车效果需上车验收，若高德仍只出部分画面请如实反馈现象与手机高德版本，不夸口“离线即等于实车 100%”。