#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the custom VBF and verify it by unpacking/checking it in memory.

Why this script exists (real trap from this project):
Sensus skips a VBF when its `sw_part_number` (8 digits + two letters) has already been installed on the car.
Changing ONLY the filename or ONLY the zip name leaves `app.conf` and the QML version label stale, so the car both
skips the package or shows the wrong version on screen. This script keeps all version strings in sync, runs
`build.py --app app usb <XX> 31667039`, then checks every byte of the produced VBF against the built package.

Usage (from repo root):
    python tools/build_group.py                            # build current suffix after consistency check
    python tools/build_group.py --suffix XL --num 90       # bump to XL-V90 everywhere, then build + verify
    python tools/build_group.py --suffix XL --num 90 --release
        # additionally stage release deliverables under app/build/release/:
        #   31667039<XX>.vbf
        #   VolvoCarPlay_<XX>-V<num>_install_bundle.zip  (VBF + VBF_SHA256.txt + Chinese guides)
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

INSTALL_GUIDE_TXT = """VOLVO CarPlay {suffix} · V{num} 测试包
请先核对 VBF_SHA256.txt 和件号。使用过同一件号的车机可能跳过安装。
车机上一次只使用一个 VBF。按项目 README 操作，安装期间保持稳定供电。
回退时使用对应旧功能的更高编号重编包，不能通过改文件名升级。
非官方软件，与沃尔沃汽车公司无关。仅供个人测试，风险自担。
"""

RELEASE_NOTES_TXT = """VOLVO CarPlay {version_name}
基于 VoCao Carplay XL · V90，保留 S60 车灯动画和长按车身 1.5 秒的仪表地图开关。
包含上游方向盘媒体键与仪表布局更新。具体进入方式与回退顺序见对应源码的 README。
尚未实车验证。许可证与原作者信息见包内 licenses 目录。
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

    bundle_name = f"VolvoCarPlay_{suffix}-V{num}_install_bundle.zip"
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
        process = f"VolvoCarPlay{suffix}.exe"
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
    if conf["Version"] != num or conf["PackageID"] != "0x000000B9":
        errs.append("unexpected ApplicationVersion or PackageID")
    if conf["ApplicationName"] != "VOLVO CarPlay":
        errs.append(f'ApplicationName must be "VOLVO CarPlay", got {conf["ApplicationName"]!r}')
    if conf["ViewProcess"] != f"VolvoCarPlay{suffix}.exe":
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
    target = os.path.join(usb_dir, f'VolvoCarPlay_v{conf["VersionName"]}.vbf')
    os.replace(vbf_path, target)
    vbf_path = target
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

    unmatched = sorted(set(pkg_map) ^ set(unpacked_pkg))
    diffs = sorted(k for k in pkg_map if k in unpacked_pkg and pkg_map[k] != unpacked_pkg[k])
    if unmatched or diffs:
        sys.exit(f"VBF unpack content mismatch: unmatched={unmatched}, different={diffs}")

    for need in ("licenses\\GPL-2.0.txt", "licenses\\carplay-core.txt", "licenses\\openihu.txt", "licenses\\ffmpeg-COPYING.LGPLv2.1"):
        if need not in unpacked_pkg:
            sys.exit(f"missing license text in VBF: {need}")
    if not any(k.lower().startswith("licenses\\") and "notice" in k.lower() for k in unpacked_pkg):
        sys.exit("NOTICE.txt missing inside licenses/ of VBF")

    exes = sorted(k for k in unpacked_pkg if k.lower().endswith(".exe"))
    assert exes == [f"VolvoCarPlay{suffix}.exe"], f"unexpected EXE set in VBF: {exes}"
    exe_bytes = unpacked_pkg[exes[0]]
    for bad in (b"WH-V75", b"WV-V89", b"CarPlayWV", b"CarPlay Ultra"):
        assert bad not in exe_bytes, f"forbidden legacy/self string in EXE: {bad}"
    assert "CarPlay Ultra".encode("utf-16-le") not in exe_bytes

    assert "qml\\brand_logo.png" not in unpacked_pkg, "brand_logo.png leaked into group VBF!"
    for asset in ("s60.png", "lamps.png"):
        with open(os.path.join(ROOT, "app", "qml", asset), "rb") as source:
            assert unpacked_pkg["qml\\" + asset] == source.read(), f"artwork mismatch: {asset}"
    for icon_rel in ("icon.png", "app_pane.png", "mini.png", "tile_icon.png"):
        assert unpacked_pkg.get(icon_rel) and unpacked_pkg[icon_rel][:4] == b"\x89PNG", f"invalid or missing PNG icon in VBF: {icon_rel}"

    mf = unpacked_pkg["ManifestFile.ini"].decode("utf-16")
    assert re.search(rf'ViewProcessName\s*=\s*"VolvoCarPlay{suffix}\.exe"', mf), "Manifest ViewProcessName mismatch"
    assert re.search(rf"ApplicationVersion\s*=\s*{int(num)}\b", mf), "Manifest ApplicationVersion mismatch"
    assert f'BuildVersion = "v{conf["VersionName"]}"' in mf
    mf_names = set(re.findall(r'(?m)^ApplicationName\s*=\s*"([^"]+)"', mf))
    assert mf_names == {"VOLVO CarPlay"}, f"Manifest ApplicationName values wrong: {mf_names}"
    assert "ServiceProcessName" not in mf, "unexpected ServiceProcessName in manifest"

    qml_in_vbf = unpacked_pkg["qml\\main.qml"].decode("utf-8")
    assert expected_qml_app in qml_in_vbf and expected_qml_ver in qml_in_vbf
    assert 'root.toggleMap()' in qml_in_vbf and 'interval: 1500' in qml_in_vbf
    assert re.search(r'PackageID\s*=\s*0x000000B9\b', mf)
    assert re.search(rf'PartNumber\s*=\s*"{args.part}{suffix}"', mf)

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
    print(f"[verify] OK: EXE brand/PE-import audit + manifest + QML + S60 artwork + icon checks all passed")
    print(f"[vbf] {vbf_path}")
    print(f"[sha256] {sha}  ({len(data)} bytes)")

    if args.release:
        stage_release(conf, unpacked_pkg, data, suffix, int(num), conf["VersionName"])
    return vbf_path, sha


if __name__ == "__main__":
    main()
