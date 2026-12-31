# 方向盘播放/暂停键：所有尝试、U10 源码全链路与失败根因复盘

> 这是本项目**最曲折、也最容易“抄一半反而改坏”**的一条线。本文把每条路线抄了哪一层、漏了哪一层、离线结果和实车结果全部摊开写清楚。
>
> **先给结论：**
> - 当前开源稳定主线 **`main`（`WH/V75`）** 没有方向盘按键拦截钩子，保留了 DiPO 原生按键路径。实车表现是：**播放/暂停时好时坏、偶发短按无反应、长按有时能触发**；除这一点外，仪表高德导航、缩放、原生黑转向卡、物理 Home 逻辑用户均已实车确认满意。
> - **本文不推荐把未经装车验证的 WL/V79 实验直接刷上车当稳定版用。** 如果你想要最稳的体验，请先按 `main`（WH/V75）跑通核心链路；方向盘按键的彻底修复至今**没有一条在实车上完全验证通过的“复制即用”方案**。

---

## 1. 两个完全不同的协议栈：为什么“隔壁能跑”不等于“搬过来就能跑”

必须先把两条完全不同的实现路线分开：

| 对比项 | 群友 `U10`（klusekP 系） | 本项目 `WH/V75`（`nis057489` 系 + DiPO） |
|---|---|---|
| CarPlay 协议握手谁做 | **自己的进程**完整实现 CarPlay 协议栈（`session.h` 里的 `info()`、`SETUP`、Events socket、CSeq 全部自己维护） | **车机原厂 DiPO.exe** 做协议栈；App 通过 `DipoClient.dll` 的 API 与 DiPO 交互 |
| 按键从哪来 | **Qt 窗口 `eventFilter`** 接收系统送来的 Qt `KeyPress=6` / `KeyRelease=7` 媒体键事件 | DiPO 内部 C 函数 `UserInput`（VA `0x37828`）收到 `button_id == 2` 等按键回调 |
| 按键发给谁 | 直接往**自己维护的 Events socket** 发 RTSP `POST /command`，body 为 plist `{type:"hidSendReport", uuid:"2a2a2a2c", hidReport:<bytes>}` | 可以走 DiPO 的 `SEND_COMMAND` / `dipo_send_hid_report` / `dipo_notify_ui_button_state` 等导出函数，但这些函数内部有自己的字典组装、队列和会话状态机 |
| Media HID 设备谁声明 | **自己的 `/info` 响应**里显式向 iPhone 声明 `hidDevices` 包含 `"Media"`（uuid `2a2a2a2c`，`displayUUID = MainId`），并附上自定义 40 字节描述符 | 车机 DiPO 声明的默认 `hidDevices`（原生 71 字节 touch/consumer 描述符），自定义描述符能否被 DiPO 接纳取决于 DiPO 内部逻辑 |

**核心教训：**
U10 的播放/暂停稳定，不是因为“它发了一个神奇的 `03` 字节”这一个点，而是 **“自己的 `/info` 注册自定义 HID 设备 + 自己的描述符定义了报告值的含义 + 自己的 socket/CSeq 发出标准 RTSP 命令 + Qt 层干净收事件”** 这一整条闭环在跑。
如果把 `03` 单独剪出来塞进 **DiPO 的**命令通道，就脱离了它的描述符和会话通道——这就是用户批评的“**让你抄别人的方案，你还不抄全**”。

---

## 2. U10 源码级完整链路（所有数字均已回读源码核实）

本地只读核对源目录来自群友版 U10 解包：`src/SensusCarPlay-XC60-Wired/src/`。
上游仓库与修订号（据 U10 `NOTICE.txt` 第 16、18 行与 `Source:` 行）：
- 仓库：`https://github.com/klusekP/SensusCarPlay-Source`
- 上游对应来源：`SensusCarPlay` revision `70811b88446d7ed65db4dbc65628452bda167ca4`（Qt 媒体键部分上游注明致敬 `aaayd` 的 `SensusAndroidAutoPlus`）
- 许可证：**GPL-3.0-or-later**（与 `main` 的 GPLv2 有冲突，因此 `main` **不复制粘贴 U10 源码文件**，本文只解释协议事实、参数与机制并附上游链接；详见 [upstreams-and-licenses.md](upstreams-and-licenses.md)）

### 2.1 `/info` 里先向 iPhone 声明 Media HID 设备（前提！）

在 `session.h`：

