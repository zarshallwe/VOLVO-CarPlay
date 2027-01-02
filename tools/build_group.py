#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the group-edition VBF and verify it by unpacking/checking it in memory.

Why this script exists (real trap from this project):
Sensus skips a VBF when its `sw_part_number` (8 digits + two letters) has already been installed on the car.
Changing ONLY the filename or ONLY the zip name leaves `app.conf` and the QML corner label stale, so the car both
skips the package or shows the wrong version on screen. This script keeps all version strings in sync, runs
`build.py --app app usb <XX> 31667039`, then checks every byte of the produced VBF against the built package.

Usage (from repo root):
    python tools/build_group.py                            # build current suffix after consistency check
    python tools/build_group.py --suffix XL --num 90       # bump to XL-V90 everywhere, then build + verify
    python tools/build_group.py --suffix XL --num 90 --release
        # additionally stage release deliverables under app/build/release/:
        #   31667039<XX>.vbf
        #   VoCaoCarplay_<XX>-V<num>_group_install_bundle.zip  (VBF + VBF_SHA256.txt + Chinese guides)
        #   SHA256SUMS.txt

The `--release` bundle is what gets uploaded to GitHub Releases (prebuilt VBF never goes into git history).
Requires ziglang==0.17.1 and pillow (`pip install ziglang==0.17.1 pillow`).
"""
import argparse
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

INSTALL_GUIDE_TXT = """VoCao Carplay {suffix}/V{num} 群友版 — 安装与回滚必读
==============================================================

软件名：VoCao Carplay（包内主程序 VoCaoCarplay{suffix}.exe，商店图标 JL，车标 VoCao）
刷机文件：31667039{suffix}.vbf（VBF 外层件号 31667039，版本字母 {suffix}）

【最重要：U 盘与连接方式】
1. U 盘格式为 FAT32，U 盘【根目录】只放 31667039{suffix}.vbf 这一个 .vbf 文件。
   - 把 U 盘根目录里其它旧 .vbf 文件移到别处（不要改名伪装），Mac 产生的 ._ 开头文件也清掉。
   - 根目录放多个旧 VBF 或放错位置，车机可能提示“文件无法读取”或“已安装更新版本”。
2. 刷写安装时：拔掉 iPhone 数据线，【只插 U 盘】，按车机正常软件更新路径安装。
   不要在 CarPlay 正在连接手机的状态下插 U 盘刷包（会报 CarPlay 错误或导致异常）。
3. 平时正常使用：拔掉 U 盘，只连 iPhone 数据线（纯有线 CarPlay）。

【版本字母规则（必须看）】
- 车机按零件号 31667039 记录已安装过的最高两位字母，字母不重装。
- 本包字母为 {suffix}。若车上已装过比 {suffix} 更高的字母（例如你自己后续打过更新字母的包），车机会拒绝安装。
  这时请用本仓库源码以更高字母重新打包：
      python tools/build_group.py --suffix <更高两位字母> --num {next_num}
- 两位字母顺序按字典序递增（WH < ... < WV < WW < WX < WY < WZ < XA ...）。不要用 ZZ（会顶死后续升级）。

【装车后必要条件（高德仪表地图）】
1. 车机设置打开：设置 → 我的车 → 显示 → 驾驶员显示屏信息 → 显示地图。
2. 高德原生 CarPlay 仪表场景要求 iPhone 12 及以上、iOS 17.4 及以上、高德 App 最新版。
   iPhone 11 即使能连 CarPlay 也只会显示位置图（蓝水滴），不是车机包故障。
3. 兼容车机固件：本包仅面向 DiPO.exe 构建指纹 0x4971FD1F（IHU 3.2）。不支持把仪表地图用于 IHU 3.0 或 0F5D5C05。
4. 进入 CarPlay：点启动页的 VoCao Logo 进入全屏 CarPlay；物理 Home 键退出后不会自动拉回（保留原厂 Home 语义）。
5. 若之前版本残留过左下“仪表地图开关”的关闭状态：在群友版启动页左下角小圆图标点一下开启即可（默认开启）。

【回滚方法】
- 车机异常时先按物理 Home 回桌面，必要时按原厂方式重启 IHU。
- 回滚同样不能把已经装过的旧字母 VBF 直接刷回去（车机会判重跳过）。
  请使用保留的稳定源码副本以更高两位字母重新打包后安装。

