import hashlib, importlib.util, json, pathlib, re, shutil, struct, subprocess, sys, zipfile
sys.stdout.reconfigure(encoding='utf-8')

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
REPO = R / 'carplay_core_we_repo'
APP = pathlib.Path(r'<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_WE_App')
VK_APP = APP.with_name('CarPlayUltra_VK_App')
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
VBF_PY = REPO / 'ihu' / 'vbf.py'
RAW = APP / 'build' / 'usb' / 'CarPlayU_v1.0.4-WE-V72.vbf'
PKG = APP / 'build' / 'pkg'
B = R / 'we_v72_pack_build'
DESK = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_WE_V72_V52原生111保活')
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')

assert RAW.is_file() and PKG.is_dir()
assert sha(REPO / 'core' / 'carplay.c') == '7efaaa3bcd5fb5fd805b9458d03f85b4b1905cf6f2eab7733a2eeb7efe6bdcdc'
assert sha(REPO / 'core' / 'inside.c') != 'ab712a337c274da565920c66be182428254299beef4c20e5883e5e577ab3b438'
assert sha(REPO / 'core' / 'map.c') != 'bad68fb9bf628302a5c058db776bb59c0c51018d0f377128357a5e78203289ea'
changed = []
for p in (REPO / 'core').iterdir():
    if p.is_file() and sha(p) != sha(R / 'carplay_core_vg_repo' / 'backups_vk_before_vl' / p.name):
        changed.append(p.name)
assert sorted(changed) == ['inside.c', 'map.c'], changed
exe = PKG / 'CarPlayWE.exe'
for p in [REPO / 'core' / 'inside.c', REPO / 'core' / 'map.c', APP / 'qml' / 'main.qml', APP / 'app.conf']:
    assert p.stat().st_mtime <= exe.stat().st_mtime, ('source newer than binary', p)

d = exe.read_bytes()
assert d[:2] == b'MZ'
pe = struct.unpack_from('<I', d, 0x3c)[0]
assert struct.unpack_from('<H', d, pe + 4)[0] == 0x01c2
assert b'DipoClient.dll' in d
for bad in ('CarPlayWDRx.exe', 'CarPlayWARx.exe', 'CarPlayVPRx.exe', '_carplay-ctrl._tcp', '/ctrl-int/1/connect'):
    assert u16(bad) not in d and bad.encode() not in d, bad

# Only the version line differs from the retained VK application QML.
assert (APP / 'qml' / 'main.qml').read_text(encoding='utf-8').replace('WE-V72', 'VK-V52') == (VK_APP / 'qml' / 'main.qml').read_text(encoding='utf-8')
for name in ('app_pane.png', 'icon.png', 'mini.png', 'tile_icon.png', 'qml/brand_logo.png', 'qml/map_off.png', 'qml/map_on.png', 'qml/signature.png'):
    assert (PKG / name).read_bytes() == (VK_APP / 'build' / 'pkg' / name).read_bytes(), name

B.mkdir(exist_ok=True)
pkg_files = sorted(p.relative_to(PKG).as_posix() for p in PKG.rglob('*') if p.is_file())
assert len(pkg_files) == 17, pkg_files
spec = importlib.util.spec_from_file_location('vbf_we', VBF_PY)
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)

def verify(vbf, label):
    print('VERIFY', label, vbf, flush=True)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"WE"\s*;', hdr), hdr[:300]
    assert re.search(r'sw_part_number\s*=\s*"31667039"\s*;', hdr), hdr[:300]
    info = subprocess.run([VPY, '-B', str(VBF_PY), 'info', str(vbf)], capture_output=True, text=True)
    assert info.returncode == 0 and 'checksums, offsets and sizes all agree' in info.stdout, info.stdout + info.stderr
    root = B / ('verify_' + label)
    if root.exists():
        shutil.rmtree(root)
    rr = subprocess.run([VPY, '-B', str(VBF_PY), 'unpack', str(vbf), str(root)], capture_output=True, text=True)
    assert rr.returncode == 0, rr.stdout + rr.stderr
    app = root / 'HDD3' / 'Qt' / '0x000000B9' / 'app'
    assert app.is_dir()
    rel = sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file())
    assert rel == pkg_files, (rel, pkg_files)
    for x in rel:
        assert (app / x).read_bytes() == (PKG / x).read_bytes(), x
    assert [p.name for p in app.glob('*.exe')] == ['CarPlayWE.exe']
    assert sha(app / 'CarPlayWE.exe') == sha(exe)
    raw_m = (app / 'ManifestFile.ini').read_bytes()
    mt = raw_m[2:].decode('utf-16-le') if raw_m.startswith(b'\xff\xfe') else raw_m.decode('utf-8-sig')
    assert re.search(r'ApplicationVersion\s*=\s*72\b', mt)
    assert 'ViewProcessName         = "CarPlayWE.exe"' in mt
    assert 'BuildVersion = "v1.0.4-WE-V72"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    qml = (app / 'qml' / 'main.qml').read_text(encoding='utf-8')
    assert 'property string appVersion: "WE-V72"' in qml
    assert 'command(4, 30)' in qml
    assert 'CarPlayWDRx' not in qml and 'CarPlayWA' not in qml
    print(label, 'VBF FULL VERIFICATION PASS', flush=True)

