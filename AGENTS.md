# For contributors and coding agents

## VOLVO CarPlay 线性历史和实车验证

`origin` 是车主的 `zarshallwe/VOLVO-CarPlay`，`upstream` 是原作者的 `317241647/VoCao-Carplay`。开始前核对分支、远端和工作区，保留用户未提交的改动。

- **开发与测试**在 `dev` 上进行。允许多个开发提交，禁止用合并提交串接正常开发。测试包应注明源码提交、件号、版本和验证范围。`main` 仅推进到车主确认实车通过的快照。
- **同步上游**先 `git fetch upstream`。以最近的 `Upstream-Commit` 记录为基准，核对新增的原作提交，按顺序将增量重放到 `dev`。保留原作者、原主题、原始日期和定制界面，每个原作提交在提交信息末尾单独写一行 `Upstream-Commit: <原作完整哈希>`。已同步的上游提交不得重复引入。详见 [README](README.md#同步-vocao-上游)。
- **车主明确确认实车验证通过时自动执行**。根据交付记录核对版本与实际测试的提交。有多个候选且无法区分时先确认。核对本地和远端分支，使用 `python tools/record_verification.py <测试提交> <VersionName> --title "<功能摘要>" --apply`。脚本备份旧引用，按上游提交划分批次，将每批连续个人修改和验证记录压成一个提交，把 `main` 推进到已验证的树，并逐个保留之后未验证的 `dev` 快照。只验证上游更新时保留该上游提交的独立位置。无需再为记录验证结果增加提交。
- **同步两分支**。执行前记录并核对 `origin/main` 和 `origin/dev` 的完整哈希。验证后比对两条分支的文件树，使用 `git push --atomic --no-follow-tags`，对 `dev` 使用绑定旧远端哈希的 `--force-with-lease=refs/heads/dev:<旧哈希>`，同时推送 `main` 和 `dev`。正常情况下 `main` 只快进。遇到远端新提交先核对，禁止无条件强推。
- **正式发布**需要车主另行要求。只为已验证的快照建标签和 GitHub Release，附 VBF 与 SHA256。保留既有标签的原始指向。

推送 `dev` 或 `main` 都会触发 GitHub Actions 离线构建。构建成功不代表实车验证。历史标签 `v1.0.4-WN-V80` 保留整理前的构建提交。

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
