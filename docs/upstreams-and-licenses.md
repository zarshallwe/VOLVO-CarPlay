# 上游来源、版本兼容矩阵与许可证边界

## 1. 直接上游与核心组件

| 组件 | 来源 URL / 标识 | 许可证 | 在本仓库中的位置与作用 |
|---|---|---|---|
| **CarPlay Core 主上游** | `nis057489/Sensus-CarPlay-Core`（分支/主线 `main`），衍生自 Lysview `https://github.com/Lystic317/lysviewv2.0` 与 `https://github.com/nis057489/Sensus_Fullscreen_Carplay` | GPL-2.0（根目录 `LICENSE`） | `core/`、`example/`、`build.py`、`ihu/`、`tests/` 的骨架：与车机 DiPO 交互、窗口放置、触摸转发、VBF 打包工具 |
| **仪表 CarPlay 地图 111 视频流思路** | `Zephyre195/lysviewv2.0`（`https://github.com/Zephyre195/lysviewv2.0`）by Zephyre195 | GPLv2（NOTICE 声明） | `core/inside.c`、`core/map.c`（注释署名）：在 `copyProperty` 注入副屏字典、在 SETUP 回应里追加 stream `type=111` |
| **窗口、日志、H.264 与解码绘制基础** | `aaayd` SensusAuto `0.1.0-beta` / SensusMirror `0.2.2-beta`（`https://github.com/aaayd/SPAppstore-Repo` 分支 `beta`） | 见 `NOTICE.txt`（作者授权 GPL-2.0 使用相关部分） | 窗口绑定、H.264/显示绘制基础 |
| **0F5D5C05 版 DiPO 偏移** | `zengchao0215`（`https://github.com/Lystic317/lysviewv2.0/pull/2`） | GPLv2 | `core/carplay.c` 中 `0x0F5D5C05` 分支的部分地址表（注意：本分支对该版本**主动禁用了仪表地图**） |
| **IHU 3.0 过滤与视频平面/直写代码** | `Salru13` 与 `KxP` 的 Android Auto+（`https://github.com/aaayd/SensusAndroidAutoPlus`），由 `aaayd` 授权在此以 GPLv2 使用 | 上游 GPLv3，经作者许可在 GPLv2 下使用（见 `NOTICE.txt` 第 13-16 行） | `core/graph30.c/.h`、`core/car30.c`、测试与 `ihu/divide.s` |
| **IHU 3.0 地址表与 Stormbreaker 逻辑** | `mazzarin` Stormbreaker `0.1.14` / Mjolnir `0.1.20` / `0.1.26`（`https://github.com/mazzarin/sensus-apps`） | GPLv2 | `core/into.c` 中 `CODE_30`（IHU 3.0 `DipoClient.dll` 地址表）、`plane.c`/`ways.c`/`trace.c`/`direct.c` 等（本分支 IHU 3.0 只开主屏不开仪表地图） |
| **IHU 3.0 `D9E75D0D` 偏移** | `kaamo5`（`https://github.com/kaamo5/lysviewv2.0`） | GPLv2 | `core/carplay.c` 中 `0xD9E75D0D` 地址表 |
| **FFmpeg H.264 解码器** | FFmpeg `7.1.6`（`https://ffmpeg.org`），**未修改** | LGPL-2.1-or-later（`third_party/ffmpeg/COPYING.LGPLv2.1`） | 解码 111 仪表 H.264 流；编译产物随包分发时附带 LGPL 许可证文本 |
| **OpenIHU 运行时与构建工具** | OpenIHU contributors（X119 等）；`sls13n` 的 Qt 研究与“748 宽需告知解码器 960”发现 | MIT（`ihu/openihu/LICENSE`） | `ihu/` 构建工具、VBF 打包与校验；OpenIHU 亦证明了 CarPlay 全屏所需物理毫米尺寸 |
| **U10 / klusekP 方案参考**（**未混入 `main` 源码**） | `https://github.com/klusekP/SensusCarPlay` 与源码仓 `https://github.com/klusekP/SensusCarPlay-Source`（revision `70811b88446d7ed65db4dbc65628452bda167ca4`，基于 LIVI `https://github.com/f-io/LIVI`） | **GPL-3.0-or-later** | 仅作协议机制研究与失败对比参考（见 `steering-media-keys.md`），**源码未复制进 `main`** |