verify(RAW, 'raw')
if DESK.exists():
    raise SystemExit(f'Unexpected existing destination: {DESK}')
DESK.mkdir()
dst = DESK / '31667039WE.vbf'
shutil.copyfile(RAW, dst)
readme = '''【CarPlay Ultra / WE-V72｜V52 原生链 111 冷推与保活】

本版基线：真实 VK/V52 原生 DiPO 接入链。carplay.c 与 V52 基线 SHA256 完全一致；没有使用 WD 的旧 Bonjour/HTTP 接收器，也没有使用 WA 的后改核心。
本版只改 inside.c 与 map.c：111 接受后立即 showUI 并请求一次 MapId 关键帧；CarPlay 连接期间短暂无帧/解码繁忙保留最后一张完整地图并继续接收；真实断开 CarPlay 才还原原车仪表。
V52 的黑卡声明、地图缩放、媒体处理和 Home 行为不在本轮另行修改。离线 ARM 模拟与 VBF 解包验证已通过，real_car_verified=false，实车效果仍须验收。

一、安装
1. U 盘根目录只放 31667039WE.vbf，避免误选旧版。
2. 先不连接 iPhone，车机回主页后插 U 盘，在软件更新/安装应用中选择该 VBF；安装时不要断电或拔盘。
3. 安装完成后拔 U 盘，熄火锁车等待 2~3 分钟，再上车连接 iPhone。

二、上车按顺序验收
0. 启动页右上角必须为 WE-V72，保留沃尔沃车标和底部个人签名。
1. 先点 Logo，确认基础 CarPlay 能进入；若不能进入，本版不继续验收，请直接反馈并回滚。
2. 冷连接：不先打开高德主控、不开始导航，观察仪表是否主动出现地图；不要靠重插手机或等待导航来救活。
3. 保活：巡航、开始/结束导航、中控页面切换后，观察仪表地图是否一直保留；只有拔掉/断开 CarPlay 才应还原原车仪表。
4. 若异常，请拍同一张中控+仪表照片，并说明：手机型号、是否已进入中控 CarPlay、是否导航、冷连接约多久、仪表是黑屏/原车界面/旧帧。

回滚：重装你刷 WE 前能正常进入 CarPlay 的 V52 备份 VBF。不要回滚到 WD/V71。
'''
txt = DESK / '安装必看.txt'
txt.write_bytes(readme.encode('utf-8-sig'))
zp = DESK / 'CarPlay_Ultra_WE_V72.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname=dst.name)
    z.write(txt, arcname=txt.name)
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039WE.vbf', '安装必看.txt']
    assert z.testzip() is None
    assert hashlib.sha256(z.read('31667039WE.vbf')).hexdigest() == sha(dst)
    z.extract('31667039WE.vbf', B / 'zip_extracted')
verify(dst, 'desktop_final')
verify(B / 'zip_extracted' / '31667039WE.vbf', 'from_desktop_zip')

result = {
    'tag': 'WE', 'version': 72, 'base': 'VK/V52 native DiPO',
    'changed_core_files': ['inside.c', 'map.c'],
    'native_handshake_carplay_c_sha256': sha(REPO / 'core' / 'carplay.c'),
    'exe_sha256': sha(exe), 'exe_size': exe.stat().st_size,
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'offline_verified': True, 'real_car_verified': False,
}
(R / 'we_v72_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_WE_V72_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
