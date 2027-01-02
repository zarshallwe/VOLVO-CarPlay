# 逆向工程手册：`DiPO.exe`、`DipoClient.dll` 与 Unicorn 取证

本文整理本项目在 Windows CE (ARMv7) 车机协议栈上做只读内存定位、离线机器码仿真（Unicorn）、运行时内存注入时用到的方法、精确偏移表和踩过的坑。

> **法律与安全边界**：本仓库**不包含**任何从车机提取的 `DiPO.exe`、`DipoClient.dll`、Qt5 DLL 或其它原厂二进制文件（也不包含它们的可链接 `.lib`/`.pdb`）。`research/` 里的脚本原本直接读写本机从车上只读导出的固件文件；公开版已把所有个人绝对路径替换为 `<LOCAL_USER>`，请在你自己的电脑上改为你自己合法持有的转储文件路径后再运行。

---

## 1. 目标平台与基本事实

- **系统**：沃尔沃老款 Sensus（P3 平台 IHU）运行的 **Windows Embedded Compact（Windows CE）**，处理器 **ARMv7-A（Thumb-2 代码为主，混合少量 ARM 跳板）**。
- **进程与动态库**：
  - `DiPO.exe`：原厂 CarPlay 协议守护/桥接进程。主程序固定加载基址 `0x10000`（非 ASLR 可执行映像）。
  - `DipoClient.dll`：由 `DiPO.exe` 加载的核心 CarPlay 协议栈动态库（CF 风格对象、RTSP/SETUP、流加解密、触摸事件都在里面）。DLL 加载基址动态，需要每次通过特征指针反推。
  - 车机系统 DLL：`coredll.dll`（CE 版 Win32 API：`VirtualAllocEx`、`CreateThread`、`WaitForSingleObject`、`CloseHandle`、`GetTickCount` 等）和 `ws2.dll`（Winsock：`accept`、`recv`、`closesocket`、`ioctlsocket`、`select`）。在 CE 上这两个系统库在所有进程里加载地址相同，所以 `into.c` 可以在 App 进程里查到它们的函数地址直接填进 `p->does[]` 给 `DiPO.exe` 里的代码用。
- **工具链**：Python 3 + `pefile`（或直接解析 PE 头）+ `capstone`（ARM/Thumb 反汇编）+ `unicorn>=2`（CPU 模拟执行）+ `ziglang==0.17.1`（交叉编译 ARM Thumb 目标）。

---

## 2. `DiPO.exe` 版本识别（`core/carplay.c`）

不能凭用户口报的车机年份判断 BuildID，必须读代码段算哈希：

- 读取地址（进程虚拟地址 VA）：`CODE = 0x1E000`，长度 `CODE_BYTES = 0x1A000`（即 `0x1E000` 到 `0x37FFF`）。
- 算法：**32 位 FNV-1a 按字累加**：每次读 32 位字 `w`，`h = (h ^ w) * 0x01000193`（模 2^32），初值 `h = 0x811C9DC5`。通过 `ReadProcessMemory` 跨进程读。
- 已知三个分支定义（`core/carplay.c` `BUILDS[]`）：

| BuildID（FNV） | `places.ui` | `car_30` | 分支内 fps 字段 | 本分支实际能力 |
|---|---|---|---|---|
| `0x4971FD1F` | `0xBF124` | `0` | `45` | **测试车 IHU 3.2 实车验证版本**。`places.ui` 是原厂请求 UI/Import 表槽位偏移，用于 `forceFullScreen` 等命令，非零才能做仪表地图链接入。 |
| `0x0F5D5C05` | **`0`**（本分支刻意置 0） | `0` | `45` | 偏移由 `zengchao0215`（Lysview PR #2）找出。在 `WH` 及 V89 分支该槽位未验证可用，所以 `places.ui` 写 0，仪表地图主动拒绝并报 `DIM_OTHER`，**不会乱写内存**；主屏全屏尺寸仍可用于主屏适配。 |
| `0xD9E75D0D` | `0` | `1`（走 IHU 3.0 `car30.c`） | `30` | IHU 3.0 分支（偏移来自 `kaamo5`）；`into.c` 的 `CODE_30.map=0`，**本分支 IHU 3.0 不支持仪表地图**。 |

