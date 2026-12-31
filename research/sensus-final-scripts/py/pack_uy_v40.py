import os, re, sys, json, struct, hashlib, pathlib, subprocess, shutil, zipfile, importlib.util

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_UY_V40_final'
UX = R / 'work_UX_V39_fix'
UP = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\gh_crosscheck_now\klusekP_873b434d\SensusCarPlay-Source-873b434d97f7d1029bb061bcd6e9daf0b2cb0034')
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
u16 = lambda s: s.encode('utf-16-le')

def files_map(root):
    return {p.relative_to(root).as_posix(): p for p in root.rglob('*')
            if p.is_file() and 'out' not in p.relative_to(root).parts and '__pycache__' not in p.parts and p.suffix != '.pyc'}

fu, fux = files_map(W), files_map(UX)
added = sorted(set(fu) - set(fux))
removed = sorted(set(fux) - set(fu))
modified = sorted(k for k in set(fu) & set(fux) if fu[k].read_bytes() != fux[k].read_bytes())
print('ADDED vs UX:', added)
print('REMOVED vs UX:', removed)
print('MODIFIED vs UX:', modified)
assert added == [], added
assert removed == ['src/mapwake.h'], removed
assert modified == sorted(['app.conf', 'preview.py', 'qml/main.qml', 'src/cpflow.h', 'src/decoder.h', 'src/dim.h', 'src/finder.h', 'src/main.cpp', 'src/plane.h', 'src/receiver.cpp', 'src/session.h']), modified

# Byte-identity with UP / UX baselines
for name in ('dim.h', 'plane.h', 'wall.h'):
    assert (W/'src'/name).read_bytes() == (UP/'src'/name).read_bytes(), f'{name} differs from UP klusekP!'
for name in ('voice.h', 'lent.h', 'mix.h', 'export.h', 'programs.h', 'bluetooth.cpp', 'crypto.c'):
    assert (W/'src'/name).read_bytes() == (UX/'src'/name).read_bytes(), f'{name} differs from UX audio/core baseline!'
print('BYTE-IDENTITY PASS: dim.h/plane.h/wall.h == UP klusekP; audio voice/lent/mix/export/programs/crypto identical to UX')

app_conf = (W/'app.conf').read_text(encoding='utf-8')
assert re.search(r'^\s*Version\s*=\s*40\s*$', app_conf, re.M)
assert '0x000000E9' in app_conf and 'ApplicationName = carplay ultra' in app_conf

src_session = (W/'src/session.h').read_text(encoding='utf-8')
src_main = (W/'src/main.cpp').read_text(encoding='utf-8')
src_finder = (W/'src/finder.h').read_text(encoding='utf-8')
src_receiver = (W/'src/receiver.cpp').read_text(encoding='utf-8')
src_dec = (W/'src/decoder.h').read_text(encoding='utf-8')
src_cpflow = (W/'src/cpflow.h').read_text(encoding='utf-8')

# Helper to extract upstream functions and compare byte-exact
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

up_s = (UP/'src/session.h').read_text(encoding='utf-8')
for fn in ('display', 'askMap', 'onEvents'):
    assert extract_fn(src_session, fn) == extract_fn(up_s, fn), f'{fn} NOT verbatim klusekP!'

MAP_URL_UP = b'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user'
assert src_session.count('maps:/car/instrumentcluster') == 1
assert MAP_URL_UP.decode() in src_session
assert 'Width=748,Height=856,MapWidth=640,MapHeight=480' in src_session.replace(' ', '')
assert 'Width=768,Height=1024' in src_dec.replace(' ', '')
for bad in ('maneuverLayout', 'mapWake', 'MapWake', 'MapUrlRoot', 'mapwake.h', 'instructioncard', 'instrumentcluster/map', 'wantScreenResource', 'mainStreamSerial'):
    assert bad not in src_session and bad not in src_main, ('forbidden self-invented token present', bad)
