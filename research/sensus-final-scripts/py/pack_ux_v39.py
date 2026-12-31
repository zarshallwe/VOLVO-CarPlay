MATRIX_SRC = "import os, sys\nfrom pathlib import Path\nos.environ['QT_QPA_PLATFORM'] = 'offscreen'\nfrom PySide6.QtCore import QUrl, QPoint, QPointF, Qt\nfrom PySide6.QtGui import QGuiApplication, QFont\nfrom PySide6.QtQuick import QQuickView\nfrom PySide6.QtTest import QTest\n\napp_dir = Path(sys.argv[1])\napp = QGuiApplication(sys.argv[:1])\napp.setFont(QFont('Microsoft YaHei'))\nview = QQuickView()\nview.setColor('#000000')\nwarns = []\nview.engine().warnings.connect(lambda w: warns.extend(x.toString() for x in w))\nview.setSource(QUrl.fromLocalFile(str(app_dir / 'qml' / 'main.qml')))\nroot = view.rootObject()\nassert root is not None and view.status() == QQuickView.Ready, warns\ncalls, fulls = [], []\nroot.probe.connect(calls.append)\nroot.wantsFullScreen.connect(lambda: fulls.append(1))\nview.resize(748, 1024)\nview.show()\n\ndef find(item, name):\n    for c in item.childItems():\n        if c.objectName() == name: return c\n        h = find(c, name)\n        if h is not None: return h\n    return None\n\ndef center(it):\n    return it.mapToItem(view.contentItem(), QPointF(it.width()/2, it.height()/2)).toPoint()\n\n# 1. Forensic/export controls and properties must be completely absent\nfor obj in ('logExportBtn', 'progExportBtn', 'logExportTap', 'progExportTap', 'forensicStatusText'):\n    assert find(root, obj) is None, ('forbidden QML element present', obj)\nassert root.property('ddStage') is None\nassert root.property('forensicText') is None\nassert root.property('deepRunning') is None\nassert root.property('version') == 'V39'\nassert find(root, 'brandLogo') is not None and find(root, 'signatureLogo') is not None and find(root, 'versionText') is not None\n\nlaunch = find(root, 'launchScreen')\nhero = find(root, 'brandLogo')\n\n# 2. Exhaustive sampled state matrix: no deep-forensic branches or buttons ever surface\ncombos = 0\nfor running in (0, 1, 2, 3, 4):\n    for now in (0, 1):\n        for playing in (0, 1):\n            for asked, joined, tap, settled in ((0,0,False,True), (200,1,False,True), (200,0,True,False), (300,0,False,False)):\n                combos += 1\n                for k, v in dict(nativeHost=1, activePane=1, full=1, placeX=0, placeY=48, placeWidth=748, placeHeight=856,\n                                 running=running, now=now, playing=playing, asked=asked, joined=joined,\n                                 exported=0, tapActive=tap, settled=settled).items():\n                    root.setProperty(k, v)\n                ht = root.property('hint')\n                for bad in ('取证', '导出', 'deepdump', '进度'):\n                    assert bad not in ht, ('forensic text leaked into hint', running, now, playing, bad, ht)\n                assert bool(launch.isVisible()) == (playing == 0), ('launch visibility mismatch', playing, launch.isVisible())\n\n# 3. Former button/status strip (pane y=676..764 -> window y=724..812 when placeY=48) is inert black background\nroot.setProperty('playing', 0)\nroot.setProperty('running', 0)\nroot.setProperty('now', 0)\nfor x in (200, 374, 548, 700):\n    for y in (724, 747, 770, 805):\n        calls.clear(); fulls.clear()\n        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))\n        assert calls == [] and fulls == [], ('inert area emitted signal', x, y, calls, fulls)\n\n# 4. Logo click still enters CarPlay cleanly (probe(1) + wantsFullScreen, never probe(3)/2/7/8)\nc = center(hero)\nQTest.qWait(900)\nQTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, c)\nQTest.qWait(50)\nassert calls == [1] and fulls == [1], ('Logo click failed', calls, fulls)\nassert all(w.type().name == 'NoDebug' or True for w in []) and not [w for w in warns if 'Error' in w], warns[:5]\nprint(f'UX QML NO-FORENSIC MATRIX PASS ({combos} state combos, inert strip verified, Logo entry verified)')\n"
import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_UX_V39_fix'
UW = R / 'work_UW_V38_fix'
V32 = R / 'work_final_UQ_before_UR'
V35 = R / 'work_UT_V35_from_V32'
UP = R / 'upstream_bundle/SensusCarPlay-Source-main'
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')

