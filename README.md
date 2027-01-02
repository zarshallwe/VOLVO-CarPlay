# VOLVO CarPlay

沃尔沃 Sensus IHU 3.2 的个人有线 CarPlay 定制版。基于 [VoCao Carplay XL · V90](https://github.com/317241647/VoCao-Carplay/tree/v1.0.4-XL-V90-group)，上游提交 `57c2f0f`。当前构建为 **XM · V91 测试版**。保留 `183d9d4` 的 VOLVO CarPlay 界面、S60 轮廓、车灯动画及长按地图开关。

这是非官方软件，实车验证状态以 main 的验证记录为准。安装可能造成显示异常、重启或车机损坏。其他 IHU、固件和应用组合的兼容性未知。上游的实车结果仅适用于上游。请保留许可证和原作者署名，详见 [NOTICE](app/NOTICE.txt)、[上游项目说明](README.upstream.md) 和 [许可证](LICENSE)。

## 使用

- 应用列表显示 VOLVO CarPlay。打开后 S60 轮廓、前后灯、标题和版本号依次渐亮，约 1.2 秒后静止。动画期间即可点击。
- 窗口可见时，手机连接就绪后自动请求全屏，不等待动画结束。按 Home 后同一次连接不再主动拉回。轻点半屏或由车机展开磁贴即可重新进入。长按车身 1.5 秒切换仪表地图，松手不会请求全屏。白色提示显示 1.5 秒，然后恢复下方的白色版本号。
- 开关提示仅反映所选状态。手机、车机版本和仪表配置仍决定能否显示导航。重新启动应用会请求开启仪表地图。
- 应用 ID 保持 `0x000000B9`，会覆盖相同 ID 的应用。已合入上游方向盘播放/暂停及仪表地图布局更新。此前偶发的仪表退回问题没有专项修复，仍需实车验证。上游改动见[更新记录](CHANGELOG.md)。

## 测试与回退顺序

| 件号 | 版本 | 功能 |
|---|---|---|
| `31667039XL` | XL · V90 | VBF1，点击 Logo 投屏，与上游 XL 同号 |
| `31667039XM` | XM · V91 | VBF2，在 VBF1 上叠加 `329ac18` 的 A1 自动进入 |
| `31667039XN` | XN · V92 | 仅在需要恢复 VBF1 时使用，保留 XL 核心，移除 A1 |
| `31667039XO` | XO · V93 | 仅在需要恢复 `183d9d4` 时使用，恢复 WN 的界面及 WH 核心 |

正常测试按 XL → XM 进行。若要从 XM 分步回退，按 XN → XO 进行。XL 也可直接回退至 XO。回退后要重新尝试新功能，请用更高且未使用的编号重编。不要把四个包依次当作更新安装。

1. 先核对 SHA256。安装过原版 XL 的车辆可能跳过同号定制包。不要仅修改文件名。
2. 按[上游安装说明](docs/build-install-rollback.md)操作。停车，保持稳定供电，拔掉手机。一次只把所选的一个 VBF 放入可识别的 FAT32 U 盘根目录，按车机更新提示操作。更新期间不要断电或拔盘。
3. 完成后按车机提示重启，移除 U 盘。停车检查应用名称、版本以及原车界面、倒车影像、电话等功能。若出现黑屏、重启或重要画面异常，请停用并寻求专业协助。

## 构建与测试

使用 Python 3.12 虚拟环境。在**对应功能版本**的源码目录中执行下列命令。

```bash
python -m pip install ziglang==0.17.1 pillow==13.0.0 unicorn==2.1.4 PySide6-Essentials==6.12.1
python tools/verify_repo.py
python tools/build_group.py --release
python tests/test_volvo_page.py
python ihu/vbf.py info app/build/usb/*.vbf
for story in volvo volvo_new volvo_boot volvo_wait volvo_busy; do
    python tests/test_unit.py "$story" || exit 1
done
```

`--release` 在本地生成安装包和校验文件，不会发布到 GitHub。版本同步用 `--suffix XX --num N`。编译器写入 PE 时间戳，重编文件摘要可能变化。修改编号不会自动改变功能，恢复包必须从对应的源码构建。

## 验证范围

VBF1 的核心与窗口源码同上游 XL。基于同一工具链跑上游和 VBF1 的 `example/` 全量 242 个场景，排除工作目录差异后输出相同，其中 85 个场景未通过，性能测试有 13 个超限项。未放宽测试阈值。定制 App 单独检查打包回读、QML 和 ARM 窗口行为。模拟器不能代替车机按键、倒车影像和实际导航的实车验收。

## 同步 VoCao 上游

个人仓库使用 `origin`，原作者仓库使用 `upstream`。首次克隆后可执行 `git remote add upstream https://github.com/317241647/VoCao-Carplay.git`。在干净的工作区操作。

```bash
git fetch origin
git switch dev
git merge --ff-only origin/dev
git fetch upstream
base=$(git log -1 --format='%(trailers:key=Upstream-Commit,valueonly)' --grep='^Upstream-Commit: ' dev)
if [ -z "$base" ]; then base=$(git rev-list --max-parents=0 dev); fi
git merge-base --is-ancestor "$base" upstream/main && git log --reverse --oneline "$base"..upstream/main
```

确认基准有效后，按时间顺序审阅并用 `git cherry-pick` 重放新增的原作者提交。保留 VOLVO CarPlay 的定制内容。为每个重放提交执行 `git commit --amend --no-edit --trailer "Upstream-Commit: $original"`，其中 `original` 是该条上游提交的完整哈希。上游历史分叉或有合并提交时，先人工核对差异再处理。重放后新提交的父节点不同，用该记录定位原作。

## 记录实车验证

平时在 dev 保留开发过程。车主明确确认某个交付版本实车通过后，Codex 按 [流程约定](AGENTS.md) 核对版本和提交、整理历史并同步两个分支。每批连续的个人改动压缩为一个提交，原作者的更新独立保留。main 只包含已经确认的版本，之后的待测改动仍在 dev。

本地工具默认预览。确认测试的是对应源码后，追加 `--apply` 更新两个本地引用。执行前先核对并保存远端两个旧哈希，用于推送时的并发保护。

```bash
python tools/record_verification.py "$tested" "$version" --title "$summary"
```

`tested` 为实际测试的提交，`version` 为该版本 app.conf 中的 VersionName，`summary` 为本批个人改动的摘要。工具在 Git 公共目录的 `verification-backups/` 下保存备份。用 `git log main --grep='^Vehicle-Verified: '` 查看验证记录。GitHub Release 另行发布。

## 自动构建

推送 main、dev 或在 [GitHub Actions](https://github.com/zarshallwe/VOLVO-CarPlay/actions/workflows/build-vbf.yml) 手动启动工作流，可生成 VBF 和对应的 SHA256SUMS.txt。构建成功后在运行页面的 Artifacts 区下载，保留 14 天。每次构建使用源码中已有的版本号。工作流不会自动合并上游、递增版本或发布 Release。