**踩坑提醒**：
- `DiPO.exe` 里的函数地址 VA 包含固定 `ImageBase 0x10000`，`into.c`/`map.c` 里写 `0x74E2C` 这类地址是 `DipoClient.dll` 的 **RVA**（相对 `DipoClient.dll` 基址），两者基准不同，写脚本时千万不要混用。`map.c` 里出现 `0x4971FD1F` 相关的硬编码偏移都必须与 `BUILDS` 对应。
- 曾有版本在 `0F5D5C05` 上强行填一个未验证的 `places.ui` 偏移，导致握手失败或 CarPlay 报错退出（`VE/V46` 插 iPhone 17 Air 无法连接也是历史教训之一，见版本史）。

---

## 3. `DipoClient.dll` 识别与偏移总表（`core/into.c`、`core/inside.c`）

### 3.1 基址定位与代码校验

1. 从 `server` 对象 `+0x1C` 读 `copyProperty` 相关函数指针 `hook[0]`；先用 `lib = hook[0] - LIBRARY[i].at.copy`（IHU 3.2 的 `at.copy = 0x74540`）试算候选基址。
2. 校验 `lib & 0xFFF == 0` 且 `*(u32*)(lib + at.client) == build->client`（即库内全局 client 指针指向的正是我们当前跟踪的 `DiPO.exe` client 对象）。
3. `known(i)` 对 `CODE_32` **58 段**机器码字流计算 FNV-1a 32 位（每段独立起始地址与字数，区间之间间隙不参与），和必须为 **`0xFFAB90C8`**（IHU 3.2）。IHU 3.0 另一组 `CODE_30` 对应 `0xEE80186C`（该表来自 `mazzarin` 的 Stormbreaker 0.1.14 GPLv2 反汇编整理，`into.c:18` 有署名；本分支 `map=0`）。

### 3.2 `inside.c` 内硬编码 RVA 总表（仅对 `SUM_32 = 0xFFAB90C8` 有效！）

以下全部通过 `LIB(x)` = `p->lib + x` 寻址：

#### CF 键常量对象地址（`inside.c:38-39`）
| 键名宏 | RVA | 对应字符串/含义 |
|---|---|---|
| `K_DISPLAYS` | `0x7E460` | `displays` |
| `K_TYPE` | `0x7E14C` | `type` |
| `K_UUID` | `0x7E39C` | `uuid` |
| `K_FPS` | `0x82050` | `fps` |
| `K_WIDE` / `K_HIGH` | `0x82038` / `0x82020` | 物理宽/高（mm） |
| `K_WIDTH` / `K_HEIGHT` | `0x8200C` / `0x81FF4` | 像素宽/高 |
| `K_FEATURES` | `0x7EC34` | `features` |
| `K_STREAMS` | `0x7E8F8` | `streams` |
| `K_ID` | `0x7FC48` | `id` |
| `K_PORT` | `0x81A98` | `port` |
| `K_EXTENDED` | `0x7F5CC` | `extendedFeatures`（features 挂在它的键下） |
| `K_VEHICLE` | `0x7F410` | `vehicleInformation` |
| `K_FORCE_KEY` | `0x811AC` | `forceKeyFrame` |
| `K_PARAMS` | `0x7F38C` | `params` |
| `K_URL` | `0x80BFC` | `url` |

#### 库内函数与辅助 API（`inside.c:40-43`）
| 名称宏 | RVA | 用途 |
|---|---|---|
| `DICT_NEW` / `DICT_GET` / `DICT_SET` | `0x1CA60` / `0x1CAD4` / `0x1CAF8` | 建/读/写字典 |
| `DICT_KEYS` / `DICT_VALUES`（键/值类型数组常量地址） | `0x82E90` / `0x82EA8` | `dictionary(p)` 用库自己的 CFDictionary 建表 |
| `DICT_TYPE` / `DICT_TYPED` / `DICT_NUMBER` / `DICT_SET_NUMBER` | `0x1CA5C` / `0x26160` / … / `0x2762C` | 类型 ID 获取、按类型安全读键值、数值读写 |
| `LIST_NEW` / `LIST_ADD` / `LIST_COUNT` / `LIST_TYPE` / `LIST_TYPED` | `0x1C6D0` / `0x1C768` / `0x1C720` / `0x1C614` / `0x25D54` | 数组建/增/读 |
| `TEXT_NEW` / `RELEASE` | `0x1CCA4` / `0x1C5E4` | 以 UTF-8（`0x08000100`）建字符串对象、引用计数减一 |
| `ADD_STREAM` | `0xBEF0` | 往 SETUP 回应字典里追加一条流声明 |
| `LISTEN` | `0x543E4` | 库内封装的本机 TCP 监听（绑定指定 family 并返回监听 socket 与端口） |
| `KEY_OLD` / `KEY_NEW` | `0x18580` / `0xC248` | 未配对 AES 会话密钥派生 / 已配对 ChaCha20 流密钥派生 |
| `AES_BEGIN` / `AES_RUN` / `AES_END` | `0x2ADD0` / `0x2A864` / `0x2AA70` | AES 解密上下文操作（缓冲状态 `aes[16]` = 0x40 字节，数组声明 16 个 u32） |
| `CHACHA_BEGIN` / `CHACHA_ALSO` / `CHACHA_RUN` / `CHACHA_END` | `0x2C264` / `0x2C878` / `0x2C920` / `0x2CAF0` | ChaCha20-Poly1305（上下文 `chacha[72]`） |