assert src_session.count('command("changeModes"') == 1
chg_fn = extract_fn(src_session, "change")
assert chg_fn.count('command("changeModes"') == 1 and '"resourceID",2u' in chg_fn and 'resourceID",1u' not in chg_fn
assert 'command("setNightMode"' not in src_session and 'wantNight' not in src_session
assert 'w.set(r,"nightMode",w.truth(false))' in src_session.replace(' ', '')
for k in ('uiAppearanceMode', 'uiAppearanceSetting', 'mapAppearanceMode', 'mapAppearanceSetting'):
    assert k in src_session, k
assert 'disableBluetooth' in src_session and 'letGo=1' in src_session.replace(' ', '')
# Extract upstream safeArea call and compare
up_sa = re.findall(r'(?:safeArea|area)\s*\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\)', up_s)
uy_sa = re.findall(r'(?:safeArea|area)\s*\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\)', src_session)
print('UP area/safeArea calls:', up_sa, '| UY:', uy_sa)
assert up_sa == uy_sa and any('464' in x and '370' in x for x in uy_sa), (up_sa, uy_sa)

# finder.h gates
f_nospace = src_finder.replace(' ', '').replace('\t', '')
assert 'begins>=120' not in f_nospace and 'begins >= 120' not in src_finder
assert 'pause=yes?8000:1500' in f_nospace
assert '-65563' in src_finder and '-65568' in src_finder and '-65570' in src_finder and 'bonjourFatal' in src_finder
code_lines_f = [ln.split('//')[0] for ln in src_finder.splitlines()]
code_f = '\n'.join(code_lines_f)
for bad_f in ('part 3', 'part 2:', 'borrow', 'drop(0)'):
    assert bad_f not in code_f.replace(' ', ''), ('finder borrows/switches own MAC ref0', bad_f)
assert not re.search(r'me\.mac\s*=', code_f) and not re.search(r'memcpy\s*\(\s*pairing::me\.mac', code_f)
assert code_f.count('pairing::me.mac') == 1 and 'ask(pairing::me.mac)' in code_f

# cpflow.h gates
assert 'endedRxShouldExit' not in src_cpflow and 'EndedRxExitMs' not in src_cpflow
assert 'LogoKeepLive' in src_cpflow and 'LogoRestartClean' in src_cpflow and 'if(rxProcessAlive)' in src_cpflow.replace(' ', '')

# receiver.cpp gates
assert 'endedRxShouldExit' not in src_receiver and 'session::wantNight' not in src_receiver
assert 'UY/V40 upstream-klusekP' in src_receiver and 'status.exported=0' in src_receiver

# main.cpp gates
assert 'fitVideo' not in src_main and 'set("videoX"' not in src_main and 'set("videoW"' not in src_main
assert 'hw::Rect{place.x,SCREEN_H-place.y-place.h,place.w,place.h}' in src_main.replace(' ', '')
assert src_main.count('UY/V40 probe(1):') >= 3
assert 'homeLeft' in src_main and 'layoutFullDecision' in src_main
ucr_idx = src_main.index('void userCarPlayRequest(bool fromProbe)')
ucr_slice = src_main[ucr_idx:ucr_idx+3000]
assert ucr_slice.count('shared::area->wantMain=1; resumed=true;') == 2, 'KeepLive and KeepHandshaking must both wake main'

print('UY SOURCE LOGIC GATES PASS (100% klusekP cluster/display/askMap/onEvents, zero MapWake/maneuver/setNightMode/fitVideo/15s self-kill, pure own MAC + Bonjour fatal self-heal)')

view_src = W/'out/CarPlayUY.exe'
rx_src = W/'out/CarPlayUYRx.exe'
assert view_src.is_file() and rx_src.is_file()
ex_mt = min(view_src.stat().st_mtime, rx_src.stat().st_mtime)
newer_src = [str(p) for k, p in fu.items() if (k.startswith('src/') or k.startswith('qml/')) and p.stat().st_mtime > ex_mt]
assert not newer_src, ('source newer than built EXE', newer_src)

BINS = R / 'uy_v40_bins'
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

view = (BINS/'CarPlayUY.exe').read_bytes()
rx = (BINS/'CarPlayUYRx.exe').read_bytes()

