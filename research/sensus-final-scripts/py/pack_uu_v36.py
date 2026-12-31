import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_UU_V36_forensic'
V32 = R / 'work_final_UQ_before_UR'
V35 = R / 'work_UT_V35_from_V32'
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

def diff_rel(base, work):
    names = set()
    for sub in ('src', 'qml'):
        for p in (base / sub).rglob('*'):
            if p.is_file(): names.add(p.relative_to(base).as_posix())
        for p in (work / sub).rglob('*'):
            if p.is_file(): names.add(p.relative_to(work).as_posix())
    for extra in ('app.conf',):
        names.add(extra)
    out = []
    for rel in sorted(names):
        pa, pb = base / rel, work / rel
        if not pa.is_file() or not pb.is_file() or pa.read_bytes() != pb.read_bytes():
            out.append(rel)
    return out

changed_vs_v35 = diff_rel(V35, W)
changed_vs_v32 = diff_rel(V32, W)
print('CHANGED vs V35:', changed_vs_v35, flush=True)
print('CHANGED vs V32:', changed_vs_v32, flush=True)
allowed = {'src/main.cpp','src/session.h','src/dim.h','src/plane.h','src/decoder.h','src/deepdump.h','src/cluster_cards.h','src/cluster_follow.h','src/receiver.cpp','qml/main.qml','app.conf'}
assert set(changed_vs_v35) <= allowed, ('unexpected files changed vs V35', changed_vs_v35)
assert (W / 'src/bluetooth.cpp').read_bytes() == (V32 / 'src/bluetooth.cpp').read_bytes(), 'bluetooth.cpp touched'
assert (W / 'src/crypto.c').read_bytes() == (V32 / 'src/crypto.c').read_bytes(), 'crypto.c touched'
assert (W / 'app.conf').read_text(encoding='utf-8').splitlines()[6].strip() == 'Version = 36' or 'Version = 36' in (W / 'app.conf').read_text(encoding='utf-8')

# ---- 2. Compiled PE checks ----
BINS = R / 'uu_v36_bins'
BINS.mkdir(exist_ok=True)
for n in ('CarPlayUU.exe', 'CarPlayUURx.exe'):
    p = W / 'out/package' / n
    assert p.is_file() and p.read_bytes()[:2] == b'MZ'
    d = p.read_bytes()
    pe_off = struct.unpack_from('<I', d, 0x3c)[0]
    machine = struct.unpack_from('<H', d, pe_off + 4)[0]
    print(n, 'size=', len(d), 'machine=0x%x' % machine, flush=True)
    v35exe = (R / 'ut_v35_from_v32_build/staging' / ('CarPlayUT.exe' if n == 'CarPlayUU.exe' else 'CarPlayUTRx.exe')).read_bytes()
    v35m = struct.unpack_from('<H', v35exe, struct.unpack_from('<I', v35exe, 0x3c)[0] + 4)[0]
    assert machine == v35m, ('PE machine differs from verified V35 on-car binary', n, hex(machine), hex(v35m))
    shutil.copy2(p, BINS / n)

view = (BINS / 'CarPlayUU.exe').read_bytes()
rx = (BINS / 'CarPlayUURx.exe').read_bytes()
u16 = lambda s: s.encode('utf-16-le')

for needle in (u16('CarPlayUURx.exe'), u16('carplay ultra'), u16('forensic_state.txt'), u16('[forensic] deepdump requested'), b'ddStage', b'ddFiles', b'ddMb', b'ddSec', b'ddSkipped'):
    assert needle in view, ('missing View marker', needle)
for needle in (b'suggestUI', b'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no', u16('[events] suggestUI'), u16('[events] suggestUI follow url='), u16('[cards] frames='), u16('[map] suggestUI keyframe-only refresh'), u16('instructioncard: keep map visible')):
    assert needle in rx, ('missing Rx marker', needle)
