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
repo = R / "carplay_core_vx_repo"
vw = R / "carplay_core_vw_repo"
vv = R / "carplay_core_vv_repo"
app_dir = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VX_App")
app_w = app_dir.with_name("CarPlayUltra_VW_App")
vbf_tool = repo / "ihu" / "vbf.py"
out_dir = Path(r"<LOCAL_USER>\Desktop\CarPlay_VX_V65_VK_U10身份_VM ETA_VV按键")
unp = R / "vx_v65_unpack_check"
scenarios = ["vhmap", "vhflow", "mapback", "mapwrong", "mapdeaf", "keyfix", "keyfix_new"]
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

# Re-check the final sources immediately before compilation.
receipt = json.loads((R / "vx_v65_source_receipt.json").read_text(encoding="utf-8"))
for rel, old in receipt["source_hashes"].items():
    assert sha(repo / rel) == old, f"Source drift since source gate: {rel}"
assert sha(repo / "tests/test_vx.py") == receipt["test_vx_sha256"]
for p in (repo / "core").rglob("*"):
    if not p.is_file():
        continue
    rel = p.relative_to(repo).as_posix()
    if rel == "core/map.c":
        s = p.read_text(encoding="utf-8")
        assert "enum { SAFE_X = 128, SAFE_Y = 6, SAFE_W = 384, SAFE_H = 405 };" in s
        assert 'static const char URL[] = "maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes";' in s
        assert "URL_PRIME" not in s and "rightAligned" not in s
    elif rel == "core/carplay.c":
        # VV is CRLF and the generated VX source is LF; require exact code/text
        # equality after newline normalization, not a misleading raw-hash match.
        assert p.read_text(encoding="utf-8") == (vv / rel).read_text(encoding="utf-8"), rel
    else:
        assert sha(p) == sha(vw / rel), f"Unexpected core difference from VW: {rel}"
for p in app_dir.rglob("*"):
    if not p.is_file() or "build" in p.relative_to(app_dir).parts:
        continue
    rel = p.relative_to(app_dir)
    if rel.as_posix() not in ("app.conf", "qml/main.qml"):
        assert sha(p) == sha(app_w / rel), f"Unexpected app difference from VW: {rel}"
print("PRE-BUILD VX SOURCE RECHECK PASSED", flush=True)

# The earlier 256 px draft was interrupted after producing build artifacts.
# Remove only those known generated directories before the approved final build.
for generated in (repo / "build", app_dir / "build"):
    shutil.rmtree(generated, ignore_errors=True)
    assert not generated.exists(), generated
print("Removed interrupted draft build directories; starting clean", flush=True)

assert vbf_tool.is_file()
r = subprocess.run(
    [sys.executable, str(repo / "build.py"), "--app", str(app_dir), "usb", "VX", "31667039"],
    cwd=repo, capture_output=True, text=True,
)
print(r.stdout[-6500:], flush=True)
assert r.returncode == 0, r.stdout + r.stderr
pkg = app_dir / "build/pkg"
vbf_path = app_dir / "build/usb/CarPlayU_v1.0.4-VX-V65.vbf"
assert pkg.is_dir() and vbf_path.is_file(), (pkg, vbf_path)
print("Native repository PKG + USB build ready", flush=True)

r = subprocess.run(
    [sys.executable, str(repo / "build.py"), "--app", str(app_dir), "--fake30"],
    cwd=repo, capture_output=True, text=True,
)
print(r.stdout[-6500:], flush=True)
assert r.returncode == 0, r.stdout + r.stderr
fake_pkg = app_dir / "build/fake30/pkg"
assert fake_pkg.is_dir(), fake_pkg
print("Native fake30 package ready", flush=True)

for name in scenarios:
    env = dict(os.environ, APP_PKG=str(fake_pkg), PYTHONUTF8="1")
    r = subprocess.run([sys.executable, str(repo / "tests/test_vx.py"), name], capture_output=True, text=True, env=env)
    print(f"===== {name} rc={r.returncode} APP_PKG={fake_pkg} =====", flush=True)
    print(r.stdout[-7000:], flush=True)
    if r.returncode != 0:
        print(r.stderr[-3500:], flush=True)
    assert r.returncode == 0, name
