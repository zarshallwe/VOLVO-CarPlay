import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W_UZ = R / 'work_UZ_V41_final'        # UZ/V41 (read-only, audio baseline)
W_UY = R / 'work_UY_V40_final'        # UY/V40 (read-only, finder baseline)
VC = R / 'work_VC_V44_final'          # VC/V44 mother (read-only)
VD = R / 'work_VD_V45_final'          # VD/V45 target
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')

MAP_URL  = b'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user'
BUILDVER = 'v1.0.4-VD-V45'

# --- 0. Protected historical packages & mother source trees (PRE-PACK) ---
prot = [
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf'), 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf'), 'b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UV_V37修复包\31667039UV.vbf'), 'ee66fc642c9e8fab72f799f49657e7f752a53035765bf91ba6744688ba541cac'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UW_V38修复包\31667039UW.vbf'), '41f7ec65c361a508548567ff4f65066e65b498dc012adf8e18574fec5b990146'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UX_V39修复包\31667039UX.vbf'), 'a5992cf70c57e91049cb913754e90dfef96cf1b7845ea09bdc3525795b35bea5'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包\31667039UY.vbf'), 'e0a5acda10d7202b999146defefad5d4068846526a21ddc695fd666a4d6f99fb'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包\CarPlay_ULTRA_UY_V40.zip'), 'd86cf3654355ac409440f5beb3065abafaef75238e94216d619434c28584a7fc'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_VB_V43修复包\31667039VB.vbf'), 'd84cd6d94672ed306e55e8ab074a1d29433ce8a260ee2560b48503ea15379e3f'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_VC_V44修复包\31667039VC.vbf'), 'cefd2f2d321772e4800f810ee51a11bbed98ad8e998c01cd4829e2225619dfa9'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_VC_V44修复包\CarPlay_ULTRA_VC_V44.zip'), '54fddd5531aab3bcdae4f422f3facbeb764f4eda3b5af1636d243fa5e86ed01a'),
]
va_prev = json.loads((R / 'va_v42_result.json').read_text(encoding='utf-8'))
prot.append((pathlib.Path(va_prev['vbf_path']), va_prev['vbf_sha256']))
prot.append((pathlib.Path(va_prev['zip_path']), va_prev['zip_sha256']))
vc_prev = json.loads((R / 'vc_v44_result.json').read_text(encoding='utf-8'))
assert pathlib.Path(vc_prev['vbf_path']).name == '31667039VC.vbf' and vc_prev['vbf_sha256'] == 'cefd2f2d321772e4800f810ee51a11bbed98ad8e998c01cd4829e2225619dfa9'
assert vc_prev['zip_sha256'] == '54fddd5531aab3bcdae4f422f3facbeb764f4eda3b5af1636d243fa5e86ed01a'
for p, h in prot:
    assert p.is_file() and sha(p) == h, ('protected historical package changed before pack', p)
print('PROTECTED HISTORICAL PACKAGES INTACT (pre-pack, %d items incl. VC/V44)' % len(prot), flush=True)

vc_snap = json.loads((R / 'vc_before_vd_mother_snapshot.json').read_text(encoding='utf-8'))
assert len(vc_snap) == 434
for rel, h in vc_snap.items():
    assert sha(VC / rel) == h, ('VC mother source changed', rel)
print('VC mother source snapshot unchanged: PASS (%d files)' % len(vc_snap), flush=True)

# QML matrix test for VD derived from UY matrix
uy_mat = (R / 'test_uy_qml_matrix.py').read_text(encoding='utf-8')
assert "root.property('version') == 'V40'" in uy_mat and 'UY QML NO-FORENSIC MATRIX PASS' in uy_mat
vd_mat = uy_mat.replace("root.property('version') == 'V40'", "root.property('version') == 'V45'").replace('UY QML NO-FORENSIC MATRIX PASS', 'VD QML NO-FORENSIC MATRIX PASS')
mat_path = R / 'test_vd_qml_matrix.py'
mat_path.write_text(vd_mat, encoding='utf-8')

def files_map(root):
    return {p.relative_to(root).as_posix(): p for p in root.rglob('*')
            if p.is_file() and 'out' not in p.relative_to(root).parts and '__pycache__' not in p.parts and p.suffix != '.pyc'}

