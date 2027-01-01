# VOLVO CarPlay 应用层

本目录用于构建个人定制版。参见[项目说明](../README.md)。上游历史文档中的 VoCao、JL 图标、右上角版本号与左下角地图按钮描述适用于 WH · V75。

- `app.conf` 决定应用列表、原车磁贴和安装清单中的名称与版本。进程名使用 `VolvoCarPlayXX.exe`，XX 与实际件号后缀一致。
- `icon.png` 为 256 × 256 RGBA 图标。构建脚本生成车机实际使用的四种尺寸与边距。
- `qml/main.qml` 只使用 QtQuick 2.0。车身和灯光分别使用 `s60.png`、`lamps.png`，以独立透明度动画完成启动效果。原始矢量图在 [artwork](../artwork/)。
- 长按与单击使用同一个触摸区域。手指移出、交互取消或启动页隐藏会取消计时。保留原有的 `command(4, 30)` 与 `command(4, 0)`。
- 请使用 `tools/build_group.py` 同步版本号，使用 `tests/test_volvo_page.py` 检查启动页。测试脚本可接收一个截图目录参数。
