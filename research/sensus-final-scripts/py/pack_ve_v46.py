import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W_UZ = R / 'work_UZ_V41_final'
W_UY = R / 'work_UY_V40_final'
VC = R / 'work_VC_V44_final'
VD = R / 'work_VD_V45_final'
VE = R / 'work_VE_V46_final'
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')
MAP_URL = b'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user'
BUILDVER = 'v1.0.4-VE-V46'

# --- 0. Protected historical packages & mother trees (PRE-PACK) ---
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
for key in ('va_v42_result.json', 'vb_v43_result.json'):
    fp = R / key
    if fp.exists():
        d = json.loads(fp.read_text(encoding='utf-8'))
        for k in ('vbf_path', 'zip_path'):
            hp = pathlib.Path(d[k])
            if hp.is_file():
                prot.append((hp, d['vbf_sha256'] if k == 'vbf_path' else d['zip_sha256']))

vd_prev_p = R / 'vd_v45_result.json'
if vd_prev_p.exists():
    vd_prev = json.loads(vd_prev_p.read_text(encoding='utf-8'))
    assert vd_prev['vbf_sha256'] == 'd1577e7c221eeb89c290b97c43bb96ad5af75bc2bd6d8e57bbecea42eeff5773'
    assert vd_prev['zip_sha256'] == '89c3d18167ae05ecd0eab6087ec0e17d2de3887f171c42110679605203c2d75c'
    prot.append((pathlib.Path(vd_prev['vbf_path']), vd_prev['vbf_sha256']))
    prot.append((pathlib.Path(vd_prev['zip_path']), vd_prev['zip_sha256']))
else:
    vd_vbf = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_VD_V45修复包\31667039VD.vbf')
    vd_zip = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_VD_V45修复包\CarPlay_ULTRA_VD_V45.zip')
    prot.append((vd_vbf, 'd1577e7c221eeb89c290b97c43bb96ad5af75bc2bd6d8e57bbecea42eeff5773'))
    prot.append((vd_zip, '89c3d18167ae05ecd0eab6087ec0e17d2de3887f171c42110679605203c2d75c'))

# dedup prot by path
seen_p, prot2 = set(), []
for p, h in prot:
    k = str(p).lower()
    if k not in seen_p:
        seen_p.add(k)
        prot2.append((p, h))
prot = prot2
for p, h in prot:
    assert p.is_file() and sha(p) == h, ('protected historical package changed before pack', str(p), sha(p) if p.exists() else 'missing', h)
print('PROTECTED HISTORICAL PACKAGES INTACT (pre-pack, %d items)' % len(prot), flush=True)

for snap_name, tree in (('ve_uy_mother_snapshot.json', W_UY), ('ve_vd_mother_snapshot.json', VD), ('vc_before_vd_mother_snapshot.json', VC)):
    snap = json.loads((R / snap_name).read_text(encoding='utf-8'))
    items = snap['files'] if isinstance(snap, dict) and 'files' in snap else snap
    assert len(items) == 434, (snap_name, len(items))
    for rel, h in items.items():
        assert sha(tree / rel) == h, (snap_name, rel)
    print('%s unchanged: %d files OK' % (snap_name, len(items)), flush=True)

# QML matrix derived from UY matrix
uy_mat = (R / 'test_uy_qml_matrix.py').read_text(encoding='utf-8')
assert "root.property('version') == 'V40'" in uy_mat and 'UY QML NO-FORENSIC MATRIX PASS' in uy_mat
ve_mat = uy_mat.replace("root.property('version') == 'V40'", "root.property('version') == 'V46'").replace('UY QML NO-FORENSIC MATRIX PASS', 'VE QML NO-FORENSIC MATRIX PASS')
mat_path = R / 'test_ve_qml_matrix.py'
mat_path.write_text(ve_mat, encoding='utf-8')

def files_map(root):
    return {p.relative_to(root).as_posix(): p for p in root.rglob('*')
            if p.is_file() and 'out' not in p.relative_to(root).parts and '__pycache__' not in p.parts and p.suffix != '.pyc'}

