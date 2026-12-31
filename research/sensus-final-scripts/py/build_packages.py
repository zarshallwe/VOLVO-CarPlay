# -*- coding: utf-8 -*-
import os, sys, shutil, hashlib, subprocess, json, importlib.util

SF = r'<LOCAL_USER>\AppData\Local\Temp\sensus_final'
WF = os.path.join(SF, 'work_final')
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
GOLD_APP = r'<LOCAL_USER>\AppData\Local\Temp\ui25_ref_unpack\HDD3\Qt\0x000000B9\app'
GOLD_ROOT = r'<LOCAL_USER>\AppData\Local\Temp\ui25_ref_unpack'
VOLVO = r'<LOCAL_USER>\AppData\Local\Temp\sp_wrap_carplay\assets_editions\brand_volvo.png'
JASON = r'<LOCAL_USER>\AppData\Local\Temp\lys_jason_full\build\pkg\qml\brand_logo.png'

DELIV = r'<LOCAL_USER>\Desktop\SensusCarPlay_UJ_UK'
STAGE_BASE = os.path.join(SF, 'staging')
RAW_BASE = os.path.join(SF, 'pack_raw')
UNPACK_BASE = os.path.join(SF, 'unpack_check')

def sha(b):
    return hashlib.sha256(b).hexdigest()

def shaf(p):
    return sha(open(p, 'rb').read())

# 0. Pre-build gates
assert shaf(os.path.join(WF, 'qml', 'main.qml')) == shaf(os.path.join(WF, 'out', 'package', 'qml', 'main.qml'))
entries = []
for dp, dn, fn in os.walk(os.path.join(WF, 'src')):
    for f in fn:
        entries.append(os.path.relpath(os.path.join(dp, f), WF).replace(os.sep, '/'))
entries.append('qml/main.qml')
entries.sort()
canon_lines = [rel + ':' + shaf(os.path.join(WF, rel)) for rel in entries]
canon = hashlib.sha256('\n'.join(canon_lines).encode('utf-8')).hexdigest()
assert len(entries) == 49 and canon == 'd469e4b1ec1b3df609f4d4db0696a2577d5c8e13eb81b87a54f358d4dd8c8f73', canon
print('GATE1_PROD_CANON_VERIFIED:', canon)
UI25_VBF = r'<LOCAL_USER>\Desktop\SensusCarPlay_UI_Ver25\31667039UI.vbf'
assert shaf(UI25_VBF) == '7261db302b996539e623cbc573ba22df5a6380f86070e99183eb32be289f229e'
print('GATE2_UI25_DESKTOP_UNTOUCHED=True')

# Gold reference relative file set in app/
def rel_files(root):
    out = set()
    for dp, dn, fn in os.walk(root):
        for f in fn:
            out.add(os.path.relpath(os.path.join(dp, f), root).replace(os.sep, '/'))
    return out

gold_app_files = rel_files(GOLD_APP)
print('GOLD_APP_FILES count=', len(gold_app_files), sorted(gold_app_files))

gold_manifest = open(os.path.join(GOLD_APP, 'ManifestFile.ini'), 'rb').read()
assert gold_manifest[:2] == b'\xff\xfe' and b'\r' not in gold_manifest
gm_text = gold_manifest.decode('utf-16')

for d in (STAGE_BASE, RAW_BASE, UNPACK_BASE, DELIV):
    if os.path.exists(d) and d != DELIV:
        shutil.rmtree(d)
    os.makedirs(d, exist_ok=True)

EDITIONS = [
    dict(tag='UJ', appver='26', buildver='v1.0.4-UJ-V26', vbfname='31667039UJ.vbf',
         logo=VOLVO, logo_sha='f2e8ca339592151292ffb7e55956f879d026fda5129e80eaa2fe3c389344640c', brand_ini=b'UJ'),
    dict(tag='UK', appver='27', buildver='v1.0.4-UK-V27', vbfname='31667039UK.vbf',
         logo=JASON, logo_sha='c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c', brand_ini=b'UK'),
]

report = {}

