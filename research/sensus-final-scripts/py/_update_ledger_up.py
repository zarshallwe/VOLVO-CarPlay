import pathlib, hashlib

p = pathlib.Path(r"<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md")
raw = p.read_bytes()
assert not raw.startswith(b"\xef\xbb\xbf")
text = raw.decode("utf-8")
assert "## " not in text[-200:] or True

addition = (
    "\r\n## UN / V30（自用版回滚基线，车上当前在跑）\r\n"
    "- **状态**：已实车安装，作为当前唯一稳定的回滚包保留在桌面 `CarPlay_4点修复_UN_UP\\31667039UN.vbf`（SHA256 `a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2`，400118 B）。\r\n"
    "- **实车已知现象（UP 要修的问题来源）**：主屏点图标再点一下偶发进全屏纯黑（冷启动不插拔线时 110 首帧未出）；仪表 111 定格在初始概览小地图（五里堆南路、无转向卡/ETA、带淡透明圆角外框）；主屏 Dashboard 下方回家/公司与音乐卡片偏大、地图显扁，外圈大圆角偏大。\r\n"
    "\r\n## UP / V31（自用版 V31，2026-12-29 打包，群友版继续冻结）\r\n"
    "- **版本标识**：`sw_version=\"UP\"`、`ApplicationVersion=31`、`BuildVersion=\"v1.0.4-UP-V31\"`、QML `version: \"V31\"`、`PackageID=0x000000B9`、ApplicationName/磁贴 `\"carplay ultra\"`、`ViewProcessName=\"CarPlayUP.exe\"`、`brand.ini=b'SL'`、Volvo 居中白标 logo。历史跳过 `UO`；`UP` 此前从未装过车。\r\n"
    "- **EXE 三件套**：`CarPlayUP.exe` / `CarPlayUPRx.exe` / `CarPlayUPBt.exe`（与车上已装的 `CarPlayUN*` 进程名完全不冲突，回滚 UN 不受映像锁影响）。\r\n"
    "- **合并修复内容（仅小改问题点，未动 748×856 视频流尺寸/编解码/推流机制，未参考 V28 插线逻辑）**：\r\n"
    "  1. **冷启动全屏纯黑三级修复**：`playing` 改为跟随 110 首帧解码 `liveShown`（首帧未出前显示 Logo + \"正在唤醒主屏 CarPlay 画面…\"，绝不露纯黑矩形）；会话在而主屏未出画面时每 2 秒主动 `forceKeyFrame(MainId)` + `changeModes` 请求主屏资源（去掉 `line!=None` 限制）；20 秒仍无首帧自动清理重启 Receiver 自愈（最多 3 次、间隔 ≥60 秒、成功后重置计数）；`startDecision` 保护窗放宽至 45 秒兼容无线慢握手。\r\n"
    "  2. **仪表 111 定格根因修复（`MapWake`）**：根因是初始静态预览帧令 `screen[1].count≥1` 使上游 `!screen[1].count` 永久为假、且 `mapTries<4` 永久放弃，同时 `session::heard` 被心跳刷新导致 3 秒超时永不触发。新增 `MapWake` 按 500ms 采样真实帧数增量（3 秒 ≥6 帧且已请求过才确认实时流并永久静默；确认后 10 秒断流自动重唤醒），未确认时每 3.5 秒重试（12 次后 10 秒低频守候），偶数次先发根 URL `maps:/car/instrumentcluster` 隔 500ms 补发完整 `MapUrl`（含 `showETA=yes&maneuverLayout=topAligned`）双跳绕过 iOS 同 URL 忽略，并配 `forceKeyFrame` 与仪表 `nightMode=true`（转向卡/ETA 黑底白字）。\r\n"
    "  3. **仪表铺满与布局**：`plane.h`/`dim.h` 写满 `640×480`（源内缩 `12,9,616,462` 等比过扫描裁掉初始外框且零拉伸、alpha 255 不透明）；`MapUrl` 顶部对齐紧凑转向卡；`safeArea=area(168,56,304,344)` 避开顶部原生时间/温度和底部原生里程细线；关闭非安全区绘制、焦点转移、视角过渡与圆角遮罩。\r\n"
    "  4. **主屏比例对标参考图（11:49 舒服比例）**：只改主屏上报物理尺寸 `widthPhysical: 129→175`、`heightPhysical: 148→200`（比值 0.875 与 748/856 仅差 0.14%，按 DiPlay 物理 mm 定 UI 尺寸铁律使 iOS 控件/字号/卡片缩小约 24%，预期地图占比由 52.3% 升至约 56%）；**Dock 位置与存在不动**；`paint.h` UV 改为严格等比 `u0=0.01395778, us=vs=0.97167056, v0=0.01839953`（源 `x 10.44..737.25, y 15.75..847.50`），裁掉外圈大圆角留小微圆角、保留右侧绿条与 Dock 底部图标且零横向拉伸。\r\n"
    "- **验证门禁（全部通过后才打包）**：G1 UV 像素仿真（四角亮度 >24 无黑弧、绿条保留、严格 `us==vs`）；G2 `MapWake` 6017 项单测全过；G3 `cpflow` 51 项 + 黑屏 `watch()` 回归全过；G4 zig ARM 交叉编译 3 个新 EXE 零新增 warning、二进制字符串断言通过、UN 回滚包哈希前后不变；G5 `vbf.py info` `checksums, offsets and sizes all agree`、raw 与桌面成品双轮独立解包精确 22 文件（app 19 与 staging 逐字节一致、14 个保留文件与 UN 逐字节一致）、包内真实 Qt 引擎 `preview.py --test` 均输出 `OK`、QML 唤醒状态矩阵（`now=1,playing=0` 显示 Logo 不黑屏，`playing=1` 切全屏）全过。\r\n"
    "- **实车待验证边界（如实记录）**：① 主屏 `175×200mm` 为按参考图字号/封面比推算的首次实车物理档位，若比例未完全贴近参考图可按 `widthPhysical` 5mm 步进继续微调；② 仪表转向卡/ETA 开启 `nightMode=true` 后卡片为深色底白字，但仪表地图底色可能同为夜间深色（不承诺黑卡白图）；③ Dashboard 左下卡在巡航未开路线时显示\"回家/公司\"、开启导航后才会变成转向卡（参考图正处于导航中），协议层不能强制未导航时显示转向卡。\r\n"
    "- **群友版状态**：继续冻结不出；后续用户确认自用版修完美后恢复群友版，后缀从 **`UQ`** 顺延。\r\n"
    "- **成品哈希与交付目录**（桌面 `CarPlay_画布卡片微调_UP_V31`）：\r\n"
    "  - `31667039UP.vbf`：`402962` B，SHA256 `43a64dc0803e70931558762a46d6d5f7e62936ff4ed79c5d318f8106c9a080eb`。\r\n"
    "  - `CarPlay_ULTRA_UP_V31.zip`：`386152` B，SHA256 `064773c065306f0eec974892bfb26b09cdc1c884d4637fb42d84b535527e2830`（内含唯一纯 ASCII 文件 `31667039UP.vbf`）。\r\n"
)

if "UP / V31" in text:
    raise RuntimeError("UP section already exists, refusing duplicate append")
new_text = text.rstrip("\r\n") + "\r\n" + addition
new_bytes = new_text.encode("utf-8")
assert not new_bytes.startswith(b"\xef\xbb\xbf")
p.write_bytes(new_bytes)

rb = p.read_bytes()
assert not rb.startswith(b"\xef\xbb\xbf")
rt = rb.decode("utf-8")
assert "UP / V31（自用版 V31" in rt and "43a64dc0803e70931558762a46d6d5f7e62936ff4ed79c5d318f8106c9a080eb" in rt
assert "\r\n" in rt

# Verify rollback artifacts untouched
un_vbf = pathlib.Path(r"<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf")
assert hashlib.sha256(un_vbf.read_bytes()).hexdigest() == "a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2"
ex_dir = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\exename_build\UN")
print("exename_build/UN files:", sorted(x.name for x in ex_dir.glob("*.exe")))
print("Ledger updated OK, new size =", len(rb))