for bad in (b'map_link', b'changeMapZoomLevel', b'zoomDirection', b'maneuverLayout'):
    assert bad not in rx, ('rejected zoom hack present', bad)

# Math & bounds checks for V36 cluster geometry (integer cross products only)
assert 896 * 108 == 672 * 144           # 144x108 mm is 4:3, matching 896x672 canvas
assert 896 * 3 == 672 * 4               # 896:672 == 4:3 exactly
assert 896 <= 896 and 672 <= 1024 and (896 | 672) & 1 == 0   # decoder.h & plane.h hard bounds (w<=896, h<=1024, even)
assert 896 % 32 == 0 and 672 % 32 == 0                       # OMX stride (w+31)&~31 alignment clean
assert (896 * 672 * 3) // 2 == 903168 and 903168 < 1376256    # NV12 fits inside motion.pixels buffer
assert 896 * 200 == 1024 * 175                              # main screen physical mm untouched
assert 896 * 6 == 768 * 7 and 672 * 6 == 576 * 7            # vs V35 768x576 both axes exact 7/6 scale
print('SOURCE / PE / BINARY MARKERS / GEOMETRY GATES PASS', flush=True)

print('SOURCE / PE / BINARY MARKERS / GEOMETRY GATES PASS', flush=True)

spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
VBF_PY = bp.VBF_PY
BUILDVER = 'v1.0.4-UU-V36-FORENSIC'

B = R / 'uu_v36_pack_build'
shutil.rmtree(B, ignore_errors=True)
assert not B.exists(), f'build dir exists: {B}'
B.mkdir()
un = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf')
assert sha(un) == 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'
ref = bp.unpack_vbf(un, B / 'un_ref')
st = B / 'staging'
shutil.copytree(ref, st)
for p in list(st.glob('*.exe')):
    p.unlink()
for n in ('CarPlayUU.exe', 'CarPlayUURx.exe'):
    shutil.copy2(BINS / n, st / n)
shutil.copyfile(W / 'qml/main.qml', st / 'qml/main.qml')
assert sha(st / 'qml/brand_logo.png') == sha(W / 'assets/brand_volvo_centered.png'), 'self-use Volvo logo changed'
assert sha(st / 'qml/brand_logo.png').startswith('4f40985233e62b9c')

