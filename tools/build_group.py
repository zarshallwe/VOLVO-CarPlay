#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the VOLVO CarPlay VBF and verify it by unpacking/checking it in memory.

Why this script exists (real trap from this project):
Sensus skips a VBF when its `sw_part_number` (8 digits + two letters) has already been installed on the car.
Changing ONLY the filename or ONLY the zip name leaves `app.conf` and the QML version line stale, so the car both
skips the package or shows the wrong version on screen. This script keeps all version strings in sync, runs
`build.py --app app usb <XX> 31667039`, then checks every byte of the produced VBF against the built package.

Usage (from repo root):
    python tools/build_group.py                     # build current suffix (e.g. WH) after consistency check
    python tools/build_group.py --suffix WN --num 80 # bump to WN-V80 everywhere, then build + verify

Requires ziglang==0.17.1 and pillow (`pip install ziglang==0.17.1 pillow`).
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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
                eq = line.index("=")
                # preserve the original alignment style loosely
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suffix", help="two-letter sw_version suffix (AA..ZZ), e.g. WH")
    ap.add_argument("--num", type=int, help="build number V<num> to write into VersionName and QML")
    ap.add_argument("--part", default="31667039", help="8-digit group-edition part number (default 31667039)")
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
        # Also handle Ver25->Ver26 style store ApplicationVersion if present in Version (integer in this app)
        write_conf(conf_path, conf_txt, {
            "ViewProcess": process,
            "Version": str(num),
            "VersionName": version_name,
            "PartNumber": args.part + suffix,
        })
        qml_txt2, n1 = re.subn(r'(property string appVersion:\s*")[^"]*(")', rf"\g<1>{short_tag}\g<2>", qml_txt)
        # Replace only the verText block's text string (the version label element, not other labels)
        ver_re = re.compile(r'(id:\s*verText[\s\S]{0,300}?text:\s*")[^"]*(")')
        qml_txt2, n2 = ver_re.subn(rf"\g<1>{suffix} · V{num}\g<2>", qml_txt2, count=1)
        assert n1 == 1 and n2 == 1, "QML version fields could not be updated"
        with open(qml_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(qml_txt2)
        conf = read_conf(conf_path)
        print(f"[version] synced suffix={suffix}, num={num}, VersionName={conf['VersionName']}, ViewProcess={conf['ViewProcess']}")

    # Strict pre-build consistency check (never silently rewrite)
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
    if errs:
        sys.exit("Version/brand consistency failed (use --num to sync):\n  " + "\n  ".join(errs))

    print(f"[build] python build.py --app app usb {suffix} {args.part}")
    subprocess.run([sys.executable, "build.py", "--app", "app", "usb", suffix, args.part], cwd=ROOT, check=True)

    usb_dir = os.path.join(ROOT, "app", "build", "usb")
    vbf_files = [os.path.join(usb_dir, f) for f in os.listdir(usb_dir) if f.lower().endswith(".vbf")]
    if len(vbf_files) != 1:
        sys.exit(f"expected exactly one VBF in {usb_dir}, found {vbf_files}")
    vbf_path = vbf_files[0]
    # The upstream packaging tool truncates the filename to eight characters.
    target = os.path.join(usb_dir, f'VolvoCarPlay_v{conf["VersionName"]}.vbf')
    os.replace(vbf_path, target)
    vbf_path = target
    data = open(vbf_path, "rb").read()
    vbf_mod = load_vbf_module()
    hdr, fields, modules, payload = vbf_mod.check(data)  # verifies header, offsets, sizes, checksums

    # Compare every file under app\ with the freshly staged package directory
    pkg_dir = os.path.join(ROOT, "app", "build", "pkg")
    pkg_map = {}
    for dp, _, fs in os.walk(pkg_dir):
        for fn in fs:
            rel = os.path.relpath(os.path.join(dp, fn), pkg_dir).replace("/", "\\")
            pkg_map[rel] = open(os.path.join(dp, fn), "rb").read()

    base_prefix = "..\\Qt\\0x%08X\\app\\" % int(conf["PackageID"], 16)
    unpacked_pkg = {}
    # `modules` entries from check() carry file names in m['files']; pair with payload in order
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

    # Check GPL / LGPL / upstream attribution files are inside the package licenses/
    for need in ("licenses\\GPL-2.0.txt", "licenses\\carplay-core.txt", "licenses\\openihu.txt"):
        if need not in unpacked_pkg:
            sys.exit(f"missing license text in VBF: {need}")
    if not any(k.lower().startswith("licenses\\") and "notice" in k.lower() for k in unpacked_pkg):
        sys.exit("NOTICE.txt missing inside licenses/ of VBF")

    sha = hashlib.sha256(data).hexdigest()
    print(f"[verify] OK: checksums, offsets and byte-for-byte package match ({len(unpacked_pkg)} app files)")
    print(f"[vbf] {vbf_path}")
    print(f"[sha256] {sha}  ({len(data)} bytes)")
    return vbf_path, sha


if __name__ == "__main__":
    main()
