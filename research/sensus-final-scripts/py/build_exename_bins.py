from pathlib import Path
import os, shutil, subprocess, sys, hashlib

ROOT = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
WF = ROOT / 'work_final'
PY = sys.executable
BROOT = ROOT / 'exename_build'
if BROOT.exists():
    shutil.rmtree(BROOT)
BROOT.mkdir()

# 1. Preserve current out/package binaries as baseline (last verified 48k build before this script)
pkg_dir = WF / 'out/package'
base_old = {}
for name in ('SensusCarPlay.exe', 'SensusCarPlayReceiver.exe', 'SensusCarPlayBluetooth.exe'):
    p = pkg_dir / name
    assert p.is_file(), p
    base_old[name] = p.read_bytes()
(BROOT / 'baseline').mkdir()
for k, b in base_old.items():
    (BROOT / 'baseline' / k).write_bytes(b)

def run_build(tag=None):
    env = os.environ.copy()
    env.pop('CP_EXE_TAG', None)
    if tag is not None:
        env['CP_EXE_TAG'] = tag
    r = subprocess.run([PY, 'build.py'], cwd=str(WF), env=env, capture_output=True, text=True, timeout=240)
    if r.returncode != 0:
        print('BUILD FAILED', tag, r.stdout[-2000:], r.stderr[-3000:])
        raise SystemExit(1)
    (BROOT / f'build_{tag or "default"}.log').write_text(r.stdout + '\n--- STDERR ---\n' + r.stderr, encoding='utf-8')

def diff_except_ts(b1, b2):
    # PE e_lfanew is at 0x3c; TimeDateStamp at e_lfanew+8
    if len(b1) != len(b2):
        return None
    e1 = int.from_bytes(b1[0x3c:0x40], 'little')
    e2 = int.from_bytes(b2[0x3c:0x40], 'little')
    assert e1 == e2
    diffs = []
    for i in range(len(b1)):
        if e1 + 8 <= i < e1 + 12:
            continue
        if b1[i] != b2[i]:
            diffs.append(i)
    return diffs

# Round A: default build regression
run_build(None)
for name in ('SensusCarPlay.exe', 'SensusCarPlayReceiver.exe', 'SensusCarPlayBluetooth.exe'):
    now = (pkg_dir / name).read_bytes()
    d = diff_except_ts(base_old[name], now)
    assert d is not None and len(d) == 0, f'default build differs for {name}: {None if d is None else len(d)} bytes'
print('PASS A: default build is byte-identical (excluding TimeDateStamp) to baseline for all 3 EXEs')

# Helper to find UTF-16LE strings in PE
def w16(s):
    return s.encode('utf-16-le') + b'\x00\x00'

results = {}
for tag in ('UL', 'UM'):
    run_build(tag)
    vn, rn, bn = f'CarPlay{tag}.exe', f'CarPlay{tag}Rx.exe', f'CarPlay{tag}Bt.exe'
    found_exes = sorted(p.name for p in pkg_dir.glob('*.exe'))
    assert found_exes == sorted([vn, rn, bn]), f'unexpected EXEs in package for {tag}: {found_exes}'
    (BROOT / tag).mkdir()
    for nm in (vn, rn, bn):
        data = (pkg_dir / nm).read_bytes()
        assert data[:2] == b'MZ'
        assert b'0x000000E9' not in data and b'0x000000e9' not in data
        (BROOT / tag / nm).write_bytes(data)
    v_data = (BROOT / tag / vn).read_bytes()
    assert w16(rn) in v_data, f'{vn} missing UTF16 path of {rn}'
    assert w16(bn) in v_data, f'{vn} missing UTF16 path of {bn}'
    assert w16('SensusCarPlayReceiver.exe') not in v_data
    assert w16('SensusCarPlayBluetooth.exe') not in v_data
    # Audio / 48k feature strings still present
    assert w16('music-old') in v_data, f'{vn} missing music-old feature string'
    # Receiver and Bluetooth must be byte-identical (except TimeDateStamp) to baseline!
    dr = diff_except_ts(base_old['SensusCarPlayReceiver.exe'], (BROOT / tag / rn).read_bytes())
    db = diff_except_ts(base_old['SensusCarPlayBluetooth.exe'], (BROOT / tag / bn).read_bytes())
    assert dr is not None and len(dr) == 0, f'{rn} differs from verified baseline! ({None if dr is None else len(dr)})'
    assert db is not None and len(db) == 0, f'{bn} differs from verified baseline! ({None if db is None else len(db)})'
    # View EXE size sanity
    v_old = base_old['SensusCarPlay.exe']
    delta = abs(len(v_data) - len(v_old))
    assert delta <= 512, f'{vn} size delta vs baseline unexpectedly large: {delta}'
    # Count differing bytes between View new and old up to common length
    common_diff = sum(1 for i in range(min(len(v_data), len(v_old))) if v_data[i] != v_old[i])
    # strings shifted -> raw byte offsets shift for rdata tail, so instead verify key feature strings
    print(f'PASS {tag}: EXEs={found_exes}; View size {len(v_old)} -> {len(v_data)} (delta {len(v_data)-len(v_old):+d}); '
          f'Rx/Bt byte-identical to verified 48k baseline; View embeds {rn} & {bn} (no old child EXE names)')
    results[tag] = {
        'view': vn, 'rx': rn, 'bt': bn,
        'sha': {nm: hashlib.sha256((BROOT / tag / nm).read_bytes()).hexdigest() for nm in (vn, rn, bn)},
        'sizes': {nm: (BROOT / tag / nm).stat().st_size for nm in (vn, rn, bn)},
    }

import json
(BROOT / 'bins_manifest.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
print('ALL BINARY BUILDS AND CROSS-CHECKS PASSED')
