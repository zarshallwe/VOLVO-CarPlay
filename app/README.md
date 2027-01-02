# `app/` — VoCao Carplay 群友版应用源码

这是群友版 `XL/V90`（核心基线 = 自用版 V89）的 App 层源码（`build.py --app app` 会把这里的 C++ 窗口层与根目录 `core/` 核心编译链接成同一个 `.exe`）。

## 品牌与包参数

| 字段 | 值 | 说明 |
|---|---|---|
| `ApplicationName` | `VoCao Carplay` | 软件名正规写法（C、P 大写，带空格） |
| `icon.png` | “JL” 标识 | 商店图标 |
| `qml/vocao_logo.png` | `VoCao` 铁标 | 启动页呼吸动效车标（非沃尔沃车标） |
| `qml/signature.png` | 底部个人签名图 | 群友版沿用素材；介意可替换为自己的签名图（保持小尺寸、置于安全区内） |
| `PackageID` | `0x000000B9` | 应用包 ID |
| `PartNumber` | `31667039XL` | 必须与当前 `VersionName` 中的两位字母后缀一致（群友件号前缀固定 `31667039`） |
| `ViewProcess` | `VoCaoCarplayXL.exe` | 进程名随两位字母后缀变化 |

> 历史小坑：旧源码副本的 `app.conf` 里 `PartNumber` 曾残留自用的 `49000185AA`，平时靠命令行参数 `31667039` 覆盖 VBF 外层件号才没打错，导致包内 `app.conf` 与外层件号不一致。
> 后来仓库又一度把 `PartNumber` 写成固定 `31667039AA`（与当时后缀不符）。现由 `build_group.py` 自动同步，并由 `tools/build_group.py` 与 `tools/verify_repo.py` **强制核对 `PartNumber == "31667039" + 当前后缀`**；修改后缀请用 `python tools/build_group.py --suffix <XX> --num <N>` 一键同步，不要手工只改一个字段。

## 文件说明

- `main.cpp` / `view.h` / `qt_min.h` / `args.h`：Qt 最小声明与入口。车机 Qt 为 **5.1**，QML 只用 `import QtQuick 2.0`。
- `shell.cpp`：C++ 窗口对象。因为构建环境没有 Qt 头文件和 moc，手写静态 meta-object 表（`staticMetaObject` 等）注册 `command()` 等槽/信号，供 QML 调用。包含物理 Home 锁存与防拉回逻辑（详见 [`../docs/app-ui-and-home-latch.md`](../docs/app-ui-and-home-latch.md)），以及 V89 起的 Qt 媒体键 `eventFilter`（只拦 Play/Pause，见 [`../docs/steering-media-keys.md`](../docs/steering-media-keys.md)）。
- `qml/main.qml`：全屏/半屏自适应启动页。
  - 左下 `56×56` 圆形按钮切换仪表地图（调用 `command(4, 30)` 开 / `command(4, 0)` 关），默认开启。
  - 正中 `VoCao` 呼吸铁标与软件名；右上角 `verText` 显示两位字母+编号版本。
  - 所有控件坐标与尺寸均锚定在 `safeX/safeY/safeWidth/safeHeight`（来自 `safeArea`），防止半屏或被车机卡片裁剪时切掉签名与按钮。

## 版本号同步规则

`tools/build_group.py --suffix <XX> --num <N>` 会一次性同步以下 5 处，缺一不可：
1. `app.conf` `VersionName`（`<base>-<XX>-V<N>`）
2. `app.conf` `Version`（`<N>`）
3. `app.conf` `ViewProcess`（`VoCaoCarplay<XX>.exe`）
4. `app.conf` `PartNumber`（`31667039<XX>`）
5. `main.qml` 的 `appVersion`（`<XX>-V<N>`）和右上角 `verText.text`（`<XX> · V<N>`）

只改外部文件名，车机既可能因 `sw_part_number`（件号+两字母）重复而拒装，也会在右上角继续显示旧版本号。
