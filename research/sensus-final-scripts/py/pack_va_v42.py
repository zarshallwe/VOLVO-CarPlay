import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util, difflib

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_UZ_V41_final'          # UZ/V41 baseline (read-only)
W0 = R / 'work_UY_V40_final'         # UY/V40 rollback baseline (read-only)
VA = R / 'work_VA_V42_final'         # VA/V42 target
UP = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\gh_latest_src\sensus_998f5f5e\SensusCarPlay-Source-998f5f5e4f55ee8b30dffe24239e865cc6000207')
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')

MAP_CENTER = b'maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no'
MAP_RIGHT  = b'maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no'
BUILDVER = 'v1.0.4-VA-V42-UPSTREAM'

# --- 0. Protected historical VBF/ZIP SHA256 (before any build output is written) ---
prot = [
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf'), 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf'), 'b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UV_V37修复包\31667039UV.vbf'), 'ee66fc642c9e8fab72f799f49657e7f752a53035765bf91ba6744688ba541cac'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UW_V38修复包\31667039UW.vbf'), '41f7ec65c361a508548567ff4f65066e65b498dc012adf8e18574fec5b990146'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UX_V39修复包\31667039UX.vbf'), 'a5992cf70c57e91049cb913754e90dfef96cf1b7845ea09bdc3525795b35bea5'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包\31667039UY.vbf'), 'e0a5acda10d7202b999146defefad5d4068846526a21ddc695fd666a4d6f99fb'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包\CarPlay_ULTRA_UY_V40.zip'), 'd86cf3654355ac409440f5beb3065abafaef75238e94216d619434c28584a7fc'),
]
for p, h in prot:
    assert sha(p) == h, ('protected historical package changed before pack', p)
print('PROTECTED HISTORICAL PACKAGES INTACT (pre-pack)', flush=True)

# Baselines W and W0 untouched checks
uz_prev = json.loads((R / 'uz_v41_result.json').read_text(encoding='utf-8'))
assert sha(W / 'out/CarPlayUZ.exe') == uz_prev['exe_sha256']['CarPlayUZ.exe']
assert sha(W / 'out/CarPlayUZRx.exe') == uz_prev['exe_sha256']['CarPlayUZRx.exe']
assert (W0 / 'src/session.h').read_bytes() != (W / 'src/session.h').read_bytes()

# QML matrix test for VA
uy_mat = (R / 'test_uy_qml_matrix.py').read_text(encoding='utf-8')
assert "root.property('version') == 'V40'" in uy_mat and 'UY QML NO-FORENSIC MATRIX PASS' in uy_mat
va_mat = uy_mat.replace("root.property('version') == 'V40'", "root.property('version') == 'V42'").replace('UY QML NO-FORENSIC MATRIX PASS', 'VA QML NO-FORENSIC MATRIX PASS')
mat_path = R / 'test_va_qml_matrix.py'
mat_path.write_text(va_mat, encoding='utf-8')

def files_map(root):
    return {p.relative_to(root).as_posix(): p for p in root.rglob('*')
            if p.is_file() and 'out' not in p.relative_to(root).parts and '__pycache__' not in p.parts and p.suffix != '.pyc'}

fva, fw, f0 = files_map(VA), files_map(W), files_map(W0)
assert sorted(set(fva) - set(f0)) == [] and sorted(set(f0) - set(fva)) == [], 'file set differs from UY/V40!'
assert sorted(set(fva) - set(fw)) == [] and sorted(set(fw) - set(fva)) == [], 'file set differs from UZ/V41!'
modified_vs_w = sorted(k for k in set(fva) & set(fw) if fva[k].read_bytes() != fw[k].read_bytes())
assert modified_vs_w == sorted(['app.conf', 'preview.py', 'qml/main.qml', 'src/cpflow.h', 'src/finder.h', 'src/main.cpp', 'src/receiver.cpp', 'src/session.h']), modified_vs_w
for k in set(fva) & set(fw):
    if k not in modified_vs_w:
        assert fva[k].read_bytes() == fw[k].read_bytes(), ('unexpected file changed vs UZ', k)
print('FILE SET PASS: only 8 expected files differ from UZ; every other src/qml/root file byte-identical to UZ', flush=True)

