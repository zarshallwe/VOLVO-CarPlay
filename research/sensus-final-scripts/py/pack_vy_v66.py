import os
import sys
import json
import hashlib
import shutil
import subprocess
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
R = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
repo = R / "carplay_core_vy_repo"
vx = R / "carplay_core_vx_repo"
app_dir = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VY_App")
app_x = app_dir.with_name("CarPlayUltra_VX_App")
vbf_tool = repo / "ihu/vbf.py"
out_dir = Path(r"<LOCAL_USER>\Desktop\CarPlay_VY_V66_安装版本修正")
unp = R / "vy_v66_unpack_check"
scenarios = ["vhmap", "vhflow", "mapback", "mapwrong", "mapdeaf", "keyfix", "keyfix_new"]
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

receipt = json.loads((R / "vy_v66_source_receipt.json").read_text(encoding="utf-8"))
for rel, old in receipt["core_hashes"].items():
    assert sha(repo / rel) == old == sha(vx / rel), rel
assert sha(repo / "tests/test_vy.py") == receipt["test_vy_sha256"]
for p in (repo / "core").rglob("*"):
    if p.is_file():
        assert sha(p) == sha(vx / p.relative_to(repo)), p
for p in app_dir.rglob("*"):
    if not p.is_file() or "build" in p.relative_to(app_dir).parts:
        continue
    rel = p.relative_to(app_dir)
    if rel.as_posix() not in ("app.conf", "qml/main.qml"):
        assert sha(p) == sha(app_x / rel), rel
print("VY PRE-BUILD: all functional bytes identical to VX", flush=True)
for generated in (repo / "build", app_dir / "build"):
    shutil.rmtree(generated, ignore_errors=True)

r = subprocess.run([sys.executable, str(repo / "build.py"), "--app", str(app_dir), "usb", "VY", "31667039"], cwd=repo, capture_output=True, text=True)
print(r.stdout[-6500:], flush=True)
assert r.returncode == 0, r.stdout + r.stderr
pkg = app_dir / "build/pkg"
vbf_path = app_dir / "build/usb/CarPlayU_v1.0.4-VY-V66.vbf"
assert pkg.is_dir() and vbf_path.is_file()

# Explicitly verify the installer-facing VBF identity, not only filenames/Manifest.
r = subprocess.run([sys.executable, str(vbf_tool), "info", str(vbf_path)], capture_output=True, text=True)
print("===== VBF INSTALL IDENTITY =====\n" + r.stdout[:1800], flush=True)
assert r.returncode == 0, r.stdout + r.stderr
assert 'sw_part_number           "31667039"' in r.stdout
assert 'sw_version               "VY"' in r.stdout
assert "checksums, offsets and sizes all agree" in r.stdout

r = subprocess.run([sys.executable, str(repo / "build.py"), "--app", str(app_dir), "--fake30"], cwd=repo, capture_output=True, text=True)
print(r.stdout[-6500:], flush=True)
assert r.returncode == 0, r.stdout + r.stderr
fake_pkg = app_dir / "build/fake30/pkg"
assert fake_pkg.is_dir()

for name in scenarios:
    env = dict(os.environ, APP_PKG=str(fake_pkg), PYTHONUTF8="1")
    r = subprocess.run([sys.executable, str(repo / "tests/test_vy.py"), name], capture_output=True, text=True, env=env)
    print(f"===== {name} rc={r.returncode} =====", flush=True)
    print(r.stdout[-7000:], flush=True)
    if r.returncode != 0:
        print(r.stderr[-3500:], flush=True)
    assert r.returncode == 0, name
print("VY: ALL 7 CRITICAL ARM REGRESSIONS PASSED", flush=True)

shutil.rmtree(unp, ignore_errors=True)
r = subprocess.run([sys.executable, str(vbf_tool), "unpack", str(vbf_path), str(unp)], capture_output=True, text=True)
assert r.returncode == 0 and "checksums, offsets and sizes all agree" in r.stdout, r.stdout + r.stderr
assert 'sw_version               "VY"' in r.stdout
mfs = list(unp.rglob("ManifestFile.ini"))
assert len(mfs) == 1
mtxt = mfs[0].read_bytes().decode("utf-16-le")
app_folder = mfs[0].parent
name_lines = [line.strip() for line in mtxt.splitlines() if line.strip().lower().startswith("applicationname") or line.strip().lower().startswith("legacyname")]
assert len(name_lines) == 61
for line in name_lines:
    assert line.split("=", 1)[1].strip().strip('"') == "CarPlay Ultra", line
assert "ApplicationVersion      = 66" in mtxt
assert 'BuildVersion = "v1.0.4-VY-V66"' in mtxt
assert 'ViewProcessName         = "CarPlayVY.exe"' in mtxt
print("Manifest OK: CarPlay Ultra / 66 / VY-V66 / CarPlayVY.exe", flush=True)

pkg_rel = {p.relative_to(pkg).as_posix(): p for p in pkg.rglob("*") if p.is_file()}
assert len(pkg_rel) == 17
assert not [rel for rel, p in pkg_rel.items() if not (app_folder / rel).is_file() or sha(p) != sha(app_folder / rel)]
qml = (pkg / "qml/main.qml").read_text(encoding="utf-8")
assert 'appVersion: "VY-V66"' in qml
for old in ("VK-V52", "VP-V57", "VM-V54", "VT-V61", "VU-V62", "VV-V63", "VW-V64", "VX-V65"):
    assert old not in qml, old
assert (pkg / "qml/brand_logo.png").is_file() and (pkg / "qml/signature.png").is_file()

hits = {name: [] for name in ("displayPanels", "initialVideoStreams", "maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes")}
for p in pkg.rglob("*"):
    if p.is_file() and p.suffix.lower() in (".exe", ".dll"):
        data = p.read_bytes()
        for name in hits:
            if name.encode() in data:
                hits[name].append(p.name)
        for forbidden in (b"altScreenURLs", b"forceKeyFrame", b"rightAligned", b"URL_PRIME"):
            assert forbidden not in data, (p, forbidden)
assert all(hits.values()), hits

out_dir.mkdir(parents=True, exist_ok=True)
final_vbf = out_dir / "31667039VY.vbf"
shutil.copy2(vbf_path, final_vbf)
zip_path = out_dir / "CarPlay_Ultra_VY_V66_31667039VY.zip"
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(final_vbf, "31667039VY.vbf")
with zipfile.ZipFile(zip_path) as z:
    assert z.namelist() == ["31667039VY.vbf"]
    assert hashlib.sha256(z.read("31667039VY.vbf")).hexdigest() == sha(final_vbf)
    assert z.testzip() is None

result = {
    "version": "VY/V66",
    "change": "Version-only advance from VX/V65; all functional core and App assets byte-identical to VX",
    "installer_identity": "sw_part_number=31667039, sw_version=VY, ApplicationVersion=66, BuildVersion=v1.0.4-VY-V66",
    "tests": scenarios,
    "vbf": str(final_vbf),
    "vbf_size": final_vbf.stat().st_size,
    "vbf_sha256": sha(final_vbf),
    "zip": str(zip_path),
    "zip_size": zip_path.stat().st_size,
    "zip_sha256": sha(zip_path),
}
(R / "vy_v66_package_receipt.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
print("VY/V66 PACKAGE ALL CHECKS PASSED; INSTALL NOT YET VERIFIED IN CAR", flush=True)
