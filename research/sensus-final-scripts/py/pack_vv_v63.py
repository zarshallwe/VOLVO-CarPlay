#!/usr/bin/env python3
"""Build, independently unpack and verify VV/V63, then zip the final VBF."""
import configparser
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

BASE = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
REPO = BASE / "carplay_core_vv_repo"
APP = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VV_App")
PKG = APP / "build" / "pkg"
USB = APP / "build" / "usb"
OUT = Path(r"<LOCAL_USER>\Desktop\CarPlay_VV_V63_冷启动与卡片修复包")
VBF = USB / "CarPlayU_v1.0.4-VV-V63.vbf"
FINAL_NAME = "31667039VV.vbf"
ZIP = OUT / "CarPlay_Ultra_VV_V63_31667039VV.zip"
CHECK = BASE / "vv_v63_unpack_check"

# Source and identity checks before any packaging.
map_source = (REPO / "core" / "map.c").read_text(encoding="utf-8")
inside_source = (REPO / "core" / "inside.c").read_text(encoding="utf-8")
inside_header = (REPO / "core" / "inside.h").read_text(encoding="utf-8")
conf = (APP / "app.conf").read_text(encoding="utf-8")
qml = (APP / "qml" / "main.qml").read_text(encoding="utf-8")
assert "enum { SAFE_X = 192, SAFE_Y = 3, SAFE_W = 576, SAFE_H = 711 };" in map_source
assert "dipo_poke(AT(key_alt_urls), p->key_alt_urls, sizeof p->key_alt_urls)" in map_source
assert "URL_MAP" not in map_source
assert "route != route_was" not in inside_source
assert "show(p, p->url_map)" not in inside_source
assert "force_key(p);" in inside_source
assert "INSIDE_MAGIC = 0x50414D39" in inside_header
assert "enablesMapAppearance" not in inside_source  # Boolean transport remains unverified; deliberately excluded.
for needle in ("ApplicationName = CarPlay Ultra", "ViewProcess     = CarPlayVV.exe", "Version         = 63", "VersionName     = 1.0.4-VV-V63"):
    assert needle in conf, needle
assert 'property string appVersion: "VV-V63"' in qml
assert not (PKG / "qml" / "BackArrow.qml").exists()
assert len(list(PKG.glob("*.png"))) == 4

# Two-phase guard: prepare the USB build, run the ARM regression on THAT build, then verify without rebuilding.
tested_exe = PKG / "CarPlayVV.exe"
if "--verify-only" not in sys.argv:
    subprocess.check_call([
        sys.executable, str(REPO / "build.py"), "--app", str(APP),
        "usb", "VV", "31667039",
    ])
    print("USB_BUILD_READY", tested_exe, hashlib.sha256(tested_exe.read_bytes()).hexdigest())
    print("Run the nine ARM stories against this PKG, then rerun with --verify-only.")
    sys.exit(0)

# No build happens in verification mode: this hash must equal the EXE exercised by the regression and unpacked from the VBF.
tested_hash = hashlib.sha256(tested_exe.read_bytes()).hexdigest()
assert VBF.exists(), VBF

if CHECK.exists():
    shutil.rmtree(CHECK)
CHECK.mkdir(parents=True)
unpack_log = subprocess.check_output([sys.executable, str(REPO / "ihu" / "vbf.py"), "unpack", str(VBF), str(CHECK)], text=True)
print(unpack_log)
assert 'sw_part_number           "31667039"' in unpack_log
assert 'sw_version               "VV"' in unpack_log
assert "checksums, offsets and sizes all agree" in unpack_log

entries = sorted(p.relative_to(CHECK).as_posix() for p in CHECK.rglob("*") if p.is_file())
app_prefix = "HDD3/Qt/0x000000B9/app/"
data_entry = "HDD3/Qt/0x000000B9/data/placeholder.txt"
app_icon = "SD/Qt/APPICON/0x000000B9001.png"
ota_icon = "SD/Qt/OTAICON/0x000000B9001.png"
pkg_files = sorted(p.relative_to(PKG).as_posix() for p in PKG.rglob("*") if p.is_file())
expected_entries = sorted([app_prefix + relative for relative in pkg_files] + [data_entry, app_icon, ota_icon])
print("VBF entries:", len(entries), entries)
assert entries == expected_entries, (entries, expected_entries)
assert len(pkg_files) == 17 and len(entries) == 20, (len(pkg_files), len(entries))

manifest_text = (CHECK / app_prefix / "ManifestFile.ini").read_text(encoding="utf-16").lstrip("\ufeff")
parser = configparser.ConfigParser()
parser.read_string(manifest_text)
manifest = parser["Common"]
print("Manifest Common:", dict(manifest))
print("Manifest Framework:", dict(parser["Framework"]))
for key, expected in {
    "ApplicationName": "CarPlay Ultra",
    "ViewProcessName": "CarPlayVV.exe",
    "ApplicationVersion": "63",
}.items():
    actual = manifest.get(key, "").strip('"')
    assert actual == expected, (key, actual, expected)
assert parser["Framework"].get("BuildVersion", "").strip('"') == "v1.0.4-VV-V63", parser["Framework"].get("BuildVersion")
assert parser["Framework"].get("ProjectApplicationName", "").strip('"') == "CarPlayVV"

for relative in pkg_files:
    packed = CHECK / app_prefix / relative
    original = PKG / relative
    assert packed.read_bytes() == original.read_bytes(), f"payload mismatch: {relative}"
assert hashlib.sha256((CHECK / app_prefix / "CarPlayVV.exe").read_bytes()).hexdigest() == tested_hash
assert "VV-V63" in (CHECK / app_prefix / "qml" / "main.qml").read_text(encoding="utf-8")
assert "1.0.4-VV-V63" in manifest_text
assert (CHECK / data_entry).read_text(encoding="utf-8").strip() == r"Keeps \HDD3\Qt\0x000000B9\data in place."
assert (CHECK / app_icon).read_bytes() == (PKG / "icon.png").read_bytes()
assert (CHECK / ota_icon).read_bytes() == (PKG / "icon.png").read_bytes()

OUT.mkdir(parents=True, exist_ok=True)
final_vbf = OUT / FINAL_NAME
shutil.copy2(VBF, final_vbf)
if ZIP.exists():
    ZIP.unlink()
with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
    archive.write(final_vbf, FINAL_NAME)
with zipfile.ZipFile(ZIP) as archive:
    assert archive.testzip() is None
    assert archive.namelist() == [FINAL_NAME]
    assert archive.read(FINAL_NAME) == VBF.read_bytes()

print("VERIFIED_EXE_SHA256", tested_hash)
print("VERIFIED_VBF", final_vbf, final_vbf.stat().st_size, hashlib.sha256(final_vbf.read_bytes()).hexdigest())
print("VERIFIED_ZIP", ZIP, ZIP.stat().st_size, hashlib.sha256(ZIP.read_bytes()).hexdigest())
