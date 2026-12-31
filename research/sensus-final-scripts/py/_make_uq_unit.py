from pathlib import Path
r = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
s = (r / "run_v31_unit.py").read_text(encoding="utf-8")
assert s.count('out_dir = ROOT / "up_v31_unit"') == 1
assert s.count('str(ROOT / "test_cpflow.cpp")') == 1
s = s.replace('out_dir = ROOT / "up_v31_unit"', 'out_dir = ROOT / "uq_v32_unit"')
s = s.replace('str(ROOT / "test_cpflow.cpp")', 'str(ROOT / "test_cpflow_uq.cpp")')
old = 'bp.run_preview_test(str(qml_app), str(out_dir / "qml_preview_out"))'
assert s.count(old) == 1
new = '''preview_out = out_dir / "qml_preview_out"
preview_out.mkdir(parents=True, exist_ok=True)
psrc = (WF / "preview.py").read_text(encoding="utf-8")
assert psrc.count("expected_ver = 'V30'") == 1
psrc = psrc.replace("expected_ver = 'V30'", "expected_ver = 'V32'", 1)
psrc = (psrc.replace("base = Path(__file__).resolve().parent", f'base = Path(r"{qml_app}")', 1)
        .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir2 = Path(r'{preview_out}'); out_dir2.mkdir(parents=True, exist_ok=True)", 1)
        .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir2 / f'test_{mode}_launch_mid.png'", 1)
        .replace("str(base / 'out/test_tile.png')", "str(out_dir2 / 'test_tile.png')", 1))
wpy = out_dir / "run_preview_v32.py"
wpy.write_text(psrc, encoding="utf-8")
qr = subprocess.run([bp.VPY, "-X", "utf8", str(wpy), "--test"], capture_output=True, text=True,
                    env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
print("preview rc:", qr.returncode, "stdout tail:", qr.stdout.strip()[-100:])
if qr.returncode != 0: print(qr.stderr[-1500:])
assert qr.returncode == 0 and qr.stdout.strip().endswith("OK")'''
s = s.replace(old, new)
(r / "_run_uq_unit.py").write_text(s, encoding="utf-8", newline="\n")
print("wrote _run_uq_unit.py")
