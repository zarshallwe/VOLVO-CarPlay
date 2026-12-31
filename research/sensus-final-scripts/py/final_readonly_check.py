from pathlib import Path
import subprocess

d = Path(r'<LOCAL_USER>\Desktop\CarPlay_安装修复_UL_UM')
files = sorted(p.name for p in d.iterdir())
print('DELIV dir files:', files)
assert files == sorted(['31667039UL.vbf', '31667039UM.vbf', '安装步骤_先看.txt'])

py = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
vb = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
for nm in ('31667039UL.vbf', '31667039UM.vbf'):
    r = subprocess.run([py, '-B', vb, 'info', str(d / nm)], capture_output=True, text=True)
    assert r.returncode == 0 and 'checksums, offsets and sizes all agree' in r.stdout
    lines = [ln.strip() for ln in r.stdout.splitlines() if any(k in ln for k in ('sw_version', 'sw_part_number', 'N=', 'Z='))]
    print(nm, 'vbf.py info OK:', lines[:4])

lg = Path(r'<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md').read_bytes()
assert lg[:3] != b'\xef\xbb\xbf' and b'\n' not in lg.replace(b'\r\n', b'')
sec_marker = '## 安装失败（“老问题”）修复包：全新专属 EXE 名 + 纯 ASCII 文件名（2026-12-29）— UL / UM 最新有效安装包'.encode('utf-8')
assert lg.count(sec_marker) == 1, lg.count(sec_marker)
print('LEDGER append count == 1, UTF-8 no BOM CRLF OK')
