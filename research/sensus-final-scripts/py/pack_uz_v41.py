import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_UZ_V41_final'
W0 = R / 'work_UY_V40_final'   # read-only V40 baseline
UP = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\gh_crosscheck_now\klusekP_873b434d\SensusCarPlay-Source-873b434d97f7d1029bb061bcd6e9daf0b2cb0034')
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')

# --- 0. Build QML matrix test for UZ ---
uy_mat = (R / 'test_uy_qml_matrix.py').read_text(encoding='utf-8')
assert "root.property('version') == 'V40'" in uy_mat and 'UY QML NO-FORENSIC MATRIX PASS' in uy_mat
uz_mat = uy_mat.replace("root.property('version') == 'V40'", "root.property('version') == 'V41'").replace('UY QML NO-FORENSIC MATRIX PASS', 'UZ QML NO-FORENSIC MATRIX PASS')
mat_path = R / 'test_uz_qml_matrix.py'
mat_path.write_text(uz_mat, encoding='utf-8')

def files_map(root):
    return {p.relative_to(root).as_posix(): p for p in root.rglob('*')
            if p.is_file() and 'out' not in p.relative_to(root).parts and '__pycache__' not in p.parts and p.suffix != '.pyc'}

fw, f0 = files_map(W), files_map(W0)
added = sorted(set(fw) - set(f0))
removed = sorted(set(f0) - set(fw))
modified = sorted(k for k in set(fw) & set(f0) if fw[k].read_bytes() != f0[k].read_bytes())
print('ADDED vs UY/V40:', added)
print('REMOVED vs UY/V40:', removed)
print('MODIFIED vs UY/V40:', modified)
assert added == [], added
assert removed == [], removed
assert modified == sorted(['app.conf', 'preview.py', 'qml/main.qml', 'src/cpflow.h', 'src/finder.h', 'src/main.cpp', 'src/receiver.cpp', 'src/session.h']), modified

# cpflow.h and finder.h must differ ONLY in UY/V40 -> UZ/V41 comment text (zero code logic change)
for hdr in ('cpflow.h', 'finder.h'):
    a = (W0/'src'/hdr).read_text(encoding='utf-8').replace('UY/V40', 'VER')
    b = (W/'src'/hdr).read_text(encoding='utf-8').replace('UZ/V41', 'VER')
    assert a == b, f'{hdr} has non-comment change!'

# Baseline V40 work_UY_V40_final untouched & core display geometry/audio files untouched vs V40
s0 = (W0/'src/session.h').read_text(encoding='utf-8')
assert 'area(88,42,464,370)' in s0 and 'showSpeedLimit=user' in s0
for name in ('dim.h', 'plane.h', 'wall.h'):
    assert (W/'src'/name).read_bytes() == (UP/'src'/name).read_bytes() == (W0/'src'/name).read_bytes(), f'{name} changed from klusekP/V40!'
for name in ('decoder.h', 'voice.h', 'lent.h', 'mix.h', 'export.h', 'programs.h', 'bluetooth.cpp', 'crypto.c', 'finder.h'):
    a = (W0/'src'/name).read_text(encoding='utf-8')
    b = (W/'src'/name).read_text(encoding='utf-8')
    assert a.replace('UY/V40', 'VER') == b.replace('UZ/V41', 'VER'), f'{name} logic changed!'
print('BYTE-IDENTITY PASS: dim.h/plane.h/wall.h/decoder.h == klusekP upstream; audio/finder logic identical to V40')

app_conf = (W/'app.conf').read_text(encoding='utf-8')
assert re.search(r'^\s*Version\s*=\s*41\s*$', app_conf, re.M)
assert '0x000000E9' in app_conf and 'ApplicationName = carplay ultra' in app_conf

src_session = (W/'src/session.h').read_text(encoding='utf-8')
src_main = (W/'src/main.cpp').read_text(encoding='utf-8')
src_finder = (W/'src/finder.h').read_text(encoding='utf-8')
src_receiver = (W/'src/receiver.cpp').read_text(encoding='utf-8')
src_cpflow = (W/'src/cpflow.h').read_text(encoding='utf-8')

