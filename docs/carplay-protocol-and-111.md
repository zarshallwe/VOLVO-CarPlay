# CarPlay 协议与仪表 111 视频流机制

本文讲清楚 CarPlay 副屏/仪表视频是怎么通过协议“长”出来的，以及为什么有些看起来合理的协议命令反而会把整个 CarPlay 干没。

---

## 1. 正常 CarPlay 会话与流建立流程

简化后的时序（纯有线连接）：

1. **USB / iAP2 握手与配对**：车机 `DiPO.exe` + `DipoClient.dll` 与 iPhone 完成设备识别、配对（或匿名/无配对会话），建立 CarPlay 会话（session）。
2. **`/info`（`vehicleInformation`）交换**：iPhone 向车机要车辆信息。车机回应的 plist/字典里包含 `displays`（支持的视频屏幕列表）、`hidDevices`（支持的触摸 HID 屏幕描述符）、`extendedFeatures`（支持的能力列表，如 `altScreen`）等。
   - 原厂沃尔沃 Sensus `DipoClient.dll` 默认只声明**一块中控显示屏**（对应流 `type = 110`）和它的单指触摸描述符。
   - 它**不会**声明 `Instrument Cluster` 仪表屏幕。
3. **主屏流 SETUP**：iPhone 根据 `displays` 中的主屏 UUID 请求建立 `type=110` 视频流，双方交换流参数（`id`、加密参数、`latency`/`fps` 等），`DipoClient.dll` 在本机开端口收流、解密并交播放器渲染。
4. **命令通道**：会话建立后双方通过 CarPlay 的命令字典互发消息（`showUI`、`hideUI`、`updateViewArea`、`forceKeyFrame`、`setNightMode`、`suggestUI`、`requestUI` 等）。`DipoClient.dll` 内部用 `SEND_COMMAND`（RVA `0xE470`）封装发送。

---

## 2. 让 iPhone 愿意往仪表发画面：往 `displays` 加一块“虚拟屏”

### 2.1 仪表屏字典内容（`inside_on_info`，`inside.c:236-269`）

我们在 `vehicleInformation` 请求正在处理时，往 `answer`（调用者栈帧里正在构建的回应字典，`kept[1]`）的 `displays` 列表里追加一个屏幕字典 `d`：

- 基础标识：
  - `type = 111`（数值）：告诉 iPhone 这是仪表屏类型的 display 对象（同时也让 iPhone 把 111 流路由到这个屏幕描述）。
  - `uuid` = `p->id`（WH/V75 起为固定仪表 UUID `b8000000-5056-4d41-8000-0000000000b8`；注意与中控 UUID 严格区分）。V84/V89 起仪表屏字典另写 `initialURL = p->url`，使进入流之前的初始场景就带 `showETA=yes`。
  - `name` / `uid`：`"Instrument Cluster"`（字段 `v_name` 长度 24 字节，容纳得下 20 字节含 `\0`）。
- 几何与帧率：
  - `width = 960, height = 720`（像素），`wide = 165 mm, high = 124 mm`，`fps = 30`（`p->fps`）。
  - **像素宽高与毫米宽高必须同比例**：`960 / 165 ≈ 5.818`，`720 / 124 ≈ 5.806`（相对误差 <0.2%，物理像素点距约 0.172 mm，与 `640/110 = 5.818`、`480/82.5 ≈ 5.82` 一致）。如果 width/height 与 wide/high 比例不一致，触摸坐标换算与 viewArea 映射会错位，画面缩放也会奇怪。
- `viewAreas`（`areas()`，`inside.c:92-103`）：
  - 列表里放 **1 个** viewArea 字典（`whole`：`x=0, y=0, width=960, height=720`），并在它内部嵌套 `safeArea` 字典（`{x:252, y:54, width:456, height:560}`，`key_safe`）。
  - 设 `initialViewAreaIndex = 0`（`p->key_first`）。
  - 为什么要区分 `whole` 与 `safeArea`？CarPlay 里 **viewArea 是这块屏的整张画布（地图铺满的范围），`safeArea` 是保证不被仪表指针/遮挡物挡住、手机可以把转向卡和地图焦点放进去的安全矩形**。如果把 viewArea 直接设成安全区大小，画布就只有一小块，地图铺不满；如果只给 `whole` 不给 `safeArea`，转向卡会按默认全屏居中画到车速表/转速表正中间或上黑框外面。
- `properties = ["Instrument Cluster"]`（`k_props`）：
  - **刻意不放 `showsInstruments`**（`inside.c:247` 注释）！`showsInstruments` 在某些上游（苹果地图相关讨论里）与卡片/仪表显示相关，但在我们实测中把这套参数硬套到高德上会改变卡片顶距甚至引起顶部裁切/异常。用户要严格区分苹果地图与高德地图的实现，不能看到别人的属性表就全抄。
