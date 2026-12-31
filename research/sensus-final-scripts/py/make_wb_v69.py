"""WB/V69: identity-only roll from WA/V68; functional core remains byte-identical."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess

BASE = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
WORK = Path(r'<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38')
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
SRC_CORE = BASE / 'carplay_core_wa_repo'
CORE = BASE / 'carplay_core_wb_repo'
SRC_APP = WORK / 'CarPlayUltra_WA_App'
APP = WORK / 'CarPlayUltra_WB_App'
RECEIPT = BASE / 'wb_v69_source_receipt.json'


def sh(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tree(root):
    return {p.relative_to(root).as_posix(): sh(p) for p in root.rglob('*') if p.is_file() and 'build' not in p.relative_to(root).parts}


def run(args, cwd=BASE, env=None):
    r = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('RUN', ' '.join(map(str, args)))
    print(r.stdout[-6000:])
    if r.returncode:
        print(r.stderr[-8000:])
        raise RuntimeError(args)
    return r.stdout


def main():
    assert SRC_CORE.is_dir() and SRC_APP.is_dir()
    for p in (CORE, APP):
        assert not p.exists(), f'refusing to overwrite existing path: {p}'
    shutil.copytree(SRC_CORE, CORE)
    shutil.copytree(SRC_APP, APP, ignore=shutil.ignore_patterns('build'))

    conf = (APP / 'app.conf').read_text(encoding='utf-8')
    for key, value in (('ViewProcess', 'CarPlayWB.exe'), ('Version', '69'), ('VersionName', '1.0.4-WB-V69')):
        conf, n = re.subn(rf'(?m)^{key}\s*=.*$', f'{key} = {value}', conf)
        assert n == 1, (key, n)
    (APP / 'app.conf').write_text(conf, encoding='utf-8', newline='\n')
    qml_path = APP / 'qml/main.qml'
    qml = qml_path.read_text(encoding='utf-8')
    assert qml.count('WA-V68') == 1
    qml_path.write_text(qml.replace('WA-V68', 'WB-V69'), encoding='utf-8', newline='\n')

    assert tree(CORE / 'core') == tree(SRC_CORE / 'core')
    for name, want in (('carplay.c', '6c5b58b7a4f04c962117e6fd51dc74d6abc73f830f4049aacd4dfdb8a683efa7'),
                       ('map.c', 'bad68fb9bf628302a5c058db776bb59c0c51018d0f377128357a5e78203289ea'),
                       ('inside.c', 'ab712a337c274da565920c66be182428254299beef4c20e5883e5e577ab3b438'),
                       ('inside.h', '2a2943b8146d24661fd7b148bbb2677e5f39eff246b0c6ea0a02480e3117e0df')):
        assert sh(CORE / 'core' / name) == want, name
    map_src = (CORE / 'core/map.c').read_text(encoding='utf-8')
    assert 'SAFE_X = 128, SAFE_Y = 2, SAFE_W = 384, SAFE_H = 474' in map_src
    assert 'maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no' in map_src
    for name in ('inside.c', 'inside.h', 'map.c'):
        text = (CORE / 'core' / name).read_text(encoding='utf-8')
        assert 'displayPanels' not in text and 'initialVideoStreams' not in text and 'nightMode' not in text, name

    run([VPY, 'build.py', '--app', str(APP)], CORE)
    run([VPY, 'build.py', '--app', str(APP), '--fake30'], CORE)
    tests = {}
    env = dict(os.environ, APP_PKG=str(APP / 'build/pkg'))
    for case in ('vhmap', 'vhflow', 'mapback', 'mapwrong', 'mapdeaf', 'keyfix', 'keyfix_new'):
        out = run([VPY, '-X', 'utf8', 'tests/test_wa.py', case], CORE, env)
        assert 'FAILED' not in out and '\nok' in out, case
        tests[case] = 'PASS'
    run([VPY, 'build.py', '--app', str(APP), 'usb', 'WB', '31667039'], CORE)
    vbf = APP / 'build/usb/CarPlayU_v1.0.4-WB-V69.vbf'
    assert vbf.is_file()

    old_app = tree(SRC_APP)
    new_app = tree(APP)
    app_changed = sorted(k for k in old_app.keys() & new_app.keys() if old_app[k] != new_app[k])
    assert app_changed == ['app.conf', 'qml/main.qml'], app_changed
    assert old_app.keys() == new_app.keys()
    receipt = {
        'version': 'WB/V69', 'identity_roll_from': 'WA/V68 (installation failed)',
        'functional_base': 'VK/V52 + media-key recheck only',
        'core_differences_from_WA': [], 'app_changed': app_changed, 'tests': tests,
        'vbf': str(vbf), 'vbf_size': vbf.stat().st_size, 'vbf_sha256': sh(vbf),
        'hashes': {name: sh(CORE / 'core' / name) for name in ('carplay.c', 'map.c', 'inside.c', 'inside.h')},
    }
    RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print('WB_MAKE_OK', json.dumps(receipt, ensure_ascii=False))


if __name__ == '__main__':
    main()
