# -*- coding: utf-8 -*-
import os, shutil, hashlib
from PIL import Image

DELIV = r'<LOCAL_USER>\Desktop\SensusCarPlay_UJ_UK'
LEDGER = r'<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md'
RP = r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\render_preview'
UJ_SHA = '8d9df2f6d948719a38fe4e38145e044f6462fe461db1ff514d1be4ca7a8dc5f1'
UK_SHA = 'a69ddbcf5b3f2076ae9305f06de269602c69cebc6b4bc1b1f5f0be00bb2ec444'
UJ_SZ = 403418
UK_SZ = 394201

def shaf(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()

assert shaf(os.path.join(DELIV, '31667039UJ.vbf')) == UJ_SHA and os.path.getsize(os.path.join(DELIV, '31667039UJ.vbf')) == UJ_SZ
assert shaf(os.path.join(DELIV, '31667039UK.vbf')) == UK_SHA and os.path.getsize(os.path.join(DELIV, '31667039UK.vbf')) == UK_SZ
print('Final VBF hashes & sizes re-verified OK')

# 1. Copy real CJK-rendered RGB preview PNGs into deliverable dir
prev_uj = os.path.join(DELIV, 'UJ_自用版_界面预览.png')
prev_uk = os.path.join(DELIV, 'UK_群友版_界面预览.png')
for src, dst in ((os.path.join(RP, 'clean_real_uj_home.png'), prev_uj),
                 (os.path.join(RP, 'view_uk_home.png'), prev_uk)):
    im = Image.open(src)
    assert im.mode == 'RGB'
    im.save(dst, format='PNG', optimize=True)
    print('Saved preview:', dst, os.path.getsize(dst))

# 2. Write 安装与使用说明.md (UTF-8 with BOM for Windows Notepad)
readme = f'''# SensusCarPlay UJ / UK 双版本安装与使用说明

基于 klusekP 开源 SensusCarPlay `1.0.4-beta`（commit `be23a72`）深度改造。两个包均为 `PackageID = 0x000000B9`、`PartNumber = "49000185AA"`、`sw_part_number = "31667039"`，与车上现有槽位**原位覆盖安装**，不会多出新图标。

---

## 一、两版区别与选择

| 项目 | 车主自用版 `31667039UJ.vbf` | 群友测试版 `31667039UK.vbf` |
|---|---|---|
| `sw_version` / `ApplicationVersion` | `UJ` / `26` | `UK` / `27` |
| `BuildVersion`（界面底部显示） | `v1.0.4-UJ-V26` | `v1.0.4-UK-V27` |
| 左上角 Logo | 原版沃尔沃纯白铁标（44×44） | **无沃尔沃图标**，改放你的 <local-user> 手写签名 Logo |
| 界面配色 | 纯黑白灰单色风格 | 纯黑白灰单色风格 |
| 首页免责声明 | 不显示 | 显示完整 **5 行逐字免责声明**（第 2 行法律原文含“沃尔沃/苹果官方产品”字样） |
| 文件大小 | {UJ_SZ:,} 字节 | {UK_SZ:,} 字节 |
| SHA-256 | `{UJ_SHA}` | `{UK_SHA}` |

> 两版核心功能、音频修复、仪表尺寸、触摸映射完全一致，**只差外观品牌素材、版本后缀与免责声明展示**。同槽位覆盖：后刷的覆盖先刷；你自己车最后想留自用版，就**最后刷 `31667039UJ.vbf`**。

---

## 二、安装步骤（U 盘覆盖刷机）

1. U 盘格式化为 **FAT32**，把要装的 `.vbf` 放到 **U 盘根目录**（一次放一个最稳妥）。
2. 插到车机 USB 口，进入车机 **设置 → 软件下载 / 系统软件更新（下载中心）**，找到对应版本（`31667039UJ` 或 `31667039UK`）安装。
3. 车机不会跳过新版本：`UJ`、`UK` 均为从未装过的新版本字母，且 `ApplicationVersion`（26/27）高于旧版（24/25）。
4. **安装完成后重启一次车机（IHU）**（熄火锁车等几分钟或用重启组合键），让内存中旧版 `SensusCarPlay` / `Receiver` 进程彻底退出，避免旧进程锁住 EXE 或继续使用旧界面缓存。
5. 重启后**点桌面上的 SensusCarPlay 图标**启动。

---

## 三、日常使用与功能说明

### 1. 免拔插、点图标直接进全屏（硬规则已内置）
- **iPhone 数据线一直插着即可，不需要拔插、不需要先连原厂 CarPlay。**
- 点桌面 SensusCarPlay 图标 → 自动断开原厂 CarPlay 会话并由本软件接管 → 自动请求全屏（带**有界重试**与补推，防止偶发停在非全屏）。
- 按**物理 Home**（或切去别的车机页面）离开：本软件隐藏，**不会把你抢回来**；后台手机与仪表链路保持，重新点软件图标即可回来。
- **无开机自启**（无 `ServiceProcessName`）、无三指手势、无运行日志/U 盘导出。
- 仪表盘列表点 CarPlay 卡片重开窗口的槽位号已固定为 `0x000000B9`（二进制已核实无 `0xE9` 残留）。

### 2. 仪表转向卡/字体缩小 + 主屏比例协调
- **仪表 `type=111` 流**：像素仍为原生 `640×480`、`safeArea` 保持 `(88,42,464,370)` 不动（不动 DiPO `SetSize`），仅向手机 `/info` 上报物理尺寸为 **`160×120 mm`**（原默认更大），让 iPhone 按更紧凑的物理屏幕排版输出 → **转向提示卡与仪表整体字号同步缩小、比例更紧凑**。
- **主屏 `type=110` 流**：保持原生 `748×856` 与 `129×148 mm` 不动；上屏采用**等比 letterbox 铺满（不拉伸变形、纯黑边）**，触摸坐标精确反向映射回 `748×856` 逻辑像素（纯黑边区域不发触摸）。

### 3. 音频修复 + 双模式切换（右上角齿轮 → “设置”）
设置页第二行 **“音乐与通话音频通道”**，点击右侧按钮切换，选择会自动写入 `data\\settings.cfg`（重启保留）。若当前正在运行，**会自动断开并重连一次会话使新模式生效**（约几秒自动回到全屏，无需拔线、无需手动重启软件）：

- **默认 `CarPlay`（CarPlay 原生音频，推荐日常默认）**
  - 音乐 / 导航语音 / Siri / 通话全部走 CarPlay 通道，功能最完整。
  - 已修复音频链路问题：重采样改为 **Catmull-Rom 插值**（2kHz@48k 正弦误差从线性插值的 `101.81` 降到 `4.57`，约 22 倍精度提升）；欠载不再硬切爆音、不再重等 80ms 缓冲；修复导航语音结束后残留闪避电平导致音乐一直偏小声的混音 bug；48k 位掩码正确解码、丢包补偿不误丢真实包。
- **可切换 `iPod 音乐`（iPod 原生 USB 音乐模式）**
  - 原理：在 Bonjour 与 `/info` 中屏蔽 CarPlay 音频输出特性、省略 `audioFormats`/`audioLatencies`、SETUP 不绑定扬声器、不请求音乐焦点、不开麦克风。**画面与仪表仍走 CarPlay**，音乐改由车机原厂 **USB/iPod 通道**直接解码播放。
  - **使用前提与取舍（务必了解）**：
    - 切到 `iPod 音乐` 后，**车机音源需要手动切到 USB / iPod** 才能听到歌；音量由车机原生 USB 音量控制，音质由车机解码器直出（彻底绕开 CarPlay 软解码与重采样）。
    - 因为此模式关闭了 CarPlay 音频输出与麦克风，**此模式下 Siri 语音、CarPlay 通话、CarPlay 导航语音提示不走 CarPlay 音频通道**（电话可改走车机普通蓝牙电话 HFP）。因此**专心听歌推荐试 iPod 模式，需要 Siri/通话/导航播报时切回默认 `CarPlay` 模式**。
    - 若车机 USB/iPod 媒体库索引或协议握手在你的固件上行为特殊导致无声，切回 `CarPlay` 即恢复完整原生 CarPlay 音频。

### 4. 昼夜外观实时跟随（设置页第三行“昼夜外观模式”）
- 三档循环按钮：`跟随车机`（默认）→ `白天` → `夜间`。
- `跟随车机` 直接读取车机 `DiPO.exe` 昼夜状态（偏移 `0xd03d0`），开关大灯/昼夜切换时实时通过原厂 `setNightMode` 命令推送并同步 `/info` `nightMode`，**立即生效、无需重连**；已剔除未证实的 `uiAppearance*` / `mapAppearance*` 键。
- 锁定 `白天` / `夜间` 时强制对应模式，不受大灯变化影响。

---

## 四、离线验证清单（已全部通过）与实车验收边界

### 已通过的离线验证
1. **Linux VM 真机源码 ASan/UBSan 全量测试**：21 个测试项（含 `voice` 导航闪避、`mix` Catmull-Rom/闪避切换/120s 有界窗口、`preview` UI 按钮与触摸映射与 5 行免责声明逐字断言、`phone`/`receiver-*` 音频与夜间模式实时断言等）**全部 `ok`，`SUITE_BAD=0`**，所有输出零 `AddressSanitizer` / `runtime error:` / `Traceback`。
2. **生产源码跨机一致性**：参与 ARM 编译的 49 个文件（全部 `src/**` + `qml/main.qml`）在 Windows 与 VM 测试通过树上的规范化清单 SHA-256 完全一致：`d469e4b1ec1b3df609f4d4db0696a2577d5c8e13eb81b87a54f358d4dd8c8f73`。
3. **ARM 交叉编译**：`build.py` 完整编译链接通过（已消除 ARM32 无 64 位除法库的链接错误，改为等价 32 位/移位运算），产出 3 个 ARM PE：`SensusCarPlay.exe`（81,920 B）、`SensusCarPlayReceiver.exe`（344,064 B）、`SensusCarPlayBluetooth.exe`（45,056 B）。
4. **UI 真实素材渲染核对**：用原版 Volvo 铁标原图与真实 <local-user> 签名原图渲染多尺寸（1280×720 / 1024×768 / 768×1024 / 748×856），中文 `lineCount=5`、最长行宽约 533px 远小于文本框宽度、无卡片重叠、Logo 与标题无重叠。
5. **VBF 打包与独立解包交叉验证**：
   - `vbf.py` 内置 `check()` 与 `info` 全部通过（LZSS、CRC-32、块偏移、长度、`M/Z/L` 字段全部一致）。
   - 从桌面最终 `.vbf` 独立 `unpack` 回读，两版各 21 个文件（18 个 app 文件 + `data\\placeholder.txt` + 2 个 SD 图标），逐文件 SHA-256 与 staging **100% 一致**。
   - `ManifestFile.ini` 与 UI25 金标准相比**仅 `ApplicationVersion` 与 `BuildVersion` 两行不同**（UTF-16LE BOM、LF 无 CR、10118 字节完全一致），`PackageID=0x000000B9`、`PartNumber="49000185AA"`、`EnableMaximizedTile=1`、无 `ServiceProcessName`，文件清单与 UI25 完全一致（另加 `qml/brand_logo.png`、`qml/brand.ini`）。
   - 二进制核对：3 个 exe 中均无 `0x000000E9`（大小写、ASCII 与 UTF-16LE 均无），Receiver 内含 `0x000000b9` 与 `\\HDD3\\homebrew\\Store\\qta\\0x000000B9.zip`。
   - 两版 3 个 exe 与 `qml/main.qml` 逐字节相同；UJ 的 `brand_logo.png` 为原版 Volvo 铁标、`brand.ini` 为 `UJ`；UK 的 `brand_logo.png` 为 <local-user> 签名、`brand.ini` 为 `UK`。
   - 桌面原 `31667039UI.vbf` 未做任何修改（SHA-256 复核不变）。

### 实车待验收项（离线验证通过 ≠ 实车已验收）
上车刷入并重启车机后，请重点实测确认：
1. 插着 iPhone 线点图标是否稳定自动进全屏；按物理 Home 是否干净退出且不抢回。
2. 仪表转向卡与整体字号是否缩小到舒适比例；主屏黑边与触摸位置是否准确。
3. 默认 CarPlay 音频音乐/导航/通话音色是否正常；切到 `iPod 音乐` 并将车机音源切到 USB/iPod 后音乐是否正常播放。
4. 开关大灯（白天/夜间）时 CarPlay 界面昼夜是否实时跟随。

如果某项实车表现与预期不符，记下当时屏幕读数（状态测试页数值）与复现步骤即可定向排查。
'''
readme_path = os.path.join(DELIV, '安装与使用说明.md')
open(readme_path, 'w', encoding='utf-8-sig', newline='\n').write(readme)
print('Wrote README:', readme_path, os.path.getsize(readme_path))

# 3. Append UJ and UK sections to version ledger (preserve original encoding)
lb = open(LEDGER, 'rb').read()
has_bom = lb.startswith(b'\xef\xbb\xbf')
lt = lb.decode('utf-8-sig')
nl = '\r\n' if '\r\n' in lt else '\n'
assert '31667039UJ.vbf' not in lt and '31667039UK.vbf' not in lt, 'ledger already has UJ/UK'

block_lines = [
    '',
    '---',
    '',
    '## UJ / UJ-V26（车主自用 Volvo 原版铁标黑白版，覆盖 0xB9）',
    '',
    f'- 版本参数：`sw_version="UJ"`、`ApplicationVersion=26`、`sw_part_number="31667039"`、`PackageID=0x000000B9`、`PartNumber="49000185AA"`、`BuildVersion="v1.0.4-UJ-V26"`；`ViewProcessName="SensusCarPlay.exe"`、无 `ServiceProcessName`、无自启、无三指。',
    '- 基线：klusekP/SensusCarPlay `1.0.4-beta`（commit `be23a72`）深度逻辑改造；`reopen.h` 两处 `0x000000b9`、`boot.h` 为 `0x000000B9.zip`（二进制已核实无 `E9` 残留）。',
    f'- 交付文件：`{os.path.join(DELIV, "31667039UJ.vbf")}`；大小 {UJ_SZ:,} B；SHA-256 `{UJ_SHA}`。',
    '- 外观：黑白灰单色界面，`qml/brand_logo.png` 为原版沃尔沃纯白铁标原图（SHA-256 `f2e8ca339592151292ffb7e55956f879d026fda5129e80eaa2fe3c389344640c`），`qml/brand.ini` 为 `UJ`（`brandMode=0`，不显示免责声明卡），`tile_icon.png`/`store.json`/Manifest 对齐 UI25 金标准（Manifest 仅 `ApplicationVersion` 与 `BuildVersion` 两行差异）。',
    '- 核心逻辑：① iPhone 插线不拔插、点图标自动接管原厂会话并有界重试进全屏，物理 Home 离开不抢回；② 仪表 `type=111` `/info` `widthPhysical/heightPhysical` 改 `160×120 mm`（像素仍 `640×480`、`safeArea (88,42,464,370)` 与 DiPO SetSize 不动）使转向卡与字体缩小；主屏 `type=110` 等比 letterbox 纯黑边 + 触摸精确映射回 `748×856`；③ 音频 Catmull-Rom 插值、欠载淡出与导航闪避残留修复、48k 位掩码与丢包补偿修复，设置页可选 `iPod 原生 USB 音乐` 模式（默认关，`data/settings.cfg` 持久化，切换自动重连会话）；④ 昼夜模式读 `DiPO.exe 0xd03d0` 实时跟随 + 跟随车机/白天/夜间三档设置（原厂 `setNightMode` + `/info nightMode` 实时推送）。',
    '- 离线验证：Linux VM ASan/UBSan 21 项测试（含 `mix`）全 `ok` `SUITE_BAD=0` 零 sanitizer 命中；生产 49 文件规范化 SHA-256 `d469e4b1ec1b3df609f4d4db0696a2577d5c8e13eb81b87a54f358d4dd8c8f73` 与 VM 测试树一致；ARM `build.py` 编译链接通过；VBF `check()`/`info` 全过、独立 `unpack` 21 文件逐字节 SHA-256 一致。',
    '- 状态：**离线门禁全过已交付，待 U 盘上车覆盖安装并重启 IHU 后实车验收**。',
    '',
    '## UK / UK-V27（群友测试 <local-user> 签名 + 5 行免责声明版，覆盖 0xB9）',
    '',
    f'- 版本参数：`sw_version="UK"`、`ApplicationVersion=27`、`sw_part_number="31667039"`、`PackageID=0x000000B9`、`PartNumber="49000185AA"`、`BuildVersion="v1.0.4-UK-V27"`；与 `UJ` 同槽位后刷覆盖先刷，想留自用 `UJ` 最后刷 `UJ`。',
    f'- 交付文件：`{os.path.join(DELIV, "31667039UK.vbf")}`；大小 {UK_SZ:,} B；SHA-256 `{UK_SHA}`。',
    '- 外观与免责声明：3 个 exe 与 `qml/main.qml` 和 `UJ` 逐字节相同；`qml/brand.ini` 为 `UK`（`brandMode=1`），左上角放 <local-user> 手写签名 Logo（SHA-256 `c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c`）、无 Volvo 图标（仅第 2 行法律原文含“沃尔沃”字样），首页底部固定卡片完整显示 5 行逐字免责声明，底部版本行 `v1.0.4-UK-V27 · GPL-3.0`。',
    '- 核心功能、二进制程序、离线验证结果与 `UJ` 完全一致（VBF `check()`/`info` 全过、独立 `unpack` 21 文件逐字节 SHA-256 一致，Manifest 与 UI25 仅 2 行差异）；UI25 原包未修改。',
    '- 状态：**离线门禁全过已交付，待实车覆盖安装验收**。',
    '',
]
out_text = lt.rstrip('\r\n') + nl + nl.join(block_lines)
out_bytes = (b'\xef\xbb\xbf' if has_bom else b'') + out_text.encode('utf-8')
open(LEDGER, 'wb').write(out_bytes)
# Verify ledger read-back contains both once and old UI25 sha unchanged
lt2 = open(LEDGER, 'rb').read().decode('utf-8-sig')
assert lt2.count('## UJ / UJ-V26') == 1 and lt2.count('## UK / UK-V27') == 1
assert '7261db302b996539e623cbc573ba22df5a6380f86070e99183eb32be289f229e' in lt2
print('Ledger appended OK, BOM preserved:', has_bom)
assert shaf(r'<LOCAL_USER>\Desktop\SensusCarPlay_UI_Ver25\31667039UI.vbf') == '7261db302b996539e623cbc573ba22df5a6380f86070e99183eb32be289f229e'

print('=== FINAL DELIVERABLE DIRECTORY ===')
for f in sorted(os.listdir(DELIV)):
    p = os.path.join(DELIV, f)
    print(f'{f}  {os.path.getsize(p)} B  sha256={shaf(p)}')
print('ALL_FINALIZATION_CHECKS_PASSED')