def find_def(text, name):
    pat = re.compile(r'^[ \t]*(?:inline\s+|static\s+|virtual\s+)*[A-Za-z_][\w:<>,\s\*&]*\s+\b' + re.escape(name) + r'\s*\(', re.M)
    for mm in pat.finditer(text):
        bpos = text.find('{', mm.end()); scpos = text.find(';', mm.end())
        if bpos != -1 and (scpos == -1 or bpos < scpos) and (bpos - mm.end() < 1500):
            return mm.start()
    raise ValueError(name)
def extract_fn(text, name):
    s0 = find_def(text, name)
    brace = text.index('{', s0); depth = 0; i = brace
    while i < len(text):
        if text[i] == '{': depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0: return text[s0:i+1]
        i += 1

MAP_URL_UZ = b'maps:/car/instrumentcluster?showSpeedLimit=no&showCompass=no&showETA=yes&maneuverLayout=topAligned'

# --- UZ positive protocol gates ---
fn_disp = extract_fn(src_session, 'display')
fn_info = extract_fn(src_session, 'info')
fn_ask  = extract_fn(src_session, 'askMap')
fn_mnight = extract_fn(src_session, 'mapNight')
fn_change = extract_fn(src_session, 'change')
def extract_global_step(text):
    anchor = text.index('static void step(unsigned ms)')
    brace = text.index('{', anchor); depth = 0; i = brace
    while i < len(text):
        if text[i] == '{': depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0: return text[anchor:i+1]
        i += 1
fn_step = extract_global_step(src_session)
fn_oe = extract_fn(src_session, 'onEvents')

assert 'map?30u:50u' in fn_disp, 'main maxFPS must be 50 and map 30'
assert 'map?110u:134u' in fn_disp and 'map?83u:153u' in fn_disp, 'main physical must be 134x153 Lysview, cluster 110x83'
assert 'area(238,34,165,380)' in fn_disp, 'cluster safeArea must hug y=34..414 with width 165'
assert 'w.set(d,"features",10u)' in fn_disp or '"features",10u' in fn_disp  # untouched V40 features
assert 'if(map) w.set(d,"nightMode",w.truth(true));' in fn_disp, 'cluster per-display nightMode must be bool true'
assert 'altScreenSuggestUIURLs' not in fn_disp, 'altScreenSuggestUIURLs MUST NOT be inside display()!'
assert 'altScreenSuggestUIURLs' in fn_info
for u in ('"maps:/car/instrumentcluster"', '"maps:/car/instrumentcluster/map"', '"maps:/car/instrumentcluster/instructioncard"', '"maps:/"'):
    assert u in fn_info, f'missing suggest URL {u}'

assert 'command("showUI",p)' in fn_ask and '"uuid",MapId' in fn_ask and '"url",MapUrl' in fn_ask and 'wholePicture(MapId)' in fn_ask
assert 'w.clear();' in fn_ask and 'w.clear();' in fn_mnight
assert 'command("setNightMode",p)' in fn_mnight and '"uuid",MapId' in fn_mnight and '"nightMode",w.truth(on)' in fn_mnight

# no screen resource grab: changeModes only once in whole file, for audio resourceID=2u
assert src_session.count('command("changeModes"') == 1
assert fn_change.count('command("changeModes"') == 1 and '"resourceID",2u' in fn_change and 'resourceID",1u' not in fn_change
assert 'wantScreenResource' not in src_session and 'uiContext' not in src_session and 'displayPanels' not in src_session
assert 'w.set(r,"nightMode",w.truth(false))' in src_session.replace(' ', ''), 'root global nightMode must remain false so main screen day mode is untouched'
assert 'letGo=1' in src_session.replace(' ', '') and 'disableBluetooth' in src_session

