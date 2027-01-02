# 架构总览与模块边界

本文面向想读懂、修改或排障这套 CarPlay 核心的开发者。所有描述均以 `main`（群友版 `XL/V90`，核心基线 = 自用版 V89/WV 源码）为准；WH/V75→V89 的核心差异只涉及仪表 111 注入（`initialURL`）、`map.c` 的 safeArea/物理尺寸与播放/暂停键双路径（见 `steering-media-keys.md` 第 6 节），主屏/注入/缩放架构未变。

## 1. 车机上到底有几个进程、代码在哪里跑？

```
┌──────────────────────────── 沃尔沃 IHU (Windows CE, ARMv7 Thumb) ────────────────────────────┐
│                                                                                            │
│  App 进程: VoCaoCarplayWH.exe（我们的 C++ shell.cpp + C 核心 core/*.c 链接成一个程序）         │
│  ├─ Qt 窗口 / QML 启动页（Logo 页、左下地图开关）                                              │
│  ├─ carplay.c / video.c / display.c / pinch.c / touch...                                     │
│  │   ├─ 主屏 CarPlay 流（type=110）解码与上屏（748×856，声明 45fps）                           │
│  │   └─ map.c → map_video.c（H.264 解码）→ display.c（960→640 缩放 + 640×480 上屏到 DIM 图层）│
│  └─ into.c ── ReadProcessMemory / WriteProcessMemory / VirtualAllocEx（跨进程读写，不改磁盘文件）│
│                    │                                                                       │
│                    ▼ 注入代码+数据、劫持 DipoClient 回调指针                                   │
│  车机原厂进程: DiPO.exe（每次重启进程内存即复原，磁盘上的 DiPO.exe 完全没动）                   │
│  └─ DipoClient.dll（Apple/原厂 CarPlay 协议栈，代码段 FNV 校验 SUM_32 = 0xFFAB90C8）          │
│     ├─ server + 0x1C (SERVER_COPY): 回调指针 → ARM thunk → inside_on_info                       │
│     │    （当参数 name 为 vehicleInformation 且栈标记匹配时，在 /info 的 displays 追加仪表屏）  │
│     ├─ server + 0x24 (SERVER_SESSION): 回调指针 → ARM thunk → inside_on_session                 │
│     │    （C 内先调原 made(0x7956C)，再把 session+0x48 的 S_SETUP 指针换成 HOOK_SETUP）         │
│     └─ session + 0x48 (S_SETUP 原值 0x74E2C): 调用时被拦到 inside_on_setup                     │
│              （在原 SETUP 回应 answer 的 streams 里追加 {type:111, port:本机监听端口}，           │
│               随后跳回 0x74E2C 由原函数正常完成回应；iPhone 连该端口时由 inside_reader 收解密）   │
│              └─ inside_reader 线程（在 DiPO.exe 内）：连接新 111 socket，解密 111 帧 → 写 ring  │
│                                      │                                                     │
└──────────────────────────────────────┼─────────────────────────────────────────────────────┘
                                       ▼ App 轮询共享内存 ring（1 MB）
                          App 侧 map.c → map_video.c → display.c → 仪表图层
```

### 关键结论

1. **核心主程序是一个普通 App 进程**，不是后台守护服务；QML 页面与核心 `core/` 链接进同一个可执行文件。
2. **对 `DiPO.exe` 只做内存操作**：`into.c` 通过 `VirtualAllocEx` 在 `DiPO.exe` 进程里申请可执行内存，用 `WriteProcessMemory` 写入 `inside` 结构体（数据段）和 `inside.c` 的机器码（代码段），再 `FlushInstructionCache`，然后改写 `DipoClient.dll` 的 server 对象回调指针和 session 对象偏移指针。
   - 磁盘上的 `DiPO.exe` 与 `DipoClient.dll` **一个字节都不改**。
   - `DiPO.exe` 重启或车机重启后，所有注入随之消失；App 侧 `into_gone()` 重置状态，下次连接再注入。
   - 车机不需要 root 写入固件，App 只需 OpenIHU 运行环境与访问 `DiPO.exe` 的权限。
