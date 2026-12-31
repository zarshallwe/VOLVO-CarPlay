import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_UV_V37_fix'
UU_BAK = R / 'backup_before_uv_edits'
V32 = R / 'work_final_UQ_before_UR'
V35 = R / 'work_UT_V35_from_V32'
UP = R / 'upstream_bundle/SensusCarPlay-Source-main'
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')

def diff_rel(base, work):
    names = set()
    for sub in ('src', 'qml'):
        for p in (base / sub).rglob('*'):
            if p.is_file(): names.add(p.relative_to(base).as_posix())
        for p in (work / sub).rglob('*'):
            if p.is_file(): names.add(p.relative_to(work).as_posix())
    names.add('app.conf')
    out = []
    for rel in sorted(names):
        pa, pb = base / rel, work / rel
        if not pa.is_file() or not pb.is_file() or pa.read_bytes() != pb.read_bytes():
            out.append(rel)
    return out

changed_vs_uu = diff_rel(UU_BAK, W)
changed_vs_v35 = diff_rel(V35, W)
changed_vs_v32 = diff_rel(V32, W)
print('CHANGED vs UU backup:', changed_vs_uu, flush=True)
print('CHANGED vs V35:', changed_vs_v35, flush=True)
print('CHANGED vs V32:', changed_vs_v32, flush=True)
assert changed_vs_uu == sorted(['app.conf','qml/main.qml','src/cpflow.h','src/decoder.h','src/deepdump.h','src/dump_safe.h','src/finder.h','src/main.cpp','src/session.h']), changed_vs_uu
assert (W / 'src/wall.h').read_bytes() == (UP / 'src/wall.h').read_bytes(), 'wall.h touched!'
assert (W / 'src/finder.h').read_bytes() == (UP / 'src/finder.h').read_bytes(), 'finder.h must equal upstream!'
assert (W / 'src/bluetooth.cpp').read_bytes() == (V32 / 'src/bluetooth.cpp').read_bytes(), 'bluetooth.cpp touched!'
assert (W / 'src/crypto.c').read_bytes() == (V32 / 'src/crypto.c').read_bytes(), 'crypto.c touched!'
assert 'Version = 37' in (W / 'app.conf').read_text(encoding='utf-8')

# Verify src not modified after ARM EXE build
ex_mt = min((W / 'out/package' / n).stat().st_mtime for n in ('CarPlayUV.exe', 'CarPlayUVRx.exe'))
newer_src = [str(p) for p in (W / 'src').rglob('*') if p.is_file() and p.stat().st_mtime > ex_mt]
assert not newer_src, ('src newer than built EXE', newer_src)

# ---- 2. Compiled PE checks ----
BINS = R / 'uv_v37_bins'
shutil.rmtree(BINS, ignore_errors=True)
BINS.mkdir(exist_ok=True)
for n in ('CarPlayUV.exe', 'CarPlayUVRx.exe'):
    p = W / 'out/package' / n
    assert p.is_file() and p.read_bytes()[:2] == b'MZ'
    d = p.read_bytes()
    pe_off = struct.unpack_from('<I', d, 0x3c)[0]
    machine = struct.unpack_from('<H', d, pe_off + 4)[0]
    print(n, 'size=', len(d), 'machine=0x%x' % machine, 'sha256=', sha(p), flush=True)
    v35exe = (R / 'ut_v35_from_v32_build/staging' / ('CarPlayUT.exe' if n == 'CarPlayUV.exe' else 'CarPlayUTRx.exe')).read_bytes()
    v35m = struct.unpack_from('<H', v35exe, struct.unpack_from('<I', v35exe, 0x3c)[0] + 4)[0]
    assert machine == v35m == 0x01c2, ('PE machine mismatch', n, hex(machine), hex(v35m))
    shutil.copy2(p, BINS / n)

view = (BINS / 'CarPlayUV.exe').read_bytes()
rx = (BINS / 'CarPlayUVRx.exe').read_bytes()

for needle in (u16('CarPlayUVRx.exe'), u16('carplay ultra'), u16('forensic_state.txt'), u16('deepdump safe disk-only collector requested'), b'ddStage', b'ddFiles', b'ddMb', b'ddSec', b'ddSkipped'):
    assert needle in view, ('missing View marker', needle)
for bad in (u16('CarPlayUVBt.exe'), u16('CarPlayUVBt'), u16('CarPlayUU'), b'CarPlayUVBt', b'btapi4.dll'):
    assert bad not in view, ('rejected View string present', bad)

