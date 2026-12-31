import os
import sys
import json
import hashlib
import shutil
import subprocess
import importlib.util
import zipfile
from pathlib import Path, PureWindowsPath

sys.stdout.reconfigure(encoding="utf-8")
R = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
repo = R / "carplay_core_vw_repo"
app_dir = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VW_App")
builder = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-31\new-chat-35\CarPlayAppBuild.py")
vbf_tool = repo / "ihu" / "vbf.py"
out_dir = Path(r"<LOCAL_USER>\Desktop\CarPlay_VW_V64_VK基线_U10仪表身份")
unp = R / "vw_v64_unpack_check"
scenarios = ["vhmap", "vhflow", "mapback", "mapwrong", "mapdeaf", "keyfix", "keyfix_new"]
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

# Re-check the final source, not only the earlier receipt.
base = json.loads((R / "vk_v52_baseline_hashes_for_vp.json").read_text(encoding="utf-8"))
allowed = {"core/inside.c", "core/inside.h", "core/map.c"}
vp_repo = R / "carplay_core_vp_repo"
for rel, old in base["core"].items():
    p = PureWindowsPath(rel)
    now = repo.joinpath(*p.parts)
    assert now.is_file(), rel
    if p.as_posix() in allowed:
        assert sha(now) == sha(vp_repo.joinpath(*p.parts)), f"U10 source drift: {rel}"
    else:
        assert sha(now) == old, f"VK source drift: {rel}"
for rel, old in base["app_files"].items():
    p = PureWindowsPath(rel)
    if p.as_posix() in ("app.conf", "qml/main.qml"):
        continue
    assert sha(app_dir.joinpath(*p.parts)) == old, f"VK app drift: {rel}"
print("PRE-BUILD SOURCE RECHECK PASSED", flush=True)

assert vbf_tool.is_file()
# Use the repository's own build entry point: it compiles the VK core and the
# self-use app together, writes build/pkg, and packs the USB VBF in one rule set.
r = subprocess.run(
    [sys.executable, str(repo / "build.py"), "--app", str(app_dir), "usb", "VW", "31667039"],
    cwd=repo, capture_output=True, text=True,
)
print(r.stdout[-6000:], flush=True)
assert r.returncode == 0, r.stdout + r.stderr
pkg = app_dir / "build/pkg"
vbf_path = app_dir / "build/usb/CarPlayU_v1.0.4-VW-V64.vbf"
assert pkg.is_dir() and vbf_path.is_file(), (pkg, vbf_path)
print("Native repository PKG + USB build ready", flush=True)

# Build the same app with the repository's fake IHU 3.0 graph stand-in, then
# point every ARM scenario explicitly at that package through APP_PKG.
r = subprocess.run(
    [sys.executable, str(repo / "build.py"), "--app", str(app_dir), "--fake30"],
    cwd=repo, capture_output=True, text=True,
)
print(r.stdout[-6000:], flush=True)
assert r.returncode == 0, r.stdout + r.stderr
fake_pkg = app_dir / "build/fake30/pkg"
assert fake_pkg.is_dir(), fake_pkg
print("Native fake30 package ready", flush=True)

for name in scenarios:
    env = dict(os.environ, APP_PKG=str(fake_pkg), PYTHONUTF8="1")
    r = subprocess.run([sys.executable, str(repo / "tests/test_vp.py"), name], capture_output=True, text=True, env=env)
    print(f"===== {name} rc={r.returncode} APP_PKG={fake_pkg} =====", flush=True)
    print(r.stdout[-6500:], flush=True)
    if r.returncode != 0:
        print(r.stderr[-3000:], flush=True)
    assert r.returncode == 0, name
print("CRITICAL VK+U10 ARM REGRESSIONS PASSED", flush=True)

shutil.rmtree(unp, ignore_errors=True)
r = subprocess.run([sys.executable, str(vbf_tool), "unpack", str(vbf_path), str(unp)], capture_output=True, text=True)
assert r.returncode == 0 and "checksums, offsets and sizes all agree" in (r.stdout or ""), r.stdout + r.stderr
print("VBF unpack + checksums OK", flush=True)