3. **为什么 111 流要在 `DiPO.exe` 内部收和解密？**
   CarPlay 的视频流是 iPhone 通过 Wi-Fi/TCP socket 发给协议栈声明的本机端口的加密流。原协议栈（`DipoClient.dll`）只知道自己 `/info` 里声明过的屏幕（主屏 type=110）会建立会话、保存流会话的密钥/序号、处理 SETUP 回应。
   如果我们完全在 App 进程里模拟一个假的协议栈去跟 iPhone 谈 111 流，握手、配对、加密密钥派生和会话生命周期都极难对齐（早期 `alt111` 独立路线正是栽在这里，见 `docs/version-history.md`）。
   现在的路线是：**借 `DipoClient.dll` 自己的会话、密钥派生函数（`KEY_NEW`/`KEY_OLD`）、加解密函数（`CHACHA_*`/`AES_*`）和命令通道（`SEND_COMMAND`）**，只把“第 111 号流”的 socket 收包与解密钩子挂进它的回调链里，把解密后的裸 H.264 NALU 用极简格式放进环形缓冲交给 App 侧解码。

## 2. 各源文件分工

| 文件 | 运行进程 | 职责 | 相对上游是否改动（V89 基线） |
|---|---|---|---|
| `core/carplay.c` | App | 顶层状态机、查找 `DiPO.exe` 与 `DipoClient.dll`、校验 `DiPO.exe` BuildID（FNV-1a）、主屏 `displayPanels`/`initialVideoStreams` 尺寸注入、会话建立/结束/重连、`dim_map(rate)` 开关状态 | 是（`places.ui`、45fps、`our_size`） |
| `core/carplay_core.h` / `internal.h` | 共享 | 常量（`MAP_ID`、流类型、状态枚举）、模块接口 | 是 |
| `core/into.c` | App | 校验 `DipoClient.dll` 的 `CODE_32`（58 段代码字累加 FNV-1a = `0xFFAB90C8`）；分配远程内存、搬运 `[inside_begin, inside_end)` 代码与 `inside` 数据、设置 ARM thunk、挂 `server` 两个回调与 `attach()` 恢复钩子 | 是 |
| `core/inside.h` | 两边共享布局 | `struct inside` 内存布局（偏移两端一致：`map.c` 用 `offsetof` 直接 poke `inside` 字段）、`MAP_STREAM = 111`、环形缓冲常量 | 是（V89：`INSIDE_MAGIC=0x50414D41`） |
| `core/inside.c` | **注入后在 `DiPO.exe` 内执行** | 自包含 Thumb C 代码：改 `/info`、钩 session SETUP 回调、拦截 111 SETUP 并开端口监听、接收/解密 111 包写 ring、发 `forceKeyFrame`、`showUI`、`updateViewArea`、`setNightMode` | 是（核心创新所在） |
| `core/map.c` | App | 管理仪表地图开关（`on`）、URL、宽高/safeArea/fps、从 ring 取解密包（区分 `OP_PICTURE` 与 `OP_SETTINGS`）、`carplay_keys()` 保护性关键帧限流、与中控状态联动 | 是（V62 960×720、URL） |
| `core/map_video.c` / `map_decode.c` / `h264/` | App | 用内置的 FFmpeg H.264 精简解码器解码 111 NALU 流为 NV12 帧 | 上游沿用 |
| `core/display.c` / `plane.c` | App | 图层窗口管理、`row_of_960` 把 `960×720` NV12 缩到 `640×480` ARGB（或普通 `640×480` 1:1 路径）、写平面显存 | 是（`top_of=0`、`row_of_960`） |
| `core/pinch.c` | App | 双指捏合/缩放触摸合成（把仪表层上的两指手势转换为发给 iPhone 的触摸报告）；双指同向滑动映射车机返回图标（受 `inside.c` 支持） | 是 |
| `core/video.c` | App | 中控主屏 `110` 视频流接收与解码缓冲 | 是（沿用较早上游分支实现） |
| `app/shell.cpp` | App | 窗口层状态：Logo 点击进全屏、物理 Home 锁存 `homeLeft`、取消重试 `fullTries`、响应 `command(4, fps)` 开关仪表地图；V89 起含 Qt 媒体键 `eventFilter`（只接 Play/Pause） | 群友版 |
| `app/qml/main.qml` | App UI | Logo 呼吸动效、左下地图开关图标、版本号文本、安全区布局与免责声明 | 群友版 |

## 3. 中控主屏 `110` 与仪表 `111` 的关系