# finder.h == klusekP 998f5f5e verbatim except Second/Third timing
up_finder = (UP / 'src/finder.h').read_bytes()
va_finder_b = (VA / 'src/finder.h').read_bytes()
assert b'enum : unsigned { Second=40000, Third=65000 };' in up_finder
assert va_finder_b == up_finder.replace(b'enum : unsigned { Second=40000, Third=65000 };', b'enum : unsigned { Second=10000, Third=35000 };', 1)
diff_finder = [l for l in difflib.unified_diff(up_finder.decode('utf-8').splitlines(), va_finder_b.decode('utf-8').splitlines(), n=0, lineterm='') if l and l[0] in '+-' and not l.startswith(('+++', '---'))]
assert len(diff_finder) == 2, diff_finder
assert 'Second=10000' not in (W / 'src/finder.h').read_text(encoding='utf-8'), 'UZ baseline finder was touched!'
print('FINDER VERBATIM PASS: identical to klusekP 998f5f5e except Second=10000, Third=35000 (Part2 duration still 25 s)', flush=True)

# Audio 4 headers byte-identical to UZ and expected SHA256
expected_audio_sha = {
    'voice.h': '080438fd4fe60dcc74a2acc7a23a4b32ee9d18c711fbcdd748e3543efdad620a',
    'lent.h':  'ee34c1247a4cd00de6b1a4816903dc73f78289e7834a7556160f4519bc42dd0a',
    'route.h': 'b29ba6adcaad7e628c9393dee81641fbe13b33c22f1df15191b1552397080c79',
    'mix.h':   'c92ff00c902900950dbe34c2eac0ca6f95dddbd48ad243aa7ab9ef9ca62c728e',
}
for n, h in expected_audio_sha.items():
    assert sha(VA / 'src' / n) == h and sha(W / 'src' / n) == h

# --- 1. Source logic gates ---
src_session = (VA / 'src/session.h').read_text(encoding='utf-8').replace('\r\n', '\n')
src_main = (VA / 'src/main.cpp').read_text(encoding='utf-8').replace('\r\n', '\n')
src_cpflow = (VA / 'src/cpflow.h').read_text(encoding='utf-8').replace('\r\n', '\n')
src_receiver = (VA / 'src/receiver.cpp').read_text(encoding='utf-8').replace('\r\n', '\n')
ns_s = src_session.replace(' ', '')
ns_m = src_main.replace(' ', '')

def extract_fn(text, name):
    pat = re.compile(r'^[ \t]*(?:inline\s+|static\s+|virtual\s+)*[A-Za-z_][\w:<>,\s\*&]*\s+\b' + re.escape(name) + r'\s*\(', re.M)
    for mm in pat.finditer(text):
        bpos = text.find('{', mm.end()); scpos = text.find(';', mm.end())
        if bpos != -1 and (scpos == -1 or bpos < scpos) and (bpos - mm.end() < 1500):
            s0 = mm.start(); brace = bpos; depth = 0; i = brace
            while i < len(text):
                if text[i] == '{': depth += 1
                elif text[i] == '}':
                    depth -= 1
                    if depth == 0: return text[s0:i+1]
                i += 1
    raise ValueError('fn not found: ' + name)

fn_disp = extract_fn(src_session, 'display')
ns_d = fn_disp.replace(' ', '')
fn_info = extract_fn(src_session, 'info')
ns_i = fn_info.replace(' ', '')
fn_change = extract_fn(src_session, 'change')
ns_c = fn_change.replace(' ', '')
fn_sender = extract_fn(src_session, 'sendMapShowUIReal')
ns_snd = fn_sender.replace(' ', '')
fn_oe = extract_fn(src_session, 'onEvents')
fn_step = extract_fn(src_session, 'step')

# display() contract (verified also by real bplist round-trip)
assert 'map?30u:50u' in ns_d and 'map?110u:134u' in ns_d and 'map?83u:153u' in ns_d
assert 'area(168,34,304,380)' in ns_d and 'area(238,34,165,380)' not in ns_d
assert '"features",10u' in ns_d and '"primaryInputDevice",1u' in ns_d
assert 'if(!map){w.set(d,"features",10u);w.set(d,"primaryInputDevice",1u);}' in ns_d
assert 'initialVideoStreams' in ns_d and '"uid",map?MapId:MainId' in ns_d and '"uuid",map?MapId:MainId' in ns_d
assert 'w.set(d,"nightMode",w.truth(true))' in ns_d
assert '"properties"' in ns_d and 'showsInstruments' in fn_disp and '"Instrument Cluster"' in fn_disp
assert 'if(map)w.set(d,"initialURL",MapUrlPrime);' in ns_d
assert 'altScreenSuggestUIURLs' not in fn_disp and 'uiContext' not in fn_disp

