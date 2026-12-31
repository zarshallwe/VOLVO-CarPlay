# For contributors and coding agents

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

`python build.py`, `python tests/test_speed.py`, and the stories in `tests/test_unit.py` that belong to your change. GitHub runs all of them. One
change for each commit; its message says what was wrong, how it was shown, and what has not been tried.

## VoCao Carplay (group-edition fork) rules

- **Group edition source lives in `app/`.** Brand strings: application name `VoCao Carplay`, store icon JL (`app/icon.png`), logo `VoCao`
  (`app/qml/vocao_logo.png`). Do not copy Volvo badges from the private CarPlay Ultra edition into `app/`.
- **Two-letter `sw_version` and in-code version strings move together.** Sensus skips a VBF whose `part + sw_version` it already installed.
  Update `app/app.conf` (`Version`, `VersionName`, `ViewProcess`), `app/qml/main.qml` (`appVersion`, `verText.text`) and the two-letter build
  suffix together. Prefer `python tools/build_group.py --suffix XX` (and `--num N` when incrementing). `python tools/verify_repo.py` checks consistency.
- **Baseline compatibility of `main`:** verified on DiPO.exe `4971FD1F` (IHU 3.2). `0F5D5C05` has `places.ui = 0` here and disables cluster map
  deliberately. Cluster map also requires a phone eligible for the app's CarPlay cluster scene (AMap native cluster: iPhone 12+ and iOS 17.4+;
  iPhone 11 only shows a location/balloon view).
- **Scope discipline.** Steering play/pause fixes must not touch the physical Home latch (`shell.cpp` `homeLeft` / `fullTries`), and native dark
  cluster card work must not force the map basemap into night mode. Never mix Apple Maps evidence, AMap evidence, iAP2 RGI metadata and 111 video.
- **License boundary.** This repository's C core is GPLv2 (see `LICENSE` and `NOTICE.txt`); FFmpeg is LGPLv2.1+; OpenIHU is MIT. U10
  (klusekP/SensusCarPlay-Source) is GPLv3-or-later: do not paste U10 source files into `core/` or `app/`. Research notes describe protocol facts
  and reference upstream URLs/revisions only. Prebuilt release packages are attached to GitHub Releases, never committed to git history.