- 其余字段：
  - `adjacentViewAreas = []`（`k_adj`）、`cornerMasks = 0`（`k_corner`）、`limitedUI = 0`（`k_limui`）、`limitedUIElements = []`（`k_limels`）。不设圆角遮罩，避免地图/卡片边角被吃掉。
  - `mapAppearanceMode = 0`、`mapAppearanceSetting = 0`、`uiAppearanceMode = 0`、`uiAppearanceSetting = 0`（`k_mapam/k_mapas/k_uiam/k_uias`）：底图与 UI 模式给基准值，配合 `nightMode = true` 达成“卡深色、底图可自动日夜”的组合（见 `cluster-map-and-cards.md`）。
- 同时在主 `/info` 回应字典的 `extendedFeatures`（`K_EXTENDED`）下确保有 `features = ["altScreen", "viewAreas"]`（`features()` 只在原字典还没有 `extendedFeatures` 键时创建——若原厂已有其它扩展特性键则原样保留，避免覆盖原厂能力列表）。

### 2.2 触摸 HID 双指描述符（`two_fingers`/`describe`/`own_screen`）

- iPhone 的地图双指缩放需要在 `hidDevices` 里声明支持多点触控的屏幕描述符。原厂给的是 71 字节单指描述符。
- 我们的 `SCREEN` 是 119 字节（`SCREEN_BYTES = 119`）：外层 `05 0D 09 04 A1 01`（Digitizer / Touch Screen Collection）+ 两份 `ONE_FINGER` 描述（每份带 Finger ID usage `0x51` 和 Tip Switch `0x42`？按源码字节是 Contact Identifier `09 33` 等——见 `into.c:94-97`，第一指/第二指各 6 字节报告，含 finger number、tip down 标志、x/y 各 2 字节 0..32767）+ `C0` 结束。
- `inside.c` 在 `/info` 阶段不仅替换 `hidDevices` 列表里匹配原厂描述符的那一项为 `SCREEN`，还把该触摸屏对象的回调指针 `screen + p->at.report`（`+0x3C`）改成 `thunk[HOOK_REPORT]`（`inside_on_report`），并在回调里把 App/系统触摸队列里的**第二根手指**信息（`DiPO.exe` 的 input 线程链表 `T_PASSED/T_FIRST/T_END`）与第一指合成 12 字节双指报告发出。
- 双指同向水平滑动超过 `SLIDE = 110` 点（注释 `110 dots are 2 cm`）且两指位移接近（`4*|ax-bx| <= both`、纵向偏移小）时判为“滑动手势”（对应 CarPlay 界面上的车机返回/Home 图标触发逻辑，`p->by_car` 开关控制）。`scale_of(size)` 用纯移位减法算 `32767*65536 / size` 的 16.16 定点比例，避免运行时除法库调用。

---

## 3. 111 流的加密与帧格式（`inside_reader`）

iPhone 连接我们声明的本地 `port` 后，发来的每一个数据包格式为：

```
偏移 0..3   : u32 n         后续载荷字节数（不含这 128 字节头本身，注意代码里用 n 读取 room，且另取 128 字节头）
偏移 4      : u8  kind      0 = OP_PICTURE（图像帧），1 = OP_SETTINGS（参数/格式包）
偏移 0..127 : head[128]     完整 128 字节协议头（ChaCha20 模式下作为 AEAD 的附加认证数据 AAD 参与签名，不解密但保完整）
偏移 128..  : payload       kind==0 时为加密的 H.264 NALU 数据（尾部另有 16 字节 Poly1305 tag）
```

代码细节（`inside.c:356-386`）：
- 先用 `all(p, p->head, 128)` 读满 128 字节头（读不满说明连接断开），取出 `n = *(u32*)head` 与 `kind = head[4]`；若 `n > INSIDE_ROOM - 4`（`512KB - 4`）直接视为异常断开，防止超大长度导致缓冲区溢出。
- **已配对（`p->sealed == 2`）且 `kind == OP_PICTURE`**：
  - ChaCha20-Poly1305：`CHACHA_BEGIN`（key + nonce）→ `CHACHA_ALSO`（把 128 字节 `head` 作为附加数据吸收进认证器）→ `CHACHA_RUN`（原地解密 payload）→ `CHACHA_END`（验证末尾 16 字节 tag，输出长度 `done` 必须等于 `n` 且 `e == 0`）。
  - 任何认证失败立即 `p->bad++`, `p->error = 0x100` 并 `break` 断开本次读取——**绝不把解密未通过的数据塞给解码器**（塞脏数据轻则花屏重则解码器内存崩溃）。
  - 校验通过后 64 位小端 nonce 自增（`for (int i=0; i<8 && !++p->nonce[i]; i++);` 进位循环）。