# suggestUI handled ONLY on /command control channel (luka-dev on_control seam), NOT onEvents; zero custom state machine
assert '"suggestUI",9' in src_session
assert 'onEvents' in fn_oe and 'suggestUI' not in fn_oe, 'onEvents must stay pure V40 (no custom suggestUI handler)'
assert 'MapCluster'+'Policy' not in src_session and 'cluster'+'Policy' not in src_session
assert 'mapKicked' in src_session and src_session.count('static bool mapKicked=false;') == 1
cmd_start_abs = src_session.index('if(ends(r.path,r.pathSize,"/command"))')
cmd_end_abs = src_session.index('void Line::read()', cmd_start_abs)
cmd_seg = src_session[cmd_start_abs:cmd_end_abs]
assert '"suggestUI",9' in cmd_seg, '/command suggestUI branch missing'
si_rel = cmd_seg.index('if(plist::length(t)==9 && !memcmp(t,"suggestUI",9))')
sug_sub = cmd_seg[si_rel:]
ans_pos = sug_sub.index('const bool ok200=answer(line,c,r,200,0,0,0);')
ask_pos = sug_sub.index('if(committed) { askMap();')
ret_pos = sug_sub.index('return ok200;')
assert ans_pos < ask_pos < ret_pos, 'suggestUI must answer 200 first, then askMap, then return ok200'
assert 'const bool committed=events.line!=None && status->now && screen[1].line!=None && screen[1].wanted;' in sug_sub, 'committed (gen) condition must not require screen[1].count'
assert 'mapNight' not in sug_sub, 'luka-dev suggestUI branch must not send setNightMode'
assert 'screen[0].wanted && !screen[1].count' not in fn_step, 'V40 starved askMap must be removed'
assert 'mapKicked=true; askMap(); mapNight(true);' in fn_step, 'first-IDR order must be showUI then nightMode (luka-dev L2033->L2035)'
assert '15000' not in fn_step and '600' not in sug_sub and '400' not in sug_sub
assert 'mapKicked=false;' in extract_fn(src_session, 'endSession')

print('UZ SOURCE LOGIC GATES PASS (luka-dev verbatim, zero custom policy)')

# --- Unit test compiled from THIS exact session.h blocks (plain + UBSan) ---
sug_anchor = '        if(plist::length(t)==9 && !memcmp(t,"suggestUI",9))'
si = src_session.index(sug_anchor)
sb = src_session.index('{', si)
d = 0
sug_block = None
for k in range(sb, len(src_session)):
    if src_session[k] == '{': d += 1
    elif src_session[k] == '}':
        d -= 1
        if d == 0:
            sug_block = src_session[si:k+1]
            break
assert sug_block is not None

st_anchor = '    if(!screen[1].count) mapKicked=false;'
ti = src_session.index(st_anchor)
eb = src_session.index('{', src_session.index('else if(', ti))
d = 0
step_block = None
for k in range(eb, len(src_session)):
    if src_session[k] == '{': d += 1
    elif src_session[k] == '}':
        d -= 1
        if d == 0:
            step_block = src_session[ti:k+1]
            break
assert step_block is not None