- **两路独立的 H.264 视频流**：流类型字段分别是 `110`（主屏）和 `111`（仪表，`MAP_STREAM = 111`）。
- `110` 由 `DipoClient.dll` 原生会话处理，本核心把它的解码帧显示到车机中控屏，尺寸 `748×856`（约 `134×153 mm`），并处理触摸回传、物理 Home、半屏/全屏切换。
- `111` 因为原厂 `/info` 没有声明第二块仪表屏，所以需要 `inside_on_info` 在 `/info` 响应字典的 `displays` 数组里**追加一个 `Instrument Cluster` 字典**（有 `uuid`、`width/height`、`wide/high` 物理毫米、`viewAreas`、`features` 等），让 iPhone 误以为这台车上注册了一块支持 `altScreen` / `viewAreas` 的仪表屏。
- iPhone 随后在原会话里为这块新 `uuid` 发起流的 SETUP 请求。原会话的 `S_SETUP` 回调已被 `inside_on_session` 换成我们的 hook：`inside_on_setup` 在原 SETUP 回应字典的 `streams` 列表里**追加**一项 `{type: 111, port: 我们新监听 socket 的端口}`，然后跳回原 `S_SETUP` 函数（`0x74E2C`）让它照常把回应发给 iPhone（原厂自己的流不受影响）。
- iPhone 按回应去连 `type=111` 对应的那个端口，连到的其实是我们 `inside_reader` 线程打开的 TCP socket。`inside_reader` 在这条 socket 上直接收 iPhone 发来的 111 包并解密，而原厂播放器不处理这条流。
- **切到 CarPlay 其他 App 或退出导航不等于 111 一定停**：有些 App（如高德/苹果地图）在导航退出后会继续发仪表地图（巡航底图或位置图），是否发流、发什么内容由 iPhone 端 App 决定，车机不能凭 `showUI` 凭空生成画面（红绿灯读秒同理，见踩坑文档）。

## 4. `inside.c` 为什么必须“自包含”？

`inside.c` 编译出的机器码会被**整段复制**到 `DiPO.exe` 的远程地址空间执行（`into.c` 把 `[inside_begin, inside_end)` 的字节 memcpy 到 `mine + data`，写到 `DiPO.exe` 的 `at + data`）。

这带来几条铁律（违反任意一条都会导致在 `DiPO.exe` 里跳飞、踩内存、死机重启）：

1. **所有函数必须放在 `.text$in_m` 段**：用 `#define HERE __attribute__((section(".text$in_m"), used))` 修饰 `inside.c` 里的每一个静态/导出函数。链接器按 `.text$in_a`、`$in_m`、`.text$in_z` 字典序排布，`inside_begin()` 在 `$in_a`，`inside_end()` 在 `$in_z`，二者之间的字节正好是全部注入代码（见 `into.c:126-127` 和 `inside.c:53-54`）。**给 `inside.c` 加新函数忘了写 `HERE`，它会被链到 App 的代码段而不在复制区间里，运行即崩溃。**
2. **不能引用任何外部全局变量、外部字符串字面量池或导入函数**：全局变量留在 App 进程里，复制到 `DiPO.exe` 后绝对地址指向 App 的内存（对 `DiPO.exe` 来说未映射或不是那个值）。所以：
   - 所有固定字符串（如 `"Instrument Cluster"`、`"updateViewArea"`、`"nightMode"` 等）都先作为字节数组放在 `struct inside` 的 `char key_xxx[N]` 字段里，由 App 侧 `map.c` 在注入前填好，`inside.c` 用 `p->k_xxx` 访问（相对于 `p` 的偏移不变）。
   - 所有库函数/系统 API 都通过 `LIB(offset)`（即 `p->lib + RVA`）或 `p->does[i]` 间接调用。`p->lib` 是运行时探测出的 `DipoClient.dll` 基址，`p->does[]` 是注入前从 `coredll.dll`/`ws2.dll` 查好填进去的函数地址表（见 `into.c:124` 的 `DOES_NAME`）。
3. **不能用依赖编译器运行时除法库的表达式**：例如 32 位硬件除法指令或 64 位除法如果触发 libgcc/zig 编译器 `__aeabi_uidivmod` 外部调用，链接符号在复制到 `DiPO.exe` 后不存在。因此 `scale_of()` 之类的地方用移位/减法手写缩放换算，并且 `test_a9.py` 专门检查 IHU 3.0 不支持的指令（如某些硬件除法/VFP 指令变体）。对 32 位整数常量除法，编译器通常优化成乘法移位，但**任何改动都要在 ARM 模拟器或反汇编确认没有生成外部 bl 调用**。
4. **栈与对齐**：`HOOK` 裸函数宏（`inside.c:49-51`）在进入 C 函数前保存 `r0-r11, lr`，`mov r4, sp`、`bic r5, r4, #7` 强制 8 字节栈对齐（ARM AAPCS 调用约定要求），返回时恢复。修改 `HOOK` 汇编必须保持 64 位参数按偶数寄存器对齐等规则（`inside.c` 顶部注释专门提到了 `FN(f7, LIB(KEY_NEW))` 需要 `r0, r1, r2, r3` 对齐拆 64 位参数并扩展为 `u32`）。
5. **`INSIDE_MAGIC` 必须随 `inside.h` 布局或 `inside.c` 改变而递增**：`inside.h:5` 注释写明了这一点。WH 使用 `0x50414D3C`（WL 用 `0x50414D40`），**V89 起为 `0x50414D41`**（`sizeof(inside)=2292`，尾部新增 `key_worker_addr/key_worker_thread/key_ui_this/key_qt_seq/key_qt_done/key_fdb_ms/key_qt_last_ms/key_qt_fires/key_qt_dropped`）。App 与 `DiPO.exe` 若混用旧进程内残留代码（未重启 `DiPO.exe` 时升级测试）或结构体布局对不上，靠 magic 和大小校验识别；magic 不匹配时 `into.c` 走替换路径，且保留旧内存不释放（注释：`the iPhone may be using it`），防止 iPhone 正在读旧缓冲区时崩溃。