fvd, fvc = files_map(VD), files_map(VC)
added = sorted(set(fvd) - set(fvc))
removed = sorted(set(fvc) - set(fvd))
assert added == [] and removed == [], ('unexpected added/removed source files vs VC', added, removed)
modified_vs_vc = sorted(k for k in set(fvd) & set(fvc) if fvd[k].read_bytes() != fvc[k].read_bytes())
expected_mod = sorted(['app.conf', 'preview.py', 'qml/main.qml', 'src/cpflow.h', 'src/dim_compact.h',
                       'src/finder.h', 'src/main.cpp', 'src/receiver.cpp', 'src/session.h', 'src/sock.h'])
assert modified_vs_vc == expected_mod, ('modified files vs VC differ from expected', modified_vs_vc)
print('FILE SET PASS vs VC: 0 added, 0 removed, 10 expected modified', flush=True)

# Audio protected hashes & UZ byte-equality
expected_audio_sha = {
    'voice.h': '080438fd4fe60dcc74a2acc7a23a4b32ee9d18c711fbcdd748e3543efdad620a',
    'lent.h':  'ee34c1247a4cd00de6b1a4816903dc73f78289e7834a7556160f4519bc42dd0a',
    'route.h': 'b29ba6adcaad7e628c9393dee81641fbe13b33c22f1df15191b1552397080c79',
    'mix.h':   'c92ff00c902900950dbe34c2eac0ca6f95dddbd48ad243aa7ab9ef9ca62c728e',
}
for n, h in expected_audio_sha.items():
    assert sha(VD / 'src' / n) == h and sha(W_UZ / 'src' / n) == h

src_session = (VD / 'src/session.h').read_text(encoding='utf-8').replace('\r\n', '\n')
src_main = (VD / 'src/main.cpp').read_text(encoding='utf-8').replace('\r\n', '\n')
src_cpflow = (VD / 'src/cpflow.h').read_text(encoding='utf-8').replace('\r\n', '\n')
src_receiver = (VD / 'src/receiver.cpp').read_text(encoding='utf-8').replace('\r\n', '\n')
src_finder = (VD / 'src/finder.h').read_text(encoding='utf-8').replace('\r\n', '\n')
src_dim = (VD / 'src/dim.h').read_text(encoding='utf-8').replace('\r\n', '\n')
src_dim_compact = (VD / 'src/dim_compact.h').read_text(encoding='utf-8').replace('\r\n', '\n')

strip_comments = lambda s: re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', s)
code_s = strip_comments(src_session)
code_m = strip_comments(src_main)
code_cflow = strip_comments(src_cpflow)
code_r = strip_comments(src_receiver)
code_finder = strip_comments(src_finder)
ns_s = re.sub(r'\s+', '', code_s)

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

# --- 1. VD source logic gates (VD-specific, no VC legacy assumptions) ---
fn_disp = extract_fn(code_s, 'display'); ns_d = re.sub(r'\s+', '', fn_disp)
assert 'map?30u:50u' in ns_d and 'map?110u:134u' in ns_d and 'map?83u:153u' in ns_d
assert 'area(88,42,464,370)' in ns_d and 'area(168,34,304,380)' not in ns_d
assert 'if(!map){w.set(d,"features",10u);w.set(d,"primaryInputDevice",1u);}' in ns_d
assert 'initialVideoStreams' in ns_d and '"uid",map?MapId:MainId' in ns_d and '"uuid",map?MapId:MainId' in ns_d
assert 'nightMode' not in ns_d and 'showsInstruments' in ns_d
assert 'showsInstruments' in fn_disp and '"Instrument Cluster"' in fn_disp
assert 'w.set(d,"initialURL",MapUrl)' in ns_d

assert 'MapUrl[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user";' in ns_s
for lit in re.findall(r'"([^"\n]*)"', code_s):
    assert 'maneuverLayout' not in lit and not lit.endswith('Aligned'), ('forbidden URL layout literal', lit)
    assert 'showETA=no' not in lit, ('forbidden showETA=no literal', lit)
    assert lit not in ('setNightMode', 'uiContext'), ('forbidden protocol literal', lit)
assert 'mapNight' not in code_s and 'MapUrlFlip' not in code_s and 'MapUrlPrime' not in code_s
assert 'sendMapShowUI' in code_s and 'sendMapCmd' not in code_s and 'sendMapCmd' not in code_cflow
fn_sm = extract_fn(code_s, 'sendMapShowUI')
assert '"showUI"' in fn_sm and '"stopUI"' not in fn_sm and '"forceKeyFrame"' not in fn_sm and 'updateViewArea' not in fn_sm

