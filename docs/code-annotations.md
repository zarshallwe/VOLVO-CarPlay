# 代码注释与关键函数逐文件导览

本文把最关键、最容易改坏的函数按源码位置串起来解释（当前 `main` = V89 基线，群友版默认打包 `XL/V90`）。播放/暂停键相关新增函数（`inside_on_key`、`inside_key_worker`、`send_qt_play_pause`、`carplay_pp_tap`、`ViewShell::eventFilter`）的逐行解释见 `steering-media-keys.md` 第 6 节。

---

## 1. `core/into.c` —— 校验、注入与挂钩

### 1.1 `CODE_32` 与 `SUM_32`（`into.c:11-17, 36-41, 57-68`）

- `DipoClient.dll` 在车机上的加载基址**不是固定值**：每次进程启动或重连后，通过已钩住的 `copyProperty` 指针反推 `lib = hook[0] - LIBRARY[i].at.copy`（`copy` RVA 在 IHU 3.2 为 `0x74540`）。验证条件还包括：
  - `lib & 0xFFF == 0`（页对齐）；
  - 读 `lib + 0xA2838`（`client` 指针位置）得到的值等于车机 `DiPO.exe` 的 `client` 结构地址（`build->client` 解引用）。
- `known(i)` 校验：对 `CODE_32[]` 列出的 **58 段代码地址区间**（每段 `{RVA, 字数}`，以 32 位字为单位、按 64 字分块用 `dipo_peek` 跨进程读）计算 **FNV-1a 32 位哈希**（初值 `0x811C9DC5`，每字 `sum = (sum ^ w) * 0x01000193`），必须等于 **`SUM_32 = 0xFFAB90C8`**。另外单独读了 `own`（`0x9F458` 的原厂单指触摸描述符，71 字节）所在的代码/数据段被包含在部分区间校验内，但**不要把“段哈希通过”误解为“整个 DLL 所有字节都校验了”**：
  - 段与段之间的间隙没有逐个校验（注释原文：`without the addresses in between`）；
  - **`MEM(LIB(0xA1630))`（`CFBoolean` 真值指针单元）不在 `CODE_32` 段内**——它属于固定 RVA 常量，换库版本时即使侥幸通过也不会自动复核它（实际上 `SUM_32` 严格匹配意味着它是那一版 DLL，但文档和代码注释都显式提醒换版本先查 `0xA1630`）。

### 1.2 `LIBRARY[]` 表（`into.c:36-47`）

| 字段 | IHU 3.2 (`LIBRARY[0]`) | IHU 3.0 (`LIBRARY[1]`) | 含义 |
|---|---|---|---|
| `map` | `1`（支持仪表地图） | `0`（不支持） | 即使 3.0 的 `SUM_30` 匹配，`into_has_map` 也为 0，仪表地图不会启用 |
| `client` | `0xA2838` | `0x5A0D4` | 库全局 client 指针位置 |
| `copy` / `made` / `ui` | `0x74540` / `0x7956C` / `0x74D38` | `0x3C8E0` / `0x3F704` / `0x3D440` | `copyProperty`、`sessionCreated`（工厂/建会话函数）与 requestUI 相关函数 RVA |
| `event` | `0x1D88` | `0x1910` | 触摸/设备事件入口（`deviceEvent` 相关） |
| `own` / `own_bytes` | `0x9F458` / **71** | `0x58308` / **62** | 原厂单指触摸 HID 描述符地址与字节长度。`inside.c` 用 `p->at.own_bytes == 71` 判别当前是 IHU 3.2 系列 |
| `data_new` / `data_at` / `data_bytes` | `0x1C79C` / `0x1C868` / `0x1C840` | `0x121C8` / … | 构造 CFData（触摸 HID 报告发送用） |
| `dict_*` / `list_*` / `release` | `0x1CAD4` 等 | … | 库内部的 CFDictionary/CFArray/CFString 辅助创建/读写/释放函数 RVA（用库自己的封装而非猜 CoreFoundation ABI） |

