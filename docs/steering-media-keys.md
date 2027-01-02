# 方向盘播放/暂停键：所有尝试、U10 源码全链路与失败根因复盘

> 这是本项目**最曲折、也最容易“抄一半反而改坏”**的一条线。本文把每条路线抄了哪一层、漏了哪一层、离线结果和实车结果全部摊开写清楚。
>
> **先给结论（2027-01-02 更新，`main` 已升级为 V89）：**
> - 开源主线 **`main` 当前 = 自用版 `V89`（`WV/V89`）核心 + 群友 App（默认打包 `XL/V90`）**。上一版群友 Release `v1.0.4-WH-V75-group` 没有方向盘按键拦截钩子；V89 起采用**双路径方案**（第 6 节）：FDB 原生通道（`0x37828`）**100% 透传原厂**，App 窗口 Qt `eventFilter` 只接 Play/Pause 媒体键 → DiPO 进程内常驻 worker 线程用原生 `dipo_notify_ui_button_state` 发 `button=4` 的 40ms 间隔成对按下/松开，带 300ms/120ms 去重与会话门禁。
> - 验证状态如实标注：V89 通过 **25 项离线机器码 / Unicorn 闭环 / VBF 校验**（`verify_wv.log`），**`real_car_verified=false`（待实车长时 soak）**；群友包 `XL/V90` 与 V89 核心逐文件同哈希，离线校验全部通过。仓库不把该修复写成“实车验收通过”。
> - **不要照搬未经装车验证的 `WL/V79` 或更早失败实验（WI–WK、WO 的 UI_FUNCDB 单槽注入）。** 了解它们为什么失败有助于避免重走弯路。

---

## 1. 两个完全不同的协议栈：为什么“隔壁能跑”不等于“搬过来就能跑”

必须先把两条完全不同的实现路线分开：

| 对比项 | 群友 `U10`（klusekP 系） | 本项目 `WH/V75`（`nis057489` 系 + DiPO；V89 沿用同一 DiPO 架构） |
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

## 4. 第一轮实验版本（WI/V76 → WL/V79）与真实结局

按用户要求“只改按钮，其他原封不动”做过的尝试（均基于 WH/V75 分支演进，视觉与 Home 未动；都只在 `archive/versions` 归档，不进 `main`）：

| 版本 | 做了什么（只动按键相关代码） | 离线验证 | 实车结果 | 处置结论 |
|---|---|---|---|---|
| **WH/V75** | 无 hook，保留 DiPO 原生按键路径（**上一代开源基线 `v1.0.4-WH-V75-group`**） | VBF 解包逐字节通过 | **除播放/暂停间歇失灵外，其它全部完美** | 已被 `XL/V90`（V89 核心）取代，Release 保留作回滚对照 |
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

## 5. 第一轮留下的“最小风险”验证建议（历史记录，其中第 3 条在第二轮被验证）

1. **先证伪 `/info` 假设（不用开车，成本最低）**：用 Windows 开发机旁路抓包（或车机内部本机环回抓包/内存读取）看 DiPO 发出的 `/info` `hidDevices` 列表里到底有没有 `2a2a2a2c`。如果没有，任何发往 `2a2a2a2c` 的 HID 报告都是无用功。
2. **核对 `SEND_COMMAND`（`0xE470`）与 `dipo_send_hid_report`（`0x73D68`）的真实反汇编**：确认它们内部怎么组包、往哪个 socket 写、如何处理 CSeq，别再把 DiPO 内部字典函数名猜成 RTSP 透传器。
3. **处理 release-only 事件的源头修复思路**：若证实 DiPO 只是丢 `down`（U10 注释指出的 Sensus 现象），最小干预应是走**已经实车证明能通的原生通道**补发，而不是另起炉灶换 HID UUID 或换字节 `03`。→ 第二轮 WS/V86–WV/V89 最终选的是：**FDB 通道原样透传，Qt 媒体键事件（Sensus 交声音给 App 后确实会送给 Qt 窗口）由 DiPO 内 worker 调原生 `dipo_notify_ui_button_state(client,4,1/0)` 成对补发**，见第 6 节。
4. **红线**：
   - 绝对不动 `app/shell.cpp` 的 `homeLeft`/`fullTries` 物理 Home 锁存逻辑；
   - 绝对不动 `map.c`/`display.c` 已实车验证的 960×720 V62 缩放、safeArea 和原生黑卡位置参数；
   - 每个候选包必须改新的两位字母后缀，避免车上跳过安装；
   - 未实车连续验证至少 **50 次短按（混合播放中/暂停中/高德 TTS 播报中/倒车退出后/半屏切回全屏后）无一次失灵**之前，文档和提交说明里只能写 `real_car_verified=false`。