print("CRITICAL VW + VM ETA + VV KEYS ARM REGRESSIONS PASSED", flush=True)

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
assert "ApplicationVersion      = 65" in mtxt
assert 'BuildVersion = "v1.0.4-VX-V65"' in mtxt
assert 'ViewProcessName         = "CarPlayVX.exe"' in mtxt
print("Manifest OK: CarPlay Ultra / V65 / 1.0.4-VX-V65 / CarPlayVX.exe", flush=True)

pkg_rel = {p.relative_to(pkg).as_posix(): p for p in pkg.rglob("*") if p.is_file()}
assert len(pkg_rel) == 17, sorted(pkg_rel)
mismatches = [rel for rel, p in pkg_rel.items() if not (app_folder / rel).is_file() or sha(p) != sha(app_folder / rel)]
assert not mismatches, mismatches
print(f"All {len(pkg_rel)} unpacked files byte-identical to build/pkg", flush=True)

qml = (pkg / "qml/main.qml").read_text(encoding="utf-8")
assert 'appVersion: "VX-V65"' in qml
for old in ("VK-V52", "VP-V57", "VM-V54", "VT-V61", "VU-V62", "VV-V63", "VW-V64"):
    assert old not in qml, old
assert (pkg / "qml/brand_logo.png").is_file() and (pkg / "qml/signature.png").is_file()
assert not (pkg / "qml/vocao_logo.png").exists()

binary_hits = {name: [] for name in (
    "displayPanels", "initialVideoStreams",
    "maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes",
)}
for p in pkg.rglob("*"):
    if p.is_file() and p.suffix.lower() in (".exe", ".dll"):
        data = p.read_bytes()
        for name in binary_hits:
            if name.encode() in data:
                binary_hits[name].append(p.name)
        for forbidden in (
            b"IdentificationInformation", b"StartRouteGuidanceUpdates", b"iAPSendMessage",
            b"carplay_route", b"route_showui", b"altScreenURLs", b"forceKeyFrame",
            b"rightAligned", b"URL_PRIME",
        ):
            assert forbidden not in data, (p, forbidden)
for name, hits in binary_hits.items():
    assert hits, f"missing binary marker: {name}"
print("Binary U10 + native ETA markers:", binary_hits, flush=True)
print("QML/logo/signature and forbidden-mechanism checks passed", flush=True)

out_dir.mkdir(parents=True, exist_ok=True)
final_vbf = out_dir / "31667039VX.vbf"
shutil.copy2(vbf_path, final_vbf)
zip_path = out_dir / "CarPlay_Ultra_VX_V65_31667039VX.zip"
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(final_vbf, "31667039VX.vbf")
with zipfile.ZipFile(zip_path) as z:
    assert z.namelist() == ["31667039VX.vbf"]
    assert hashlib.sha256(z.read("31667039VX.vbf")).hexdigest() == sha(final_vbf)
    assert z.testzip() is None

result = {
    "version": "VX/V65",
    "base": "VW/V64 = VK/V52 + U10 identity/direct showUI",
    "changes": "Approved VM/V54 ETA y/height + safeArea (128,6,384,405) for centred 300 px native cap + VV/V63 media-key re-check/re-apply only",
    "eta_boundary": "showETA=yes is native; arrival time and remaining distance are phone/Amap output, not separately forced by the car app",
    "tests": scenarios,
    "vbf": str(final_vbf),
    "vbf_size": final_vbf.stat().st_size,
    "vbf_sha256": sha(final_vbf),
    "zip": str(zip_path),
    "zip_size": zip_path.stat().st_size,
    "zip_sha256": sha(zip_path),
}
(R / "vx_v65_package_receipt.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
print("VX/V65 PACKAGE VERIFICATION ALL PASSED (NOT A REAL-CAR CLAIM)", flush=True)
