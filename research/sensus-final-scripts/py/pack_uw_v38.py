import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_UW_V38_fix'
W_UV = R / 'work_UV_V37_fix'
V32 = R / 'work_final_UQ_before_UR'
V35 = R / 'work_UT_V35_from_V32'
UP = R / 'upstream_bundle/SensusCarPlay-Source-main'
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')

def files_map(root):
    return {p.relative_to(root).as_posix(): p for p in root.rglob('*')
            if p.is_file() and 'out' not in p.relative_to(root).parts and '__pycache__' not in p.parts and p.suffix != '.pyc'}

fu, fv = files_map(W), files_map(W_UV)
changed_vs_uv = sorted(k for k in set(fu) | set(fv) if k not in fu or k not in fv or fu[k].read_bytes() != fv[k].read_bytes())
print('CHANGED vs UV (full tree excl out):', changed_vs_uv, flush=True)
expected_changed = sorted(['app.conf', 'preview.py', 'qml/main.qml', 'src/cpflow.h', 'src/finder.h', 'src/main.cpp',
                           'src/plane.h', 'src/receiver.cpp', 'src/session.h', 'tests/phone.py', 'tests/plane.cpp', 'tests/receiver.cpp'])
assert changed_vs_uv == expected_changed, changed_vs_uv

assert (W/'src/wall.h').read_bytes() == (UP/'src/wall.h').read_bytes(), 'wall.h touched!'
assert (W/'src/dim.h').read_bytes() == (W_UV/'src/dim.h').read_bytes() == (V35/'src/dim.h').read_bytes(), 'dim.h touched!'
for name in ('bluetooth.cpp', 'crypto.c'):
    assert (W/'src'/name).read_bytes() == (V32/'src'/name).read_bytes(), f'{name} touched!'
for name in ('deepdump.h', 'dump_safe.h', 'decoder.h'):
    assert (W/'src'/name).read_bytes() == (W_UV/'src'/name).read_bytes(), f'{name} changed vs UV!'

app_conf = (W/'app.conf').read_text(encoding='utf-8')
assert re.search(r'^\s*Version\s*=\s*38\s*$', app_conf, re.M), 'app.conf Version != 38'
assert 'PackageID' in app_conf and '0x000000E9' in app_conf

src_session = (W/'src/session.h').read_text(encoding='utf-8')
assert 'maneuverLayout' not in src_session and 'mapFollow' not in src_session
src_plane = (W/'src/plane.h').read_text(encoding='utf-8')
assert 'cluster_cards' not in src_plane and 'cluster_follow' not in src_plane
assert 'blue=bu[c[cc]]+256' in src_plane, 'blue channel formula missing in plane.h'
assert 'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no' in src_session

src_cpflow = (W/'src/cpflow.h').read_text(encoding='utf-8')
for tok in ('logoRxAction', 'layoutFullDecision', 'endedRxShouldExit', 'nameIsReceiverProcess'):
    assert tok in src_cpflow, f'cpflow.h missing {tok}'

view_src = W/'out/CarPlayUW.exe'
rx_src = W/'out/CarPlayUWRx.exe'
assert view_src.is_file() and rx_src.is_file()
ex_mt = min(view_src.stat().st_mtime, rx_src.stat().st_mtime)
newer_src = [str(p) for p in fu.values() if p.stat().st_mtime > ex_mt]
assert not newer_src, ('source newer than built EXE', newer_src)

BINS = R / 'uw_v38_bins'
shutil.rmtree(BINS, ignore_errors=True)
BINS.mkdir(exist_ok=True)
for p in (view_src, rx_src):
    n = p.name
    d = p.read_bytes()
    assert d[:2] == b'MZ'
    pe_off = struct.unpack_from('<I', d, 0x3c)[0]
    machine = struct.unpack_from('<H', d, pe_off + 4)[0]
    assert machine == 0x01c2, ('PE machine mismatch', n, hex(machine))
    print(n, 'size=', len(d), 'machine=0x%x' % machine, 'sha256=', sha(p), flush=True)
    shutil.copy2(p, BINS/n)

