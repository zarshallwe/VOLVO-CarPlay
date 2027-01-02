#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline repository red-line checks: version sync, custom brand, privacy and forbidden binaries.

Run: python tools/verify_repo.py
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "build", "__pycache__", ".venv", "node_modules"}
# third_party contains upstream test/build files with their own conventions; check our own code & docs
CHECK_DIRS_PREFIX = ("third_party" + os.sep,)
FORBIDDEN_EXTS = {".exe", ".dll", ".vbf", ".pdb", ".obj", ".lib"}
FORBIDDEN_NAMES = {"dipo.exe", "dipoclient.dll"}
SECRET_PATTERNS = [
    ("local user path", re.compile("jason" + "liu", re.I)),
    ("github token (classic)", re.compile(r"ghp_[A-Za-z0-9]{20,}")),
    ("github token (fine-grained)", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("github OAuth token", re.compile(r"gho_[A-Za-z0-9]{20,}")),
    ("private key block", re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----")),
]


def main():
    errs = []

    # 1) Forbidden binary files anywhere in the repo
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, ROOT)
            ext = os.path.splitext(f)[1].lower()
            if ext in FORBIDDEN_EXTS or f.lower() in FORBIDDEN_NAMES:
                errs.append(f"forbidden binary file: {rel}")
            if f.lower().endswith(".o") and "third_party" not in rel:
                errs.append(f"compiled object in repo: {rel}")

    # 2) Secret / local identity strings in text files (skip binary-like small files and third_party)
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in SKIP_DIRS and d != "third_party"]
        for f in fn:
            p = os.path.join(dp, f)
            ext = os.path.splitext(f)[1].lower()
            if ext in {".png", ".jpg", ".jpeg", ".h264", ".webp", ".gif", ".ico", ".wav", ".mp4", ".zip"} or ext in FORBIDDEN_EXTS:
                continue
            try:
                t = open(p, encoding="utf-8").read()
            except UnicodeDecodeError:
                continue
            rel = os.path.relpath(p, ROOT)
            for label, pat in SECRET_PATTERNS:
                if pat.search(t):
                    errs.append(f"{label} found in {rel}")

    # 3) Brand & version consistency for app/
    conf = {}
    for line in open(os.path.join(ROOT, "app", "app.conf"), encoding="utf-8"):
        if "=" in line:
            k, v = line.split("=", 1)
            conf[k.strip()] = v.strip()
    qml = open(os.path.join(ROOT, "app", "qml", "main.qml"), encoding="utf-8").read()
    m = re.fullmatch(r"(.+)-([A-Z]{2})-V(\d+)", conf.get("VersionName", ""))
    if not m:
        sys.exit("app.conf VersionName malformed")
    else:
        _, suffix, num = m.groups()
        if f'property string appVersion: "{suffix}-V{num}"' not in qml:
            errs.append("QML appVersion does not match app.conf VersionName")
        if f'text: "{suffix} · V{num}"' not in qml:
            errs.append("QML verText.text does not match app.conf VersionName")
        if conf.get("ViewProcess") != f"VolvoCarPlay{suffix}.exe":
            errs.append("ViewProcess exe name does not match VersionName suffix")
    if conf.get("ApplicationName") != "VOLVO CarPlay":
        errs.append('app.conf ApplicationName must be exactly "VOLVO CarPlay"')
    if conf.get("PartNumber", "") != f"31667039{suffix}":
        errs.append(f'app.conf PartNumber must be 31667039{suffix} (match current suffix), got {conf.get("PartNumber")}')
    if conf.get("Version") != num:
        errs.append("Version and VersionName disagree")
    if conf.get("PackageID") != "0x000000B9":
        errs.append("unexpected package ID")
    for asset in ("icon.png", "qml/s60.png", "qml/lamps.png"):
        if not os.path.isfile(os.path.join(ROOT, "app", asset)):
            errs.append("missing asset: " + asset)
    if os.path.isfile(os.path.join(ROOT, "app", "qml", "brand_logo.png")):
        errs.append("self-use brand_logo.png must not exist in group app/qml/")
    for dp, dn, fn in os.walk(os.path.join(ROOT, "app")):
        dn[:] = [d for d in dn if d != "build"]
        for f in fn:
            if f.lower().endswith(".png"):
                continue
            p = os.path.join(dp, f)
            try:
                t = open(p, encoding="utf-8").read()
            except UnicodeDecodeError:
                continue
            for bad in ("CarPlay Ultra", "CarPlayUltra", "CarPlayWV"):
                if bad in t:
                    errs.append(f"self-use brand string '{bad}' found in group app file: {os.path.relpath(p, ROOT)}")

    # 4) Required license/notice files
    for rel in ("LICENSE", "NOTICE.txt", "app/NOTICE.txt", "ihu/openihu/LICENSE", "third_party/ffmpeg/COPYING.LGPLv2.1", "AGENTS.md"):
        if not os.path.isfile(os.path.join(ROOT, rel)):
            errs.append(f"missing required license/governance file: {rel}")

    if errs:
        print("verify_repo FAILED:")
        for e in errs:
            print("  -", e)
        sys.exit(1)
    print("verify_repo OK: version sync, custom brand, no proprietary binaries, no local user paths or token patterns.")


if __name__ == "__main__":
    main()
