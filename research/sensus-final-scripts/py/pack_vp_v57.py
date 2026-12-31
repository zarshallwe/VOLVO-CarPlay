import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util
sys.stdout.reconfigure(encoding="utf-8")

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_VP_V57_final'
W0 = R / 'work_UY_V40_final'
U10 = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\friend_u10_src\src\SensusCarPlay-XC60-Wired')
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')

# --- 1. UY/V40 original source tree must be untouched ---
baseline = json.loads((R / 'uy_v40_baseline_hashes_for_vp.json').read_text(encoding='utf-8'))
for rel, h in baseline.items():
    p = W0 / rel
    assert p.is_file() and sha(p) == h, ('UY/V40 baseline source modified!', rel)
print('UY/V40 ORIGINAL SOURCE TREE UNCHANGED:', len(baseline), 'files verified')

# --- 2. VP source diff vs UY ---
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
assert added == ['src/iap2.h'], added
assert removed == [], removed
assert modified == ['app.conf', 'preview.py', 'qml/main.qml', 'src/main.cpp', 'src/plist.h', 'src/receiver.cpp', 'src/session.h'], modified

# U10 iap2.h byte identical
assert (W / 'src/iap2.h').read_bytes() == (U10 / 'src/iap2.h').read_bytes()
# V90 geometry + audio + session-critical untouched files
for name in ('dim.h', 'plane.h', 'wall.h', 'decoder.h', 'chip.h', 'pairing.h', 'crypto.h', 'status.h', 'sock.h',
             'voice.h', 'lent.h', 'mix.h', 'export.h', 'programs.h', 'bluetooth.cpp', 'crypto.c',
             'finder.h', 'cpflow.h', 'flow.h', 'shared.h'):
    assert (W / 'src' / name).read_bytes() == (W0 / 'src' / name).read_bytes(), ('V90/audio file changed', name)
print('V90 DIM/PLANE/GEOMETRY/AUDIO/PAIRING BYTE-IDENTITY PASS')

# UY non-fingerprint logic identical
for hdr in ('main.cpp',):
    a = (W0 / 'src' / hdr).read_text(encoding='utf-8').replace('UY/V40', 'VER')
    b = (W / 'src' / hdr).read_text(encoding='utf-8').replace('VP/V57', 'VER')
    assert a == b, f'{hdr} has non-version change'
# receiver.cpp only fingerprint change
a = (W0 / 'src' / 'receiver.cpp').read_text(encoding='utf-8')
b = (W / 'src' / 'receiver.cpp').read_text(encoding='utf-8')
assert b == a.replace('UY/V40 upstream-klusekP 111 640x480 1:1, no self-exit',
                      'VP/V57 UY-V40 base + friend U10 iAP2/111 verbatim cluster, V90 dim 1:1, no self-exit')
# plist.h = UY original + U10 bytes() only
p0 = (W0 / 'src/plist.h').read_text(encoding='utf-8')
p1 = (U10 / 'src/plist.h').read_text(encoding='utf-8')
bi = p1.index('bool bytes(')
bytes_impl = p1[bi:p1.index('}', p1.index('return true;', bi)) + 2]
ti = p0.index('bool text(')
te = p0.index('}', p0.index('return true;', ti)) + 2
assert (W / 'src/plist.h').read_text(encoding='utf-8') == p0[:te] + '\n    ' + bytes_impl + p0[te:]

