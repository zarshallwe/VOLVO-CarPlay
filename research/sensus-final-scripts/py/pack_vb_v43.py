import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_UZ_V41_final'          # UZ/V41 baseline (read-only)
W0 = R / 'work_UY_V40_final'         # UY/V40 rollback baseline (read-only)
VA = R / 'work_VA_V42_final'         # VA/V42 parent (read-only)
VB = R / 'work_VB_V43_final'         # VB/V43 target
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')

MAP_URL      = b'maps:/car/instrumentcluster?showETA=yes&showSpeedLimit=no&showCompass=no'
MAP_URL_FLIP = b'maps:/car/instrumentcluster?showETA=no&showSpeedLimit=no&showCompass=no'
BUILDVER = 'v1.0.4-VB-V43-UPSTREAM'

# --- 0. Protected historical packages + VA packages SHA256 ---
prot = [
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf'), 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf'), 'b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UV_V37修复包\31667039UV.vbf'), 'ee66fc642c9e8fab72f799f49657e7f752a53035765bf91ba6744688ba541cac'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UW_V38修复包\31667039UW.vbf'), '41f7ec65c361a508548567ff4f65066e65b498dc012adf8e18574fec5b990146'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UX_V39修复包\31667039UX.vbf'), 'a5992cf70c57e91049cb913754e90dfef96cf1b7845ea09bdc3525795b35bea5'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包\31667039UY.vbf'), 'e0a5acda10d7202b999146defefad5d4068846526a21ddc695fd666a4d6f99fb'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包\CarPlay_ULTRA_UY_V40.zip'), 'd86cf3654355ac409440f5beb3065abafaef75238e94216d619434c28584a7fc'),
]
va_prev = json.loads((R / 'va_v42_result.json').read_text(encoding='utf-8'))
prot.append((pathlib.Path(va_prev['vbf_path']), va_prev['vbf_sha256']))
prot.append((pathlib.Path(va_prev['zip_path']), va_prev['zip_sha256']))
for p, h in prot:
    assert p.is_file() and sha(p) == h, ('protected historical/VA package changed before pack', p)
print('PROTECTED HISTORICAL & VA PACKAGES INTACT (pre-pack, 9 items)', flush=True)

uz_prev = json.loads((R / 'uz_v41_result.json').read_text(encoding='utf-8'))
assert sha(W / 'out/CarPlayUZ.exe') == uz_prev['exe_sha256']['CarPlayUZ.exe']
assert sha(W / 'out/CarPlayUZRx.exe') == uz_prev['exe_sha256']['CarPlayUZRx.exe']
assert sha(VA / 'out/CarPlayVA.exe') == va_prev['exe_sha256']['CarPlayVA.exe']
assert sha(VA / 'out/CarPlayVARx.exe') == va_prev['exe_sha256']['CarPlayVARx.exe']

# QML matrix test for VB
uy_mat = (R / 'test_uy_qml_matrix.py').read_text(encoding='utf-8')
assert "root.property('version') == 'V40'" in uy_mat and 'UY QML NO-FORENSIC MATRIX PASS' in uy_mat
vb_mat = uy_mat.replace("root.property('version') == 'V40'", "root.property('version') == 'V43'").replace('UY QML NO-FORENSIC MATRIX PASS', 'VB QML NO-FORENSIC MATRIX PASS')
mat_path = R / 'test_vb_qml_matrix.py'
mat_path.write_text(vb_mat, encoding='utf-8')

def files_map(root):
    return {p.relative_to(root).as_posix(): p for p in root.rglob('*')
            if p.is_file() and 'out' not in p.relative_to(root).parts and '__pycache__' not in p.parts and p.suffix != '.pyc'}

fvb, fw, f0 = files_map(VB), files_map(W), files_map(W0)
assert sorted(set(fvb) - set(f0)) == [] and sorted(set(f0) - set(fvb)) == [], 'file set differs from UY/V40!'
assert sorted(set(fvb) - set(fw)) == [] and sorted(set(fw) - set(fvb)) == [], 'file set differs from UZ/V41!'
modified_vs_w = sorted(k for k in set(fvb) & set(fw) if fvb[k].read_bytes() != fw[k].read_bytes())
assert modified_vs_w == sorted(['app.conf', 'preview.py', 'qml/main.qml', 'src/cpflow.h', 'src/finder.h', 'src/main.cpp', 'src/receiver.cpp', 'src/session.h']), modified_vs_w
print('FILE SET PASS: only the 8 expected files differ from UZ', flush=True)

