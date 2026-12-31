import os, re, sys, json, shutil, zipfile, hashlib, pathlib, subprocess, importlib.util

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
WF = ROOT / "work_final"
spec = importlib.util.spec_from_file_location("bp", str(ROOT / "build_v30_4point_packages.py"))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)

VPY, VBF_PY = bp.VPY, bp.VBF_PY
SELF_LOGO_SHA = bp.SELF_LOGO_SHA if hasattr(bp, "SELF_LOGO_SHA") else "4f40985233e62b9c471a056ca48bb5ce8156576570501b3381a581fd6d9d5630"
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

un_vbf = pathlib.Path(r"<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf")
assert sha(un_vbf) == "a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2"

BUILD = ROOT / "up_v31_pack_build"
if BUILD.exists():
    shutil.rmtree(BUILD)
BUILD.mkdir(parents=True)

# 1. Fresh unpack UN as reference (for preserved files + staging base)
ref_root = BUILD / "un_ref_unpack"
ref_app = bp.unpack_vbf(un_vbf, ref_root)
ref_files = sorted(p.relative_to(ref_app).as_posix() for p in ref_app.rglob("*") if p.is_file())
print("UN ref app file count:", len(ref_files))
assert len(ref_files) == 19, ref_files
un_exes_in_ref = sorted(p.name for p in ref_app.glob("*.exe"))
print("UN ref EXEs:", un_exes_in_ref)
assert len(un_exes_in_ref) == 3
print("UN ref brand.ini:", (ref_app / "qml/brand.ini").read_bytes())
assert (ref_app / "qml/brand.ini").read_bytes() == b"SL"
logo_ref_sha = sha(ref_app / "qml/brand_logo.png")
print("UN ref brand_logo.png sha:", logo_ref_sha, "(SELF_LOGO_SHA =", SELF_LOGO_SHA, ")")
assert logo_ref_sha == SELF_LOGO_SHA, "UN logo is not self Volvo centered logo?"

# 2. Build staging (app content, 19 files)
st = BUILD / "staging"
shutil.copytree(ref_app, st)
for p in list(st.glob("*.exe")):
    p.unlink()

up_bins = ROOT / "up_v31_bins"
new_exes = ["CarPlayUP.exe", "CarPlayUPRx.exe", "CarPlayUPBt.exe"]
for n in new_exes:
    src_b = up_bins / n
    assert src_b.is_file()
    shutil.copy2(src_b, st / n)

# Only overwrite qml/main.qml (brand_logo.png, brand.ini, signature.png all already correct from UN!)
shutil.copyfile(WF / "qml/main.qml", st / "qml/main.qml")
manifest_bytes = bp.make_manifest("carplay ultra", 31, "v1.0.4-UP-V31", "CarPlayUP.exe")
(st / "ManifestFile.ini").write_bytes(manifest_bytes)

st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob("*") if p.is_file())
assert len(st_files) == 19, st_files
assert sorted(p.name for p in st.glob("*.exe")) == sorted(new_exes)

changed_expected = {"ManifestFile.ini", "qml/main.qml"} | set(new_exes)
# Note: old UN exe names were removed and replaced by new names; non-EXE, non-manifest, non-qml files must ALL match ref byte-for-byte!
preserved_count = 0
for rel in st_files:
    if rel in ("ManifestFile.ini", "qml/main.qml") or rel.endswith(".exe"):
        continue
    assert (st / rel).read_bytes() == (ref_app / rel).read_bytes(), f"Preserved file changed unexpectedly: {rel}"
    preserved_count += 1
assert preserved_count == 14, preserved_count
print("Staging 19 files verified: 3 new UP EXEs, 14 preserved byte-identical files, new qml + new manifest.")

# 3. Pack VBF
raw_dir = BUILD / "raw"
raw_dir.mkdir()
pr = subprocess.run([VPY, "-B", VBF_PY, "pack", str(st), str(raw_dir), "--part", "31667039",
                     "--sw-version", "UP", "--app-version", "v1.0.4-UP-V31"], capture_output=True, text=True)
assert pr.returncode == 0, (pr.stdout, pr.stderr)
raw_vbfs = list(raw_dir.glob("*.vbf"))
assert len(raw_vbfs) == 1, raw_vbfs
raw_vbf = raw_vbfs[0]