src_session = (W / 'src/session.h').read_text(encoding='utf-8')
u10s = (U10 / 'src/session.h').read_text(encoding='utf-8')
# displayPanels block verbatim U10
pi = u10s.index('static void addDisplayPanel(')
pe = u10s.index('static unsigned info()')
assert u10s[pi:pe] in src_session, 'displayPanels block is not verbatim U10'
# V90 safeArea untouched
assert 'area(88,42,464,370)' in src_session
assert 'w.set(d,"widthPhysical",map?110u:129u); w.set(d,"heightPhysical",map?83u:148u);' in src_session
assert 'w.set(d,"features",map?0u:10u); if(!map) w.set(d,"primaryInputDevice",1u);' in src_session
assert 'w.set(d,"maxFPS",map?15u:30u);' in src_session
assert 'static const char MapUrl[]="maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes";' in src_session
assert src_session.count('maps:/car/instrumentcluster') == 1
for k in ('iAPChannel', 'iAPSendMessage', 'displayPanels', 'showsInstruments', 'EventIap', 'iapEngine.tick', 'type==130'):
    assert k in src_session, k
for bad in ('altScreenSuggestUIURLs', 'inside.c', 'luka', 'mapWake', 'MapWake', 'fitVideo', 'setNightMode', 'xc60'):
    assert bad not in src_session, ('forbidden token in VP session.h', bad)
# UY HID/touch/audio/changeModes preserved
assert src_session.count('command("changeModes"') == 1
assert '"resourceID",2u' in src_session and 'resourceID",1u' not in src_session
assert 'disableBluetooth' in src_session and 'letGo=1' in src_session.replace(' ', '')
assert 'w.set(r,"nightMode",w.truth(false))' in src_session.replace(' ', '')
print('VP SOURCE GATES PASS (U10 cluster block verbatim, V90 geometry/audio untouched, no hook/Luka)')

# --- 3. PE binaries ---
view_src = W / 'out/CarPlayVP.exe'
rx_src = W / 'out/CarPlayVPRx.exe'
assert view_src.is_file() and rx_src.is_file()
ex_mt = min(view_src.stat().st_mtime, rx_src.stat().st_mtime)
newer_src = [str(p) for k, p in fw.items() if (k.startswith('src/') or k.startswith('qml/')) and p.stat().st_mtime > ex_mt]
assert not newer_src, ('source newer than built EXE', newer_src)

BINS = R / 'vp_v57_bins'
shutil.rmtree(BINS, ignore_errors=True)
BINS.mkdir(exist_ok=True)
for p in (view_src, rx_src):
    d = p.read_bytes()
    assert d[:2] == b'MZ'
    pe_off = struct.unpack_from('<I', d, 0x3c)[0]
    machine = struct.unpack_from('<H', d, pe_off + 4)[0]
    assert machine == 0x01C2, ('PE machine mismatch', p.name, hex(machine))
    print(p.name, 'size=', len(d), 'machine=0x%x' % machine, 'sha256=', sha(p), flush=True)
    shutil.copy2(p, BINS / p.name)

view = (BINS / 'CarPlayVP.exe').read_bytes()
rx = (BINS / 'CarPlayVPRx.exe').read_bytes()
for needle in (u16('CarPlayVPRx.exe'), u16('carplay ultra'), u16('VP/V57 probe(1):')):
    assert needle in view, ('missing View marker', needle[:40])
for bad in (u16('CarPlayVPBt'), u16('CarPlayUY.exe'), u16('CarPlayUYRx.exe'), u16('UY/V40 probe(1):'),
            b'btapi4.dll', u16('btapi4.dll'), u16('forensic_state.txt'), u16('全量深度取证')):
    assert bad not in view, ('rejected View string present', bad)
for needle in (b'maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes', b'identity.bin',
               b'iAPChannel', b'iAPSendMessage', b'displayPanels', b'showsInstruments', b'Instrument Cluster',
               u16('StartRouteGuidanceUpdates'), u16('IdentificationInformation'), b'E9459FD0-BCAD-4C45-820F-1E72447EF2F2',
               u16('VP/V57 UY-V40 base + friend U10 iAP2/111')):
    assert needle in rx, ('missing Rx marker', needle[:60])
