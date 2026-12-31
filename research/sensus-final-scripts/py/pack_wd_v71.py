import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util
sys.stdout.reconfigure(encoding='utf-8')

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_WD_V71_final'
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
BUILDVER = 'v1.0.4-WD-V71-FINAL'
URL = 'maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes&showSpeedLimit=no'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')

# Current sources and offline gates must pass before any package is made.
for gate in ('verify_final.py', 'verify_media_path.py'):
    rr = subprocess.run([VPY, '-B', str(W / 'tests' / gate)], capture_output=True, text=True)
    print(rr.stdout, flush=True)
    assert rr.returncode == 0, (gate, rr.stdout, rr.stderr)

view_src = W / 'out/CarPlayWD.exe'
rx_src = W / 'out/CarPlayWDRx.exe'
assert view_src.is_file() and rx_src.is_file()
source_files = [p for p in W.rglob('*') if p.is_file() and 'out' not in p.relative_to(W).parts and p.relative_to(W).parts[0] in ('src', 'qml')]
ex_mt = min(view_src.stat().st_mtime, rx_src.stat().st_mtime)
newer = [str(p) for p in source_files if p.stat().st_mtime > ex_mt]
assert not newer, ('source newer than final binaries', newer)

BINS = R / 'wd_v71_bins'
shutil.rmtree(BINS, ignore_errors=True)
BINS.mkdir()
for p in (view_src, rx_src):
    d = p.read_bytes()
    assert d[:2] == b'MZ'
    pe = struct.unpack_from('<I', d, 0x3c)[0]
    assert struct.unpack_from('<H', d, pe + 4)[0] == 0x01c2, p
    print(p.name, len(d), sha(p), flush=True)
    shutil.copy2(p, BINS / p.name)
view = (BINS / 'CarPlayWD.exe').read_bytes()
rx = (BINS / 'CarPlayWDRx.exe').read_bytes()
for needle in (u16('CarPlayWDRx.exe'), u16('carplay ultra'), u16('WD/V71 probe(1):')):
    assert needle in view, ('missing View marker', needle[:50])
for bad in (u16('CarPlayWDBt'), u16('CarPlayVP.exe'), u16('CarPlayVPRx.exe'), b'btapi4.dll', u16('btapi4.dll')):
    assert bad not in view, ('rejected View marker', bad[:50])
for needle in (URL.encode(), b'2a2a2a2c', b'displayPanels', b'showsInstruments',
               u16('WD/V71 active 111 cold-start + persistent session'),
               u16('[route] asking for source'), u16('[wheel] button'),
               u16('a button: the phone gets its sound back')):
    assert needle in rx, ('missing Rx marker', needle[:70])
for bad in (b'showSpeedLimit=user', b'setNightMode', b'altScreenSuggestUIURLs', b'btapi4.dll', u16('btapi4.dll')):
    assert bad not in rx, ('rejected Rx marker', bad[:60])

def pe_import_dlls(d):
    pe = struct.unpack_from('<I', d, 0x3c)[0]
    opt = pe + 24
    magic = struct.unpack_from('<H', d, opt)[0]
    dd = opt + (96 if magic == 0x10b else 112)
    imp_rva, _ = struct.unpack_from('<II', d, dd + 8)
    nsec = struct.unpack_from('<H', d, pe + 6)[0]
    sec_off = opt + struct.unpack_from('<H', d, pe + 20)[0]
    secs = []
    for i in range(nsec):
        o = sec_off + 40 * i
        vsz, va, rsz, rptr = struct.unpack_from('<IIII', d, o + 8)
        secs.append((va, max(vsz, rsz), rptr))
    def r2o(rva):
        for va, sz, rptr in secs:
            if va <= rva < va + sz:
                return rptr + rva - va
        raise ValueError(hex(rva))
    out, o = [], r2o(imp_rva)
    while True:
        oft, ts, fc, name_rva, ft = struct.unpack_from('<IIIII', d, o)
        if oft == 0 and name_rva == 0:
            break
        no = r2o(name_rva)
        out.append(d[no:d.index(b'\x00', no)].decode('latin1'))
        o += 20
    return out
v_imp, r_imp = pe_import_dlls(view), pe_import_dlls(rx)
assert not any('bt' in x.lower() or 'blue' in x.lower() for x in v_imp), v_imp
assert r_imp == ['COREDLL.dll'], r_imp
print('PE imports:', v_imp, r_imp, flush=True)

spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
bp.VBF_PY = VBF_PY
assert pathlib.Path(VBF_PY).is_file()
B = R / 'wd_v71_pack_build'
shutil.rmtree(B, ignore_errors=True)
B.mkdir()
un = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf')
assert sha(un) == 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'
ref = bp.unpack_vbf(un, B / 'un_ref')
st = B / 'staging'
shutil.copytree(ref, st)
for p in list(st.glob('*.exe')):
    p.unlink()
for n in ('CarPlayWD.exe', 'CarPlayWDRx.exe'):
    shutil.copy2(BINS / n, st / n)
shutil.copyfile(W / 'qml/main.qml', st / 'qml/main.qml')
(st / 'ManifestFile.ini').write_bytes(bp.make_manifest('CarPlay Ultra', 71, BUILDVER, 'CarPlayWD.exe'))
st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayWD.exe', 'CarPlayWDRx.exe']
assert not list(st.rglob('*Bt*'))
v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
noncode = [x for x in st_files if x not in ('CarPlayWD.exe', 'CarPlayWDRx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert len(noncode) == 14, noncode
for rel in noncode:
    assert (st / rel).read_bytes() == (v35st / rel).read_bytes(), ('non-code resource changed', rel)
assert sha(st / 'qml/brand_logo.png').startswith('4f40985233e62b9c')
bfiles = list(st.rglob('brand.ini'))
assert len(bfiles) == 1 and bfiles[0].read_bytes() == b'SL'

rawdir = B / 'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'WD', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw_named = B / '31667039WD.vbf'
shutil.copyfile(raws[0], raw_named)
print('RAW VBF packed:', raw_named.stat().st_size, sha(raw_named), flush=True)

readme_text = '''【CarPlay Ultra / WD-V71 自用整合测试版】

本包已完成源码、离线 NV12 帧测试、ARM 构建、VBF 解包和 ZIP 内容校验；real_car_verified=false，实车效果尚未验收，不称为已经实车修复。

本版内容：
1. CarPlay RECORD 建立后主动 showUI 并请求 111 关键帧，不等中控 110 首帧、高德主控或开始导航；live 111 会话存在时持续喂仪表看门狗。
2. 恢复早期 UY/V40、VB/V43、VC/V44 相同的完整媒体链：方向盘事件、media 音频流识别、CarPlay 音源切换、音频资源 Borrow/Take 状态、HID 按下/抬起。没有 WA 的 DiPO media_keys 内存补丁。
3. 仪表声明 960x720，输出按 V62 思路双线性缩放为 640x480；地图保持 iOS 自动日夜。
4. 高德蓝卡路径使用上下同宽的细字黑色刘海卡；原生卡仅作数据源，不填补、不涂抹地图。黑框为 48/42 像素，ETA 保留完整取字框。
5. 苹果地图中性灰卡不在本版黑卡处理范围内，遇到不支持布局会保留原帧，不强行抹除。

一、U 盘与安装
1. U 盘根目录只放本 ZIP 解出的 31667039WD.vbf，避免选错版本。
2. 先不连接 iPhone，车机回主页后插 U 盘，在软件更新/安装应用中选择该 VBF；安装时不要断电或拔盘。
3. 安装完成后拔 U 盘，熄火锁车等待 2~3 分钟，再上车连接 iPhone 17 Air。

二、上车优先验收
0. 启动页右上角必须是 V71，保留沃尔沃车标和底部个人签名；不是 V71 就停止。
1. 冷启动：连接 CarPlay 后，不先打开高德主控、不开始导航，观察仪表 111 是否主动出现地图；不要靠重插手机或等待导航来“救活”。
2. 持续保持：巡航、开始/结束导航、中控页面切换后，观察 111 是否保持；只有真实 CarPlay 会话结束才应归还仪表。
3. 媒体键：分别测试手机媒体已在播放、车机其他音源切回 CarPlay 两种状态；方向盘播放/暂停连续操作至少 3 轮，确认没有只播放不暂停、连跳或松手后反弹。
4. 黑卡与地图：高德导航时看上下黑框是否同宽齐平、细字完整、ETA 三项完整，黑框外道路没有 V44 式模糊或补色；日夜切换时地图仍自动变化。

若冷启动不出 111、111 中途退出、媒体键不准确或真实卡布局不被支持，请停止继续滚版，记录手机型号、当时是否导航及具体现象。回滚时重装你在刷 WD 前能够正常启动的备份 VBF。
'''
readme_b = readme_text.encode('utf-8-sig')


def qml_tests(app, label):
    out = B / f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (W / 'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V71'") == 1
    for needle in ('base = Path(__file__).resolve().parent', "(base / 'out').mkdir(exist_ok=True)", "base / f'out/test_{mode}_launch_mid.png'", "str(base / 'out/test_tile.png')"):
        assert src.count(needle) == 1, ('preview anchor missing', needle)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out / 'preview_wd.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=180)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    uy_mat = (R / 'test_uy_qml_matrix.py').read_text(encoding='utf-8')
    assert "root.property('version') == 'V40'" in uy_mat
    wd_mat = uy_mat.replace("root.property('version') == 'V40'", "root.property('version') == 'V71'").replace('UY QML NO-FORENSIC MATRIX PASS', 'WD QML NO-FORENSIC MATRIX PASS')
    mat_path = out / 'test_wd_qml_matrix.py'
    mat_path.write_text(wd_mat, encoding='utf-8')
    m = subprocess.run([VPY, '-X', 'utf8', str(mat_path), str(app)], capture_output=True, text=True, env=env, timeout=90)
    assert m.returncode == 0 and 'WD QML NO-FORENSIC MATRIX PASS' in m.stdout, (label, 'matrix', m.stdout, m.stderr)
    print(label, 'QML preview + matrix PASS', flush=True)


def verify(vbf, label):
    print('VERIFY', label, vbf, flush=True)
    sp = importlib.util.spec_from_file_location('vm_' + label, VBF_PY)
    vm = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(vm)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"WD"\s*;', hdr), hdr[:300]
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
    assert sha(app / 'CarPlayWD.exe') == sha(BINS / 'CarPlayWD.exe')
    assert sha(app / 'CarPlayWDRx.exe') == sha(BINS / 'CarPlayWDRx.exe')
    vv, vr = (app / 'CarPlayWD.exe').read_bytes(), (app / 'CarPlayWDRx.exe').read_bytes()
    assert u16('CarPlayWDRx.exe') in vv and u16('CarPlayWDBt') not in vv
    assert u16('WD/V71 probe(1):') in vv
    assert URL.encode() in vr and b'2a2a2a2c' in vr
    assert u16('[route] asking for source') in vr and u16('[wheel] button') in vr
    raw_m = (app / 'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"CarPlay Ultra"') == 38, mt.count('"CarPlay Ultra"')
    assert re.search(r'ApplicationVersion\s*=\s*71\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayWD.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert 'PartNumber              = "49000185AA"' in mt
    assert 'ServiceProcessName' not in mt
    qt = (app / 'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V71"' in qt
    for gone in ('全量深度取证', '导出日志', '存到U盘', 'logExportBtn', 'forensicStatusText'):
        assert gone not in qt
    assert sha(app / 'qml/brand_logo.png').startswith('4f40985233e62b9c')
    assert list(app.rglob('brand.ini'))[0].read_bytes() == b'SL'
    qml_tests(app, label)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21
    print(label, 'VBF FULL VERIFICATION PASS', flush=True)
    return app

verify(raw_named, 'raw')
desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_WD_V71_最终整合版')
if desk.exists():
    assert all(p.name in ('31667039WD.vbf', 'CarPlay_Ultra_WD_V71.zip', '安装必看.txt') for p in desk.iterdir()), f'unexpected files in {desk}'
else:
    desk.mkdir()
dst = desk / '31667039WD.vbf'
shutil.copyfile(raw_named, dst)
txt_p = desk / '安装必看.txt'
txt_p.write_bytes(readme_b)
zp = desk / 'CarPlay_Ultra_WD_V71.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039WD.vbf')
    z.write(txt_p, arcname='安装必看.txt')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039WD.vbf', '安装必看.txt'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039WD.vbf')).hexdigest() == sha(dst)
    z.extract('31667039WD.vbf', B / 'zip_extracted')
verify(dst, 'desktop_final')
verify(B / 'zip_extracted/31667039WD.vbf', 'from_desktop_zip')

result = {
    'tag': 'WD', 'version': 71, 'sw_version': 'WD', 'part': '31667039', 'buildver': BUILDVER,
    'cluster_url': URL, 'wired_only': True, 'bt_exe_in_package': False,
    'media_chain': 'UY/V40/VB/V43/VC/V44 full wheel+route+media resource+HID chain; no DiPO media_keys patch',
    'cluster_map': '960x720 to 640x480 NV12 bilinear; automatic appearance',
    'black_card_scope': 'supported AMap blue native-card layouts only; unsupported frames preserved',
    'exe_sha256': {'CarPlayWD.exe': sha(BINS / 'CarPlayWD.exe'), 'CarPlayWDRx.exe': sha(BINS / 'CarPlayWDRx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'offline_verified': True, 'real_car_verified': False,
}
(R / 'wd_v71_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_WD_V71_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