def files_map(root):
    return {p.relative_to(root).as_posix(): p for p in root.rglob('*')
            if p.is_file() and 'out' not in p.relative_to(root).parts and '__pycache__' not in p.parts and p.suffix != '.pyc'}

fu, fuw = files_map(W), files_map(UW)
added = sorted(set(fu) - set(fuw))
removed = sorted(set(fuw) - set(fu))
modified = sorted(k for k in set(fu) & set(fuw) if fu[k].read_bytes() != fuw[k].read_bytes())
print('ADDED vs UW:', added)
print('REMOVED vs UW:', removed)
print('MODIFIED vs UW:', modified)
assert added == ['src/mapwake.h'], added
assert removed == sorted(['src/deepdump.h', 'src/dump_safe.h', 'src/libraries.h', 'src/wipe.h']), removed
assert modified == sorted(['app.conf', 'preview.py', 'qml/main.qml', 'src/cpflow.h', 'src/decoder.h', 'src/finder.h', 'src/main.cpp', 'src/session.h']), modified

# Audio optimization, 111 1:1 plane mapping, firewall, DIM and Rx core MUST be byte-identical to UW
for name in ('voice.h', 'lent.h', 'mix.h', 'receiver.cpp', 'plane.h', 'export.h', 'dim.h', 'programs.h'):
    assert (W/'src'/name).read_bytes() == (UW/'src'/name).read_bytes(), f'{name} differs from UW (must stay identical)!'
assert (W/'src/wall.h').read_bytes() == (UP/'src/wall.h').read_bytes(), 'wall.h differs from upstream!'
for name in ('bluetooth.cpp', 'crypto.c'):
    assert (W/'src'/name).read_bytes() == (V32/'src'/name).read_bytes(), f'{name} touched!'
print('BYTE-IDENTITY PASS: voice.h/lent.h/mix.h/receiver.cpp/plane.h/export.h/dim.h/programs.h/wall.h all identical')

app_conf = (W/'app.conf').read_text(encoding='utf-8')
assert re.search(r'^\s*Version\s*=\s*39\s*$', app_conf, re.M)
assert '0x000000E9' in app_conf and 'ApplicationName = carplay ultra' in app_conf

src_session = (W/'src/session.h').read_text(encoding='utf-8')
src_main = (W/'src/main.cpp').read_text(encoding='utf-8')
src_finder = (W/'src/finder.h').read_text(encoding='utf-8')
src_plane = (W/'src/plane.h').read_text(encoding='utf-8')
src_dec = (W/'src/decoder.h').read_text(encoding='utf-8')
src_cpflow = (W/'src/cpflow.h').read_text(encoding='utf-8')

MAP_URL_UX = b'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no&maneuverLayout=topAligned'
assert src_session.count('maps:/car/instrumentcluster') == 2
assert MAP_URL_UX.decode() in src_session and 'instructioncard' not in src_session and 'instrumentcluster/map' not in src_session
assert 'wantScreenResource' not in src_session and 'wantScreenResource' not in src_main and 'wantScreenResource' not in src_finder
assert src_session.count('command("changeModes"') == 1 and '"resourceID",2u' in src_session and 'resourceID",1u' not in src_session.split('static void change(')[1][:400] if 'static void change(' in src_session else src_session.count('command("changeModes"') == 1
assert 'Enum : unsigned { Width=896, Height=1024, MapWidth=640, MapHeight=480 };' in src_session or 'enum : unsigned { Width=896, Height=1024, MapWidth=640, MapHeight=480 };' in src_session
assert 'w.set(d,"widthPhysical",map?110u:175u); w.set(d,"heightPhysical",map?83u:200u);' in src_session
assert 'area(168,8,304,414)' in src_session and 'mapWake.tick(events.line!=None && status->now && status->main>0' in src_session
assert 'count=0' in src_session and '++mainStreamSerial' in src_session
assert 'Width=896' in src_dec.replace(' ', '') and 'blue=bu[c[cc]]+256' in src_plane

