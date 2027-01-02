# VOLVO CarPlay

沃尔沃 Sensus IHU 3.2 的个人有线 CarPlay 定制版。基于 [VoCao Carplay XL · V90](https://github.com/317241647/VoCao-Carplay/tree/v1.0.4-XL-V90-group)，上游提交 `57c2f0f`。当前稳定版 [XM · V91](https://github.com/zarshallwe/VOLVO-CarPlay/releases/tag/v1.0.4-XM-V91) 已通过车主实车验证。保留 `183d9d4` 的 VOLVO CarPlay 界面、S60 轮廓、车灯动画及长按地图开关。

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

`origin` 指向个人仓库，`upstream` 指向原作者仓库。新克隆的仓库需要单独配置远端和本地别名。已有同名远端时先用 `git remote -v` 核对。

```bash
git remote add upstream https://github.com/317241647/VoCao-Carplay.git
git config --local alias.logmain 'log --first-parent --oneline --decorate'
git logmain origin/dev
```

`git logmain` 默认显示当前分支的第一父提交。上游每次合并显示一条记录。要查看原作者的全部提交和分叉，用 `git log --graph --oneline dev`。GitHub 默认列表也可能显示原作提交。

在工作区干净时更新 dev，审阅还未合入的上游提交和改动。

```bash
git fetch origin
git switch dev
git merge --ff-only origin/dev
git fetch upstream
git log --oneline dev..upstream/main
git diff --stat dev...upstream/main
```

若没有新提交，无需合并。确认上游历史正常且需要同步时，从 dev 执行以下命令。

```bash
git merge --no-ff --no-commit upstream/main
```

解决冲突时保留 S60 启动页、图标、交互和版本同步规则。检查暂存差异并完成构建测试后，执行 `git commit`，在标题中注明上游版本和主要变更。用 `git show -s --format='%P' HEAD` 检查两个父提交，确认合并前的 dev 在前、上游原始提交在后，然后 `git push origin dev`。取消未完成的合并可用 `git merge --abort`。

XL · V90 的原始提交 `57c2f0f` 已在迁移时接入历史，旧的 `Upstream-Commit` 仅用于追溯。此后 Git 直接根据祖先关系识别增量。不要在日常同步中使用忽略上游文件的 `-s ours` 策略。

## 分支同步规则

开发在 `dev` 上进行。若 `main..dev` 全部是项目文档或 Git 管理工具的改动，完成文档检查和相关离线测试后即可快进 `main`，同步两条分支。此操作不触发正式发布，`main` 可以领先最新稳定版标签。车机功能、版本号和影响 VBF 内容的构建改动须等车主确认实车通过后再同步。详见 [分类约定](AGENTS.md#按改动类型同步分支)。

## 记录实车验证

车主明确确认后，Codex 按 [流程约定](AGENTS.md) 自动整理并同步。先检查 `git logmain dev`，用实际测试的第一父链提交的完整哈希作为 `tested`，对应 app.conf 的 VersionName 作为 `version`，个人改动摘要作为 `summary`。每个合并节点会保留原作者一侧的提交，只有已验证范围内连续的个人提交会被压缩。main 只快进，后续未验证工作仍在 dev。

```bash
git fetch origin
old_main=$(git rev-parse origin/main)
old_dev=$(git rev-parse origin/dev)
git rev-list --left-right --count main...origin/main
git rev-list --left-right --count dev...origin/dev
python tools/record_verification.py "$tested" "$version" --title "$summary"
```

上面的脚本命令仅预览。先核对本地与远端同步、版本及预览结果，再执行下列操作。备份保存在 Git 公共目录的 `verification-backups/` 中。

```bash
python tools/record_verification.py "$tested" "$version" --title "$summary" --apply
git diff --exit-code "$tested" main
git diff --exit-code "$old_dev" dev
git merge-base --is-ancestor "$old_main" main
git logmain dev
```

确认检查通过且合并关系完整后，原子推送两条分支。保留操作前的 `old_dev`，远端有新提交时不要覆盖。

```bash
git push --atomic --no-follow-tags --force-with-lease="refs/heads/dev:$old_dev" origin main dev
```

用 `git log --first-parent main --grep='^Vehicle-Verified: '` 查看验证记录。

## 正式发布与清理

车主确认实车通过后，Codex 按 [AGENTS.md](AGENTS.md#实车通过后自动发布与清理) 在同步分支后自动为已验证的 main 提交打标签并发布 [GitHub Release](https://github.com/zarshallwe/VOLVO-CarPlay/releases/latest)。发布内容包括稳定版、恢复包、安装说明、对应源码和 SHA256 校验清单。

正式附件下载回读并核验通过后，Codex 清理构建缓存和重复归档，仓库同级的 `delivery/` 只保留最新稳定版及对应恢复包两个 VBF。发布或校验失败时保留本地交付文件。单独运行 `tools/record_verification.py` 只处理本地 Git 记录。

## 自动构建

推送 main、dev 或在 [GitHub Actions](https://github.com/zarshallwe/VOLVO-CarPlay/actions/workflows/build-vbf.yml) 手动启动工作流，可生成 VBF 和对应的 SHA256SUMS.txt。构建成功后在运行页面的 Artifacts 区下载，保留 14 天。每次构建使用源码中已有的版本号。工作流不会自动合并上游、递增版本或发布 Release。
