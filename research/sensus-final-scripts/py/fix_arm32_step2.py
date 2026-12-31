# -*- coding: utf-8 -*-
import os, shutil, subprocess, hashlib, json, sys

SF = r'<LOCAL_USER>\AppData\Local\Temp\sensus_final'
PD = os.path.join(SF, 'patch')
PRIS = r'<LOCAL_USER>\AppData\Local\Temp\sensus_src_104\klusekP-SensusCarPlay-Source-be23a72'
WF = os.path.join(SF, 'work_final')
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'

ap = os.path.join(PD, 'apply_src.py')
a = open(ap, 'r', encoding='utf-8', newline='\n').read()
old_block = """        '  void fitVideo() {\\n'
        '    int pw=place.w,ph=place.h;\\n'
        '    if(pw<=0 || ph<=0) { pw=SCREEN_W; ph=SCREEN_H; }\\n'
        '    const int sw=seen.mainWidth>0?(int)seen.mainWidth:748, sh=seen.mainHeight>0?(int)seen.mainHeight:856;\\n'
        '    int dw,dh;\\n'
        '    if((unsigned long long)pw*(unsigned long long)sh > (unsigned long long)ph*(unsigned long long)sw) {\\n'
        '      dh=ph; dw=(int)((unsigned long long)ph*(unsigned long long)sw/(unsigned long long)sh);\\n'
        '    } else {\\n'
        '      dw=pw; dh=(int)((unsigned long long)pw*(unsigned long long)sh/(unsigned long long)sw);\\n'
        '    }\\n'"""
new_block = """        '  void fitVideo() {\\n'
        '    int pw=place.w,ph=place.h;\\n'
        '    if(pw<=0 || ph<=0) { pw=SCREEN_W; ph=SCREEN_H; }\\n'
        '    unsigned upw=(unsigned)pw, uph=(unsigned)ph, usw=(unsigned)(seen.mainWidth>0?seen.mainWidth:748), ush=(unsigned)(seen.mainHeight>0?seen.mainHeight:856);\\n'
        '    if(upw<1 || upw>8192) upw=SCREEN_W; if(uph<1 || uph>8192) uph=SCREEN_H;\\n'
        '    if(usw<1 || usw>8192) usw=748; if(ush<1 || ush>8192) ush=856;\\n'
        '    int dw,dh;\\n'
        '    if(upw*ush > uph*usw) {\\n'
        '      dh=ph; dw=(int)(uph*usw/ush);\\n'
        '    } else {\\n'
        '      dw=pw; dh=(int)(upw*ush/usw);\\n'
        '    }\\n'"""
assert a.count(old_block) == 1, ('old_block count', a.count(old_block))
a = a.replace(old_block, new_block)
open(ap, 'w', encoding='utf-8', newline='\n').write(a)
print('apply_src.py updated OK')

if os.path.exists(WF):
    shutil.rmtree(WF)
shutil.copytree(PRIS, WF, ignore=shutil.ignore_patterns('out', '.git', '__pycache__'))
if os.path.exists(os.path.join(WF, 'out')):
    shutil.rmtree(os.path.join(WF, 'out'))
r = subprocess.run([sys.executable, '-B', os.path.join(PD, 'apply_src.py'), WF, os.path.join(PD, 'brand_logo_test.png')],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('apply rc=', r.returncode)
print(r.stdout[-1200:])
if r.returncode != 0:
    print(r.stderr[-2000:])
    sys.exit(1)

def canon_digest(root):
    entries = []
    for dp, dn, fn in os.walk(os.path.join(root, 'src')):
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f), root).replace(os.sep, '/')
            entries.append(rel)
    entries.append('qml/main.qml')
    entries.sort()
    lines = []
    for rel in entries:
        h = hashlib.sha256(open(os.path.join(root, rel), 'rb').read()).hexdigest()
        lines.append(rel + ':' + h)
    blob = '\n'.join(lines).encode('utf-8')
    return len(entries), hashlib.sha256(blob).hexdigest()

n, dig = canon_digest(WF)
print(f'WORK_FINAL_PROD_CANON n={n} sha256={dig}')

# ARM build test
env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
b = subprocess.run([VPY, '-B', 'build.py'], cwd=WF, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=280)
print('ARM build rc=', b.returncode)
print('ARM stdout tail:\n', b.stdout[-1500:])
print('ARM stderr tail:\n', b.stderr[-2000:])
pkg = os.path.join(WF, 'out', 'package')
if os.path.exists(pkg):
    for dp, dn, fn in os.walk(pkg):
        for f in sorted(fn):
            fp = os.path.join(dp, f)
            print('PKG:', os.path.relpath(fp, pkg), os.path.getsize(fp))
sys.exit(b.returncode)