for bad in (b'showSpeedLimit=user', b'altScreenSuggestUIURLs', b'setNightMode', b'inside.c', b'luka', b'xc60',
            b'part 3: we take the number', b'btapi4.dll', u16('btapi4.dll'), b'deepdump', b'SensusWiredAuto'):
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
        o = sec_off + 40 * i
        vsz, va, rsz, rptr = struct.unpack_from('<IIII', d, o + 8)
        secs.append((va, max(vsz, rsz), rptr))
    def r2o(rva):
        for va, sz, rptr in secs:
            if va <= rva < va + sz:
                return rptr + (rva - va)
        raise ValueError(hex(rva))
    out = []
    o = r2o(imp_rva)
    while True:
        oft, ts, fc, name_rva, ft = struct.unpack_from('<IIIII', d, o)
        if oft == 0 and name_rva == 0:
            break
        no = r2o(name_rva)
        out.append(d[no:d.index(b'\x00', no)].decode('latin1'))
        o += 20
    return out
v_imp, r_imp = pe_import_dlls(view), pe_import_dlls(rx)
print('PE imported DLLs: View =', v_imp, '| Rx =', r_imp, flush=True)
assert not any('bt' in x.lower() or 'blue' in x.lower() for x in v_imp), v_imp
assert r_imp == ['COREDLL.dll'], r_imp
print('VP PE / MARKERS GATES PASS')

# --- 4. Pack VBF exactly like pack_uy_v40.py ---
spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
bp.VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
VBF_PY = bp.VBF_PY
assert pathlib.Path(VBF_PY).is_file()
BUILDVER = 'v1.0.4-VP-V57-U10-AMAP'

B = R / 'vp_v57_pack_build'
shutil.rmtree(B, ignore_errors=True)
B.mkdir()
un = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf')
assert sha(un) == 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'
ref = bp.unpack_vbf(un, B / 'un_ref')
st = B / 'staging'
shutil.copytree(ref, st)
for p in list(st.glob('*.exe')):
    p.unlink()
for n in ('CarPlayVP.exe', 'CarPlayVPRx.exe'):
    shutil.copy2(BINS / n, st / n)
