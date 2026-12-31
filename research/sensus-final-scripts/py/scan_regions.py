# -*- coding: utf-8 -*-
import re
b = open(r'<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DiPO.exe', 'rb').read()
allw = []
for m in re.finditer(b'(?:[\x20-\x7e]\x00){4,200}', b):
    s = m.group(0).decode('utf-16-le')
    if '@@' not in s:
        allw.append((m.start(), s))

regions = [
    ('IPodOut availability region', 0x6e600, 0x6ec00),
    ('RoleSwitch / iPod icon region', 0x61e00, 0x62800),
    ('checkChangeModesParam region', 0x66000, 0x67000),
]
for label, lo, hi in regions:
    print(f'=== {label} ({hex(lo)}..{hex(hi)}) ===')
    for off, s in allw:
        if lo <= off <= hi:
            print(f'{off:08x}: {s}')
