# -*- coding: utf-8 -*-
import os, subprocess, hashlib, json

vpy = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sf = r'<LOCAL_USER>\AppData\Local\Temp\sensus_final'
wf = os.path.join(sf, 'work_final')
pristine = r'<LOCAL_USER>\AppData\Local\Temp\sensus_src_104\klusekP-SensusCarPlay-Source-be23a72'

pb_win = open(os.path.join(pristine, 'tests', 'receiver.cpp'), 'rb').read()
print('WIN pristine tests/receiver.cpp sha=', hashlib.sha256(pb_win).hexdigest(), 'CR=', pb_win.count(b'\r'), 'VM pristine sha=d15ca98f8706f1e5aa18a7efec95718f26f40e9710d917db27788cf2f204b126 CR=0')

res = {}
for dp, dn, fn in os.walk(os.path.join(wf, 'src')):
    for f in sorted(fn):
        p = os.path.join(dp, f)
        rel = os.path.relpath(p, wf).replace('\\', '/')
        res[rel] = hashlib.sha256(open(p, 'rb').read()).hexdigest()
res['qml/main.qml'] = hashlib.sha256(open(os.path.join(wf, 'qml', 'main.qml'), 'rb').read()).hexdigest()
canon_src = '\n'.join(f'{k} {res[k]}' for k in sorted(res))
print('PROD_SRC_QML_CANON_SHA256=', hashlib.sha256(canon_src.encode()).hexdigest(), 'files=', len(res))

print('=== build.py ===')
print(open(os.path.join(wf, 'build.py'), encoding='utf-8', errors='replace').read())

mpath = r'<LOCAL_USER>\AppData\Local\Temp\ui25_ref_unpack\HDD3\Qt\0x000000B9\app\ManifestFile.ini'
mb = open(mpath, 'rb').read()
print('=== gold Manifest bytes head ===', mb[:8], 'CR count=', mb.count(b'\r'), 'LF count=', mb.count(b'\n'))
print(mb.decode('utf-16'))