# info() contract
assert '"altScreen"' in fn_info and '"viewAreas"' in fn_info and 'extendedFeatures' in fn_info
assert ns_i.index('"displays"') < ns_i.index('"displayPanels"')
assert 'altScreenSuggestUIURLs' in fn_info
for u in ('"maps:/car/instrumentcluster"', '"maps:/car/instrumentcluster/map"', '"maps:/car/instrumentcluster/instructioncard"', '"maps:/"'):
    assert u in fn_info, u
assert 'w.set(r,"nightMode",w.truth(false))' in ns_i

# Map URL exact strings + pure showUI sender (no forceKeyFrame/wholePicture piggyback)
assert 'static const char MapUrl[]="maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no";' in src_session
assert 'static const char MapUrlPrime[]="maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no";' in src_session
assert 'command("showUI",p)' in ns_snd and '"uuid",MapId' in ns_snd and '"url",primeUrl?MapUrlPrime:MapUrl' in ns_snd
assert 'forceKeyFrame' not in fn_sender and 'wholePicture' not in fn_sender

# No screen resource grab; uiContext absent; wired-only letGo kept
assert src_session.count('command("changeModes"') == 1 and '"resourceID",2u' in ns_c and 'resourceID",1u' not in ns_c
assert 'uiContext' not in src_session and 'uiContext' not in src_main and 'uiContext' not in src_cpflow
assert 'letgo=1' in ns_s.lower() and 'disableBluetooth' in src_session

# showUI lifecycle wiring
assert 'mapShowUi.clear(nextMapGen())' in src_session
assert src_session.count('mapShowUi.endGeneration()') >= 2
assert 'mapShowUi.onResponse(' in fn_oe and 'cpflow::httpStatusCode(' in fn_oe and 'cpflow::cseqNumber(' in fn_oe
assert 'mapShowUi.tick(t);' in fn_step
assert fn_step.index('mapShowUi.onFirstFrame(') < fn_step.index('mapNight(true)')
for gone in ('mapAsked', 'mapKicked', 'mapTries', 'askMap'):
    assert gone not in src_session, gone + ' still present'

cmd_start_abs = src_session.index('if(ends(r.path,r.pathSize,"/command"))')
cmd_end_abs = src_session.index('void Line::read()', cmd_start_abs)
cmd_seg = src_session[cmd_start_abs:cmd_end_abs]
si_rel = cmd_seg.index('if(plist::length(t)==9 && !memcmp(t,"suggestUI",9))')
sug_sub = cmd_seg[si_rel:]
ans_pos = sug_sub.index('const bool ok200=answer(line,c,r,200,0,0,0);')
ask_pos = sug_sub.index('mapShowUi.onSuggestUI(')
ret_pos = sug_sub.index('return ok200;')
assert ans_pos < ask_pos < ret_pos
assert 'mapNight' not in sug_sub and 'mapShowUi.gen!=0' in sug_sub.replace(' ', '')

# Logo / Home / auto-retry / version host gates
assert 'enum LogoRxAction' in src_cpflow and 'struct MapShowUi' in src_cpflow
assert 'logoRxAction(' in src_main and '90000u' in src_main
assert 'now+90000' in ns_m
assert 'cpflow::sameTapWindow(' in src_main and 'lastUserReqAt' in src_main
assert 'manualStop||homeLeft' in ns_m
assert 'onProbe(1)' not in src_main
assert 'VA/V42' in src_main and 'UZ/V41' not in src_main and 'VA/V42' in src_receiver
assert 'status.exported=0' in src_receiver.replace(' ', '')

app_conf = (VA / 'app.conf').read_text(encoding='utf-8')
assert re.search(r'^\s*Version\s*=\s*42\s*$', app_conf, re.M) and 'ApplicationName = carplay ultra' in app_conf