assert 'mapShowUi.tick(t);' in ns_s and 'mapShowUi.next(t,cmd)' in ns_s and 'mapShowUi.markSent(cseq)' in ns_s
assert 'mapShowUi.clear(nextMapGen())' in ns_s and code_s.count('mapShowUi.endGeneration()') >= 2
assert code_s.count('command("changeModes"') == 1
fn_change = extract_fn(code_s, 'change'); ns_c = re.sub(r'\s+', '', fn_change)
assert '"resourceID",2u' in ns_c and 'resourceID",1u' not in ns_c
assert 'letGo=1;' in code_s and 'disableBluetooth' in code_s

# Logo flow: zero UI Sleep in userCarPlayRequest, exact own-Rx identity, worker cleanup, Home not pulled back
ns_mc = re.sub(r'\s+', '', code_m)
fn_user = extract_fn(code_m, 'userCarPlayRequest')
assert 'Sleep(' not in fn_user, 'userCarPlayRequest must never block UI thread with Sleep'
assert '0x000000b9' in code_m and 'CarPlayVDLogoKick' in code_m and 'CarPlayVDLogoKick' in code_r
assert 'workerBusy' in code_cflow and 'in.workerBusy' in code_cflow and 'explicitKickPending' in code_cflow
assert 'in.explicitKickPending' not in code_cflow  # compile-error typo must stay fixed
assert 'in.sinceProgressMs>=45000u' in re.sub(r'\s+', '', code_cflow)
assert 'in.sinceProgressMs>=45000u||in.rxAgeMs' not in re.sub(r'\s+', '', code_cflow)
assert 'finder::boost' not in code_r and 'ask(pairing::me.mac)' in src_finder and '8000' in src_finder and '1500' in src_finder
assert 'early(' not in code_r and 'preSetupLineExpired' in code_s

# dim_compact AMap-only chroma gate present; dim.h calls apply exactly twice
assert 'dim_compact::apply(' in src_dim and src_dim.count('dim_compact::apply(') == 2 and '#include "dim_compact.h"' in src_dim
assert 'bluePct' in src_dim_compact and 'cardU' in src_dim_compact and 'bluePct<65' in re.sub(r'\s+', '', src_dim_compact)

# Dead code absence (user explicit request)
for dead in ('logoRxAction', 'allowLogoRestart', 'saveSettings(', 'restartingForAudio', 'topAligned', 'rightAligned'):
    assert dead not in code_m and dead not in code_cflow and dead not in code_s and dead not in code_r, ('dead symbol present', dead)
for bad_ver in ('VB/V43', 'VA/V42', 'UZ/V41', 'VC/V44', 'V44'):
    assert bad_ver not in code_m and bad_ver not in code_r and bad_ver not in code_s and bad_ver not in code_cflow
assert 'VD/V45' in code_m and 'VD/V45' in code_s and 'VD/V45' in code_r

# Audio blocks byte-identical vs UZ
uz_ss = (W_UZ / 'src/session.h').read_text(encoding='utf-8').replace('\r\n', '\n')
def fblock(txt, marker):
    i = txt.index(marker); b = txt.index('{', i); depth = 0
    for j in range(b, len(txt)):
        if txt[j] == '{': depth += 1
        elif txt[j] == '}':
            depth -= 1
            if depth == 0: return txt[i:j+1]
    raise ValueError('unbalanced ' + marker)
for m in ('static void format(Node *to', 'static void latency(Node *to', 'static bool change(unsigned type) {', 'static void fingers() {', 'struct Sounds {'):
    assert fblock(src_session, m) == fblock(uz_ss, m), ('audio block vs UZ changed', m)
def seg(t, a, b):
    i = t.index(a); j = t.index(b, i)
    return t[i:j]
for a, b in [('static void format(Node *to', 'static Node *area('), ('struct Sounds {', 'static Line lines[3];'), ('    a=w.set(r,"audioLatencies",w.array());', '    a=w.set(r,"extendedFeatures",w.array());')]:
    assert seg(src_session, a, b) == seg(uz_ss, a, b), ('audio vs UZ diff', a)

app_conf = (VD / 'app.conf').read_text(encoding='utf-8')
assert re.search(r'^\s*Version\s*=\s*45\s*$', app_conf, re.M) and 'ApplicationName = CarPlay Ultra' in app_conf
assert 'VersionName = 1.0.4-VD-V45' in app_conf
assert "expected_ver = 'V45'" in (VD / 'preview.py').read_text(encoding='utf-8')
assert 'property string version: "V45"' in (VD / 'qml/main.qml').read_text(encoding='utf-8')