【开源免费与免责声明】
本软件为开源免费个人兴趣作品，仅供学习交流，严禁任何商家打包收费转卖。
本作品与沃尔沃汽车公司无关。车机刷写、安装及行车使用过程中的全部风险由使用者自行承担。
请先确认手上已有可用的稳定回滚包再刷机。
"""

RELEASE_NOTES_TXT = """VoCao Carplay {suffix}/V{num} 群友版更新说明
========================================

1. 版本定位
   - 群友版 VoCao Carplay {suffix}/V{num}：核心代码基线 = 作者自用版 V89（WV/V89），App 层为群友品牌 VoCao Carplay。
   - 相对上一个群友 Release WH/V75：纳入 V82–V89 的核心改动（方向盘播放/暂停双路径修复、仪表 safeArea 与物理尺寸微调、/info initialURL）
     以及新的 tools/build_group.py --release 发布打包流程（本压缩包即由该流程生成）。
   - 本群友包 core/ 与自用版 V89 逐文件同哈希，app/shell.cpp 仅注释差异（机器码同源）。

2. 核心修复：方向盘“播放/暂停”间歇失灵（最终 V89 双路径方案）
   - FDB 原生按键通道（DiPO UserInput::notifyKeyEvent，VA 0x37828）100% 透传原厂 key_orig：不拦截、不吞键，Next/Prev/Siri 等按键完全不变；
   - App 窗口 Qt eventFilter 只处理媒体键 Play 0x01000080 / Pause 0x01000085 / TogglePlayPause 0x01000086：
     忽略 autoRepeat，KeyPress 生效一次，孤立 KeyRelease 也生效一次，其余键一律原样放行；
   - Qt 线程只非阻塞递增 DiPO 内存里的邮箱计数（key_qt_seq）；DiPO 进程内常驻 worker 线程（5ms 轮询）经 DipoClient 原生
     dipo_notify_ui_button_state（RVA 0x72F44）发出 button=4 的按下/松开一对（中间间隔 40ms）；
   - 去重与保护：FDB 路径刚发过 300ms 内丢弃 Qt 重复；Qt 连发 120ms 防抖；DipoClient 会话门禁不满足时安全丢弃；
     发送失败自动重试（down 5 次 / up 20 次，每次间隔 10ms）；
   - 离线验证：25 项机器码/闭环/VBF 校验全部通过（含 200 次闭环按压、5 小时+ 模拟无衰减）。
     如实说明：该结果来自离线机器码与 Unicorn 闭环验证，刷机前请确保已有可用的回滚方案。

3. 相对 WH/V75 的仪表地图参数变化（V84→V89）
   - 仪表 111 流请求 960×720 @ 30fps，物理尺寸 210×158 mm（WH 为 165×124 mm），display.c 仍按 3×3→2×2 缩回 640×480 满铺无黑边；
   - safeArea = {{258, 54, 444, 570}}（WH 为 {{252, 54, 456, 560}}），换算到 640×480 仪表层为 x=172..468、y=36..416；
   - /info 的仪表屏幕字典新增 initialURL = 与 showUI 相同的仪表地图 URL；
   - 原生深色转向卡（/info nightMode + 首帧 setNightMode，仅仪表 UUID）、底图自动日夜、首帧 UI 最多重发 3 次：与 WH 相同。

4. 打包与发布流程（本仓库 tools/build_group.py）
   - python tools/build_group.py --suffix <XX> --num <N>：一次同步 app.conf（ViewProcess / Version / VersionName / PartNumber=31667039XX）
     与 app/qml/main.qml（appVersion / verText），再调用 build.py 编译打包；
   - 构建后自动校验：VBF 头 sw_part_number/sw_version、VBF check()、解包与 build/pkg 逐字节比对、EXE 品牌与 PE 导入审计、
     Manifest（VoCao Carplay / ViewProcessName / BuildVersion / 无 ServiceProcessName）、QML 免责声明、JL 图标与 vocao_logo；
   - 加 --release 后在 app/build/release/ 生成：
       31667039<XX>.vbf
       VoCaoCarplay_<XX>-V<N>_group_install_bundle.zip（含 VBF、VBF_SHA256.txt、安装与回滚必读.txt、本更新说明）
       SHA256SUMS.txt

5. 品牌与许可证边界
   - 包内只有群友品牌：VoCao Carplay、JL 商店图标、VoCao 车标、开源免费与风险免责声明；不含沃尔沃车标 brand_logo.png，不含自用版界面或自用版安装包。
   - 核心代码按 GPLv2 发布；许可证与上游来源见仓库 LICENSE / NOTICE.txt / docs/。