## 5. 状态与数据流细节

### 5.1 环形缓冲协议（`DiPO.exe` → App）

- `inside` 中的 `ring` 大小 `INSIDE_RING = 1 << 20`（1 MB）。
- `inside_reader` 收到并解密一帧后，向 ring 写入 `{ u32 长度, u32 类型 }`（8 字节头）+ 数据，末尾向上取整到 4 字节对齐；写入后原子/顺序更新 `put`（累计总字节数，单调递增不取模回绕歧义）。
- 类型字段：`OP_PICTURE = 0`（图像数据）或 `OP_SETTINGS = 1`（流的 settings 包）。
- App 侧 `map.c` 的 `ring_read` 按 `start`（本流起始 `put` 值）与 `put` 差值判断是否有新数据、是否溢出覆盖；如果消费不及导致被覆盖，按丢帧处理并在关键帧请求逻辑里补关键帧。
- **ring 里存的是已解密的 H.264 字节流**，不是封装成完整 MP4/TS 的文件；`map.c` 从 NALU/Annex-B 或长度前缀解析 SPS（`h264_sps`）得到真实宽高并驱动解码器。

### 5.2 关键帧请求的严格保护（血泪教训，见 `map.c:99-125`）

早期 Lysview 2.0 直接请求关键帧的方式曾在车上 **965 次**让 iPhone 发回**中控主屏**的关键帧/画面替换，最终导致 CarPlay 会话退出。WH 保留并强化了多层防护：

1. `forceKeyFrame` 字典的 `uuid` 必须放在 **`params` 子字典里**且等于仪表屏 `p->id`；若把 `uuid` 放在顶层 `params` 外或漏写，命令会落到主屏流上。
2. 限流：每 2000 ms（`ASK_EVERY`）最多问 1 次；单次故障最多连续问 `MOST_ASKS = 3` 次；整个会话累计最多 `MOST_ASKS_ALL = 10` 次。
3. 会话/状态门禁：`session != 4`（未连接完成）、刚请求完流、建链后未满 1000 ms、`slow > 1`（中控帧落后）时一律不问。
4. 熔断 `no_asking = 1`（一旦置位，本次连接内永久停止主动要关键帧）：
   - 请求关键帧后，**中控 CarPlay 画面结束**（`asks && ended`）；
   - 请求关键帧后约 1.5–2s 内收到图像且 `carplay_keys()`（中控帧计数标识）发生变化（说明 iPhone 发来了中控画面顶替仪表画面）。
5. 一旦收到有效关键帧（`i.starts` 有效、`need_key` 要求的 IDR 位满足）立即清零 `asks/wants_key` 等计数恢复。

## 6. 与上游 main 的关系和刻意保留的差异

`main`（V89）核心并不是从 GitHub 最新 `nis057489/Sensus-CarPlay-Core` main 简单改几行得来的，而是从**较早的上游分叉**一路迭代（UQ/V32 → V40 → V62 → WH/V75 → V89/WV）到当前基线。相对当前上游 main：

- 去掉了 `08B3C81F` BuildID 和 `display30.c` 的部分新重构（IHU 3.0 部分表仍保留但 `CODE_30.map=0`，不代表支持 IHU 3.0 仪表地图）。
- 主屏 fps 声明为 **45** 而非上游 main 的 **60**（与 30fps 仪表地图并发实测稳定）。
- `into.c` 的注入轮询与日志输出比上游 main 多一些，所以 `tests/test_speed.py`（测主屏路径）会高于上游 main 的 `speed.json` 基线——详见 [testing-and-verification.md](testing-and-verification.md)。
- **原则**：实车已跑通的机制优先于上游“更新但未经这台车实车验证”的机制。要把上游 main 的新改动合入，必须先逐文件 diff、确认框架兼容并经过实车测试，绝不盲合。
