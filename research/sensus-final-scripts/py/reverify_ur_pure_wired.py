from pathlib import Path
import hashlib, json, subprocess, zipfile

R = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_final'
# Reuse the already proven staging, raw-VBF, manifest, QML and unpack gates, but do not
# execute the old delivery section and never overwrite the desktop package.
pack_source = (R / 'run_ur_v33_pack.py').read_text(encoding='utf-8')
prefix = pack_source.split("verify(raw,'raw')", 1)[0]
exec(compile(prefix, str(R / 'run_ur_v33_pack.py'), 'exec'), globals())

for name in ('test_map_link', 'test_dim_edge'):
    exe = R / 'ur_work' / f'{name}.exe'
    run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
    print(name, run.stdout.strip(), flush=True)
    assert run.returncode == 0 and 'ALL PASS' in run.stdout, (name, run.stdout, run.stderr)

receiver = (W / 'src/receiver.cpp').read_text(encoding='utf-8')
session = (W / 'src/session.h').read_text(encoding='utf-8')
assert '#include "bluetooth.h"' not in receiver
assert 'blue::run' not in receiver and 'CP_NAV_METADATA_ONLY' not in receiver
assert 'map_link::suggest(u,GetTickCount())' in session
assert 'map_link::takeShow' in session and 'map_link::takeZoom' in session
assert 'map?110u:129u' in session and 'map?83u:148u' in session
assert 'v=p*vec2(.5,-.5)+.5;' in (W / 'src/dim.h').read_text(encoding='utf-8')
print('SOURCE PURE-WIRED / FOLLOW / CENTER-VISUAL GATES PASS', flush=True)

desk = Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UR_V33')
dst = desk / '31667039UR.vbf'
zp = desk / 'CarPlay_ULTRA_UR_V33.zip'
assert dst.is_file() and zp.is_file()
verify(dst, 'desktop_pure_wired_recheck')

view = (R / 'ur_v33_bins/CarPlayUR.exe').read_bytes()
rx = (R / 'ur_v33_bins/CarPlayURRx.exe').read_bytes()
for label, data in (('View', view), ('Rx', rx)):
    assert b'BT_Startup' not in data and b'BTRF_RegisterUser' not in data, label
    assert b'Wireless iAP' not in data and b'RouteGuidanceUpdate' not in data, label
    assert 'CarPlayURBt.exe'.encode('utf-16-le') not in data, label
print('BINARY NO-BLUETOOTH / NO-ROUTE-METADATA GATES PASS', flush=True)

with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039UR.vbf']
    assert z.testzip() is None
    zipped = z.read('31667039UR.vbf')
assert zipped == dst.read_bytes()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert sha(dst) == 'b3db43c684a8bf90d8441629456d7dc5031bc181aae7ca1f19d94ca34129cb03'
assert sha(zp) == 'e87a85aae2196ec1c2c5c88dfb4caf0226f16468e595c5eb87f1d6a7322e8eec'
result = {
    'tag': 'UR', 'version': 33, 'wired_only': True,
    'bluetooth_metadata': False, 'remaining_distance': False,
    'follow_state_machine': 'PASS', 'real_frame_gates': 'PASS',
    'center_visual_gates': 'PASS', 'desktop_vbf_recheck': 'PASS',
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
}
(R / 'ur_v33_pure_wired_recheck_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_UR_V33_PURE_WIRED_RECHECKS_PASS')
print(json.dumps(result, ensure_ascii=False, indent=2))
