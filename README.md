# VOLVO CarPlay

沃尔沃 Sensus IHU 3.2 的个人有线 CarPlay 定制版。基于 [VoCao Carplay WH · V75](https://github.com/317241647/VoCao-Carplay/tree/v1.0.4-WH-V75-group)，上游提交 `3ae7ff317477e68659b75ea252daa33916b063f2`。本版为 WN · V80。

这是非官方软件，未在实车上验证。安装可能造成显示异常、重启或车机损坏。其他 IHU、固件和应用组合的兼容性未知。上游的实车结果仅适用于上游。请保留许可证和原作者署名，详见 [NOTICE](app/NOTICE.txt)、[上游项目说明](README.upstream.md) 和 [许可证](LICENSE)。

## 使用

- 应用列表显示 VOLVO CarPlay。打开后 S60 轮廓、前后灯、标题和版本号依次渐亮，约 1.2 秒后静止。动画期间即可点击。
- 轻点车身或空白处请求进入全屏。长按车身 1.5 秒切换仪表地图，松手不会请求全屏。白色提示显示 1.5 秒，然后恢复下方的白色版本号。
- 开关提示仅反映所选状态。手机、车机版本和仪表配置仍决定能否显示导航。沿用 WH 的启动逻辑，重新启动应用会请求开启仪表地图。
- 应用 ID 保持 `0x000000B9`，会覆盖相同 ID 的应用。原版 C/C++、音频、视频、仪表处理和物理 Home 键逻辑未改动。方向盘播放键偶发失灵等原版限制仍可能存在。

## 安装与回退

定制包使用 `31667039WN`，对应 `VolvoCarPlay_v1.0.4-WN-V80.vbf`。回退包使用后续编号 `31667039WO`，对应 `VoCaoCar_v1.0.4-WO-V81.vbf`，由 WH 原版源码重编，恢复原有界面和左下角地图开关。回退包不是车机系统恢复镜像，也不会恢复全部应用数据。

1. 仅针对当前已使用 WH · V75 的车辆。核对 SHA256SUMS.txt。确认相应件号、后缀尚未安装过，避免与其他同编号应用冲突。
2. 按[上游安装说明](docs/build-install-rollback.md)操作。停车，保持稳定供电，拔掉手机。一次只把所选的一个 VBF 放入可识别的 FAT32 U 盘根目录，按车机更新提示操作。更新期间不要断电或拔盘。
3. 完成后按车机提示重启，移除 U 盘。停车检查应用名称、版本以及原车界面、倒车影像、电话等功能。若出现黑屏、重启或重要画面异常，请停用并寻求专业协助。
4. 需要恢复原界面时，单独使用 WO · V81 包按同一流程操作。装过 WO 后，若要再次使用定制界面，需用更高且未用过的编号重编。只改文件名无效。

## 构建与测试

在本目录使用 Python 3.12 虚拟环境。已包含打包需要的 PNG，构建时无需 SVG 渲染器。

```bash
python -m pip install ziglang==0.17.1 pillow==13.0.0 unicorn==2.1.4 PySide6==6.12.1
python tools/verify_repo.py
python tools/build_group.py
python tests/test_volvo_page.py
python ihu/vbf.py info app/build/usb/VolvoCarPlay_v1.0.4-WN-V80.vbf
```

修改版本用 `python tools/build_group.py --suffix WP --num 82`，其中 WP、82 仅作示例。该命令会更新配置和 QML 版本，随后重建 app/build/usb。回退包请在独立的上游发布源码副本里运行 `python tools/build_group.py --suffix WO --num 81`。

定制版构建脚本保留校验和、偏移、解包回读及许可证检查。编译器会写 PE 时间戳，重新编译后的文件摘要可能不同。

## 本次离线检查

- 实际打包的 QML 在 Qt 6 桌面环境测试了动画、点击、长按、取消、全屏与半屏布局、白色文字、状态恢复和进入投屏后的输入交接。车机使用 Qt 5.1，字体及动画速度可能不同。
- 从两份 VBF 解出的 WinCE ARM 程序分别在上游 Unicorn 模拟环境做了启动、地图开关标记、点击进入与 Home 返回检查。测试替身无法验证实车双屏画面、音频或倒车功能。
- 上游通用测试使用 example/。test_page.py 通过。test_unit.py 和 test_speed.py 有失败项，包括 60 FPS 断言与 WH 的 45 FPS 配置不符，以及仪表模拟器报错。两套测试在未修改 WH 与本版的输出经去除源码目录差异后完全相同。没有改动通用测试或性能阈值。详见[上游测试说明](docs/testing-and-verification.md)。

## 同步 VoCao 上游

`origin` 指向自己的 VOLVO-CarPlay 仓库，`upstream` 指向原作者。另一个工作目录首次克隆后，先运行一次 `git remote add upstream https://github.com/317241647/VoCao-Carplay.git`。本地已有 upstream 时跳过这一步。

在工作区干净时先查看更新，再把选定的改动合并到 dev。

```bash
git fetch upstream main
git switch dev
git pull --ff-only origin dev
git log --oneline HEAD..upstream/main
git diff --stat HEAD...upstream/main
git merge upstream/main
```

遇到冲突时检查 `app/app.conf`、`app/qml/main.qml` 和 `tools/`，保留定制名称、启动页与版本同步规则。用 `git status` 查看冲突，解决后用 `git add` 标记对应文件，再执行 `git merge --continue`。需要取消本次未完成的合并时用 `git merge --abort`。

新安装包要使用车机未安装过的更高版本。按上面的构建步骤更新版本，检查源码和启动页后提交版本变更，执行 `git push origin dev`。验证通过后执行以下命令更新 main。

```bash
git switch main
git pull --ff-only origin main
git merge --ff-only dev
git push origin main
```

## 自动构建

推送 main、dev 或在 [GitHub Actions](https://github.com/zarshallwe/VOLVO-CarPlay/actions/workflows/build-vbf.yml) 手动启动工作流，可生成 VBF 和对应的 SHA256SUMS.txt。构建成功后在运行页面的 Artifacts 区下载，保留 14 天。每次构建使用源码中已有的版本号。工作流不会自动合并上游、递增版本或发布 Release。