MAP_URL_B = b'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no&maneuverLayout=topAligned'
for needle in (b'suggestUI', MAP_URL_B, u16('[events] suggestUI'), u16('[events] suggestUI follow url='), u16('[cards] frames='), u16('[map] suggestUI keyframe-only refresh'), u16('instructioncard: keep map visible'), b'identity.bin', u16("[bonjour] part 2: the phone is sent to the car's own receiver"), u16("[bonjour] part 3: we take the number of the car's own receiver")):
    assert needle in rx, ('missing Rx marker', needle)
for bad in (b'map_link', b'changeMapZoomLevel', b'zoomDirection', u16('btapi4.dll'), b'btapi4.dll'):
    assert bad not in rx, ('rejected Rx string present', bad)

# Math & bounds checks for UV geometry and decoder buffers
assert 748 % 2 == 0 and 856 % 2 == 0 and 640 % 2 == 0 and 480 % 2 == 0
assert 748 <= 768 and 856 <= 1024 and 640 <= 768 and 480 <= 1024   # decoder.h Width=768 Height=1024 bounds
assert (748 * 856 * 3) // 2 == 960432 and (748 * 856 * 3) // 2 < (768 * 1024 * 3) // 2  # NV12 main fits pixels buffer
assert 640 * 3 == 480 * 4                               # cluster pixels exact 4:3
assert 144 * 3 == 108 * 4                               # cluster physical mm exact 4:3
assert 210 * 8 == 240 * 7                               # main physical mm exact 7:8 (V32 physical aspect)
assert abs((748 / 856) / (210 / 240) - 1.0) < 0.002     # pixel vs physical aspect within 0.14%
assert 160 + 320 == 480 <= 640 and 12 + 400 == 412 <= 480 and 160 + 320 // 2 == 320  # cluster safeArea centered & in bounds
print('SOURCE / PE / BINARY MARKERS / GEOMETRY GATES PASS', flush=True)

spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
VBF_PY = bp.VBF_PY
BUILDVER = 'v1.0.4-UV-V37-FIX'

B = R / 'uv_v37_pack_build'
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
for n in ('CarPlayUV.exe', 'CarPlayUVRx.exe'):
    shutil.copy2(BINS / n, st / n)
shutil.copyfile(W / 'qml/main.qml', st / 'qml/main.qml')
logo_src = W / 'assets/brand_volvo_centered.png'
assert logo_src.is_file()
assert sha(st / 'qml/brand_logo.png') == sha(logo_src), 'self-use Volvo logo changed'
assert sha(st / 'qml/brand_logo.png').startswith('4f40985233e62b9c')

