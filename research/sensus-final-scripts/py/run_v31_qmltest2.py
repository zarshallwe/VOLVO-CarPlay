import os, subprocess, importlib.util
from pathlib import Path
ROOT = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
WF = ROOT / "work_final"
out_dir = ROOT / "up_v31_unit" / "qml_preview_out"
wpy = out_dir / "run_test.py"
assert wpy.exists()
src = wpy.read_text(encoding="utf-8")
import re
# find expected_ver definition to inspect
for line in src.splitlines():
    if "expected_ver" in line:
        print("src line:", line)
# Replace the assertion's expected value with V31 by replacing expected_ver assignment or right side
src2 = re.sub(r"expected_ver\s*=\s*['\"][^'\"]+['\"]", "expected_ver = 'V31'", src)
if src2 == src:
    # fallback: replace the assert directly
    src2 = src.replace("assert root.property('version') == expected_ver", "assert root.property('version') == 'V31'")
assert src2 != src or "expected_ver = 'V31'" in src2
wpy_v31 = out_dir / "run_test_v31.py"
wpy_v31.write_text(src2, encoding="utf-8")
# VPY from module
spec = importlib.util.spec_from_file_location("bp", str(ROOT / "build_v30_4point_packages.py"))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
rr = subprocess.run([str(bp.VPY) if hasattr(bp,'VPY') else r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe", "-X", "utf8", str(wpy_v31), "--test"], capture_output=True, text=True, env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
print("rc:", rr.returncode)
print("stdout:", rr.stdout[-600:])
print("stderr:", rr.stderr[-600:])
assert rr.returncode == 0 and rr.stdout.strip().endswith('OK'), "QML test failed"
print("STEP C PASS: updated main.qml (V31 + wake-up hint) passed real Qt QML engine test")
