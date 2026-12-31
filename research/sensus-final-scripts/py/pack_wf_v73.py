import hashlib, importlib.util, json, pathlib, re, subprocess, sys, zipfile
sys.stdout.reconfigure(encoding='utf-8')

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
REPO = R / 'carplay_core_wf_repo'
VU = R / 'carplay_core_vu_repo'
APP = pathlib.Path(r'<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_WF_App')
WE_APP = APP.with_name('CarPlayUltra_WE_App')
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
VBF_PY = REPO / 'ihu' / 'vbf.py'
PKG = APP / 'build' / 'pkg'
USB = APP / 'build' / 'usb'
RAW = USB / 'CarPlayU_v1.0.4-WF-V73.vbf'
B = R / 'wf_v73_pack_build'
DESK = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_WF_V73_V62整合保活黑卡')
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest() if pathlib.Path(p).is_file() else None
u16 = lambda s: s.encode('utf-16-le')

assert PKG.is_dir() and VBF_PY.is_file()
assert not B.exists(), f'Unexpected existing build directory: {B}'
assert not DESK.exists(), f'Unexpected existing destination: {DESK}'
assert not RAW.exists(), f'Unexpected existing raw VBF: {RAW}'
assert sha(REPO / 'core' / 'carplay.c') == '75a0cbffad23946ae658106e180e8367a0b7e7beaade1aa4a84898f30e83be9d'
changed = []
for p in (REPO / 'core').iterdir():
    if p.is_file() and sha(p) != sha(VU / 'core' / p.name):
        changed.append(p.name)
assert sorted(changed) == ['dim_compact.h', 'dim_pipeline.cpp', 'dim_pipeline.h', 'display.c', 'inside.c', 'map.c', 'nv12_fit.h'], changed
assert 'glob.glob(folder + "/*.cpp")' in (REPO / 'build.py').read_text(encoding='utf-8')
assert (APP / 'build' / 'obj-core' / 'dim_pipeline.o').is_file()
exe = PKG / 'CarPlayWF.exe'
assert exe.read_bytes() == (APP / 'build' / 'CarPlayWF.exe').read_bytes()
for p in [REPO / 'core' / 'inside.c', REPO / 'core' / 'map.c', REPO / 'core' / 'display.c',
          REPO / 'core' / 'dim_pipeline.cpp', REPO / 'build.py', APP / 'qml' / 'main.qml', APP / 'app.conf',
          APP / 'build' / 'obj-core' / 'dim_pipeline.o']:
    assert p.stat().st_mtime <= exe.stat().st_mtime, ('source or object newer than binary', p)

d = exe.read_bytes()
assert d[:2] == b'MZ'
import struct
pe = struct.unpack_from('<I', d, 0x3c)[0]
assert struct.unpack_from('<H', d, pe + 4)[0] == 0x01c2
assert b'DipoClient.dll' in d
for bad in ('CarPlayWDRx.exe', 'CarPlayWARx.exe', 'CarPlayVPRx.exe', '_carplay-ctrl._tcp', '/ctrl-int/1/connect'):
    assert u16(bad) not in d and bad.encode() not in d, bad
assert (APP / 'qml' / 'main.qml').read_text(encoding='utf-8').replace('WF-V73', 'WE-V72') == (WE_APP / 'qml' / 'main.qml').read_text(encoding='utf-8')
for name in ('app_pane.png', 'icon.png', 'mini.png', 'tile_icon.png', 'qml/brand_logo.png', 'qml/map_off.png', 'qml/map_on.png', 'qml/signature.png'):
    assert (PKG / name).read_bytes() == (WE_APP / 'build' / 'pkg' / name).read_bytes(), name

pkg_files = sorted(p.relative_to(PKG).as_posix() for p in PKG.rglob('*') if p.is_file())
assert len(pkg_files) == 17, pkg_files
B.mkdir()
USB.mkdir()
packed = subprocess.run([VPY, '-B', str(VBF_PY), 'pack', str(PKG), str(USB), '--part', '31667039',
                         '--sw-version', 'WF', '--app-version', '1.0.4-WF-V73'], capture_output=True, text=True)
assert packed.returncode == 0 and RAW.is_file(), packed.stdout + packed.stderr
print(packed.stdout.strip(), flush=True)
spec = importlib.util.spec_from_file_location('vbf_wf', VBF_PY)
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)

def verify(vbf, label):
    print('VERIFY', label, vbf, flush=True)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"WF"\s*;', hdr), hdr[:300]
    assert re.search(r'sw_part_number\s*=\s*"31667039"\s*;', hdr), hdr[:300]
    info = subprocess.run([VPY, '-B', str(VBF_PY), 'info', str(vbf)], capture_output=True, text=True)
    assert info.returncode == 0 and 'checksums, offsets and sizes all agree' in info.stdout, info.stdout + info.stderr
    root = B / ('verify_' + label)
    assert not root.exists()
    rr = subprocess.run([VPY, '-B', str(VBF_PY), 'unpack', str(vbf), str(root)], capture_output=True, text=True)
    assert rr.returncode == 0, rr.stdout + rr.stderr
    app = root / 'HDD3' / 'Qt' / '0x000000B9' / 'app'
    assert app.is_dir()
    rel = sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file())
    assert rel == pkg_files, (rel, pkg_files)
    for x in rel:
        assert (app / x).read_bytes() == (PKG / x).read_bytes(), x
    assert [p.name for p in app.glob('*.exe')] == ['CarPlayWF.exe']
    assert sha(app / 'CarPlayWF.exe') == sha(exe)
    raw_m = (app / 'ManifestFile.ini').read_bytes()
    mt = raw_m[2:].decode('utf-16-le') if raw_m.startswith(b'\xff\xfe') else raw_m.decode('utf-8-sig')
    assert re.search(r'ApplicationVersion\s*=\s*73\b', mt)
    assert 'ViewProcessName         = "CarPlayWF.exe"' in mt
    assert 'BuildVersion = "v1.0.4-WF-V73"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    qml = (app / 'qml' / 'main.qml').read_text(encoding='utf-8')
    assert 'property string appVersion: "WF-V73"' in qml
    assert 'command(4, 30)' in qml
    assert 'CarPlayWDRx' not in qml and 'CarPlayWA' not in qml
    print(label, 'VBF FULL VERIFICATION PASS', flush=True)