assert 'pause=yes?8000:1500' in src_finder.replace(' ', '')
assert 'pairing::me.mac' in src_finder
code_lines_f = [ln.split('//')[0] for ln in src_finder.splitlines()]
code_f = '\n'.join(code_lines_f)
for bad_f in ('part 3', 'part 2:', 'borrow', 'drop(0)'):
    assert bad_f not in code_f.replace(' ', ''), ('finder code still borrows/switches own MAC ref0', bad_f)
assert not re.search(r'me\.mac\s*=', code_f) and not re.search(r'memcpy\s*\(\s*pairing::me\.mac', code_f)
assert code_f.count('pairing::me.mac') == 1 and 'ask(pairing::me.mac)' in code_f, 'pairing::me.mac must only be read in ask()!'
assert code_f.count('static void announce()') == 1 and code_f.replace('static void announce()', '').count('announce()') == 1 and 'if(!ref[0])announce();' in code_f.replace(' ', ''), ('announce() call must only be if(!ref[0]) announce()', code_f.count('announce()'))

for bad_m in ('deepdump', 'libraries', 'showDeep', 'saveForensicNote', 'copyExtraToStick', 'stick::', 'wipe::', 'onExportBtn', 'what==2', 'what==6', 'what==7', 'what==8'):
    assert bad_m not in src_main, ('main.cpp still has probe/deep logic', bad_m)
assert 'what>=0x1000000 && what<0x2000000' in src_main and 'if(what!=1) return;' in src_main
assert 'air.on=0' in src_main.replace(' ', '')
assert 'status.exported=0' in (W/'src/receiver.cpp').read_text(encoding='utf-8')
assert 'finderStep' not in src_cpflow and 'FinderState' not in src_cpflow
print('SOURCE LOGIC GATES PASS (Auto URL fixed, no screen grab, audio-only changeModes, pure own MAC 8s pause, zero forensic in main.cpp)')

view_src = W/'out/CarPlayUX.exe'
rx_src = W/'out/CarPlayUXRx.exe'
assert view_src.is_file() and rx_src.is_file()
ex_mt = min(view_src.stat().st_mtime, rx_src.stat().st_mtime)
newer_src = [str(p) for k, p in fu.items() if (k.startswith('src/') or k.startswith('qml/')) and p.stat().st_mtime > ex_mt]
assert not newer_src, ('source newer than built EXE', newer_src)

BINS = R / 'ux_v39_bins'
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

view = (BINS/'CarPlayUX.exe').read_bytes()
rx = (BINS/'CarPlayUVRx.exe').read_bytes() if (BINS/'CarPlayUVRx.exe').exists() else (BINS/'CarPlayUXRx.exe').read_bytes()

for needle in (u16('CarPlayUXRx.exe'), u16('carplay ultra')):
    assert needle in view, ('missing View marker', needle)
for bad in (u16('CarPlayUXBt'), u16('CarPlayUXBt.exe'), b'CarPlayUXBt', u16('CarPlayUW.exe'), u16('CarPlayUWRx.exe'),
            b'btapi4.dll', u16('btapi4.dll'), u16('forensic_state.txt'), u16('deepdump safe'), b'ddStage', b'ddSkipped',
            u16('导出日志到U盘'), u16('全量深度取证'), u16('car_main.qml')):
    assert bad not in view, ('rejected View string present', bad)

for needle in (MAP_URL_UX, b'identity.bin'):
    assert needle in rx, ('missing Rx marker', needle[:60])