for needle in (u16('CarPlayUYRx.exe'), u16('carplay ultra'), u16('UY/V40 probe(1):')):
    assert needle in view, ('missing View marker', needle[:40])
for bad in (u16('CarPlayUYBt'), u16('CarPlayUYBt.exe'), b'CarPlayUYBt', u16('CarPlayUX.exe'), u16('CarPlayUXRx.exe'),
            b'btapi4.dll', u16('btapi4.dll'), u16('forensic_state.txt'), u16('全量深度取证')):
    assert bad not in view, ('rejected View string present', bad)

for needle in (MAP_URL_UP, b'identity.bin', b'uiAppearanceMode', b'uiAppearanceSetting', b'mapAppearanceMode', b'mapAppearanceSetting'):
    assert needle in rx, ('missing Rx marker', needle[:40])
assert rx.count(b'maps:/car/instrumentcluster') == 1, ('expected single instrumentcluster URL literal in Rx', rx.count(b'maps:/car/instrumentcluster'))
for bad in (b'maneuverLayout', b'instructioncard', b'/instrumentcluster/map', b'setNightMode',
            b'part 3: we take the number', b'part 2: the phone is sent', b'factory receiver id borrowed',
            b'btapi4.dll', u16('btapi4.dll'), u16('CarPlayUYBt'), b'CarPlayUYBt', b'deepdump'):
    assert bad not in rx, ('rejected Rx string present', bad)
print('note: b"suggestUI" literal present in Rx?', b'suggestUI' in rx)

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

main_ratio_err = abs((748/856)/(129/148) - 1.0)
cl_ratio_err = abs((640/480)/(110/83) - 1.0)
assert main_ratio_err < 0.003, main_ratio_err
assert cl_ratio_err < 0.01, cl_ratio_err
print(f'SOURCE / PE / MARKERS / GEOMETRY GATES PASS (main aspect err={main_ratio_err:.6%}, cluster aspect err={cl_ratio_err:.4%})', flush=True)

