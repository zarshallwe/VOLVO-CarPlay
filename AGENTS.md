# For contributors and coding agents

## VOLVO CarPlay 分支、上游合并与实车验证

`origin` 是车主的 `zarshallwe/VOLVO-CarPlay`，`upstream` 是原作者的 `317241647/VoCao-Carplay`。开始前核对分支、远端和工作区，保留用户未提交的改动。

- **开发与测试**在 `dev` 上进行，个人修改直接提交，可以分多次提交，合并节点留给上游同步。交付测试包时注明源码提交、件号、版本和验证范围。`main` 只快进到车主明确确认实车通过的快照。不得改写 main 的历史或移动既有标签。
- **查看历史**用 `git logmain dev` 或 `git log --first-parent --oneline --decorate dev`。第一父提交展示本项目的演进，完整历史保留原作者分支。克隆后的别名设置见 [README](README.md#同步-vocao-上游)。
- **同步上游**先 `git fetch upstream`，在 `dev` 审阅 `git log --oneline dev..upstream/main` 和 `git diff --stat dev...upstream/main`。无新增提交就停止同步。有新增时从 `dev` 执行 `git merge --no-ff --no-commit upstream/main`。解决冲突、保留定制界面和版本规则，测试并提交，合并标题注明上游版本和主要变更。核对第一父提交是合并前的 dev，第二父提交是审阅过的原作哈希。禁止对上游使用 squash、rebase 或逐条 cherry-pick。不要重复使用迁移时的 `-s ours`，它会忽略上游文件变更。上游历史被改写时先核实差异。
- **实车验证通过后自动处理**。车主明确确认后，根据交付记录核对测试版本和当前 dev 第一父链上的对应提交。若有多个候选无法区分则先确认。核对远端并记录两个旧哈希，执行 `python tools/record_verification.py <测试提交> <VersionName> --title "<功能摘要>" --apply`。脚本备份分支，在已验证范围内按合并节点分隔，压缩连续的个人提交，保留原作者提交及合并关系，把验证记录写入对应提交。后续未验证改动留在 dev。脚本本身只更新本地引用。
- **同步个人仓库**。核对 main 的文件树与实测快照一致、dev 最终文件树不变、原作提交仍为 dev 祖先。普通开发和上游合并正常推送 dev。实车验证后按 [README](README.md#记录实车验证) 原子推送 main 和 dev，仅在整理待测历史需要时对 dev 使用绑定操作前远端哈希的 `--force-with-lease`。远端有新提交时停止并核对，禁止无条件强推。
- **正式发布**需车主另行要求。仅为已验证的版本建标签并发布 GitHub Release，附 VBF 和 SHA256。推送 dev 或 main 会触发 GitHub Actions，构建成功只代表离线检查通过。历史标签 `v1.0.4-WN-V80` 保留整理前的构建提交。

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