#### 特殊固定常量与调用点标记
- **`MEM(LIB(0xA1630))` —— `CFBoolean` True 对象指针所在的内存单元**：
  - 在库内 `0x10148` 处能见到原编译器生成的用法：`ldr r3, [0xA1630]; ldr r2, [r3]; bl DICT_SET`（见 `inside.c:78` 注释）。
  - **坑**：`0xA1630` 是数据/常量池指针单元 RVA，**不在 `CODE_32` 的 58 段代码字校验区间里**。如果你为新版 `DipoClient.dll` 重新匹配了 `SUM_32`，必须重新在反汇编里找一个设置布尔 true 的 `DICT_SET` 调用点，确认它 `ldr` 的字面量池地址是不是 `0xA1630`。
- **SETUP 调用点校验常量**：`inside_on_setup` 里 `go_on = LIB(0x74E2C)`（原 `S_SETUP` 函数），`r[12] == LIB(0x1622C)` 和 `kept[8] == LIB(0x8080)`（保存栈上的返回地址指纹，用来确认此刻确实处在预期的调用者栈帧里，防止其它路径调用 `S_SETUP` 时读错偏移写坏 `answer`）。
- **`inside_on_info` 调用点校验**：`r[1] == LIB(K_VEHICLE)`（键为 `vehicleInformation`），且 `kept[8] == LIB(0x7594)`（调用者返回地址 RVA，`kept = r + 13 + 0x58/4`，`answer` 在 `kept[1]`）。`two_fingers` 对触摸描述符的挂钩点则用 `LIB(p->at.asked)` / `LIB(p->at.asks)` 和 `at.answers` 校验。

#### Session 对象结构偏移（`inside.c:44`）
| 宏 | 偏移 | 含义 |
|---|---|---|
| `S_SETUP` | `+0x48` | 会话在回应 SETUP 前调用的内部函数指针 |
| `S_FAMILY` | `+0x94` | 会话网络地址族（`AF_INET` 等，供 `LISTEN` 使用） |
| `S_KEY` | `+0x11C` | 未配对会话的 AES 密钥材料偏移 |
| `S_PAIRED` | `+0x310` | 是否已配对（非 0 走 ChaCha20 分支） |

#### `lib_places`（`inside.h:14-24` 与 `into.c` 表）
触摸与描述符相关偏移（IHU 3.2）：`hid = 0x7E44C`（`hidDevices` 键）、`screen = 0x7E384`（`hidDescriptor` 键）、`own = 0x9F458`（原厂 71 字节单指 HID 描述符常量）、`touch = 0x30`、`report = 0x3C`、`context = 0x40`（client→touch screen 指针、touch→回调 `+0x3C` 与绑定 session `+0x40`）、`s_ui = 0x3C`、`settings = 0x3C`（client 里尺寸结构偏移，再 `+0x60` 为像素宽高数组）。

### 3.3 DiPO.exe 本身的输入与按键地址（方向盘按键线研究所得）

- `DiPO.exe` 原生 `UserInput` 函数 VA：**`0x37828`**（前 3 个字：`0xE1A0C00D` (`mov r12, sp` 类序言)、`0xE92D0003`、`0xE92D5010`）。挂 inline hook 时写 `0xE51FF004`（`ldr pc, [pc, #-4]`）+ 跳转地址，原函数覆盖处跳回 `0x37830`（Thumb/ARM 具体指令态以转储反汇编为准）。
- 事件结构 `ev`：`ev + 0x10` = `button_id`（`2` = Play/Pause，`0` = Next，`1` = Previous，`5` = Siri）；`ev + 0x14` = `press_type`（`0` = down，`1` = hold/repeat，`2` = release）。
- **这些是 `DiPO.exe` 的 VA，不是 `DipoClient.dll` 的 RVA！** 混库会导致补丁打到完全错误的地方（历史上 `UserInput` hook 失效或把车机按死的重要原因之一）。

---

