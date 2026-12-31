import sys, shutil, importlib.util
from pathlib import Path
ROOT = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
WF = ROOT / "work_final"
out_dir = ROOT / "up_v31_unit"
spec = importlib.util.spec_from_file_location("bp", str(ROOT / "build_v30_4point_packages.py"))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)

qml_app = out_dir / "qml_app"
if qml_app.exists():
    shutil.rmtree(qml_app)
shutil.copytree(WF / "qml", qml_app / "qml")
gold_app = Path(r"<LOCAL_USER>\AppData\Local\Temp\ui25_ref_unpack\HDD3\Qt\0x000000B9\app")
shutil.copy2(gold_app / "ManifestFile.ini", qml_app / "ManifestFile.ini")
bp.run_preview_test(qml_app, out_dir / "qml_preview_out")
print("STEP C PASS: updated main.qml passed real Qt QML engine preview.py --test")
