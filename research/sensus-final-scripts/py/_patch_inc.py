from pathlib import Path
p = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\run_v31_unit.py")
s = p.read_text(encoding="utf-8")
s = s.replace('"c++", "-O2", "-std=c++17", str(ROOT / "test_cpflow.cpp")', '"c++", "-O2", "-std=c++17", "-I" + str(WF), str(ROOT / "test_cpflow.cpp")')
p.write_text(s, encoding="utf-8")