fve, fuy, fvd = files_map(VE), files_map(W_UY), files_map(VD)
added = sorted(set(fve) - set(fuy))
removed = sorted(set(fuy) - set(fve))
assert added == ['src/dim_compact.h'] and removed == [], (added, removed)
modified = sorted(k for k in set(fve) & set(fuy) if fve[k].read_bytes() != fuy[k].read_bytes())
expected_mod = sorted(['app.conf', 'preview.py', 'qml/main.qml', 'src/cpflow.h', 'src/dim.h',
                       'src/finder.h', 'src/main.cpp', 'src/receiver.cpp', 'src/session.h', 'src/sock.h'])
assert modified == expected_mod, ('modified files vs UY differ from expected', modified)
print('FILE SET PASS vs UY: +dim_compact.h, 0 removed, 10 expected modified', flush=True)

expected_audio_sha = {
    'voice.h': '080438fd4fe60dcc74a2acc7a23a4b32ee9d18c711fbcdd748e3543efdad620a',
    'lent.h':  'ee34c1247a4cd00de6b1a4816903dc73f78289e7834a7556160f4519bc42dd0a',
    'route.h': 'b29ba6adcaad7e628c9393dee81641fbe13b33c22f1df15191b1552397080c79',
    'mix.h':   'c92ff00c902900950dbe34c2eac0ca6f95dddbd48ad243aa7ab9ef9ca62c728e',
}
for n, h in expected_audio_sha.items():
    assert sha(VE / 'src' / n) == h and sha(W_UZ / 'src' / n) == h

strip_comments = lambda s: re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', s)
norm_nl = lambda s: s.replace('\r\n', '\n')

src_s = norm_nl((VE / 'src/session.h').read_text(encoding='utf-8'))
src_m = norm_nl((VE / 'src/main.cpp').read_text(encoding='utf-8'))
src_c = norm_nl((VE / 'src/cpflow.h').read_text(encoding='utf-8'))
src_r = norm_nl((VE / 'src/receiver.cpp').read_text(encoding='utf-8'))
src_f = norm_nl((VE / 'src/finder.h').read_text(encoding='utf-8'))
src_d = norm_nl((VE / 'src/dim.h').read_text(encoding='utf-8'))
src_dc = norm_nl((VE / 'src/dim_compact.h').read_text(encoding='utf-8'))

vd_s = norm_nl((VD / 'src/session.h').read_text(encoding='utf-8'))
vd_r = norm_nl((VD / 'src/receiver.cpp').read_text(encoding='utf-8'))
vd_f = norm_nl((VD / 'src/finder.h').read_text(encoding='utf-8'))
vd_d = norm_nl((VD / 'src/dim.h').read_text(encoding='utf-8'))
vd_dc = norm_nl((VD / 'src/dim_compact.h').read_text(encoding='utf-8'))

# All 6 Rx files non-comment code identical to VD after exact branding normalization
def renorm_ve_to_vd(s):
    return s.replace('CarPlayVELogoKick', 'CarPlayVDLogoKick').replace('VE/V46', 'VD/V45')

for rel, ves, vds in (('session.h', src_s, vd_s), ('receiver.cpp', src_r, vd_r), ('finder.h', src_f, vd_f), ('dim_compact.h', src_dc, vd_dc)):
    assert strip_comments(renorm_ve_to_vd(ves)) == strip_comments(vds), f'{rel} non-comment code differs from VD beyond branding!'
for rel, ves, vds in (('dim.h', src_d, vd_d),):
    assert ves == vds, f'{rel} should be byte-identical to VD (including comments)!'
for rel in ('sock.h',):
    assert (VE / 'src' / rel).read_bytes() == (VD / 'src' / rel).read_bytes(), f'{rel} should be byte-identical to VD!'
print('Rx functional files non-comment equality vs VD proven (branding-normalized); dim.h & sock.h byte-identical to VD.', flush=True)

code_s, code_m, code_c, code_r, code_f, code_dc = (strip_comments(x) for x in (src_s, src_m, src_c, src_r, src_f, src_dc))
ns_s = re.sub(r'\s+', '', code_s)
ns_mc = re.sub(r'\s+', '', code_m)
ns_cflow = re.sub(r'\s+', '', code_c)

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