6. 详细文档
   - GitHub 仓库 docs/（version-history.md、steering-media-keys.md、build-install-rollback.md、cluster-map-and-cards.md、testing-and-verification.md）
     与根目录 CHANGELOG.md。
"""


def read_conf(path):
    d = {}
    for line in open(path, encoding="utf-8"):
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            d[k.strip()] = v.strip()
    return d


def write_conf(path, conf_text, updates):
    out = []
    seen = set()
    for line in conf_text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k = line.split("=", 1)[0].strip()
            if k in updates:
                out.append(f"{k:<15}= {updates[k]}")
                seen.add(k)
                continue
        out.append(line)
    for k, v in updates.items():
        if k not in seen:
            out.append(f"{k:<15}= {v}")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")


def load_vbf_module():
    spec = importlib.util.spec_from_file_location("ihu_vbf", os.path.join(ROOT, "ihu", "vbf.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def stage_release(conf, unpacked_pkg, vbf_data, suffix, num, version_name):
    rel_dir = os.path.join(ROOT, "app", "build", "release")
    if os.path.isdir(rel_dir):
        shutil.rmtree(rel_dir)
    os.makedirs(rel_dir, exist_ok=True)

    vbf_name = f"31667039{suffix}.vbf"
    vbf_out = os.path.join(rel_dir, vbf_name)
    with open(vbf_out, "wb") as f:
        f.write(vbf_data)

    fmt = {"suffix": suffix, "num": num, "next_num": int(num) + 1, "version_name": version_name}
    guide = INSTALL_GUIDE_TXT.format(**fmt).encode("utf-8-sig")
    notes = RELEASE_NOTES_TXT.format(**fmt).encode("utf-8-sig")
    vbf_sha_txt = (f"{sha256(vbf_data)}  {vbf_name}\n").encode("utf-8")

    bundle_name = f"VoCaoCarplay_{suffix}-V{num}_group_install_bundle.zip"
    bundle_path = os.path.join(rel_dir, bundle_name)
    with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.writestr(vbf_name, vbf_data)
        zf.writestr("VBF_SHA256.txt", vbf_sha_txt)
        zf.writestr("安装与回滚必读.txt", guide)
        zf.writestr("更新说明.txt", notes)

    with zipfile.ZipFile(bundle_path) as zf:
        assert zf.testzip() is None, "bundle zip CRC failed"
        assert zf.read(vbf_name) == vbf_data, "bundle zip VBF bytes mismatch"
        expected_entries = sorted([vbf_name, "VBF_SHA256.txt", "安装与回滚必读.txt", "更新说明.txt"])
        assert sorted(zf.namelist()) == expected_entries, f"unexpected bundle entries: {zf.namelist()}"

    sums = f"{sha256(vbf_data)}  {vbf_name}\n{sha256(open(bundle_path, 'rb').read())}  {bundle_name}\n"
    sums_path = os.path.join(rel_dir, "SHA256SUMS.txt")
    with open(sums_path, "w", encoding="ascii", newline="\n") as f:
        f.write(sums)

    for line in open(sums_path, encoding="ascii").read().splitlines():
        want, name = line.split("  ", 1)
        actual = sha256(open(os.path.join(rel_dir, name), "rb").read())
        assert want == actual, f"SHA256SUMS mismatch for {name}"

    print(f"[release] staged in {rel_dir}:")
    for name in sorted(os.listdir(rel_dir)):
        print(f"    {name}")
    print("[release] SHA256SUMS.txt:\n" + sums.strip())
    return rel_dir


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suffix", help="two-letter sw_version suffix (AA..ZZ), e.g. WX")
    ap.add_argument("--num", type=int, help="build number V<num> to write into VersionName and QML")
    ap.add_argument("--part", default="31667039", help="8-digit group-edition part number (default 31667039)")
    ap.add_argument("--release", action="store_true", help="also stage verified release VBF, install bundle zip and SHA256SUMS.txt")
    args = ap.parse_args()

    conf_path = os.path.join(ROOT, "app", "app.conf")
    qml_path = os.path.join(ROOT, "app", "qml", "main.qml")
    conf_txt = open(conf_path, encoding="utf-8").read()
    qml_txt = open(qml_path, encoding="utf-8").read()
    conf = read_conf(conf_path)

    m = re.fullmatch(r"(.+)-([A-Z]{2})-V(\d+)", conf["VersionName"])
    if not m:
        sys.exit(f'VersionName "{conf["VersionName"]}" does not match <base>-<XX>-V<num>')
    base_ver, cur_suffix, cur_num = m.group(1), m.group(2), int(m.group(3))

    if args.suffix or args.num is not None:
        suffix = args.suffix or cur_suffix
        num = args.num if args.num is not None else (cur_num + 1 if args.suffix and args.suffix != cur_suffix else cur_num)
        if not re.fullmatch(r"[A-Z]{2}", suffix):
            sys.exit("suffix must be two uppercase letters A-Z")
        version_name = f"{base_ver}-{suffix}-V{num}"
        short_tag = f"{suffix}-V{num}"
        process = f"VoCaoCarplay{suffix}.exe"
        write_conf(conf_path, conf_txt, {
            "ViewProcess": process,
            "Version": str(num),
            "VersionName": version_name,
            "PartNumber": args.part + suffix,
        })
        qml_txt2, n1 = re.subn(r'(property string appVersion:\s*")[^"]*(")', rf"\g<1>{short_tag}\g<2>", qml_txt)
        ver_re = re.compile(r'(id:\s*verText[\s\S]{0,300}?text:\s*")[^"]*(")')
        qml_txt2, n2 = ver_re.subn(rf"\g<1>{suffix} · V{num}\g<2>", qml_txt2, count=1)
        assert n1 == 1 and n2 == 1, "QML version fields could not be updated"
        with open(qml_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(qml_txt2)
        conf = read_conf(conf_path)
        print(f"[version] synced suffix={suffix}, num={num}, VersionName={conf['VersionName']}, ViewProcess={conf['ViewProcess']}")

    suffix = conf["VersionName"].split("-")[-2]
    num = conf["VersionName"].split("-")[-1].lstrip("V")
    short_tag = f"{suffix}-V{num}"
    expected_qml_app = f'property string appVersion: "{short_tag}"'
    expected_qml_ver = f'text: "{suffix} · V{num}"'
    qml_now = open(qml_path, encoding="utf-8").read()
    errs = []
    if expected_qml_app not in qml_now:
        errs.append(f'QML missing {expected_qml_app}')
    if expected_qml_ver not in qml_now:
        errs.append(f'QML missing {expected_qml_ver}')
    if conf["ApplicationName"] != "VoCao Carplay":
        errs.append(f'ApplicationName must be "VoCao Carplay", got {conf["ApplicationName"]!r}')
    if conf["ViewProcess"] != f"VoCaoCarplay{suffix}.exe":
        errs.append(f'ViewProcess {conf["ViewProcess"]} does not match suffix {suffix}')
    if conf["PartNumber"] != args.part + suffix:
        errs.append(f'app.conf PartNumber must equal {args.part}{suffix}, got {conf["PartNumber"]}')
    if os.path.exists(os.path.join(ROOT, "app", "qml", "brand_logo.png")):
        errs.append("brand_logo.png must not be present in group app/qml/")
    if errs:
        sys.exit("Version/brand consistency failed (use --num to sync):\n  " + "\n  ".join(errs))

    print(f"[build] python build.py --app app usb {suffix} {args.part}")
    subprocess.run([sys.executable, "build.py", "--app", "app", "usb", suffix, args.part], cwd=ROOT, check=True)

    usb_dir = os.path.join(ROOT, "app", "build", "usb")
    vbf_files = [os.path.join(usb_dir, f) for f in os.listdir(usb_dir) if f.lower().endswith(".vbf")]
    if len(vbf_files) != 1:
        sys.exit(f"expected exactly one VBF in {usb_dir}, found {vbf_files}")
    vbf_path = vbf_files[0]
    data = open(vbf_path, "rb").read()
    vbf_mod = load_vbf_module()
    hdr, fields, modules, payload = vbf_mod.check(data)

    raw_hdr = data[:600].decode("latin-1")
    assert f'sw_part_number = "{args.part}";' in raw_hdr, f"VBF outer part number mismatch in header: {raw_hdr[:300]}"
    assert f'sw_version = "{suffix}";' in raw_hdr, f"VBF outer sw_version mismatch in header: {raw_hdr[:300]}"

    pkg_dir = os.path.join(ROOT, "app", "build", "pkg")
    pkg_map = {}
    for dp, _, fs in os.walk(pkg_dir):
        for fn in fs:
            rel = os.path.relpath(os.path.join(dp, fn), pkg_dir).replace("/", "\\")
            pkg_map[rel] = open(os.path.join(dp, fn), "rb").read()

    base_prefix = "..\\Qt\\0x%08X\\app\\" % int(conf["PackageID"], 16)
    unpacked_pkg = {}
    names = []
    for mod in modules:
        for fn_entry in mod["files"]:
            names.append(mod["P"] + fn_entry[0])
    for full_name, content in zip(names, payload):
        norm = full_name.replace("/", "\\")
        idx = norm.find(base_prefix)
        if idx >= 0:
            rel = norm[idx + len(base_prefix):]
            unpacked_pkg[rel] = content

    missing = sorted(set(pkg_map) - set(unpacked_pkg))
    diffs = sorted(k for k in pkg_map if k in unpacked_pkg and pkg_map[k] != unpacked_pkg[k])
    if missing or diffs:
        sys.exit(f"VBF unpack content mismatch: missing={missing}, different={diffs}")

    for need in ("licenses\\GPL-2.0.txt", "licenses\\carplay-core.txt", "licenses\\openihu.txt"):
        if need not in unpacked_pkg:
            sys.exit(f"missing license text in VBF: {need}")
    if not any(k.lower().startswith("licenses\\") and "notice" in k.lower() for k in unpacked_pkg):
        sys.exit("NOTICE.txt missing inside licenses/ of VBF")

    exes = sorted(k for k in unpacked_pkg if k.lower().endswith(".exe"))
    assert exes == [f"VoCaoCarplay{suffix}.exe"], f"unexpected EXE set in VBF: {exes}"
    exe_bytes = unpacked_pkg[exes[0]]
    for bad in (b"WH-V75", b"WV-V89", b"CarPlayWV", b"CarPlay Ultra"):
        assert bad not in exe_bytes, f"forbidden legacy/self string in EXE: {bad}"
    assert "CarPlay Ultra".encode("utf-16-le") not in exe_bytes

    assert "qml\\brand_logo.png" not in unpacked_pkg, "brand_logo.png leaked into group VBF!"
    assert "qml\\vocao_logo.png" in unpacked_pkg, "vocao_logo.png missing in group VBF"
    for icon_rel in ("icon.png", "app_pane.png", "mini.png", "tile_icon.png"):
        assert unpacked_pkg.get(icon_rel) and unpacked_pkg[icon_rel][:4] == b"\x89PNG", f"invalid or missing PNG icon in VBF: {icon_rel}"

    mf = unpacked_pkg["ManifestFile.ini"].decode("utf-16")
    assert re.search(rf'ViewProcessName\s*=\s*"VoCaoCarplay{suffix}\.exe"', mf), "Manifest ViewProcessName mismatch"
    assert re.search(rf"ApplicationVersion\s*=\s*{int(num)}\b", mf), "Manifest ApplicationVersion mismatch"
    assert f'BuildVersion = "v{conf["VersionName"]}"' in mf
    mf_names = set(re.findall(r'(?m)^ApplicationName\s*=\s*"([^"]+)"', mf))
    assert mf_names == {"VoCao Carplay"}, f"Manifest ApplicationName values wrong: {mf_names}"
    assert "ServiceProcessName" not in mf, "unexpected ServiceProcessName in manifest"

    qml_in_vbf = unpacked_pkg["qml\\main.qml"].decode("utf-8")
    assert expected_qml_app in qml_in_vbf and expected_qml_ver in qml_in_vbf
    for phrase in ("开源免费软件 · 仅供交流 · 严禁转卖", "一切风险由使用者自行承担", "与沃尔沃汽车公司无关"):
        assert phrase in qml_in_vbf, f"disclaimer missing in QML: {phrase}"

    sys.path.insert(0, os.path.join(ROOT, "ihu"))
    import toolchain
    _, imports, _ = toolchain.pe_info(os.path.join(pkg_dir, exes[0]))
    for dll in imports:
        dl = dll.lower()
        assert dl == "coredll.dll" or dl.startswith("qt5"), f"unexpected DLL import in EXE: {dll}"
    for imp_set in imports.values():
        for fn in imp_set:
            assert fn not in ("OpenProcess", "ReadProcessMemory"), f"forbidden process-memory import: {fn}"

    sha = sha256(data)
    print(f"[verify] OK: checksums, offsets and byte-for-byte package match ({len(unpacked_pkg)} app files)")
    print(f"[verify] OK: EXE brand/PE-import audit + manifest + QML disclaimer + JL icon checks all passed")
    print(f"[vbf] {vbf_path}")
    print(f"[sha256] {sha}  ({len(data)} bytes)")

    if args.release:
        stage_release(conf, unpacked_pkg, data, suffix, int(num), conf["VersionName"])
    return vbf_path, sha


if __name__ == "__main__":
    main()
