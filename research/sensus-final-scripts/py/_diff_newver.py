import difflib
from pathlib import Path
base = Path(r"<LOCAL_USER>\AppData\Local\Temp")
for p in (base / "sensus_cp_ref").rglob("session.h"):
    print("=== FOUND:", p)
    a = p.read_text(encoding="utf-8", errors="replace").splitlines()
    up104 = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_src_104\klusekP-SensusCarPlay-Source-be23a72\src\session.h").read_text(encoding="utf-8").splitlines()
    diff = list(difflib.unified_diff(up104, a, fromfile="1.0.4", tofile=p.parent.parent.name, lineterm="", n=1))
    # print only display / askMap / session / ui related hunks
    txt = "\n".join(diff)
    print(txt[:6000])