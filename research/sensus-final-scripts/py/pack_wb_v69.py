"""Unpack and verify WB/V69, then package a single-VBF ZIP for mobile delivery."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess
import zipfile

BASE = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
WORK = Path(r'<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38')
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
CORE = BASE / 'carplay_core_wb_repo'
WA_CORE = BASE / 'carplay_core_wa_repo'
VK = BASE / 'carplay_core_vg_repo/backups_vk_before_vl'
APP = WORK / 'CarPlayUltra_WB_App'
WA_APP = WORK / 'CarPlayUltra_WA_App'
VBF = APP / 'build/usb/CarPlayU_v1.0.4-WB-V69.vbf'
VBF_PY = CORE / 'ihu/vbf.py'
UN = BASE / 'wb_v69_unpack_check'
DELIV = Path(r'<LOCAL_USER>\Desktop\CarPlay_WB_V69_VK深色卡_方向盘按键修复')
NAME = '31667039WB.vbf'
ZIP = DELIV / 'CarPlay_Ultra_WB_V69_31667039WB.zip'
RECEIPT = BASE / 'wb_v69_package_receipt.json'


def sh(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tree(root):
    return {p.relative_to(root).as_posix(): sh(p) for p in root.rglob('*') if p.is_file() and 'build' not in p.relative_to(root).parts}


def run(args):
    r = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('RUN', ' '.join(map(str, args)))
    print(r.stdout[-6000:])
    if r.returncode:
        print(r.stderr[-8000:])
        raise RuntimeError(args)
    return r.stdout


def main():
    assert VBF.is_file() and VBF_PY.is_file()
    info = run([VPY, '-X', 'utf8', str(VBF_PY), 'info', str(VBF)])
    assert 'sw_version               "WB"' in info and 'sw_part_number           "31667039"' in info
    assert 'checksums, offsets and sizes all agree' in info
    if UN.exists():
        shutil.rmtree(UN)
    run([VPY, '-X', 'utf8', str(VBF_PY), 'unpack', str(VBF), str(UN)])
    files = [p for p in UN.rglob('*') if p.is_file()]
    assert len(files) == 20, len(files)
    ua = UN / 'HDD3/Qt/0x000000B9/app'
    payload = sorted(p.relative_to(ua).as_posix() for p in ua.rglob('*') if p.is_file())
    expected = sorted([
        'CarPlayWB.exe', 'ManifestFile.ini', 'app_pane.png', 'icon.png', 'mini.png', 'tile_icon.png',
        'qml/main.qml', 'qml/brand_logo.png', 'qml/map_on.png', 'qml/map_off.png', 'qml/signature.png',
        'licenses/GPL-2.0.txt', 'licenses/openihu.txt', 'licenses/carplay-core.txt',
        'licenses/ffmpeg-COPYING.LGPLv2.1', 'licenses/ffmpeg-CREDITS', 'licenses/NOTICE.txt'])
    assert payload == expected, payload
    for p in ua.rglob('*'):
        if p.is_file():
            assert p.read_bytes() == (APP / 'build/pkg' / p.relative_to(ua)).read_bytes(), p
    manifest = (ua / 'ManifestFile.ini').read_bytes()[2:].decode('utf-16-le')
    names = re.findall(r'^\s*ApplicationName\s*=\s*"([^"]*)"', manifest, re.M)
    assert len(names) == 38 and set(names) == {'CarPlay Ultra'}
    assert 'ApplicationVersion      = 69' in manifest
    assert 'BuildVersion = "v1.0.4-WB-V69"' in manifest
    assert 'ViewProcessName         = "CarPlayWB.exe"' in manifest
    qml = (ua / 'qml/main.qml').read_text(encoding='utf-8')
    assert 'appVersion: "WB-V69"' in qml and 'WA-V68' not in qml and 'VK-V52' not in qml
    exe = (ua / 'CarPlayWB.exe').read_bytes()
    assert b'displayPanels' not in exe and b'initialVideoStreams' not in exe

    assert tree(CORE / 'core') == tree(WA_CORE / 'core')
    assert sh(CORE / 'core/carplay.c') == sh(WA_CORE / 'core/carplay.c')
    for p in VK.rglob('*'):
        if p.is_file():
            rel = p.relative_to(VK)
            other = CORE / 'core' / rel
            assert other.is_file(), rel
            if rel.as_posix() == 'carplay.c':
                assert sh(p) != sh(other)
            else:
                assert p.read_bytes() == other.read_bytes(), rel
    assert sh(CORE / 'core/map.c') == 'bad68fb9bf628302a5c058db776bb59c0c51018d0f377128357a5e78203289ea'
    old_app, new_app = tree(WA_APP), tree(APP)
    changed = sorted(k for k in old_app.keys() & new_app.keys() if old_app[k] != new_app[k])
    assert changed == ['app.conf', 'qml/main.qml'] and old_app.keys() == new_app.keys()

    if DELIV.exists():
        assert not list(DELIV.iterdir()), f'delivery folder not empty: {DELIV}'
    DELIV.mkdir(parents=True, exist_ok=True)
    target = DELIV / NAME
    shutil.copyfile(VBF, target)
    assert sh(target) == sh(VBF)
    with zipfile.ZipFile(ZIP, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(target, NAME)
    with zipfile.ZipFile(ZIP) as z:
        assert z.namelist() == [NAME] and z.testzip() is None and z.read(NAME) == target.read_bytes()
    receipt = {
        'version': 'WB/V69', 'identity_roll_from': 'WA/V68', 'functional_base': 'VK/V52',
        'core_differences_from_WA': [], 'app_changed': changed,
        'vbf': str(target), 'vbf_size': target.stat().st_size, 'vbf_sha256': sh(target),
        'zip': str(ZIP), 'zip_size': ZIP.stat().st_size, 'zip_sha256': sh(ZIP),
        'unpacked_files': len(files), 'application_names': len(names),
        'arm_regression': ['vhmap', 'vhflow', 'mapback', 'mapwrong', 'mapdeaf', 'keyfix', 'keyfix_new'],
        'real_car': 'not tested',
    }
    RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print('WB_PACK_OK', json.dumps(receipt, ensure_ascii=False))


if __name__ == '__main__':
    main()
