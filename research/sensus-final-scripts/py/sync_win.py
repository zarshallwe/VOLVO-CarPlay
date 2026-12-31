# -*- coding: utf-8 -*-
import os, shutil, subprocess, hashlib, json

SF = r'<LOCAL_USER>\AppData\Local\Temp\sensus_final'
PD = os.path.join(SF, 'patch')

# 1. patch/src/mix.h
mp = os.path.join(PD, 'src', 'mix.h')
m = open(mp, 'r', encoding='utf-8', newline='\n').read()
old_cat = '''        int64_t v=c3;
        v=c2+((v*u)>>14);
        v=c1+((v*u)>>14);
        v=2*(int64_t)y1+((v*u)>>14);
        return clamp16((v+(v<0 ? -1 : 1))/2);'''
assert m.count(old_cat) == 1, 'old_cat count'
new_cat = '''        // P(t) = y1 + 0.5*(c1*t + c2*t^2 + c3*t^3), t = u/16384. Single rounding over exact denominator 2*U^3 (=2^43).
        const int64_t U=16384, U2=U*U, U3=U2*U;
        const int64_t poly=c3*u*u*u + c2*u*u*U + c1*u*U2;
        const int64_t num=(int64_t)y1*2*U3 + poly, den=2*U3;
        return clamp16((num >= 0 ? num + den/2 : num - den/2) / den);'''
open(mp, 'w', encoding='utf-8', newline='\n').write(m.replace(old_cat, new_cat))

# 2. patch/qml/main.qml
qp = os.path.join(PD, 'qml', 'main.qml')
q = open(qp, 'r', encoding='utf-8', newline='\n').read()
assert q.count('"__DISCLAIMER_JSON__"') == 1, 'qml placeholder'
open(qp, 'w', encoding='utf-8', newline='\n').write(q.replace('"__DISCLAIMER_JSON__"', '__DISCLAIMER_JSON__'))

# 3. patch/tests/mix.cpp
tp = os.path.join(PD, 'tests', 'mix.cpp')
s = open(tp, 'r', encoding='utf-8', newline='\n').read()
old = 'for(unsigned base=0;base<2000;base++) {'
assert s.count(old) == 1
s = s.replace(old, 'for(int base=0;base<2000;base++) {')
s2 = s.replace('    printf("catmull 2kHz@48k max err: catmull %.2f vs linear %.2f\\n",maxCat,maxLin);\n',
               '    printf("catmull 2kHz@48k max err: catmull %.2f vs linear %.2f\\n",maxCat,maxLin); fflush(stdout);\n')
assert s2 != s
s = s2
start = s.index('    // 4. Bounded handover window state machine.')
end = s.index('    puts("OK");')
new_sec4 = '''    // 4. Bounded handover window state machine: at most 120 s of quiet-hold, never re-arms itself in a loop after timeout.
    handover::over=0; handover::taking=0; handover::active=0; handover::began=0;
    assert(!handover::holding());
    assert(handover::update(true,false,false,1000) && handover::holding());
    assert(handover::update(true,false,false,1000+110000) && handover::holding());
    assert(!handover::update(true,false,false,1000+120000) && !handover::holding());
    // After expiry it stays off (does not immediately open another 120 s window) while nothing changes:
    assert(!handover::update(true,false,false,200000) && !handover::holding());
    assert(!handover::update(true,false,false,900000) && !handover::holding());
    // A real state change resets it: phone's own session connected, then dropped -> fresh bounded window allowed:
    assert(!handover::update(true,true,false,900100));
    assert(handover::update(true,false,false,900200) && handover::holding());
    // Unplug cable also resets; explicit stop flag also resets:
    assert(!handover::update(false,false,false,900300) && !handover::holding());
    assert(handover::update(true,false,false,950000) && handover::holding());
    assert(!handover::update(true,false,true,950100) && !handover::holding());
    assert(handover::update(true,false,false,960000) && handover::holding());
    handover::over=1;
    assert(!handover::update(true,false,false,960100) && !handover::holding());
    handover::over=0; handover::taking=0; handover::active=0; handover::began=0;

'''
s = s[:start] + new_sec4 + s[end:]
open(tp, 'w', encoding='utf-8', newline='\n').write(s)

# 4. patch/apply_src.py (exact same Python-level edits as applied to /tmp/patch/apply_src.py on VM)
ap = os.path.join(PD, 'apply_src.py')
a = open(ap, 'r', encoding='utf-8', newline='\n').read()

old_voice_frag = """    'static void drop(int i) { Sound &s=area->sound[i]; __atomic_store_n(&s.out,__atomic_load_n(&s.in,__ATOMIC_ACQUIRE),__ATOMIC_RELEASE); plays[i].on=plays[i].started=plays[i].dry=false; plays[i].env=0; }\\n'"""
new_voice_frag = """    'static void drop(int i) { Sound &s=area->sound[i]; __atomic_store_n(&s.out,__atomic_load_n(&s.in,__ATOMIC_ACQUIRE),__ATOMIC_RELEASE); plays[i].on=plays[i].started=plays[i].dry=false; plays[i].env=0; plays[i].lastL=plays[i].lastR=0; }\\n'"""
assert a.count(old_voice_frag) == 1, 'old_voice_frag'
a = a.replace(old_voice_frag, new_voice_frag)

