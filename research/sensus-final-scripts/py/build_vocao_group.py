"""Rebuild ONLY the group package with ApplicationName = 'carplay vocao' (user-confirmed exact name).
Reuses uninstalled UM (V29); self package untouched. Every non-manifest file must be byte-identical to verified UM."""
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
OLD_UB = BASE / 'ultra_build'
GOLD_APP = Path(r'<LOCAL_USER>\AppData\Local\Temp\ui25_ref_unpack\HDD3\Qt\0x000000B9\app')
BUILD = BASE / 'vocao_group_build'
DELIV = Path(r'<LOCAL_USER>\Desktop\CarPlay_Vocao_群友稳定版')
DELIV_NAME = 'carplay vocao（群友稳定版）.vbf'
LEDGER = Path(r'<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md')

# Previous versions that must stay byte-untouched on disk
PREV_SELF = Path(r'<LOCAL_USER>\Desktop\CarPlay_Ultra_最终测试包\carplay ultra（自用版）.vbf')
PREV_GROUP = Path(r'<LOCAL_USER>\Desktop\CarPlay_Ultra_最终测试包\carplay ultra（群友稳定版）.vbf')
PREV_SELF_SHA = '6920e5ba179185a4791418e2d999ed407add18919c6aefbfe353b890076d4671'
PREV_GROUP_SHA = 'c48b0e414a2aa7494652455e35a983a8da690e76a98bb9f9c83124d9edc09647'