- `MainId = "4d6f1f5e-5a0c-4c57-9d5b-0c1b7e2a0001"`，`MapId = "4d6f1f5e-5a0c-4c57-9d5b-0c1b7e2a0002"`（第 55 行）；
- `TouchHidId = "2a2a2a2a"`，`MediaHidId = "2a2a2a2c"`（第 56 行）；
- `device()`（第 363-367 行）为每个 HID 设备写入字典：
  - `hidProductID = 1`、`hidVendorID = 2`、`hidCountryCode = 0`
  - `uuid = id`（例如 `"2a2a2a2c"`）
  - `name = "Media"`（或 `"Touchscreen"`）
  - `displayUUID = MainId`（**注意：用的是主屏 `MainId`，不是随便一个 hidDevices[0] 的 UUID**）
  - `hidDescriptor = <40 字节数据>`
- `info()` 第 427-428 行：`hidDevices` 数组里**明确 append 了两个 device**（Touchscreen 和 Media），放在返回给 iPhone 的 `/info` 里。

**如果不把 `Media` 设备和它的描述符写进 `/info` 的 `hidDevices`，iPhone 根本不知道有一个叫 `2a2a2a2c` 的媒体 HID 设备存在。** 在 DiPO 架构里，`/info` 是 DiPO 自己组包发出去的，App 层事后往里塞 UUID 远不如 U10 自己掌控 `/info` 直接。

### 2.2 40 字节 HID 描述符：为什么 Play/Pause 的值是 `03` 而不是 `02`？

`session.h:361-362` 的 `Media[]`（共 **40 字节**，已核对数组元素个数与字节）：

```text
05 0c   Usage Page (Consumer)
09 01   Usage (Consumer Control)
a1 01   Collection (Application)
15 00   Logical Minimum (0)
25 06   Logical Maximum (6)        ← 取值范围 0..6，共 7 个选择值
05 0c   Usage Page (Consumer)
0a 00 00  Usage (0x000 未分配)     ← 数组下标 0（同时也是松手后的 0 字节）
0a b0 00  Usage (0x0B0 Play)       ← 下标 1
0a b1 00  Usage (0x0B1 Pause)      ← 下标 2
0a cd 00  Usage (0x0CD Play/Pause) ← 下标 3  ★ 就是报告值 3
0a b5 00  Usage (0x0B5 Next)       ← 下标 4
0a b6 00  Usage (0x0B6 Previous)   ← 下标 5
0a 9e 02  Usage (0x29E ...)        ← 下标 6
02 75 08  Report Size (8)
95 01     Report Count (1)
81 00     Input
c0        End Collection
```

配合 `media_keys.h:5` 的枚举：

```cpp
enum : unsigned { PlayPause=3, Next=4, Previous=5 };
```

看明白了吗？
- `PlayPause=3` 不仅是内部逻辑命令号，它**故意就等于自定义 `Media[]` 描述符 usage 数组里 `0xCD` 所在的序号 `3`**（`Next=4` 也恰好是 `0x0B5` 的序号 `4`，`Previous=5` 恰好是 `0x0B6` 的序号 `5`——三个枚举值互相印证了“报告字节 = usage 数组序号”这一事实）。
- **而原生车机 `button_id == 2` 的媒体键报告是 `02`**（对应原生 71 字节描述符里的 selector 序号 2）。
- 所以用户之前追问“**03 是不是就是我的 02**”的准确答案是：
  - 在**各自不同的 HID 描述符**下，`03`（U10 自建描述符里指代 `0xCD` Play/Pause）与 `02`（原生描述符里指代 Play/Pause）**指向同一个物理动作 Play/Pause**；
  - 但**报告字节绝不能脱离描述符混用**——如果把 `03` 发给只认识原生描述符（期望 `02`）的设备，`03` 在原生描述符里对应的是别的键或无效值，按不动是必然结果！

### 2.3 U10 怎么收事件、去抖、发报告（按文件行号）

1. **Qt 窗口事件过滤（`main.cpp:160-173`）**：
   - 只处理 `type == 6 (KeyPress)` 或 `type == 7 (KeyRelease)`；
   - `media_keys::command(qtKey)`（`media_keys.h:7-17`）把 Qt 键码 `0x01000080`（MediaPlay）、`0x01000085`（MediaPause）、`0x01000086`（MediaTogglePlayPause）统一映射成 `PlayPause = 3`；`0x01000083` → Next(4)；`0x01000082` → Previous(5)；其它返回 `0` 放行。
   - 会话存活门禁：`live = shared::area && shown && running==1 && seen.now && seen.events && seen.ownership==1 && !stopping && !locked`。不满足 `live` 直接 `return false` 交回系统默认处理，绝不吞键。
   - 调 `mediaPresses.accept(key, type==KeyPress, qtMedia.repeat(event))`，返回真才 `shared::press(key)` 并 `return true`（拦截掉 Qt 默认媒体键转发，避免发两次）。
