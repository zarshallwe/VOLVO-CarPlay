SensusCarPlay UI-V25（覆盖 Lysview 槽位 0xB9）— 安装与使用说明
====================================================================

VBF 文件：31667039UI.vbf
大小：382450 字节
SHA256：7261db302b996539e623cbc573ba22df5a6380f86070e99183eb32be289f229e

一、为什么这样能直接覆盖原来的 Lysview？
- PackageID = 0x000000B9（与车上 Lysview 同一槽位，装完仍是一个图标，不会多出第二个 CarPlay 应用）
- ApplicationVersion = 25（高于车上已装的 UH Version=24）
- sw_part_number = 31667039，sw_version = UI（两个大写字母，符合车机 VBF 命名规则）
- ViewProcessName = SensusCarPlay.exe（与旧的 LysviewUH.exe 完全不同名，不会触发 EXE 被占用锁死）
- 不写 ServiceProcessName1（绝不随车自启、不抢页面、不卡收音机就绪）
- 包内不含任何 Lysview 的 EXE（只覆盖官方 SensusCarPlay 文件；旧 Lysview 文件虽残留在硬盘目录里但不再被引用）

二、U 盘刷写与首次启动（重要！必须按顺序）
1. 把 31667039UI.vbf 放到 FAT32/exFAT U 盘根目录（若车上读 U 盘目录需放进原来放 UH VBF 的同一位置），插车刷写安装。
2. 刷完【先彻底重启一次车机】（熄火锁车下电等几分钟，或用重启方式让 IHU 冷启动），再去应用列表打开图标！
   原因：QtArbiter 内存里还缓存着旧的 ViewProcessName=LysviewUH.exe，不重启直接点会拉起旧的 Lysview。
3. 用法与原 Lysview 相反（务必先看屏幕中文提示）：
   - 先拔掉 iPhone 数据线 → 打开 SensusCarPlay → 点「开始连接」；
   - 等屏幕出现「接收器已就绪：请现在解锁 iPhone 并插入数据线，手机上点「允许」」后，
     解锁 iPhone 插数据线，并在手机上点「允许」CarPlay。
   - 连接成功后：中控为 748×856 竖屏全宽 CarPlay，仪表为独立 640×480 地图流（自带到达时间 ETA 和限速，不裁切）。
   - 右上角齿轮「测试」页可实时看 9 项中文连接状态（防火墙/广播/iPhone 应答/签名/画面/仪表地图等）。

三、切回原车原厂 CarPlay
- 在 SensusCarPlay 主界面点「停止」→ 拔掉 iPhone 数据线再重插（若未恢复就重启一次车机）。
- 本程序对 DiPO/防火墙/音源的所有改动都在内存里，重启车机即恢复原样；退出或崩溃时程序也会自动恢复缓冲区。

四、已通过的验证（全部机器实证，非推测）
- 源码基线：klusekP/SensusCarPlay 1.0.4-beta（commit be23a72）官方源码 + 官方商店包 0x000000E9-1.0.4-beta.zip。
- C++ 只改了 3 处自包 ID 引用（reopen.h 两处 0x000000e9→0x000000b9、boot.h 一处 0x000000E9.zip→0x000000B9.zip）。
  编译产物与官方 EXE 二进制逐字节对比：
  * SensusCarPlay.exe：仅 2 字节差异（PE 时间戳 0x80/0x81），机器码 100% 一致。
  * SensusCarPlayBluetooth.exe：仅 2 字节差异（PE 时间戳）。
  * SensusCarPlayReceiver.exe：仅 4 字节差异（PE 时间戳 2 字节 + 'E'→'B' 1 字节 + 'e'→'b' 1 字节）。
- 本车真机 DiPO.exe（799,232 B）0x1E000..0x38000 的 FNV 校验和实测 = 0x4971FD1F，与作者 DiPO 错误抑制开关要求完全一致。
- QML 只改双引号内的中文文案与版本字符串 "1.0.4-UI-V25"：去掉字符串后的代码骨架（条件/坐标/尺寸/probe 参数/objectName）与官方 100% 逐字节相同。
- 作者原版 preview.py --test（未改任何断言，仅注入 Windows 微软雅黑字体）对汉化后 QML 运行结果：rc=0，输出 OK。
- 云端中文 OCR 对 6 张实渲染截图（首页/等插线/设置/测试正常态/测试错误态/删除确认态）核验：汉字识别置信度普遍 0.99+（排除方框乱码），任意两文本框重叠率 <15%（实测均为 0），全部在面板边界内、不压版本行。
- VBF 经 vbf.py check + 独立 unpack 解包，解包出的 app 目录全部文件 SHA256 与打包源 100% 一致，两个图标文件校验一致。