---

## 6. 最终方案：WV/V89 双路径（当前 `main` 实现）

> 实现在 `core/inside.c`、`core/inside.h`、`core/into.c`、`app/shell.cpp`。V89 的核心机器码与群友包 `XL/V90` 逐字节一致（见本节末的验证清单）。

### 6.1 为什么要两条路

Sensus 把方向盘 Play/Pause 送往两个地方，取决于当时的声音归属与路由：

1. **FDB（DIPC → DiPO `UserInput::notifyKeyEvent`，VA `0x37828`）**：原厂 DiPO 自己处理并转发给 iPhone。WH/V75 的问题就出在这里的“丢 down / 只来 release / 短按没反应”。
2. **Qt 窗口媒体键**：当 HMI 把声音交给我们的 App 窗口后，Sensus（`qwindows.dll` `QVICIFUserInterfaceEventCallback` → `ViewShell::eventFilter`）会把 Play/Pause 作为 Qt 键 `0x01000080`（MediaPlay）/ `0x01000085`（MediaPause）/ `0x01000086`（MediaTogglePlayPause）发给我们的窗口。U10 用自己的 `/info` + 自定义 Media HID 处理的就是这一类；而本机 DiPO 的 `DipoClient.dll` 上仪表用例 `D0` 已确认原生 Media HID 描述符 `LogicalMin=1 Max=4`（index 2 = `0xCD` Play/Pause），因此 DiPO 的 `button=4` 状态通知就是原厂“Play/Pause”。

两条路都可能来键：只补 FDB 会漏掉 Qt 路，只拦 Qt 会漏掉 FDB 路（WS/V86 已暴露：路由切到收音机时按键由 DIPC 直接交 DiPO，不到 Qt）。所以 V89 让 **FDB 原样透传原厂**，**只把 Qt 路用原生 button 4 补发**，并做跨路径去重。

### 6.2 各部件职责与关键常量