其他上游引用（未搬第三方完整仓库，均只在本仓库文档和笔记中引用结论/链接）：
- `luka-dev/mib2q-carplay-rgi`：iAP2 RGI 导航元数据与 CarPlay 消息研究参考。**注意：iAP2 RGI 是转向元数据通道，不是 111 仪表视频流，二者不可混为一谈。**
- `touareg-cn-carplay-mods`：早期讨论中的 `/map` 场景 URL 来源之一，本分支实车测试已**否决** `/map` 场景 URL（巡航无图/退回，见 `cluster-map-and-cards.md`）。
- 非官方参考入口 `aaayd/SPAppstore`（SPAppstore 规范与参考本地校验器，PolyForm Noncommercial 1.0.0 条款用于其参考验证器，非核心代码）。

---

## 2. 本分支与上游 `nis057489/Sensus-CarPlay-Core` main 的差异（为什么上游测试在本分支有差异）

`main` 是从 WH/V75 实车基线一路迭代到 V89/WV 的成熟基线（群友版默认打包 `XL/V90`），**不是**直接同步最新上游 `main` 的快照。与上游当前 `main` 的主要差别：

1. **主屏帧率声明不同：45fps vs 60fps**
   - 本分支 `core/carplay.c` 的 `our_size` 为 `{748, 856, 134, 153, 8, 45}`（主屏宽度 `748`、高度 `856`，最后一项 fps = **45**），以换取车机实际解码稳定性（用户实测主屏流畅、无黑边）。
   - 上游 `main` 的 `our_size` 声明为 `60fps`；上游 `tests/test_unit.py` 里 `RATE = 60`、`Car.OURS = (748,856,134,153,8,RATE)`，且 `show` 故事断言 20 秒模拟内解码帧数 `n > 1100`（按 60fps 写死）。在 45fps 分支上自然只有约 900 帧（实测 `902/902` 无丢帧，只是总帧数按 45fps 计）——这是**上游测试阈值与 45fps 分支声明不匹配**，不是画面卡死或丢帧。
2. **DiPO.exe 支持的固件哈希集合与 `ui` 偏移不同**
   - `core/carplay.c` 校验 `DiPO.exe` 代码段（VA `0x1E000..0x37FFF`，FNV-1a 32 位）：
     - `0x4971FD1F`（IHU 3.2 本实车版本）：`ui = 0xBF124` —— 实车验证通过，**允许**仪表地图；
     - `0x0F5D5C05`：地址表存在但 **`ui = 0`（主动禁用仪表地图）**，因为社区反馈这个固件 `places.ui` 未知/无仪表地图，避免写错偏移引发黑屏重启；
     - `0xD9E75D0D`（IHU 3.0）：主屏可用，但 `into.c` 里 `CODE_30.map = 0`（`LIBRARY` 标 `map=0`），**本分支在 IHU 3.0 上不支持仪表地图**。
   - **严禁把 `ui` 偏移或 `map=1` 盲改到未验证的 DiPO 版本上。** 车机装非匹配 DiPO 版本时，FNV 校验会失败并拒绝写入（保护车机），仪表盘地图不会出现。
3. **IHU 3.2 `DipoClient.dll` 内嵌代码段指纹（`into.c`）**
   - `CODE_32` 共 **58 个代码段**，按 32 位字做 FNV-1a 校验和 **`SUM_32 = 0xFFAB90C8`**；
   - `LIBRARY[0]`（IHU 3.2）：`map = 1`，`own_bytes = 71`（原生 `UserInput` 或按钮回调结构里标识本机 IHU 3.2 的判别字段之一，`inside.c` 用 `p->at.own_bytes == 71` 区分 3.2 与 3.0）；
   - `LIBRARY[1]`（IHU 3.0）：`map = 0`，`own_bytes = 62`；
   - **常数表寻址陷阱**：`0xA1630` 是 `DipoClient.dll` 里 `CFBoolean` True 对象的**数据指针单元 RVA**（原库代码 `0x10148` 处是 `ldr r3, [0xA1630]; ldr r2, [r3]; bl DICT_SET`），**不在 `CODE_32` 的 58 个代码段区间内**。因此当你换了另一版 `DipoClient.dll` 重新计算 `SUM_32` 时，**不会**因为代码段 FNV 变化而自动校验 `0xA1630` 这个地址有没有挪位置——必须单独反汇编 `0x10148` 等引用点确认 `0xA1630` 未漂移！