def check_vbf_and_run_tests(vbf_path: pathlib.Path, label: str):
    print(f"\n--- Full check for {label}: {vbf_path.name} ---", flush=True)
    # vbf.py info
    inf = subprocess.run([VPY, "-B", VBF_PY, "info", str(vbf_path)], capture_output=True, text=True)
    assert inf.returncode == 0, (inf.stdout, inf.stderr)
    info_lines = [l for l in inf.stdout.splitlines() if l.strip()]
    print("info last line:", info_lines[-1])
    assert info_lines[-1].strip() == "checksums, offsets and sizes all agree"
    assert '"31667039"' in inf.stdout and '"UP"' in inf.stdout, inf.stdout[-500:]

    # Independent fresh unpack
    uroot = BUILD / f"verify_{label}"
    if uroot.exists():
        shutil.rmtree(uroot)
    uapp = bp.unpack_vbf(vbf_path, uroot)
    all_files = [p for p in uroot.rglob("*") if p.is_file()]
    assert len(all_files) == 22, f"Expected 22 files in VBF, got {len(all_files)}"
    app_rel = sorted(p.relative_to(uapp).as_posix() for p in uapp.rglob("*") if p.is_file())
    assert len(app_rel) == 19 and app_rel == st_files
    for rel in app_rel:
        assert (uapp / rel).read_bytes() == (st / rel).read_bytes(), f"Unpack vs staging byte mismatch: {rel}"

    exes = sorted(p.name for p in uapp.glob("*.exe"))
    assert exes == sorted(new_exes), f"Bad EXE set in VBF: {exes}"
    for n in new_exes:
        assert (uapp / n).read_bytes() == (up_bins / n).read_bytes()
    for rel in st_files:
        if rel in ("ManifestFile.ini", "qml/main.qml") or rel.endswith(".exe"):
            continue
        assert (uapp / rel).read_bytes() == (ref_app / rel).read_bytes()

    assert (uapp / "qml/brand.ini").read_bytes() == b"SL"
    assert sha(uapp / "qml/brand_logo.png") == SELF_LOGO_SHA
    qml_txt = (uapp / "qml/main.qml").read_text(encoding="utf-8")
    assert '"V31"' in qml_txt

    # Manifest assertions
    mb = (uapp / "ManifestFile.ini").read_bytes()
    assert mb == manifest_bytes, "Unpacked manifest bytes != bp.make_manifest output!"
    assert mb.startswith(b"\xff\xfe")
    mt = mb[2:].decode("utf-16-le")
    assert "\r" not in mt, "CR found in manifest text"
    assert mt.count('"carplay ultra"') >= 38, mt.count('"carplay ultra"')
    assert re.search(r'ViewProcessName\s*=\s*"CarPlayUP\.exe"', mt), "ViewProcessName mismatch"
    assert re.search(r"ApplicationVersion\s*=\s*31\b", mt), "ApplicationVersion != 31"
    assert "v1.0.4-UP-V31" in mt
    assert "0x000000B9" in mt and "0x000000E9" not in mt
    assert "ServiceProcessName" not in mt
    assert "CarPlayUN" not in mt

    # a) Run real Qt QML engine preview.py --test (expected_ver patched to V31)
    out_test = BUILD / f"qml_test_{label}"
    out_test.mkdir(parents=True, exist_ok=True)
    psrc = (WF / "preview.py").read_text(encoding="utf-8")
    assert psrc.count("expected_ver = 'V30'") == 1
    psrc = psrc.replace("expected_ver = 'V30'", "expected_ver = 'V31'", 1)
    psrc = (psrc.replace("base = Path(__file__).resolve().parent", f'base = Path(r"{uapp}")', 1)
                .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out_test}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
                .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
                .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wpy = out_test / "run_test_v31.py"
    wpy.write_text(psrc, encoding="utf-8")
    qr = subprocess.run([VPY, "-X", "utf8", str(wpy), "--test"], capture_output=True, text=True,
                        env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
    print("preview.py --test rc:", qr.returncode, "stdout tail:", qr.stdout.strip()[-80:])
    if qr.returncode != 0:
        print("preview stderr:", qr.stderr[-1200:])
    assert qr.returncode == 0 and qr.stdout.strip().endswith("OK"), "preview.py QML test failed!"

    # b) Dedicated QML wake-up black-screen state matrix test via real Qt QML engine
    matrix_py = out_test / "test_wake_matrix.py"
    matrix_code = '''
import sys, os
from pathlib import Path
from PySide6.QtCore import QUrl, QCoreApplication
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
app = QGuiApplication(sys.argv)
eng = QQmlEngine()
qml_file = Path(sys.argv[1]) / "qml" / "main.qml"
comp = QQmlComponent(eng, QUrl.fromLocalFile(str(qml_file)))
assert comp.status() == QQmlComponent.Ready, [e.toString() for e in comp.errors()]
obj = comp.create()
assert obj is not None
def find_by_name(item, name):
    if item.objectName() == name:
        return item
    for c in item.findChildren(type(item)):
        pass
    # recursive QQuickItem search
    from PySide6.QtQuick import QQuickItem
    for ch in item.findChildren(QQuickItem):
        if ch.objectName() == name:
            return ch
    return None
from PySide6.QtQuick import QQuickItem
ls = None
for ch in obj.findChildren(QQuickItem):
    if ch.objectName() == "launchScreen":
        ls = ch
        break
assert ls is not None, "launchScreen not found"

# Scenario B: RECORD arrived (now=1), big full window (full=1), first frame NOT yet decoded (playing=0)
obj.setProperty("full", 1); obj.setProperty("now", 1); obj.setProperty("playing", 0); obj.setProperty("running", 1)
app.processEvents()
hint_b = obj.property("hint")
vis_b = ls.isVisible() or ls.property("visible")
print("Scenario B (now=1, playing=0): launchScreen.visible =", vis_b, "hint =", repr(hint_b))
assert bool(vis_b) is True, "launchScreen MUST be visible to prevent pure black screen before first frame!"
assert obj.property("hint") == "正在唤醒主屏 CarPlay 画面…", obj.property("hint")

# Scenario C: First frame decoded (playing=1) -> switch to fullscreen CarPlay video rect, hide launch page
obj.setProperty("playing", 1)
app.processEvents()
print("Scenario C (now=1, playing=1): launchScreen.visible =", ls.property("visible"), "hint =", repr(obj.property("hint")))
assert bool(ls.property("visible")) is False, "launchScreen must hide once live video is playing!"
assert obj.property("hint") == ""

# Scenario D: Cold start before session RECORD (now=0, playing=0) -> launch page visible, no pure black
obj.setProperty("now", 0); obj.setProperty("playing", 0); obj.setProperty("running", 0)
app.processEvents()
print("Scenario D (now=0, playing=0): launchScreen.visible =", ls.property("visible"))
assert bool(ls.property("visible")) is True
print("QML WAKE MATRIX ALL PASS")
'''
    matrix_py.write_text(matrix_code, encoding="utf-8")
    mr = subprocess.run([VPY, "-X", "utf8", str(matrix_py), str(uapp)], capture_output=True, text=True,
                        env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
    print("wake matrix stdout:", mr.stdout.strip())
    if mr.returncode != 0:
        print("wake matrix stderr:", mr.stderr[-1200:])
    assert mr.returncode == 0 and "QML WAKE MATRIX ALL PASS" in mr.stdout
    # Confirm unpack tree STILL untouched 22 files after tests (no stray files written inside uapp)
    assert len([p for p in uroot.rglob("*") if p.is_file()]) == 22
    return True

# Verify raw pack first
check_vbf_and_run_tests(raw_vbf, "raw")

# 4. Deliver to Desktop clean folder
desk = pathlib.Path(r"<LOCAL_USER>\Desktop\CarPlay_画布卡片微调_UP_V31")
desk.mkdir(parents=True, exist_ok=True)
for old in desk.iterdir():
    if old.is_file() and (old.suffix.lower() in (".vbf", ".zip", ".txt")):
        old.unlink()

dst_vbf = desk / "31667039UP.vbf"
dst_vbf.write_bytes(raw_vbf.read_bytes())
assert sha(dst_vbf) == sha(raw_vbf)

# Zip with ONLY ASCII vbf inside
zip_path = desk / "CarPlay_ULTRA_UP_V31.zip"
if zip_path.exists():
    zip_path.unlink()
with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    zf.write(dst_vbf, arcname="31667039UP.vbf")
with zipfile.ZipFile(zip_path, "r") as zf:
    assert zf.namelist() == ["31667039UP.vbf"]
    assert hashlib.sha256(zf.read("31667039UP.vbf")).hexdigest() == sha(raw_vbf)

# Final independent check on the ACTUAL desktop .vbf file to be uploaded
check_vbf_and_run_tests(dst_vbf, "desktop_final")
assert sha(un_vbf) == "a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2", "UN rollback VBF modified!"

result = {
    "vbf_path": str(dst_vbf),
    "vbf_size": dst_vbf.stat().st_size,
    "vbf_sha256": sha(dst_vbf),
    "zip_path": str(zip_path),
    "zip_size": zip_path.stat().st_size,
    "zip_sha256": sha(zip_path),
}
(ROOT / "up_v31_delivery_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n=== G5 PACKAGING + FULL CHECK PASSED ===")
print(json.dumps(result, ensure_ascii=False, indent=2))