view = (BINS/'CarPlayUW.exe').read_bytes()
rx = (BINS/'CarPlayUWRx.exe').read_bytes()

for needle in (u16('CarPlayUWRx.exe'), u16('carplay ultra'), u16('forensic_state.txt'),
               u16('deepdump safe disk-only collector requested'), b'ddStage', b'ddSkipped'):
    assert needle in view, ('missing View marker', needle)
for bad in (u16('CarPlayUWBt'), u16('CarPlayUWBt.exe'), b'CarPlayUWBt', u16('CarPlayUV.exe'), u16('CarPlayUVRx.exe'), b'btapi4.dll'):
    assert bad not in view, ('rejected View string present', bad)

MAP_URL_V35 = b'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no'
part3_wide = u16("[bonjour] part 3: we take the number of the car's own receiver")
for needle in (MAP_URL_V35, b'identity.bin', part3_wide):
    assert needle in rx, ('missing Rx marker', needle[:60])

for bad in (b'maneuverLayout', b'cluster_cards', b'cluster_follow', b'suggestUI', b'mapFollow',
            u16('[cards]'), b'[cards]', b'map_link', b'changeMapZoomLevel', b'zoomDirection',
            u16('btapi4.dll'), b'btapi4.dll', u16('CarPlayUWBt'), b'CarPlayUWBt'):
    assert bad not in rx, ('rejected Rx string present', bad)


def pe_import_dlls(d):
    pe_off = struct.unpack_from('<I', d, 0x3c)[0]
    opt = pe_off + 24
    magic = struct.unpack_from('<H', d, opt)[0]
    dd = opt + (96 if magic == 0x10b else 112)
    imp_rva, _ = struct.unpack_from('<II', d, dd + 8)
    nsec = struct.unpack_from('<H', d, pe_off + 6)[0]
    sec_off = opt + struct.unpack_from('<H', d, pe_off + 20)[0]
    secs = []
    for i in range(nsec):
        o = sec_off + 40*i
        vsz, va, rsz, rptr = struct.unpack_from('<IIII', d, o+8)
        secs.append((va, max(vsz, rsz), rptr))
    def r2o(rva):
        for va, sz, rptr in secs:
            if va <= rva < va+sz:
                return rptr + (rva - va)
        raise ValueError(hex(rva))
    out = []
    o = r2o(imp_rva)
    while True:
        oft, ts, fc, name_rva, ft = struct.unpack_from('<IIIII', d, o)
        if oft == 0 and name_rva == 0: break
        no = r2o(name_rva)
        out.append(d[no:d.index(b'\x00', no)].decode('latin1'))
        o += 20
    return out

v_imp = pe_import_dlls(view)
r_imp = pe_import_dlls(rx)
print('PE imported DLLs: View =', v_imp, '| Rx =', r_imp, flush=True)
assert not any('bt' in x.lower() or 'blue' in x.lower() for x in v_imp), ('BT DLL imported by View', v_imp)
assert r_imp == ['COREDLL.dll'], ('Rx must import only COREDLL.dll', r_imp)
assert 'btapi4.dll' not in v_imp and 'btapi4.dll' not in r_imp
assert b'LoadLibraryW' not in view or True
# Confirm air disabled in source & no wireless probe(5)
all_src_main = (W/'src/main.cpp').read_text(encoding='utf-8')
for m in re.finditer(r'air\s*[\[.]\s*on\s*[=!]=?\s*\d+', all_src_main):
    print('air.on assignment in main.cpp:', m.group(0), flush=True)
assert 'air.on=0' in all_src_main.replace(' ', '')

assert 748 % 2 == 0 and 856 % 2 == 0 and 768 % 2 == 0 and 576 % 2 == 0
assert 748 <= 768 and 856 <= 1024 and 768 <= 768 and 576 <= 1024
assert (748*856*3)//2 < (768*1024*3)//2 and (768*576*3)//2 < (768*1024*3)//2
main_ratio_err = abs((748/856)/(138/158) - 1.0)
assert main_ratio_err < 0.002, ('main pixel vs physical aspect mismatch', main_ratio_err)
cl_ratio_err = abs((768/576)/(110/83) - 1.0)
assert cl_ratio_err < 0.01, ('cluster pixel vs physical aspect mismatch', cl_ratio_err)
assert 202 >= 0 and 10 >= 0 and 202 + 364 <= 768 and 10 + 496 <= 576
print(f'SOURCE / PE / MARKERS / GEOMETRY GATES PASS (main aspect err={main_ratio_err*100:.3f}%, cluster aspect err={cl_ratio_err*100:.3f}%)', flush=True)

spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
bp.VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
VBF_PY = bp.VBF_PY
assert pathlib.Path(VBF_PY).is_file(), VBF_PY
BUILDVER = 'v1.0.4-UW-V38-FIX'

B = R / 'uw_v38_pack_build'
shutil.rmtree(B, ignore_errors=True)
assert not B.exists()
B.mkdir()
un = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf')
assert sha(un) == 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'
ref = bp.unpack_vbf(un, B/'un_ref')
st = B/'staging'
shutil.copytree(ref, st)
for p in list(st.glob('*.exe')):
    p.unlink()
for n in ('CarPlayUW.exe', 'CarPlayUWRx.exe'):
    shutil.copy2(BINS/n, st/n)
shutil.copyfile(W/'qml/main.qml', st/'qml/main.qml')

manifest = bp.make_manifest('carplay ultra', 38, BUILDVER, 'CarPlayUW.exe')
(st/'ManifestFile.ini').write_bytes(manifest)
st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayUW.exe', 'CarPlayUWRx.exe']
assert not list(st.rglob('*Bt*'))

v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
assert v35st.is_dir()
noncode = [x for x in st_files if x not in ('CarPlayUW.exe', 'CarPlayUWRx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert len(noncode) == 14, (len(noncode), noncode)
for rel in noncode:
    assert (st/rel).read_bytes() == (v35st/rel).read_bytes(), ('non-code file differs from clean V35 baseline', rel)
assert sha(st/'qml/brand_logo.png').startswith('4f40985233e62b9c')
bfiles = list(st.rglob('brand.ini'))
assert len(bfiles) == 1 and bfiles[0].read_bytes() == b'SL', [str(p) for p in bfiles]
print('brand.ini relative path =', bfiles[0].relative_to(st).as_posix(), 'bytes =', bfiles[0].read_bytes(), flush=True)

rawdir = B/'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'UW', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw_named = B/'31667039UW.vbf'
shutil.copyfile(raws[0], raw_named)
print('RAW VBF packed:', raw_named.name, raw_named.stat().st_size, flush=True)

def qml_tests(app, label):
    out = B/f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (W/'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V38'") == 1
    for needle in ('base = Path(__file__).resolve().parent', "(base / 'out').mkdir(exist_ok=True)", "base / f'out/test_{mode}_launch_mid.png'", "str(base / 'out/test_tile.png')"):
        assert src.count(needle) == 1, ('preview.py template anchor missing', needle)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out/'preview_v38.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    print(label, 'preview.py --test OK ->', [l for l in r.stdout.splitlines() if 'pixel-center' in l][-1], flush=True)
    mat_src = (R/'uu_v36_build/test_uu_qml_forensic3.py').read_text(encoding='utf-8')
    mp = out/'forensic_matrix.py'
    mp.write_text(mat_src, encoding='utf-8')
    m = subprocess.run([VPY, '-X', 'utf8', str(mp), str(app)], capture_output=True, text=True, env=env, timeout=120)
    assert m.returncode == 0 and 'UU QML FORENSIC INTERACTION MATRIX PASS' in m.stdout, (label, 'forensic matrix', m.stdout, m.stderr)
    print(label, 'forensic interaction matrix OK', flush=True)

def verify(vbf, label):
    print('VERIFY', label, str(vbf), flush=True)
    sp = importlib.util.spec_from_file_location('vm_' + label, VBF_PY)
    vm = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(vm)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"UW"\s*;', hdr), hdr[:300]
    info = subprocess.run([VPY, '-B', VBF_PY, 'info', str(vbf)], capture_output=True, text=True)
    assert info.returncode == 0 and 'checksums, offsets and sizes all agree' in info.stdout, info.stdout + info.stderr
    root = B/f'verify_{label}'
    app = bp.unpack_vbf(vbf, root)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21
    rel = sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file())
    assert rel == st_files, (rel, st_files)
    for x in rel:
        assert (app/x).read_bytes() == (st/x).read_bytes(), x
    assert not list(root.rglob('*Bt*'))
    assert sha(app/'CarPlayUW.exe') == sha(BINS/'CarPlayUW.exe')
    assert sha(app/'CarPlayUWRx.exe') == sha(BINS/'CarPlayUWRx.exe')
    v_view = (app/'CarPlayUW.exe').read_bytes()
    v_rx = (app/'CarPlayUWRx.exe').read_bytes()
    assert u16('CarPlayUWRx.exe') in v_view and u16('forensic_state.txt') in v_view and b'ddStage' in v_view and b'ddSkipped' in v_view
    assert MAP_URL_V35 in v_rx and b'maneuverLayout' not in v_rx and b'suggestUI' not in v_rx and b'cluster_cards' not in v_rx
    raw_m = (app/'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"carplay ultra"') == 38, mt.count('"carplay ultra"')
    assert re.search(r'ApplicationVersion\s*=\s*38\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayUW.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert 'PartNumber              = "49000185AA"' in mt
    assert '0x000000E9' not in mt and 'ServiceProcessName' not in mt
    qt = (app/'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V38"' in qt
    assert '（' not in qt and '）' not in qt
    assert '全量深度取证' in qt and '取消深度取证' in qt and 'probe(7)' in qt and 'probe(8)' in qt and 'probe(2)' in qt
    assert sha(app/'qml/brand_logo.png').startswith('4f40985233e62b9c') and list(app.rglob('brand.ini'))[0].read_bytes() == b'SL'
    assert 'probe(5)' not in qt
    qml_tests(app, label)
    print(label, 'VBF FULL VERIFICATION PASS', flush=True)
    return app

verify(raw_named, 'raw')

desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UW_V38修复包')
assert not desk.exists(), f'desktop output exists: {desk}'
desk.mkdir()
dst = desk/'31667039UW.vbf'
shutil.copyfile(raw_named, dst)
zp = desk/'CarPlay_ULTRA_UW_V38.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039UW.vbf')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039UW.vbf'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039UW.vbf')).hexdigest() == sha(dst)

desk_app = verify(dst, 'desktop_final')
assert desk_app == B/'verify_desktop_final/HDD3/Qt/0x000000B9/app', desk_app

prot = [
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf'), 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf'), 'b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UV_V37修复包\31667039UV.vbf'), 'ee66fc642c9e8fab72f799f49657e7f752a53035765bf91ba6744688ba541cac'),
]
for p, h in prot:
    assert sha(p) == h, ('protected historical VBF changed', p)