for ed in EDITIONS:
    tag = ed['tag']
    st = os.path.join(STAGE_BASE, tag)
    shutil.copytree(os.path.join(WF, 'out', 'package'), st)
    app_manifest = os.path.join(st, 'ManifestFile.ini')

    # Build gold Manifest with exactly 2 line edits
    a1_old, a1_new = 'ApplicationVersion      = 25', f"ApplicationVersion      = {ed['appver']}"
    a2_old, a2_new = 'BuildVersion = "v1.0.4-UI-V25"', f'BuildVersion = "{ed["buildver"]}"'
    assert gm_text.count(a1_old) == 1 and gm_text.count(a2_old) == 1
    mt = gm_text.replace(a1_old, a1_new).replace(a2_old, a2_new)
    assert not mt.startswith('\ufeff') and mt.startswith('[Common]')
    assert mt.split('\n')[0] == gm_text.split('\n')[0] == '[Common]'
    diff_lines = [(x, y) for x, y in zip(gm_text.split('\n'), mt.split('\n')) if x != y]
    assert len(diff_lines) == 2 and len(gm_text.split('\n')) == len(mt.split('\n'))
    assert 'ServiceProcessName' not in mt
    assert 'PackageID               = 0x000000B9' in mt and 'PartNumber              = "49000185AA"' in mt
    mb = gold_manifest[:2] + mt.encode('utf-16-le')
    assert mb[:2] == b'\xff\xfe' and b'\r' not in mb and mb.decode('utf-16') == mt
    open(app_manifest, 'wb').write(mb)

    # Brand assets & extra UI25 files
    open(os.path.join(st, 'qml', 'brand_logo.png'), 'wb').write(open(ed['logo'], 'rb').read())
    assert shaf(os.path.join(st, 'qml', 'brand_logo.png')) == ed['logo_sha']
    open(os.path.join(st, 'qml', 'brand.ini'), 'wb').write(ed['brand_ini'])
    shutil.copyfile(os.path.join(st, 'tile.png'), os.path.join(st, 'tile_icon.png'))
    shutil.copyfile(os.path.join(GOLD_APP, 'store.json'), os.path.join(st, 'store.json'))

    # Staging app file inventory must equal gold app file inventory
    st_files = rel_files(st)
    expected = set(gold_app_files) | {'qml/brand_logo.png', 'qml/brand.ini'}
    assert st_files == expected, ('staging file set diff', st_files - expected, expected - st_files)
    print(f'[{tag}] STAGING_FILE_SET_MATCHES_GOLD_PLUS_BRAND=True ({len(st_files)} files)')

    # Pack VBF
    raw_dir = os.path.join(RAW_BASE, tag)
    os.makedirs(raw_dir, exist_ok=True)
    pr = subprocess.run([VPY, '-B', VBF_PY, 'pack', st, raw_dir, '--part', '31667039',
                         '--sw-version', tag, '--app-version', ed['buildver']],
                        capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(f'[{tag}] pack rc={pr.returncode}\n{pr.stdout.strip()}\n{pr.stderr.strip()}')
    assert pr.returncode == 0, pr.stderr
    vbfs = [os.path.join(raw_dir, f) for f in os.listdir(raw_dir) if f.lower().endswith('.vbf')]
    assert len(vbfs) == 1, vbfs
    final_vbf = os.path.join(DELIV, ed['vbfname'])
    shutil.copyfile(vbfs[0], final_vbf)

    # Run vbf.py built-in check() on final VBF via module import
    import re as _re
    spec = importlib.util.spec_from_file_location('vbfmod', VBF_PY)
    vbfmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vbfmod)
    hdr_t, flds, mods_t, pay_t = vbfmod.check(open(final_vbf, 'rb').read())
    sw_ver = _re.search(r'sw_version\s*=\s*([^;]+);', hdr_t).group(1).strip().strip('"')
    sw_part = _re.search(r'sw_part_number\s*=\s*([^;]+);', hdr_t).group(1).strip().strip('"')
    print(f'[{tag}] vbfmod.check PASSED: modules={len(mods_t)} files={len(pay_t)} sw_version={sw_ver!r} sw_part_number={sw_part!r}')
    assert sw_ver == tag and sw_part == '31667039', (sw_ver, sw_part)

    # vbf.py info
    ir = subprocess.run([VPY, '-B', VBF_PY, 'info', final_vbf], capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert ir.returncode == 0, ir.stderr
    assert 'checksums, offsets and sizes all agree' in ir.stdout, ir.stdout[-500:]
    print(f'[{tag}] vbf.py info:\n{ir.stdout.strip()}')

    # vbf.py unpack to fresh dir
    ud = os.path.join(UNPACK_BASE, tag)
    ur = subprocess.run([VPY, '-B', VBF_PY, 'unpack', final_vbf, ud], capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert ur.returncode == 0, ur.stderr
    print(f'[{tag}] unpack done')

    # Cross-verify EVERY unpacked file
    u_app = os.path.join(ud, 'HDD3', 'Qt', '0x000000B9', 'app')
    assert os.path.isdir(u_app), f'missing unpacked app dir: {u_app}'
    u_all = {}
    for dp, dn, fn in os.walk(ud):
        for f in fn:
            full = os.path.join(dp, f)
            rel = os.path.relpath(full, ud).replace(os.sep, '/')
            u_all[rel] = shaf(full)
    # Allowed paths only under 0x000000B9 app, 0x000000B9 data, and SD/Qt APPICON/OTAICON
    expected_unpacked = set()
    for rel in st_files:
        expected_unpacked.add('HDD3/Qt/0x000000B9/app/' + rel)
    expected_unpacked.add('HDD3/Qt/0x000000B9/data/placeholder.txt')
    # SD icons from IconPath and IconPathOTA
    expected_unpacked.add('SD/Qt/APPICON/0x000000B9001.png')
    expected_unpacked.add('SD/Qt/OTAICON/0x000000B9001.png')
    assert set(u_all.keys()) == expected_unpacked, ('unpacked set diff', sorted(set(u_all) ^ expected_unpacked))
    assert not any('0x000000E9' in k.upper() or 'app.conf' in k for k in u_all)

    # Byte-for-byte match for every staging file unpacked into app/
    for rel in st_files:
        p1 = os.path.join(st, rel)
        p2 = os.path.join(u_app, rel)
        assert shaf(p1) == shaf(p2), ('file bytes mismatch', rel)

    # Manifest diff vs UI25 gold exactly 2 lines
    um_b = open(os.path.join(u_app, 'ManifestFile.ini'), 'rb').read()
    assert um_b[:2] == b'\xff\xfe' and b'\r' not in um_b
    um_t = um_b.decode('utf-16')
    assert um_t == mt and um_t.split('\n')[0] == '[Common]' and len(um_t.split('\n')) == len(gm_text.split('\n'))
    u_diff = [(x, y) for x, y in zip(gm_text.split('\n'), um_t.split('\n')) if x != y]
    assert len(u_diff) == 2, u_diff
    assert 'PackageID               = 0x000000B9' in um_t
    assert 'PartNumber              = "49000185AA"' in um_t
    assert 'EnableMaximizedTile     = 1' in um_t
    assert 'ServiceProcessName' not in um_t

    # data placeholder content check
    ph = open(os.path.join(ud, 'HDD3', 'Qt', '0x000000B9', 'data', 'placeholder.txt'), 'rb').read()
    assert ph == b'Keeps \\HDD3\\Qt\\0x000000B9\\data in place.', ph
    print(f'[{tag}] data/placeholder.txt verified = {ph!r}')

    # SD icons equal app_pane.png / icon.png
    assert shaf(os.path.join(ud, 'SD', 'Qt', 'APPICON', '0x000000B9001.png')) == shaf(os.path.join(u_app, 'app_pane.png'))
    assert shaf(os.path.join(ud, 'SD', 'Qt', 'OTAICON', '0x000000B9001.png')) == shaf(os.path.join(u_app, 'icon.png'))

    # QML & brand checks on unpacked
    assert shaf(os.path.join(u_app, 'qml', 'main.qml')) == shaf(os.path.join(WF, 'qml', 'main.qml'))
    assert open(os.path.join(u_app, 'qml', 'brand.ini'), 'rb').read() == ed['brand_ini']
    assert shaf(os.path.join(u_app, 'qml', 'brand_logo.png')) == ed['logo_sha']

    # No 0x000000E9 UTF-16 string in exes (PackageID is baked from Manifest at runtime, exes must not hardcode E9)
    for exe in ('SensusCarPlay.exe', 'SensusCarPlayReceiver.exe', 'SensusCarPlayBluetooth.exe'):
        eb = open(os.path.join(u_app, exe), 'rb').read()
        assert b'000000E9' not in eb and b'000000e9' not in eb
        assert '0x000000e9'.encode('utf-16-le') not in eb and '0x000000E9'.encode('utf-16-le') not in eb
    rcv_b = open(os.path.join(u_app, 'SensusCarPlayReceiver.exe'), 'rb').read()
    assert '0x000000b9'.encode('utf-16-le') in rcv_b
    assert '\\HDD3\\homebrew\\Store\\qta\\0x000000B9.zip'.encode('utf-16-le') in rcv_b

    vbf_sha = shaf(final_vbf)
    vbf_sz = os.path.getsize(final_vbf)
    print(f'[{tag}] ALL_CROSS_CHECKS_PASSED vbf={final_vbf} size={vbf_sz} sha256={vbf_sha}')
    report[tag] = dict(
        path=final_vbf, sha256=vbf_sha, size=vbf_sz,
        appver=ed['appver'], buildver=ed['buildver'],
        manifest_diff=u_diff, unpacked_file_count=len(u_all),
        unpacked_sha256=u_all, info=ir.stdout.strip(), pack_stdout=pr.stdout.strip(),
    )

# Cross-edition checks: exes & main.qml identical across UJ and UK
for exe in ('SensusCarPlay.exe', 'SensusCarPlayReceiver.exe', 'SensusCarPlayBluetooth.exe'):
    uj_e = report['UJ']['unpacked_sha256']['HDD3/Qt/0x000000B9/app/' + exe]
    uk_e = report['UK']['unpacked_sha256']['HDD3/Qt/0x000000B9/app/' + exe]
    assert uj_e == uk_e
assert report['UJ']['unpacked_sha256']['HDD3/Qt/0x000000B9/app/qml/main.qml'] == report['UK']['unpacked_sha256']['HDD3/Qt/0x000000B9/app/qml/main.qml']
assert report['UJ']['unpacked_sha256']['HDD3/Qt/0x000000B9/app/qml/brand_logo.png'] != report['UK']['unpacked_sha256']['HDD3/Qt/0x000000B9/app/qml/brand_logo.png']

assert shaf(UI25_VBF) == '7261db302b996539e623cbc573ba22df5a6380f86070e99183eb32be289f229e'
report['prod_canon_sha256'] = canon
open(os.path.join(SF, 'vbf_verification_report.json'), 'w', encoding='utf-8').write(json.dumps(report, ensure_ascii=False, indent=2))
print('ALL_UJ_UK_PACK_AND_UNPACK_CROSS_VERIFICATION_PASSED')