### 1.3 远程内存布局与 thunk（`into.c:126-152`）

- `from = (u32)inside_begin & ~1u`（Thumb 函数地址最低位是 1，清 0 得到真实指令地址）。
- `code = (inside_end & ~1u) - from`：机器码字节数。
- `data = (sizeof(inside) + 15) & ~15u`：数据区 16 字节对齐大小。
- `front = (data + code + 4095) & ~4095u`：按 **4KB 页向上对齐**的总申请大小（`VirtualAllocEx` 以页为单位提交，且代码/数据大小以对齐边界写入）。
- `inside_reader` 与 4 个 Hook 函数的地址都用 `at + data + (func - from)` 计算——这是它们在 **`DiPO.exe` 里的真实执行地址**，不是 App 进程里的地址。
- 每个 thunk 共 4 个 32 位 ARM 字（16 字节）：
  ```c
  thunk[0] = 0xE59FC000;  // ldr ip, [pc]     ; PC+8 指向 thunk[2]（inside 基址 at），把 at 装进 r12(ip)
  thunk[1] = 0xE59FF000;  // ldr pc, [pc]     ; PC+8 指向 thunk[3]，直接跳进注入代码（ARM 态，.align 已按 4 字节）
  thunk[2] = at;          // inside* p 的地址（装进 ip/r12）
  thunk[3] = at + data + ((u32)HOOK[i] - from); // 对应 inside_info / inside_session / inside_setup / inside_report 注入地址
  ```
注意：thunk 是 4 个 **ARM 态**指令字（16 字节），把 `inside` 基址 `at` 装进 `r12 (ip)` 后 `ldr pc` 跳到目标；目标地址 `at + data + ((u32)HOOK[i] - from)` 保留了 Thumb 符号指针的最低位 `1`（因为 `inside_info` 等符号值最低位是 1，而 `from = inside_begin & ~1u` 是偶数），`ldr pc` 装入奇数地址会自动切换到 **Thumb 态**执行注入的 C 代码。`p->reader` 同理保留最低位 `1` 供 `CreateThread` 识别 Thumb 入口。**因此绝不能对 `HOOK[i]` 或 `inside_reader` 的指针差也 `& ~1u`，否则 `bx` 到偶数地址会把 Thumb 代码当 ARM 执行而立即崩溃。**
- 写入流程：先在本进程分配 `mine`（装 `inside` 结构 + 机器码）和 `back`（回读缓冲），`dipo_poke(at, mine, front)` 后立刻 `dipo_peek(at, back, front)` 做 **`memcmp` 整页回读比对**，完全一致后才 `FlushInstructionCache`，最后调 `attach()` 改回调指针。宁可注入失败退出也绝不写一半就上钩。

### 1.4 `attach()`（`into.c:70-85`）

- 拔插 iPhone 时车机会**结束 CarPlay 库并重建 server 对象**（`DipoClient.dll` 的回调指针会被原厂重新初始化回原厂函数）。
- 所以 `into_ready(now)` 被周期调用：若 `into_at` 已存在，会按 30s 节流调用 `attach()` 检查并重挂指针（`hook[0] != own_copy && hook[0] != copy` 时拒绝挂，避免挂到别的 CarPlay 程序或未知版本上）。
- `attach()` 在挂新指针前先清零 `key_wanted`（`key_wanted` 防止旧会话请求带进新会话）和 `client_session`（字段偏移 `inside.client_session`；代码写的是 `AT(client_session)` 与 `AT(fingers)`）。重连后新会话由 `inside_on_session` 重新记录。

---

## 2. `core/inside.c` —— 运行在 `DiPO.exe` 内部的协议钩子

### 2.1 `HOOK(name, does)` 寄存器约定（`inside.c:48-51`）