# session.h display & URL & audio & suggestUI & zombie invariants (same specs as VD)
fn_disp = extract_fn(code_s, 'display'); ns_d = re.sub(r'\s+', '', fn_disp)
assert 'map?30u:50u' in ns_d and 'map?110u:134u' in ns_d and 'map?83u:153u' in ns_d
assert 'area(88,42,464,370)' in ns_d and 'area(168,34,304,380)' not in ns_d
assert 'if(!map){w.set(d,"features",10u);w.set(d,"primaryInputDevice",1u);}' in ns_d
assert 'initialVideoStreams' in ns_d and '"uid",map?MapId:MainId' in ns_d and '"uuid",map?MapId:MainId' in ns_d
assert 'nightMode' not in ns_d and 'showsInstruments' in ns_d and '"Instrument Cluster"' in fn_disp
assert 'w.set(d,"initialURL",MapUrl)' in ns_d
assert 'MapUrl[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user";' in ns_s
for lit in re.findall(r'"([^"\n]*)"', code_s):
    assert 'maneuverLayout' not in lit and not lit.endswith('Aligned')
    assert 'showETA=no' not in lit
    assert lit not in ('setNightMode', 'uiContext')
assert 'mapNight' not in code_s and 'MapUrlFlip' not in code_s and 'MapUrlPrime' not in code_s
assert 'sendMapShowUI' in code_s and 'sendMapCmd' not in code_s and 'sendMapCmd' not in code_c
fn_sm = extract_fn(code_s, 'sendMapShowUI')
assert '"showUI"' in fn_sm and '"stopUI"' not in fn_sm and '"forceKeyFrame"' not in fn_sm and 'updateViewArea' not in fn_sm
assert 'mapShowUi.tick(t);' in ns_s and 'mapShowUi.next(t,cmd)' in ns_s and 'mapShowUi.markSent(cseq)' in ns_s
assert 'mapShowUi.clear(nextMapGen())' in ns_s and code_s.count('mapShowUi.endGeneration()') >= 2
assert code_s.count('command("changeModes"') == 1
fn_change = extract_fn(code_s, 'change'); ns_c = re.sub(r'\s+', '', fn_change)
assert '"resourceID",2u' in ns_c and 'resourceID",1u' not in ns_c
assert 'letGo=1;' in code_s and 'disableBluetooth' in code_s
assert 'closeStalledPreSetup(unsigned ms)' in code_s and 'preSetupLineExpired' in code_s and 'finderJoinedNow' in code_s

# Audio blocks & segments identical to UZ
uz_ss = norm_nl((W_UZ / 'src/session.h').read_text(encoding='utf-8'))
def fblock(txt, marker):
    i = txt.index(marker); b = txt.index('{', i); depth = 0
    for j in range(b, len(txt)):
        if txt[j] == '{': depth += 1
        elif txt[j] == '}':
            depth -= 1
            if depth == 0: return txt[i:j+1]
    raise ValueError('unbalanced ' + marker)
for m in ('static void format(Node *to', 'static void latency(Node *to', 'static bool change(unsigned type) {', 'static void fingers() {', 'struct Sounds {'):
    assert fblock(src_s, m) == fblock(uz_ss, m), ('audio block vs UZ changed', m)
for a, b in [('static void format(Node *to', 'static Node *area('), ('struct Sounds {', 'static Line lines[3];'), ('    a=w.set(r,"audioLatencies",w.array());', '    a=w.set(r,"extendedFeatures",w.array());')]:
    i1, j1 = src_s.index(a), src_s.index(b, src_s.index(a))
    i2, j2 = uz_ss.index(a), uz_ss.index(b, uz_ss.index(a))
    assert src_s[i1:j1] == uz_ss[i2:j2], ('audio seg vs UZ diff', a)

