import pathlib, subprocess

root = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
p = root / "work_final" / "src/session.h"
t = p.read_text(encoding="utf-8")
old = '    void reset() { confirmed=askedOnce=watching=hasFrameAt=false;'
new = '    MapWake() { reset(); }\n' + old
assert t.count(old) == 1
t = t.replace(old, new)
p.write_text(t, encoding="utf-8")

r = subprocess.run([r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe", "-X", "utf8", str(root / "run_mapwake_test.py")], capture_output=True, text=True)
print(r.stdout)
print(r.stderr)
assert r.returncode == 0, "MapWake tests failed"