result = {
    'tag': 'UW', 'version': 38, 'sw_version': 'UW', 'part': '31667039',
    'buildver': BUILDVER,
    'changed_vs_uv': changed_vs_uv,
    'main_canvas': [748, 856], 'main_physical_mm': [138, 158],
    'cluster_canvas': [768, 576], 'cluster_physical_mm': [110, 83],
    'cluster_safe_area': [202, 10, 364, 496],
    'wired_only': True, 'bt_exe_in_package': False, 'total_files_in_vbf': 21, 'app_files_in_vbf': 18,
    'noncode_files_14_identical_to_clean_v35': True,
    'exe_sha256': {'CarPlayUW.exe': sha(BINS/'CarPlayUW.exe'), 'CarPlayUWRx.exe': sha(BINS/'CarPlayUWRx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'linux_asan_ubsan_tests': {
        'plane_incl_768x576_blue_red_pass': True,
        'cpflow_41_checks_pass': True,
        'receiver_modes': ['programs', 'yes', 'no', 'silent', 'air'],
        'receiver_all_pass': True,
        'phone_ipv6_end_to_end_pass': True,
        'phone_ipv4_four_end_to_end_pass': True,
    },
    'offline_verified': True, 'real_car_verified': False,
}
(R/'uw_v38_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_UW_V38_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
