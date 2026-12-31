import os, re, sys, json, shutil, zipfile, hashlib, pathlib, subprocess, importlib.util

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
WF = ROOT / "work_final"
PY = sys.executable
spec = importlib.util.spec_from_file_location("bp", str(ROOT / "build_v30_4point_packages.py"))
bp = importlib.util.module_from_spec(spec); spec.loader.exec_module(bp)
VPY, VBF_PY = bp.VPY, bp.VBF_PY
LOGO_SHA = "4f40985233e62b9c471a056ca48bb5ce8156576570501b3381a581fd6d9d5630"
SIG_SHA = "c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c"
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

un_vbf = pathlib.Path(r"<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf")
up_zip = pathlib.Path(r"<LOCAL_USER>\Desktop\CarPlay_画布卡片微调_UP_V31\CarPlay_ULTRA_UP_V31.zip")
assert sha(un_vbf) == "a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2"
protected = {str(un_vbf): sha(un_vbf), str(up_zip): sha(up_zip)}

BUILD = ROOT / "uq_v32_pack_build"
if BUILD.exists(): shutil.rmtree(BUILD)
BUILD.mkdir(parents=True)
ref_app = bp.unpack_vbf(un_vbf, BUILD / "un_ref")
ref_files = sorted(p.relative_to(ref_app).as_posix() for p in ref_app.rglob("*") if p.is_file())
assert len(ref_files) == 19
assert sorted(p.name for p in ref_app.glob("*.exe")) == ["CarPlayUN.exe", "CarPlayUNBt.exe", "CarPlayUNRx.exe"]
assert (ref_app / "qml/brand.ini").read_bytes() == b"SL"
assert sha(ref_app / "qml/brand_logo.png") == LOGO_SHA

st = BUILD / "staging"
shutil.copytree(ref_app, st)
for p in list(st.glob("*.exe")): p.unlink()
new_exes = ["CarPlayUQ.exe", "CarPlayUQRx.exe"]
for n in new_exes:
    src = ROOT / "uq_v32_bins" / n
    assert src.is_file()
    shutil.copy2(src, st / n)
shutil.copyfile(WF / "qml/main.qml", st / "qml/main.qml")
manifest_bytes = bp.make_manifest("carplay ultra", 32, "v1.0.4-UQ-V32", "CarPlayUQ.exe")
(st / "ManifestFile.ini").write_bytes(manifest_bytes)
st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob("*") if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob("*.exe")) == sorted(new_exes)
assert not list(st.rglob("*Bt.exe"))
preserved = 0
for rel in st_files:
    if rel in ("ManifestFile.ini", "qml/main.qml") or rel.endswith(".exe"): continue
    assert (st / rel).read_bytes() == (ref_app / rel).read_bytes(), rel
    preserved += 1
assert preserved == 14
print("STAGING PASS: 18 app files = 14 preserved + 2 wired EXEs + manifest + QML")

raw_dir = BUILD / "raw"; raw_dir.mkdir()
pr = subprocess.run([VPY, "-B", VBF_PY, "pack", str(st), str(raw_dir), "--part", "31667039",
                     "--sw-version", "UQ", "--app-version", "v1.0.4-UQ-V32"], capture_output=True, text=True)
assert pr.returncode == 0, (pr.stdout, pr.stderr)
raw_vbfs = list(raw_dir.glob("*.vbf")); assert len(raw_vbfs) == 1
raw_vbf = raw_vbfs[0]

MATRIX = r'''
import sys
from pathlib import Path
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem
app = QGuiApplication(sys.argv)
eng = QQmlEngine()
qml_file = Path(sys.argv[1]) / "qml" / "main.qml"
comp = QQmlComponent(eng, QUrl.fromLocalFile(str(qml_file)))
assert comp.status() == QQmlComponent.Ready, [e.toString() for e in comp.errors()]
obj = comp.create(); assert obj is not None
ls = next((x for x in obj.findChildren(QQuickItem) if x.objectName() == "launchScreen"), None)
assert ls is not None
obj.setProperty("full", 1); obj.setProperty("now", 1); obj.setProperty("playing", 0); obj.setProperty("running", 1)
app.processEvents()
assert bool(ls.property("visible")) is True
assert obj.property("hint") == "正在唤醒主屏 CarPlay 画面…"
obj.setProperty("playing", 1); app.processEvents()
assert bool(ls.property("visible")) is False and obj.property("hint") == ""
obj.setProperty("now", 0); obj.setProperty("playing", 0); obj.setProperty("running", 0); app.processEvents()
assert bool(ls.property("visible")) is True
print("QML V32 WAKE MATRIX ALL PASS")
'''