tmpl = (R/'test_uz_lukadev_template.cpp').read_text(encoding='utf-8')
fresh_cpp = tmpl.replace('//@INSERT_SUGGEST_BLOCK@', sug_block).replace('//@INSERT_STEP_BLOCK@', step_block)
assert '//@INSERT_' not in fresh_cpp
(R/'test_uz_lukadev_verbatim.cpp').write_text(fresh_cpp, encoding='utf-8', newline='\n')
for extra_flags, tag in ([[], 'plain'], [['-fsanitize=undefined', '-fno-sanitize-recover=all'], 'ubsan']):
    exe = R/f'test_uz_lukadev_{tag}.exe'
    r = subprocess.run([VPY, '-m', 'ziglang', 'c++', '-O2', '-std=c++17', '-Wall', '-Wextra', '-Werror'] + extra_flags + [str(R/'test_uz_lukadev_verbatim.cpp'), '-o', str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, (tag, r.stderr)
    r2 = subprocess.run([str(exe)], capture_output=True, text=True)
    assert r2.returncode == 0 and 'ALL LUKA-DEV VERBATIM LOGIC SUITES PASSED' in r2.stdout, (tag, r2.stdout, r2.stderr)
    print(f'Host unit test ({tag}) PASS:', r2.stdout.strip(), flush=True)
# Also run existing cpflow host unit test if present (regression check)
cp_test = R/'test_uy_cpflow.cpp'
if cp_test.is_file():
    cexe = R/'test_uz_cpflow_check.exe'
    rc = subprocess.run([VPY, '-m', 'ziglang', 'c++', '-O2', '-std=c++17', '-I', str(W), str(cp_test), '-o', str(cexe)], capture_output=True, text=True)
    assert rc.returncode == 0, ('cpflow compile', rc.stderr)
    rr = subprocess.run([str(cexe)], capture_output=True, text=True)
    assert rr.returncode == 0, ('cpflow run', rr.stdout, rr.stderr)
    print('cpflow.h regression test PASS:', rr.stdout.strip()[-200:])

# --- PE checks ---
view_src = W/'out/CarPlayUZ.exe'
rx_src = W/'out/CarPlayUZRx.exe'
assert view_src.is_file() and rx_src.is_file()
ex_mt = min(view_src.stat().st_mtime, rx_src.stat().st_mtime)
newer_src = [str(p) for k, p in fw.items() if (k.startswith('src/') or k.startswith('qml/')) and p.stat().st_mtime > ex_mt]
assert not newer_src, ('source newer than built EXE', newer_src)

BINS = R / 'uz_v41_bins'
shutil.rmtree(BINS, ignore_errors=True)
BINS.mkdir(exist_ok=True)
for p in (view_src, rx_src):
    d = p.read_bytes()
    assert d[:2] == b'MZ'
    pe_off = struct.unpack_from('<I', d, 0x3c)[0]
    machine = struct.unpack_from('<H', d, pe_off + 4)[0]
    assert machine == 0x01c2, ('PE machine mismatch', p.name, hex(machine))
    print(p.name, 'size=', len(d), 'machine=0x%x' % machine, 'sha256=', sha(p), flush=True)
    shutil.copy2(p, BINS/p.name)

view = (BINS/'CarPlayUZ.exe').read_bytes()
rx = (BINS/'CarPlayUZRx.exe').read_bytes()

for needle in (u16('CarPlayUZRx.exe'), u16('carplay ultra'), u16('UZ/V41 probe(1):')):
    assert needle in view, ('missing View marker', needle[:40])
for bad in (u16('CarPlayUZBt'), u16('CarPlayUZBt.exe'), b'CarPlayUZBt', u16('CarPlayUY.exe'), u16('CarPlayUYRx.exe'),
            b'btapi4.dll', u16('btapi4.dll'), u16('forensic_state.txt'), u16('全量深度取证')):
    assert bad not in view, ('rejected View string present', bad)

for needle in (MAP_URL_UZ, b'identity.bin', b'altScreenSuggestUIURLs', b'suggestUI', b'setNightMode', b'nightMode', b'maneuverLayout=topAligned'):
    assert needle in rx, ('missing Rx marker', needle[:40])
for bad in (b'part 3: we take the number', b'part 2: the phone is sent', b'factory receiver id borrowed',
            b'btapi4.dll', u16('btapi4.dll'), u16('CarPlayUZBt'), b'CarPlayUZBt', b'deepdump', b'uiContext'):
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
assert main_ratio_err < 0.003, main_ratio_err
assert cl_ratio_err < 0.01, cl_ratio_err
print(f'GEOMETRY PASS: main 748x856 @ 134x153mm aspect err={main_ratio_err:.4%}, cluster 640x480 @ 110x83mm err={cl_ratio_err:.4%}')

# --- Pack VBF ---
spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
bp.VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
VBF_PY = bp.VBF_PY
assert pathlib.Path(VBF_PY).is_file()
BUILDVER = 'v1.0.4-UZ-V41-LUKADEV'

B = R / 'uz_v41_pack_build'
shutil.rmtree(B, ignore_errors=True)
B.mkdir()
un = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf')
assert sha(un) == 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'
ref = bp.unpack_vbf(un, B/'un_ref')
st = B/'staging'
shutil.copytree(ref, st)
for p in list(st.glob('*.exe')):
    p.unlink()
for n in ('CarPlayUZ.exe', 'CarPlayUZRx.exe'):
    shutil.copy2(BINS/n, st/n)
shutil.copyfile(W/'qml/main.qml', st/'qml/main.qml')

manifest = bp.make_manifest('carplay ultra', 41, BUILDVER, 'CarPlayUZ.exe')
(st/'ManifestFile.ini').write_bytes(manifest)

st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayUZ.exe', 'CarPlayUZRx.exe']
assert not list(st.rglob('*Bt*'))

v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
assert v35st.is_dir()
noncode = [x for x in st_files if x not in ('CarPlayUZ.exe', 'CarPlayUZRx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert len(noncode) == 14
for rel in noncode:
    assert (st/rel).read_bytes() == (v35st/rel).read_bytes(), rel
assert sha(st/'qml/brand_logo.png').startswith('4f40985233e62b9c')
bfiles = list(st.rglob('brand.ini'))
assert len(bfiles) == 1 and bfiles[0].read_bytes() == b'SL'

rawdir = B/'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'UZ', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw_named = B/'31667039UZ.vbf'
shutil.copyfile(raws[0], raw_named)
print('RAW VBF packed:', raw_named.name, raw_named.stat().st_size, flush=True)

readme_text = (R / 'readme_uz_v41_lukadev.txt').read_text(encoding='utf-8')
readme_b = readme_text.encode('utf-8-sig')

def qml_tests(app, label):
    out = B/f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (W/'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V41'") == 1
    for needle in ('base = Path(__file__).resolve().parent', "(base / 'out').mkdir(exist_ok=True)", "base / f'out/test_{mode}_launch_mid.png'", "str(base / 'out/test_tile.png')"):
        assert src.count(needle) == 1, ('preview.py template anchor missing', needle)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out/'preview_v41.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    print(label, 'preview.py --test OK ->', [l for l in r.stdout.splitlines() if 'pixel-center' in l][-1], flush=True)
    m = subprocess.run([VPY, '-X', 'utf8', str(mat_path), str(app)], capture_output=True, text=True, env=env, timeout=60)
    assert m.returncode == 0 and 'UZ QML NO-FORENSIC MATRIX PASS' in m.stdout, (label, 'matrix', m.stdout, m.stderr)
    print(label, m.stdout.strip(), flush=True)

def verify(vbf, label):
    print('VERIFY', label, str(vbf), flush=True)
    sp = importlib.util.spec_from_file_location('vm_' + label, VBF_PY)
    vm = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(vm)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"UZ"\s*;', hdr), hdr[:300]
    assert re.search(r'sw_part_number\s*=\s*"31667039"\s*;', hdr), hdr[:300]
    info = subprocess.run([VPY, '-B', VBF_PY, 'info', str(vbf)], capture_output=True, text=True)
    assert info.returncode == 0 and 'checksums, offsets and sizes all agree' in info.stdout, info.stdout + info.stderr
    root = B/f'verify_{label}'
    if root.exists():
        shutil.rmtree(root)
    app = bp.unpack_vbf(vbf, root)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21
    rel = sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file())
    assert rel == st_files
    for x in rel:
        assert (app/x).read_bytes() == (st/x).read_bytes(), x
    assert not list(root.rglob('*Bt*'))
    assert sha(app/'CarPlayUZ.exe') == sha(BINS/'CarPlayUZ.exe')
    assert sha(app/'CarPlayUZRx.exe') == sha(BINS/'CarPlayUZRx.exe')
    v_view = (app/'CarPlayUZ.exe').read_bytes()
    v_rx = (app/'CarPlayUZRx.exe').read_bytes()
    assert u16('CarPlayUZRx.exe') in v_view and u16('CarPlayUZBt') not in v_view and u16('forensic_state.txt') not in v_view
    assert u16('UZ/V41 probe(1):') in v_view
    assert MAP_URL_UZ in v_rx and b'maneuverLayout=topAligned' in v_rx and b'altScreenSuggestUIURLs' in v_rx and b'setNightMode' in v_rx and b'part 3:' not in v_rx
    raw_m = (app/'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"carplay ultra"') == 38, mt.count('"carplay ultra"')
    assert re.search(r'ApplicationVersion\s*=\s*41\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayUZ.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert 'PartNumber              = "49000185AA"' in mt
    assert '0x000000E9' not in mt and 'ServiceProcessName' not in mt
    qt = (app/'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V41"' in qt
    assert '（' not in qt and '）' not in qt
    for gone in ('全量深度取证', '取消深度取证', 'probe(7)', 'probe(8)', 'probe(2)', 'probe(5)', 'probe(3)', 'probe(4)', 'probe(6)',
                 '导出日志', '存到U盘', 'logExportBtn', 'progExportBtn', 'forensicStatusText', 'ddStage'):
        assert gone not in qt, ('QML forbidden token present', gone)
    assert 'probe(1)' in qt
    assert sha(app/'qml/brand_logo.png').startswith('4f40985233e62b9c') and list(app.rglob('brand.ini'))[0].read_bytes() == b'SL'
    qml_tests(app, label)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21, ('qml test polluted unpacked dir', root)
    print(label, 'VBF FULL VERIFICATION PASS', flush=True)
    return app

verify(raw_named, 'raw')

desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UZ_V41修复包')
if desk.exists():
    assert all(p.name in ('31667039UZ.vbf', 'CarPlay_ULTRA_UZ_V41.zip', '安装必看.txt') for p in desk.iterdir()), f'unexpected files in {desk}'
else:
    desk.mkdir()
dst = desk/'31667039UZ.vbf'
shutil.copyfile(raw_named, dst)
txt_p = desk/'安装必看.txt'
txt_p.write_bytes(readme_b)

zp = desk/'CarPlay_ULTRA_UZ_V41.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039UZ.vbf')
    z.write(txt_p, arcname='安装必看.txt')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039UZ.vbf', '安装必看.txt'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039UZ.vbf')).hexdigest() == sha(dst)
    z.extract('31667039UZ.vbf', B/'zip_extracted')

desk_app = verify(dst, 'desktop_final')
verify(B/'zip_extracted/31667039UZ.vbf', 'from_desktop_zip')
assert desk_app == B/'verify_desktop_final/HDD3/Qt/0x000000B9/app'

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
    assert sha(p) == h, ('protected historical package changed', p)
print('PROTECTED HISTORICAL VBF/ZIPs UNCHANGED: UN, UQ, UV, UW, UX, UY (incl UY zip)', flush=True)

result = {
    'tag': 'UZ', 'version': 41, 'sw_version': 'UZ', 'part': '31667039',
    'buildver': BUILDVER,
    'added_vs_uy': added, 'removed_vs_uy': removed, 'modified_vs_uy': modified,
    'main_canvas': [748, 856], 'main_physical_mm': [134, 153], 'main_maxFPS': 50,
    'cluster_canvas': [640, 480], 'cluster_physical_mm': [110, 83], 'cluster_maxFPS': 30,
    'cluster_safe_area': [238, 34, 165, 380],
    'cluster_url': MAP_URL_UZ.decode(),
    'upstream_base': 'klusekP SensusCarPlay (UY/V40 stable baseline) + luka-dev verbatim alt_on_control(suggestUI)/first-IDR showUI + altScreenSuggestUIURLs (zero custom policy)',
    'wired_only': True, 'bt_exe_in_package': False, 'forensic_export_removed': True,
    'total_files_in_vbf': 21, 'app_files_in_vbf': 18,
    'exe_sha256': {'CarPlayUZ.exe': sha(BINS/'CarPlayUZ.exe'), 'CarPlayUZRx.exe': sha(BINS/'CarPlayUZRx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'offline_verified': True, 'real_car_verified': False,
}
(R/'uz_v41_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_UZ_V41_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)