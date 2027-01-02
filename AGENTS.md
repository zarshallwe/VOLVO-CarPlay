# For contributors and coding agents

## VOLVO CarPlay 分支、上游合并与实车验证

`origin` 是车主的 `zarshallwe/VOLVO-CarPlay`，`upstream` 是原作者的 `317241647/VoCao-Carplay`。开始前核对分支、远端和工作区，保留用户未提交的改动。

- **开发与测试**在 `dev` 上进行，个人修改直接提交，可以分多次提交，合并节点留给上游同步。交付测试包时注明源码提交、件号、版本和验证范围。`main` 只允许快进，按下方分类规则接收改动。不得改写 main 的历史或移动既有标签。
- **查看历史**用 `git logmain dev` 或 `git log --first-parent --oneline --decorate dev`。第一父提交展示本项目的演进，完整历史保留原作者分支。克隆后的别名设置见 [README](README.md#同步-vocao-上游)。
- **同步上游**先 `git fetch upstream`，在 `dev` 审阅 `git log --oneline dev..upstream/main` 和 `git diff --stat dev...upstream/main`。无新增提交就停止同步。有新增时从 `dev` 执行 `git merge --no-ff --no-commit upstream/main`。解决冲突、保留定制界面和版本规则，测试并提交，合并标题注明上游版本和主要变更。核对第一父提交是合并前的 dev，第二父提交是审阅过的原作哈希。禁止对上游使用 squash、rebase 或逐条 cherry-pick。不要重复使用迁移时的 `-s ours`，它会忽略上游文件变更。上游历史被改写时先核实差异。
- **实车验证通过后自动处理**。车主明确确认后，根据交付记录核对测试版本和当前 dev 第一父链上的对应提交。若有多个候选无法区分则先确认。核对远端并记录两个旧哈希，执行 `python tools/record_verification.py <测试提交> <VersionName> --title "<功能摘要>" --apply`。脚本备份分支，在已验证范围内按合并节点分隔，压缩连续的个人提交，保留原作者提交及合并关系，把验证记录写入对应提交。后续未验证改动留在 dev。脚本本身只更新本地引用。
- **同步个人仓库**。普通开发和上游合并正常推送 dev。实车验证整理后，核对 main 的文件树与实测快照一致、dev 最终文件树不变、原作提交仍为 dev 祖先。按 [README](README.md#记录实车验证) 原子推送 main 和 dev，仅在整理待测历史需要时对 dev 使用绑定操作前远端哈希的 `--force-with-lease`。远端有新提交时停止并核对，禁止无条件强推。

### 按改动类型同步分支

按改动对车机和交付包的实际影响分类。项目管理改动与车机改动分开提交。

| 改动类型 | 进入 `main` 的条件 |
| --- | --- |
| 项目文档，如 `AGENTS.md`、`README.md` | 核对内容、链接和流程一致性后同步 |
| Git 管理脚本及其测试，如 `tools/record_verification.py`、`tests/test_record_verification.py` | 相关离线测试通过后同步 |
| 车机源码、QML、图标、版本号，以及影响 VBF 内容的构建脚本、依赖或资源 | 车主明确确认对应版本实车验证通过后，按实车流程同步 |

1. 同步前核对远端。用 `git log --first-parent --diff-merges=first-parent --name-status main..dev` 和 `git diff main..dev` 检查整个待同步范围，包含合并节点引入的改动。若夹有未验证的车机改动或无法确定对 VBF 的影响，先保留在 `dev`，不得仅因最后一次提交是文档就推进 `main`。
2. 若全部属于已检查的项目管理改动，确认 `main` 位于 `dev` 第一父链后，在干净工作区执行 `git switch main`、`git merge --ff-only dev`、`git switch dev` 和 `git push --atomic --no-follow-tags origin main dev`。核对本地及远端两条分支指向同一提交。遇到分叉或远端变化时停止核对，不强推。
3. 纯管理同步无需车主实车确认，不运行实车验证记录脚本，不递增版本、不打标签、不发布 Release、不清理交付包。普通推送仍可触发离线构建。此时 `main` 可领先稳定版标签，追溯实车版本时以对应验证提交和发布标签为准。

### 实车通过后自动发布与清理

车主明确确认某一版本实车验证通过，即授权 Codex 在同一次任务中完成上述提交整理、分支同步、正式发布和本地清理，无需再次确认。车主另有指示时按其指示执行。普通推送、离线测试、GitHub Actions 构建成功和模拟验证都不触发发布。

1. **核对交付包**。交付测试版时记录稳定版候选和对应恢复包各自的提交、件号、VersionName、SHA256 及回退目标。发布时核对原始文件和 VBF 内部信息。恢复包应使用约定的回退功能源码和更高且未用过的编号。以 XM · V91 为例，对应 XN · V92 恢复到 XL 的手动进入逻辑。优先使用原交付文件。若需复编，在隔离目录使用原工具链和原 PE 链接时间戳，要求两个 VBF 与交付摘要分别一致。
2. **定位已验证提交**。确认远端分支与同步结果一致。在 `main` 第一父链上找到对应版本的 `Vehicle-Verified` 记录，核对该提交的版本和文件树与实测快照相符。在该验证提交上创建附注标签 `v<VersionName>`，例如 `v1.0.4-XM-V91`，仅向 `origin` 推送本次标签。保留既有标签，包括指向整理前构建的 `v1.0.4-WN-V80`。重试时从已完成步骤继续，相同版本不重复整理或发布。已有标签指向不同提交或已发布附件不符时停止并报告，不覆盖。
3. **发布 GitHub Release**。在个人仓库创建草稿，附稳定版 VBF、对应恢复 VBF、含中文说明的稳定版安装 ZIP、恢复包对应源码 ZIP 和覆盖上述附件的 `SHA256SUMS.txt`。稳定版源码由标签提供。说明功能变化、两个件号、回退目标、安装注意事项、验证范围和已知问题。核对 ZIP 内说明，只把实际通过实车验证的包标为已验证。优先用已授权的 GitHub CLI 或 API，必要时使用一次性 GitHub Actions 发布分支，避免改动 main 和 dev。预编译包不得提交进 Git。
4. **回读校验**。下载草稿附件，对照上传文件与校验清单，确认安装 ZIP 内 VBF 和实测包一致后发布为最新正式版。再从正式 Release 下载全部附件，核对标签目标、发布状态、文件清单、SHA256 和 ZIP 完整性，逐字节比对两个 VBF 与原交付文件。发布或校验失败、恢复包不明确、文件缺失时保留原交付目录和构建产物，报告阻塞原因。修复后再继续。
5. **校验成功后清理**。先确认仓库根目录和下列路径，保留用户文件，不跟随符号链接。清理后复查两个 VBF 的 SHA256、Git 工作区和远端分支，向车主提供 Release 链接、标签、提交、保留文件和清理结果。
   - 仓库同级的 `../delivery/` 只保留最新稳定版和对应恢复包各一个 VBF，分目录存放。按核对过的路径移除旧版安装包、其他恢复包、源码归档、压缩包、预览、日志和校验资料。后续待测包及其交付记录单独暂存到 `delivery` 之外，避免清理时误删。
   - 按约定清理 `build/`、`ihu/__pycache__/`、`app/build/` 中除 `release/` 外的构建产物，以及已核实重复的交付 ZIP。保留 `app/build/release/`、`.git/verification-backups/`、源码、审查报告和历史 Release。不要整目录删除 `delivery` 或使用全仓库清理命令。
   - 移除本次创建的临时构建目录。若使用一次性发布分支，确认其仍指向本次提交后再删除该临时分支。

## Engineering principles

**Performance and correctness cannot be compromised.** Not for a feature, a deadline or shorter code, and not one for the other. A change that cannot
have both does not go in.

This engine runs on an old ARM chip in a car, beside the car's own programs, and writes into the memory of one of them. A mistake can take
down the head unit. Wasted work shows as stutter.

## Correct

- **Show the bug first.** A fix comes with a test that fails without it, for the reason you give.
- **Say how you know.** For a place in one of the unit's programs, name the file, its checksum and the address, and read the code there. Do not guess.
- **Write only to what you have checked.** With an unknown build, or a value that is not as expected, change nothing and say so in the log.
- **Think of the worst moment:** the iPhone unplugged, the camera coming on, `DiPO.exe` ending, the app closing, halfway through your change.
- **Do not call it tested in a car if it was not.** The emulator only knows what we taught it.

## Fast

- **Do less.** No walk, read, copy or wake that is repeated while nothing has changed. The work must not grow with how long the app runs or how often an
  iPhone connects.
- **Then make it cheap on the chip:** few passes over memory, few calls into the system, NEON where data really has to be moved.
- **Never raise `tests/speed.json` to get a change in.** Take the cost out. If some has to stay, show the numbers and let the maintainer decide
  before `--accept` is run. Running it to note *less* work is welcome.
- **The speed check counts work, it does not time it.** Claims about real speed need the times in a log from a car.

## Before you push

Run `python build.py`, `python tests/test_speed.py`, and the stories in `tests/test_unit.py` that belong to your change.
The [VBF workflow](.github/workflows/build-vbf.yml) checks the custom app, reads back the package and tests the startup page.
Keep one change per commit. Describe the reason, evidence and remaining test gaps in the commit message.

## VOLVO CarPlay fork rules

- **Custom app source lives in `app/`.** Preserve the `VOLVO CarPlay` name, launcher icon (`app/icon.png`), S60 artwork
  (`app/qml/s60.png`, `app/qml/lamps.png`) and long-press map switch when syncing upstream.
  Do not copy Volvo badges from the private CarPlay Ultra edition into `app/`.
- **Two-letter `sw_version` and in-code version strings move together.** Sensus skips a VBF whose `part + sw_version` it already installed.
  Update `app/app.conf` (`Version`, `VersionName`, `ViewProcess`), `app/qml/main.qml` (`appVersion`, `verText.text`) and the two-letter build
  suffix together. Prefer `python tools/build_group.py --suffix XX` (and `--num N` when incrementing). `python tools/verify_repo.py` checks consistency.
- **Upstream WH-V75 baseline compatibility:** verified on DiPO.exe `4971FD1F` (IHU 3.2). `0F5D5C05` has `places.ui = 0` here and disables cluster map
  deliberately. Cluster map also requires a phone eligible for the app's CarPlay cluster scene (AMap native cluster: iPhone 12+ and iOS 17.4+;
  iPhone 11 only shows a location/balloon view).
- **Scope discipline.** Steering play/pause fixes must not touch the physical Home latch (`shell.cpp` `homeLeft` / `fullTries`), and native dark
  cluster card work must not force the map basemap into night mode. Never mix Apple Maps evidence, AMap evidence, iAP2 RGI metadata and 111 video.
- **License boundary.** This repository's C core is GPLv2 (see `LICENSE` and `NOTICE.txt`); FFmpeg is LGPLv2.1+; OpenIHU is MIT. U10
  (klusekP/SensusCarPlay-Source) is GPLv3-or-later: do not paste U10 source files into `core/` or `app/`. Research notes describe protocol facts
  and reference upstream URLs/revisions only. Prebuilt release packages are attached to GitHub Releases, never committed to git history.