当 `DipoClient.dll` 调到被替换的函数指针（thunk）时：
1. thunk 把 `inside*` 放进 `ip`（`r12`）并跳转到 `inside_info` 等裸函数。
2. 裸函数 `push {r0-r11, lr}` 保存原始入参和返回地址；`mov r4, sp` 后 `bic r5, r4, #7` 对齐 8 字节栈，`mov r1, r4` 把**保存的寄存器数组指针**作为第二个参数传给 C 处理函数 `does(p, regs)`，`mov r0, r12` 把 `inside* p` 作为第一个参数。
3. C 处理函数（`inside_on_info(p, r)` 等，第二个参数 `r` 就是栈上保存的 13 个寄存器槽 `r[0..12]` 对应 `r0..r11, lr`）返回一个 u32 地址到 `r0`：
   - 返回 **非 0 的 `go_on`**：把 `go_on` 放进 `r12`，执行 `pop {r0-r11, lr}` 恢复全部原始寄存器和原始返回地址 `lr`，最后 `bx r12` **跳到 `go_on` 指定的代码地址继续执行**。对透传型 hook，`go_on` 是原函数入口（如 `inside_on_info` 返回 `LIB(p->at.copy)` = 原 `copyProperty` `0x74540`；`inside_on_setup` 返回原 `S_SETUP` `0x74E2C`），效果等同于“C 函数插队在原函数执行前做检查/改内存，然后跳去执行原函数”。
   - 返回 **0**：直接 `pop {r0-r11, pc}`，弹出的 `pc` 就是原栈保存的 `lr`（原始调用者的返回地址），即**直接从我们的 hook 返回给原调用者，不再执行被钩的原指针函数**。典型应用是 `inside_on_session`：它自己在 C 里用 `r[0..3]` 调了原 `made` 函数（`LIB(p->at.made)`），改好 `session + S_SETUP` 后 `return 0`，跳回 `sessionCreated` 的原调用者。

### 2.2 `inside_on_info` —— 在 `/info` 里声明仪表屏（`inside.c:216-265`）

在原 `copyProperty` 调用前后（最后一次 `vehicleInformation` 请求附近，具体挂接点在 `into.c` 的 `at.asked`/`asks`/`stack`/`from` 字段描述栈位置）：
- 向 `displays` 字典列表追加 `Instrument Cluster` 屏幕字典，UUID 固定为 `b8000000-5056-4d41-8000-0000000000b8`（`inside.c` 里初始化 `id`/`url` 的位置在 `map.c`）。
- 写入的 appearance / 布局键（WH 深色原生卡的关键）：
  - `mapAppearanceMode = 0`、`mapAppearanceSetting = 0`：地图底图**不强制黑夜**，跟随自动日夜；
  - `uiAppearanceMode = 0`、`uiAppearanceSetting = 0`：UI 外观跟随设定（0 为不强制覆盖的基准值），不把整套 UI 锁死；
  - `nightMode = true`（`CFBoolean` 指针取自 `LIB(0xA1630)`，仅在 `own_bytes == 71` 即 IHU 3.2 上写）：让原生卡片绘制为深色卡（高德实测呈深蓝黑而非纯黑）。
- `viewAreas`：`areas()` 同时写入整块区域 `(0,0,width,height)`（带 `safeArea = (safe_x, safe_y, safe_w, safe_h)` 子字典）并设 `initialViewAreaIndex = 0`（`key_first`）。
  - 注意 `areas()` 是**全有或全无（all or nothing）**：注释写明若只写入一半字典，iPhone 不会保持这个屏幕。如果加字段时分配失败必须整体放弃，不能写一个残缺的 `viewAreas`。
- 写 `features = ["altScreen", "viewAreas"]`（若还没有 `features` 键）：声明这块副屏支持 CarPlay 的副屏特性。

### 2.3 `inside_on_session` / `inside_on_setup` —— 会话挂接与 111 端口分流（`inside.c:272-280, 449-479`）