| 部件 | 位置 | 行为 |
|---|---|---|
| FDB 观察钩子 | `into.c`（`KEY_UI_AT 0x37828`，WT 起的 `HOOK` 保留）+ `inside.c: inside_on_key` | 对**所有** FDB 按键 100% 返回原厂 `key_orig`（T7：type 0/1/2/5/99、press 0/1/2/3、NULL 事件，0 吞键、0 次发送）；只在 `type==2 (Play/Pause)` 且 `press==0` 时记录 `key_fdb_ms` 时间戳供去重，并顺带缓存 `key_ui_this`（`UserInput*`，当 `MEM(0xD03AC)` 为空时兜底） |
| Qt `eventFilter` | `app/shell.cpp: ViewShell::eventFilter`（`shell_start` 里 `installEventFilter`） | 只处理 `QEvent::KeyPress(6)` / `KeyRelease(7)` 且键码 ∈ `{0x01000080, 0x01000085, 0x01000086}`；`isAutoRepeat()` 时直接 `return true`（0 次 tap）；`KeyPress` → 置 `mediaPressed=1` 并 `carplay_pp_tap()`；`KeyRelease` → 仅当 `mediaPressed != 1`（孤立 release，Sensus 只送松开）才 `carplay_pp_tap()`，然后清零。其余按键与非按键事件一律 `return false` 原样放行（Next/Prev/Home/字母键 T10：0 误发） |
| 非阻塞邮箱 | `core/into.c: carplay_pp_tap()` + `inside.h` | App 只做 4 字节 `dipo_peek`/`dipo_poke` 把 DiPO 内存中的 `key_qt_seq` 加 1（`AT(key_qt_seq)`），**不跨进程阻塞、不在 GUI 线程做发送**；`inside.h` 里 `key_qt_seq` 偏移 2268，`INSIDE_MAGIC = 0x50414D41`，`sizeof(inside)=2292` |
| DiPO 常驻 worker | `inside.c: inside_key_worker`（`ensure_key_worker` 在 `inside_on_info` 与 `inside_on_key` 中按需 `CreateThread(0, 16384, ...)`，Thread 句柄记 `key_worker_thread`） | 每 5ms 轮询 `key_qt_seq`（`DO_SLEEP` = `Sleep`），与 111 地图流生命周期无关；发现变化后先 `key_qt_done = req`，再调 `send_qt_play_pause(p)` |
| 原生成对发送 | `inside.c: send_qt_play_pause` / `key_send_once` / `key_can_send` | 取 `client = MEM(MEM(0xD03AC)+4)`（`UserInput+4`，DiPO 原生 `0x379c8..0x379d0` 同款取值）；门禁 `client && MEM(client+0x68)==2 && MEM(client+4) && MEM(client+0x34)` 不满足则丢弃计数 `key_qt_dropped++`；去重：`now - key_fdb_ms < 300` 丢弃（同一次按压已走 FDB）；`now - key_qt_last_ms < 120` 丢弃（连按防抖）；随后 `dipo_notify_ui_button_state`（RVA `0x72F44`）发 `(client, 4, 1)`，`Sleep(40)`，发 `(client, 4, 0)`；发送失败重试：down 5 次 / up 20 次，每次间隔 10ms；任一步失败记 `key_last_ret=0xEE` 并 `key_qt_dropped++` |
| 计数器 | `inside.h`：`key_seen/key_fires/key_passed/key_last_ret/key_dropped`（WU 遗留）与 `key_qt_seq/key_qt_done/key_fdb_ms/key_qt_last_ms/key_qt_fires/key_qt_dropped`（WV） | 只在 DiPO 内存，不写磁盘、不导出 |

**为什么是“成对 down/up 间隔 40ms”而不是跟随真实按下时长**：Qt 路线来自 App 窗口的 `KeyPress/KeyRelease`，Sensus 在按键路由到 App 时可能只送 release 或把 down/up 合并；`dipo_notify_ui_button_state` 在 DiPO 里又是异步入队的（`0x72F44` 入队后立即返回），所以由 worker 串行地 `Sleep(40)` 保证 iPhone 收到干净的 `(4,1) → 40ms → (4,0)` 一次切换，不依赖真实手指时长。

### 6.3 生命周期

- worker 在 `/info` 处理（`inside_on_info` → `ensure_key_worker`）就已建立，因此**不依赖 111 仪表流是否已开始**；`inside_key_worker` 只等 `key_qt_seq` 变化，空闲时 5ms 一次 `Sleep`，CPU 占用可忽略。
- `key_qt_seq` 是单调递增计数器，不需要清零；worker 初始 `seen = key_qt_seq`，迟到的旧请求不会重复发。
- 相比 WT/V87：没有 600ms Tap 窗口、没有 `key_held` 状态机、不吞任何 FDB 按键（WU 遗留的 `key_held` 字段仅定义，不再参与 V89 逻辑）。

### 6.4 离线验证清单（`verify_wv.log`，25 项全过）