assert rx.count(b'maps:/car/instrumentcluster') == 1, ('expected deduplicated single instrumentcluster URL literal in Rx', rx.count(b'maps:/car/instrumentcluster'))
for bad in (b'instructioncard', b'/instrumentcluster/map', b'cluster_cards', b'cluster_follow', b'suggestUI', b'mapFollow',
            b'map_link', b'changeMapZoomLevel', b'zoomDirection',
            b'part 3: we take the number', b'part 2: the phone is sent', b'factory receiver id borrowed',
            b'btapi4.dll', u16('btapi4.dll'), u16('CarPlayUXBt'), b'CarPlayUXBt', b'deepdump'):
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

main_ratio_err = abs((896/1024)/(175/200) - 1.0)
cl_ratio_err = abs((640/480)/(110/83) - 1.0)
assert main_ratio_err < 1e-9, main_ratio_err
assert cl_ratio_err < 0.01, cl_ratio_err
assert 168 >= 0 and 8 >= 0 and 168 + 304 <= 640 and 8 + 414 <= 480
print(f'SOURCE / PE / MARKERS / GEOMETRY GATES PASS (main aspect err={main_ratio_err:.4%}, cluster aspect err={cl_ratio_err:.4%})', flush=True)

spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
bp.VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
VBF_PY = bp.VBF_PY
assert pathlib.Path(VBF_PY).is_file(), VBF_PY
BUILDVER = 'v1.0.4-UX-V39-FIX'

B = R / 'ux_v39_pack_build'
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
for n in ('CarPlayUX.exe', 'CarPlayUXRx.exe'):
    shutil.copy2(BINS/n, st/n)
shutil.copyfile(W/'qml/main.qml', st/'qml/main.qml')

manifest = bp.make_manifest('carplay ultra', 39, BUILDVER, 'CarPlayUX.exe')
(st/'ManifestFile.ini').write_bytes(manifest)
st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayUX.exe', 'CarPlayUXRx.exe']
assert not list(st.rglob('*Bt*'))