# Re-run our host unit tests (plain + UBSan) as part of pre-package gate
for name in ('test_va_cpflow', 'test_va_info_plist'):
    for tag in ('opt', 'ubsan'):
        exe = pathlib.Path(os.environ['TEMP']) / 'va_tests' / f'{name}_{tag}.exe'
        assert exe.is_file(), f'missing prebuilt host test binary {exe}'
        r = subprocess.run([str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, (name, tag, r.stdout, r.stderr)
print('HOST UNIT TESTS RE-RUN PASS (opt + UBSan, 4 executables)', flush=True)
print('ALL VA SOURCE LOGIC GATES PASS', flush=True)

# --- 2. PE checks ---
view_src = VA / 'out/CarPlayVA.exe'
rx_src = VA / 'out/CarPlayVARx.exe'
assert view_src.is_file() and rx_src.is_file()
ex_mt = min(view_src.stat().st_mtime, rx_src.stat().st_mtime)
newer_src = [str(p) for k, p in fva.items() if (k.startswith('src/') or k.startswith('qml/')) and p.stat().st_mtime > ex_mt]
assert not newer_src, ('source newer than built EXE', newer_src)

BINS = R / 'va_v42_bins'
shutil.rmtree(BINS, ignore_errors=True)
BINS.mkdir(exist_ok=True)
for p in (view_src, rx_src):
    d = p.read_bytes()
    assert d[:2] == b'MZ'
    pe_off = struct.unpack_from('<I', d, 0x3c)[0]
    assert struct.unpack_from('<H', d, pe_off + 4)[0] == 0x01c2
    print(p.name, 'size=', len(d), 'machine=0x01c2', 'sha256=', sha(p), flush=True)
    shutil.copy2(p, BINS / p.name)

view = (BINS / 'CarPlayVA.exe').read_bytes()
rx = (BINS / 'CarPlayVARx.exe').read_bytes()

for needle in (u16('CarPlayVARx.exe'), u16('carplay ultra'), u16('VA/V42'), u16('VA/V42 userCarPlayRequest')):
    assert needle in view, ('missing View marker', needle[:60])
for bad in (b'CarPlayVABt', u16('CarPlayVABt'), b'btapi4.dll', u16('btapi4.dll'), b'CarPlayUZ', u16('CarPlayUZ'),
            u16('CarPlayUY.exe'), u16('CarPlayUYRx.exe'), u16('forensic_state.txt'), u16('全量深度取证'), u16('UZ/V41')):
    assert bad not in view, ('rejected View string present', bad)

for needle in (MAP_CENTER, MAP_RIGHT, b'maneuverLayout=topAligned', b'maneuverLayout=rightAligned',
               b'altScreenSuggestUIURLs', b'suggestUI', b'setNightMode', b'nightMode',
               b'displayPanels', b'initialVideoStreams', b'showsInstruments'):
    assert needle in rx, ('missing Rx marker', needle[:60])
assert (b'identity.bin' in rx) or (u16('identity.bin') in rx)
for wide_log in (u16('part 2: the phone is sent'), u16('part 3: we take the number'), u16('VA/V42')):
    assert wide_log in rx, ('missing Rx wide log string (three-stage finder or VA tag not compiled in!)', wide_log[:50])
for bad in (b'uiContext', u16('uiContext'), b'deepdump', u16('deepdump'), b'btapi4.dll', u16('btapi4.dll'),
            b'CarPlayUZ', u16('CarPlayUZ'), b'CarPlayVABt', u16('CarPlayVABt'), b'forensic_state.txt', u16('forensic_state.txt')):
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
assert not any('bt' in x.lower() or 'blue' in x.lower() for x in v_imp)
assert r_imp == ['COREDLL.dll'], r_imp

main_ratio_err = abs((748/856)/(134/153) - 1.0)
cl_ratio_err = abs((640/480)/(110/83) - 1.0)
assert main_ratio_err < 0.003 and cl_ratio_err < 0.01
print(f'GEOMETRY PASS: main 748x856 @ 134x153mm err={main_ratio_err:.4%}, cluster 640x480 @ 110x83mm err={cl_ratio_err:.4%}', flush=True)

# --- 3. Pack VBF from UN baseline (clean staging) ---
spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
bp.VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
VBF_PY = bp.VBF_PY
assert pathlib.Path(VBF_PY).is_file()

B = R / 'va_v42_pack_build'
shutil.rmtree(B, ignore_errors=True)
B.mkdir()
un = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf')
assert sha(un) == 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'
ref = bp.unpack_vbf(un, B / 'un_ref')
st = B / 'staging'
shutil.copytree(ref, st)
for p in list(st.glob('*.exe')):
    p.unlink()
for n in ('CarPlayVA.exe', 'CarPlayVARx.exe'):
    shutil.copy2(BINS / n, st / n)
shutil.copyfile(VA / 'qml/main.qml', st / 'qml/main.qml')

manifest = bp.make_manifest('carplay ultra', 42, BUILDVER, 'CarPlayVA.exe')
(st / 'ManifestFile.ini').write_bytes(manifest)

st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayVA.exe', 'CarPlayVARx.exe']
assert not list(st.rglob('*Bt*'))
assert not (st / 'btapi4.dll').exists()

v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
assert v35st.is_dir()
noncode = [x for x in st_files if x not in ('CarPlayVA.exe', 'CarPlayVARx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert len(noncode) == 14, noncode
for rel in noncode:
    assert (st / rel).read_bytes() == (v35st / rel).read_bytes(), ('noncode file differs from V35 reference', rel)
assert sha(st / 'qml/brand_logo.png').startswith('4f40985233e62b9c')
bfiles = list(st.rglob('brand.ini'))
assert len(bfiles) == 1 and bfiles[0].read_bytes() == b'SL'

rawdir = B / 'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'VA', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw_named = B / '31667039VA.vbf'
shutil.copyfile(raws[0], raw_named)
print('RAW VBF packed:', raw_named.name, raw_named.stat().st_size, flush=True)

readme_b = (R / 'readme_va_v42.txt').read_text(encoding='utf-8').encode('utf-8-sig')

def qml_tests(app, label):
    out = B / f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (VA / 'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V42'") == 1
    for needle in ('base = Path(__file__).resolve().parent', "(base / 'out').mkdir(exist_ok=True)", "base / f'out/test_{mode}_launch_mid.png'", "str(base / 'out/test_tile.png')"):
        assert src.count(needle) == 1, ('preview.py template anchor missing', needle)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out / 'preview_va.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    print(label, 'preview.py --test OK ->', [l for l in r.stdout.splitlines() if 'pixel-center' in l][-1], flush=True)
    m = subprocess.run([VPY, '-X', 'utf8', str(mat_path), str(app)], capture_output=True, text=True, env=env, timeout=60)
    assert m.returncode == 0 and 'VA QML NO-FORENSIC MATRIX PASS' in m.stdout, (label, 'matrix', m.stdout, m.stderr)
    print(label, m.stdout.strip(), flush=True)

def verify(vbf, label):
    print('VERIFY', label, str(vbf), flush=True)
    sp = importlib.util.spec_from_file_location('vm_' + label, VBF_PY)
    vm = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(vm)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"VA"\s*;', hdr), hdr[:300]
    assert re.search(r'sw_part_number\s*=\s*"31667039"\s*;', hdr), hdr[:300]
    info = subprocess.run([VPY, '-B', VBF_PY, 'info', str(vbf)], capture_output=True, text=True)
    assert info.returncode == 0 and 'checksums, offsets and sizes all agree' in info.stdout, info.stdout + info.stderr
    root = B / f'verify_{label}'
    if root.exists():
        shutil.rmtree(root)
    app = bp.unpack_vbf(vbf, root)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21
    rel = sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file())
    assert rel == st_files, (rel, st_files)
    for x in rel:
        assert (app / x).read_bytes() == (st / x).read_bytes(), x
    assert not list(root.rglob('*Bt*')) and not list(root.rglob('btapi4.dll'))
    assert sha(app / 'CarPlayVA.exe') == sha(BINS / 'CarPlayVA.exe')
    assert sha(app / 'CarPlayVARx.exe') == sha(BINS / 'CarPlayVARx.exe')
    v_view = (app / 'CarPlayVA.exe').read_bytes()
    v_rx = (app / 'CarPlayVARx.exe').read_bytes()
    assert u16('CarPlayVARx.exe') in v_view and b'CarPlayVABt' not in v_view and b'CarPlayVABt' not in v_rx and u16('forensic_state.txt') not in v_view
    assert u16('VA/V42') in v_view
    assert MAP_CENTER in v_rx and MAP_RIGHT in v_rx and b'displayPanels' in v_rx and b'initialVideoStreams' in v_rx and b'showsInstruments' in v_rx
    assert u16('part 2: the phone is sent') in v_rx and u16('part 3: we take the number') in v_rx
    assert b'uiContext' not in v_rx and b'btapi4.dll' not in v_rx

    raw_m = (app / 'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"carplay ultra"') == 38, mt.count('"carplay ultra"')
    assert re.search(r'ApplicationVersion\s*=\s*42\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayVA.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert 'PartNumber              = "49000185AA"' in mt
    assert '0x000000E9' not in mt and 'ServiceProcessName' not in mt

    qt = (app / 'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V42"' in qt
    assert '（' not in qt and '）' not in qt
    for gone in ('全量深度取证', '取消深度取证', 'probe(7)', 'probe(8)', 'probe(2)', 'probe(5)', 'probe(3)', 'probe(4)', 'probe(6)',
                 '导出日志', '存到U盘', 'logExportBtn', 'progExportBtn', 'forensicStatusText', 'ddStage'):
        assert gone not in qt, ('QML forbidden token present', gone)
    assert 'probe(1)' in qt
    assert sha(app / 'qml/brand_logo.png').startswith('4f40985233e62b9c') and list(app.rglob('brand.ini'))[0].read_bytes() == b'SL'
    qml_tests(app, label)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21, ('qml test polluted unpacked dir', root)
    print(label, 'VBF FULL VERIFICATION PASS', flush=True)
    return app

verify(raw_named, 'raw')

desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_VA_V42修复包')
if desk.exists():
    assert all(p.name in ('31667039VA.vbf', 'CarPlay_ULTRA_VA_V42.zip', '安装必看.txt') for p in desk.iterdir()), f'unexpected files in {desk}'
else:
    desk.mkdir()
dst = desk / '31667039VA.vbf'
shutil.copyfile(raw_named, dst)
txt_p = desk / '安装必看.txt'
txt_p.write_bytes(readme_b)

zp = desk / 'CarPlay_ULTRA_VA_V42.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039VA.vbf')
    z.write(txt_p, arcname='安装必看.txt')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039VA.vbf', '安装必看.txt'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039VA.vbf')).hexdigest() == sha(dst)
    z.extract('31667039VA.vbf', B / 'zip_extracted')

desk_app = verify(dst, 'desktop_final')
verify(B / 'zip_extracted/31667039VA.vbf', 'from_desktop_zip')
assert desk_app == B / 'verify_desktop_final/HDD3/Qt/0x000000B9/app'

for p, h in prot:
    assert sha(p) == h, ('protected historical package changed after pack', p)
assert sha(W / 'out/CarPlayUZ.exe') == uz_prev['exe_sha256']['CarPlayUZ.exe']
assert sha(W / 'out/CarPlayUZRx.exe') == uz_prev['exe_sha256']['CarPlayUZRx.exe']
assert (W0 / 'src/session.h').read_bytes() != (W / 'src/session.h').read_bytes()
print('PROTECTED HISTORICAL VBF/ZIPs & W/W0 baselines UNCHANGED after pack', flush=True)

result = {
    'tag': 'VA', 'version': 42, 'sw_version': 'VA', 'part': '31667039',
    'buildver': BUILDVER,
    'modified_vs_uz': modified_vs_w,
    'main_canvas': [748, 856], 'main_physical_mm': [134, 153], 'main_maxFPS': 50,
    'cluster_canvas': [640, 480], 'cluster_physical_mm': [110, 83], 'cluster_maxFPS': 30,
    'cluster_safe_area': [168, 34, 304, 380],
    'cluster_url': MAP_CENTER.decode(),
    'cluster_prime_url': MAP_RIGHT.decode(),
    'finder_timing': {'Second_ms': 10000, 'Third_ms': 35000, 'part2_duration_ms': 25000},
    'upstream_base': 'klusekP 998f5f5e finder.h verbatim (only Second/Third 40/65s -> 10/35s) + luka-dev altscreen_hook.c verbatim URLs/order/displayPanels/initialVideoStreams/showsInstruments/right-prime->center chain (no uiContext)',
    'audio_untouched': True,
    'wired_only': True, 'bt_exe_in_package': False, 'forensic_export_removed': True,
    'total_files_in_vbf': 21, 'app_files_in_vbf': 18,
    'exe_sha256': {'CarPlayVA.exe': sha(BINS / 'CarPlayVA.exe'), 'CarPlayVARx.exe': sha(BINS / 'CarPlayVARx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'readme_sha256': sha(txt_p),
    'offline_verified': True, 'real_car_verified': False,
}
(R / 'va_v42_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_VA_V42_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
