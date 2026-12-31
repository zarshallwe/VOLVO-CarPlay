# -*- coding: utf-8 -*-
import re, os

b = open(r'<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DiPO.exe', 'rb').read()
plain = set()
for m in re.finditer(rb'[\x20-\x7e]{5,160}', b):
    s = m.group(0).decode('ascii')
    if '@@' in s or s.startswith('?') or s.startswith('.?') or 'NIPodTList' in s:
        continue
    if re.search(r'(ipod|iPod|IPOD|iAP|CarPlay|carplay|CARPLAY)', s):
        plain.add(s)

print('=== DiPO.exe plain strings with iPod/iAP/CarPlay (non-mangled), count =', len(plain), '===')
for s in sorted(plain):
    # skip pure NString/IFunction noise if too long
    if len(s) > 150:
        continue
    print(' ', s)

# Also check imported DLL names to see NDeviceLib and audio modules
dlls = set(m.group(0).decode('ascii') for m in re.finditer(rb'[A-Za-z0-9_\-]+\.[dD][lL][lL]', b))
print('=== DLL imports/references ===')
for d in sorted(dlls):
    if any(k in d.lower() for k in ('dev', 'pod', 'usb', 'aud', 'car', 'dipo', 'bt', 'hmi')):
        print(' ', d)

# Search for ADCL / iPod out / USB audio strings specifically
extra = set()
for m in re.finditer(rb'[\x20-\x7e]{5,140}', b):
    s = m.group(0).decode('ascii')
    if '@@' in s or s.startswith('?'):
        continue
    if re.search(r'(ADCL|adcl|audio.*source|AudioSource|Audio.*Source|NCM|ethernet|USB.*mode|iPodOut|DigitalAudio|pcm)', s):
        extra.add(s)
print('=== DiPO.exe ADCL / audio source / USB mode strings ===')
for s in sorted(extra)[:100]:
    print(' ', s)
