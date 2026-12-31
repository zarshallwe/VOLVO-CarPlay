import glob, os, re

d = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\build\view"
for f in sorted(glob.glob(os.path.join(d, "*.o"))):
    raw = open(f, "rb").read()
    syms = sorted(set(m.group(0).decode("ascii") for m in re.finditer(rb"__(?:rt|aeabi)_[A-Za-z0-9_]+", raw)))
    if syms:
        print(os.path.basename(f), "->", syms)