2. **去抖 / 只收到松手事件（`media_keys.h:19-31`）**：
   ```cpp
   bool accept(unsigned button, bool down, bool repeat) {
       if (repeat) return false;                       // 长按自动重复：只认第一次按下
       const unsigned mask = 1u << button;
       const bool wasHeld = held & mask;
       if (down) held |= mask; else held &= ~mask;
       return !wasHeld;                                // ★ 只要之前没按着就放行一次脉冲
   }
   ```
   - 注释原文：`// Sensus sometimes delivers only the release.`（**Sensus 有时只送来 release 事件**）。
   - 这一条非常关键：**U10 作者亲口在注释里指出了 Sensus 丢 `down` 事件的真实现象**——这也是解释我们原生 `WH/V75` “短按失灵、长按有时灵、偶尔只收到松开”现象的最强线索（见第 3 节）。
   - 每次新会话（`main.cpp:271`）会重置 `mediaPresses = {}`。
3. **写入进程内环形队列（`shared.h:123-127`）**：
   - Qt 线程只调 `shared::press(button)`，把 `button` 写入 `area->key[n % 8]` 并递增计数 `area->keys`（容量 8 槽环形队列），**不在 Qt GUI 线程直接做网络发送**（避免阻塞 UI 或跨线程乱序）。
4. **Session 线程消费并发送成对 down/up（`session.h:636-644`）**：
   ```cpp
   const u8 key = (u8)shared::readSetting(shared::area->key[events.keysRead++ % 8]);
   const u8 released = 0;
   const bool down = hid(MediaHidId, &key, 1);       // 发 [0x03]  (down)
   const bool up   = hid(MediaHidId, &released, 1);  // 紧接着发 [0x00] (up)
   ```
   - **注意 U10 不需要复杂的“按下保活 N 毫秒再松”状态机**：因为它是显式发完整的 `(key, 0)` 一次脉冲给 iPhone（`buttons()` 循环里就是连发 `[3]` 再 `[0]`；其他 WL 实验里加的 5ms `Sleep` 是 WL 自己加的参数，不是 U10 `buttons()` 原样）。
5. **底层网络发送（`session.h:618-629` `hid()`）**：
   - 检查 `events.line != None`；
   - 组 plist 字典：`type="hidSendReport"`, `uuid="2a2a2a2c"`, `hidReport=<bytes>`；
   - 手工拼 RTSP 头：
     ```
     POST /command RTSP/1.0\r\n
     Content-Type: <ListType>\r\n
     Content-Length: <n>\r\n
     CSeq: <++events.cseq>\r\n
     \r\n
     ```
   - 直接 `send(events.line, ...)` 写到 **U10 自己的 session Events socket**，随后 `pushEvent` 通知接收循环把应答算进已处理队列，避免 CSeq 回复匹配错乱。

**总结 U10 闭环的 5 个必备零件，缺一不可：**
① 自定义 `/info` 的 `hidDevices` 含 `2a2a2a2c` 和 40B 描述符；② 描述符序号 `3` = Play/Pause；③ Qt 层 `Presses` 处理 repeat 与 release-only；④ 8 槽队列解耦 GUI 与网络线程；⑤ 在**自己的** Events socket 上按递增 CSeq 发 RTSP `POST /command`，payload 成对 `[3]` + `[0]`。

---

## 3. `main`（WH/V75）原生路径为什么间歇失灵？——已证事实 vs 假设

### 已证实的事实（代码与实车观察一致）

1. `WH/V75` 核心 C 代码里**没有任何 `UserInput` hook**：方向盘按键完全走原厂 DiPO 原生处理。其中本机 DiPO 的 `UserInput` 函数 VA 是 `0x37828`（函数头 3 个 32 位字为 `0xE1A0C00D, 0xE92D0003, 0xE92D5010`，ARM 指令编码，属于 ARM 态代码）。
2. 实车现象（用户 2026-12-31 原话归纳）：
   - 短按经常没反应，长按一下有时能暂停/播放；
   - 有时怀疑高德语音播报（TTS 混音焦点变化）时按不动，但**用户随后自己排除了强相关性**：“我不知道跟高德说话有没有关系，但是一会有用，一会失灵”；
   - 停用拦截钩子的 `WH/V75` 依然会出现“用着用着方向盘按键又不能暂停播放歌曲了，没反应”。

