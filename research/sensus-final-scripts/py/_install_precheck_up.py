import pathlib, hashlib, subprocess, importlib.util, shutil, difflib, re

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
spec = importlib.util.spec_from_file_location("bp", str(ROOT / "build_v30_4point_packages.py"))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)

sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
un_vbf = pathlib.Path(r"<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf")
up_dir = pathlib.Path(r"<LOCAL_USER>\Desktop\CarPlay_画布卡片微调_UP_V31")
up_vbf = up_dir / "31667039UP.vbf"
up_zip = up_dir / "CarPlay_ULTRA_UP_V31.zip"

print("=== 1. File identity check (desktop vs delivered cloud copy) ===")
print("Desktop UP vbf size:", up_vbf.stat().st_size, "sha256:", sha(up_vbf))
assert sha(up_vbf) == "43a64dc0803e70931558762a46d6d5f7e62936ff4ed79c5d318f8106c9a080eb"
assert sha(up_zip) == "064773c065306f0eec974892bfb26b09cdc1c884d4637fb42d84b535527e2830"
print("Desktop UP matches delivered cloud package byte-for-byte: OK")

base_cmp = ROOT / "install_precheck"
if base_cmp.exists():
    shutil.rmtree(base_cmp)
base_cmp.mkdir(parents=True)

for label, vbf in [("UN(installed-golden)", un_vbf), ("UP(new)", up_vbf)]:
    r = subprocess.run([bp.VPY, "-B", bp.VBF_PY, "info", str(vbf)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    print(f"\n=== vbf.py info {label} ===")
    # print non-huge lines (skip long block tables if any)
    lines = r.stdout.splitlines()
    for ln in lines:
        if len(ln) < 220:
            print(ln)
    print("last line:", lines[-1] if lines else "")

un_app = bp.unpack_vbf(un_vbf, base_cmp / "un")
up_app = bp.unpack_vbf(up_vbf, base_cmp / "up")

print("\n=== 2. Manifest field-by-field diff (UN vs UP) ===")
mt_un = (un_app / "ManifestFile.ini").read_bytes()[2:].decode("utf-16-le")
mt_up = (up_app / "ManifestFile.ini").read_bytes()[2:].decode("utf-16-le")
# Ignore localized section blocks for diff readability; inspect [Common] block fully
sec_un = mt_un.split("[ApplicationNameARABIC]")[0]
sec_up = mt_up.split("[ApplicationNameARABIC]")[0]
print("--- UN Common ---")
print(sec_un)
print("--- UP Common ---")
print(sec_up)
print("--- Common block diff lines ---")
for ln in difflib.unified_diff(sec_un.splitlines(), sec_up.splitlines(), lineterm="", n=0):
    if ln.startswith(("---", "+++", "@@")):
        continue
    print(ln)

# Verify ALL localized ApplicationName lines are identical
assert mt_un.count('ApplicationName') == mt_up.count('ApplicationName')
loc_un = [l for l in mt_un.splitlines() if "ApplicationName" in l]
loc_up = [l for l in mt_up.splitlines() if "ApplicationName" in l]
assert loc_un == loc_up, "ApplicationName localized lines differ from UN!"

print("\n=== 3. File set comparison ===")
all_un = sorted(p.relative_to(base_cmp / "un").as_posix() for p in (base_cmp / "un").rglob("*") if p.is_file())
all_up = sorted(p.relative_to(base_cmp / "up").as_posix() for p in (base_cmp / "up").rglob("*") if p.is_file())
print("UN total files:", len(all_un), "UP total files:", len(all_up))
assert len(all_up) == 22
non_exe_un = [x for x in all_un if not x.lower().endswith(".exe")]
non_exe_up = [x for x in all_up if not x.lower().endswith(".exe")]
assert non_exe_un == non_exe_up, (non_exe_un, non_exe_up)
print("Non-EXE paths identical between UN and UP:", len(non_exe_up), "entries")
print("UP EXEs:", sorted(x for x in all_up if x.lower().endswith(".exe")))

# data/placeholder.txt and SD files byte identical
root_un = base_cmp / "un"
root_up = base_cmp / "up"
for p in root_un.rglob("*"):
    if p.is_file() and p.parent != un_app or (p.is_file() and p.suffix.lower() != ".exe" and p.name != "ManifestFile.ini"):
        rel = p.relative_to(root_un)
        q = root_up / rel
        assert q.is_file() and q.read_bytes() == p.read_bytes(), f"Non-app/common mismatch {rel}"
print("data/ and SD/ and all non-replaced files byte-identical to UN: OK")

print("\n=== 4. Ledger history check for UP / O suffix ===")
ledger = pathlib.Path(r"<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md").read_text(encoding="utf-8")
for kw in ["UP", "UO", "数据无法读取"]:
    hits = [l.strip() for l in ledger.splitlines() if kw in l]
    print(f"--- ledger lines mentioning {kw!r} (last 6) ---")
    for h in hits[-6:]:
        print(" ", h[:260])
print("\nALL INSTALL PRECHECKS PASSED")
