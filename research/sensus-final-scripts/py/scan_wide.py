# -*- coding: utf-8 -*-
import re, os

for name in ('DiPO.exe', 'DipoClient.dll'):
    b = open(os.path.join(r'<LOCAL_USER>\AppData\Local\Temp\lys_111_work', name), 'rb').read()
    strs = set()
    for m in re.finditer(b'(?:[\x20-\x7e]\x00){4,160}', b):
        s = m.group(0).decode('utf-16-le')
        if '@@' in s or s.startswith('?'):
            continue
        if re.search(r'(ipod|iPod|IPOD|carplay|CarPlay|CARPLAY|audio|Audio|usb|USB)', s):
            strs.add(s)
    # also ASCII log-like strings with spaces (not symbols)
    for m in re.finditer(rb'[\x20-\x7e]{8,160}', b):
        s = m.group(0).decode('ascii')
        if ' ' in s and '@@' not in s and not s.startswith('?'):
            if re.search(r'(iPod|ipod|CarPlay|carplay|USB|audio|Audio)', s):
                strs.add(s)
    print(f'=== {name}: {len(strs)} wide/log strings ===')
    for s in sorted(strs)[:300]:
        print(' ', s)

# Search Temp and Desktop for DiPOAdapter.dll / NDeviceLib.dll anywhere
print('=== Searching DiPOAdapter.dll / NDeviceLib.dll anywhere ===')
for r in [r'<LOCAL_USER>\AppData\Local\Temp', r'<LOCAL_USER>\Desktop']:
    for dp, dn, fn in os.walk(r):
        for f in fn:
            if f.lower() in ('dipoadapter.dll', 'ndevicelib.dll'):
                print('FOUND', os.path.join(dp, f))