### 有源码佐证的机制推断（尚未用实车总线抓取最终定案，故标为假设而非已证定理）

- **推断 A：Sensus/DiPO 原生链路会漏发或合并短按的 down 事件（证据等级：高，有 U10 注释交叉印证）。**
  U10 `media_keys.h:28` 明确注释 `Sensus sometimes delivers only the release`。
  如果原生 DiPO 在收到 down 时把它存进内部“按键按下状态”，但正忙于音频焦点/TTS 混音或 UI 窗口状态切换而延迟/丢弃了 down 通知，那么：
  - **短按**（按下几毫秒到一百多毫秒即松开）：只被下游看到 release（或 down+up 被合并吞掉）→ **短按没反应**；
  - **长按**：down 状态维持时间长，跨过了内部状态机/焦点切换窗口被处理 → **长按有效**；
  - **间歇性**：取决于按下瞬间车机 UI 焦点、TTS 音频会话或 DiPO 输入队列繁忙程度 → **时好时坏**。
- **推断 B：原厂 DiPO 的 iAP2/HID 转发受音频焦点切换（TTS ducking）影响。**
  高德播报时 iPhone 切换音频会话类别（ducking），若 DiPO 把媒体控制与当前活动 player 路由绑定，可能短暂发到错误的会话。但因用户实测非播报时也会间歇失灵，推断 A 的普适性更强，B 只是叠加因素之一。

> 因为 `WH/V75` 按用户要求“不写导出运行日志”，所以实车上没有直接抓到 `UserInput` 入参时间戳序列——**这点如实承认**，不把推断 A 写成 100% 实车抓包定论。

---

## 4. 我们为修按键做过的 5 个后续实验版本与真实结局

按用户要求“只改按钮，其他原封不动”做过的尝试（均基于 WH/V75 分支演进，视觉与 Home 未动）：

| 版本 | 做了什么（只动按键相关代码） | 离线验证 | 实车结果 | 处置结论 |
|---|---|---|---|---|
| **WH/V75** | 无 hook，保留 DiPO 原生按键路径（**当前开源 `main` 基线**） | VBF 解包逐字节通过 | **除播放/暂停间歇失灵外，其它全部完美** | 作为开源稳定基线 |
| **WI/V76** | 内联 hook `UserInput`（VA `0x37828`）+ 仿 U10 `Presses` 去抖，调 DiPO `dipo_notify_ui_button_state`（RVA `0x72F44`），发 UI button `4` 的 `1/0` 状态（对应报告语义 `02`/`00`） | Unicorn 仿真与编译通过 | 实车**依然间歇失灵** | **废弃**。只加了去抖，没换掉底层发送通道，DiPO 原生通知仍丢事件 |
| **WJ/V77** | 在 WI 基础上增加“新会话建立时清零 `key_held` 卡死状态位” | 编译/静态检查通过 | 实车**依然间歇失灵** | **废弃**。证明根因不是“跨会话残留 `held=1` 把下一次按下误判为 repeat 吃掉” |
| **WK/V78** | 绕过按钮状态通知，遍历 DiPO 客户端 HID 列表（`client + 0x54`）找名为 `"Virtual Consumer Buttons"`（字符串 RVA `0x9F4CC`）的设备，调 `dipo_send_hid_report`（RVA `0x73D68`）发原生报告 `02`/`00` | 编译通过 | 实车**完全按不动（0% 响应）** | **废弃**。证明往该 HID 发送接口发 `02`/`00` 没有被 iPhone 接受（可能设备句柄不对、描述符不匹配或调用上下文错误） |
| **WL/V79** | 试图把 U10 方案移植到 DiPO：① hook `UserInput` 只截 `button_id==2`；② 声明/附加 U10 40B Media 描述符；③ 8 槽队列 + 消费者线程；④ 用 DiPO `SEND_COMMAND`（RVA `0xE470`）发 `type="hidSendReport", uuid="2a2a2a2c", hidReport=[03]→[00]`（中间 `Sleep(5)`） | 编译与离线打包通过；**未做完全机机器码 Unicorn 端到端协议回归** | **`real_car_verified = false`（未装车实测）** | **仅作历史实验存档，不放进 `main`，不作稳定 Release** |

### WL/V79 为什么即便代码编译通过，也不能称为“已抄全 U10”？

源码层面逐项对照 U10 闭环，WL/V79 仍有 **3 个根本性的架构断层**：