# Re-run full host tests + NV12 11-case tests freshly on exact source bytes being packed
print('Running fresh host C++ tests (opt + UBSan) & NV12 11-case verify before packaging...', flush=True)
subprocess.check_call([VPY, str(R / 'run_vd_host_tests.py')])
subprocess.check_call([VPY, str(R / 'run_vd_nv12_verify.py')])
print('ALL VD SOURCE LOGIC GATES + FRESH HOST/NV12 TESTS PASS', flush=True)

# --- 2. PE checks ---
view_src = VD / 'out/CarPlayVD.exe'
rx_src = VD / 'out/CarPlayVDRx.exe'
assert view_src.is_file() and rx_src.is_file()
ex_mt = min(view_src.stat().st_mtime, rx_src.stat().st_mtime)
newer_src = [str(p) for k, p in fvd.items() if (k.startswith('src/') or k.startswith('qml/')) and p.stat().st_mtime > ex_mt]
assert not newer_src, ('source newer than built EXE', newer_src)

BINS = R / 'vd_v45_bins'
shutil.rmtree(BINS, ignore_errors=True)
BINS.mkdir(exist_ok=True)
for p in (view_src, rx_src):
    d = p.read_bytes()
    assert d[:2] == b'MZ'
    pe_off = struct.unpack_from('<I', d, 0x3c)[0]
    assert struct.unpack_from('<H', d, pe_off + 4)[0] == 0x01c2
    print(p.name, 'size=', len(d), 'machine=0x01c2', 'sha256=', sha(p), flush=True)
    shutil.copy2(p, BINS / p.name)

view = (BINS / 'CarPlayVD.exe').read_bytes()
rx = (BINS / 'CarPlayVDRx.exe').read_bytes()

for needle in (u16('CarPlayVDRx.exe'), u16('CarPlay Ultra'), u16('VD/V45'), u16('0x000000b9'), u16('CarPlayVDLogoKick')):
    assert needle in view, ('missing View marker', needle[:60])
for bad in (b'CarPlayVDBt', u16('CarPlayVDBt'), b'CarPlayVCBt', u16('CarPlayVCBt'), b'CarPlayVBBt', u16('CarPlayVBBt'),
            b'btapi4.dll', u16('btapi4.dll'), u16('Bt.exe'),
            u16('CarPlayVC.exe'), u16('CarPlayVB.exe'), u16('CarPlayVARx.exe'), u16('CarPlayVA.exe'),
            u16('CarPlayUZ.exe'), u16('CarPlayUY.exe'), u16('forensic_state.txt'), u16('全量深度取证'),
            u16('carplay ultra'), u16('VC/V44'), u16('UZ/V41'), u16('VA/V42'), u16('VB/V43'), u16('0x000000E9')):
    assert bad not in view, ('rejected View string present', bad)

for needle in (MAP_URL, b'showETA=yes', b'showsInstruments', b'altScreen', b'viewAreas', b'suggestUI',
               b'displayPanels', b'initialVideoStreams', b'Instrument Cluster', u16('VD/V45'), u16('CarPlayVDLogoKick'),
               u16('%u [receiver] VD/V45 showsInstruments complementary + safeArea 464 + luka direct showUI suggestUI, 111 640x480'),
               u16('%u [events] VD/V45 suggestUI on Events line: 200 OK, luka direct showUI chain=0')):
    assert needle in rx, ('missing Rx marker', needle[:60])
assert b'identity.bin' in rx or u16('identity.bin') in rx
for bad in (b'showETA=no', b'maneuverLayout', b'setNightMode', b'uiContext', u16('uiContext'),
            u16('part 2: the phone is sent'), b'deepdump', u16('deepdump'),
            b'CarPlayVDBt', u16('CarPlayVDBt'), b'CarPlayVCBt', u16('CarPlayVCBt'), b'CarPlayVBBt', b'btapi4.dll', u16('btapi4.dll'),
            b'forensic_state.txt', u16('forensic_state.txt'), u16('Bt.exe'),
            u16('CarPlayVC.exe'), u16('CarPlayVB.exe'), u16('CarPlayVARx.exe'), u16('CarPlayUZ.exe'), u16('CarPlayUY.exe'),
            u16('carplay ultra'), u16('VC/V44'), u16('UZ/V41'), u16('VA/V42'), u16('VB/V43')):
    assert bad not in rx, ('rejected Rx string present', bad)
