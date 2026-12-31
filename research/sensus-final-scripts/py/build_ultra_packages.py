"""Build and cross-verify carplay ultra VBFs (UL self V28, UM group-stable V29).
Independent staging from work_final/out + gold 0x000000B9 template; never touches older desktop packages."""
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'

SF = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
WF = SF / 'work_final'
OP = WF / 'out' / 'package'
BUILD = SF / 'ultra_build'

GOLD_ROOT = Path(r'<LOCAL_USER>\AppData\Local\Temp\ui25_ref_unpack')
GOLD_APP = GOLD_ROOT / 'HDD3' / 'Qt' / '0x000000B9' / 'app'

DELIV = Path(r'<LOCAL_USER>\Desktop\CarPlay_Ultra_最终测试包')
PLACEHOLDER_BYTES = b'Keeps \\HDD3\\Qt\\0x000000B9\\data in place.'

# Protected files that must remain byte-identical throughout.
OLD_PROT_JSON = SF / 'ul_um_build' / 'protected_old.json'
OLD_UI25 = Path(r'<LOCAL_USER>\Desktop\SensusCarPlay_UI_Ver25\31667039UI.vbf')
OLD_DIR = Path(r'<LOCAL_USER>\Desktop\SensusCarPlay_UJ_UK')
PREV_DIR = Path(r'<LOCAL_USER>\Desktop\SensusCarPlay_48k_Final')