1. **Events socket 和 CSeq 的主人不是 App 而是 DiPO。**
   U10 直接在自己维护的 TCP socket 上发裸 `POST /command RTSP/1.0`，自己递增 `events.cseq`，iPhone 的回复直接回到这个 socket，U10 自己解析。
   WL 用 DiPO 的 `SEND_COMMAND`（`0xE470`）——这个内部接口本来是 DiPO 用来发 **UI 命令**（如 `showUI`、`updateViewArea`、`requestUI`）的。`hidSendReport` 是否被 `SEND_COMMAND` 原样透传为 `/command` 而不是被当成普通 `command` 字段或丢弃？没有 DiPO 二进制反汇编逐行证明，属于**未验证假设**。
2. **`displayUUID` 与 `/info` 注册断层。**
   U10 的 `/info` 明确写了 `device(..., MediaHidId, "Media", Media, 40)`，且 `displayUUID = MainId`。
   WL 挂载的 `displayUUID` 取自原生 `hidDevices[0]` 的 `displayUUID`（触摸屏所在 UUID 列表），而自定义的 `"2a2a2a2c"` 是否**在 DiPO 发给 iPhone 的 `/info` `hidDevices` 里被真正追加**、iPhone 是否认它属于该屏幕，没有握手期 `/info` 抓包证据。
   **如果 `/info` 里根本没有 `2a2a2a2c` 这台 Media HID 设备，iPhone 收到 `uuid="2a2a2a2c"` 的报告按 CarPlay 规范就是直接丢弃——这与 WK/V78 “发出去完全没反应”的现象高度吻合。**
3. **报告字节与原生描述符不匹配风险。**
   如果实际发到了 iPhone 认的“原生描述符设备”上，原生期望 `02`，发 `03` 就不会触发 Play/Pause；只有在 iPhone 确实绑定了 U10 40B `Media[]` 描述符的 UUID 上，`03` 才是 Play/Pause。

### 为什么开源仓库 `main` 不直接塞 U10 的 `media_keys.h` / `session.h` 源码？

除了架构不兼容（U10 是 Qt 事件 + 自建 session socket，我们跑在 DiPO 上），还有**硬许可证冲突**：
- U10 代码许可证为 **GPL-3.0-or-later**（见 U10 `LICENSE` 与 `NOTICE.txt`）；
- `main` 核心来自 `nis057489/Sensus-CarPlay-Core` 等，许可证为 **GPLv2-only / GPLv2**（部分代码上游明确 GPL-2.0）。
- GPLv2（尤其 “version 2 only” 条款部分）与 GPLv3 混编在同一个二进制分发中不满足双向兼容。因此 `main` **只讲清原理、参数和机制，并在 `archive/versions` 历史分支保留我们自己的实验快照（自写代码）供研究，不搬运 U10 源文件**。

---

## 5. 如果后来者想继续修这条线：推荐的“最小风险”验证路径（不要像历史那样乱试）

1. **先证伪 `/info` 假设（不用开车，成本最低）**：用 Windows 开发机旁路抓包（或车机内部本机环回抓包/内存读取）看 DiPO 发出的 `/info` `hidDevices` 列表里到底有没有 `2a2a2a2c`。如果没有，任何发往 `2a2a2a2c` 的 HID 报告都是无用功。
2. **核对 `SEND_COMMAND`（`0xE470`）与 `dipo_send_hid_report`（`0x73D68`）的真实反汇编**：确认它们内部怎么组包、往哪个 socket 写、如何处理 CSeq，别再把 DiPO 内部字典函数名猜成 RTSP 透传器。
3. **处理 release-only 事件的源头修复思路**：若证实 DiPO 只是丢 `down`（U10 注释指出的 Sensus 现象），则最小干预应当是在 **DiPO `UserInput` 入队前/回调处把只有 release 的孤立事件合成一个完整短脉冲**，走**已经实车证明能通的**原生 `02` 通道补发，而不是另起炉灶换 HID UUID 或换字节 `03`。注意：**这是给后续开发者的思路假设，尚未实车验证，绝不能写进代码就说“已修复”。**
4. **红线**：
   - 绝对不动 `app/shell.cpp` 的 `homeLeft`/`fullTries` 物理 Home 锁存逻辑；
   - 绝对不动 `map.c`/`display.c` 已实车验证的 960×720 V62 缩放、safeArea 和原生黑卡位置参数；
   - 每个候选包必须改新的两位字母后缀，避免车上跳过安装；
   - 未实车连续验证至少 **50 次短按（混合播放中/暂停中/高德 TTS 播报中/倒车退出后/半屏切回全屏后）无一次失灵**之前，文档和提交说明里只能写 `real_car_verified=false`。
