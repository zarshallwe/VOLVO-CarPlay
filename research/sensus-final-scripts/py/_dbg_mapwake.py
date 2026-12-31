import pathlib, subprocess

root = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
PY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"
t = (root / "work_final" / "src/session.h").read_text(encoding="utf-8")
import re
struct_code = re.search(r"struct MapWake \{.*?\n\};", t, re.S).group(0)
print("=== Extracted struct ===")
print(struct_code)
print("=======================")

cpp = "#include <cstdio>\n" + struct_code + r'''
int main() {
    MapWake w;
    unsigned count = 0;
    for (unsigned t = 0; t <= 5000; t += 10) {
        if (t == 400) count = 1;
        MapWake::Act a = w.tick(true, count, t);
        if (a != MapWake::None || t == 3490 || t == 3500 || t == 3510 || t == 4000) {
            std::printf("t=%u act=%u askedOnce=%d watching=%d lastActAt=%u tries=%u phase=%u phaseAt=%u confirmed=%d\n",
                t, (unsigned)a, (int)w.askedOnce, (int)w.watching, w.lastActAt, w.tries, w.phase, w.phaseAt, (int)w.confirmed);
        }
    }
    std::fflush(stdout);
    return 0;
}
'''
src = root / "dbg_mapwake.cpp"
exe = root / "dbg_mapwake.exe"
src.write_text(cpp, encoding="utf-8")
r = subprocess.run([PY, "-m", "ziglang", "c++", "-O0", "-std=c++17", str(src), "-o", str(exe)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
r2 = subprocess.run([str(exe)], capture_output=True, text=True)
print(r2.stdout)
print(r2.stderr)
