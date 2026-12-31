"""Safely resume interrupted WC/V70 build after verifying existing source trees."""
import json, os, sys
sys.path.insert(0, r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
import make_wc_v70 as m

assert m.tree(m.CORE / 'core') == m.tree(m.VK_CORE)
assert m.tree(m.APP).keys() == m.tree(m.VK_APP).keys()
changed = sorted(k for k in m.tree(m.APP).keys() if m.tree(m.APP)[k] != m.tree(m.VK_APP)[k])
assert changed == ['app.conf', 'qml/main.qml'], changed
conf = (m.APP / 'app.conf').read_text(encoding='utf-8')
for value in ('ViewProcess = CarPlayWC.exe', 'Version = 70', 'VersionName = 1.0.4-WC-V70'):
    assert value in conf, value
qml = (m.APP / 'qml/main.qml').read_text(encoding='utf-8')
assert 'appVersion: "WC-V70"' in qml and 'VK-V52' not in qml
assert (m.CORE / 'tests/test_wc.py').is_file()
text = (m.CORE / 'tests/test_wc.py').read_text(encoding='utf-8')
assert 'original VK does NOT re-apply after DiPO restart' in text

m.run([m.VPY, 'build.py', '--app', str(m.APP)], m.CORE)
m.run([m.VPY, 'build.py', '--app', str(m.APP), '--fake30'], m.CORE)
tests = {}
env = dict(os.environ, APP_PKG=str(m.APP / 'build/pkg'))
for case in ('vhmap', 'vhflow', 'mapback', 'mapwrong', 'mapdeaf', 'keyfix', 'keyfix_new'):
    out = m.run([m.VPY, '-X', 'utf8', 'tests/test_wc.py', case], m.CORE, env)
    assert 'FAILED' not in out and '\nok' in out, case
    tests[case] = 'PASS'
m.run([m.VPY, 'build.py', '--app', str(m.APP), 'usb', 'WC', '31667039'], m.CORE)
vbf = m.APP / 'build/usb/CarPlayU_v1.0.4-WC-V70.vbf'
assert vbf.is_file()
receipt = {
    'version': 'WC/V70', 'base': 'true VK/V52; every core file byte-identical',
    'withdrawn': 'WA/WB 5-second media recheck, DiPO-restart rewrite and backoff',
    'retained': 'original VK one-time guarded media patch, native dark card, automatic map appearance, VK Home and UI',
    'core_differences_from_VK': [], 'app_changed': changed, 'tests': tests,
    'vbf': str(vbf), 'vbf_size': vbf.stat().st_size, 'vbf_sha256': m.sh(vbf),
    'hashes': {name: m.sh(m.CORE / 'core' / name) for name in ('carplay.c', 'map.c', 'inside.c', 'inside.h')},
    'resume_after_interruption': True,
}
m.RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
print('WC_MAKE_OK', json.dumps(receipt, ensure_ascii=False))