# Manifest pure-replace replay == disk byte-for-byte, and reverse check for audio outside replaced spans
man = json.loads((R / 'vb_edit_manifest.json').read_text(encoding='utf-8'))
assert set(man.keys()) == set(modified_vs_w)
for rel in sorted(man.keys()):
    cur = (VA / rel).read_bytes().decode('utf-8')
    has_g = False
    for ox, nx in man[rel]:
        if ox.startswith('__GLOBAL_REPLACE__'):
            has_g = True
            continue
        assert cur.count(ox) == 1, (rel, 'manifest ox not unique', ox[:60])
        cur = cur.replace(ox, nx, 1)
    if has_g:
        cur = cur.replace('VA/V42', 'VB/V43')
        assert 'VA/V42' not in cur
    assert cur.encode('utf-8') == (VB / rel).read_bytes(), ('manifest replay mismatch', rel)
print('MANIFEST REPLAY == DISK FOR ALL 8 FILES: PASS', flush=True)

expected_audio_sha = {
    'voice.h': '080438fd4fe60dcc74a2acc7a23a4b32ee9d18c711fbcdd748e3543efdad620a',
    'lent.h':  'ee34c1247a4cd00de6b1a4816903dc73f78289e7834a7556160f4519bc42dd0a',
    'route.h': 'b29ba6adcaad7e628c9393dee81641fbe13b33c22f1df15191b1552397080c79',
    'mix.h':   'c92ff00c902900950dbe34c2eac0ca6f95dddbd48ad243aa7ab9ef9ca62c728e',
}
for n, h in expected_audio_sha.items():
    assert sha(VB / 'src' / n) == h and sha(W / 'src' / n) == h

# --- 1. Source logic gates ---
src_session = (VB / 'src/session.h').read_text(encoding='utf-8').replace('\r\n', '\n')
src_main = (VB / 'src/main.cpp').read_text(encoding='utf-8').replace('\r\n', '\n')
src_cpflow = (VB / 'src/cpflow.h').read_text(encoding='utf-8').replace('\r\n', '\n')
src_receiver = (VB / 'src/receiver.cpp').read_text(encoding='utf-8').replace('\r\n', '\n')
src_finder = (VB / 'src/finder.h').read_text(encoding='utf-8').replace('\r\n', '\n')
ns_s = src_session.replace(' ', '')
ns_m = src_main.replace(' ', '')
ns_r = src_receiver.replace(' ', '')
ns_f = src_finder.replace(' ', '')
ns_cflow = src_cpflow.replace(' ', '')
nospace = lambda s: re.sub(r'\s+', '', s)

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

fn_disp = extract_fn(src_session, 'display'); ns_d = nospace(fn_disp)
fn_info = extract_fn(src_session, 'info'); ns_i = nospace(fn_info)
fn_change = extract_fn(src_session, 'change'); ns_c = nospace(fn_change)
fn_sender = extract_fn(src_session, 'sendMapCmd'); ns_snd = nospace(fn_sender)
fn_mstep = extract_fn(src_session, 'mapShowStep'); ns_mstep = nospace(fn_mstep)
fn_oe = extract_fn(src_session, 'onEvents'); ns_oe = nospace(fn_oe)
fn_step = extract_fn(src_session, 'step'); ns_step = nospace(fn_step)

assert 'map?30u:50u' in ns_d and 'map?110u:134u' in ns_d and 'map?83u:153u' in ns_d
assert 'area(168,8,304,414)' in ns_d and 'area(168,34,304,380)' not in ns_d and 'area(238,34,165,380)' not in ns_d
assert 'if(!map){w.set(d,"features",10u);w.set(d,"primaryInputDevice",1u);}' in ns_d
assert 'initialVideoStreams' in ns_d and '"uid",map?MapId:MainId' in ns_d and '"uuid",map?MapId:MainId' in ns_d
assert 'w.set(d,"nightMode",w.truth(true))' in ns_d
assert 'showsInstruments' in fn_disp and '"Instrument Cluster"' in fn_disp
assert 'if(map)w.set(d,"initialURL",MapUrl);' in ns_d
assert 'MapUrlPrime' not in fn_disp and 'maneuverLayout' not in fn_disp
assert 'altScreenSuggestUIURLs' not in fn_disp and 'uiContext' not in fn_disp

assert '"altScreen"' in fn_info and '"viewAreas"' in fn_info and 'extendedFeatures' in fn_info
assert ns_i.index('"displays"') < ns_i.index('"displayPanels"')
for u in ('"maps:/car/instrumentcluster"', '"maps:/car/instrumentcluster/map"', '"maps:/car/instrumentcluster/instructioncard"', '"maps:/"'):
    assert u in fn_info, u
