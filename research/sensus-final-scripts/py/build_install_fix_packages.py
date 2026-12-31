"""Build install-fix packages for UL (self) and UM (group) that avoid WinCE running-EXE file locks
and non-ASCII VBF filenames:
- 3 EXEs renamed to CarPlayUL* / CarPlayUM* (none overwrite existing on-car EXEs)
- Manifest ViewProcessName updated to the new View EXE; all other Process keys verified absent
- VBF filenames pure ASCII: 31667039UL.vbf / 31667039UM.vbf
- All non-EXE, non-Manifest files byte-identical to last verified UI packages.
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
GOLD_UN = Path(r'<LOCAL_USER>\AppData\Local\Temp\ui25_ref_unpack')

REF_SELF = Path(r'<LOCAL_USER>\Desktop\CarPlay_Ultra_最终测试包\carplay ultra（自用版）.vbf')
REF_SELF_SHA = '6920e5ba179185a4791418e2d999ed407add18919c6aefbfe353b890076d4671'
REF_GRP = Path(r'<LOCAL_USER>\Desktop\CarPlay_Vocao_群友稳定版\carplay vocao（群友稳定版）.vbf')
REF_GRP_SHA = '44f14a007299a612b315b2ca0306a68ce7ed6dc32dae6b327ad68077dad92b2c'

DELIV = Path(r'<LOCAL_USER>\Desktop\CarPlay_安装修复_UL_UM')
LEDGER = Path(r'<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md')
BUILD = BASE / 'install_fix_build'
EXES = BASE / 'exename_build'

OLD_EXES = ['SensusCarPlay.exe', 'SensusCarPlayBluetooth.exe', 'SensusCarPlayReceiver.exe']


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
    assert len(changed) == 41, len(changed)  # 38 ApplicationName + ApplicationVersion + BuildVersion + ViewProcessName
    for a, b in changed:
        assert re.match(r'^\s*(ApplicationName|ApplicationVersion|BuildVersion|ViewProcessName)\s*=', a), a

    nt = '\n'.join(out_lines)
    assert 'PackageID               = 0x000000B9' in nt
    assert 'PartNumber              = "49000185AA"' in nt
    assert 'LegacyName              = "SensusCarPlay"' in nt
    assert f'ViewProcessName         = "{view_exe}"' in nt
    assert '0x000000E9' not in nt and 'ServiceProcessName' not in nt
    # Verify only .exe mention in entire manifest is our new ViewProcessName
    exe_lines = [ln for ln in nt.split('\n') if '.exe' in ln.lower()]
    assert exe_lines == [f'ViewProcessName         = "{view_exe}"'], exe_lines

    ob = b'\xff\xfe' + nt.encode('utf-16-le')
    assert b'\r' not in ob and ob[2:].decode('utf-16-le') == nt
    return ob


def run_preview_test(app_dir: Path, out_dir: Path):
    src = (WF / 'preview.py').read_text(encoding='utf-8')
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app_dir}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out_dir}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wpy = out_dir / 'run_test.py'
    out_dir.mkdir(parents=True, exist_ok=True)
    wpy.write_text(src, encoding='utf-8')
    rr = subprocess.run([VPY, '-X', 'utf8', str(wpy), '--test'], capture_output=True, text=True,
                        env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
    assert rr.returncode == 0 and rr.stdout.strip().endswith('OK'), (rr.stdout, rr.stderr)
    return rr.stdout


def verify_vbf_artifact(vbf_path: Path, tag: str, appname: str, appver: int, buildver: str,
                        view_exe: str, rx_exe: str, bt_exe: str, brand_code: bytes,
                        expected_logo_sha: str, ref_app: Path, scratch: Path, label: str,
                        st_ref: Path):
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
    # Staging reference for exact 1-to-1 comparison
    assert st_ref.is_dir(), st_ref
    st_rel = {p.relative_to(st_ref).as_posix() for p in st_ref.rglob('*') if p.is_file()}
    assert up_rel == st_rel and len(up_rel) == 19, (up_rel ^ st_rel)
    # Verify EVERY single app file in unpacked VBF equals staging byte-for-byte
    for rel in sorted(up_rel):
        assert (up_app / rel).read_bytes() == (st_ref / rel).read_bytes(), f'app mismatch vs staging: {rel}'
    # Verify data/placeholder.txt sits in 0x000000B9/data and preserves user data folder
    data_dir = un / 'HDD3' / 'Qt' / '0x000000B9' / 'data'
    ph = data_dir / 'placeholder.txt'
    assert ph.is_file() and len([p for p in data_dir.rglob('*') if p.is_file()]) == 1
    assert b'0x000000B9' in ph.read_bytes() and b'data' in ph.read_bytes(), ph.read_bytes()
    # Verify SD icons (2 files) match GOLD SD icons
    sd_dir = un / 'SD'
    sd_files = sorted(p.relative_to(sd_dir).as_posix() for p in sd_dir.rglob('*') if p.is_file())
    assert sd_files == ['Qt/APPICON/0x000000B9001.png', 'Qt/OTAICON/0x000000B9001.png'], sd_files
    assert (sd_dir / 'Qt/APPICON/0x000000B9001.png').read_bytes() == (up_app / 'app_pane.png').read_bytes()
    assert (sd_dir / 'Qt/OTAICON/0x000000B9001.png').read_bytes() == (up_app / 'icon.png').read_bytes()
    # Ensure SD store icons are the new black-and-white CarPlay icon (pure grayscale pixels, R==G==B)
    from PIL import Image
    import io
    im = Image.open(io.BytesIO((sd_dir / 'Qt/APPICON/0x000000B9001.png').read_bytes())).convert('RGBA')
    for r, g, b, a in im.getdata():
        assert r == g == b, f'SD store icon is not pure B/W: {(r, g, b, a)}'

    # 1) No old EXE anywhere in VBF (guarantees no overwrite of running SensusCarPlay processes)
    for oe in OLD_EXES:
        assert oe not in up_rel, f'old EXE {oe} still in VBF!'
        for p in all_un_files:
            assert p.name != oe

    # 2) Expected new 3 EXEs exist and match our cross-compiled binaries
    for nm in (view_exe, rx_exe, bt_exe):
        assert nm in up_rel, f'missing {nm}'
        compiled = (EXES / tag / nm).read_bytes()
        assert (up_app / nm).read_bytes() == compiled

    # 3) View EXE binary spawns the exact Rx/Bt EXEs present in the package (closed loop!)
    vbin = (up_app / view_exe).read_bytes()
    assert (rx_exe.encode('utf-16-le') + b'\x00\x00') in vbin
    assert (bt_exe.encode('utf-16-le') + b'\x00\x00') in vbin
    for oe in ('SensusCarPlayReceiver.exe', 'SensusCarPlayBluetooth.exe'):
        assert (oe.encode('utf-16-le') + b'\x00\x00') not in vbin
    assert 'music-old'.encode('utf-16-le') in vbin
    # Rx/Bt mutex names unchanged -> single-instance protection with old code intact
    rbin = (up_app / rx_exe).read_bytes()
    assert 'SensusCarPlayReceiverRun'.encode('utf-16-le') in rbin

    # 4) Manifest checks
    mraw = (up_app / 'ManifestFile.ini').read_bytes()
    assert mraw.startswith(b'\xff\xfe') and b'\r' not in mraw
    mtxt = mraw[2:].decode('utf-16-le')
    vals = [m.group(1) for m in re.finditer(r'^\s*ApplicationName\s*=\s*(".*")', mtxt, re.M)]
    assert len(vals) == 38 and set(vals) == {f'"{appname}"'}, set(vals)
    assert re.search(r'^\s*ApplicationVersion\s*=\s*' + str(appver) + r'\s*$', mtxt, re.M)
    assert f'BuildVersion = "{buildver}"' in mtxt
    assert f'ViewProcessName         = "{view_exe}"' in mtxt
    # QtArbiter closed loop: ViewProcessName target exists in app dir
    vp = re.search(r'^\s*ViewProcessName\s*=\s*"([^"]+)"', mtxt, re.M).group(1)
    assert (up_app / vp).is_file() and vp == view_exe

    # 5) All non-EXE, non-Manifest files byte-identical to reference verified package
    for rel in sorted(up_rel):
        if rel in (view_exe, rx_exe, bt_exe, 'ManifestFile.ini'):
            continue
        assert rel not in OLD_EXES
        ref_p = ref_app / rel
        assert ref_p.is_file(), f'ref missing {rel}'
        assert (up_app / rel).read_bytes() == ref_p.read_bytes(), f'diff in preserved file {rel}'

    assert (up_app / 'qml' / 'brand.ini').read_bytes() == brand_code
    assert shaf(up_app / 'qml' / 'brand_logo.png') == expected_logo_sha
    assert shaf(up_app / 'qml' / 'signature.png') == 'c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c'
    qml = (up_app / 'qml' / 'main.qml').read_text(encoding='utf-8')
    assert '免责声明' not in qml and 'Volvo' not in qml and '沃尔沃' not in qml
    assert ('V28（自用版）' in qml) if tag == 'UL' else ('V29（群友稳定版）' in qml)

    # 6) Run preview.py --test inside the unpacked app dir from the VBF itself
    out_test = scratch / f'qml_test_{tag}_{label}'
    if out_test.exists():
        shutil.rmtree(out_test)
    out_test.mkdir(parents=True, exist_ok=True)
    res = run_preview_test(up_app, out_test)
    assert len([p for p in un.rglob('*') if p.is_file()]) == 22
    return res


def main():
    # Verify reference packages untouched
    assert shaf(REF_SELF) == REF_SELF_SHA, 'reference self changed!'
    assert shaf(REF_GRP) == REF_GRP_SHA, 'reference group changed!'

    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)
    if DELIV.exists():
        for leftover in DELIV.iterdir():
            # Only remove files this script itself generated in this dedicated folder
            assert leftover.name in ('31667039UL.vbf', '31667039UM.vbf', '安装步骤_先看.txt'), leftover
            leftover.unlink()
    DELIV.mkdir(parents=True, exist_ok=True)

    # Unpack references into clean dirs
    ref_self_app = unpack_vbf(REF_SELF, BUILD / 'ref_self_un')
    ref_grp_app = unpack_vbf(REF_GRP, BUILD / 'ref_grp_un')

    spec = importlib.util.spec_from_file_location('vbfmod', VBF_PY)
    vbfmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vbfmod)

    plans = [
        {
            'tag': 'UL', 'kind': 'self', 'appver': 28,
            'appname': 'carplay ultra', 'buildver': 'v1.0.4-UL-V28',
            'view': 'CarPlayUL.exe', 'rx': 'CarPlayULRx.exe', 'bt': 'CarPlayULBt.exe',
            'brand': b'SL', 'logo_sha': 'f2e8ca339592151292ffb7e55956f879d026fda5129e80eaa2fe3c389344640c',
            'ref_app': ref_self_app, 'vbf_name': '31667039UL.vbf',
        },
        {
            'tag': 'UM', 'kind': 'group', 'appver': 29,
            'appname': 'carplay vocao', 'buildver': 'v1.0.4-UM-V29',
            'view': 'CarPlayUM.exe', 'rx': 'CarPlayUMRx.exe', 'bt': 'CarPlayUMBt.exe',
            'brand': b'GM', 'logo_sha': 'bf739b9ed94b224457d84b2509dd10ff06cf2069e89e8062324fbbd99479df02',
            'ref_app': ref_grp_app, 'vbf_name': '31667039UM.vbf',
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
            assert p.is_file(), f'ref did not have {oe}'
            p.unlink()
        # Copy compiled new EXEs
        for nm in (pl['view'], pl['rx'], pl['bt']):
            shutil.copyfile(EXES / pl['tag'] / nm, st / nm)
        (st / 'ManifestFile.ini').write_bytes(make_manifest(pl['appname'], pl['appver'], pl['buildver'], pl['view']))

        # Staging 19 files check & byte-identity to ref for non-exe/non-manifest
        st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
        assert len(st_files) == 19, st_files
        preserved = 0
        for rel in st_files:
            if rel in (pl['view'], pl['rx'], pl['bt'], 'ManifestFile.ini'):
                continue
            assert (st / rel).read_bytes() == (pl['ref_app'] / rel).read_bytes()
            preserved += 1
        assert preserved == 15, preserved

        # Pack raw
        raw_dir = BUILD / f'raw_{pl["tag"]}'
        raw_dir.mkdir()
        cmd = [VPY, '-B', VBF_PY, 'pack', str(st), str(raw_dir), '--part', '31667039',
               '--sw-version', pl['tag'], '--app-version', pl['buildver']]
        pr = subprocess.run(cmd, capture_output=True, text=True)
        assert pr.returncode == 0, (pr.stdout, pr.stderr)
        raw_vbfs = list(raw_dir.glob('*.vbf'))
        assert len(raw_vbfs) == 1
        raw_bytes = raw_vbfs[0].read_bytes()

        # Pure ASCII filename delivery
        dst_vbf = DELIV / pl['vbf_name']
        dst_vbf.write_bytes(raw_bytes)
        # Filename strict pure ASCII alnum/dot
        assert pl['vbf_name'].isascii() and re.fullmatch(r'31667039[A-Z]{2}\.vbf', pl['vbf_name'])

            # Verify on RAW first (pass st_ref explicitly)
        verify_vbf_artifact(raw_vbfs[0], pl['tag'], pl['appname'], pl['appver'], pl['buildver'],
                            pl['view'], pl['rx'], pl['bt'], pl['brand'], pl['logo_sha'],
                            pl['ref_app'], BUILD, 'raw', st)

        # Verify on FINAL DESKTOP FILE itself (independent location & process)
        res = verify_vbf_artifact(dst_vbf, pl['tag'], pl['appname'], pl['appver'], pl['buildver'],
                                  pl['view'], pl['rx'], pl['bt'], pl['brand'], pl['logo_sha'],
                                  pl['ref_app'], BUILD, 'desktop', st)
        sha = shaf(dst_vbf)
        assert sha == hashlib.sha256(raw_bytes).hexdigest()
        print(f'OK {pl["vbf_name"]}: size={dst_vbf.stat().st_size} SHA256={sha}')
        print(f'  ViewProcessName={pl["view"]}; EXEs={pl["view"]}, {pl["rx"]}, {pl["bt"]}; AppName="{pl["appname"]}"; QML test={res.strip().splitlines()[-1]}')
        out_results.append({
            'file': str(dst_vbf), 'name': pl['vbf_name'], 'size': dst_vbf.stat().st_size,
            'sha256': sha, 'sw_version': pl['tag'], 'ApplicationVersion': pl['appver'],
            'ViewProcessName': pl['view'], 'EXEs': [pl['view'], pl['rx'], pl['bt']], 'ApplicationName': pl['appname'],
        })

    # Protected old files unchanged
    assert shaf(REF_SELF) == REF_SELF_SHA and shaf(REF_GRP) == REF_GRP_SHA
    rec = json.loads((BASE / 'ul_um_build' / 'protected_old.json').read_text(encoding='utf-8'))
    for pstr, sha in rec.items():
        assert shaf(Path(pstr)) == sha, f'protected old changed: {pstr}'

    # Write plain-ASCII-named readme (non-VBF) into delivery folder
    s_self, s_grp = out_results
    (DELIV / '安装步骤_先看.txt').write_text(
        '车机安装修复版（解决“老问题，车机无法安装”）\r\n\r\n'
        '一、为什么这次换了思路\r\n'
        '车上当前正在运行的 UI 用的进程名是 SensusCarPlay.exe / SensusCarPlayReceiver.exe / SensusCarPlayBluetooth.exe，\r\n'
        '点 Home 退出只是隐藏窗口、进程还在内存里跑。WinCE 会锁住正在运行的 EXE 文件，安装器覆盖写这 3 个同名 EXE 就失败，\r\n'
        '弹出“数据无法读取 / could not be read”（跟之前 UH 首版是同一个毛病；作者源码 boot.h 里也注明了“无法替换正在运行的程序”）。\r\n'
        '另外上次文件名带中文和全角括号（ ）也有兼容风险。\r\n'
        '本包双保险：\r\n'
        '1) 3 个 EXE 全部换成全新文件名（自用 CarPlayUL*，群友 CarPlayUM*），安装时不覆盖车上任何一个正在运行的旧 EXE；\r\n'
        '2) 安装包文件名改回纯英文数字（31667039UL.vbf / 31667039UM.vbf），和之前装成功的 31667039UI.vbf 格式一致。\r\n'
        '界面、呼吸 Logo、48kHz 音频、免插拔点软件进全屏、仪表转向卡与字体比例均与上一版逐字节相同。\r\n\r\n'
        '二、U 盘操作步骤（关键：一次只放一个 VBF 到 U 盘根目录！）\r\n'
        '1. 用 FAT32 格式的 U 盘（就用之前装 UI 成功那个）。先把 U 盘根目录下所有旧的 .vbf 全部删掉或移走。\r\n'
        '2. 要装自用版：只把 31667039UL.vbf 这一个文件拷到 U 盘根目录（不要改文件名，不要把另一个 .vbf 也放进去）。\r\n'
        '   要装群友版：只把 31667039UM.vbf 这一个文件拷到 U 盘根目录（发群友就发这一个 31667039UM.vbf 文件）。\r\n'
        '3. 上车建议先拔掉 iPhone 数据线，让 CarPlay 不要在后台连着。\r\n'
        '4. 在 Homebrew / 应用商店安装入口选 U 盘里的这个 .vbf 安装。\r\n'
        '5. 装完后【必须完整重启一次车机（IHU）】再点图标打开！\r\n'
        '   原因：重启是为了让内存里残留的旧 SensusCarPlay 进程全部退出，让车机按新配置的进程名（CarPlayUL.exe / CarPlayUM.exe）干净启动。\r\n'
        '   重启后配对记录、设置都在（data 目录没动）。\r\n'
        '6. 如果中途还有报错，请拍下完整提示文字发我（确认是不是“数据无法读取”还是别的提示）。\r\n\r\n'
        f'自用版：{s_self["name"]} | {s_self["size"]} B | SHA256 {s_self["sha256"]}\r\n'
        f'群友稳定版：{s_grp["name"]} | {s_grp["size"]} B | SHA256 {s_grp["sha256"]}\r\n',
        encoding='utf-8',
    )

    # Append ledger
    orig_b = LEDGER.read_bytes()
    assert orig_b[:3] != b'\xef\xbb\xbf' and b'\n' not in orig_b.replace(b'\r\n', b'')
    sec = (
        '\r\n---\r\n\r\n'
        '## 安装失败（“老问题”）修复包：全新专属 EXE 名 + 纯 ASCII 文件名（2026-12-29）— UL / UM 最新有效安装包\r\n\r\n'
        f'- **旧包作废提醒（仅限安装用途）**：上一轮的 `carplay ultra（自用版）.vbf`（`UL`，SHA256 `{REF_SELF_SHA}`）与 `carplay vocao（群友稳定版）.vbf`（`UM`，SHA256 `{REF_GRP_SHA}`）实车安装失败（用户报“老问题，车机无法安装”），**作废不再安装，请改用本条目下的两个纯 ASCII 文件**。文件保留在桌面原处未删改，哈希校验未变。\r\n'
        '- **根因取证**：对比装成功的 `31667039UI.vbf` 与失败包，`vbf.py info` 容器字段（`sw_part_type=EXE`、`data_format_identifier=0x10`、`ecu_address=0x1201`、`M/W/V/B/S/A/P`、模块路径写法）100% 同构，排除 VBF 格式损坏。真正根因为 WinCE 运行映像锁死（同台账 UH 首版 `LysviewUG.exe` 锁死原理，原作者 `src/boot.h:12` 注释亦明确写明 `It cannot replace programs that run.`）：车上正在运行的 `UI` 常驻 `SensusCarPlay.exe`/`SensusCarPlayReceiver.exe`/`SensusCarPlayBluetooth.exe` 三个同名 EXE，退回 Home 仅隐藏窗口不退进程，覆盖写运行中 EXE 失败即中止报“数据无法读取 / could not be read”；同时交付文件名含中文、空格、全角括号（历史所有装成功包均为纯 ASCII `<part><sw_version>.vbf`）构成额外兼容风险。另注意上次失败若已先写入 `ManifestFile.ini`，重启 IHU 也能清理内存旧进程并加载一致状态。\r\n'
        '- **双保险修复方案**（完全复刻已实车验证的 UH 改名装成功机理，并加纯 ASCII 文件名）：\r\n'
        '  1. **3 个 EXE 全部改为全新文件名**，安装时全部为“新建文件”，**不覆盖车上任何正在运行的旧 EXE**：\r\n'
        f'     - 自用版 `UL`（`31667039UL.vbf`）：`CarPlayUL.exe` / `CarPlayULRx.exe` / `CarPlayULBt.exe`；\r\n'
        f'     - 群友稳定版 `UM`（`31667039UM.vbf`）：`CarPlayUM.exe` / `CarPlayUMRx.exe` / `CarPlayUMBt.exe`（两版 EXE 名也互不覆盖，互相刷机也不会锁对方进程）。\r\n'
        '  2. **同步链路闭环**：`src/main.cpp` 两处子进程 `wsprintfW` 路径改为编译宏 `CP_RX_EXE`/`CP_BT_EXE`（默认宏值仍为原文件名，向后兼容）；`ManifestFile.ini` 仅额外改 `ViewProcessName` 为对应新 View EXE（已核对全清单唯一 `.exe` 引用，无 `ServiceProcessName`）。窗口标识 `wall.h` 的 `L"SensusCarPlay"`、互斥体 `SensusCarPlayReceiverRun`/`SensusCarPlayBluetoothRun`、共享内存 `SensusCarPlayArea22` 及 `data` 目录全部保持不变（保证 HMI/DiPO 识别不变、单实例互斥仍防双开、配对配置不丢）。已全局排查源码无按自身 EXE 名匹配进程快照的逻辑，`libraries.h`/`boot::update()` 与 EXE 文件名无关。\r\n'
        f'  3. **纯 ASCII 标准文件名**：`31667039UL.vbf`、`31667039UM.vbf`（正则 `^31667039[A-Z]{{2}}\\.vbf$`，与实车装成功的 `31667039UI.vbf` 命名格式完全一致）。交付目录桌面 `CarPlay_安装修复_UL_UM`。\r\n'
        '  4. **`sw_version` 复用依据**：沿用未装上车的 `UL`（`ApplicationVersion=28`）/ `UM`（`ApplicationVersion=29`）。依据台账 UH 首版“数据无法读取”失败后未写入车机版本登记、复用 `UH` 改名重打后一次装车成功的实车先例；同时遵从用户“没装上的字母不要跳号”的明确要求。\r\n'
        '- **验证证据（全部通过后交付）**：\r\n'
        '  - **默认构建回归**：不设 `CP_EXE_TAG` 时编译出的 `SensusCarPlay.exe`/`Receiver`/`Bluetooth` 与改动前 48k 基线**除 COFF `TimeDateStamp` 外逐字节相同（0 字节差异）**。\r\n'
        '  - **专属名构建二进制闭环**：`UL`/`UM` 各自 `build.py` 全流程退出码 0；`out/package` 仅有对应 3 个新名 EXE；`CarPlayULRx.exe`/`CarPlayULBt.exe` 及 UM 对应版与 48k 基线 Receiver/Bluetooth **除时间戳外逐字节一致**（证明音频/接收/蓝牙逻辑分毫未动）。\r\n'
        '  - **汇编级差分（`.s`）**：`main.cpp` 默认宏 vs UL 宏、默认宏 vs UM 宏的 clang `-O2 -S` 汇编 diff 中，**0 条汇编指令变化**，差异仅限那两个格式字符串字面量的 `.short` 字符值及对应符号名/调试记录长度。\r\n'
        '  - **VBF 解包与启动闭环**：`vbfmod.check`、`vbf.py info`（`checksums, offsets and sizes all agree`）、全新目录 `unpack` 精确 **22 文件**（app 19 + SD 3）全部通过；`app/` 内**不含任何一个旧名 `SensusCarPlay*.exe`**；解包出的 `ManifestFile.ini` 的 `ViewProcessName` 指向的 EXE 真实存在于包内，该 View EXE 内嵌 UTF-16LE 拉起的 `Rx`/`Bt` 文件名也真实存在于包内；清单 38 处 `ApplicationName` 自用全为 `"carplay ultra"`、群友全为 `"carplay vocao"`，`PackageID=0x000000B9`、`PartNumber="49000185AA"`、`LegacyName="SensusCarPlay"` 不变，无 `0x000000E9`、无 `ServiceProcessName`；15 个非 EXE 非清单文件与上一轮已确认界面的包逐字节 SHA256 一致（含 `main.qml`、品牌素材、签名、黑白图标、`brand.ini` `SL`/`GM`）。\r\n'
        '  - **成品独立实测**：对**桌面最终交付的 VBF 文件本身**在独立进程里再次解包并运行 `preview.py --test`，两版均输出 `OK` 通过；复制后 SHA256 与打包原始字节一致。\r\n'
        '- **必做安装后操作（已明确告知用户）**：U 盘 FAT32、根目录每次**只放一个** `.vbf`（删除/移走其它旧 `.vbf`），纯 ASCII 文件名原样拷入、不要改名；建议安装时先拔 iPhone 线；**装完必须完整重启一次车机（IHU）**再点图标启动，让内存旧 `SensusCarPlay*` 进程退出并由 QtArbiter 按新 `ViewProcessName` 启动新 EXE（与当年 UH 改名装完重启经验一致）。\r\n'
        f'- **成品哈希**：\r\n'
        f'  - `31667039UL.vbf`（自用版）：`{s_self["size"]}` B，SHA256 `{s_self["sha256"]}`。\r\n'
        f'  - `31667039UM.vbf`（群友稳定版）：`{s_grp["size"]}` B，SHA256 `{s_grp["sha256"]}`。\r\n'
    )
    new_b = orig_b + sec.encode('utf-8')
    LEDGER.write_bytes(new_b)
    assert LEDGER.read_bytes().startswith(orig_b)

    (BASE / 'install_fix_packages_result.json').write_text(json.dumps(out_results, ensure_ascii=False, indent=2), encoding='utf-8')
    print('ALL_PACKAGES_VERIFIED_AND_DELIVERED')
    print(json.dumps(out_results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
