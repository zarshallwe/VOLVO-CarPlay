# -*- coding: utf-8 -*-
import json, hashlib, re
from pathlib import Path

DELIV = Path(r"<LOCAL_USER>\Desktop\SensusCarPlay_48k_Final")
WORK = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\ul_um_build")
LEDGER = Path(r"<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md")

def shaf(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

rep = json.loads((WORK / "vbf_report.json").read_text(encoding="utf-8"))
prot = json.loads((WORK / "protected_old.json").read_text(encoding="utf-8"))

ul_vbf = DELIV / rep["UL"]["deliv_name"]
um_vbf = DELIV / rep["UM"]["deliv_name"]
assert shaf(ul_vbf) == rep["UL"]["sha256"], "UL vbf hash changed"
assert shaf(um_vbf) == rep["UM"]["sha256"], "UM vbf hash changed"
for p, h in prot.items():
    assert shaf(p) == h, f"protected changed: {p}"

pre_sha = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\ledger_pre_ul_um_sha.txt").read_text().strip()
assert hashlib.sha256(LEDGER.read_bytes()).hexdigest() == pre_sha, "ledger unexpectedly changed"

ul_s = rep["UL"]["sha256"]
um_s = rep["UM"]["sha256"]
ul_sz = rep["UL"]["size"]
um_sz = rep["UM"]["size"]

md = rf"""# SensusCarPlay 16bit/48kHz 音频修复版 — 安装与验证说明

## 一、两版安装包（基于上游 1.0.4-beta `be23a72` + 你的定制黑白/免插拔基线，仅修音频及对应版本显示）

| 项目 | 车主自用版 | 群友稳定版 |
| --- | --- | --- |
| 文件名 | `{ul_vbf.name}` | `{um_vbf.name}` |
| 后缀 / `sw_version` | `UL` | `UM` |
| `ApplicationVersion` | `28` | `29` |
| 包内 `BuildVersion` / 界面版本 | `v1.0.4-UL-V28`（自用版） | `v1.0.4-UM-V29`（群友稳定版） |
| `qml/brand.ini` | `SL`（`brandMode=0`） | `GM`（`brandMode=1`） |
| 界面标识 | Volvo 白色铁标原图（44×44），纯黑白界面 | <local-user> 手写签名（无 Volvo 车标）+ 原 5 行免责声明逐字保留 |
| 体积（字节） | {ul_sz} | {um_sz} |
| SHA-256 | `{ul_s}` | `{um_s}` |

命名说明：不再使用 `UJ`/`UK`；你未装过 UJ/UK，这两个包的版本号直接取 `28`/`29`，不仅高于你装过的 `UI25(25)`，即使曾经误刷过 `26`/`27` 也能被车机正常判定为升级覆盖。两版核心 ARM 程序和 `main.qml` 逐字节完全一致，仅 `brand.ini`、`brand_logo.png`、`ManifestFile.ini` 中的版本行按版本不同。

## 二、覆盖安装步骤（务必先看）

1. **两版占用同一个槽位 `0x000000B9`（`\HDD3\Qt\0x000000B9`），后刷的覆盖先刷的。**
   - 只留自用：只刷 `{ul_vbf.name}`，刷完**完整重启一次车机（IHU）**。
   - 两版都刷：**最后刷的那一版才会留在车上**；若两版都刷过，务必**最后再刷一次你想保留的版本并重启 IHU**，确保 EXE、`brand.ini` 与 logo 全部来自同一版。
2. 安装方式与你之前刷 UI25 一样走 U 盘 VBF 部署包覆盖安装，不修改车机固件。**注意：CarPlay 连接运行期间不要插 U 盘**（会报错或触发全屏异常），装包在未连 CarPlay 时刷。
3. 无需手工清理旧 `settings.cfg`：即使车上残留旧版 `ipod=1`，新代码在设置解码、主程序读取/保存和接收器初始化三处都强制把 iPod 音频标志清为 `0`，装完即纯 CarPlay 音频。
4. 设置页原来的音频通道切换按钮已改为**只读徽标 `48kHz PCM`**（无点击区域，后台已删除 `0x2000000`/`0x2000001` 切 iPod 重启码）。`开机自动启动` 保持关闭、`昼夜外观模式` 与 `0x2100000` 逻辑保持原样。

## 三、音频到底修了什么（根因 → 修法）

### 1. 只声明 44.1kHz，实际却往 48k 声卡塞
- 原 `/info` 把音乐 `media` 写成 `0x800`（44.1kHz 16bit 立体声），而输出端优先开 48kHz，音乐被迫一直插值。对照 LIVI 源码 `info.rs`，纯 48kHz 立体声 PCM 的格式位是 `0x8000`（不含 AAC/Opus 压缩位，纯 PCM 的 RTP 时钟率等于采样率 48000）。
- 现改为：`media` 恒声明 `0x8000`，`audioLatencies` / `audioFormats` 8 项完整输出，Bonjour `features` 恒为 `0x44540380,0x61`。输出开 `48000Hz × 2ch`；当输入采样率等于输出采样率（48k→48k）时走 **1:1 整数直通**（稳态逐样本 bit-exact，零插值，欠载仅沿用原有平滑淡出）。若手机某路仍协商成 44.1kHz 或声卡只接受 44.1kHz，自动保留原有 Catmull-Rom 插值兜底，不会无声。

### 2. 音乐被借到了提示音通道 `RG Output`
- 原 1.0.4 把音乐放到 `RG Output`（车机放方向播报/短提示音的通道），并借用 `lent 0x14`。作者在 1.0.7（PR #5）明确指出：“样本本身完好，但放在放方向与短音的 `RG Output` 上导致所有 App 音乐听起来差；原厂 CarPlay 的音乐走 `Compress Audio Output`”。
- 本次**只同步 1.0.7 的音频核心**：车机音源切到 CarPlay 后，音乐优先走 `Compress Audio Output`（不借 `0x14`，不占提示音混音通道），`Siri / 导航播报 / 电话` 的 `pcm`/`mono`/`telephony` 格式位与麦克风通道保持原值未动。

### 3. 切回音乐先放旧缓冲再硬砍爆音
- 原逻辑积压超过 0.5 秒（`from/2`）就硬砍到 0.15 秒（`from*15/100`）并计 `cuts`，产生硬拼接跳音。
- 现改为：音乐**起始**积压超过 200ms 时仅对齐到实时边沿前 **100ms** 预缓冲（不计硬切）；**中段**积压超过 **1 秒**才收敛到 **250ms**。车机未处于 CarPlay 音源时跳过写媒体口、清空积压并对齐指针，切回 CarPlay 后重新走 80ms 预缓冲与平滑淡入，不再先回放几百毫秒陈旧声音。

### 4. iPod 音频路线彻底清除（回答你前面问的 iPod 可行性）
- 代码证实 LIVI/SensusCarPlay 里的“iPod 模式”并不是“把 CarPlay 音频塞进 iPod 声道完美出声”，而是 `disable_audio_output`：在 `/info` 删掉 `audioFormats`/`audioLatencies`、砍 features、Bonjour 改 `0x40000180,0x61`、SETUP 丢弃音频流——让声音走手机扬声器或蓝牙 A2DP。CarPlay 会话内手机下发 `disableBluetooth` 时还会主动断蓝牙。这条路不能让你在有线 CarPlay 会话里白捡一路原生 iPod 声道，所以**不用蓝牙、不走 iPod，直接修好 CarPlay 原生 16bit/48kHz**。

### 5. 三重兜底（专门防车机固件把媒体口静默）
作者 1.0.7 的 PR #5 原文提醒：`Compress Audio Output` 当时**尚未在实车测过**，“车机有可能让它保持静音而程序察觉不到”。因此我们做了三层保护：

1. **音源等待超时回退（2 秒）**：切音源后 2 秒内 `carPlays()`（音源为 `0x5d`）未成立，自动走旧 `RG Output` 路。
2. **打开失败 / 卡死自动回退并记忆**：媒体口 `waveOutOpen` 失败，或已交给声卡的缓冲超过 **2000ms** 未完成（比上游 1000ms 更宽，避免车机 DSP 切源慢解静音被误判；慢启动 1.5s 内不会误退）→ 当次自动补借 `0x14` 切回 `RG Output`，并置 `mediaBad=true`，**本次软件运行内下一首也直接走 `RG Output`**。退出 CarPlay 音源时不再空转刷缓冲。
3. **手动强制开关文件 `music-old`（无需重刷包）**：
   - 若上车后媒体口无声或异常，且自动回退没触发，用内盘文件管理器在车机内部存储 `\HDD3\Qt\0x000000B9\data\` 目录下**新建一个空文件，文件名精确为 `music-old`（无扩展名）**，完整路径为 `\HDD3\Qt\0x000000B9\data\music-old`。
   - 约 **1 秒内**生效（`main.cpp` 每秒检查一次），强制音乐走 1.0.4 旧 `RG Output` 路；**删除该文件**约 1 秒恢复媒体口优先（若本进程已记忆了卡死 `mediaBad`，重启一次软件即可完全恢复 media 优先）。
   - **正常测试前不要建这个文件**，让媒体口先上。

## 四、作者 1.0.5–1.0.11 更新与遗留问题核对（是否同步）

| 上游版本 / 出处 | 作者改了什么（以 PR/commit 原文为准） | 本包是否同步及原因 |
| --- | --- | --- |
| `1.0.5-beta`（commit `59a6490`） | 通过车机 Qt 实现开机自启，作者标 `experimental` | **不同步**。你要点软件直接进、不插拔手机，开机自启此前有转圈/卡死风险，且与冻结非音频逻辑冲突 |
| `1.0.6-beta`（PR #4，`d370463`） | 修 1.0.4 在仪表选 CarPlay 后的两个实车问题：变空卡片、几秒后音乐停（车机把声音给了它打开的 app，被误判为驾驶员改源）。作者自注“尚未实车测”，需观察是否让 FM 收音机短暂响起、选 FM 是否还立刻停手机 | **整套不同步**。会改动 HMI 重读卡片、4 秒开窗超时与最多 3 次重请求音源，牵动你现有全屏/卡片状态机，且未实车验证。若后续实测仍有“仪表选 CarPlay 几秒后停音乐”，建议下轮作为专项最小移植验证 |
| `1.0.7-beta`（PR #5，`93b80d4`） | ①音乐走 `Compress Audio Output` 并带回退；②修 1.0.6 留下的媒体卡永久 Loading（1.5 秒让 HMI 重读该卡片） | **只同步 ① 音频路由与回退核心**，并加固了 2s 卡死门限、`!carPlays()` 清积压防刷缓冲、48k 1:1 直通与手动 `music-old` 文件开关。**② 的 HMI 卡片刷新块未同步**（配套 1.0.6 非音频卡片逻辑，不动你的卡片行为） |
| `1.0.8-beta`（PR #6） | 小视图上方 179px 加图标栏、Home 后选源 HMI 重读；未实车测 | **不同步**。会改动现有主屏小窗布局 |
| `1.0.9-beta`（PR #8） | `choice.h` 内存改仪表源列表里的 CarPlay 序号让原厂忽略 | **跳过**。作者在 1.0.10（PR #10）正文承认“1.0.9 实车完全没起作用，因为列表长度被拒” |
| `1.0.10-beta`（PR #10） | 修列表长度与文本选择读取；1.0.11 的 PR #12 正文确认 **1.0.10 在实车 5 次选仪表 CarPlay 全部识别且没退出 App** | **本次未同步**。需和 `choice.h` 内存拦截链配套，属非音频控制接管。列为下一步最值得单独评估同步的候选 |
| `1.0.11-beta`（PR #12，含 PR #11 界面） | 修 1.0.10 剩余“Home 后全卡片关闭再选 CarPlay 媒体卡 Loading”；作者明确写“该卡片改动尚未实车测”；同时引入 PR #11 苹果风深色+蓝色强调色 UI | **不同步**。卡片修复未实车测，且 PR #11 的蓝强调色苹果风会直接冲掉你的纯黑白 Volvo/签名界面 |
| 上游 Open Issue #9 | CarPlay 自带桌面的“设置”图标点击无反应（Issue #9，状态 Open / In progress）。作者回复原话：`Good catch, it's a missing feature 😄` | **未实现，如实告知**。这是上游未开发的功能，不是本包改坏的。你自己的应用右上角齿轮进设置可用，本次专注音频没有实现 CarPlay 桌面“设置”图标跳转 |

## 五、离线交叉验证结果（全部通过后才打包交付）

1. **VM Linux ASan/UBSan 全量回归**：22 项测试 + 加密协议仿真普通模式与 `FOUR=1` 模式，`OVERALL BAD=0`、退出码 0；多线程实时音频测试 `voice`、`voice-lent`、`voice48`、`audio48` 额外**连续跑 3 轮全部通过**，无偶发抖动。
2. **先红后绿证据**：新测试 `audio48.cpp` 在未改源码上抓到 7 个真实生产问题（`ipod=1` 砍 features、缺 formats/latencies、`media` 不是 `0x8000`、配置 iPod 位可恢复等），修后转绿；`voice48.cpp` 在旧代码上准确抓到音乐开错 `RG Output`、借 `1:14` 等问题，修后全绿。
3. **协议与加密端到端**：
   - `audio48` 用真实 ChaCha20-Poly1305 加密 48kHz RTP 包验证解密入环逐样本一致、丢包补零精确、伪造认证包被拒。
   - `phone.py` Phase 2 同时强塞环境变量 `IPOD_AUDIO=1` 和磁盘旧 `settings.cfg(ipod=1)`，断言均被忽略、`media==0x8000`、8 项 formats/latencies 齐全；经完整 SETUP 会话建立与真实加密 48k RTP（故意丢第 2 包）后，落盘 PCM 与“两段信号 + 补零 + 两段信号”逐样本相等。
   - 原 44.1kHz 流、丢包补静音与 16k 电话麦克风回传断言在 Phase 1 原样保留并通过，证明 44.1k 回退没破。
4. **混音/路由/兜底仿真**：48k `fill` 在变化块长下稳态两万余帧 bit-exact、`gaps/cuts=0`；`playLent` 音乐开 `dev0`（`Compress Audio Output`）@48000Hz×2 且不借 `0x14`；`routed=0` 正常回退 `RG Output` 并完整 `1:14`/`0:14` 借还；媒体口卡死自动切 `RG Output` 且下一首因 `mediaBad` 记忆直走 `RG Output`；DSP 慢启动 1.5s 保持 media 不误判 `mediaBad` 且下一首仍走 media。
5. **Windows ARM 交叉编译与二进制取证**：`build.py` 交叉编译 3 个 ARM EXE 成功（仅链 `COREDLL.dll` 与 Qt5 ARM 库，无 64 位除法未定义符号），`main.cpp` 改动真实通过编译；编译出的 `SensusCarPlay.exe` 二进制内部实测包含 `music-old` 与 `music goes to the output for ` 的 UTF-16LE 宽字符串，确认新代码确实编进了 EXE。3 个 EXE 不含任何 `0x000000E9` 字样，Receiver 含 `0x000000b9` 与 `\HDD3\homebrew\Store\qta\0x000000B9.zip`。
6. **QML 与视觉门禁**：`preview.py --test` 输出 `OK`（含免责声明逐字 5 行、字母黑边触摸不误发、昼夜切换 `0x2100001`/`0x2100000` 原样、音频卡点按零 probe 指令、版本字符串无 UJ/UK）。本说明同目录下两张预览图是**从两版 VBF 各自解包后的目录**直接渲染的，已人工目检通过（Volvo 铁标原图 440×440 解码正常、签名原图 358×148 解码正常、无重叠/裁切、中文清晰）。
7. **VBF 包体全量回读**：`vbfmod.check()` 头/CRC 通过；`vbf.py info` 报 `checksums, offsets and sizes all agree`；独立 `unpack` 后与打包暂存目录 **21 个文件逐字节 SHA-256 一致**（含 3 个 EXE 与 `main.qml` 与 `work_final` 编译输出一致）；`ManifestFile.ini` 为 UTF-16LE BOM、纯 LF，与金标准 UI25 Manifest 仅 2 行差异（版本 `28`/`29` 与 `BuildVersion`），含 `PackageID = 0x000000B9`、无 `ServiceProcessName`；`data/placeholder.txt` 精确字节匹配；SD 图标分别等于 `app_pane.png`/`icon.png`；无 `E9` 目录、无 `app.conf`。旧 `UI25` / `UJ` / `UK` 三个桌面包实测 SHA-256 全程未变。

## 六、离线验证证明不了的 3 件事（必须你上车看）与最短验证步骤

离线仿真能证明软件逻辑、加密 RTP、重采样/直通数学和包结构正确，**证明不了你的车机 DSP 固件与 iPhone 实机行为**。以下 3 点必须实车确认：
1. iPhone 实机在 `SETUP` 里是否回 `audioFormat=0x8000`（48k）。
2. 你的固件是否放行 `Compress Audio Output` 的 48k 音频并正常从扬声器出声（而不是静音或音量/音色不对）。
3. `media` 模式下实车 HMI 焦点与混音（Siri/导航播报/电话进来时压低与恢复、方向盘音量/切歌、倒车/来电主屏表现）。

**上车最短步骤（无需拔插手机、不要插 U 盘）：**
1. 用 U 盘在未连 CarPlay 时刷入你想留的版本（建议先刷自用版验证），拔 U 盘后**完整重启一次车机（IHU）**。
2. 手机保持连着线，直接点桌面图标进入全屏 CarPlay（不需要拔插手机）。
3. 放音乐听 **2 分钟**，重点观察 3 个现象：
   - ① 有没有声音、声音是否干净通透（不再像从提示音喇叭里挤出来的闷/单薄声），音量是否正常；
   - ② 连续播放是否平稳、无周期性卡顿/爆音；
   - ③ Siri 说一句话或导航播报一次，看播报与音乐的压低/恢复是否正常。

**如果无声或听着不对，按这个顺序定位（不用重刷包）：**
- 先看自动回退是否生效（切一下别的音源如 FM 再切回 CarPlay 触发重路由，或重启软件再进一次）。代码遇到媒体口打不开/卡死会自动切回旧 `RG Output`。
- 仍不行就手动建开关：在 `\HDD3\Qt\0x000000B9\data\` 下新建空文件 `music-old`（无扩展名），等约 1 秒再听。若建了就恢复正常，说明是你的车机固件对媒体口 48k 有限制，先用旧口听着，把现象告诉我即可针对性做固定回退版。
- 需要我根据日志精确定位时：**先停止/断开 CarPlay 并拔下手机**，再插 U 盘，进软件右上角齿轮 → **`状态测试`** → 点底部 **`存到U盘`**（该按钮在未运行时才能点）。U 盘导出包里会包含：
  - `odbiornik.txt`（接收器日志，内盘原路径 `\HDD3\Qt\0x000000B9\data\odbiornik.txt`）：搜 `[sound] stream 100` 看有没有 `format 8000: 48000 Hz, 2 channels`（回 `format 800` 则表示 iPhone 仍选了 44.1k，代码会用 Catmull 正常放）。
  - `view.log`（主程序日志，内盘原路径 `\HDD3\Qt\0x000000B9\data\view.log`）：看 `[lent]` 行是 `music goes to the output for media` 还是 `...for short sounds`，以及输出打开行 `at 48000 Hz, 2 channels: 0`（`0` 表示成功）。
  把这两个文件发回来，我就能直接告诉你卡在第几环，不再盲猜。
"""

md_path = DELIV / "安装与验证说明.md"
md_path.write_bytes(b"\xef\xbb\xbf" + md.replace("\n", "\r\n").encode("utf-8"))
raw = md_path.read_bytes()
assert b"\x00" not in raw, "NUL byte in markdown"
back = raw.decode("utf-8-sig")
assert r"\HDD3\Qt\0x000000B9\data\music-old" in back, f"missing expected path sample; sample paths: {[m.group(0) for m in re.finditer(r'\\\\[^`]+', back)][:5]}"
assert ul_s in back and um_s in back and "music-old" in back
print("MD_CLEAN_NO_NUL_BYTES, size:", len(raw))

old_b = LEDGER.read_bytes()
assert hashlib.sha256(old_b).hexdigest() == pre_sha, "ledger changed before append"
assert b"\r\n" in old_b and not old_b.startswith(b"\xef\xbb\xbf")
lt = old_b.decode("utf-8")
assert not re.search(r"\bUL\b", lt) and not re.search(r"\bUM\b", lt)

entry = (
    "\r\n### UL（`ApplicationVersion = 28`，`v1.0.4-UL-V28` 自用版） / UM（`ApplicationVersion = 29`，`v1.0.4-UM-V29` 群友稳定版）\r\n"
    r"- 基线：klusekP `1.0.4-beta`（`be23a72`）+ 车主定制黑白/免插拔非音频冻结基线，本轮专注修复 CarPlay 音频（16bit/48kHz `media`=`0x8000` 原生直通、音乐改走 `Compress Audio Output` 并带 `mediaBad` 自动回退与内盘 `data\music-old` 手动回退、彻底清除 iPod `disable_audio_output` 路径）；版本号直接越过 UJ/UK（26/27），用户未装 UJ/UK。" + "\r\n"
    "- `PackageID = 0x000000B9`（两版同槽位 `0x000000B9`，互相覆盖；后刷覆盖先刷，最后刷想留的版本并重启一次 IHU）。`brand.ini`：UL 为 `SL`（`brandMode=0`，Volvo 白铁标），UM 为 `GM`（`brandMode=1`，<local-user> 手写签名 + 原 5 行免责声明逐字，无 Volvo 车标）；群友版界面与文档括号均写“群友稳定版”。\r\n"
    rf"- 交付文件：`{ul_vbf}`（`UL`，SHA-256 `{ul_s}`，{ul_sz} 字节）；`{um_vbf}`（`UM`，SHA-256 `{um_s}`，{um_sz} 字节）；同目录附《安装与验证说明.md》与两版解包目录渲染的界面预览图。" + "\r\n"
    "- 离线门禁：VM ASan/UBSan 22 项测试 + `phone.py`（普通 / `FOUR=1`，含 48k 加密 RTP 端到端与旧 `ipod=1` 忽略）`OVERALL BAD=0`、多线程音频测试连跑 3 轮通过；ARM `build.py` 编译通过且 EXE 含新代码特征字符串；`preview.py --test` OK、解包目录渲染预览人工目检过；VBF `check`/`info`/`unpack` 21 文件逐字节 SHA-256 一致，Manifest 与 UI25 仅版本 2 行差异；旧 UJ/UK/UI25 SHA-256 未变。\r\n"
    "- 状态：**离线门禁全过已交付，待实车覆盖安装验收（重点确认 iPhone 实回 `0x8000`、固件 `Compress Audio Output` 是否放行 48k 出声、实车混音焦点）**。1.0.6/1.0.8–1.0.11 的非音频卡片/源列表改动与 Issue #9（CarPlay 桌面设置图标未实现）未纳入，详见安装说明。\r\n"
)
LEDGER.write_bytes(old_b + entry.encode("utf-8"))
nb = LEDGER.read_bytes()
assert b"\x00" not in nb and nb.startswith(old_b) and not nb.startswith(b"\xef\xbb\xbf")
assert nb.decode("utf-8")
print("Ledger appended OK, prefix byte-identical, no NUL, size:", len(nb))

for p, h in prot.items():
    assert shaf(p) == h, f"old protected package modified at end: {p}"
assert shaf(ul_vbf) == ul_s and shaf(um_vbf) == um_s
print("=== FINAL DELIVER DIRECTORY ===")
for p in sorted(DELIV.iterdir()):
    print(p.name, p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest())
print("FINAL_ALL_GATES_PASSED")