print('PE STRING RED-LINE CHECKS PASS (View & Rx, AMap-only showsInstruments present)', flush=True)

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
assert set(v_imp) == {'COREDLL.dll', 'Qt5Core.dll', 'Qt5Gui.dll', 'Qt5Quick.dll'}, v_imp
assert not any('bt' in x.lower() or 'blue' in x.lower() for x in v_imp)
assert r_imp == ['COREDLL.dll'], r_imp

# --- 3. Pack VBF from UN baseline ---
spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
bp.VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
VBF_PY = bp.VBF_PY
assert pathlib.Path(VBF_PY).is_file()

B = R / 'vd_v45_pack_build'
shutil.rmtree(B, ignore_errors=True)
B.mkdir()
un = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf')
ref = bp.unpack_vbf(un, B / 'un_ref')
st = B / 'staging'
shutil.copytree(ref, st)
for p in list(st.glob('*.exe')):
    p.unlink()
for n in ('CarPlayVD.exe', 'CarPlayVDRx.exe'):
    shutil.copy2(BINS / n, st / n)
shutil.copyfile(VD / 'qml/main.qml', st / 'qml/main.qml')

manifest = bp.make_manifest('CarPlay Ultra', 45, BUILDVER, 'CarPlayVD.exe')
(st / 'ManifestFile.ini').write_bytes(manifest)

st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayVD.exe', 'CarPlayVDRx.exe']
assert not list(st.rglob('*Bt*')) and not (st / 'btapi4.dll').exists()