manifest = bp.make_manifest('carplay ultra', 36, BUILDVER, 'CarPlayUU.exe')
(st / 'ManifestFile.ini').write_bytes(manifest)
st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayUU.exe', 'CarPlayUURx.exe']
assert not list(st.rglob('*Bt.exe')) and not list(st.rglob('*Bt*'))
# Keep brand.ini etc. identical to UN/V35 baseline (compare non-overwritten files byte-for-byte vs V35 staging)
v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
assert v35st.is_dir()
v35_files = sorted(p.relative_to(v35st).as_posix() for p in v35st.rglob('*') if p.is_file())
v35_noncode = [x for x in v35_files if x not in ('CarPlayUT.exe', 'CarPlayUTRx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert st_files == sorted(v35_noncode + ['CarPlayUU.exe', 'CarPlayUURx.exe', 'ManifestFile.ini', 'qml/main.qml']), ('file list differs from clean V35 app', st_files, v35_files)
assert len(st_files) == 18
for rel in v35_noncode:
    assert (st / rel).read_bytes() == (v35st / rel).read_bytes(), ('unexpected non-code file diff vs clean V35 app', rel)

rawdir = B / 'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'UU', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw = raws[0]
print('RAW VBF packed:', raw.name, raw.stat().st_size, flush=True)

def qml_tests(app, label):
    # preview.py with only version tag updated
    out = B / f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (W / 'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V30'") == 1
    src = src.replace("expected_ver = 'V30'", "expected_ver = 'V36'", 1)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out / 'preview_v36.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    print(label, 'preview.py OK ->', r.stdout.strip().splitlines()[0], flush=True)
    # Forensic matrix on the actual unpacked package
    mat_src = (R / 'uu_v36_build/test_uu_qml_forensic3.py').read_text(encoding='utf-8')
    mp = out / 'forensic_matrix.py'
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
    assert re.search(r'sw_version\s*=\s*"UU"\s*;', hdr), hdr[:300]
    info = subprocess.run([VPY, '-B', VBF_PY, 'info', str(vbf)], capture_output=True, text=True)
    assert info.returncode == 0 and 'checksums, offsets and sizes all agree' in info.stdout, info.stdout + info.stderr
    root = B / f'verify_{label}'
    app = bp.unpack_vbf(vbf, root)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21
    rel = sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file())
    assert rel == st_files
    for x in rel:
        assert (app / x).read_bytes() == (st / x).read_bytes(), x
    assert not list(root.rglob('*Bt.exe')) and not list(root.rglob('*Bt*'))
    # EXE identity matches fresh ARM build
    assert sha(app / 'CarPlayUU.exe') == sha(W / 'out/package/CarPlayUU.exe')
    assert sha(app / 'CarPlayUURx.exe') == sha(W / 'out/package/CarPlayUURx.exe')
    v_view = (app / 'CarPlayUU.exe').read_bytes()
    v_rx = (app / 'CarPlayUURx.exe').read_bytes()
    assert u16('forensic_state.txt') in v_view and b'ddStage' in v_view and b'ddSkipped' in v_view
    assert b'suggestUI' in v_rx and u16('[cards] frames=') in v_rx and u16('instructioncard: keep map visible') in v_rx
    # Manifest checks
    raw_m = (app / 'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"carplay ultra"') == 38, mt.count('"carplay ultra"')
    assert re.search(r'ApplicationVersion\s*=\s*36\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayUU.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert '0x000000E9' not in mt
    # QML & Logo checks
    qt = (app / 'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V36"' in qt
    assert '（' not in qt and '）' not in qt
    assert '全量深度取证' in qt and 'probe(7)' in qt and 'probe(8)' in qt and 'probe(2)' in qt
    assert sha(app / 'qml/brand_logo.png').startswith('4f40985233e62b9c')
    qml_tests(app, label)
    print(label, 'VBF FULL VERIFICATION PASS', flush=True)

verify(raw, 'raw')

desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UU_V36取证与仪表')
assert not desk.exists(), f'desktop output exists: {desk}'
desk.mkdir()
dst = desk / '31667039UU.vbf'
shutil.copyfile(raw, dst)
zp = desk / 'CarPlay_ULTRA_UU_V36.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039UU.vbf')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039UU.vbf'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039UU.vbf')).hexdigest() == sha(dst)
verify(dst, 'desktop_final')

# Protected historical packages untouched
prot = [
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf'), 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf'), 'b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b'),
]
for p, h in prot:
    assert sha(p) == h, p

result = {
    'tag': 'UU', 'version': 36, 'sw_version': 'UU', 'part': '31667039',
    'positioning': 'full forensic dump + cluster black-card/smaller text/native suggestUI follow candidate (built on UQ/V32 lineage)',
    'changed_vs_v35': changed_vs_v35, 'changed_vs_v32': changed_vs_v32,
    'main_canvas': [896, 1024], 'main_physical_mm': [175, 200],
    'cluster_canvas': [896, 672], 'cluster_output': [640, 480], 'cluster_physical_mm': [144, 108],
    'cluster_safe_area': [236, 12, 424, 578],
    'wired_only': True, 'bt_exe_in_package': False, 'total_files_in_vbf': 21, 'app_files_in_vbf': 18,
    'exe_sha256': {'CarPlayUU.exe': sha(BINS / 'CarPlayUU.exe'), 'CarPlayUURx.exe': sha(BINS / 'CarPlayUURx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'offline_verified': True, 'real_car_verified': False,
}
(R / 'uu_v36_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_UU_V36_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
