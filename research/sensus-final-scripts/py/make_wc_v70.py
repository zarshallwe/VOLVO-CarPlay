"""WC/V70: true VK/V52 core and App, withdrawing WA/WB enhanced media recheck; identity only."""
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
CORE = BASE / 'carplay_core_wc_repo'
VK_APP = WORK / 'CarPlayUltra_VK_App'
APP = WORK / 'CarPlayUltra_WC_App'
RECEIPT = BASE / 'wc_v70_source_receipt.json'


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
    assert VK_CORE.is_dir() and VK_APP.is_dir()
    for p in (CORE, APP):
        assert not p.exists(), f'refusing to overwrite existing path: {p}'
    shutil.copytree(SCAFFOLD, CORE)
    shutil.rmtree(CORE / 'core')
    shutil.copytree(VK_CORE, CORE / 'core')
    shutil.copytree(VK_APP, APP, ignore=shutil.ignore_patterns('build'))

    # Keep WA's map/Home assertions, but change the keyfix expectation to original VK:
    # after a simulated DiPO restart clears memory, there must be NO automatic rewrite.
    test = (BASE / 'test_wa.py').read_text(encoding='utf-8').replace('WA/V68:', 'WC/V70 original VK:')
    old = '''    Car.put(0x30328, 0xE1A0C00D); Car.put(0x37968, 0xEA000034)   # VT: a DiPO.exe restart wipes the in-memory patch
    advance(6000)   # longer than the 5 s re-check
    check("VT: a patch lost by a DiPO restart is re-applied by itself (now 4 writes)",
          Car.get(0x30328) == 0xE12FFF1E and Car.get(0x37968) == 0xEAFFFFFF and len(Car.media_written) == 4,
          (hex(Car.get(0x30328)), hex(Car.get(0x37968)), Car.media_written, the_log()[-400:]))'''
    new = '''    Car.put(0x30328, 0xE1A0C00D); Car.put(0x37968, 0xEA000034)   # simulate a DiPO.exe restart wiping memory
    advance(6000)
    check("WC: original VK does NOT re-apply after DiPO restart (WA/WB enhanced recheck withdrawn)",
          Car.get(0x30328) == 0xE1A0C00D and Car.get(0x37968) == 0xEA000034 and len(Car.media_written) == 2,
          (hex(Car.get(0x30328)), hex(Car.get(0x37968)), Car.media_written, the_log()[-400:]))'''
    assert old in test
    (CORE / 'tests/test_wc.py').write_text(test.replace(old, new), encoding='utf-8', newline='\n')

    conf = (APP / 'app.conf').read_text(encoding='utf-8')
    for key, value in (('ViewProcess', 'CarPlayWC.exe'), ('Version', '70'), ('VersionName', '1.0.4-WC-V70')):
        conf, n = re.subn(rf'(?m)^{key}\s*=.*$', f'{key} = {value}', conf)
        assert n == 1, (key, n)
    (APP / 'app.conf').write_text(conf, encoding='utf-8', newline='\n')
    qml_path = APP / 'qml/main.qml'
    qml = qml_path.read_text(encoding='utf-8')
    assert qml.count('VK-V52') == 1
    qml_path.write_text(qml.replace('VK-V52', 'WC-V70'), encoding='utf-8', newline='\n')

    assert tree(CORE / 'core') == tree(VK_CORE)
    for name, want in (('map.c', 'bad68fb9bf628302a5c058db776bb59c0c51018d0f377128357a5e78203289ea'),
                       ('inside.c', 'ab712a337c274da565920c66be182428254299beef4c20e5883e5e577ab3b438'),
                       ('inside.h', '2a2943b8146d24661fd7b148bbb2677e5f39eff246b0c6ea0a02480e3117e0df')):
        assert sh(CORE / 'core' / name) == want, name
    assert sh(CORE / 'core/carplay.c') != '6c5b58b7a4f04c962117e6fd51dc74d6abc73f830f4049aacd4dfdb8a683efa7'
    for name in ('inside.c', 'inside.h', 'map.c'):
        text = (CORE / 'core' / name).read_text(encoding='utf-8')
        assert 'displayPanels' not in text and 'initialVideoStreams' not in text and 'nightMode' not in text, name

    run([VPY, 'build.py', '--app', str(APP)], CORE)
    run([VPY, 'build.py', '--app', str(APP), '--fake30'], CORE)
    tests = {}
    env = dict(os.environ, APP_PKG=str(APP / 'build/pkg'))
    for case in ('vhmap', 'vhflow', 'mapback', 'mapwrong', 'mapdeaf', 'keyfix', 'keyfix_new'):
        out = run([VPY, '-X', 'utf8', 'tests/test_wc.py', case], CORE, env)
        assert 'FAILED' not in out and '\nok' in out, case
        tests[case] = 'PASS'
    run([VPY, 'build.py', '--app', str(APP), 'usb', 'WC', '31667039'], CORE)
    vbf = APP / 'build/usb/CarPlayU_v1.0.4-WC-V70.vbf'
    assert vbf.is_file()

    old_app = tree(VK_APP)
    new_app = tree(APP)
    app_changed = sorted(k for k in old_app.keys() & new_app.keys() if old_app[k] != new_app[k])
    assert app_changed == ['app.conf', 'qml/main.qml'], app_changed
    assert old_app.keys() == new_app.keys()
    receipt = {
        'version': 'WC/V70', 'base': 'true VK/V52; every core file byte-identical',
        'withdrawn': 'WA/WB 5-second media recheck, DiPO-restart rewrite and backoff',
        'retained': 'original VK one-time guarded media patch, native dark card, automatic map appearance, VK Home and UI',
        'core_differences_from_VK': [], 'app_changed': app_changed, 'tests': tests,
        'vbf': str(vbf), 'vbf_size': vbf.stat().st_size, 'vbf_sha256': sh(vbf),
        'hashes': {name: sh(CORE / 'core' / name) for name in ('carplay.c', 'map.c', 'inside.c', 'inside.h')},
    }
    RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print('WC_MAKE_OK', json.dumps(receipt, ensure_ascii=False))


if __name__ == '__main__':
    main()