- `inside_on_session`（挂在 server 建会话回调处）：先用 `r[0..3]` 直调库原工厂函数 `LIB(p->at.made)`（`0x7956C`），记录 `p->client_session = r[1]`，重置触摸计数器；然后检查 `session + S_SETUP (+0x48)` 当前值是否等于已知的 `LIB(0x74E2C)`（不匹配记 `p->error = 2`，不乱写），是则替换为 `p->thunk[HOOK_SETUP]`，最后 `return 0` 返回原调用者。
- `inside_on_setup` 在每次原 `S_SETUP`（`0x74E2C`）被调、回应尚未发出时运行：
  - 先做调用栈特征校验：`r[12] == LIB(0x1622C)` 且 `kept[8] == LIB(0x8080)`（`kept = r + 13 + 0x8C/4`），不符则记 `error = 9` 并直接 `go_on` 放行（保证栈帧偏移只在完全匹配的 `DipoClient.dll` 上生效）。
  - 从 `request = r[9]` 取 `streams` 列表；若当前没有 `streams`（如普通能力回应），只补 `features` 列表（`["altScreen", "viewAreas"]`）后放行。
  - 遍历 `streams`，对 `type == MAP_STREAM (111)` 的流调用 `open_stream(p, r[0], stream)`：派生密钥、在本进程开本地 TCP 监听端口、启动 `inside_reader` 线程；成功后向回应 `answer` 追加 `{type: 111, port: p->port}`（调用库的 `ADD_STREAM` 函数，让原回应里既有原厂流也有我们分流出去的 111 端口）。
  - 最后返回 `go_on = LIB(0x74E2C)`，跳回原 `S_SETUP` 函数完成正常回应发送。
  - 从 `stream` 字典取 `id`（`K_ID`，64 位流标识）；
  - 如果 `session + S_PAIRED`（`+0x310`）非零（已配对会话，`sealed = 2`）：清零 8 字节 `nonce`，调库函数 `KEY_NEW`（`0xC248`）按流 `id` 派生 32 字节 ChaCha20 密钥；收包解密时 nonce 按包递增并做 16 字节 Poly1305 tag 验证（头部 128 字节内偏移 4 处为包类型）；
  - 若未配对（`sealed = 1`）：调 `KEY_OLD`（`0x18580`）从 `session + S_KEY` 派生 AES key 与 IV，初始化 `AES_BEGIN`（`0x2ADD0`），收包用 `AES_RUN`（`0x2A864`）解密；
  - 在本进程（`DiPO.exe`）里用库自己的 `LISTEN` 函数（`0x543E4`）监听一个临时本机 TCP 端口，并把端口号填进追加给回应的 111 流字典里。`inside_reader` 线程启动后 `accept` 连接、关闭监听 socket，然后循环收包解密；**包帧头 128 字节，`+4` 字节处为 `kind`（0=图像、1=settings），只有 `OP_PICTURE`（图像包）加密**，settings 包明文保存到 `p->settings` 供后启动的 App 读取。

### 2.4 `inside_reader` 与首帧重发（`inside.c:357-411`）

- 监听 socket 设为非阻塞（`ioctlsocket(FIONBIO)`），用 `select` 同时等监听 socket 与已连接数据 socket，避免会话断开时永远卡死在 `accept` 或 `recv`（**能干净退出是不断踩死车机的关键**）。
- `inside_reader` 收到第一包 `OP_PICTURE` 时执行 `show(p)` 和 `update_area(p)`：
  - `show(p)`：发 `type="showUI"`，`params = { uuid: p->id, url: p->url }`；随后在 `own_bytes == 71` 分支再发 `type="setNightMode"`，`params = { uuid: p->id, nightMode: CFBooleanTrue }`。**两条命令的 `uuid` 都指向仪表屏 UUID，不会改中控主屏外观。**
  - `update_area(p)`：发 `type="updateViewArea"`，`params = { uuid: p->id, viewAreaIndex: 0, animationDurationMillis: 0 }`。
  - 重发节流：首帧立即发一次（`ui_sent_cnt = 1`），之后若未结束最多每隔 **1200 ms** 补发一次，**最多 3 次**（`ui_sent_cnt < 3` 后不再发）。原因：冷启动或首包前后手机有时把初始地址里的布局参数丢掉，多发一两次能救回首屏；但无限重发会**覆盖用户在车机或手机上手动点的“全览/导航视角”切换和地图缩放**——这正是用户此前投诉过的“中控切全览不改变仪表盘地图/被抢回去”类问题来源之一。