mfs = list(unp.rglob("ManifestFile.ini"))
assert len(mfs) == 1, mfs
mtxt = mfs[0].read_bytes().decode("utf-16-le")
app_folder = mfs[0].parent
name_lines = [line.strip() for line in mtxt.splitlines() if line.strip().lower().startswith("applicationname") or line.strip().lower().startswith("legacyname")]
assert len(name_lines) == 61, len(name_lines)
for line in name_lines:
    assert line.split("=", 1)[1].strip().strip('"') == "CarPlay Ultra", line
assert "ApplicationVersion      = 64" in mtxt
assert 'BuildVersion = "v1.0.4-VW-V64"' in mtxt
assert 'ViewProcessName         = "CarPlayVW.exe"' in mtxt
print("Manifest OK: CarPlay Ultra / V64 / 1.0.4-VW-V64 / CarPlayVW.exe", flush=True)

pkg_rel = {p.relative_to(pkg).as_posix(): p for p in pkg.rglob("*") if p.is_file()}
assert len(pkg_rel) == 17, sorted(pkg_rel)
mismatches = [rel for rel, p in pkg_rel.items() if not (app_folder / rel).is_file() or sha(p) != sha(app_folder / rel)]
assert not mismatches, mismatches
print(f"All {len(pkg_rel)} unpacked files byte-identical to build/pkg", flush=True)

qml = (pkg / "qml/main.qml").read_text(encoding="utf-8")
assert 'appVersion: "VW-V64"' in qml
for old in ("VK-V52", "VP-V57", "VQ-V58", "VT-V61", "VU-V62", "VV-V63"):
    assert old not in qml, old
assert (pkg / "qml/brand_logo.png").is_file() and (pkg / "qml/signature.png").is_file()
assert not (pkg / "qml/vocao_logo.png").exists()

binary_hits = {name: [] for name in ("displayPanels", "initialVideoStreams", "maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes")}
for p in pkg.rglob("*"):
    if p.is_file() and p.suffix.lower() in (".exe", ".dll"):
        data = p.read_bytes()
        for name in binary_hits:
            if name.encode() in data:
                binary_hits[name].append(p.name)
        for forbidden in (b"IdentificationInformation", b"StartRouteGuidanceUpdates", b"iAPSendMessage", b"carplay_route", b"route_showui", b"altScreenURLs"):
            assert forbidden not in data, (p, forbidden)
for name, hits in binary_hits.items():
    assert hits, f"missing binary marker: {name}"
print("Binary U10 markers:", binary_hits, flush=True)
print("QML/logo/signature and forbidden-mechanism checks passed", flush=True)

out_dir.mkdir(parents=True, exist_ok=True)
final_vbf = out_dir / "31667039VW.vbf"
shutil.copy2(vbf_path, final_vbf)
zip_path = out_dir / "CarPlay_Ultra_VW_V64_31667039VW.zip"
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(final_vbf, "31667039VW.vbf")
with zipfile.ZipFile(zip_path) as z:
    assert z.namelist() == ["31667039VW.vbf"]
    assert hashlib.sha256(z.read("31667039VW.vbf")).hexdigest() == sha(final_vbf)
    assert z.testzip() is None

result = {
    "version": "VW/V64",
    "base": "VK/V52",
    "change": "U10 displayPanels/initialVideoStreams + direct showUI only",
    "tests": scenarios,
    "vbf": str(final_vbf),
    "vbf_size": final_vbf.stat().st_size,
    "vbf_sha256": sha(final_vbf),
    "zip": str(zip_path),
    "zip_size": zip_path.stat().st_size,
    "zip_sha256": sha(zip_path),
}
(R / "vw_v64_package_receipt.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
print("VW/V64 PACKAGE VERIFICATION ALL PASSED (NOT A REAL-CAR CLAIM)", flush=True)
