from pathlib import Path
import re, subprocess

VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'

print('=== 1. Ledger mentions of install failures / VBF packing ===')
lp = Path(r'<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md')
if lp.exists():
    t = lp.read_text(encoding='utf-8')
    lines = t.splitlines()
    for i, ln in enumerate(lines):
        if any(k in ln for k in ('数据无法读取', '无法安装', '不能安装', '安装失败', '数据', 'vbf.py', 'app-version', 'pack ', '31667039UI')):
            print(f'L{i+1}: {ln[:360]}')
    print('--- Ledger lines mentioning UI ---')
    for i, ln in enumerate(lines):
        if 'UI' in ln and ('装' in ln or 'V25' in ln or '25' in ln):
            print(f'L{i+1}: {ln[:360]}')

print('\n=== 2. All .vbf files on Desktop and Temp ===')
found = []
for root in [Path(r'<LOCAL_USER>\Desktop'), Path(r'<LOCAL_USER>\AppData\Local\Temp')]:
    for p in root.rglob('*.vbf'):
        try:
            sz = p.stat().st_size
        except OSError:
            continue
        found.append((p, sz))

for p, sz in sorted(found, key=lambda x: str(x[0])):
    ascii_only = all(ord(c) < 128 for c in p.name)
    print(f'{sz:>10} B | ascii_name={str(ascii_only):<5} | {p}')

print('\n=== 3. vbf.py pack header construction (key lines) ===')
vp = Path(VBF_PY).read_text(encoding='utf-8', errors='replace').splitlines()
for i, ln in enumerate(vp, 1):
    if any(k in ln for k in ('def pack', 'sw_version', 'app_version', 'sw_part_number', 'part_number', 'header', '1024', '2048', 'align', 'checksum', 'add_argument')):
        if i < 500:
            print(f'{i:4d}: {ln}')