### 2.5 `more()` —— 关键帧请求（`inside.c:296-311`）

- 由 App 侧 `map.c` 把 `AT(key_wanted)` poke 为 1 触发（`inside_reader` 循环里检查 `key_wanted`）。
- 构造 `type = forceKeyFrame`（`K_FORCE_KEY`），`params` 子字典里写 `uuid = p->id`（**只能在 params 里**），通过 `FN(f4, LIB(SEND_COMMAND))(p->session, d, 0, 0)` 发送后释放字典引用（`drop`）。

---

## 3. `core/map.c` —— App 侧的开关、取帧与保护逻辑

- 全局参数：`MAP_W=960, MAP_H=720, wide_mm=165, high_mm=124, fps=30`，`SAFE_X=252, SAFE_Y=54, SAFE_W=456, SAFE_H=560`。
- `url` 缓冲区长度只有 **96 字节**（`inside.h:48: char url[96];`）。当前 URL 78 字符 + `\0` = 79 字节安全；改 URL 加参数时如果超过 95 字符会溢出到后面的结构字段！改长度必须先扩 `inside.h` 并同步递增 `INSIDE_MAGIC`。
- `is` / `was` 结构体与 `inside` 计数器区段做**编译期静态断言**：`typedef char counters_check[... == sizeof is ? 1 : -1];`（`map.c:48`）。这保证了 `into.c` 拷进 `DiPO.exe` 的 `inside` 结构体里 `infos..sealed` 这一连续区间的偏移和长度跟 App 侧一次性 `peek` 出来的内存块严格一致——改 `inside.h` 字段顺序时必须保持这个不变量。
- 仪表地图开关：左下按钮 `command(4, fps)` 写 `dim_map`；若因异常或连续收不到流自动关闭，会写车机本地标记（`key-bad` 等文件在 App 的 `data` 目录，VBF 升级保留 `data`）。车机屏幕设置里没开“显示地图”、或当前状态不允许，也不会把画面画到仪表上。

---

## 4. `core/display.c` —— V62 960→640 缩放数学

函数 `row_of_960(u32 *row, int k, const u8 *y, const u8 *uv)`（`display.c:146-161`）把第 `k` 行输出（`k = 0..479`）算出来：

- 纵向映射：`odd = k & 1`，源起始行 `r0 = (k/2)*3 + odd`。
  - 当 `k` 为偶数（输出第 0,2,4… 行）：`r0 = (k/2)*3`，权重 `wy0=2, wy1=1` 作用于源行 `r0` 与 `r0+1`；
  - 当 `k` 为奇数：`r0 = (k/2)*3 + 1`，权重 `wy0=1, wy1=2` 作用于源行 `r0` 与 `r0+1`。
  - 合并看：输出第 `2m` 行 = `(2*S(3m) + 1*S(3m+1))/3`；输出第 `2m+1` 行 = `(1*S(3m+1) + 2*S(3m+2))/3`。
    即源行 `S(0)` 只进输出 `O(0)`（权重 2/3），`S(1)` 以 1/3 进 `O(0)`、以 2/3 进 `O(1)`（合计 1），`S(2)` 只进 `O(1)`（权重 2/3）……**每个源像素总权重严格为 1，能量守恒（面积均值），不是最近邻抽点（不闪烁/不丢细线）**。
