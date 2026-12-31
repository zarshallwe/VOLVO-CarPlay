import os, re, json, shutil, zipfile, subprocess, importlib.util, hashlib
from pathlib import Path

ROOT = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
WF = ROOT / "work_final"
VPY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"
VBF_PY = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py"

spec = importlib.util.spec_from_file_location("bp", str(ROOT / "build_v30_4point_packages.py"))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)

UN_VBF = Path(r"<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf")
UN_VBF_SHA = "a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2"
assert bp.shaf(UN_VBF) == UN_VBF_SHA

DESK_OUT = Path(r"<LOCAL_USER>\Desktop\CarPlay_画布卡片微调_UP_V31")
if DESK_OUT.exists():
    # Safety: only remove if it contains only our known interrupted leftovers
    items = list(DESK_OUT.iterdir())
    allowed = {"31667039UP.vbf", "CarPlay_ULTRA_UP_V31.zip"}
    assert all(p.name in allowed and p.is_file() for p in items), f"Unexpected files in DESK_OUT: {[p.name for p in items]}"
    shutil.rmtree(DESK_OUT)
DESK_OUT.mkdir(parents=True)

WORK = ROOT / "up_v31_pack_final"
if WORK.exists():
    shutil.rmtree(WORK)
WORK.mkdir(parents=True)

# 1. Fresh unpack UN as golden self resource base
ref_app = bp.unpack_vbf(UN_VBF, WORK / "un_ref")
ref_files = sorted(p.relative_to(ref_app) for p in ref_app.rglob("*") if p.is_file())
assert len(ref_files) == 19, f"UN ref app file count {len(ref_files)}"

# 2. Build clean staging
staging_root = WORK / "staging"
st_app = staging_root / "HDD3" / "Qt" / "0x000000B9" / "app"
shutil.copytree(ref_app, st_app)
# Remove ALL old UN exes FIRST
for p in list(st_app.rglob("*.exe")):
    p.unlink()
# Put 3 new UP exes
bin_src = ROOT / "up_v31_bins"
for nm in ("CarPlayUP.exe", "CarPlayUPRx.exe", "CarPlayUPBt.exe"):
    shutil.copy2(bin_src / nm, st_app / nm)
# Only overwrite main.qml (keep brand.ini, brand_logo.png, signature.png from UN untouched)
shutil.copy2(WF / "qml" / "main.qml", st_app / "qml" / "main.qml")
# Write exact Manifest
manifest_bytes = bp.make_manifest("carplay ultra", 31, "v1.0.4-UP-V31", "CarPlayUP.exe")
(st_app / "ManifestFile.ini").write_bytes(manifest_bytes)

# Also stage non-app VBF files matching UN reference (placeholder.txt and SD icons)
un_full_root = WORK / "un_ref"
for extra in [Path("HDD3/Qt/0x000000B9/data/placeholder.txt"),
              Path("SD/Qt/APPICON/0x000000B9001.png"),
              Path("SD/Qt/OTAICON/0x000000B9001.png")]:
    dst = staging_root / extra
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(un_full_root / extra, dst)

st_files = sorted(p.relative_to(st_app) for p in st_app.rglob("*") if p.is_file())
assert len(st_files) == 19, f"staging app files {len(st_files)}"
# staging package dir for pack: vbf.py pack expects the app dir (like previous builds) - check how pack works with structure
# From summary: [VPY, '-B', VBF_PY, 'pack', str(st_app), str(out_dir), ...] packs 22 files (auto wraps into HDD3/Qt/0x000000B9/app + SD icons)
pack_in = WORK / "pack_in_app"
shutil.copytree(st_app, pack_in)
# Verify pack_in_app contains exactly the 19 files
assert len([p for p in pack_in.rglob("*") if p.is_file()]) == 19

