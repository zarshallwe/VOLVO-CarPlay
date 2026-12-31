# -*- coding: utf-8 -*-
import os, re, glob

roots = [
    r'<LOCAL_USER>\AppData\Local\Temp\lys_111_work',
    r'<LOCAL_USER>\AppData\Local\Temp',
    r'<LOCAL_USER>\Desktop',
]
found = {}
for r in roots:
    if not os.path.isdir(r):
        continue
    for dp, dn, fn in os.walk(r):
        if dp.count(os.sep) - r.count(os.sep) > 4:
            dn[:] = []
            continue
        for f in fn:
            if f.lower() in ('dipo.exe', 'dipoclient.dll', 'dipoadapter.dll', 'ndevicelib.dll') and f.lower() not in found:
                p = os.path.join(dp, f)
                if os.path.getsize(p) > 50000:
                    found[f.lower()] = p

print('Found binaries:', found)

kw = re.compile(r'(ipod|iap2|iap1|usb.*audio|audio.*usb|media.*route|route.*audio|audio.*output|deactivate|activate.*audio|music.*source|source.*music|carplay.*audio|audio.*carplay)', re.I)

for name, p in sorted(found.items()):
    b = open(p, 'rb').read()
    strs = set()
    for m in re.finditer(rb'[\x20-\x7e]{5,120}', b):
        s = m.group(0).decode('ascii')
        if kw.search(s):
            strs.add(s)
    # UTF-16LE strings
    for m in re.finditer(b'(?:[\x20-\x7e]\x00){5,100}', b):
        s = m.group(0).decode('utf-16-le')
        if kw.search(s):
            strs.add('U:' + s)
    print(f'=== {name} ({len(strs)} matching strings) ===')
    for s in sorted(strs)[:220]:
        print(' ', s[:130])