assert 'w.set(r,"nightMode",w.truth(false))' in ns_i

assert 'static const char MapUrl[]="maps:/car/instrumentcluster?showETA=yes&showSpeedLimit=no&showCompass=no";' in src_session
assert 'static const char MapUrlFlip[]="maps:/car/instrumentcluster?showETA=no&showSpeedLimit=no&showCompass=no";' in src_session
assert 'MapUrlPrime' not in src_session
for lit in re.findall(r'"([^"\n]*)"', src_session):
    assert 'maneuverLayout' not in lit and not lit.endswith('Aligned'), ('forbidden URL layout literal', lit)

assert 'command(name,p)' in ns_snd and '"uuid",MapId' in ns_snd and 'flip?MapUrlFlip:MapUrl' in ns_snd and 'events.cseq' in ns_snd
assert '"updateViewArea"' in ns_snd and '"forceKeyFrame"' in ns_snd and '"stopUI"' in ns_snd and '"showUI"' in ns_snd

assert 'mapShowUi.tick(t);' in ns_mstep and 'mapShowUi.next(t,cmd)' in ns_mstep and 'mapShowUi.markSent(cseq)' in ns_mstep and 'mapShowUi.failPending(t)' in ns_mstep
assert 'mapShowStep(t);' in ns_step and 'mapShowUi.tick(' not in ns_step and 'onFirstFrame' not in src_session
assert 'mapShowUi.onResponse(rcseq,code==200u,GetTickCount())==cpflow::MapResNightSync' in ns_oe and 'mapNight(true)' in ns_oe

assert src_session.count('command("changeModes"') == 1 and '"resourceID",2u' in ns_c and 'resourceID",1u' not in ns_c
assert 'letGo=1;' in src_session and 'disableBluetooth' in src_session
for s in (src_session, src_main, src_cpflow, src_finder, src_receiver):
    assert 'uiContext' not in s

assert 'mapShowUi.clear(nextMapGen())' in src_session
assert src_session.count('mapShowUi.endGeneration()') >= 2
cmd_start_abs = src_session.index('if(ends(r.path,r.pathSize,"/command"))')
cmd_end_abs = src_session.index('void Line::read()', cmd_start_abs)
cmd_seg = src_session[cmd_start_abs:cmd_end_abs]
si_rel = cmd_seg.index('if(plist::length(t)==9 && !memcmp(t,"suggestUI",9))')
sug_sub = cmd_seg[si_rel:]
ret_pos = sug_sub.index('return ok200;')
sug_branch = sug_sub[:ret_pos + len('return ok200;')]
ans_pos = sug_branch.index('const bool ok200=answer(line,c,r,200,0,0,0);')
ask_pos = sug_branch.index('mapShowUi.onSuggestUI(GetTickCount());')
assert ans_pos < ask_pos < sug_branch.index('return ok200;')
assert 'mapNight' not in sug_branch and 'showUI' not in sug_branch and 'sendMapCmd' not in sug_branch
assert sug_sub[ret_pos + len('return ok200;'):].lstrip().startswith('}'), 'suggestUI closing brace missing'

assert 'enum LogoRxAction' in src_cpflow and 'struct MapShowUi' in src_cpflow and 'struct FinderGate' in src_cpflow
assert 'FinderActEnterPart3' in src_cpflow and 'LogoKeepHandshaking' in src_cpflow and 'ReshowDelayMs' in src_cpflow

# finder.h VB rules
assert 'Second=8000' in ns_f and 'BoostHoldMs=60000' in ns_f and 'RescanTxtMs=15000' in ns_f
assert 'cpflow::FinderGate gate;' in src_finder
assert '__atomic_exchange_n(&boost,0u,__ATOMIC_ACQ_REL)' in ns_f
assert 'part=2;pause=0;' in ns_f and 'memcpy(pairing::me.mac,factory,6);' in ns_f and 'session::makeMac();' in ns_f and 'announce();' in ns_f
assert 'if(gateAct & cpflow::FinderActResetBackoff) { tries=0; pause=0; }' in src_finder
assert 'if(gateAct & cpflow::FinderActRescanReceivers) { asked_=0; looked=0; }' in src_finder
assert 'static void onRecord(' in src_finder and 'sameText(receivers[i],n)' in src_finder
assert 'part 2: the phone is sent' not in src_finder and re.search(r'\bsince\b', src_finder) is None
assert 'if(stage==0){drop(2);drop(3);tries=0;asked=0;pause=0;' in ns_f  # sticky part not cleared
assert 'part=0' not in ns_f[ns_f.index('if(stage==0){'):ns_f.index('if(stage==0){')+90]
assert 'const bool conn=(joined || status->now)!=0;' in src_finder
assert 'tries<40' in ns_f and 'if(joined) { tries=1; pause=3000; asked=GetTickCount(); }' in src_finder