def run_qml_test_on_app(app_dir: Path, tag: str):
    out_dir = WORK / f"qml_test_{tag}"
    src = (WF / "preview.py").read_text(encoding="utf-8")
    src = (src.replace("base = Path(__file__).resolve().parent", f'base = Path(r"{app_dir}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out_dir}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    out_dir.mkdir(parents=True, exist_ok=True)
    wpy = out_dir / "run_test.py"
    src = src.replace("expected_ver = 'V30'", "expected_ver = 'V31'")
    assert "expected_ver = 'V31'" in src
    wpy.write_text(src, encoding="utf-8")
    rr = subprocess.run([VPY, "-X", "utf8", str(wpy), "--test"], capture_output=True, text=True,
                        env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
    assert rr.returncode == 0 and rr.stdout.strip().endswith("OK"), (tag, rr.stdout[-800:], rr.stderr[-800:])
    return rr.stdout.strip()

print("Running QML engine test on staging main.qml (V31)...", flush=True)
res = run_qml_test_on_app(st_app, "staging")
print("staging QML test OK:", res.splitlines()[-3:], flush=True)

# 3. Pack VBF
pack_out = WORK / "pack_out"
pack_out.mkdir()
r = subprocess.run([VPY, "-B", VBF_PY, "pack", str(pack_in), str(pack_out),
                    "--part", "31667039", "--sw-version", "UP", "--app-version", "v1.0.4-UP-V31"],
                   capture_output=True, text=True)
print("pack rc:", r.returncode)
print("pack stdout:", r.stdout[-1500:])
print("pack stderr:", r.stderr[-1000:])
assert r.returncode == 0, "vbf.py pack failed"
vbf_candidates = list(pack_out.rglob("*.vbf"))
assert len(vbf_candidates) == 1, f"expected 1 vbf in pack_out, got {vbf_candidates}"
raw_vbf = vbf_candidates[0]
print("Packed VBF:", raw_vbf, raw_vbf.stat().st_size, "B")

# 4. Full independent verification on unpacked VBF
info = subprocess.run([VPY, "-B", VBF_PY, "info", str(raw_vbf)], capture_output=True, text=True)
assert info.returncode == 0, (info.stdout, info.stderr)
assert "checksums, offsets and sizes all agree" in info.stdout
assert 'sw_part_number           "31667039"' in info.stdout
assert 'sw_version               "UP"' in info.stdout
assert "CarPlayUN" not in info.stdout and "SensusCarPlay.exe" not in info.stdout
print("vbf info checksums & metadata: OK")

ver_unpack = WORK / "verify_unpack"
unpacked_app = bp.unpack_vbf(raw_vbf, ver_unpack)
all_unpacked = sorted(p for p in ver_unpack.rglob("*") if p.is_file())
assert len(all_unpacked) == 22, f"unpacked VBF file count = {len(all_unpacked)} (expected 22)"
app_unpacked_files = sorted(p.relative_to(unpacked_app) for p in unpacked_app.rglob("*") if p.is_file())
assert len(app_unpacked_files) == 19

# Byte-identical with staging for every corresponding file
for rel in app_unpacked_files:
    assert (unpacked_app / rel).read_bytes() == (st_app / rel).read_bytes(), f"unpacked differs from staging: {rel}"
# And non-app files match UN reference
for extra in [Path("HDD3/Qt/0x000000B9/data/placeholder.txt"),
              Path("SD/Qt/APPICON/0x000000B9001.png"),
              Path("SD/Qt/OTAICON/0x000000B9001.png")]:
    assert (ver_unpack / extra).read_bytes() == (un_full_root / extra).read_bytes(), f"extra file mismatch: {extra}"

# EXE hygiene inside package
exes_in_pkg = sorted(p.name for p in unpacked_app.rglob("*.exe"))
assert exes_in_pkg == ["CarPlayUP.exe", "CarPlayUPBt.exe", "CarPlayUPRx.exe"], exes_in_pkg
print("EXEs inside VBF:", exes_in_pkg, "-> OK")

# Manifest checks
mraw = (unpacked_app / "ManifestFile.ini").read_bytes()
assert mraw.startswith(b"\xff\xfe") and b"\r" not in mraw
mtext = mraw[2:].decode("utf-16-le")
assert mtext.count('ApplicationName') >= 38
anames = re.findall(r'^\s*ApplicationName\s*=\s*"([^"]*)"', mtext, flags=re.M)
assert len(anames) == 38 and all(x == "carplay ultra" for x in anames), (len(anames), set(anames))
assert re.search(r'^\s*ApplicationVersion\s*=\s*31\s*$', mtext, flags=re.M), "ApplicationVersion != 31"
assert 'BuildVersion = "v1.0.4-UP-V31"' in mtext
assert 'ViewProcessName         = "CarPlayUP.exe"' in mtext or re.search(r'ViewProcessName\s*=\s*"CarPlayUP\.exe"', mtext)
assert 'PackageID               = 0x000000B9' in mtext
assert "0x000000E9" not in mtext and "ServiceProcessName" not in mtext
assert 'PartNumber              = "49000185AA"' in mtext and 'LegacyName              = "SensusCarPlay"' in mtext
print("Manifest assertions (38x carplay ultra, AppVer=31, ViewProcessName=CarPlayUP.exe, B9, no E9): OK")

# Preserved assets byte-identical with UN ref
changed_or_special = {Path("qml/main.qml"), Path("ManifestFile.ini"),
                      Path("CarPlayUP.exe"), Path("CarPlayUPRx.exe"), Path("CarPlayUPBt.exe")}
preserved_count = 0
for rel in app_unpacked_files:
    if rel not in changed_or_special:
        assert rel in ref_files, f"new unexpected file {rel}"
        assert (unpacked_app / rel).read_bytes() == (ref_app / rel).read_bytes(), f"preserved file changed vs UN: {rel}"
        preserved_count += 1
assert preserved_count == 14, preserved_count
assert (unpacked_app / "qml/brand.ini").read_bytes() == b"SL"
assert bp.shaf(unpacked_app / "qml/brand_logo.png") == bp.SELF_LOGO_SHA
assert bp.shaf(unpacked_app / "qml/signature.png") == bp.SIG_SHA
print("14 preserved files byte-identical with UN (brand.ini=SL, Volvo centered logo, icons): OK")

# QML content and engine test on the unpacked package itself
qml_text = (unpacked_app / "qml/main.qml").read_text(encoding="utf-8")
assert 'property string version: "V31"' in qml_text
assert "正在唤醒主屏 CarPlay 画面…" in qml_text
qres = run_qml_test_on_app(unpacked_app, "unpacked_vbf")
print("unpacked VBF main.qml Qt engine test: OK")

# 5. Write final deliverables to clean desktop folder (only AFTER all checks pass)
final_vbf = DESK_OUT / "31667039UP.vbf"
shutil.copy2(raw_vbf, final_vbf)
assert bp.shaf(final_vbf) == bp.shaf(raw_vbf)

zip_path = DESK_OUT / "CarPlay_ULTRA_UP_V31.zip"
with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    zf.write(final_vbf, arcname="31667039UP.vbf")
with zipfile.ZipFile(zip_path, "r") as zf:
    assert zf.namelist() == ["31667039UP.vbf"]
    assert zf.testzip() is None
    assert zf.read("31667039UP.vbf") == final_vbf.read_bytes()

# Final UN untouched check
assert bp.shaf(UN_VBF) == UN_VBF_SHA
print("=== FINAL DELIVERABLES VERIFIED ===")
print("VBF:", final_vbf, final_vbf.stat().st_size, "B", "SHA256:", bp.shaf(final_vbf))
print("ZIP:", zip_path, zip_path.stat().st_size, "B", "SHA256:", bp.shaf(zip_path))
print("UN rollback VBF intact:", UN_VBF, "SHA256:", bp.shaf(UN_VBF))
