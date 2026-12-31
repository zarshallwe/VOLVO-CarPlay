# -*- coding: utf-8 -*-
import re, os
b = open(r'<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DiPO.exe', 'rb').read()
allw = []
for m in re.finditer(b'(?:[\x20-\x7e]\x00){4,200}', b):
    s = m.group(0).decode('utf-16-le')
    if '@@' not in s:
        allw.append((m.start(), s))

# Print all strings containing key state machine terms
pat = re.compile(r'(BGAudio|BG_audio|Background|Accessory|ACCESSORY|RoleSwitch|DisablingUSB|AUTH_IPOD|AUTH_CARPLAY|IAP_CONNECT|iPod|IPOD)', re.I)
hits = [(off, s) for off, s in allw if pat.search(s)]
print(f'Total matched wide strings: {len(hits)}')
for off, s in sorted(set(hits), key=lambda x: x[0]):
    print(f'{off:08x}: {s}')

# Also look at all DIPO_APPAUDIO_* enum strings
print('=== all DIPO_APPAUDIO_* strings ===')
for off, s in sorted(set((o, s) for o, s in allw if 'DIPO_APPAUDIO' in s or 'm_audioStatus' in s)):
    print(f'{off:08x}: {s}')