# main.cpp / receiver.cpp wiring
assert '(unsigned)st.problem' in src_main and 'cpflow::logoRxAction(' in src_main
assert 'now+90000' in ns_m and 'cpflow::sameTapWindow(' in src_main and 'manualStop||homeLeft' in ns_m
assert 'finder::boost' in src_receiver and '__atomic_store_n(&finder::boost,1u' in src_receiver and 'status.exported=0' in ns_r
assert 'VB/V43' in src_main and 'VB/V43' in src_session and 'VB/V43' in src_receiver and 'VA/V42' not in src_main and 'VA/V42' not in src_session and 'UZ/V41' not in src_main

# Audio protected functions equal UZ byte-for-byte
uz_ss = (W / 'src/session.h').read_text(encoding='utf-8').replace('\r\n', '\n')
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

app_conf = (VB / 'app.conf').read_text(encoding='utf-8')
assert re.search(r'^\s*Version\s*=\s*43\s*$', app_conf, re.M) and 'ApplicationName = carplay ultra' in app_conf
assert "expected_ver = 'V43'" in (VB / 'preview.py').read_text(encoding='utf-8')
assert 'property string version: "V43"' in (VB / 'qml/main.qml').read_text(encoding='utf-8')

for name in ('test_vb_cpflow', 'test_vb_info_plist'):
    for tag in ('opt', 'ubsan'):
        exe = pathlib.Path(os.environ['TEMP']) / 'vb_tests' / f'{name}_{tag}.exe'
        assert exe.is_file(), f'missing host test binary {exe}'
        r = subprocess.run([str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, (name, tag, r.stdout, r.stderr)
print('HOST UNIT TESTS RE-RUN PASS (opt + UBSan, 4 executables)', flush=True)
print('ALL VB SOURCE LOGIC GATES PASS', flush=True)

# --- 2. PE checks ---
view_src = VB / 'out/CarPlayVB.exe'
rx_src = VB / 'out/CarPlayVBRx.exe'
assert view_src.is_file() and rx_src.is_file()
ex_mt = min(view_src.stat().st_mtime, rx_src.stat().st_mtime)
newer_src = [str(p) for k, p in fvb.items() if (k.startswith('src/') or k.startswith('qml/')) and p.stat().st_mtime > ex_mt]
assert not newer_src, ('source newer than built EXE', newer_src)

BINS = R / 'vb_v43_bins'
shutil.rmtree(BINS, ignore_errors=True)
BINS.mkdir(exist_ok=True)
for p in (view_src, rx_src):
    d = p.read_bytes()
    assert d[:2] == b'MZ'
    pe_off = struct.unpack_from('<I', d, 0x3c)[0]
    assert struct.unpack_from('<H', d, pe_off + 4)[0] == 0x01c2
    print(p.name, 'size=', len(d), 'machine=0x01c2', 'sha256=', sha(p), flush=True)
    shutil.copy2(p, BINS / p.name)

view = (BINS / 'CarPlayVB.exe').read_bytes()
rx = (BINS / 'CarPlayVBRx.exe').read_bytes()

for needle in (u16('CarPlayVBRx.exe'), u16('carplay ultra'), u16('VB/V43'), u16('VB/V43 userCarPlayRequest')):
    assert needle in view, ('missing View marker', needle[:60])
for bad in (b'CarPlayVBBt', u16('CarPlayVBBt'), b'btapi4.dll', u16('btapi4.dll'), b'CarPlayUZ', u16('CarPlayUZ'),
            u16('CarPlayVA.exe'), u16('CarPlayVARx.exe'), u16('CarPlayUY.exe'), u16('CarPlayUYRx.exe'),
            u16('forensic_state.txt'), u16('全量深度取证'), u16('UZ/V41'), u16('VA/V42')):
    assert bad not in view, ('rejected View string present', bad)

for needle in (MAP_URL, MAP_URL_FLIP, b'altScreenSuggestUIURLs', b'suggestUI', b'setNightMode', b'nightMode',
               b'displayPanels', b'initialVideoStreams', b'showsInstruments'):
    assert needle in rx, ('missing Rx marker', needle)
assert (b'identity.bin' in rx) or (u16('identity.bin') in rx)
for wide_log in (u16('VB/V43 part 3: we take the number'), u16('VB/V43'), u16('reshow in 1s'), u16('suggestUI (urls=')):
    assert wide_log in rx, ('missing Rx wide log string', wide_log)
for bad in (b'maneuverLayout=', b'maneuverLayout', u16('part 2: the phone is sent'),
            b'uiContext', u16('uiContext'), b'deepdump', u16('deepdump'), b'btapi4.dll', u16('btapi4.dll'),
            b'CarPlayUZ', u16('CarPlayUZ'), b'CarPlayVBBt', u16('CarPlayVBBt'), b'forensic_state.txt', u16('forensic_state.txt'),
            u16('UZ/V41'), u16('VA/V42')):
    assert bad not in rx, ('rejected Rx string present', bad)
print('PE STRING RED-LINE CHECKS PASS (View & Rx)', flush=True)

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

# --- 3. Pack VBF from UN baseline ---
spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
bp.VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
VBF_PY = bp.VBF_PY
assert pathlib.Path(VBF_PY).is_file()

B = R / 'vb_v43_pack_build'
shutil.rmtree(B, ignore_errors=True)
B.mkdir()
un = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf')
ref = bp.unpack_vbf(un, B / 'un_ref')
st = B / 'staging'
shutil.copytree(ref, st)
for p in list(st.glob('*.exe')):
    p.unlink()
for n in ('CarPlayVB.exe', 'CarPlayVBRx.exe'):
    shutil.copy2(BINS / n, st / n)
shutil.copyfile(VB / 'qml/main.qml', st / 'qml/main.qml')

manifest = bp.make_manifest('carplay ultra', 43, BUILDVER, 'CarPlayVB.exe')
(st / 'ManifestFile.ini').write_bytes(manifest)

st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayVB.exe', 'CarPlayVBRx.exe']
assert not list(st.rglob('*Bt*')) and not (st / 'btapi4.dll').exists()

v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
noncode = [x for x in st_files if x not in ('CarPlayVB.exe', 'CarPlayVBRx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert len(noncode) == 14
for rel in noncode:
    assert (st / rel).read_bytes() == (v35st / rel).read_bytes(), rel
assert sha(st / 'qml/brand_logo.png').startswith('4f40985233e62b9c')
bfiles = list(st.rglob('brand.ini'))
assert len(bfiles) == 1 and bfiles[0].read_bytes() == b'SL'

rawdir = B / 'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'VB', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw_named = B / '31667039VB.vbf'
shutil.copyfile(raws[0], raw_named)
print('RAW VBF packed:', raw_named.name, raw_named.stat().st_size, flush=True)

readme_b = (R / 'readme_vb_v43.txt').read_text(encoding='utf-8').encode('utf-8-sig')

def qml_tests(app, label):
    out = B / f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (VB / 'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V43'") == 1
    for needle in ('base = Path(__file__).resolve().parent', "(base / 'out').mkdir(exist_ok=True)", "base / f'out/test_{mode}_launch_mid.png'", "str(base / 'out/test_tile.png')"):
        assert src.count(needle) == 1, ('preview.py template anchor missing', needle)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out / 'preview_vb.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    print(label, 'preview.py --test OK ->', [l for l in r.stdout.splitlines() if 'pixel-center' in l][-1], flush=True)
    m = subprocess.run([VPY, '-X', 'utf8', str(mat_path), str(app)], capture_output=True, text=True, env=env, timeout=60)
    assert m.returncode == 0 and 'VB QML NO-FORENSIC MATRIX PASS' in m.stdout, (label, 'matrix', m.stdout, m.stderr)
    print(label, m.stdout.strip(), flush=True)

def verify(vbf, label):
    print('VERIFY', label, str(vbf), flush=True)
    sp = importlib.util.spec_from_file_location('vm_' + label, VBF_PY)
    vm = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(vm)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"VB"\s*;', hdr), hdr[:300]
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
    assert sha(app / 'CarPlayVB.exe') == sha(BINS / 'CarPlayVB.exe')
    assert sha(app / 'CarPlayVBRx.exe') == sha(BINS / 'CarPlayVBRx.exe')
    v_view = (app / 'CarPlayVB.exe').read_bytes()
    v_rx = (app / 'CarPlayVBRx.exe').read_bytes()
    assert u16('CarPlayVBRx.exe') in v_view and b'CarPlayVBBt' not in v_view and b'CarPlayVBBt' not in v_rx and u16('forensic_state.txt') not in v_view
    assert u16('VB/V43') in v_view and u16('VA/V42') not in v_view
    assert MAP_URL in v_rx and MAP_URL_FLIP in v_rx and b'displayPanels' in v_rx and b'showsInstruments' in v_rx
    assert u16('VB/V43 part 3: we take the number') in v_rx and b'maneuverLayout=' not in v_rx and u16('part 2: the phone is sent') not in v_rx

    raw_m = (app / 'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"carplay ultra"') == 38
    assert re.search(r'ApplicationVersion\s*=\s*43\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayVB.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert 'PartNumber              = "49000185AA"' in mt
    assert '0x000000E9' not in mt and 'ServiceProcessName' not in mt

    qt = (app / 'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V43"' in qt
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

desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_VB_V43修复包')
if desk.exists():
    assert all(p.name in ('31667039VB.vbf', 'CarPlay_ULTRA_VB_V43.zip', '安装必看.txt') for p in desk.iterdir()), f'unexpected files in {desk}'
else:
    desk.mkdir()
dst = desk / '31667039VB.vbf'
shutil.copyfile(raw_named, dst)
txt_p = desk / '安装必看.txt'
txt_p.write_bytes(readme_b)

zp = desk / 'CarPlay_ULTRA_VB_V43.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039VB.vbf')
    z.write(txt_p, arcname='安装必看.txt')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039VB.vbf', '安装必看.txt'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039VB.vbf')).hexdigest() == sha(dst)
    z.extract('31667039VB.vbf', B / 'zip_extracted')

desk_app = verify(dst, 'desktop_final')
verify(B / 'zip_extracted/31667039VB.vbf', 'from_desktop_zip')
assert desk_app == B / 'verify_desktop_final/HDD3/Qt/0x000000B9/app'

for p, h in prot:
    assert sha(p) == h, ('protected historical/VA package changed after pack', p)
assert sha(W / 'out/CarPlayUZ.exe') == uz_prev['exe_sha256']['CarPlayUZ.exe']
assert sha(W / 'out/CarPlayUZRx.exe') == uz_prev['exe_sha256']['CarPlayUZRx.exe']
assert sha(VA / 'out/CarPlayVA.exe') == va_prev['exe_sha256']['CarPlayVA.exe']
assert sha(VA / 'out/CarPlayVARx.exe') == va_prev['exe_sha256']['CarPlayVARx.exe']
print('PROTECTED HISTORICAL/VA PACKAGES & UZ/VA/UY BASELINES UNCHANGED after pack', flush=True)

result = {
    'tag': 'VB', 'version': 43, 'sw_version': 'VB', 'part': '31667039',
    'buildver': BUILDVER,
    'modified_vs_uz': modified_vs_w,
    'main_canvas': [748, 856], 'main_physical_mm': [134, 153], 'main_maxFPS': 50,
    'cluster_canvas': [640, 480], 'cluster_physical_mm': [110, 83], 'cluster_maxFPS': 30,
    'cluster_safe_area': [168, 8, 304, 414],
    'cluster_url': MAP_URL.decode(),
    'cluster_flip_url': MAP_URL_FLIP.decode(),
    'finder_timing': {'Second_ms': 8000, 'BoostHoldMs': 60000, 'RescanTxtMs': 15000, 'part3_sticky': True, 'skip_part1': True},
    'upstream_base': 'klusekP 998f5f5e Part 3 verbatim action (direct convergence, sticky across USB replug, boost latch, backoff reset) + kamgurgul alt111_control.c/alt111_profile.c (1.4..1.9, issue #35 suggestUI 1s coalesce + showETA no->yes URL flip + mapNight + forceKeyFrame, issue #20 auto layout no maneuverLayout) + UQ real-car safeArea area(168,8,304,414)',
    'audio_untouched': True,
    'wired_only': True, 'bt_exe_in_package': False, 'forensic_export_removed': True,
    'total_files_in_vbf': 21, 'app_files_in_vbf': 18,
    'exe_sha256': {'CarPlayVB.exe': sha(BINS / 'CarPlayVB.exe'), 'CarPlayVBRx.exe': sha(BINS / 'CarPlayVBRx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'readme_sha256': sha(txt_p),
    'offline_verified': True, 'real_car_verified': False,
}
(R / 'vb_v43_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_VB_V43_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
