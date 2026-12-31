import pathlib, hashlib, importlib.util
ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
spec = importlib.util.spec_from_file_location("bp", str(ROOT / "build_v30_4point_packages.py"))
bp = importlib.util.module_from_spec(spec); spec.loader.exec_module(bp)
base_cmp = ROOT / "install_precheck"
un_root = base_cmp / "un"; up_root = base_cmp / "up"
un_app = un_root / "HDD3/Qt/0x000000B9/app"; up_app = up_root / "HDD3/Qt/0x000000B9/app"
all_un = sorted(p.relative_to(un_root).as_posix() for p in un_root.rglob("*") if p.is_file())
all_up = sorted(p.relative_to(up_root).as_posix() for p in up_root.rglob("*") if p.is_file())
assert len(all_up) == 22 and len(all_un) == 22
non_exe_un = sorted(x for x in all_un if not x.lower().endswith(".exe"))
non_exe_up = sorted(x for x in all_up if not x.lower().endswith(".exe"))
assert non_exe_un == non_exe_up
print("Non-EXE file paths identical (19 paths):", len(non_exe_up))
same_count = 0
for rel in non_exe_up:
    rel_p = pathlib.PurePosixPath(rel)
    if rel_p.name in ("ManifestFile.ini", "main.qml"):
        continue
    assert (un_root / rel).read_bytes() == (up_root / rel).read_bytes(), f"unexpected diff: {rel}"
    same_count += 1
print("Byte-identical preserved files vs installed UN:", same_count, "(expected 14 in app + 3 data/SD = 17)")
assert same_count == 17, same_count

ledger = pathlib.Path(r"<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md").read_text(encoding="utf-8")
for kw in ["数据无法读取", "UH", "UN / V30", "UP / V31"]:
    hits = [l.strip() for l in ledger.splitlines() if kw in l]
    print(f"\n--- ledger lines mentioning {kw!r} (last 4) ---")
    for h in hits[-4:]:
        print(" ", h[:300])
print("\nALL INSTALL PRECHECKS PASSED")