v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
noncode = [x for x in st_files if x not in ('CarPlayVD.exe', 'CarPlayVDRx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert len(noncode) == 14
for rel in noncode:
    assert (st / rel).read_bytes() == (v35st / rel).read_bytes(), rel
assert sha(st / 'qml/brand_logo.png').startswith('4f40985233e62b9c')
bfiles = list(st.rglob('brand.ini'))
assert len(bfiles) == 1 and bfiles[0].read_bytes() == b'SL'

rawdir = B / 'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'VD', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw_named = B / '31667039VD.vbf'
shutil.copyfile(raws[0], raw_named)
print('RAW VBF packed:', raw_named.name, raw_named.stat().st_size, flush=True)

readme_b = (R / 'readme_vd_v45.txt').read_text(encoding='utf-8').encode('utf-8-sig')

def qml_tests(app, label):
    out = B / f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (VD / 'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V45'") == 1
    for needle in ('base = Path(__file__).resolve().parent', "(base / 'out').mkdir(exist_ok=True)", "base / f'out/test_{mode}_launch_mid.png'", "str(base / 'out/test_tile.png')"):
        assert src.count(needle) == 1, ('preview.py template anchor missing', needle)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out / 'preview_vd.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    print(label, 'preview.py --test OK ->', [l for l in r.stdout.splitlines() if 'pixel-center' in l][-1], flush=True)
    m = subprocess.run([VPY, '-X', 'utf8', str(mat_path), str(app)], capture_output=True, text=True, env=env, timeout=60)
    assert m.returncode == 0 and 'VD QML NO-FORENSIC MATRIX PASS' in m.stdout, (label, 'matrix', m.stdout, m.stderr)
    print(label, m.stdout.strip(), flush=True)

def verify(vbf, label):
    print('VERIFY', label, str(vbf), flush=True)
    sp = importlib.util.spec_from_file_location('vm_' + label, VBF_PY)
    vm = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(vm)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"VD"\s*;', hdr), hdr[:300]
    assert re.search(r'sw_part_number\s*=\s*"31667039"\s*;', hdr), hdr[:300]
    info = subprocess.run([VPY, '-B', VBF_PY, 'info', str(vbf)], capture_output=True, text=True)
    assert info.returncode == 0 and 'checksums, offsets and sizes all agree' in info.stdout, info.stdout + info.stderr
    root = B / f'verify_{label}'
    if root.exists():
        shutil.rmtree(root)
    app = bp.unpack_vbf(vbf, root)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21
    rel = sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file())
    assert rel == st_files
    for x in rel:
        assert (app / x).read_bytes() == (st / x).read_bytes(), x
    assert not list(root.rglob('*Bt*')) and not list(root.rglob('btapi4.dll'))
    assert sha(app / 'CarPlayVD.exe') == sha(BINS / 'CarPlayVD.exe')
    assert sha(app / 'CarPlayVDRx.exe') == sha(BINS / 'CarPlayVDRx.exe')
    v_view = (app / 'CarPlayVD.exe').read_bytes()
    v_rx = (app / 'CarPlayVDRx.exe').read_bytes()
    assert u16('CarPlayVDRx.exe') in v_view and b'CarPlayVDBt' not in v_view and b'CarPlayVDBt' not in v_rx and u16('forensic_state.txt') not in v_view
    assert u16('VD/V45') in v_view and u16('VC/V44') not in v_view and u16('CarPlay Ultra') in v_view
    assert MAP_URL in v_rx and b'showsInstruments' in v_rx and b'setNightMode' not in v_rx and b'showETA=no' not in v_rx and b'displayPanels' in v_rx
    assert u16('CarPlayVDLogoKick') in v_view and u16('CarPlayVDLogoKick') in v_rx and b'maneuverLayout' not in v_rx

    raw_m = (app / 'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"CarPlay Ultra"') == 38
    assert re.search(r'ApplicationVersion\s*=\s*45\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayVD.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert 'PartNumber              = "49000185AA"' in mt
    assert '0x000000E9' not in mt and 'ServiceProcessName' not in mt and 'carplay ultra' not in mt

    qt = (app / 'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V45"' in qt
    assert '（' not in qt and '）' not in qt
    for gone in ('全量深度取证', '取消深度取证', 'probe(7)', 'probe(8)', 'probe(2)', 'probe(5)', 'probe(3)', 'probe(4)', 'probe(6)',
                 '导出日志', '存到U盘', 'logExportBtn', 'progExportBtn', 'forensicStatusText', 'ddStage', 'VoCao'):
        assert gone not in qt, ('QML forbidden token present', gone)
    assert 'probe(1)' in qt
    assert sha(app / 'qml/brand_logo.png').startswith('4f40985233e62b9c') and list(app.rglob('brand.ini'))[0].read_bytes() == b'SL'
    qml_tests(app, label)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21, ('qml test polluted unpacked dir', root)
    print(label, 'VBF FULL VERIFICATION PASS', flush=True)
    return app

verify(raw_named, 'raw')

desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_VD_V45修复包')
if desk.exists():
    shutil.rmtree(desk)
desk.mkdir()
dst = desk / '31667039VD.vbf'
shutil.copyfile(raw_named, dst)
txt_p = desk / '安装必看.txt'
txt_p.write_bytes(readme_b)

zp = desk / 'CarPlay_ULTRA_VD_V45.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039VD.vbf')
    z.write(txt_p, arcname='安装必看.txt')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039VD.vbf', '安装必看.txt'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039VD.vbf')).hexdigest() == sha(dst)
    z.extract('31667039VD.vbf', B / 'zip_extracted')

desk_app = verify(dst, 'desktop_final')
verify(B / 'zip_extracted/31667039VD.vbf', 'from_desktop_zip')
assert desk_app == B / 'verify_desktop_final/HDD3/Qt/0x000000B9/app'

for p, h in prot:
    assert sha(p) == h, ('protected historical package changed after pack', p)
for rel, h in vc_snap.items():
    assert sha(VC / rel) == h, ('VC mother source changed after pack', rel)
print('PROTECTED HISTORICAL PACKAGES & VC MOTHER UNCHANGED after pack', flush=True)

result = {
    'tag': 'VD', 'version': 45, 'sw_version': 'VD', 'part': '31667039',
    'buildver': BUILDVER,
    'modified_vs_vc': modified_vs_vc, 'added_vs_vc': added, 'removed_vs_vc': removed,
    'main_canvas': [748, 856], 'main_physical_mm': [134, 153], 'main_maxFPS': 50,
    'cluster_canvas': [640, 480], 'cluster_physical_mm': [110, 83], 'cluster_maxFPS': 30,
    'cluster_safe_area': [88, 42, 464, 370],
    'cluster_properties': ['Instrument Cluster', 'showsInstruments'],
    'cluster_display_location_expected': 0,
    'cluster_url': MAP_URL.decode(),
    'brand_name': 'CarPlay Ultra',
    'self_use_only': True, 'group_version_included': False,
    'audio_untouched': True, 'audio_matches_uz': True,
    'wired_only': True, 'bt_exe_in_package': False, 'forensic_export_removed': True,
    'total_files_in_vbf': 21, 'app_files_in_vbf': 18,
    'exe_sha256': {'CarPlayVD.exe': sha(BINS / 'CarPlayVD.exe'), 'CarPlayVDRx.exe': sha(BINS / 'CarPlayVDRx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'readme_sha256': sha(txt_p),
    'offline_verified': True, 'real_car_verified': False,
}
(R / 'vd_v45_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_VD_V45_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