## 4. 用 Unicorn 做“最小证伪实验”的方法论

本仓库 `research/` 收录了这套方法论的真实脚本与运行输出：

1. **自写 PE 加载器（`research/unicorn-pe-scripts/uc_pe.py`）**：
   把你自己从车上导出的 `DipoClient.dll` 按 `ImageBase` 映射进 Unicorn 的虚拟地址空间，填好 `.reloc`（如需改基址）、`Import Table`（把外部 API 指向预分配的 stub thunk 地址并挂上 Python `UC_HOOK_CODE` 回调模拟返回值），把 `.data`/`.bss` 初始化。
   - **价值**：不需要在车机上刷危险代码，就能直接执行原厂 `DipoClient.dll` 的真实机器码函数（例如密钥派生、ChaCha20 加解密、字典操作、RTSP 报文解析），验证你猜的函数签名、参数顺序、缓冲区长度是否成立。
2. **假桩 vs 真库的边界**：
   - 纯 Python stub 返回自己设定的假数据，只能证明“我们的代码按我们以为的接口逻辑跑通了”，**不能证明真 DLL 接受这个接口**。
   - 所以 `research/unicorn-pe-scripts/` 区分了 `falsify_rtsp_uc.py`（真 Unicorn 跑库代码证伪）与 `test_stub_unicorn.py`（桩测试）。看逆向结论时先问：**这个结果是用真库机器码跑出来的，还是 Python 替身跑出来的？**
3. **小步证伪原则（源自 `verify-protocol-route-before-copy` 经验）**：
   - 怀疑某一层能发某条命令时，先写一个 <100 行的最小脚本用 Unicorn 调一次真函数看返回值和内存变化（例如验证 `sendCommand` 的 key 要求、`forceKeyFrame` 的 uuid 放哪层），拿到真实输出再改主程序。
   - 不要为了让模拟器跑起来而不断补几百行假环境——那会把“测试桩适配成让测试通过”变成自欺欺人。
4. **地址指纹反推与防呆**：
   - 不要在公开脚本里假设别人车上 `DiPO.exe` 基址和 BuildID 跟你一样；用代码段特征字匹配/指针反推基址后，先算 FNV 或核对前 3 个指令字（如 `UserInput` 的 `0xE1A0C00D`），匹配不上立即拒绝写内存。
   - `core/` 里的 `into.c` 在写跨进程内存后一定做 `dipo_peek` + `memcmp` 回读（`into.c:145`），写寄存器/函数指针前检查原值是否还在原厂预期集合（`own_copy`/`copy`/`own_session`/`session`）。

---

## 5. 常见逆向误区（本仓库 notes/ 与经验手册的真实教训）

1. **把车机 iAP2 RGI（`mib2q-carplay-rgi`）当画面通道**：iAP2 的导航元数据（转向距离、路名等）是独立结构化消息，跟 CarPlay 仪表视频流 `type=111` 完全不是一回事。iAP2 RGI 里能读到的字段不代表高德把它画进了 111 画面；反过来，111 画面里画了什么车机也改不了，只能让手机端去画。
2. **把苹果地图参数套给高德**：`showsInstruments`、`maps:/car/instrumentcluster/map`、某些 `suggestUI` 相机参数是从苹果地图或特定上游验证中总结的。高德对 `maps:` URL 参数的解释由高德自己的 Controller（如 `CPSInstrumentClusterCardViewController` 与全屏地图场景的 `/map`）决定。我们实测过 `/map` 在高德上巡航不出图、导航退回主界面（VR/V59 实验），因此 WH 回到 `maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no`。
3. **凭“高德地图”水印判断 App 归属**：中国大陆的**苹果地图底图数据由高德提供，左下也带“高德地图”水印**！看到水印就以为跑的是高德 App 是典型误判。必须结合布局特征（高德顶部转向条/路名卡片样式 vs 苹果地图卡片样式）或手机端当前 App 判断。
4. **单指描述符与双指描述符不配套**（`inside.c:144` 注释）：改 `/info` 里 `hidDescriptor` 声明成 119 字节双指屏，但触摸事件的 report 解析器仍是原厂 5 字节单指回调，会导致触摸全废。`describe()` 只在确认当前 session 一致、触摸回调指针是库原厂 `event`（或我们自己的 thunk）时才把回调指针换成 `HOOK_REPORT` 并替换 descriptor（`inside.c:158-160`）。**改 HID 描述符必须同步改 report 解析路径，且描述符与报告字节长度一致（双指 `TWO_BYTES = 12`、原厂单指 `ONE_BYTES = 5`）。**