| 编号 | 验证内容 | 结果 |
|---|---|---|
| R1–R2 | `inside.o` `.text$in_m` 自包含（所有重定位为段内 Thumb BL）；`INSIDE_MAGIC=0x50414D41` 与 `inside` 偏移由真实工具链探针确认 | PASS |
| C1–C5 | `shell_start` 调用 `QObject::installEventFilter` thunk；`ViewShell` vtable 恰有一处 `eventFilter` 且槽位符合 Qt5 布局（slot4=QObject::event、slot5=ours、slot6=timerEvent）；`into.o` 对外部 `inside_key_worker` 有重定位（`key_worker_addr` 取自真实 worker 入口） | PASS |
| D0 | 实车 `DipoClient.dll` Media HID 描述符 `LogicalMin=1 Max=4`（index 2 = `0xCD` Play/Pause），证明 `button=4` 语义 | PASS |
| T1 | Qt 邮箱 `9→10` → worker 恰发一对原生 `button=4`（state 1 然后 state 0），间隔**精确 40ms** | PASS |
| T2 | 启动后模拟 5 小时+ 内 **300 次 Qt 按压**：每次都是干净的 `(1) → 40ms → (0)`，无衰减/无卡滞 | PASS |
| T3 | FDB 按下 100ms 后又来 Qt tap → 作为重复丢弃（0 次发往 iPhone） | PASS |
| T4 | FDB 按下 350ms 后的 Qt tap → 正常发送（真实的下一次按压永不被吞） | PASS |
| T5 | DipoClient 会话门禁不满足（`!= RUNS`）时干净丢弃不崩溃，门禁恢复后下一次按压正常 | PASS |
| T6 | down 入队瞬时失败（先返 5 后返 0）→ 10ms 后重试成功并发出 40ms 间隔的一对 | PASS |
| T7 | FDB `0x37828` 钩子把全部按键原样透传给原厂 `key_orig`（type 0/1/2/5/99、press 0/1/2/3、NULL），0 吞键、0 次发送 | PASS |
| T8 | 闭环普通按压：`KeyPress(0x80) → KeyRelease(0x86)` 返回 `(true,true)`，`key_qt_seq` 恰增 1，worker 发 1 对 | PASS |
| T9 | 孤立 `KeyRelease` 产生 1 次 tap（iPhone 收到 1 对）；`autoRepeat` 的 `KeyPress` 返回 true 且 0 次 tap | PASS |
| T10 | Next/Prev/Home/字母键（按下与松开）与非按键事件全部返回 false，排队 0 次 Play/Pause | PASS |
| T11 | 200 次 App+DiPO 闭环按压（模拟 5 小时+）：每次 = 1 次 eventFilter tap + 1 对干净 `(4,1)/(4,0)` | PASS |
| T12 | `CarPlayWV.exe` 只引用 `COREDLL.dll` 与 `Qt5*.dll`（无蓝牙/iPod/其它 DLL） | PASS |
| T13–T14 | 去掉 WV 新增后 `shell.cpp` 与 WU 逐字节一致（Home/全屏/卡片/布局 100% 未动）；`main.cpp`/`qt_min.h`/`view.h`/`qt.imports`/图标与 QML 图与 WU 逐字节一致 | PASS |
| VBF1–VBF4 | 包内恰一个 EXE（`CarPlayWV.exe`，SHA256 与构建产物一致）；17 个包文件解包 SHA256 与 pkg 一致；Manifest `PackageID=0xB9 / AppVer=89 / BuildVersion=v1.0.4-WV-V89`；QML 版本 `WV-V89` 且沃尔沃/Logo/签名图与 WU 逐字节一致 | PASS |

> 状态标注：`ALL 25 WV MACHINE-CODE, CLOSED-LOOP & VBF CHECKS PASSED (real_car_verified=false, pending on-car soak test).`
> 群友版 `XL/V90` 由同一份核心源码构建，`tools/build_group.py --release` 另做了 VBF 头、解包逐字节、品牌/PE 导入审计、Manifest、QML 免责声明与 JL 图标校验（见 `CHANGELOG.md`）；两个 EXE 的 `.text` 段 733,184 字节中仅 131 字节不同（均为字符串地址偏移），`inside_key_worker`、`inside_on_key`、`ViewShell::eventFilter`、`carplay_pp_tap` 在相同 VA 逐字节一致。

### 6.5 给实车验证者的建议

1. 刷入后至少做 **50 次短按**（播放中 / 暂停中 / 高德语音播报中 / 倒车退出后 / 半屏切回全屏后交替），记录是否全部一次生效；
2. 同时确认 **Next/Prev/Siri/音量键** 行为与原厂完全一致（V89 对 FDB 100% 透传）；
3. 若出现“按一次跳两次”，先查是否为 FDB 与 Qt 同时到达且间隔 > 300ms（可把 `inside.c` 中 `key_fdb_ms` 窗口调大再试，但需重新跑离线验证）；
4. 若出现“完全没反应”，检查 worker 是否建立（`/info` 是否触发 `ensure_key_worker`）、会话门禁 `MEM(client+0x68)==2` 是否满足。
5. 实车长时验证通过前，任何发布说明请保留 `real_car_verified=false` 字样。
