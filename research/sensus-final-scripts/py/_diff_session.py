import difflib
from pathlib import Path
up = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_src_104\klusekP-SensusCarPlay-Source-be23a72")
print("upstream exists:", up.exists())
for cand in up.rglob("session.h"):
    print("upstream session.h:", cand)
    a = cand.read_text(encoding="utf-8", errors="replace").splitlines()
    b = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_final\src\session.h").read_text(encoding="utf-8").splitlines()
    diff = list(difflib.unified_diff(a, b, fromfile="upstream_session.h", tofile="work_session.h", lineterm="", n=2))
    print("\n".join(diff[:300]))
    print(f"total diff lines: {len(diff)}")