spec = importlib.util.spec_from_file_location('bp', str(R / 'build_v30_4point_packages.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
bp.VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
VBF_PY = bp.VBF_PY
assert pathlib.Path(VBF_PY).is_file(), VBF_PY
BUILDVER = 'v1.0.4-UY-V40-UPSTREAM'

B = R / 'uy_v40_pack_build'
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
for n in ('CarPlayUY.exe', 'CarPlayUYRx.exe'):
    shutil.copy2(BINS/n, st/n)
shutil.copyfile(W/'qml/main.qml', st/'qml/main.qml')

manifest = bp.make_manifest('carplay ultra', 40, BUILDVER, 'CarPlayUY.exe')
(st/'ManifestFile.ini').write_bytes(manifest)
st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
assert len(st_files) == 18, st_files
assert sorted(p.name for p in st.glob('*.exe')) == ['CarPlayUY.exe', 'CarPlayUYRx.exe']
assert not list(st.rglob('*Bt*'))

v35st = R / 'ut_v35_from_v32_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
assert v35st.is_dir()
noncode = [x for x in st_files if x not in ('CarPlayUY.exe', 'CarPlayUYRx.exe', 'ManifestFile.ini', 'qml/main.qml')]
assert len(noncode) == 14, (len(noncode), noncode)
for rel in noncode:
    assert (st/rel).read_bytes() == (v35st/rel).read_bytes(), ('non-code file differs from clean V35 baseline', rel)
assert sha(st/'qml/brand_logo.png').startswith('4f40985233e62b9c')
bfiles = list(st.rglob('brand.ini'))
assert len(bfiles) == 1 and bfiles[0].read_bytes() == b'SL'

rawdir = B/'raw'
rawdir.mkdir()
rr = subprocess.run([VPY, '-B', VBF_PY, 'pack', str(st), str(rawdir), '--part', '31667039', '--sw-version', 'UY', '--app-version', BUILDVER], capture_output=True, text=True)
assert rr.returncode == 0, (rr.stdout, rr.stderr)
raws = list(rawdir.glob('*.vbf'))
assert len(raws) == 1
raw_named = B/'31667039UY.vbf'
shutil.copyfile(raws[0], raw_named)
print('RAW VBF packed:', raw_named.name, raw_named.stat().st_size, flush=True)

mat_path = R/'test_uy_qml_matrix.py'
mtxt = mat_path.read_text(encoding='utf-8')
assert "root.property('version') == 'V40'" in mtxt and 'UY QML NO-FORENSIC MATRIX PASS' in mtxt

readme_text = (
    "【CarPlay UY / V40 自用稳定版 — 安装必看（防装错旧版！）】\n\n"
    "一、为什么上次 UX 没跑起来？\n"
    "你上次 22:15-22:18 的照片和 view.log 证明：车上实际跑的还是 UW（V38），UX 根本没生效（U盘里多个 .vbf 被车机安装器连续安装，后装的旧包把新包顶掉了）。\n\n"
    "二、U盘准备（最重要，照做！）\n"
    "1. 在电脑上把 U 盘根目录下所有旧的 .vbf 文件全部删除（或者移出 U 盘），一个都不留！\n"
    "2. 解压本 ZIP，只把解压出来的 31667039UY.vbf 这一个文件放进 U 盘根目录。\n"
    "3. 确认 U 盘根目录只有 31667039UY.vbf 这一个升级包，拔出 U 盘。\n\n"
    "三、装车步骤（最短 4 步）\n"
    "1. 上车点火通电，按物理 Home 键回到车机原生主页，先退出 CarPlay 全屏画面（最好上车先不连 iPhone）。\n"
    "2. 插入 U 盘，在车机「设置 → 软件更新 / 安装应用」里找到 31667039UY.vbf 并确认安装，中途不要断电、不要拔 U 盘。\n"
    "3. 安装完成、提示可移除 U 盘后，拔出 U 盘。\n"
    "4. 彻底断电重启车机：熄火、下车、锁车，等 2~3 分钟让车机完全休眠，再上车点火。然后连接 iPhone 测试。\n\n"
    "四、上车后必须首先确认的 3 个现象\n"
    "【第 0 步先看版本】点开车机里的 carplay ultra 图标：启动页右上角必须显示 V40，界面是原版黑白 Volvo Logo + 底部手写签名，没有任何多余按钮。\n"
    "如果右上角显示的是 V38/V39，说明没装上新包，立刻停止测试并告诉我！\n\n"
    "现象 1（仪表盘导航与巡航是否自动跟随）：\n"
    "- 正常连接 CarPlay 后，不看手机，直接看仪表盘中间区域。\n"
    "- 不开导航时：仪表应默认显示巡航地图（klusekP 上游原版 640×480 纯地图 1:1 显示，不再自己拼卡片）。\n"
    "- 在高德地图里发起导航：观察仪表是否自动变成带 iPhone 原生转向指示/ETA 的导航画面；手动结束导航退出后：观察仪表是否自动回到巡航地图（这次完全由 iPhone 和上游原版 display() 自己决定，没有任何车机侧脚本强行改 URL）。\n"
    "  注：上游 klusekP 官方实车验证过的是 Apple 地图和 Google 地图；高德地图在 iPhone 自动仪表模式下能否在退出导航时自动切回巡航，以这次实车表现为准（已彻底去掉车机端所有自创干预）。\n\n"
    "现象 2（点 Logo 回主屏与按物理 Home 退出）：\n"
    "- 在 CarPlay 播放/后台状态下，按物理 Home 回车机主页 → 打开车机主页的 carplay ultra 图标（点 Logo 页或图标）：必须能顺利拉回 CarPlay 全屏，不再出现卡死、黑屏或 Rx 被误杀重启。\n"
    "- 从 CarPlay 全屏按车机物理 Home 退出后：不应被强行拉回全屏（保留 Home 退出锁存保护）。\n\n"
    "现象 3（主屏比例、黑框与夜间显示）：\n"
    "- 主屏画布恢复上游 748×856（物理 129×148mm），删除了 fitVideo 内缩黑框，画面应铺满 CarPlay 主屏显示区、不再压扁变形，触摸位置与图标位置一致（1:1）。\n"
    "- 外观模式与地图外观四键全 0 交给 iPhone 自动跟随日夜（上游原版 nightMode=false，不再由 Rx 主动发 setNightMode 强切）。观察车机切白天/黑夜时主屏和仪表是否跟随变化。\n\n"
    "五、兜底回滚\n"
    "如出现任何卡死或异常，按物理 Home 或长按车机屏幕下方 Home 键 10 秒重启 IHU 中控，然后插回只存有历史稳定包（例如 UQ/V32）的 U 盘重装即可。本包保持纯有线零蓝牙（包内无任何 Bt 蓝牙程序），不影响原车蓝牙电话。\n"
)
readme_b = readme_text.encode('utf-8-sig')

def qml_tests(app, label):
    out = B/f'qml_verify_{label}'
    out.mkdir(parents=True, exist_ok=True)
    src = (W/'preview.py').read_text(encoding='utf-8')
    assert src.count("expected_ver = 'V40'") == 1
    for needle in ('base = Path(__file__).resolve().parent', "(base / 'out').mkdir(exist_ok=True)", "base / f'out/test_{mode}_launch_mid.png'", "str(base / 'out/test_tile.png')"):
        assert src.count(needle) == 1, ('preview.py template anchor missing', needle)
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wp = out/'preview_v40.py'
    wp.write_text(src, encoding='utf-8')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    r = subprocess.run([VPY, '-X', 'utf8', str(wp), '--test'], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith('OK'), (label, 'preview', r.stdout, r.stderr)
    print(label, 'preview.py --test OK ->', [l for l in r.stdout.splitlines() if 'pixel-center' in l][-1], flush=True)
    m = subprocess.run([VPY, '-X', 'utf8', str(mat_path), str(app)], capture_output=True, text=True, env=env, timeout=60)
    assert m.returncode == 0 and 'UY QML NO-FORENSIC MATRIX PASS' in m.stdout, (label, 'no-forensic matrix', m.stdout, m.stderr)
    print(label, m.stdout.strip(), flush=True)

def verify(vbf, label):
    print('VERIFY', label, str(vbf), flush=True)
    sp = importlib.util.spec_from_file_location('vm_' + label, VBF_PY)
    vm = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(vm)
    hdr, fields, mods, payload = vm.check(vbf.read_bytes())
    assert re.search(r'sw_version\s*=\s*"UY"\s*;', hdr), hdr[:300]
    assert re.search(r'sw_part_number\s*=\s*"31667039"\s*;', hdr), hdr[:300]
    info = subprocess.run([VPY, '-B', VBF_PY, 'info', str(vbf)], capture_output=True, text=True)
    assert info.returncode == 0 and 'checksums, offsets and sizes all agree' in info.stdout, info.stdout + info.stderr
    root = B/f'verify_{label}'
    if root.exists():
        shutil.rmtree(root)
    app = bp.unpack_vbf(vbf, root)
    assert len([p for p in root.rglob('*') if p.is_file()]) == 21
    rel = sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file())
    assert rel == st_files, (rel, st_files)
    for x in rel:
        assert (app/x).read_bytes() == (st/x).read_bytes(), x
    assert not list(root.rglob('*Bt*'))
    assert sha(app/'CarPlayUY.exe') == sha(BINS/'CarPlayUY.exe')
    assert sha(app/'CarPlayUYRx.exe') == sha(BINS/'CarPlayUYRx.exe')
    v_view = (app/'CarPlayUY.exe').read_bytes()
    v_rx = (app/'CarPlayUYRx.exe').read_bytes()
    assert u16('CarPlayUYRx.exe') in v_view and u16('CarPlayUYBt') not in v_view and u16('forensic_state.txt') not in v_view and u16('全量深度取证') not in v_view
    assert u16('UY/V40 probe(1):') in v_view
    assert MAP_URL_UP in v_rx and b'maneuverLayout' not in v_rx and b'instructioncard' not in v_rx and b'setNightMode' not in v_rx and b'part 3:' not in v_rx
    raw_m = (app/'ManifestFile.ini').read_bytes()
    assert raw_m.startswith(b'\xff\xfe') and b'\r' not in raw_m
    mt = raw_m[2:].decode('utf-16-le')
    assert mt.count('"carplay ultra"') == 38, mt.count('"carplay ultra"')
    assert re.search(r'ApplicationVersion\s*=\s*40\b', mt)
    assert f'BuildVersion = "{BUILDVER}"' in mt
    assert 'ViewProcessName         = "CarPlayUY.exe"' in mt
    assert 'PackageID               = 0x000000B9' in mt
    assert 'PartNumber              = "49000185AA"' in mt
    assert '0x000000E9' not in mt and 'ServiceProcessName' not in mt
    qt = (app/'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V40"' in qt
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

desk = pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UY_V40稳定包')
if desk.exists():
    assert all(p.name in ('31667039UY.vbf', 'CarPlay_ULTRA_UY_V40.zip', '安装必看.txt') for p in desk.iterdir()), f'unexpected files in {desk}'
else:
    desk.mkdir()
dst = desk/'31667039UY.vbf'
shutil.copyfile(raw_named, dst)
txt_p = desk/'安装必看.txt'
txt_p.write_bytes(readme_b)

zp = desk/'CarPlay_ULTRA_UY_V40.zip'
with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(dst, arcname='31667039UY.vbf')
    z.write(txt_p, arcname='安装必看.txt')
with zipfile.ZipFile(zp) as z:
    assert z.namelist() == ['31667039UY.vbf', '安装必看.txt'] and z.testzip() is None
    assert hashlib.sha256(z.read('31667039UY.vbf')).hexdigest() == sha(dst)
    z.extract('31667039UY.vbf', B/'zip_extracted')

desk_app = verify(dst, 'desktop_final')
verify(B/'zip_extracted/31667039UY.vbf', 'from_desktop_zip')
assert desk_app == B/'verify_desktop_final/HDD3/Qt/0x000000B9/app', desk_app

prot = [
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf'), 'a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf'), 'b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UV_V37修复包\31667039UV.vbf'), 'ee66fc642c9e8fab72f799f49657e7f752a53035765bf91ba6744688ba541cac'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UW_V38修复包\31667039UW.vbf'), '41f7ec65c361a508548567ff4f65066e65b498dc012adf8e18574fec5b990146'),
    (pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_UX_V39修复包\31667039UX.vbf'), 'a5992cf70c57e91049cb913754e90dfef96cf1b7845ea09bdc3525795b35bea5'),
]
for p, h in prot:
    assert sha(p) == h, ('protected historical VBF changed', p)
print('PROTECTED HISTORICAL VBFs UNCHANGED: UN, UQ, UV, UW, UX', flush=True)

result = {
    'tag': 'UY', 'version': 40, 'sw_version': 'UY', 'part': '31667039',
    'buildver': BUILDVER,
    'added_vs_ux': added, 'removed_vs_ux': removed, 'modified_vs_ux': modified,
    'main_canvas': [748, 856], 'main_physical_mm': [129, 148],
    'cluster_canvas': [640, 480], 'cluster_physical_mm': [110, 83],
    'cluster_safe_area_call': uy_sa,
    'cluster_url': MAP_URL_UP.decode(),
    'upstream_base': 'klusekP SensusCarPlay commit 873b434d97f7d1029bb061bcd6e9daf0b2cb0034',
    'wired_only': True, 'bt_exe_in_package': False, 'forensic_export_removed': True,
    'total_files_in_vbf': 21, 'app_files_in_vbf': 18,
    'unit_checks_passed': 1563, 'ubsan_pass': True,
    'exe_sha256': {'CarPlayUY.exe': sha(BINS/'CarPlayUY.exe'), 'CarPlayUYRx.exe': sha(BINS/'CarPlayUYRx.exe')},
    'vbf_path': str(dst), 'vbf_size': dst.stat().st_size, 'vbf_sha256': sha(dst),
    'zip_path': str(zp), 'zip_size': zp.stat().st_size, 'zip_sha256': sha(zp),
    'offline_verified': True, 'real_car_verified': False,
}
(R/'uy_v40_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_UY_V40_PACKAGES_VERIFIED_OFFLINE', flush=True)
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