def run_qml_tests(uapp, uroot, label):
    out = BUILD / f"qml_{label}"; out.mkdir(parents=True, exist_ok=True)
    psrc = (WF / "preview.py").read_text(encoding="utf-8")
    assert psrc.count("expected_ver = 'V30'") == 1
    psrc = psrc.replace("expected_ver = 'V30'", "expected_ver = 'V32'", 1)
    psrc = (psrc.replace("base = Path(__file__).resolve().parent", f'base = Path(r"{uapp}")', 1)
                .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
                .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
                .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wpy = out / "run_preview_v32.py"; wpy.write_text(psrc, encoding="utf-8")
    qr = subprocess.run([VPY, "-X", "utf8", str(wpy), "--test"], capture_output=True, text=True,
                        env=dict(os.environ, QT_QPA_PLATFORM="offscreen"), timeout=120)
    print(label, "QML preview:", qr.stdout.strip()[-700:])
    if qr.returncode: print(qr.stderr[-1500:])
    assert qr.returncode == 0 and qr.stdout.strip().endswith("OK")
    mpy = out / "wake_matrix.py"; mpy.write_text(MATRIX, encoding="utf-8")
    mr = subprocess.run([VPY, "-X", "utf8", str(mpy), str(uapp)], capture_output=True, text=True,
                        env=dict(os.environ, QT_QPA_PLATFORM="offscreen"), timeout=120)
    assert mr.returncode == 0 and "QML V32 WAKE MATRIX ALL PASS" in mr.stdout, (mr.stdout, mr.stderr)
    assert len([p for p in uroot.rglob("*") if p.is_file()]) == 21


def verify(vbf_path, label):
    print(f"\n--- VERIFY {label}: {vbf_path} ---")
    spec2 = importlib.util.spec_from_file_location("vbfmod_" + label, VBF_PY)
    vm = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(vm)
    hdr, fields, mods, payload = vm.check(vbf_path.read_bytes())
    assert re.search(r'sw_version\s*=\s*"UQ"\s*;', hdr)
    assert re.search(r'sw_part_number\s*=\s*"31667039"\s*;', hdr)
    inf = subprocess.run([VPY, "-B", VBF_PY, "info", str(vbf_path)], capture_output=True, text=True)
    assert inf.returncode == 0 and "checksums, offsets and sizes all agree" in inf.stdout, (inf.stdout, inf.stderr)
    assert '"31667039"' in inf.stdout and '"UQ"' in inf.stdout
    uroot = BUILD / f"verify_{label}"
    if uroot.exists(): shutil.rmtree(uroot)
    uapp = bp.unpack_vbf(vbf_path, uroot)
    all_files = [p for p in uroot.rglob("*") if p.is_file()]
    assert len(all_files) == 21, len(all_files)
    app_rel = sorted(p.relative_to(uapp).as_posix() for p in uapp.rglob("*") if p.is_file())
    assert app_rel == st_files and len(app_rel) == 18
    for rel in app_rel:
        assert (uapp / rel).read_bytes() == (st / rel).read_bytes(), rel
    assert sorted(p.name for p in uapp.glob("*.exe")) == sorted(new_exes)
    assert not list(uapp.rglob("*Bt.exe")) and not list(uapp.rglob("SensusCarPlay*.exe"))
    for n in new_exes:
        assert (uapp / n).read_bytes() == (ROOT / "uq_v32_bins" / n).read_bytes()
    for rel in app_rel:
        if rel in ("ManifestFile.ini", "qml/main.qml") or rel.endswith(".exe"): continue
        assert (uapp / rel).read_bytes() == (ref_app / rel).read_bytes(), rel
    assert (uapp / "qml/brand.ini").read_bytes() == b"SL"
    assert sha(uapp / "qml/brand_logo.png") == LOGO_SHA
    assert sha(uapp / "qml/signature.png") == SIG_SHA
    assert 'property string version: "V32"' in (uapp / "qml/main.qml").read_text(encoding="utf-8")
    mb = (uapp / "ManifestFile.ini").read_bytes(); assert mb == manifest_bytes and mb.startswith(b"\xff\xfe")
    mt = mb[2:].decode("utf-16-le")
    assert "\r" not in mt and mt.count('"carplay ultra"') >= 38
    assert re.search(r'ViewProcessName\s*=\s*"CarPlayUQ\.exe"', mt)
    assert re.search(r"ApplicationVersion\s*=\s*32\b", mt) and "v1.0.4-UQ-V32" in mt
    assert "0x000000B9" in mt and "0x000000E9" not in mt and "ServiceProcessName" not in mt
    assert "CarPlayUN" not in mt and "CarPlayUP" not in mt
    view = (uapp / "CarPlayUQ.exe").read_bytes(); rx = (uapp / "CarPlayUQRx.exe").read_bytes()
    assert "CarPlayUQRx.exe".encode("utf-16-le") in view
    assert "CarPlayUQBt.exe".encode("utf-16-le") not in view and b"CarPlayUQBt.exe" not in view
    assert b"uv=p*vec2(.5,-.5)+.5;" in view and b"0.97167056" not in view
    assert b"maneuverLayout=topAligned" in rx and b"showETA=yes" in rx and b"showSpeedLimit=no" in rx
    assert b"suggestUI" in rx and b"maps:/car/instrumentcluster" in rx
    data_files = list((uroot / "HDD3/Qt/0x000000B9/data").rglob("*"))
    assert len([p for p in data_files if p.is_file()]) == 1
    sd = uroot / "SD"
    assert sorted(p.relative_to(sd).as_posix() for p in sd.rglob("*") if p.is_file()) == ["Qt/APPICON/0x000000B9001.png", "Qt/OTAICON/0x000000B9001.png"]
    run_qml_tests(uapp, uroot, label)
    print(label, "VBF + 21 files + wired-only + manifest + QML: PASS")

verify(raw_vbf, "raw")

desk = pathlib.Path(r"<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32")
assert not desk.exists(), f"refuse to overwrite existing delivery folder: {desk}"
desk.mkdir(parents=True)
dst_vbf = desk / "31667039UQ.vbf"
dst_vbf.write_bytes(raw_vbf.read_bytes()); assert sha(dst_vbf) == sha(raw_vbf)
zip_path = desk / "CarPlay_ULTRA_UQ_V32.zip"
with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    zf.write(dst_vbf, arcname="31667039UQ.vbf")
with zipfile.ZipFile(zip_path, "r") as zf:
    assert zf.namelist() == ["31667039UQ.vbf"] and zf.testzip() is None
    assert hashlib.sha256(zf.read("31667039UQ.vbf")).hexdigest() == sha(dst_vbf)
verify(dst_vbf, "desktop_final")

for p, old in protected.items(): assert sha(p) == old, f"protected package changed: {p}"
result = {
    "tag": "UQ", "version": 32, "wired_only": True, "bt_in_package": False,
    "app_files": 18, "vbf_files": 21, "main_fps": 50, "cluster_fps": 30,
    "vbf_path": str(dst_vbf), "vbf_size": dst_vbf.stat().st_size, "vbf_sha256": sha(dst_vbf),
    "zip_path": str(zip_path), "zip_size": zip_path.stat().st_size, "zip_sha256": sha(zip_path),
    "view_sha256": sha(ROOT / "uq_v32_bins/CarPlayUQ.exe"),
    "rx_sha256": sha(ROOT / "uq_v32_bins/CarPlayUQRx.exe"),
}
(ROOT / "uq_v32_delivery_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n=== UQ G5 PACKAGING + DOUBLE UNPACK + QML ALL PASSED ===")
print(json.dumps(result, ensure_ascii=False, indent=2))