def shaf(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def make_group_manifest(appver: int = 29, buildver: str = 'CarPlayVocao-UM-V29', appname: str = 'carplay vocao') -> bytes:
    raw = (GOLD_APP / 'ManifestFile.ini').read_bytes()
    assert raw.startswith(b'\xff\xfe') and b'\r' not in raw
    text = raw[2:].decode('utf-16-le')
    lines = text.split('\n')
    out_lines = []
    appname_n = appver_n = bv_n = 0
    cur_sec = ''
    sec_set = set()
    gold_appname_n = sum(1 for ln in lines if re.match(r'^\s*ApplicationName\s*=', ln))
    gold_sec_set = {ln.strip()[1:-1] for ln in lines if ln.strip().startswith('[ApplicationName') and ln.strip().endswith(']')}

    for ln in lines:
        s = ln.strip()
        if s.startswith('[') and s.endswith(']'):
            cur_sec = s[1:-1]
        if re.match(r'^\s*ApplicationName\s*=', ln):
            m = re.match(r'^(\s*ApplicationName\s*=\s*)"[^"]*"(\s*)$', ln)
            assert m, ln
            ln = m.group(1) + f'"{appname}"' + m.group(2)
            appname_n += 1
            if cur_sec:
                sec_set.add(cur_sec)
        elif re.match(r'^\s*ApplicationVersion\s*=', ln):
            m = re.match(r'^(\s*ApplicationVersion\s*=\s*)25(\s*)$', ln)
            assert m, ln
            ln = m.group(1) + str(appver) + m.group(2)
            appver_n += 1
        elif re.match(r'^\s*BuildVersion\s*=', ln):
            ln = f'BuildVersion = "{buildver}"'
            bv_n += 1
        out_lines.append(ln)

    assert appname_n == gold_appname_n and appname_n == 38
    assert appver_n == 1 and bv_n == 1
    assert sec_set == (gold_sec_set | {'Common'})

    changed = [(a, b) for a, b in zip(lines, out_lines) if a != b]
    assert len(changed) == 40
    for a, b in changed:
        assert re.match(r'^\s*(ApplicationName|ApplicationVersion|BuildVersion)\s*=', a)
        assert re.match(r'^\s*(ApplicationName|ApplicationVersion|BuildVersion)\s*=', b)

    nt = '\n'.join(out_lines)
    assert 'PackageID               = 0x000000B9' in nt
    assert 'PartNumber              = "49000185AA"' in nt
    assert 'LegacyName              = "SensusCarPlay"' in nt
    assert 'ViewProcessName         = "SensusCarPlay.exe"' in nt
    assert '0x000000E9' not in nt and 'carplay ultra' not in nt
    ob = b'\xff\xfe' + nt.encode('utf-16-le')
    assert b'\r' not in ob and ob[2:].decode('utf-16-le') == nt
    return ob


def main():
    assert shaf(PREV_SELF) == PREV_SELF_SHA, 'self package unexpectedly changed'
    assert shaf(PREV_GROUP) == PREV_GROUP_SHA, 'previous group package unexpectedly changed'

    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)
    if DELIV.exists():
        assert not list(DELIV.iterdir()), f'delivery folder not empty: {DELIV}'

    st = BUILD / 'staging'
    old_st = OLD_UB / 'staging' / 'UM'
    shutil.copytree(old_st, st)
    # Only replace ManifestFile.ini in staging
    (st / 'ManifestFile.ini').write_bytes(make_group_manifest(29, 'CarPlayVocao-UM-V29', 'carplay vocao'))

    st_files = sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file())
    assert len(st_files) == 19, len(st_files)

    raw_dir = BUILD / 'raw'
    raw_dir.mkdir()
    cmd = [VPY, '-B', VBF_PY, 'pack', str(st), str(raw_dir), '--part', '31667039',
           '--sw-version', 'UM', '--app-version', 'CarPlayVocao-UM-V29']
    pr = subprocess.run(cmd, capture_output=True, text=True)
    assert pr.returncode == 0, (pr.stdout, pr.stderr)
    raw_vf = list(raw_dir.glob('*.vbf'))
    assert len(raw_vf) == 1
    raw_vbf = raw_vf[0]

    spec = importlib.util.spec_from_file_location('vbfmod', VBF_PY)
    vbfmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vbfmod)
    raw_bytes = raw_vbf.read_bytes()
    hdr_t, flds, mods_t, pay_t = vbfmod.check(raw_bytes)
    sw_ver = re.search(r'sw_version\s*=\s*([^;]+);', hdr_t).group(1).strip().strip('"')
    sw_part = re.search(r'sw_part_number\s*=\s*([^;]+);', hdr_t).group(1).strip().strip('"')
    assert sw_ver == 'UM' and sw_part == '31667039'

    ir = subprocess.run([VPY, '-B', VBF_PY, 'info', str(raw_vbf)], capture_output=True, text=True)
    assert ir.returncode == 0 and 'checksums, offsets and sizes all agree' in ir.stdout

    un = BUILD / 'unpack'
    ur = subprocess.run([VPY, '-B', VBF_PY, 'unpack', str(raw_vbf), str(un)], capture_output=True, text=True)
    assert ur.returncode == 0, (ur.stdout, ur.stderr)

    up_files = [p for p in un.rglob('*') if p.is_file()]
    assert len(up_files) == 22, len(up_files)
    new_app = un / 'HDD3' / 'Qt' / '0x000000B9' / 'app'
    old_app = OLD_UB / 'unpack' / 'UM' / 'HDD3' / 'Qt' / '0x000000B9' / 'app'

    # Strong cross-check: EVERY unpacked file except ManifestFile.ini must be byte-identical to previous verified UM
    for p in up_files:
        rel = p.relative_to(un)
        old_p = OLD_UB / 'unpack' / 'UM' / rel
        assert old_p.exists(), f'unexpected new path {rel}'
        if rel.as_posix() != 'HDD3/Qt/0x000000B9/app/ManifestFile.ini':
            assert p.read_bytes() == old_p.read_bytes(), f'unexpected diff in {rel}'

    # Manifest checks
    mraw = (new_app / 'ManifestFile.ini').read_bytes()
    mtxt = mraw[2:].decode('utf-16-le')
    vals = [m.group(1) for m in re.finditer(r'^\s*ApplicationName\s*=\s*(".*")', mtxt, re.M)]
    assert len(vals) == 38 and set(vals) == {'"carplay vocao"'}, set(vals)
    assert 'ApplicationVersion      = 29' in mtxt
    assert 'BuildVersion = "CarPlayVocao-UM-V29"' in mtxt
    assert (new_app / 'qml' / 'brand.ini').read_bytes() == b'GM'
    assert shaf(new_app / 'qml' / 'brand_logo.png') == 'bf739b9ed94b224457d84b2509dd10ff06cf2069e89e8062324fbbd99479df02'
    assert shaf(new_app / 'qml' / 'signature.png') == 'c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c'
    assert '免责声明' not in (new_app / 'qml' / 'main.qml').read_text(encoding='utf-8')

    # Run QML --test inside unpacked VBF app dir in a fresh subprocess
    src = (WF / 'preview.py').read_text(encoding='utf-8')
    out_d = BUILD / 'test_shots'
    src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{new_app}")', 1)
              .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out_d}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
              .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
              .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
    wpy = BUILD / 'run_test.py'
    wpy.write_text(src, encoding='utf-8')
    rr = subprocess.run([VPY, '-X', 'utf8', str(wpy), '--test'], capture_output=True, text=True,
                        env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
    assert rr.returncode == 0 and rr.stdout.strip().endswith('OK'), (rr.stdout, rr.stderr)
    assert len([p for p in un.rglob('*') if p.is_file()]) == 22
    print('UNPACKED QML --test OK; 21 non-manifest files byte-identical to previous UM; 38 ApplicationName = carplay vocao')

    # Protected old files still unchanged
    assert shaf(PREV_SELF) == PREV_SELF_SHA
    assert shaf(PREV_GROUP) == PREV_GROUP_SHA
    rec = json.loads((BASE / 'ul_um_build' / 'protected_old.json').read_text(encoding='utf-8'))
    for pstr, sha in rec.items():
        assert shaf(Path(pstr)) == sha

    # Copy final VBF to clean dedicated folder and verify hash after copy
    DELIV.mkdir(parents=True, exist_ok=True)
    dst_vbf = DELIV / DELIV_NAME
    assert not dst_vbf.exists()
    shutil.copyfile(raw_vbf, dst_vbf)
    new_sha = shaf(dst_vbf)
    assert new_sha == hashlib.sha256(raw_bytes).hexdigest()
    (DELIV / '说明.txt').write_text(
        f'{DELIV_NAME}\r\n大小：{dst_vbf.stat().st_size} B\r\nSHA256：{new_sha}\r\n'
        '仅群友版软件显示名由 carplay ultra 改为 carplay vocao（Manifest 中 38 处 ApplicationName），其余代码、图标、vocao 徽标、签名、右上角 V29（群友稳定版）小字与上一版群友包 100% 相同。\r\n'
        '复用未装车的 UM（ApplicationVersion=29），覆盖车上 UI（25）或 UK/UJ 未装旧包均可。\r\n'
        '上一版 carplay ultra（群友稳定版）.vbf 作废请不要再发群；自用版 carplay ultra（自用版）.vbf 完全未变，继续用刚发那个即可。\r\n',
        encoding='utf-8',
    )

    # Append to ledger (preserving UTF-8 no BOM, CRLF)
    orig_b = LEDGER.read_bytes()
    assert orig_b[:3] != b'\xef\xbb\xbf' and b'\n' not in orig_b.replace(b'\r\n', b'')
    sec = (
        '\r\n---\r\n\r\n'
        '## UM 未装车再次复用（2026-12-29 群友版改名 `carplay vocao`）— 群友版最新有效包\r\n\r\n'
        f'- 原因：用户担心苹果商标，要求把群友版软件显示名由 `carplay ultra` 改为 `carplay vocao`（按用户指定字面保留 `carplay` 前缀）。仅改群友版，自用版 `carplay ultra（自用版）.vbf`（SHA256 `{PREV_SELF_SHA}`）完全不变。\r\n'
        f'- **作废声明**：上一轮刚交付、同样未装车的 `carplay ultra（群友稳定版）.vbf`（SHA256 `{PREV_GROUP_SHA}`）作废，请不要再发群。它与本包同为 `sw_version="UM"`、`ApplicationVersion=29`，只能装本新包。\r\n'
        f'- **新群友稳定版**：独立放在桌面新文件夹 `CarPlay_Vocao_群友稳定版`（文件夹内仅此一个 VBF 安装包），文件名 `{DELIV_NAME}`，大小 `{dst_vbf.stat().st_size}` B，SHA256 `{new_sha}`；`sw_version="UM"`、`sw_part_number="31667039"`、`ApplicationVersion=29`、`BuildVersion="CarPlayVocao-UM-V29"`、`brand.ini=b"GM"`。\r\n'
        '- **变更范围核对**：VBF 独立解包 22 个文件中，除 `ManifestFile.ini`（38 处 `ApplicationName` 全为 `"carplay vocao"`，`BuildVersion` 同步改为 `CarPlayVocao-UM-V29`）外，其余 21 个文件（3 个 EXE、`main.qml`、`brand.ini`、`vocao` 徽标、签名、5 个黑白图标、`store.json`、许可证、占位文件、SD 图标）与上一轮 UM **逐字节 SHA256 相同**。右上角小字仍为 `V29（群友稳定版）`，界面与 `main.qml` 无需改动。\r\n'
        '- **验证**：`vbfmod.check`、`vbf.py info`、独立目录 `unpack` 22 文件断言、非 Manifest 文件与上一版 UM 逐字节一致断言、解包目录内独立子进程 `preview.py --test` 全部通过；桌面成品复制后 SHA256 复核一致。旧桌面文件（自用版、上一版群友版、UI25/UJ/UK、48k 旧 UL/UM）均原样保留且哈希未变。\r\n'
        '- **未改动提醒（已向用户说明）**：新名称 `carplay vocao` 内仍含 `carplay` 字样，商店图标目前仍是黑白 CarPlay 标志；若用户后续希望连苹果元素一起去干净，可再将名称前缀去掉并换纯 `vocao` 图标。\r\n'
    )
    new_b = orig_b + sec.encode('utf-8')
    LEDGER.write_bytes(new_b)
    assert LEDGER.read_bytes().startswith(orig_b)

    print('DONE_OK')
    print('FILE:', dst_vbf.name)
    print('SIZE:', dst_vbf.stat().st_size)
    print('SHA256:', new_sha)
    (BUILD / 'vocao_group_result.json').write_text(json.dumps({'name': DELIV_NAME, 'size': dst_vbf.stat().st_size, 'sha256': new_sha}, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