old_bad_fmt = """    '    if(!c || c>2 || from<8000 || from>48000) { p.on=false; p.started=false; p.dry=false; p.env=0; return false; }\\n'"""
new_bad_fmt = """    '    if(!c || c>2 || from<8000 || from>48000) { p.on=false; p.started=false; p.dry=false; p.env=0; p.lastL=p.lastR=0; return false; }\\n'"""
assert a.count(old_bad_fmt) == 1, 'old_bad_fmt'
a = a.replace(old_bad_fmt, new_bad_fmt)

old_und = """    '            for(;k<part;k++) {\\n'
    '                const int g=(p.env*loud)>>8;\\n'
    '                mix[2*k]+=(p.lastL*g)>>8; mix[2*k+1]+=(p.lastR*g)>>8;\\n'
    '                p.env=p.env>4 ? p.env-4 : 0;\\n'
    '                if(p.lastL || p.lastR) anySound=true;\\n'
    '            }\\n'
    '            p.env=0;\\n'"""
new_und = """    '            for(;k<part;k++) {\\n'
    '                const int g=(p.env*loud)>>8;\\n'
    '                mix[2*k]+=(p.lastL*g)>>8; mix[2*k+1]+=(p.lastR*g)>>8;\\n'
    '                if(g && (p.lastL || p.lastR)) anySound=true;\\n'
    '                p.env=p.env>4 ? p.env-4 : 0;\\n'
    '                if(!p.env) p.lastL=p.lastR=0;\\n'
    '            }\\n'"""
assert a.count(old_und) == 1, 'old_und'
a = a.replace(old_und, new_und)

assert a.count('    "await_night(True)\\n"\n') == 1, 'await_night True line'
a = a.replace(
    '    "await_night(True)\\n"\n',
    '    "await_night(True)\\n"\n    "assert l.ask(\'GET\', \'/info\')[\'nightMode\'] is True\\n"\n'
)
assert a.count('    "await_night(False)\\n"\n') == 1, 'await_night False line'
a = a.replace(
    '    "await_night(False)\\n"\n',
    '    "await_night(False)\\n"\n    "assert l.ask(\'GET\', \'/info\')[\'nightMode\'] is False\\n"\n'
)
old_rep = "p = p.replace(teardown_anchor, night_block + teardown_anchor)"
new_rep = "import textwrap\nnight_block_indented = textwrap.indent(night_block, '    ')\np = p.replace(teardown_anchor, night_block_indented + '    ' + teardown_anchor)"
assert a.count(old_rep) == 1, 'old_rep'
a = a.replace(old_rep, new_rep)
open(ap, 'w', encoding='utf-8', newline='\n').write(a)

# 5. Fresh pristine copy -> work_final
vpy = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
wf = os.path.join(SF, 'work_final')
if os.path.exists(wf):
    shutil.rmtree(wf)
pristine = r'<LOCAL_USER>\AppData\Local\Temp\sensus_src_104\klusekP-SensusCarPlay-Source-be23a72'
shutil.copytree(pristine, wf)
r = subprocess.run([vpy, '-B', ap, wf], capture_output=True, text=True)
print('apply rc=', r.returncode, r.stdout.strip())
if r.returncode != 0:
    print(r.stderr)
    raise SystemExit(1)

# 6. Compute CANON69 hash over src/, qml/ (except brand_logo.png), tests/, preview.py
res = {}
for sub in ('src', 'qml', 'tests'):
    for dp, dn, fn in os.walk(os.path.join(wf, sub)):
        for f in sorted(fn):
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, wf).replace('\\', '/')
            if rel.endswith('.pyc') or '__pycache__' in rel:
                continue
            res[rel] = hashlib.sha256(open(p, 'rb').read()).hexdigest()
res['preview.py'] = hashlib.sha256(open(os.path.join(wf, 'preview.py'), 'rb').read()).hexdigest()
canon = '\n'.join(f'{k} {res[k]}' for k in sorted(res) if k != 'qml/brand_logo.png')
canon_sha = hashlib.sha256(canon.encode()).hexdigest()
print('WIN total files=', len(res), 'CANON69_SHA256=', canon_sha)
assert len(res) == 70, len(res)
assert canon_sha == '767b0125e135f9a2b08b773ee986e0b96f02bdad6a0978ab1fdb080b3e7a92ec', 'CANON69 MISMATCH!'

# 7. Print build.py and gold ManifestFile.ini for inspection
print('=== build.py ===')
print(open(os.path.join(wf, 'build.py'), encoding='utf-8', errors='replace').read())
mpath = r'<LOCAL_USER>\AppData\Local\Temp\ui25_ref_unpack\HDD3\Qt\0x000000B9\app\ManifestFile.ini'
mb = open(mpath, 'rb').read()
print('=== gold Manifest bytes head ===', mb[:8], 'CR count=', mb.count(b'\r'), 'LF count=', mb.count(b'\n'))
print(mb.decode('utf-16'))
print('ALL_SYNC_AND_HASH_OK')