4. **钩子与远内存布局（改 `into.c`/`inside.c` 必读）**
   - 远程可执行内存分配：`from = (u32)inside_begin & ~1u`（页对齐基址），`data = (sizeof(inside)+15)&~15u`，`front` 按 4KB 对齐。
   - 每个 hook 槽位在 `front` 处的 thunk 由 **4 个 ARM 字**组成：
     `0xE59FC000`（`ldr ip, [pc]`）、`0xE59FF000`（`ldr pc, [pc]`）、`at`（原函数地址）、`at + data + ((u32)HOOK[i] - from)`。
     - 因为 C 函数地址 `HOOK[i]` 带 Thumb bit=1（奇数），而 `from` 已清 bit0，偏移差是奇数，目标地址落在 Thumb 态代码上；ARM 的 `ldr pc` / `bx` 会自动切换到 Thumb 状态执行。
     - **`p->reader` 函数指针同样带 Thumb bit=1，必须原样保留！千万不要画蛇添足写 `p->reader & ~1u` 或把 thunk 偏移强转 `& ~1u`**——那样 `ldr pc` 会跳去奇数地址被解释为 ARM 指令，直接 HardFault 卡死车机。
   - 写入顺序：先写内存，再 `dipo_poke` + `dipo_peek` 整页 `memcmp` 确认内存一致，最后 `FlushInstructionCache` 刷指令缓存。全部通过才允许调用钩子。

---

## 3. 许可证兼容与 GPLv2 的转售条款说明（重要合规声明）

### 3.1 GPLv2 与 U10 GPLv3 的隔离原则

- 本仓库主体（`core/`、`example/`、`app/`、`tools/`、`ihu/`）派生自 GPLv2 项目，整体遵循 **GPL-2.0**（见根 `LICENSE` 与随包分发的 `licenses/GPL-2.0.txt`）。
- FFmpeg 为 **LGPL-2.1-or-later**（未修改的独立解码库，随包附 `licenses/ffmpeg-COPYING.LGPLv2.1` 与 `ffmpeg-CREDITS`）。
- OpenIHU 构建/运行工具为 **MIT**（随包附 `licenses/openihu.txt`）。
- U10 的 GPLv3-or-later 代码**未复制进 `main` 或任何 Release 二进制**；仅在自己的历史独立快照分支（如有涉及）或文档中做机制分析与引用。第三方如果要把 U10 源码混进 GPLv2-only 核心编译分发，必须自行解决 GPLv2-only 与 GPLv3 不兼容的问题（例如整体统一采用兼容许可证并获各上游许可），或只借鉴其协议事实自行实现。

### 3.2 关于群友界面文字“开源免费 · 仅供交流 · 严禁转卖”的诚实法律说明

群友版 UI 里按用户既定设计保留了文字 **“开源免费软件 · 仅供交流 · 严禁转卖”**，其本意是社区**反黄牛倡议**（提醒群友不要花钱买黄牛倒卖的开源免费包，因为官方渠道免费提供）。

但按 **GPL-2.0 第 6 条** 的严格规定：再分发 GPL 软件时**不得附加进一步限制接收者权利的条款**；GPL-2.0 第 1 条明确**允许**接收者收取合理费用传递副本。同时第 6 条也要求**随二进制提供完整对应的机器可读源码（Corresponding Source）或书面源码要约**。

因此本项目对开源用户和下游使用者的明确口径是：

1. **官方仓库 Releases 永久免费提供**二进制与源码，切勿从黄牛处付费购买。
2. 本软件按 GPL-2.0 授权：**任何人依法都享有复制、修改、再分发（包括在收费提供源码与履行 GPL 义务前提下传递副本）的权利**。界面里的“严禁转卖”四字作为社区反黄牛倡议保留，**不构成对 GPL 法定权利的限制性附加条款**。
3. 任何人二次分发编译后的 VBF / 修改版时，必须：
   - 同时提供对应版本的完整源码（GitHub 仓库链接 + commit 固定哈希或源码压缩包）；
   - 保留 `licenses/GPL-2.0.txt`、`carplay-core.txt`、`openihu.txt`、`ffmpeg-COPYING.LGPLv2.1` 与 `NOTICE.txt` 的署名与许可证声明；
   - 标注你自己的修改（GPL-2.0 第 2(a) 条要求修改文件注明修改与日期）；
   - 不得使用“CarPlay”或“Apple”商标暗示 Apple 官方出品（CarPlay 是 Apple 商标，本项目为独立非官方兼容实现，与 Volvo 及 Apple 无官方隶属关系）。