shutil.copyfile(W / 'qml/main.qml', st / 'qml/main.qml')
manifest = bp.make_manifest('carplay ultra', 57, BUILDVER, 'CarPlayVP.exe')
(st / 'ManifestFile.ini').write_bytes(manifest)
st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayVP.exe', 'CarPlayVPRx.exe']
assert not list(st.rglob('*Bt*'))
v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
assert v35st.is_dir()
noncode = [x for x in st_files if x not in ('CarPlayVP.exe', 'CarPlayVPRx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert len(noncode) == 14, (len(noncode), noncode)
for rel in noncode:
    assert (st / rel).read_bytes() == (v35st / rel).read_bytes(), ('non-code file differs from clean V35 baseline', rel)
assert sha(st / 'qml/brand_logo.png').startswith('4f40985233e62b9c')
bfiles = list(st.rglob('brand.ini'))
assert len(bfiles) == 1 and bfiles[0].read_bytes() == b'SL'

rawdir = B / 'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'VP', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw_named = B / '31667039VP.vbf'
shutil.copyfile(raws[0], raw_named)
print('RAW VBF packed:', raw_named.name, raw_named.stat().st_size, flush=True)

readme_text = (
    '【CarPlay VP / V57 自用测试版 - 安装必看】\n\n'
    '本版基底：UY/V40（未注入 Hook、未抄 Luka 的干净稳定版）。\n'
    '唯一改动：照抄群友跑通包 SensusCarPlay-XC60-Wired-U10 的高德仪表部分：\n'
    '1) 纯有线 iAPChannel(DataStream 130) + iAP2 RouteGuidance Display Component 握手/订阅（iap2.h 整文件逐字节照抄）；\n'
    '2) /info 仪表 features=0、不写 primaryInputDevice，补齐 displayPanels(Instrument Cluster / showsInstruments / initialVideoStreams)；\n'
    '3) 仪表 URL 用 U10 默认档 maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes；\n'
    '4) showUI 不再与 forceKeyFrame 背靠背发送，按 U10 节流节奏触发。\n'
    '其余 V90 仪表坐标/上屏、主屏尺寸、方向盘按键、物理 Home、音频、QML 车标与签名一律未动；无蓝牙、无注入 Hook。\n\n'
    '一、U 盘准备\n'
    '1. 删除 U 盘根目录下所有旧 .vbf（避免装错版本）。\n'
    '2. 解压本 ZIP，只把 31667039VP.vbf 放进 U 盘根目录。\n\n'
    '二、装车步骤\n'
    '1. 上车点火，按物理 Home 回车机主页（先不连 iPhone）。\n'
    '2. 插 U 盘，设置→软件更新/安装应用，选 31667039VP.vbf 安装，过程中勿断电/拔 U 盘。\n'
    '3. 安装完成拔出 U 盘。\n'
    '4. 熄火、锁车等 2~3 分钟让车机完全休眠，再上车点火，连接 iPhone 17 Air。\n\n'
    '三、上车后必须确认的 3 个现象\n'
    '0. 启动页右上角显示 V57，界面仍是沃尔沃车标 + 底部个人签名（CarPlay Ultra），无多余按钮。若不是 V57 立即停止测试。\n'
    '1. 连接 CarPlay 后，手机用高德地图发起导航：观察仪表中间是否从原来的蓝水滴/巡航底图变成带路线与转向卡的高德地图画面；\n'
    '   同时看手机高德「更多」里是否出现「CarPlay 仪表盘投屏」之类开关。\n'
    '2. 方向盘播放/暂停等按键、物理 Home 退出（退出后不被强行拉回全屏）、音源切换是否与 UY/V40 一样正常。\n'
    '3. 中控主屏比例、触摸位置、白天/夜间外观是否与原来一致。\n\n'
    '四、回滚\n'
    '若出现任何异常：物理 Home 回主页（或长按 Home 10 秒重启 IHU），U 盘只放历史稳定包 31667039UY.vbf（UY/V40）重装即可。\n'
)
readme_b = readme_text.encode('utf-8-sig')

def qml_tests(app, label):
    out = B / f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (W / 'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V57'") == 1
    for needle in ('base = Path(__file__).resolve().parent', "(base / 'out').mkdir(exist_ok=True)", "base / f'out/test_{mode}_launch_mid.png'", "str(base / 'out/test_tile.png')"):
        assert src.count(needle) == 1, ('preview.py template anchor missing', needle)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out / 'preview_v57.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=180)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    print(label, 'preview.py --test OK', flush=True)
    # matrix test adapted from UY
    uy_mat = (R / 'test_uy_qml_matrix.py').read_text(encoding='utf-8')
    assert "root.property('version') == 'V40'" in uy_mat and 'UY QML NO-FORENSIC MATRIX PASS' in uy_mat
    vp_mat = uy_mat.replace("root.property('version') == 'V40'", "root.property('version') == 'V57'").replace('UY QML NO-FORENSIC MATRIX PASS', 'VP QML NO-FORENSIC MATRIX PASS')
    mat_path = out / 'test_vp_qml_matrix.py'
    mat_path.write_text(vp_mat, encoding='utf-8')
    m = subprocess.run([VPY, '-X', 'utf8', str(mat_path), str(app)], capture_output=True, text=True, env=env, timeout=90)
    assert m.returncode == 0 and 'VP QML NO-FORENSIC MATRIX PASS' in m.stdout, (label, 'matrix', m.stdout, m.stderr)
    print(label, 'VP QML MATRIX PASS', flush=True)

def verify(vbf, label):
    print('VERIFY', label, str(vbf), flush=True)
    sp = importlib.util.spec_from_file_location('vm_' + label, VBF_PY)
    vm = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(vm)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"VP"\s*;', hdr), hdr[:300]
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
    assert not list(root.rglob('*Bt*'))
    assert sha(app / 'CarPlayVP.exe') == sha(BINS / 'CarPlayVP.exe')
    assert sha(app / 'CarPlayVPRx.exe') == sha(BINS / 'CarPlayVPRx.exe')
    v_view = (app / 'CarPlayVP.exe').read_bytes()
    v_rx = (app / 'CarPlayVPRx.exe').read_bytes()
    assert u16('CarPlayVPRx.exe') in v_view and u16('CarPlayVPBt') not in v_view and u16('forensic_state.txt') not in v_view
    assert u16('VP/V57 probe(1):') in v_view and u16('UY/V40 probe(1):') not in v_view
    assert b'iAPSendMessage' in v_rx and b'displayPanels' in v_rx and b'maneuverLayout=topAligned&showETA=yes' in v_rx
    assert b'setNightMode' not in v_rx and b'altScreenSuggestUIURLs' not in v_rx and b'inside.c' not in v_rx
    raw_m = (app / 'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"carplay ultra"') == 38, mt.count('"carplay ultra"')
    assert re.search(r'ApplicationVersion\s*=\s*57\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayVP.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert 'PartNumber              = "49000185AA"' in mt
    assert '0x000000E9' not in mt and 'ServiceProcessName' not in mt
    qt = (app / 'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V57"' in qt
    assert '（' not in qt and '）' not in qt
    for gone in ('全量深度取证', '取消深度取证', '导出日志', '存到U盘', 'logExportBtn', 'forensicStatusText'):
        assert gone not in qt, ('QML forbidden token present', gone)
    assert 'probe(1)' in qt
    assert sha(app / 'qml/brand_logo.png').startswith('4f40985233e62b9c') and list(app.rglob('brand.ini'))[0].read_bytes() == b'SL'
    qml_tests(app, label)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21, ('qml test polluted unpacked dir', root)
    print(label, 'VBF FULL VERIFICATION PASS', flush=True)
    return app

verify(raw_named, 'raw')

desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_VP_V57_U10高德移植包')
if desk.exists():
    assert all(p.name in ('31667039VP.vbf', 'CarPlay_Ultra_VP_V57.zip', '安装必看.txt') for p in desk.iterdir()), f'unexpected files in {desk}'
else:
    desk.mkdir()
dst = desk / '31667039VP.vbf'
shutil.copyfile(raw_named, dst)
txt_p = desk / '安装必看.txt'
txt_p.write_bytes(readme_b)
zp = desk / 'CarPlay_Ultra_VP_V57.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039VP.vbf')
    z.write(txt_p, arcname='安装必看.txt')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039VP.vbf', '安装必看.txt'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039VP.vbf')).hexdigest() == sha(dst)
    z.extract('31667039VP.vbf', B / 'zip_extracted')
desk_app = verify(dst, 'desktop_final')
verify(B / 'zip_extracted/31667039VP.vbf', 'from_desktop_zip')
assert desk_app == B / 'verify_desktop_final/HDD3/Qt/0x000000B9/app', desk_app

# UY/V40 original package unchanged
uy_vbf = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包\31667039UY.vbf')
assert sha(uy_vbf) == 'e0a5acda10d7202b999146defefad5d4068846526a21ddc695fd666a4d6f99fb'
print('PROTECTED UY/V40 VBF UNCHANGED')

result = {
    'tag': 'VP', 'version': 57, 'sw_version': 'VP', 'part': '31667039',
    'buildver': BUILDVER,
    'added_vs_uy': added, 'removed_vs_uy': removed, 'modified_vs_uy': modified,
    'cluster_url': 'maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes',
    'base': 'UY/V40 clean (no DiPO hook, no luka) + friend U10 iAP2/111 verbatim cluster logic',
    'wired_only': True, 'bt_exe_in_package': False,
    'exe_sha256': {'CarPlayVP.exe': sha(BINS / 'CarPlayVP.exe'), 'CarPlayVPRx.exe': sha(BINS / 'CarPlayVPRx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'offline_verified': True, 'real_car_verified': False,
}
(R / 'vp_v57_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_VP_V57_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
