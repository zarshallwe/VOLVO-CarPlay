import pathlib, re

p = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_src_104\klusekP-SensusCarPlay-Source-be23a72\src\session.h")
ls = p.read_text(encoding="utf-8").splitlines()
print("=== orig session.h 355..450 ===")
for i in range(354, 450):
    print(f"{i+1}: {ls[i]}")

# Also search our work_final session.h for changeModes / modes / keys / status flags
wf = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_final\src\session.h")
wls = wf.read_text(encoding="utf-8").splitlines()
print("=== work_final changeModes context ===")
for i, l in enumerate(wls):
    if "changeModes" in l or "modes" in l:
        for j in range(max(0, i - 8), min(len(wls), i + 14)):
            print(f"{j+1}: {wls[j]}")
        print("---")

base = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\DiPlay_src\DiPlay-main\shared\src\main")
cmds = set()
for p in base.rglob("*.kt"):
    t = p.read_text(encoding="utf-8", errors="ignore")
    for m in re.finditer(r'sendCommand\("([a-zA-Z]+)"', t):
        cmds.add(m.group(1))
    for m in re.finditer(r'"type"\s*to\s*"([a-zA-Z]+)"', t):
        cmds.add("type:" + m.group(1))
print("DiPlay commands/types:", sorted(cmds))