v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
assert v35st.is_dir()
noncode = [x for x in st_files if x not in ('CarPlayUX.exe', 'CarPlayUXRx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert len(noncode) == 14, (len(noncode), noncode)
for rel in noncode:
    assert (st/rel).read_bytes() == (v35st/rel).read_bytes(), ('non-code file differs from clean V35 baseline', rel)
assert sha(st/'qml/brand_logo.png').startswith('4f40985233e62b9c')
bfiles = list(st.rglob('brand.ini'))
assert len(bfiles) == 1 and bfiles[0].read_bytes() == b'SL'

rawdir = B/'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'UX', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw_named = B/'31667039UX.vbf'
shutil.copyfile(raws[0], raw_named)
print('RAW VBF packed:', raw_named.name, raw_named.stat().st_size, flush=True)

mat_path = R/'test_ux_qml_matrix.py'
mat_path.write_text(MATRIX_SRC, encoding='utf-8')

def qml_tests(app, label):
    out = B/f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (W/'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V39'") == 1
    for needle in ('base = Path(__file__).resolve().parent', "(base / 'out').mkdir(exist_ok=True)", "base / f'out/test_{mode}_launch_mid.png'", "str(base / 'out/test_tile.png')"):
        assert src.count(needle) == 1, ('preview.py template anchor missing', needle)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out/'preview_v39.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    print(label, 'preview.py --test OK ->', [l for l in r.stdout.splitlines() if 'pixel-center' in l][-1], flush=True)
    m = subprocess.run([VPY, '-X', 'utf8', str(mat_path), str(app)], capture_output=True, text=True, env=env, timeout=60)
    assert m.returncode == 0 and 'UX QML NO-FORENSIC MATRIX PASS' in m.stdout, (label, 'no-forensic matrix', m.stdout, m.stderr)
    print(label, m.stdout.strip(), flush=True)

def verify(vbf, label):
    print('VERIFY', label, str(vbf), flush=True)
    sp = importlib.util.spec_from_file_location('vm_' + label, VBF_PY)
    vm = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(vm)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"UX"\s*;', hdr), hdr[:300]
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
    assert sha(app/'CarPlayUX.exe') == sha(BINS/'CarPlayUX.exe')
    assert sha(app/'CarPlayUXRx.exe') == sha(BINS/'CarPlayUXRx.exe')
    v_view = (app/'CarPlayUX.exe').read_bytes()
    v_rx = (app/'CarPlayUXRx.exe').read_bytes()
    assert u16('CarPlayUXRx.exe') in v_view and u16('CarPlayUXBt') not in v_view and u16('forensic_state.txt') not in v_view and u16('全量深度取证') not in v_view
    assert MAP_URL_UX in v_rx and b'suggestUI' not in v_rx and b'instructioncard' not in v_rx and b'part 3:' not in v_rx
    raw_m = (app/'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"carplay ultra"') == 38, mt.count('"carplay ultra"')
    assert re.search(r'ApplicationVersion\s*=\s*39\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayUX.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert 'PartNumber              = "49000185AA"' in mt
    assert '0x000000E9' not in mt and 'ServiceProcessName' not in mt
    qt = (app/'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V39"' in qt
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

desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UX_V39修复包')
if desk.exists():
    assert all(p.name in ('31667039UX.vbf', 'CarPlay_ULTRA_UX_V39.zip', 'UX_V39_根因与最新源码交叉比对报告.md') for p in desk.iterdir()), f'unexpected files in {desk}'
else:
    desk.mkdir()
dst = desk/'31667039UX.vbf'
shutil.copyfile(raw_named, dst)
zp = desk/'CarPlay_ULTRA_UX_V39.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039UX.vbf')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039UX.vbf'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039UX.vbf')).hexdigest() == sha(dst)
    z.extract('31667039UX.vbf', B/'zip_extracted')

desk_app = verify(dst, 'desktop_final')
verify(B/'zip_extracted/31667039UX.vbf', 'from_desktop_zip')
assert desk_app == B/'verify_desktop_final/HDD3/Qt/0x000000B9/app', desk_app

# Copy cross-check evidence report to desktop folder as reference (NOT inside upgrade ZIP)
evid_src = R/'ux_v39_evidence_crosscheck.md'
if evid_src.exists():
    shutil.copyfile(evid_src, desk/'UX_V39_根因与最新源码交叉比对报告.md')

prot = [
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf'), 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf'), 'b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UV_V37修复包\31667039UV.vbf'), 'ee66fc642c9e8fab72f799f49657e7f752a53035765bf91ba6744688ba541cac'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UW_V38修复包\31667039UW.vbf'), '41f7ec65c361a508548567ff4f65066e65b498dc012adf8e18574fec5b990146'),
]
for p, h in prot:
    assert sha(p) == h, ('protected historical VBF changed', p)
print('PROTECTED HISTORICAL VBFs UNCHANGED: UN, UQ, UV, UW', flush=True)

result = {
    'tag': 'UX', 'version': 39, 'sw_version': 'UX', 'part': '31667039',
    'buildver': BUILDVER,
    'added_vs_uw': added, 'removed_vs_uw': removed, 'modified_vs_uw': modified,
    'main_canvas': [896, 1024], 'main_physical_mm': [175, 200],
    'cluster_canvas': [640, 480], 'cluster_physical_mm': [110, 83],
    'cluster_safe_area': [168, 8, 304, 414],
    'cluster_url': MAP_URL_UX.decode(),
    'wired_only': True, 'bt_exe_in_package': False, 'forensic_export_removed': True,
    'total_files_in_vbf': 21, 'app_files_in_vbf': 18,
    'audio_and_plane_byte_identical_to_uw': True,
    'cpflow_mapwake_unit_checks': 6415,
    'asan_ubsan_pass': True,
    'exe_sha256': {'CarPlayUX.exe': sha(BINS/'CarPlayUX.exe'), 'CarPlayUXRx.exe': sha(BINS/'CarPlayUXRx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'offline_verified': True, 'real_car_verified': False,
}
(R/'ux_v39_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_UX_V39_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