verify(RAW, 'raw')
DESK.mkdir()
dst = DESK / '31667039WF.vbf'
dst.write_bytes(RAW.read_bytes())
readme = '''【CarPlay Ultra / WF-V73｜V62 原生链整合候选版】

本版不是实车已修复版：real_car_verified=false。它已通过真实 ARM 代码模拟、生产路径最终像素检查、VBF 校验与解包逐文件比对，仍必须由你上车验收。

一、整合内容（只使用既有版本实现）
1. 原生接入：carplay.c、into.c、video.c、map_video.c 与 VU/V62 同哈希；不使用 WD 旧接收链，不另写握手。
2. 冷启动与保活：保留 V62 displayPanels/initialVideoStreams、960x720/30fps 声明；合回 WE 已有的 111 接受后立即 showUI、一次 MapId 关键帧请求和两步 URL。CarPlay 连接期间短暂无帧不主动退出，真实断开才还原原车仪表。
3. 地图与黑卡：使用 V62 面积缩放；使用 WD 已拍板的上下齐平细字黑色转向卡/ETA 卡。两张卡日夜固定黑色，地图底图仍自动日夜。普通地图、随机噪声、中性卡和旧大卡负例不涂改。
4. 实际调用修正：黑卡同时进入 make_ready() 和车机实际经过的 aside_show()，不再只写代码却绕过生产出口。
5. 方向盘媒体键：使用 V62 已有两字补丁与周期核对；DiPO 恢复原厂指令后会补写。未知指令保持拒写保护，不盲目覆盖。

边界：沿用已验证的高德深蓝卡识别，没有新造浅色/中性卡或苹果卡识别。若实车仍出现浅色原生卡，请拍同一张中控+仪表照片并说明当时使用的 App；本版不宣称该场景已解决。

二、安装
1. U 盘根目录只放 31667039WF.vbf，避免误选旧版。
2. 先不连接 iPhone，车机回主页后插 U 盘，在软件更新/安装应用中选择该 VBF；安装时不要断电或拔盘。
3. 安装完成后拔 U 盘，熄火锁车等待 2~3 分钟，再上车连接 iPhone。

三、上车按顺序验收
0. 启动页右上角必须为 WF-V73，保留沃尔沃车标和底部个人签名。
1. 先点 Logo，确认基础 CarPlay 能进入；若不能进入，立即停止其余验收并回滚。
2. 冷启动：不先打开高德主控、不搜索、不开始导航，也不重插手机，观察仪表是否主动出地图，并记录大约几秒。
3. 保活：巡航、开始/结束导航、中控页面切换后，仪表地图是否一直保留；只有断开 CarPlay 才应还原原车仪表。
4. 黑卡与缩放：高德导航时确认原生顶部转向卡被黑色细字卡替换、底部 ETA 黑卡存在、地图按 V62 比例显示。切换白天/夜间后，底图可变化，但两张卡都必须仍为黑色。
5. 方向盘：先播放音乐并验证播放/暂停；切换地图页面或地图 App 后再试。每次按一下应只暂停/播放一次，不能失效或连跳。
6. 若异常，请拍同一张中控+仪表照片，并说明手机型号、当前 App、是否导航、冷连接约多久，以及仪表是黑屏/原车界面/旧帧/原生卡。

回滚：重装你刷 WF 前能正常点 Logo 进入 CarPlay 的 WE/V72 备份，或你亲自确认能接入的其他备份。不要回滚到 WD/V71。
'''
txt = DESK / '安装必看.txt'
txt.write_bytes(readme.encode('utf-8-sig'))
zp = DESK / 'CarPlay_Ultra_WF_V73.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname=dst.name)
    z.write(txt, arcname=txt.name)
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039WF.vbf', '安装必看.txt']
    assert z.testzip() is None
    assert hashlib.sha256(z.read('31667039WF.vbf')).hexdigest() == sha(dst)
    z.extract('31667039WF.vbf', B / 'zip_extracted')
verify(dst, 'desktop_final')
verify(B / 'zip_extracted' / '31667039WF.vbf', 'from_desktop_zip')

result = {
    'tag': 'WF', 'version': 73, 'base': 'VU/V62 native DiPO plus existing WE cold/hold and WD fixed-black cards',
    'changed_core_files': sorted(changed),
    'native_handshake_carplay_c_sha256': sha(REPO / 'core' / 'carplay.c'),
    'exe_sha256': sha(exe), 'exe_size': exe.stat().st_size,
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'offline_verified': ['wecold', 'wecold 960x720 ARM aside fixed-black pixels', 'wecold night fixed-black pixels',
                         'wecold plain-map negative pixels', 'wehold', 'keyfix', 'host exact scaler and 4 negative fixtures',
                         'VBF raw/desktop/ZIP unpack byte comparison'],
    'real_car_verified': False,
}
(R / 'wf_v73_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_WF_V73_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