- **已配对模式的非图像包（如 settings）**：源码只在对 `kind == OP_PICTURE` 时执行 ChaCha 解密（因为注释“Only pictures are encrypted”），`OP_SETTINGS` 直接明文拷贝到 `p->settings`（先 `settings_bytes = 0`，拷贝完 `__sync_synchronize()` 内存屏障，再写 `settings_bytes = n` 通知 App 侧有新配置）。
- **未配对（`sealed == 1`）图像包**：`AES_RUN` 原地解密失败则 `break`。
- 解出的 `n` 字节裸数据通过 `into_ring` 以 4 字节为单位按模 `INSIDE_RING`（1MB 环形掩码）写入 ring（调用者需保证写入长度已对齐到 4）。

---

## 4. 命令字典的正确姿势：`params` 嵌套与 UUID 定向

所有发给 iPhone 的命令都是通过库自己的 `SEND_COMMAND(session, dict, 0, 0)` 发送的 CFDictionary 结构。通用模板：

```text
outer = CFDictionary {
    type : <命令名 CFString>,
    params : <内层 CFDictionary>      // 具体参数几乎全在这里面！
}
```

| 命令 `type` | `params` 内字段 | 作用域与说明 |
|---|---|---|
| `showUI` | `uuid = p->id`、`url = p->url` | 请求指定屏幕显示指定 CarPlay URL 场景。WH URL：`maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no` |
| `updateViewArea` | `uuid = p->id`、`viewAreaIndex = 0`、`animationDurationMillis = 0` | 让仪表切回第 0 号 viewArea，动画时长 0 立即生效 |
| `setNightMode` | `uuid = p->id`、`nightMode = CFBooleanTrue` | 只对 `uuid` 指定的仪表屏设夜间 UI/卡片外观，不影响主屏 |
| `forceKeyFrame` | `uuid = p->id` | 强制 iPhone 发一帧 IDR 关键帧到对应流 |

**最惨痛的坑（`forceKeyFrame` 的 `uuid` 放错位置）**：
如果把 `uuid` 放到顶层字典（`type` 旁边）或者忘了放 `uuid` 直接发 `forceKeyFrame`，iPhone 可能把它解释成发给**默认主屏（中控）流**的关键帧请求；接下来手机把主屏画面/主屏参数推给请求通道，轻则仪表画面错乱，重则 CarPlay 会话直接终止（`map.c:100` 记录了上游实车 965 次主屏关键帧顶替并结束 CarPlay 的统计）。所以：
- `params` 必须单独 `dictionary(p)` 创建并 `DICT_SET(outer, LIB(K_PARAMS), params)` 挂上；
- `uuid` 写到 `params` 里（`word(p, params, LIB(K_UUID), p->id)`）；
- App 侧 `map.c` 还有独立的限流与熔断（`MOST_ASKS=3`、`MOST_ASKS_ALL=10`、`ASK_EVERY=2000`、`no_asking` 熔断），防止一个抖动循环把会话刷崩。

---

## 5. `suggestUI`、巡航状态与“仪表没有红绿灯”的边界

这几条在社区调研中极易被误传，本仓库把它们写死为事实边界：

1. **仪表地图画面完全由手机 App 画进 111 视频流**：车机端的 `map.c`/`display.c` 只是解码 + 缩放 + 显示像素。车机没有办法“给画面 P 一个红绿灯倒计时”。
2. **iAP2 转向元数据（RGI / CarPlay turns）没有红绿灯读秒字段**：不要试图靠监听元数据再画一个原生卡或把数字叠加到仪表上（早期自绘黑卡路线已因此走上歪路并被否决）。
3. **红绿灯/巡航出不出在仪表，取决于地图 App 当前给 111 流渲染什么**：
   - 高德在 **iPhone CarPlay 导航态**支持仪表画面（`IMG_5021` 实测红路线+顶部转向卡+终点“终”）。
   - 导航态中控有红绿灯读秒**不能**推出巡航态仪表也有读秒；实测/社区案例中（奥迪 S3、兰夜奥迪、AltScreen 旧帧报告等）都没找到 iPhone CarPlay 非导航巡航仪表红绿灯读秒的明确正面案例（详见记忆与版本调研 `notes/`）。
   - 巡航态仪表出不出底图、显示蓝水滴位置图还是灰蓝大卡，跟 App 本身的 CarPlay 仪表支持策略、手机型号与 iOS 门槛有关（iPhone 11 只给位置图就是典型例子），不是车机多写几个 `showUI` 就能变出来的。
4. **原生导航与 CarPlay 导航抢占**：车机自带导航正在运行时与 CarPlay 地图可能通过 `notifyRouteGuideStatus` 等机制互相抢占焦点。排查“仪表不出图”时先确认车机原生导航未在跑路线引导，并确认车机设置里“驾驶员显示屏信息 → 显示地图”已勾选。