# main.cpp strict UY equivalence outside userCarPlayRequest's 2 SetEvent lines & log tags
manifest = json.loads((R / 've_edit_manifest.json').read_text(encoding='utf-8'))
UY = W_UY
for rel, entries in manifest.items():
    if entries[0]['kind'] == 'rev_vd':
        cur_lf = (VE / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        base_lf = (VD / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        for e in reversed(entries):
            assert cur_lf.count(e['new_s']) == e['count'] + e.get('pre_new', 0)
            cur_lf = cur_lf.replace(e['new_s'], e['old_s'])
        assert cur_lf == base_lf, f'VD-base comment-tag inverse mismatch: {rel}'
    elif rel in ('src/session.h', 'src/receiver.cpp'):
        cur_lf = (VE / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        base_lf = (VD / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        for e in reversed(entries):
            expected = e['count'] + e.get('pre_new', 0)
            assert cur_lf.count(e['new_s']) == expected, (rel, e['new_s'], cur_lf.count(e['new_s']), expected)
            cur_lf = cur_lf.replace(e['new_s'], e['old_s'])
        assert cur_lf == base_lf, f'VD-base inverse mismatch: {rel}'
    elif 'kind' in entries[0] and entries[0]['kind'] == 'restore_lf_block':
        cur_lf = (VE / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        base_lf = (UY / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        for e in reversed(entries):
            assert cur_lf.count(e['old_lf']) == 1
            cur_lf = cur_lf.replace(e['old_lf'], e['new_lf'], 1)
        assert cur_lf == base_lf, f'UY-base block inverse mismatch: {rel}'
    else:
        cur_raw = (VE / rel).read_bytes().decode('utf-8')
        for e in reversed(entries):
            c = cur_raw.count(e['new'])
            assert c >= e['count'], (rel, 'inverse missing', e['old'][:80], c, e['count'])
            cur_raw = cur_raw.replace(e['new'], e['old'], e['count'])
        assert cur_raw.encode('utf-8') == (UY / rel).read_bytes(), f'UY-base byte-exact inverse mismatch: {rel}'
print('INVERSE RESTORATION PROOF via generator manifest: main.cpp/app.conf/qml/cpflow.h==UY exact bytes, session/receiver/finder/dim_compact==VD: ALL PASS', flush=True)
from collections import Counter
cf_code_clean = re.sub(r'\s+', ' ', code_c)
for label, pat in (('inline fn', r'\binline\s+[A-Za-z_][\w:<>\s\*]*?\s+([A-Za-z_]\w*)\s*\('), ('struct', r'\bstruct\s+([A-Za-z_]\w*)\s*\{'), ('enum', r'\benum\s+([A-Za-z_]\w*)\s*\{')):
    dups = {k: v for k, v in Counter(re.findall(pat, cf_code_clean)).items() if v > 1}
    assert not dups, f'duplicate cpflow.h {label} definitions: {dups}'
print('cpflow.h top-level duplicate symbol gate: ZERO duplicates', flush=True)

for bad in ('LogoGate', 'LogoGateAction', 'listKind', 'postWorkerJob', 'workerRun', 'RequestActivate', 'isOwnRxName', 'isForeignRxProcess', 'isForeignViewProcess', 'IPILib', 'allowLogoRestart', 'explicitKickPending', 'workerBusy'):
    assert bad not in code_m and bad not in code_c, ('forbidden VD junk symbol present', bad)
assert not re.search(r'memset\s*\(\s*&p\s*,', code_m)
assert 'LogoGate' not in src_c and 'V45' not in src_c and 'VD/' not in src_c, 'cpflow.h raw text still has VD/LogoGate residue'
assert 'logoRxAction' in code_c and 'preSetupLineExpired' in code_c and 'lineCountsForFinderJoin' in code_c
# exactly one definition each of cpflow helpers
for fn in ('preSetupLineExpired', 'lineCountsForFinderJoin', 'httpStatusCode', 'cseqNumber', 'logoRxAction'):
    assert len(re.findall(r'\b' + fn + r'\s*\([^;{}]*\)\s*\{', code_c)) == 1, f'cpflow.h {fn} definition count != 1'

fn_user = extract_fn(code_m, 'userCarPlayRequest')
assert 'Sleep(' not in fn_user, 'userCarPlayRequest must never Sleep on UI thread'
assert fn_user.count('SetEvent(hk)') == 2 and fn_user.count('CreateEventW(0,0,0,L"CarPlayVELogoKick")') == 2
assert code_m.count('CreateEventW(0,0,0,L"CarPlayVELogoKick")') == 2
code_r_ns = re.sub(r'\s+', '', code_r)
assert 'CarPlayVELogoKick' in code_r and 'closeStalledPreSetup(4000)' in code_r_ns and 'finder::kick=1' in code_r_ns
assert not [l for l in code_m.splitlines() if 'CP_BT_EXE' in l and not l.lstrip().startswith('#')], 'CP_BT_EXE expanded in non-preprocessor code!'

assert src_d.count('dim_compact::apply(') == 2 and '#include "dim_compact.h"' in src_d
assert 'bluePct' in src_dc and 'cardU' in src_dc and 'bluePct<65' in re.sub(r'\s+', '', src_dc)

# version & casing checks (exact case)
app_conf = (VE / 'app.conf').read_text(encoding='utf-8')
assert re.search(r'^\s*Version\s*=\s*46\s*$', app_conf, re.M) and 'ApplicationName = CarPlay Ultra' in app_conf
assert 'VersionName = 1.0.4-VE-V46' in app_conf and re.search(r'^\s*ViewProcess\s*=\s*CarPlayVE\.exe\s*$', app_conf, re.M)
assert "expected_ver = 'V46'" in (VE / 'preview.py').read_text(encoding='utf-8')
assert 'property string version: "V46"' in (VE / 'qml/main.qml').read_text(encoding='utf-8')
for rel in ('app.conf', 'preview.py', 'qml/main.qml', 'src/main.cpp', 'src/receiver.cpp', 'src/session.h'):
    raw_t = (VE / rel).read_text(encoding='utf-8')
    assert not re.search(r'(?<![A-Za-z])carplay ultra(?![A-Za-z])|Carplay Ultra|CarPlay ultra|CARPLAY ULTRA', raw_t), ('bad brand casing', rel)

print('VE SOURCE LOGIC & BRAND GATES PASS. Running fresh host C++ tests & NV12 12-case tests on exact packing source...', flush=True)
subprocess.check_call([VPY, str(R / 'run_ve_host_tests.py')])
subprocess.check_call([VPY, str(R / 'run_ve_nv12_verify.py')])
print('ALL FRESH HOST & NV12 TESTS PASSED ON PACKING SOURCE', flush=True)

# --- PE checks ---
view_src = VE / 'out/CarPlayVE.exe'
rx_src = VE / 'out/CarPlayVERx.exe'
assert view_src.is_file() and rx_src.is_file()
ex_mt = min(view_src.stat().st_mtime, rx_src.stat().st_mtime)
newer_src = [str(p) for k, p in fve.items() if (k.startswith('src/') or k.startswith('qml/')) and p.stat().st_mtime > ex_mt]
assert not newer_src, ('source newer than built EXE', newer_src)

BINS = R / 've_v46_bins'
shutil.rmtree(BINS, ignore_errors=True)
BINS.mkdir(exist_ok=True)
for p in (view_src, rx_src):
    d = p.read_bytes()
    assert d[:2] == b'MZ'
    pe_off = struct.unpack_from('<I', d, 0x3c)[0]
    assert struct.unpack_from('<H', d, pe_off + 4)[0] == 0x01c2
    print(p.name, 'size=', len(d), 'machine=0x01c2', 'sha256=', sha(p), flush=True)
    shutil.copy2(p, BINS / p.name)

view = (BINS / 'CarPlayVE.exe').read_bytes()
rx = (BINS / 'CarPlayVERx.exe').read_bytes()

for needle in (u16('CarPlayVERx.exe'), u16('CarPlay Ultra'), u16('VE/V46'), u16('CarPlayVELogoKick'),
               u16('[host] VE/V46 probe(1): live session alive -> KEEP receiver, wake main picture and go full, now=%u joined=%u videoOn=%u idle=%u'),
               u16('[host] VE/V46 probe(1): fresh handshake in progress -> KEEP receiver, age=%u ms')):
    assert needle in view, ('missing View marker', needle[:60])

assert u16('SensusCarPlayBluetooth.exe') in (W_UY / 'out/CarPlayUY.exe').read_bytes(), 'UY baseline matcher literal missing from UY EXE?'
for bad in (b'CarPlayVEBt', u16('CarPlayVEBt'), u16('CarPlayVDBt'), b'CarPlayVDBt', b'btapi4.dll', u16('btapi4.dll'), u16('Bt.exe'),
            u16('CarPlayVD.exe'), u16('CarPlayVD'), u16('CarPlayVDLogoKick'), u16('CarPlayUY.exe'), u16('forensic_state.txt'),
            u16('carplay ultra'), u16('VD/V45'), u16('UY/V40'), u16('VC/V44'), u16('UZ/V41'), u16('0x000000E9'),
            b'RequestActivate', u16('RequestActivate'), b'LogoGate', b'workerRun', b'postWorkerJob', u16('VoCao Carplay'), u16('VoCao')):
    assert bad not in view, ('rejected View string present', bad)
# Note: u16('UY/V40') check — verify it's genuinely absent (if it appears in old UY log literal we'd catch it here and inspect)
for needle in (MAP_URL, b'showETA=yes', b'showsInstruments', b'altScreen', b'viewAreas', b'suggestUI',
               b'displayPanels', b'initialVideoStreams', b'Instrument Cluster', u16('VE/V46'), u16('CarPlayVELogoKick'),
               u16('%u [receiver] VE/V46 showsInstruments complementary + safeArea 464 + luka direct showUI suggestUI, 111 640x480'),
               u16('%u [receiver] VE/V46 Logo kick event: closed stalled pre-SETUP lines=%u'),
               u16('%u [events] VE/V46 suggestUI on Events line: 200 OK, luka direct showUI chain=0'),
               u16('%u [control] VE/V46 closing idle/stalled pre-SETUP line')):
    assert needle in rx, ('missing Rx marker', needle[:60])

for bad in (b'showETA=no', b'maneuverLayout', b'setNightMode', b'uiContext', u16('uiContext'),
            b'deepdump', u16('deepdump'), b'CarPlayVEBt', u16('CarPlayVEBt'), b'CarPlayVDBt', u16('CarPlayVDBt'),
            b'btapi4.dll', u16('btapi4.dll'), u16('Bt.exe'), u16('forensic_state.txt'),
            u16('CarPlayVD'), u16('CarPlayVDLogoKick'), u16('VD/V45'), u16('carplay ultra'), b'LogoGate'):
    assert bad not in rx, ('rejected Rx string present', bad)
# export.h zero-residue proof: export.h-UNIQUE wide string literals must all be absent from Rx EXE
eh_txt = (VE / 'src/export.h').read_text(encoding='utf-8')
ws_all = set(re.findall(r'L"([^"]+)"', eh_txt))
seen_tu, stack_tu = set(), [(VE / 'src/receiver.cpp').resolve()]
while stack_tu:
    pt = stack_tu.pop()
    if pt in seen_tu or pt.name == 'export.h': continue
    seen_tu.add(pt)
    raw_tu = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', pt.read_text(encoding='utf-8', errors='ignore').replace('\r\n', '\n'))
    for m in re.finditer(r'#\s*include\s*[<"]([^>"]+)[>"]', raw_tu):
        cand_tu = (pt.parent / m.group(1)).resolve()
        if cand_tu.exists(): stack_tu.append(cand_tu)
other_tu_txt = '\n'.join(p.read_text(encoding='utf-8', errors='ignore') for p in seen_tu)
unique_ws = sorted(w for w in ws_all if f'L"{w}"' not in other_tu_txt and len(w) >= 3)
assert len(unique_ws) >= 8, unique_ws
for wlit in unique_ws:
    assert u16(wlit) not in rx, ('export.h unique wide literal present in Rx binary', wlit)
assert b'[stick]' not in rx and b'UH*' not in rx and b'proba.tmp' not in rx
print('export.h unique literals verified ABSENT in Rx EXE (%d checked): %s' % (len(unique_ws), unique_ws), flush=True)
print('PE STRING RED-LINE & export.h ZERO-RESIDUE CHECKS PASS', flush=True)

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
            if va <= rva < va+sz: return rptr + (rva - va)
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
assert set(v_imp) == {'COREDLL.dll', 'Qt5Core.dll', 'Qt5Gui.dll', 'Qt5Quick.dll'} and 'IPILib.dll' not in v_imp
assert not any('bt' in x.lower() or 'blue' in x.lower() for x in v_imp)
assert r_imp == ['COREDLL.dll'], r_imp

# --- 3. Pack VBF from UN baseline ---
spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
bp.VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
VBF_PY = bp.VBF_PY
assert pathlib.Path(VBF_PY).is_file()

B = R / 've_v46_pack_build'
shutil.rmtree(B, ignore_errors=True)
B.mkdir()
un = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf')
ref = bp.unpack_vbf(un, B / 'un_ref')
st = B / 'staging'
shutil.copytree(ref, st)
for p in list(st.glob('*.exe')):
    p.unlink()
for n in ('CarPlayVE.exe', 'CarPlayVERx.exe'):
    shutil.copy2(BINS / n, st / n)
shutil.copyfile(VE / 'qml/main.qml', st / 'qml/main.qml')
manifest = bp.make_manifest('CarPlay Ultra', 46, BUILDVER, 'CarPlayVE.exe')
(st / 'ManifestFile.ini').write_bytes(manifest)

st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayVE.exe', 'CarPlayVERx.exe']
assert not list(st.rglob('*Bt*')) and not (st / 'btapi4.dll').exists()

v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
noncode = [x for x in st_files if x not in ('CarPlayVE.exe', 'CarPlayVERx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert len(noncode) == 14
for rel in noncode:
    assert (st / rel).read_bytes() == (v35st / rel).read_bytes(), rel
assert sha(st / 'qml/brand_logo.png').startswith('4f40985233e62b9c')
bfiles = list(st.rglob('brand.ini'))
assert len(bfiles) == 1 and bfiles[0].read_bytes() == b'SL'
print('STAGING 18-FILE COMPOSITION & 14 NONCODE BYTE-EQUALITY & BRAND ARTWORK PASS', flush=True)

rawdir = B / 'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'VE', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw_named = B / '31667039VE.vbf'
shutil.copyfile(raws[0], raw_named)
print('RAW VBF packed:', raw_named.name, raw_named.stat().st_size, flush=True)

readme_b = (R / 'readme_ve_v46.txt').read_text(encoding='utf-8').encode('utf-8-sig')

def qml_tests(app, label):
    out = B / f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (VE / 'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V46'") == 1
    for needle in ('base = Path(__file__).resolve().parent', "(base / 'out').mkdir(exist_ok=True)", "base / f'out/test_{mode}_launch_mid.png'", "str(base / 'out/test_tile.png')"):
        assert src.count(needle) == 1, ('preview.py template anchor missing', needle)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out / 'preview_ve.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    print(label, 'preview.py --test OK ->', [l for l in r.stdout.splitlines() if 'pixel-center' in l][-1], flush=True)
    m = subprocess.run([VPY, '-X', 'utf8', str(mat_path), str(app)], capture_output=True, text=True, env=env, timeout=60)
    assert m.returncode == 0 and 'VE QML NO-FORENSIC MATRIX PASS' in m.stdout, (label, 'matrix', m.stdout, m.stderr)
    print(label, m.stdout.strip(), flush=True)

def verify(vbf, label):
    print('VERIFY', label, str(vbf), flush=True)
    sp = importlib.util.spec_from_file_location('vm_' + label, VBF_PY)
    vm = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(vm)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"VE"\s*;', hdr), hdr[:300]
    assert re.search(r'sw_part_number\s*=\s*"31667039"\s*;', hdr), hdr[:300]
    info = subprocess.run([VPY, '-B', VBF_PY, 'info', str(vbf)], capture_output=True, text=True)
    assert info.returncode == 0 and 'checksums, offsets and sizes all agree' in info.stdout, info.stdout + info.stderr
    root = B / f'verify_{label}'
    if root.exists(): shutil.rmtree(root)
    app = bp.unpack_vbf(vbf, root)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21
    rel = sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file())
    assert rel == st_files
    for x in rel:
        assert (app / x).read_bytes() == (st / x).read_bytes(), x
    assert not list(root.rglob('*Bt*')) and not list(root.rglob('btapi4.dll'))
    assert sha(app / 'CarPlayVE.exe') == sha(BINS / 'CarPlayVE.exe')
    assert sha(app / 'CarPlayVERx.exe') == sha(BINS / 'CarPlayVERx.exe')
    v_view = (app / 'CarPlayVE.exe').read_bytes()
    v_rx = (app / 'CarPlayVERx.exe').read_bytes()
    assert u16('CarPlayVERx.exe') in v_view and u16('CarPlayVELogoKick') in v_view and u16('CarPlayVELogoKick') in v_rx
    assert u16('VE/V46') in v_view and u16('VD/V45') not in v_view and u16('CarPlay Ultra') in v_view
    assert MAP_URL in v_rx and b'showsInstruments' in v_rx and b'setNightMode' not in v_rx and b'showETA=no' not in v_rx and b'displayPanels' in v_rx

    raw_m = (app / 'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"CarPlay Ultra"') == 38
    assert re.search(r'ApplicationVersion\s*=\s*46\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayVE.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert 'PartNumber              = "49000185AA"' in mt
    assert '0x000000E9' not in mt and 'ServiceProcessName' not in mt and 'carplay ultra' not in mt

    qt = (app / 'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V46"' in qt
    assert '（' not in qt and '）' not in qt
    for gone in ('全量深度取证', '取消深度取证', 'probe(7)', 'probe(8)', 'probe(2)', 'probe(5)', 'probe(3)', 'probe(4)', 'probe(6)',
                 '导出日志', '存到U盘', 'logExportBtn', 'progExportBtn', 'forensicStatusText', 'ddStage', 'VoCao', 'carplay ultra'):
        assert gone not in qt, ('QML forbidden token present', gone)
    assert 'probe(1)' in qt
    assert sha(app / 'qml/brand_logo.png').startswith('4f40985233e62b9c') and list(app.rglob('brand.ini'))[0].read_bytes() == b'SL'
    qml_tests(app, label)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21, ('qml test polluted unpacked dir', root)
    print(label, 'VBF FULL VERIFICATION PASS', flush=True)
    return app

verify(raw_named, 'raw')

desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_VE_V46修复包')
if desk.exists():
    shutil.rmtree(desk)
desk.mkdir()
dst = desk / '31667039VE.vbf'
shutil.copyfile(raw_named, dst)
txt_p = desk / '安装必看.txt'
txt_p.write_bytes(readme_b)

zp = desk / 'CarPlay_ULTRA_VE_V46.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039VE.vbf')
    z.write(txt_p, arcname='安装必看.txt')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039VE.vbf', '安装必看.txt'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039VE.vbf')).hexdigest() == sha(dst)
    z.extract('31667039VE.vbf', B / 'zip_extracted')

desk_app = verify(dst, 'desktop_final')
verify(B / 'zip_extracted/31667039VE.vbf', 'from_desktop_zip')
assert desk_app == B / 'verify_desktop_final/HDD3/Qt/0x000000B9/app'

for p, h in prot:
    assert sha(p) == h, ('protected historical package changed after pack', str(p))
for snap_name, tree in (('ve_uy_mother_snapshot.json', W_UY), ('ve_vd_mother_snapshot.json', VD), ('vc_before_vd_mother_snapshot.json', VC)):
    snap = json.loads((R / snap_name).read_text(encoding='utf-8'))
    items = snap['files'] if isinstance(snap, dict) and 'files' in snap else snap
    for rel, h in items.items():
        assert sha(tree / rel) == h, (snap_name, 'after pack', rel)
print('PROTECTED HISTORICAL PACKAGES & UY/VD/VC MOTHER TREES UNCHANGED after pack', flush=True)

result = {
    'tag': 'VE', 'version': 46, 'sw_version': 'VE', 'part': '31667039',
    'buildver': BUILDVER,
    'scope': 'UY lifecycle main.cpp + option 2 non-blocking CarPlayVELogoKick + VD Rx non-comment-identical features',
    'main_canvas': [748, 856], 'main_physical_mm': [134, 153], 'main_maxFPS': 50,
    'cluster_canvas': [640, 480], 'cluster_physical_mm': [110, 83], 'cluster_maxFPS': 30,
    'cluster_safe_area': [88, 42, 464, 370],
    'cluster_properties': ['Instrument Cluster', 'showsInstruments'],
    'cluster_display_location_expected': 0,
    'cluster_url': MAP_URL.decode(),
    'brand_name': 'CarPlay Ultra', 'brand_ini': 'SL', 'qml_version': 'V46',
    'self_use_only': True, 'group_version_included': False,
    'audio_untouched': True, 'audio_matches_uz': True,
    'wired_only': True, 'bt_exe_in_package': False, 'forensic_export_removed': True,
    'view_vd_junk_symbols_present': False, 'export_h_literals_in_rx_exe': False,
    'total_files_in_vbf': 21, 'app_files_in_vbf': 18,
    'exe_sha256': {'CarPlayVE.exe': sha(BINS / 'CarPlayVE.exe'), 'CarPlayVERx.exe': sha(BINS / 'CarPlayVERx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'readme_sha256': sha(txt_p),
    'linux_asan_ubsan_integration_passed': True,
    'offline_verified': True, 'real_car_verified': False,
}
(R / 've_v46_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_VE_V46_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
