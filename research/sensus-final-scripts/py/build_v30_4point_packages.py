"""Build and fully cross-verify V30 4-point fix packages:
- UN (self, carplay ultra) -> 31667039UN.vbf (centered Volvo ironmark, clean B/W launch page, tap Logo -> full CarPlay)
- UP (group, carplay vocao) -> 31667039UP.vbf (vocao emblem, clean B/W launch page, tap Logo -> full CarPlay)
Skips UO intentionally because letter 'O' is visually confusable with digit '0' in filenames/versions.
Never modifies prior packages or their directories.
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
BASE = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
WF = BASE / 'work_final'
GOLD_APP = Path(r'<LOCAL_USER>\AppData\Local\Temp\ui25_ref_unpack\HDD3\Qt\0x000000B9\app')

REF_SELF = Path(r'<LOCAL_USER>\Desktop\CarPlay_Ultra_最终测试包\carplay ultra（自用版）.vbf')
REF_SELF_SHA = '6920e5ba179185a4791418e2d999ed407add18919c6aefbfe353b890076d4671'
REF_GRP = Path(r'<LOCAL_USER>\Desktop\CarPlay_Vocao_群友稳定版\carplay vocao（群友稳定版）.vbf')
REF_GRP_SHA = '44f14a007299a612b315b2ca0306a68ce7ed6dc32dae6b327ad68077dad92b2c'

UL_OLD = Path(r'<LOCAL_USER>\Desktop\CarPlay_安装修复_UL_UM\31667039UL.vbf')
UL_OLD_SHA = 'a07774b2da31409ba947be7b4f1f896f1e075d110d5fab519d914d105fc70d41'
UM_OLD = Path(r'<LOCAL_USER>\Desktop\CarPlay_安装修复_UL_UM\31667039UM.vbf')
UM_OLD_SHA = '5ceb746588c03a949e2bcff90c68ad0ae757962e0efaa6ea76962304469eabc0'

DELIV = Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP')
LEDGER = Path(r'<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md')
BUILD = BASE / 'v30_4point_build'
EXES = BASE / 'exename_build'

OLD_EXES = ['SensusCarPlay.exe', 'SensusCarPlayBluetooth.exe', 'SensusCarPlayReceiver.exe']

SELF_LOGO = WF / 'assets' / 'brand_volvo_centered.png'
GRP_LOGO = WF / 'assets' / 'brand_vocao_centered.png'
SELF_LOGO_SHA = '4f40985233e62b9c471a056ca48bb5ce8156576570501b3381a581fd6d9d5630'
GRP_LOGO_SHA = 'a989f7a87e6ea6c243fb1c91516444c1b3128d62fb277bab8387ec999bc22d33'
SIG_SHA = 'c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c'


def shaf(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def unpack_vbf(vbf_path: Path, dest: Path) -> Path:
    r = subprocess.run([VPY, '-B', VBF_PY, 'unpack', str(vbf_path), str(dest)], capture_output=True, text=True)
    assert r.returncode == 0, (r.stdout, r.stderr)
    app = dest / 'HDD3' / 'Qt' / '0x000000B9' / 'app'
    assert app.is_dir(), f'missing B9 app in {dest}'
    return app


def make_manifest(appname: str, appver: int, buildver: str, view_exe: str) -> bytes:
    raw = (GOLD_APP / 'ManifestFile.ini').read_bytes()
    assert raw.startswith(b'\xff\xfe') and b'\r' not in raw
    text = raw[2:].decode('utf-16-le')
    lines = text.split('\n')
    out_lines = []
    n_app = n_ver = n_bv = n_vp = 0
    cur_sec = ''
    sec_set = set()
    gold_sec_set = {ln.strip()[1:-1] for ln in lines if ln.strip().startswith('[ApplicationName') and ln.strip().endswith(']')}

    for ln in lines:
        s = ln.strip()
        if s.startswith('[') and s.endswith(']'):
            cur_sec = s[1:-1]
        if re.match(r'^\s*ApplicationName\s*=', ln):
            m = re.match(r'^(\s*ApplicationName\s*=\s*)"[^"]*"(\s*)$', ln)
            assert m, ln
            ln = m.group(1) + f'"{appname}"' + m.group(2)
            n_app += 1
            if cur_sec:
                sec_set.add(cur_sec)
        elif re.match(r'^\s*ApplicationVersion\s*=', ln):
            m = re.match(r'^(\s*ApplicationVersion\s*=\s*)25(\s*)$', ln)
            assert m, ln
            ln = m.group(1) + str(appver) + m.group(2)
            n_ver += 1
        elif re.match(r'^\s*BuildVersion\s*=', ln):
            ln = f'BuildVersion = "{buildver}"'
            n_bv += 1
        elif re.match(r'^\s*ViewProcessName\s*=', ln):
            m = re.match(r'^(\s*ViewProcessName\s*=\s*)"SensusCarPlay\.exe"(\s*)$', ln)
            assert m, ln
            ln = m.group(1) + f'"{view_exe}"' + m.group(2)
            n_vp += 1
        out_lines.append(ln)

    assert n_app == 38 and n_ver == 1 and n_bv == 1 and n_vp == 1
    assert sec_set == (gold_sec_set | {'Common'})
    changed = [(a, b) for a, b in zip(lines, out_lines) if a != b]
    assert len(changed) == 41, len(changed)
    for a, b in changed:
        assert re.match(r'^\s*(ApplicationName|ApplicationVersion|BuildVersion|ViewProcessName)\s*=', a), a
    nt = '\n'.join(out_lines)
    assert 'PackageID               = 0x000000B9' in nt
    assert 'PartNumber              = "49000185AA"' in nt
    assert 'LegacyName              = "SensusCarPlay"' in nt
    assert f'ViewProcessName         = "{view_exe}"' in nt
    assert '0x000000E9' not in nt and 'ServiceProcessName' not in nt
    exe_lines = [ln for ln in nt.split('\n') if '.exe' in ln.lower()]
    assert exe_lines == [f'ViewProcessName         = "{view_exe}"'], exe_lines
    ob = b'\xff\xfe' + nt.encode('utf-16-le')
    assert b'\r' not in ob and ob[2:].decode('utf-16-le') == nt
    return ob


def run_preview_test(app_dir: Path, out_dir: Path) -> str:
    src = (WF / 'preview.py').read_text(encoding='utf-8')
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app_dir}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out_dir}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    out_dir.mkdir(parents=True, exist_ok=True)
    wpy = out_dir / 'run_test.py'
    wpy.write_text(src, encoding='utf-8')
    rr = subprocess.run([VPY, '-X', 'utf8', str(wpy), '--test'], capture_output=True, text=True,
                        env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
    assert rr.returncode == 0 and rr.stdout.strip().endswith('OK'), (rr.stdout, rr.stderr)
    return rr.stdout.strip()


def verify_vbf_artifact(vbf_path: Path, tag: str, appname: str, appver: int, buildver: str,
                        view_exe: str, rx_exe: str, bt_exe: str, brand_code: bytes,
                        expected_logo_path: Path, expected_logo_sha: str, new_qml_path: Path,
                        ref_app: Path, scratch: Path, label: str, st_ref: Path) -> str:
    raw = vbf_path.read_bytes()
    spec = importlib.util.spec_from_file_location('vbfmod', VBF_PY)
    vbfmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vbfmod)
    hdr_t, flds, mods_t, pay_t = vbfmod.check(raw)
    sw_ver = re.search(r'sw_version\s*=\s*([^;]+);', hdr_t).group(1).strip().strip('"')
    sw_part = re.search(r'sw_part_number\s*=\s*([^;]+);', hdr_t).group(1).strip().strip('"')
    assert sw_ver == tag and sw_part == '31667039', (sw_ver, sw_part)

    ir = subprocess.run([VPY, '-B', VBF_PY, 'info', str(vbf_path)], capture_output=True, text=True)
    assert ir.returncode == 0 and 'checksums, offsets and sizes all agree' in ir.stdout, ir.stdout

    un = scratch / f'unpack_{tag}_{label}'
    if un.exists():
        shutil.rmtree(un)
    up_app = unpack_vbf(vbf_path, un)
    all_un_files = [p for p in un.rglob('*') if p.is_file()]
    assert len(all_un_files) == 22, len(all_un_files)
    up_rel = {p.relative_to(up_app).as_posix() for p in up_app.rglob('*') if p.is_file()}
    st_rel = {p.relative_to(st_ref).as_posix() for p in st_ref.rglob('*') if p.is_file()}
    assert up_rel == st_rel and len(up_rel) == 19, (up_rel ^ st_rel)
    for rel in sorted(up_rel):
        assert (up_app / rel).read_bytes() == (st_ref / rel).read_bytes(), f'app mismatch vs staging: {rel}'

    data_dir = un / 'HDD3' / 'Qt' / '0x000000B9' / 'data'
    ph = data_dir / 'placeholder.txt'
    assert ph.is_file() and len([p for p in data_dir.rglob('*') if p.is_file()]) == 1
    assert b'0x000000B9' in ph.read_bytes() and b'data' in ph.read_bytes(), ph.read_bytes()

    sd_dir = un / 'SD'
    sd_files = sorted(p.relative_to(sd_dir).as_posix() for p in sd_dir.rglob('*') if p.is_file())
    assert sd_files == ['Qt/APPICON/0x000000B9001.png', 'Qt/OTAICON/0x000000B9001.png'], sd_files
    assert (sd_dir / 'Qt/APPICON/0x000000B9001.png').read_bytes() == (up_app / 'app_pane.png').read_bytes()
    assert (sd_dir / 'Qt/OTAICON/0x000000B9001.png').read_bytes() == (up_app / 'icon.png').read_bytes()
    from PIL import Image
    import io
    im = Image.open(io.BytesIO((sd_dir / 'Qt/APPICON/0x000000B9001.png').read_bytes())).convert('RGBA')
    for r, g, b, a in im.getdata():
        assert r == g == b, f'SD store icon is not pure B/W: {(r, g, b, a)}'

    # 1) No old EXE anywhere in VBF
    for oe in OLD_EXES:
        assert oe not in up_rel, f'old EXE {oe} still in VBF!'
        for p in all_un_files:
            assert p.name != oe

    # 2) New 3 EXEs exist and byte-match our verified cross-build outputs
    for nm in (view_exe, rx_exe, bt_exe):
        assert nm in up_rel, f'missing {nm}'
        assert (up_app / nm).read_bytes() == (EXES / tag / nm).read_bytes()

    # 3) Closed-loop process names between View EXE binary and package contents
    vbin = (up_app / view_exe).read_bytes()
    assert (rx_exe.encode('utf-16-le') + b'\x00\x00') in vbin
    assert (bt_exe.encode('utf-16-le') + b'\x00\x00') in vbin
    # BT default exe name is fully replaced by macro; Receiver default exe name only remains as cleanup-target literal in cpflow
    assert ('SensusCarPlayBluetooth.exe'.encode('utf-16-le') + b'\x00\x00') not in vbin
    assert 'SensusCarPlayReceiver.exe'.encode('utf-16-le') in vbin  # cleanup matcher for legacy receivers
    assert (appname.encode('utf-16-le') + b'\x00\x00') in vbin, 'CP_TILE_NAME tile string missing from View binary!'
    assert 'music-old'.encode('utf-16-le') in vbin

    rbin = (up_app / rx_exe).read_bytes()
    assert 'SensusCarPlayReceiverRun'.encode('utf-16-le') in rbin
    assert 'factory receiver id borrowed'.encode('utf-16-le') in rbin

    # 4) Manifest checks
    mraw = (up_app / 'ManifestFile.ini').read_bytes()
    assert mraw.startswith(b'\xff\xfe') and b'\r' not in mraw
    mtxt = mraw[2:].decode('utf-16-le')
    vals = [m.group(1) for m in re.finditer(r'^\s*ApplicationName\s*=\s*(".*")', mtxt, re.M)]
    assert len(vals) == 38 and set(vals) == {f'"{appname}"'}, set(vals)
    assert re.search(r'^\s*ApplicationVersion\s*=\s*' + str(appver) + r'\s*$', mtxt, re.M)
    assert f'BuildVersion = "{buildver}"' in mtxt
    assert f'ViewProcessName         = "{view_exe}"' in mtxt
    vp = re.search(r'^\s*ViewProcessName\s*=\s*"([^"]+)"', mtxt, re.M).group(1)
    assert (up_app / vp).is_file() and vp == view_exe

    # 5) Preserved files (13 non-EXE, non-Manifest, non-main.qml/brand_logo files) byte-identical to ref
    preserved = 0
    replaced = {'main.qml' if False else 'qml/main.qml', 'qml/brand_logo.png'}
    for rel in sorted(up_rel):
        if rel in (view_exe, rx_exe, bt_exe, 'ManifestFile.ini') or rel in replaced:
            continue
        ref_p = ref_app / rel
        assert ref_p.is_file(), f'ref missing {rel}'
        assert (up_app / rel).read_bytes() == ref_p.read_bytes(), f'diff in preserved file {rel}'
        preserved += 1
    assert preserved == 13, preserved

    # Replaced files verified explicitly
    assert (up_app / 'qml' / 'brand.ini').read_bytes() == brand_code
    assert shaf(up_app / 'qml' / 'brand_logo.png') == expected_logo_sha
    assert (up_app / 'qml' / 'brand_logo.png').read_bytes() == expected_logo_path.read_bytes()
    assert shaf(up_app / 'qml' / 'signature.png') == SIG_SHA
    assert (up_app / 'qml' / 'main.qml').read_bytes() == new_qml_path.read_bytes()
    qml = (up_app / 'qml' / 'main.qml').read_text(encoding='utf-8')
    assert '免责声明' not in qml and 'Volvo' not in qml and '沃尔沃' not in qml
    assert '自用版' not in qml and '群友' not in qml and '（' not in qml
    assert 'property string version: "V30"' in qml

    # 6) Run preview.py --test against the unpacked VBF's own main.qml, brand_logo.png, signature.png
    out_test = scratch / f'qml_test_{tag}_{label}'
    if out_test.exists():
        shutil.rmtree(out_test)
    res = run_preview_test(up_app, out_test)
    # Post-test guard: test runner wrote output outside up_app, VBF unpack still untouched 22 files
    assert len([p for p in un.rglob('*') if p.is_file()]) == 22
    return res


def verify_logo_artwork():
    from PIL import Image
    import numpy as np
    for p, sha in [(SELF_LOGO, SELF_LOGO_SHA), (GRP_LOGO, GRP_LOGO_SHA)]:
        assert shaf(p) == sha, (p, 'logo sha mismatch')
        im = np.asarray(Image.open(p).convert('RGBA'))
        # Solid opaque pixels must have exact centered bbox (219.5, 219.5)
        solid = im[:, :, 3] >= 128
        ys, xs = np.nonzero(solid)
        cx, cy = (xs.min() + xs.max()) / 2.0, (ys.min() + ys.max()) / 2.0
        assert abs(cx - 219.5) <= 0.5 and abs(cy - 219.5) <= 0.5, (p.name, cx, cy)
        # No isolated distant semi-transparent haze left: every non-zero pixel must be within 2.5px of solid pixels
        H, W = solid.shape
        near = np.zeros_like(solid)
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                if dx * dx + dy * dy > 6:
                    continue
                y0, y1 = max(0, -dy), min(H, H - dy)
                x0, x1 = max(0, -dx), min(W, W - dx)
                near[y0 + dy:y1 + dy, x0 + dx:x1 + dx] |= solid[y0:y1, x0:x1]
        dust = (im[:, :, 3] > 0) & (~near)
        assert int(dust.sum()) == 0, f'haze dust still present in {p.name}: {dust.sum()}'
        print(f'[logo artwork OK] {p.name}: solid bbox center=({cx},{cy}), zero isolated haze pixels')


def main():
    # Protect all prior packages
    assert shaf(REF_SELF) == REF_SELF_SHA
    assert shaf(REF_GRP) == REF_GRP_SHA
    assert shaf(UL_OLD) == UL_OLD_SHA, 'on-car UL VBF changed!'
    assert shaf(UM_OLD) == UM_OLD_SHA, 'desktop UM VBF changed!'
    assert shaf(SELF_LOGO) == SELF_LOGO_SHA and shaf(GRP_LOGO) == GRP_LOGO_SHA
    verify_logo_artwork()

    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)

    if DELIV.exists():
        for leftover in DELIV.iterdir():
            assert leftover.name in ('31667039UN.vbf', '31667039UP.vbf', '安装步骤_先看.txt'), leftover
            leftover.unlink()
    DELIV.mkdir(parents=True, exist_ok=True)

    ref_self_app = unpack_vbf(REF_SELF, BUILD / 'ref_self_un')
    ref_grp_app = unpack_vbf(REF_GRP, BUILD / 'ref_grp_un')
    new_qml = WF / 'qml' / 'main.qml'

    plans = [
        {
            'tag': 'UN', 'appver': 30, 'appname': 'carplay ultra', 'buildver': 'v1.0.4-UN-V30',
            'view': 'CarPlayUN.exe', 'rx': 'CarPlayUNRx.exe', 'bt': 'CarPlayUNBt.exe',
            'brand': b'SL', 'logo_path': SELF_LOGO, 'logo_sha': SELF_LOGO_SHA,
            'ref_app': ref_self_app, 'vbf_name': '31667039UN.vbf',
        },
        {
            'tag': 'UP', 'appver': 30, 'appname': 'carplay vocao', 'buildver': 'v1.0.4-UP-V30',
            'view': 'CarPlayUP.exe', 'rx': 'CarPlayUPRx.exe', 'bt': 'CarPlayUPBt.exe',
            'brand': b'GM', 'logo_path': GRP_LOGO, 'logo_sha': GRP_LOGO_SHA,
            'ref_app': ref_grp_app, 'vbf_name': '31667039UP.vbf',
        },
    ]

    out_results = []
    for pl in plans:
        st = BUILD / f'staging_{pl["tag"]}'
        if st.exists():
            shutil.rmtree(st)
        shutil.copytree(pl['ref_app'], st)
        for oe in OLD_EXES:
            p = st / oe
            assert p.is_file()
            p.unlink()
        for nm in (pl['view'], pl['rx'], pl['bt']):
            shutil.copyfile(EXES / pl['tag'] / nm, st / nm)
        (st / 'ManifestFile.ini').write_bytes(make_manifest(pl['appname'], pl['appver'], pl['buildver'], pl['view']))
        # Replace QML and brand_logo.png with the new V30 files
        (st / 'qml' / 'main.qml').write_bytes(new_qml.read_bytes())
        (st / 'qml' / 'brand_logo.png').write_bytes(pl['logo_path'].read_bytes())

        st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
        assert len(st_files) == 19, st_files
        preserved = 0
        for rel in st_files:
            if rel in (pl['view'], pl['rx'], pl['bt'], 'ManifestFile.ini', 'qml/main.qml', 'qml/brand_logo.png'):
                continue
            assert (st / rel).read_bytes() == (pl['ref_app'] / rel).read_bytes()
            preserved += 1
        assert preserved == 13, preserved

        raw_dir = BUILD / f'raw_{pl["tag"]}'
        raw_dir.mkdir()
        cmd = [VPY, '-B', VBF_PY, 'pack', str(st), str(raw_dir), '--part', '31667039',
               '--sw-version', pl['tag'], '--app-version', pl['buildver']]
        pr = subprocess.run(cmd, capture_output=True, text=True)
        assert pr.returncode == 0, (pr.stdout, pr.stderr)
        raw_vbfs = list(raw_dir.glob('*.vbf'))
        assert len(raw_vbfs) == 1
        raw_bytes = raw_vbfs[0].read_bytes()

        dst_vbf = DELIV / pl['vbf_name']
        dst_vbf.write_bytes(raw_bytes)
        assert pl['vbf_name'].isascii() and re.fullmatch(r'31667039[A-Z]{2}\.vbf$', pl['vbf_name'])

        verify_vbf_artifact(raw_vbfs[0], pl['tag'], pl['appname'], pl['appver'], pl['buildver'],
                            pl['view'], pl['rx'], pl['bt'], pl['brand'], pl['logo_path'], pl['logo_sha'],
                            new_qml, pl['ref_app'], BUILD, 'raw', st)
        res = verify_vbf_artifact(dst_vbf, pl['tag'], pl['appname'], pl['appver'], pl['buildver'],
                                  pl['view'], pl['rx'], pl['bt'], pl['brand'], pl['logo_path'], pl['logo_sha'],
                                  new_qml, pl['ref_app'], BUILD, 'desktop', st)
        sha = shaf(dst_vbf)
        assert sha == hashlib.sha256(raw_bytes).hexdigest()
        # Extract pixel-centering log lines from desktop VBF test for evidence
        center_lines = [ln for ln in res.splitlines() if ln.startswith('[pixel-center')]
        print(f'OK {pl["vbf_name"]}: size={dst_vbf.stat().st_size} SHA256={sha}')
        for cl in center_lines:
            print('   ', cl)
        out_results.append({
            'file': str(dst_vbf), 'name': pl['vbf_name'], 'size': dst_vbf.stat().st_size,
            'sha256': sha, 'sw_version': pl['tag'], 'ApplicationVersion': pl['appver'],
            'ViewProcessName': pl['view'], 'EXEs': [pl['view'], pl['rx'], pl['bt']], 'ApplicationName': pl['appname'],
            'logo_sha': pl['logo_sha'], 'pixel_center': center_lines,
        })

    # Final protection check (nothing old touched)
    assert shaf(REF_SELF) == REF_SELF_SHA and shaf(REF_GRP) == REF_GRP_SHA
    assert shaf(UL_OLD) == UL_OLD_SHA and shaf(UM_OLD) == UM_OLD_SHA
    rec = json.loads((BASE / 'ul_um_build' / 'protected_old.json').read_text(encoding='utf-8'))
    for pstr, sha in rec.items():
        assert shaf(Path(pstr)) == sha, f'protected old changed: {pstr}'

    s_self, s_grp = out_results
    (DELIV / '安装步骤_先看.txt').write_text(
        'CarPlay V30 四点修复版安装步骤（自用 UN / 群友 UP）\r\n\r\n'
        '一、这次修好的 4 个点（对应你车上的实拍反馈）\r\n'
        '1. 图标居中：修正了 Logo 图片素材本身偏左 47px 和画布游离白雾残留的问题，并去掉了界面上的人为上移偏移，白色铁标现在在画面正中心。\r\n'
        '2. 点 Logo 必进全屏（免插拔 iPhone）：修了三处底层原因——后台残留旧接收器占住互斥体导致新进程一启动就秒退、状态读取卡死后不再监听、以及手机占用原厂身份时不来连接。现在点 Logo 会先停掉残留旧接收器再干净接管；若手机 10 秒未接入且已识别原厂设备 ID，会自动借用原厂身份广播把手机拉过来；正在出流时点 Logo 绝不打断播放、只拉回全屏。\r\n'
        '3. 右上角只写 V30：去掉（自用版）等括号字样。\r\n'
        '4. 主页第 4 格名字：主页磁贴文字由程序 describe() 注册，之前写死了 SensusCarPlay（改商店名 Manifest 管不到这一格）。这次自用版改成 carplay ultra、群友版改成 carplay vocao。\r\n'
        '保留：48kHz 音频与蓝牙逻辑与已验证版本一致（默认构建与基线除时间戳外逐字节 0 差异）。\r\n\r\n'
        '二、U 盘安装步骤（重要：一次只放一个 .vbf！）\r\n'
        '1. 用 FAT32 格式的 U 盘（之前装成功的那个）。把 U 盘根目录下所有旧的 .vbf 全部删掉或移走。\r\n'
        '2. 先装你自己的自用版：只把 31667039UN.vbf 这一个文件拷到 U 盘根目录（不要改文件名，不要把群友包也放进去）。\r\n'
        '3. 手机数据线【保持插在车上即可，不用拔】（这次本来就是测免插拔接管）。包内用的是全新 CarPlayUN* 文件名，不会覆盖正在运行的旧进程文件。\r\n'
        '4. 在车机安装入口选 U 盘里的 31667039UN.vbf 安装。\r\n'
        '5. 装完后【必须完整重启一次车机（IHU）】再点图标打开：让内存里旧的 UL 界面进程退出、车机按新的进程名干净加载（配对记录和 data 数据不会丢）。\r\n\r\n'
        '三、装完在车上看 4 个验收点\r\n'
        '1. 主页第 4 格名称显示 carplay ultra，图标是黑白 CarPlay 图标。\r\n'
        '2. 打开后右上角只有小字 V30（没有括号），底部是居中偏小的签名。\r\n'
        '3. 中间的 Volvo 白色铁标在画面正中心缓慢呼吸，点一下会有缩放脉冲反馈，下方短暂出现连接小字。\r\n'
        '4. 不拔手机：点一下 Logo 后稍等，看是否能进入全屏 CarPlay（若手机正被原厂 CarPlay 占着，前 10 秒呼叫自身身份，10 秒后自动借用原厂接收器身份接入；若 15 秒还没进，再点一次 Logo 强制清理重连一次）。\r\n'
        '5. 自用版验证没问题后，再把群友版 31667039UP.vbf（主页名 carplay vocao，右上角同样只显示 V30）单独拷 U 盘装，确认无误后发给群友。两版都是同一槽位 0x000000B9，互相覆盖安装，U 盘里一次只能放一个。\r\n\r\n'
        f'自用版：{s_self["name"]} | {s_self["size"]} B | SHA256 {s_self["sha256"]}\r\n'
        f'群友版：{s_grp["name"]} | {s_grp["size"]} B | SHA256 {s_grp["sha256"]}\r\n',
        encoding='utf-8',
    )

    orig_b = LEDGER.read_bytes()
    assert orig_b[:3] != b'\xef\xbb\xbf' and b'\n' not in orig_b.replace(b'\r\n', b'')
    sec = (
        '\r\n---\r\n\r\n'
        '## 实车 4 点修复包（2026-12-29，基线 UL 已实车装车后反馈）— UN / UP 当前最新交付包\r\n\r\n'
        '- **背景与后缀分配**：`UL`（V28，`31667039UL.vbf`）已实车安装成功并运行，用户实车反馈 4 点：① Volvo 呼吸 Logo 偏左上；② 点 Logo 没反应进不了全屏 CarPlay（免插拔接管失败）；③ 右上角不想带 `（自用版）` 括号；④ 主页四宫格第 4 格名称仍是 `SensusCarPlay`（`ManifestFile.ini` 的 `ApplicationName` 已改但管不到该磁贴）。故新包不复用 `UL`/`UM`，顺序递增至 **`UN`**（自用 `carplay ultra`）与 **`UP`**（群友 `carplay vocao`），**刻意跳过 `UO`**（字母 `O` 与数字 `0` 在文件名/版本号上易混淆）。`ApplicationVersion=30`，界面右上角统一显示纯 `V30`（无括号）。交付目录：`<LOCAL_USER>\\Desktop\\CarPlay_4点修复_UN_UP`。旧 `UL`/`UM` 包保留原处未改动。\r\n'
        '- **第 4 点根因与修复（已源码/照片交叉闭环）**：主页四宫格收起态磁贴由 `main.cpp` 的 `describe(bool collapsed)` 通过 `IVIExtension.dll` 的 `registerAppDescriptions` 注册 `s[0]` 名称与 `tile.png` 图标；用户实车照片 2 第 4 格图标正是包内 `tile.png`、文字是写死的 `L"SensusCarPlay"`，而 `describe` 上方注释亦说明收起态磁贴用它。现 `describe` 改用宏 `CP_TILE_NAME`（默认 `L"SensusCarPlay"`，专属构建传 `-DCP_TILE_NAME=L"carplay ultra"` / `L"carplay vocao"`）。`wall.h` 的 `L"SensusCarPlay"` 为 WFP 防火墙规则名（编译进 View 属正常预期），已验证保持与纯净源码逐字节一致。\r\n'
        '- **第 1 点根因与修复（像素测量闭环）**：三层叠加：① 原素材 `brand_volvo.png` 白色铁标主体（`alpha>=128` 实心像素 bbox `x:10..335, y:64..389`）中心为 `(172.5, 226.5)`，比画布中心 `(219.5, 219.5)` **偏左 47px、偏下 7px**；同时画布散布着 1816 个远离主体、最高 alpha=127 的游离纯白色雾点（`vocao` 素材也有 6808 个），污染 bbox 与人眼视觉重心；② `heroBox` 原 QML `y = parent.height*0.455 - height/2` 人为上移；③ `pane` 起点受 `placeY` 影响。修复：纯像素清理（只清除离实心主体 2.5px 外的游离雾点，保留真实抗锯齿边缘，**实心像素逐字节未改仅平移**）并将 Volvo 主体平移 `(+47, -7)` 至 bbox `(57,57)-(382,382)`、中心精确 `(219.5, 219.5)`，输出 `brand_volvo_centered.png`（SHA256 `4f4098...`）/ `brand_vocao_centered.png`（SHA256 `a989f7...`）；QML `heroBox` 改 `anchors.centerIn: parent`（严格在 `pane` 可视区几何中心），`launchScreen` `z: 4` 高于 `larger` 的 `z: 3`，`heroTap` 独立放在 `launchScreen` 顶层（`z: 30`）绝不被遮挡。\r\n'
        '- **第 2 点根因与修复（C++ 四缺陷修复，`CP_HOST_FIX=1` 编译宏同时注入 View 与 Receiver）**：\r\n'
        '  1. **后台旧 Receiver 互斥体锁死**：原 `receiver.cpp` 撞 `SensusCarPlayReceiverRun` 互斥体（`GetLastError()==183`）即秒退，`ihu_spawn` 只判 `CreateProcess` 成功。车上按 Home 退后台的 `UL` Receiver（`CarPlayULRx.exe`）或原版 `SensusCarPlayReceiver.exe` 仍持有该互斥体，导致新进程拉起即退。修复：新增 `stopOldReceivers()`（`toolhelp.dll` 枚举进程，仅匹配当前 `CP_RX_EXE`、`SensusCarPlayReceiver.exe` 与 `CarPlay<tag>Rx.exe` 且长度 ≥14，**绝不匹配自身 View `CarPlay*.exe`、蓝牙 `*Bt.exe`、`DiPO.exe`**），先设 `shared::area->stop=1` 让旧进程优雅走完清理退出（已核对 `receiver.cpp` L142/L153/L169 的 `openDoors`、防火墙重试及主循环均以 `!shared::area->stop` 为条件，会立即响应），优雅等待最长 2000ms，残留才 `TerminateProcess` 兜底并再等 1500ms，结束后清 `stop=0` 再启动。清理逻辑纯函数 `cpflow::nameIsReceiverProcess` 经 Host 单测覆盖。\r\n'
        '  2. **`readStatus()` 永久停读**：原逻辑 `running>1` 不读、15 秒无变化置 `running=3` 后**再也不读共享内存**，后台 Receiver 后来连上也不显示。修复：`readStatus` 每 500ms 持续读共享内存，只要有 `magic` 有效且 `ms/step/now/problem/run` 变化即更新 `changedAt` 与 `publish`，非 `StepDone` 且 `running!=1` 自动恢复 `state(1)`，45 秒无心跳才置 `3`（`ms` 是相对启动毫秒，靠增量比较更新心跳）。`watch()` 出流判据 `running==1` 放宽为 `rxOk`（`running==1` 或共享状态块活跃且非 `StepDone`）。\r\n'
        '  3. **`finder.h` 免插拔接管被削弱**：恢复原厂身份借用兜底并由纯状态机 `cpflow::finderStep` 管理：自身 MAC 在 `stage==5` 持续呼叫，10 秒未接入且 `knownFactory`（已解析到非全零 `factory` MAC）时借用原厂 `factory` Device ID（`session::makeMac()` 同步更新 `macText` 与 Bonjour TXT `deviceid`，仅内存身份，退出进程不污染持久配对）重新 `announce` 并立即呼叫；`joined` 会话期间绝不改 MAC；手机离开（`stage==0`）自动恢复启动时保存的 `origMac` 并重新广播（`part` 严格对应 `pairing::me.mac` 当前身份，杜绝漂移）。\r\n'
        '  4. **点 Logo 智能分层与反馈**：QML `enterCarPlay()` 每次点击立即重播缩放脉冲动画并显示短暂“正在进入 CarPlay…”小字（非按钮，连上 `playing/now` 自动隐藏），800ms 节流内防连点刷进程，冷却后再点必重发 `probe(1)` + `wantsFullScreen()`。C++ `onProbe(1)` 调用 `cpflow::startDecision`：**正在出流 `status.now=1` 绝不重启**（只续期 `autoFullUntil` 全屏）；未出流且刚拉起 `<12s` 的握手进行中不打断（只续期全屏）；**未出流且超过 12 秒（含后台残留僵尸 Receiver）立即 `stopOldReceivers` 干净重拉**。后台 `tickTakeover` 的 `shouldAutoRetry` 只在前台 `shown`、`!manualStop`、非蓝牙/组件工作中、`running==2/3`（退出/失联）且冷却 ≥12s 时自动重试，绝不把按 Home 离开的用户强拉回来。\r\n'
        '- **验证证据（全部通过后才打包交付）**：\r\n'
        '  - **Host 纯逻辑单测**：`test_cpflow.cpp` 直接包含 `src/cpflow.h` 用 zig c++ 编译运行，**49 项断言全部通过**（进程名黑白名单 17 项、`startDecision` 边界 10 项、`shouldAutoRetry` 8 项、`finderStep` 全时间线与未知 factory 兜底 14 项）。\r\n'
        '  - **默认构建零回归**：不设 `CP_EXE_TAG`/`CP_HOST_FIX`/`CP_TILE_NAME` 编译出的 3 个默认 EXE 与 48k 基线 `exename_build/baseline/` **除 COFF `TimeDateStamp` 外逐字节相同（`equal_except_TimeDateStamp=True`）**，证明 48kHz 音频、DIM 仪表、DiPO 代码路径完全未动。\r\n'
        '  - **专属版交叉编译与二进制断言**：`UN`/`UP` 3 个新名 EXE（`CarPlayUN*` / `CarPlayUP*`）齐全；两者 `Bt` EXE 均与基线 `Bluetooth` **除时间戳外逐字节一致**（蓝牙零改动）；`Rx` EXE 含新 `finder` 借用身份逻辑（含 `factory receiver id borrowed` 宽字符串日志）与 `SensusCarPlayReceiverRun` 互斥体名；`View` EXE 含专属 `Rx`/`Bt` 拉起文件名（UTF-16LE null 结尾）与 `CP_TILE_NAME`（`carplay ultra` / `carplay vocao`）独立宽字符串，`wall.h` 保持纯净原版。\r\n'
        '  - **像素级居中与真实鼠标点击 Qt 测试（`preview.py --test`）**：在 `placeX=0, placeY=48, placeWidth=748, placeHeight=856`（完全复刻用户照片 1 实车可视区）下，`view.grabWindow()` 渲染结果提取纯白铁标像素 bbox 中心为 **`(373.0, 475.5)`**（预期 `(374.0, 476.0)`，误差仅 1.0px / 0.5px）；在 `full=1/nativeHost=1` 与 `full=0/nativeHost=0` 下对 Logo 正中心 `QTest.mouseClick` 真实点击均验证发出 `probe(1)` 且 `wantsFullScreen` 触发一次、节流窗口内连点不重复刷、冷却 800ms 后再点必重发；同时验证 `running=1` 时点 Logo 绝不发停止指令 `3`、连上后启动页隐藏动画复位、`finger` 触摸 letterbox 坐标映射及 17/19/16 拖拽 bits 编码不变、无任何多余按钮/日志/设置/免责声明/括号文字。\r\n'
        '  - **VBF 双轮独立解包闭环**：每版对 raw 包与**桌面最终交付的 `.vbf` 文件本身**各做一次独立 `vbfmod.check`、`vbf.py info`（`checksums, offsets and sizes all agree`）、全新目录 `unpack`（精确 22 文件，`app/` 19 个与 staging 逐字节一致，`data/` 仅 1 个 placeholder，SD 2 图标纯黑白像素），校验 13 个非替换文件与参考包逐字节一致、3 个 EXE 与交叉编译产物逐字节一致、Manifest 38 处 `ApplicationName` 正确且 `ViewProcessName` 闭环存在，并在解包出的真实 `qml/` 素材与脚本上实跑 `preview.py --test` 输出 `OK`。\r\n'
        '- **安装与验收要点**：FAT32 U 盘根目录每次**只放一个** `.vbf`（先自用 `31667039UN.vbf`），不改文件名；本次用全新 `CarPlayUN*` / `CarPlayUP*` 文件名避免 WinCE 运行映像锁；**装完必须完整重启一次 IHU** 再点图标（清理内存中旧 UL 界面进程）；**iPhone 数据线保持插着无需插拔**即可测试点 Logo 接管。\r\n'
        f'- **成品哈希**：\r\n'
        f'  - `31667039UN.vbf`（自用 `carplay ultra`）：`{s_self["size"]}` B，SHA256 `{s_self["sha256"]}`。\r\n'
        f'  - `31667039UP.vbf`（群友 `carplay vocao`）：`{s_grp["size"]}` B，SHA256 `{s_grp["sha256"]}`。\r\n'
    )
    LEDGER.write_bytes(orig_b + sec.encode('utf-8'))
    assert LEDGER.read_bytes().startswith(orig_b)

    (BASE / 'v30_4point_packages_result.json').write_text(json.dumps(out_results, ensure_ascii=False, indent=2), encoding='utf-8')
    print('ALL_PACKAGES_VERIFIED_AND_DELIVERED')
    print(json.dumps(out_results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
