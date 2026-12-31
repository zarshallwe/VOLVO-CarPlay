import re
from pathlib import Path
p = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\run_v31_unit.py")
s = p.read_text(encoding="utf-8")
# Replace any broken zig invocation block inside subprocess.run([...]) cleanly
s = re.sub(r"r = subprocess\.run\(\[.*?\]\n\], capture_output=True, text=True\)", lambda m: m.group(0), s, flags=re.S)
pat1 = re.compile(r"r = subprocess\.run\(\[.*?\], capture_output=True, text=True\)", re.S)
blocks = pat1.findall(s)
print("found subprocess.run blocks:", len(blocks))
# Replace first two subprocess.run blocks with exact clean ones
s_new = []
last = 0
idx = 0
for m in pat1.finditer(s):
    s_new.append(s[last:m.start()])
    blk = m.group(0)
    if "test_cpflow" in blk or "cpp_path" in blk:
        if "test_cpflow" in blk:
            s_new.append('r = subprocess.run([PY, "-m", "ziglang", "c++", "-O2", "-std=c++17", str(ROOT / "test_cpflow.cpp"), "-o", str(cpflow_exe)], capture_output=True, text=True)')
        else:
            s_new.append('r = subprocess.run([PY, "-m", "ziglang", "c++", "-O2", "-std=c++17", "-UNDEBUG", str(cpp_path), "-o", str(exe_path)], capture_output=True, text=True)')
    else:
        s_new.append(blk)
    last = m.end()
s_new.append(s[last:])
s_final = "".join(s_new)
p.write_text(s_final, encoding="utf-8")
print("zig lines now:")
for line in s_final.splitlines():
    if "ziglang" in line:
        print(" ", line.strip())
