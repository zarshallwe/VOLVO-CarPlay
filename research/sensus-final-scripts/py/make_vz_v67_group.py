"""Create VoCao CarPlay group VZ/V67 from VY/V66 + clean VN group UI, then build and test."""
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
SRC_CORE = BASE / 'carplay_core_vy_repo'
CORE = BASE / 'carplay_core_vz_group_repo'
SRC_APP = WORK / 'CarPlayUltra_VY_App'
GROUP = WORK / 'VoCaoCarplay_VN_App'
APP = WORK / 'VoCaoCarplay_VZ_App'
RECEIPT = BASE / 'vz_v67_group_source_receipt.json'


def sh(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def files(root):
    return {p.relative_to(root).as_posix(): sh(p) for p in root.rglob('*') if p.is_file() and 'build' not in p.relative_to(root).parts}


def run(args, cwd=BASE, env=None):
    r = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('RUN', ' '.join(map(str, args)))
    print(r.stdout[-5000:])
    if r.returncode:
        print(r.stderr[-8000:])
        raise RuntimeError(f'command failed: {args}')
    return r.stdout


def main():
    assert SRC_CORE.is_dir() and SRC_APP.is_dir() and GROUP.is_dir()
    for p in (CORE, APP):
        if p.exists():
            shutil.rmtree(p)
    shutil.copytree(SRC_CORE, CORE)
    shutil.copytree(SRC_APP, APP, ignore=shutil.ignore_patterns('build'))

    # The clean VN group UI has no VO diagnostic/probe pages. Its shell.cpp is byte-identical to VY.
    assert sh(GROUP / 'shell.cpp') == sh(SRC_APP / 'shell.cpp')
    qml = (GROUP / 'qml/main.qml').read_text(encoding='utf-8')
    assert qml.count('VN-V55') == 1 and qml.count('VN · V55') == 1
    qml = qml.replace('VN-V55', 'VZ-V67').replace('VN · V55', 'VZ · V67').replace('VoCao CarPlay', 'VoCao Carplay')
    assert 'VoCao Carplay' in qml and 'VoCao CarPlay' not in qml and '开源免费软件 · 仅供交流 · 严禁转卖' in qml
    assert '刷写、安装及行车使用过程中的一切风险由使用者自行承担' in qml
    for forbidden in ('probeOpen', 'probeText', 'command(20', 'brand_logo.png', 'CarPlay Ultra'):
        assert forbidden not in qml, forbidden
    (APP / 'qml/main.qml').write_text(qml, encoding='utf-8', newline='\n')

    for name in ('vocao_logo.png', 'map_on.png', 'map_off.png', 'signature.png'):
        shutil.copyfile(GROUP / 'qml' / name, APP / 'qml' / name)
    shutil.copyfile(GROUP / 'icon.png', APP / 'icon.png')
    (APP / 'qml/brand_logo.png').unlink(missing_ok=True)

    conf = (SRC_APP / 'app.conf').read_text(encoding='utf-8')
    replacements = {
        'ApplicationName': 'VoCao Carplay',
        'ViewProcess': 'VoCaoCarplayVZ.exe',
        'Version': '67',
        'VersionName': '1.0.4-VZ-V67',
    }
    for key, value in replacements.items():
        conf, n = re.subn(rf'(?m)^{key}\s*=.*$', f'{key} = {value}' if key in ('ApplicationName', 'ViewProcess') else f'{key}         = {value}' if key == 'Version' else f'{key}     = {value}', conf)
        assert n == 1, (key, n)
    (APP / 'app.conf').write_text(conf, encoding='utf-8', newline='\n')

    # Functional core must remain byte-identical to VY; only App branding/UI identity changes.
    assert files(CORE) == files(SRC_CORE)
    assert sh(APP / 'shell.cpp') == sh(SRC_APP / 'shell.cpp')
    assert sorted((APP / 'qml').iterdir()) and not (APP / 'qml/brand_logo.png').exists()

    run([VPY, 'build.py', '--app', str(APP)], CORE)
    run([VPY, 'build.py', '--app', str(APP), '--fake30'], CORE)
    tests = {}
    test_env = dict(os.environ, APP_PKG=str(APP / 'build/pkg'))
    for case in ('vhmap', 'vhflow', 'mapback', 'mapwrong', 'mapdeaf', 'keyfix', 'keyfix_new'):
        out = run([VPY, '-X', 'utf8', 'tests/test_vy.py', case], CORE, test_env)
        assert 'FAILED' not in out and '\nok' in out, case
        tests[case] = 'PASS'
    run([VPY, 'build.py', '--app', str(APP), 'usb', 'VZ', '31667039'], CORE)
    vbf = APP / 'build/usb/CarPlayU_v1.0.4-VZ-V67.vbf'
    assert vbf.is_file()

    old_files = files(SRC_APP)
    new_files = files(APP)
    changed = sorted(k for k in old_files.keys() & new_files.keys() if old_files[k] != new_files[k])
    added = sorted(new_files.keys() - old_files.keys())
    removed = sorted(old_files.keys() - new_files.keys())
    assert changed == ['app.conf', 'icon.png', 'qml/main.qml'], changed
    assert added == ['qml/vocao_logo.png'], added
    assert removed == ['qml/brand_logo.png'], removed
    receipt = {
        'edition': 'group', 'version': 'VZ/V67', 'application_name': 'VoCao Carplay',
        'core_base': 'VY/V66', 'core_differences': [], 'ui_template': 'VN/V55 clean group UI (no VO probe)',
        'app_changed': changed, 'app_added': added, 'app_removed': removed,
        'shell_cpp_sha256': sh(APP / 'shell.cpp'),
        'vocao_logo_sha256': sh(APP / 'qml/vocao_logo.png'),
        'jl_icon_sha256': sh(APP / 'icon.png'),
        'tests': tests, 'vbf': str(vbf), 'vbf_sha256': sh(vbf), 'vbf_size': vbf.stat().st_size,
    }
    RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print('VZ_GROUP_MAKE_OK', json.dumps(receipt, ensure_ascii=False))


if __name__ == '__main__':
    main()