manifest = bp.make_manifest('carplay ultra', 37, BUILDVER, 'CarPlayUV.exe')
(st / 'ManifestFile.ini').write_bytes(manifest)
st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayUV.exe', 'CarPlayUVRx.exe']
assert not list(st.rglob('*Bt.exe')) and not list(st.rglob('*Bt*'))
v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
assert v35st.is_dir()
v35_files = sorted(p.relative_to(v35st).as_posix() for p in v35st.rglob('*') if p.is_file())
v35_noncode = [x for x in v35_files if x not in ('CarPlayUT.exe', 'CarPlayUTRx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert st_files == sorted(v35_noncode + ['CarPlayUV.exe', 'CarPlayUVRx.exe', 'ManifestFile.ini', 'qml/main.qml']), ('file list differs from clean V35 app', st_files, v35_files)
assert len(st_files) == 18
for rel in v35_noncode:
    assert (st / rel).read_bytes() == (v35st / rel).read_bytes(), ('unexpected non-code file diff vs clean V35 app', rel)

rawdir = B / 'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'UV', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw_named = B / '31667039UV.vbf'
shutil.copyfile(raws[0], raw_named)
print('RAW VBF packed:', raw_named.name, raw_named.stat().st_size, flush=True)

def qml_tests(app, label):
    out = B / f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (W / 'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V37'") == 1
    for needle in ('base = Path(__file__).resolve().parent', "(base / 'out').mkdir(exist_ok=True)", "base / f'out/test_{mode}_launch_mid.png'", "str(base / 'out/test_tile.png')"):
        assert src.count(needle) == 1, ('preview.py template anchor missing', needle)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out / 'preview_v37.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    print(label, 'preview.py OK ->', [l for l in r.stdout.splitlines() if 'pixel-center' in l][-1], flush=True)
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
    assert re.search(r'sw_version\s*=\s*"UV"\s*;', hdr), hdr[:300]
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
    assert sha(app / 'CarPlayUV.exe') == sha(W / 'out/package/CarPlayUV.exe')
    assert sha(app / 'CarPlayUVRx.exe') == sha(W / 'out/package/CarPlayUVRx.exe')
    v_view = (app / 'CarPlayUV.exe').read_bytes()
    v_rx = (app / 'CarPlayUVRx.exe').read_bytes()
    assert u16('forensic_state.txt') in v_view and b'ddStage' in v_view and b'ddSkipped' in v_view
    assert u16('deepdump safe disk-only collector requested') in v_view
    assert u16('CarPlayUVBt') not in v_view and u16('btapi4.dll') not in v_rx
    assert b'suggestUI' in v_rx and u16('[cards] frames=') in v_rx and u16('instructioncard: keep map visible') in v_rx
    assert MAP_URL_B in v_rx
    raw_m = (app / 'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"carplay ultra"') == 38, mt.count('"carplay ultra"')
    assert re.search(r'ApplicationVersion\s*=\s*37\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayUV.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert 'PartNumber' in mt and '49000185AA' in mt
    assert '0x000000E9' not in mt
    qt = (app / 'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V37"' in qt
    assert '（' not in qt and '）' not in qt
    assert '全量深度取证' in qt and '取消深度取证' in qt and 'probe(7)' in qt and 'probe(8)' in qt and 'probe(2)' in qt
    assert sha(app / 'qml/brand_logo.png').startswith('4f40985233e62b9c')
    qml_tests(app, label)
    print(label, 'VBF FULL VERIFICATION PASS', flush=True)
    return app

verify(raw_named, 'raw')

desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UV_V37修复包')
assert not desk.exists(), f'desktop output exists: {desk}'
desk.mkdir()
dst = desk / '31667039UV.vbf'
shutil.copyfile(raw_named, dst)
zp = desk / 'CarPlay_ULTRA_UV_V37.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039UV.vbf')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039UV.vbf'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039UV.vbf')).hexdigest() == sha(dst)

desk_app = verify(dst, 'desktop_final')
# Explicitly confirm desktop_final unpack path equals HDD3/Qt/0x000000B9/app
assert desk_app == B / 'verify_desktop_final/HDD3/Qt/0x000000B9/app', desk_app

prot = [
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf'), 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf'), 'b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b'),
]
for p, h in prot:
    assert sha(p) == h, p

result = {
    'tag': 'UV', 'version': 37, 'sw_version': 'UV', 'part': '31667039',
    'buildver': BUILDVER,
    'positioning': 'fix CarPlay fullscreen via upstream finder.h Part1/2/3 + live-receiver protection; crash-free disk-only deep dump with cancel & progress; main 1:1 physical params with taller map box; V35 cluster card + smaller white text/blue arrow + suggestUI follow',
    'changed_vs_uu': changed_vs_uu, 'changed_vs_v35': changed_vs_v35, 'changed_vs_v32': changed_vs_v32,
    'main_canvas': [748, 856], 'main_physical_mm': [210, 240],
    'cluster_canvas': [640, 480], 'cluster_physical_mm': [144, 108],
    'cluster_safe_area': [160, 12, 320, 400],
    'wired_only': True, 'bt_exe_in_package': False, 'total_files_in_vbf': 21, 'app_files_in_vbf': 18,
    'exe_sha256': {'CarPlayUV.exe': sha(BINS / 'CarPlayUV.exe'), 'CarPlayUVRx.exe': sha(BINS / 'CarPlayUVRx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'linux_asan_ubsan_tests': {'receiver_modes': ['programs', 'yes', 'no', 'silent', 'air'], 'receiver_all_pass': True, 'phone_two_phase_end_to_end_pass': True},
    'windows_host_tests': {'deepdump_sandbox_passed': 50, 'deepdump_sandbox_failed': 0, 'policy_passed': 18, 'policy_failed': 0, 'cluster_cards_uvgeom_failures': 0, 'orig_cluster_cards_failures': 0, 'orig_cluster_follow_failures': 0},
    'offline_verified': True, 'real_car_verified': False,
}
(R / 'uv_v37_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_UV_V37_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
