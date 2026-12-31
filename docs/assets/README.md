# `docs/assets/` 图片证据与预览索引

本目录共 20 张压缩后的证据/预览图片，按**用途和可信度严格分三类**，防止把“合成预览图”误当成“真车实拍效果”。

## 1. `calibration/`（10 张）——实车照片、坐标标定与真实门槛对照

这些来自真实手机拍车照片或基于实拍照片的坐标网格/透视矫正图，**属于真实证据**（坐标网格线是后期分析叠加的标注层）：

| 文件 | 说明与证据意义 |
|---|---|
| `IMG_5020_iPhone11_location_only.jpg` | **关键 A/B 对照图 A**：车载 iPhone 11 连接 VP/V57 包时，高德在仪表只显示蓝水滴“位置”图（不进入 3D 导航态）。用于证明 iPhone 11 被高德官方仪表门槛拦住 |
| `IMG_5021_AMap_cluster_nav.jpg` | **关键 A/B 对照图 B**：换 iPhone 17 Air 后，**同一个 VP/V57 包**仪表立即进入高德原生 3D 导航态（红色路线、“终”点标、转向卡与高德水印）。证明车机副屏链路能跑通高德 3D 仪表 |
| `IMG_5021_grid_overview.jpg` | `IMG_5021` 叠加全局像素坐标网格的标定图（用于量测 111 画面在仪表屏幕上的落点与黑框边界） |
| `V63_card_zoom_grid.jpg` | V63 时期原生转向卡局部 1:1 放大叠加细网格，用于数像素定位卡片顶边与字号 |
| `v63_realcar_coordinate_grid.jpg` | V63 原图全局坐标网格标定图（高分辨率实拍） |
| `WF_native_card_zoom.png` | WF 实验期实车转向卡局部放大 |
| `WF_realcar_cluster_grid.jpg` | WF 实验期实车仪表坐标网格照片（对应 IMG_5036 透视分析） |
| `WF_rectified_640x480.png` | 从实车照片透视矫正回 `640×480` 标准画布后的净图，用来消除拍摄角度畸变核对卡片几何 |
| `WH_V75_geometry_overlay.png` | **WH/V75 原生卡与缩放几何核对图**：标出 960×720 声明、`SAFE_X/Y/W/H` 安全区与原生转向卡目标位置的关系，是 WH 方案的视觉依据 |
| `reference_card_layout_figure.png` | 早期布局参考示意/裁剪参照图（辅助理解卡片与黑框相对位置） |

## 2. `ui/`（4 张）——群友版 QML 界面**本地桌面仿真渲染预览**（非实车屏摄）

用 PySide6 在 Windows 本地渲染群友 `main.qml` 得到的界面图（用于确认按钮与免责声明不被安全区裁切）：

| 文件 | 内容 |
|---|---|
| `group_qml_full_local_render.png` | 群友版全屏态 QML 本地仿真渲染（VoCao 铁标居中、JL 品牌、无沃尔沃车标） |
| `group_qml_half_local_render.png` | 群友版半屏态 QML 本地仿真渲染 |
| `group_store_name_and_icon_render.png` | 商店图标与名称渲染核对 |
| `group_ui_preview_render.jpg` | 群友 UI 整体预览渲染 |

> 注：界面里的软件名与后缀角标以 `main.qml` 和 `app.conf` 实际源码为准（当前 `main` 为 `WH · V75`）。界面底部“开源免费 · 严禁转卖”为社区反黄牛倡议，GPL 权利边界见 [`../license-and-boundaries.md`](../license-and-boundaries.md)。

## 3. `history-previews/`（5 张）——**已废弃的自绘卡片探索预览（非实车通过效果！）**

这些是我们在尝试“自绘黑卡盖住原生卡”路线（WD/V71、WG/V74 时期）时用代码画出来的**合成模拟预览图**：

- **特意保留文件名里的 `REJECTED` 或 `synthetic` 字样**，因为它们后来都被实车否定了：
  - `WD_V71_aligned_preview_REJECTED.jpg`：WD 早期上下同宽对齐预览（自绘路线，实车未采纳）；
  - `WD_V71_compact_preview_synthetic.jpg`：WD 紧凑薄黑框**合成预览**（电脑生成，不是真车拍的）；
  - `WG_V74_blackcard_selfdraw_REJECTED.jpg`：WG/V74 自绘黑卡预览（后来实车 IMG_5038–IMG_5040 出现仪表空白或原生卡未遮住，被否决）；
  - `safearea_exploration_preview.jpg`、`self_draw_card_layout_exploration.jpg`：早期 safeArea 与卡片排布探索预览。
- 最终开源的 WH/V75 **没有采用自绘遮罩卡**，而是采用原生卡 + V62 缩放 + 固定深色（见 [`../cluster-map-and-cards.md`](../cluster-map-and-cards.md)）。