- 横向映射同理：对每个输出像素 `i`（`0..639`）取源列 `c0 = (i/2)*3 + (i&1)` 与 `c0+1` 按 2:1 或 1:2 加权。2D 合并权重和为 `(2+1)*(2+1) = 9`，所以亮度除以 `9`（整数 `/9` 常数被编译器优化为乘法，不在注入段所以无运行时依赖问题）。
- UV 色度（NV12 交错，每对像素共享一组 U,V）：在对应的 UV 行 `cr0` 上按相同奇偶规则取相邻色度对并做 2:1 加权平均后除 `9`，再做 BT.601 转换：
  - `l = (Y-16)*298 + 128`；
  - `R = (l + 409*v) >> 8`、`G = (l - 100*u - 208*v) >> 8`、`B = (l + 516*u) >> 8`，经 `byte()` 钳位到 `[0,255]`，封装成 `ARGB8888`（`0xFF000000 | ...`）。
- `top_of(p)` 固定返回 `0`：整层 480 行全部铺满，顶部不留文字条、不上下留白边。
- 若手机回的是普通 `640×480` 流（`w == 640 && h == 480`），走原有 1:1 路径，不做放大或二次处理。

---

## 5. `app/shell.cpp` —— 物理 Home 与进入全屏的互斥逻辑

核心变量（App 层静态状态）：
- `homeLeft`：用户是否主动按了物理 Home 离开全屏（锁存位）。为 `true` 时，核心状态不允许把画面强推全屏。
- `cpActive`：用户是否表达了“要打开 CarPlay 全屏”（点 Logo 或从后台点图标）。
- `fullTries`：剩余的全屏请求重试次数（点 Logo 时设为最多 1 次立即请求 + 最多 1 次延迟 350 ms 重试）。
- `prevPlace` / `prevVis` / `last.layoutState`：上一次回调记录的位置/可见性/布局状态（`layoutState == 4` 表示全屏）。

关键规则（`shell.cpp`）：
1. `onFull()`（点 Logo）：`requestFullScreenView()` + `beginFull(1, 350)`；清 `homeLeft = false`、`cpActive = 1`。
2. `applyLayout()` 检测离开：
   - `prevPlace == 4 && newS != 4`（从全屏掉到非全屏，例如物理 Home）：立即锁 `homeLeft = true, cpActive = 0, fullTries = 0`。
   - 进入后台（place 1/2 等）同理锁定。
   - **唯一的解锁途径**：`!prevVis && nowVis`（App 从不可见重新变为可见，即用户重新点了车机图标，或点 Logo 的 `onFull`）→ `homeLeft = false` 并发一次立即全屏请求（最多一次 350ms 补发）。
3. HMI 的 Home 有时一次按键发**两次**相同通知（如 `3->3`），旧代码把它误当成新状态切换导致 `homeLeft` 被重置（“按 Home 又跳回全屏”的根因之一）。群友版在 `onDid()` 里对 `place` 不变（如 `3->3`）的情况**不重置 `homeLeft`**。
4. `show()` 只在 `last.layoutState == 4 && cpActive` 时返回全屏放置（`PLACE_FULL`），否则返回 `PLACE_NONE`：不把没点 Logo 的 CarPlay 自动推成全屏（“推流策略”与“用户主动进入”分离）。

---

## 6. 改代码时的最小检查清单

- [ ] `inside.c` 里新增/修改的函数都带 `HERE`（`.text$in_m`）？
- [ ] 没引入新的全局变量、外部字符串常量、`printf`/malloc 等外部符号？
- [ ] `inside.h` 的 `struct inside` 改动后，同步递增了 `INSIDE_MAGIC`，并确认 `map.c` 的 `counters_check` 与 `map.c`/`into.c` 的 `offsetof` 访问仍对齐？
- [ ] `url` 长度 `< 96`（含 `\0`）？
- [ ] `forceKeyFrame` / `showUI` / `setNightMode` 的 `uuid` 都放在 `params` 子字典里，值是 `p->id`（仪表 UUID），绝不碰主屏？
- [ ] 深色卡改动没有把 `mapAppearanceMode` 强制设成夜间（用户要深色卡、底图自动日夜）？
- [ ] 按键改动没有顺手改 `shell.cpp` 的 `homeLeft`/`fullTries`（用户红线）？
