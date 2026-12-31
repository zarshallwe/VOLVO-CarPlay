"""WA/V68: true VK/V52 + only the verified steering-key recheck/rewrite patch."""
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
SCAFFOLD = BASE / 'carplay_core_vy_repo'
VK_CORE = BASE / 'carplay_core_vg_repo/backups_vk_before_vl'
CORE = BASE / 'carplay_core_wa_repo'
VK_APP = WORK / 'CarPlayUltra_VK_App'
APP = WORK / 'CarPlayUltra_WA_App'
RECEIPT = BASE / 'wa_v68_source_receipt.json'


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
    for p in (CORE, APP):
        if p.exists():
            shutil.rmtree(p)
    shutil.copytree(SCAFFOLD, CORE)
    shutil.copyfile(BASE / 'test_wa.py', CORE / 'tests/test_wa.py')
    shutil.rmtree(CORE / 'core')
    shutil.copytree(VK_CORE, CORE / 'core')
    # VY's carplay.c differs from true VK only in media_keys(): 5-second recheck,
    # DiPO-restart rewrite and backed-off retry. Exact BuildID/word guards are unchanged.
    shutil.copyfile(SCAFFOLD / 'core/carplay.c', CORE / 'core/carplay.c')
    shutil.copytree(VK_APP, APP, ignore=shutil.ignore_patterns('build'))

    conf = (APP / 'app.conf').read_text(encoding='utf-8')
    for key, value in (('ViewProcess', 'CarPlayWA.exe'), ('Version', '68'), ('VersionName', '1.0.4-WA-V68')):
        conf, n = re.subn(rf'(?m)^{key}\s*=.*$', f'{key} = {value}', conf)
        assert n == 1, (key, n)
    (APP / 'app.conf').write_text(conf, encoding='utf-8', newline='\n')
    qml_path = APP / 'qml/main.qml'
    qml = qml_path.read_text(encoding='utf-8')
    assert qml.count('VK-V52') == 1
    qml_path.write_text(qml.replace('VK-V52', 'WA-V68'), encoding='utf-8', newline='\n')

    vk_tree = tree(VK_CORE)
    wa_core_tree = tree(CORE / 'core')
    changed = sorted(k for k in vk_tree.keys() & wa_core_tree.keys() if vk_tree[k] != wa_core_tree[k])
    assert changed == ['carplay.c'], changed
    assert vk_tree.keys() == wa_core_tree.keys()
    assert sh(CORE / 'core/carplay.c') == sh(SCAFFOLD / 'core/carplay.c')
    for name, want in (('map.c', 'bad68fb9bf628302a5c058db776bb59c0c51018d0f377128357a5e78203289ea'),
                       ('inside.c', 'ab712a337c274da565920c66be182428254299beef4c20e5883e5e577ab3b438'),
                       ('inside.h', '2a2943b8146d24661fd7b148bbb2677e5f39eff246b0c6ea0a02480e3117e0df')):
        assert sh(CORE / 'core' / name) == want, name
    map_src = (CORE / 'core/map.c').read_text(encoding='utf-8')
    assert 'SAFE_X = 128, SAFE_Y = 2, SAFE_W = 384, SAFE_H = 474' in map_src
    assert 'maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no' in map_src
    for name in ('inside.c', 'inside.h', 'map.c'):
        text = (CORE / 'core' / name).read_text(encoding='utf-8')
        assert 'displayPanels' not in text and 'initialVideoStreams' not in text, name

    run([VPY, 'build.py', '--app', str(APP)], CORE)
    run([VPY, 'build.py', '--app', str(APP), '--fake30'], CORE)
    tests = {}
    env = dict(os.environ, APP_PKG=str(APP / 'build/pkg'))
    for case in ('vhmap', 'vhflow', 'mapback', 'mapwrong', 'mapdeaf', 'keyfix', 'keyfix_new'):
        out = run([VPY, '-X', 'utf8', 'tests/test_wa.py', case], CORE, env)
        assert 'FAILED' not in out and '\nok' in out, case
        tests[case] = 'PASS'
    run([VPY, 'build.py', '--app', str(APP), 'usb', 'WA', '31667039'], CORE)
    vbf = APP / 'build/usb/CarPlayU_v1.0.4-WA-V68.vbf'
    assert vbf.is_file()

    old_app = tree(VK_APP)
    new_app = tree(APP)
    app_changed = sorted(k for k in old_app.keys() & new_app.keys() if old_app[k] != new_app[k])
    assert app_changed == ['app.conf', 'qml/main.qml'], app_changed
    assert old_app.keys() == new_app.keys()
    receipt = {
        'version': 'WA/V68', 'base': 'true VK/V52 (32 hash entries verified)',
        'core_changed': changed, 'core_change': 'media_keys 5 s recheck + DiPO restart rewrite + retry backoff only',
        'map_dark_card': 'VK map.c/inside.c/inside.h byte-identical; no new appearance protocol',
        'app_changed': app_changed, 'tests': tests,
        'vbf': str(vbf), 'vbf_size': vbf.stat().st_size, 'vbf_sha256': sh(vbf),
        'hashes': {name: sh(CORE / 'core' / name) for name in ('carplay.c', 'map.c', 'inside.c', 'inside.h')},
    }
    RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print('WA_MAKE_OK', json.dumps(receipt, ensure_ascii=False))


if __name__ == '__main__':
    main()