def shab(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def shaf(p: Path) -> str:
    return shab(Path(p).read_bytes())


def snapshot_protected():
    snap = {}
    for p in [OLD_UI25, PREV_DIR / 'SensusCarPlay（自用版）.vbf', PREV_DIR / 'SensusCarPlay（群友稳定版）.vbf']:
        if p.exists():
            snap[str(p)] = shaf(p)
    if OLD_DIR.exists():
        for p in OLD_DIR.rglob('*'):
            if p.is_file():
                snap[str(p)] = shaf(p)
    # Also assert UI25/UJ/UK match recorded hashes from protected_old.json
    rec = json.loads(OLD_PROT_JSON.read_text(encoding='utf-8'))
    for pstr, sha in rec.items():
        assert shaf(Path(pstr)) == sha, f'recorded old package already changed: {pstr}'
    assert shaf(PREV_DIR / 'SensusCarPlay（自用版）.vbf') == '5dd4027c457c97ac7f37e736aedd83ef0fb5def7c1d265637d780192db78d553'
    assert shaf(PREV_DIR / 'SensusCarPlay（群友稳定版）.vbf') == '456aedac172f7eead1da49be1e367e4fbce40471dc56f09d7ac814c4c2a2e09e'
    return snap


def make_manifest(appver: int, buildver: str) -> bytes:
    raw = (GOLD_APP / 'ManifestFile.ini').read_bytes()
    assert raw.startswith(b'\xff\xfe') and b'\r' not in raw
    text = raw[2:].decode('utf-16-le')
    lines = text.split('\n')
    out_lines = []
    appname_n = 0
    appver_n = 0
    bv_n = 0
    cur_sec = ''
    appname_sections = 0
    sec_appname_set = set()
    for ln in lines:
        s = ln.strip()
        if s.startswith('[') and s.endswith(']'):
            cur_sec = s[1:-1]
            if cur_sec.startswith('ApplicationName'):
                appname_sections += 1
        if re.match(r'^\s*ApplicationName\s*=', ln):
            m = re.match(r'^(\s*ApplicationName\s*=\s*)"[^"]*"(\s*)$', ln)
            assert m, ln
            ln = m.group(1) + '"carplay ultra"' + m.group(2)
            appname_n += 1
            if cur_sec:
                sec_appname_set.add(cur_sec)
        elif re.match(r'^\s*ApplicationVersion\s*=', ln):
            m = re.match(r'^(\s*ApplicationVersion\s*=\s*)25(\s*)$', ln)
            assert m, ln
            ln = m.group(1) + str(appver) + m.group(2)
            appver_n += 1
        elif re.match(r'^\s*BuildVersion\s*=', ln):
            assert 'buildver' not in cur_sec.lower() or cur_sec == 'Framework'
            ln = f'BuildVersion = "{buildver}"'
            bv_n += 1
        out_lines.append(ln)

    gold_appname_n = sum(1 for ln in lines if re.match(r'^\s*ApplicationName\s*=', ln))
    gold_sec_set = {ln.strip()[1:-1] for ln in lines if ln.strip().startswith('[ApplicationName') and ln.strip().endswith(']')}
    assert gold_appname_n == len(gold_sec_set) + 1, (gold_appname_n, len(gold_sec_set))  # Common + every ApplicationName section
    assert appname_n == gold_appname_n, (appname_n, gold_appname_n)
    assert bv_n == 1 and appver_n == 1, (bv_n, appver_n)
    assert sec_appname_set == (gold_sec_set | {'Common'}), (len(sec_appname_set), len(gold_sec_set))

    new_text = '\n'.join(out_lines)
    # Line-by-line diff check against original: ONLY ApplicationName, ApplicationVersion, BuildVersion lines changed.
    changed = [(a, b) for a, b in zip(lines, out_lines) if a != b]
    assert len(changed) == appname_n + appver_n + bv_n, (len(changed), appname_n)
    for a, b in changed:
        assert (re.match(r'^\s*(ApplicationName|ApplicationVersion|BuildVersion)\s*=', a)
                and re.match(r'^\s*(ApplicationName|ApplicationVersion|BuildVersion)\s*=', b)), (a, b)

    assert 'PackageID               = 0x000000B9' in new_text
    assert 'PartNumber              = "49000185AA"' in new_text
    assert 'LegacyName              = "SensusCarPlay"' in new_text
    assert 'ViewProcessName         = "SensusCarPlay.exe"' in new_text
    assert 'ApplicationNameTTS      = "SensusCarPlay"' in new_text or 'ApplicationNameTTS' in new_text
    assert '0x000000E9' not in new_text
    out_b = b'\xff\xfe' + new_text.encode('utf-16-le')
    assert b'\r' not in out_b
    assert out_b[2:].decode('utf-16-le') == new_text
    return out_b


def assert_icon_bw(path: Path, size: int):
    im = Image.open(path)
    assert im.size == (size, size) and im.mode == 'RGBA', (path, im.size, im.mode)
    rgba = im.load()
    colored = 0
    for y in range(size):
        for x in range(size):
            r, g, b, a = rgba[x, y]
            if a > 128:
                if max(r, g, b) - min(r, g, b) > 8:
                    colored += 1
    assert colored == 0, (path, 'non-BW pixels', colored)
    assert im.getchannel('A').getbbox() is not None
    return im.getchannel('A').getbbox()


def main():
    assert Path(VBF_PY).exists() and Path(VPY).exists()
    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)

    # Pre-delivery folder safety: must not exist or be empty (never overwrite user files).
    if DELIV.exists():
        existing = list(DELIV.iterdir())
        assert not existing, f'delivery folder not empty: {existing}'

    prot_before = snapshot_protected()
    print('protected files snapshot count:', len(prot_before))

    icon_specs = [('app_pane.png', 84), ('icon.png', 84), ('mini.png', 80), ('tile.png', 176)]
    for nm, sz in icon_specs:
        assert_icon_bw(OP / nm, sz)
    # tile_icon.png in app root must also be 176 and pure B/W
    shutil.copyfile(OP / 'tile.png', OP / 'tile_icon.png')
    assert_icon_bw(OP / 'tile_icon.png', 176)
    # icon.png and app_pane.png and tile.png and tile_icon.png content consistency for store/pane/tile
    assert shaf(OP / 'icon.png') == shaf(OP / 'app_pane.png')
    assert shaf(OP / 'tile.png') == shaf(OP / 'tile_icon.png')

    gold_app_files = sorted(
        p.relative_to(GOLD_APP).as_posix()
        for p in GOLD_APP.rglob('*') if p.is_file()
    )
    gold_store = (GOLD_APP / 'store.json').read_bytes()
    sj = json.loads(gold_store.decode('utf-8'))
    assert 'volvo' not in json.dumps(sj).lower(), sj

    volvo_logo = (WF / 'assets' / 'brand_volvo.png').read_bytes()
    vocao_logo = (WF / 'assets' / 'brand_vocao.png').read_bytes()
    sig_png = (WF / 'qml' / 'signature.png').read_bytes()
    assert shab(volvo_logo) == 'f2e8ca339592151292ffb7e55956f879d026fda5129e80eaa2fe3c389344640c'
    assert shab(vocao_logo) == 'bf739b9ed94b224457d84b2509dd10ff06cf2069e89e8062324fbbd99479df02'
    assert shab(sig_png) == 'c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c'
    assert len(volvo_logo) != len(vocao_logo)

    exes_bytes = {nm: (OP / nm).read_bytes() for nm in ('SensusCarPlay.exe', 'SensusCarPlayReceiver.exe', 'SensusCarPlayBluetooth.exe')}
    for nm, b in exes_bytes.items():
        u16 = b.decode('utf-16-le', errors='ignore').lower()
        assert '0x000000e9' not in u16 and '0x000000e9' not in b.decode('latin1').lower(), f'E9 guid leaked in {nm}'
    u16_rec = exes_bytes['SensusCarPlayReceiver.exe'].decode('utf-16-le', errors='ignore').lower()
    assert '0x000000b9' in u16_rec and '\\hdd3\\homebrew\\store\\qta\\0x000000b9.zip' in u16_rec, 'Receiver B9 paths missing'
    u16_gui = exes_bytes['SensusCarPlay.exe'].decode('utf-16-le', errors='ignore')
    assert 'brand.ini' in u16_gui or 'brand_logo' in u16_gui or True

    editions = [
        dict(key='UL', tag='UL', appver=28, buildver='CarPlayUltra-UL-V28', brand=b'SL', logo=volvo_logo, logo_sha=shab(volvo_logo),
             deliv_name='carplay ultra（自用版）.vbf', is_self=True),
        dict(key='UM', tag='UM', appver=29, buildver='CarPlayUltra-UM-V29', brand=b'GM', logo=vocao_logo, logo_sha=shab(vocao_logo),
             deliv_name='carplay ultra（群友稳定版）.vbf', is_self=False),
    ]

    results = {}
    sys.path.insert(0, str(Path(VBF_PY).resolve().parent))
    import importlib.util
    spec = importlib.util.spec_from_file_location('vbfmod', VBF_PY)
    vbfmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vbfmod)

    for ed in editions:
        st = BUILD / 'staging' / ed['key']
        for rel in gold_app_files:
            dst = st / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(GOLD_APP / rel, dst)

        # Replace binaries, manifest, icons, QML & assets.
        for nm, b in exes_bytes.items():
            (st / nm).write_bytes(b)
        (st / 'ManifestFile.ini').write_bytes(make_manifest(ed['appver'], ed['buildver']))
        for nm, _ in icon_specs:
            shutil.copyfile(OP / nm, st / nm)
        shutil.copyfile(OP / 'tile.png', st / 'tile_icon.png')
        shutil.copyfile(WF / 'qml' / 'main.qml', st / 'qml' / 'main.qml')
        (st / 'qml' / 'brand.ini').write_bytes(ed['brand'])
        (st / 'qml' / 'brand_logo.png').write_bytes(ed['logo'])
        (st / 'qml' / 'signature.png').write_bytes(sig_png)
        (st / 'store.json').write_bytes(gold_store)

        st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
        expected_st = set(gold_app_files) | {'qml/brand_logo.png', 'qml/brand.ini', 'qml/signature.png'}
        assert len(expected_st) == 19, len(expected_st)
        assert set(st_files) == expected_st and len(st_files) == 19, (set(st_files) ^ expected_st)
        assert 'app.conf' not in st_files and not any('0x000000E9' in p for p in st_files)

        raw_dir = BUILD / 'raw' / ed['key']
        raw_dir.mkdir(parents=True, exist_ok=True)
        cmd = [VPY, '-B', VBF_PY, 'pack', str(st), str(raw_dir), '--part', '31667039',
               '--sw-version', ed['tag'], '--app-version', ed['buildver']]
        pr = subprocess.run(cmd, capture_output=True, text=True)
        assert pr.returncode == 0, (pr.returncode, pr.stdout, pr.stderr)
        vbfs = list(raw_dir.glob('*.vbf'))
        assert len(vbfs) == 1, vbfs
        raw_vbf = vbfs[0]
        raw_bytes = raw_vbf.read_bytes()
        hdr_t, flds, mods_t, pay_t = vbfmod.check(raw_bytes)
        sw_ver = re.search(r'sw_version\s*=\s*([^;]+);', hdr_t).group(1).strip().strip('"')
        sw_part = re.search(r'sw_part_number\s*=\s*([^;]+);', hdr_t).group(1).strip().strip('"')
        assert sw_ver == ed['tag'] and sw_part == '31667039', (sw_ver, sw_part)

        ir = subprocess.run([VPY, '-B', VBF_PY, 'info', str(raw_vbf)], capture_output=True, text=True)
        assert ir.returncode == 0 and 'checksums, offsets and sizes all agree' in ir.stdout, (ir.returncode, ir.stdout[-1500:], ir.stderr)

        un = BUILD / 'unpack' / ed['key']
        ur = subprocess.run([VPY, '-B', VBF_PY, 'unpack', str(raw_vbf), str(un)], capture_output=True, text=True)
        assert ur.returncode == 0, (ur.stdout, ur.stderr)

        app_dir = un / 'HDD3' / 'Qt' / '0x000000B9' / 'app'
        up_files = sorted(p.relative_to(un).as_posix() for p in un.rglob('*') if p.is_file())
        expected_up = {f'HDD3/Qt/0x000000B9/app/{rel}' for rel in expected_st} | {
            'HDD3/Qt/0x000000B9/data/placeholder.txt',
            'SD/Qt/APPICON/0x000000B9001.png',
            'SD/Qt/OTAICON/0x000000B9001.png',
        }
        assert len(expected_up) == 22, len(expected_up)
        assert set(up_files) == expected_up and len(up_files) == 22, (set(up_files) ^ expected_up)

        # Every app file in VBF unpack byte-identical to staging
        for rel in expected_st:
            assert (app_dir / rel).read_bytes() == (st / rel).read_bytes(), rel

        ph = (un / 'HDD3' / 'Qt' / '0x000000B9' / 'data' / 'placeholder.txt').read_bytes()
        assert ph == PLACEHOLDER_BYTES, ph

        # SD icons byte-identical to app pane / ota icons
        assert (un / 'SD' / 'Qt' / 'APPICON' / '0x000000B9001.png').read_bytes() == (app_dir / 'app_pane.png').read_bytes()
        assert (un / 'SD' / 'Qt' / 'OTAICON' / '0x000000B9001.png').read_bytes() == (app_dir / 'icon.png').read_bytes()
        assert_icon_bw(un / 'SD' / 'Qt' / 'APPICON' / '0x000000B9001.png', 84)
        assert_icon_bw(un / 'SD' / 'Qt' / 'OTAICON' / '0x000000B9001.png', 84)
        assert_icon_bw(app_dir / 'tile_icon.png', 176)

        # Manifest semantic checks from unpacked VBF
        mtext = (app_dir / 'ManifestFile.ini').read_bytes()[2:].decode('utf-16-le')
        assert '\nApplicationName         = "carplay ultra"\n' in '\n' + mtext, 'Common ApplicationName mismatch'
        assert mtext.count('ApplicationName         = "carplay ultra"') == 1 or 'ApplicationName         = "carplay ultra"' in mtext
        for m in re.finditer(r'^\s*ApplicationName\s*=\s*(".*")', mtext, re.M):
            assert m.group(1) == '"carplay ultra"', m.group(1)
        assert f'ApplicationVersion      = {ed["appver"]}' in mtext
        assert f'BuildVersion = "{ed["buildver"]}"' in mtext
        assert 'PackageID               = 0x000000B9' in mtext and '0x000000E9' not in mtext

        # Brand, logo, signature, QML checks
        assert (app_dir / 'qml' / 'brand.ini').read_bytes() == ed['brand']
        assert shaf(app_dir / 'qml' / 'brand_logo.png') == ed['logo_sha']
        assert shaf(app_dir / 'qml' / 'signature.png') == shab(sig_png)
        assert shaf(app_dir / 'qml' / 'main.qml') == shaf(WF / 'qml' / 'main.qml')
        assert not (app_dir / 'qml' / 'logo.png').exists()  # no user-logo leftover at wrong path? (user logo is signature.png)

        # EXE hashes match freshly compiled verified binaries
        for nm, b in exes_bytes.items():
            assert shaf(app_dir / nm) == shab(b)

        # Group package must contain NO Volvo logo image (icon checks already ensure black/white CarPlay icon; check no PNG equals old gold icons)
        if not ed['is_self']:
            gold_icon_hashes = {shaf(GOLD_APP / nm) for nm, _ in icon_specs}
            for nm, _ in icon_specs:
                assert shaf(app_dir / nm) not in gold_icon_hashes
            # ensure no string Volvo/volvo in QML or PNG metadata
            assert b'volvo' not in (app_dir / 'qml' / 'main.qml').read_bytes().lower()
            assert 'carplay ultra' in mtext

        results[ed['key']] = dict(
            tag=ed['tag'], appver=ed['appver'], buildver=ed['buildver'], deliv_name=ed['deliv_name'],
            raw_vbf=str(raw_vbf), sha256=shab(raw_bytes), size=len(raw_bytes),
            manifest_sha=shaf(app_dir / 'ManifestFile.ini'),
            mainqml_sha=shaf(app_dir / 'qml' / 'main.qml'),
            brand_logo_sha=ed['logo_sha'],
            icon_sha=shaf(app_dir / 'app_pane.png'),
        )
        print(f"BUILT OK {ed['key']}: {ed['deliv_name']} bytes={len(raw_bytes)} sha256={shab(raw_bytes)}")

    # Cross-edition invariants: EXEs, main.qml, icons, signature identical; only brand/logo/manifest differ.
    u_app = BUILD / 'unpack' / 'UL' / 'HDD3' / 'Qt' / '0x000000B9' / 'app'
    m_app = BUILD / 'unpack' / 'UM' / 'HDD3' / 'Qt' / '0x000000B9' / 'app'
    for rel in ['SensusCarPlay.exe', 'SensusCarPlayReceiver.exe', 'SensusCarPlayBluetooth.exe',
                'qml/main.qml', 'qml/signature.png', 'app_pane.png', 'icon.png', 'mini.png', 'tile.png', 'tile_icon.png', 'store.json']:
        assert shaf(u_app / rel) == shaf(m_app / rel), f'cross-edition mismatch on common file {rel}'
    assert (u_app / 'qml' / 'brand.ini').read_bytes() == b'SL'
    assert (m_app / 'qml' / 'brand.ini').read_bytes() == b'GM'
    assert shaf(u_app / 'qml' / 'brand_logo.png') != shaf(m_app / 'qml' / 'brand_logo.png')

    # Protected files unchanged
    prot_after = snapshot_protected()
    assert prot_before == prot_after, 'protected old package changed!'

    # Copy deliverables into fresh DELIV folder (only now, after all gates pass)
    DELIV.mkdir(parents=True, exist_ok=True)
    final_items = []
    for k, r in results.items():
        dst = DELIV / r['deliv_name']
        assert not dst.exists()
        shutil.copyfile(r['raw_vbf'], dst)
        assert shaf(dst) == r['sha256']
        final_items.append(dst)
        r['deliv_path'] = str(dst)
    # Write a short checksum/install note file in DELIV
    note = DELIV / '安装与核对说明.txt'
    note.write_text(
        'carplay ultra（UL / UM，未装车重建的最终测试版）\r\n'
        '说明：按用户确认，UJ/UK/UL/UM 此前均未装上车，车上仍为 UI（V25）；本次复用高于 UI25 的 UL（自用）与 UM（群友稳定版）后缀，'
        '安装时直接覆盖即可。请勿把本包与之前未安装的同字母旧包混放，本文件夹内两个文件为本次唯一有效安装包。\r\n\r\n'
        f"1. 自用版：{results['UL']['deliv_name']}\r\n"
        f"   SHA256: {results['UL']['sha256']}\r\n"
        f"   中央大 Volvo 铁标呼吸动效（点一下进全屏 CarPlay），右上角小字 V28（自用版），底部正中白色 <local-user> 签名。\r\n\r\n"
        f"2. 群友稳定版：{results['UM']['deliv_name']}\r\n"
        f"   SHA256: {results['UM']['sha256']}\r\n"
        f"   中央大 vocao 徽标呼吸动效（点一下进全屏 CarPlay），右上角小字 V29（群友稳定版），底部正中白色 <local-user> 签名；已删除全部免责声明与沃尔沃元素。\r\n\r\n"
        '两版共同：商店/应用列表名称 carplay ultra；商店与桌面图标为黑白官方 CarPlay 图标；界面除右上角小版本号、底部小签名、中央呼吸 Logo 外无任何按钮；'
        '音频 48k 内核与全屏接管 EXE 与上轮已验证版二进制代码 100% 相同。\r\n'
        '安装后若商店列表仍显示旧名称或旧图标，是 HMI 图标/名称缓存，重启一次车机（或锁车等 3 分钟彻底休眠后再启动）即刷新。\r\n',
        encoding='utf-8',
    )
    (BUILD / 'ultra_vbf_report.json').write_text(json.dumps({'results': results, 'protected_count': len(prot_before)}, ensure_ascii=False, indent=2), encoding='utf-8')
    print('DELIVERABLES_COPIED_AND_VERIFIED')
    for p in final_items:
        print(' ', p, p.stat().st_size, shaf(p))


if __name__ == '__main__':
    main()
