from pathlib import Path
import sys, os, subprocess, difflib, re

wf = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_final')
sys.path.insert(0, str(wf / 'ihu'))
os.chdir(wf)
os.environ['ZIG_GLOBAL_CACHE_DIR'] = str(wf / 'out/zig-cache')
import toolchain

tc = toolchain.Ihu(str(wf / 'ihu/openihu'), str(wf / 'out'))
tc.imports('coredll', [wf / 'ihu/openihu/spec/coredll.spec'])
tc.cxx_imports('qt', wf / 'host/qt.imports')
out = wf / 'out'

def asm(tag):
    rx = f'CarPlay{tag}Rx.exe' if tag else 'SensusCarPlayReceiver.exe'
    bt = f'CarPlay{tag}Bt.exe' if tag else 'SensusCarPlayBluetooth.exe'
    defs = [f'-DCP_RX_EXE=L"{rx}"', f'-DCP_BT_EXE=L"{bt}"'] if tag else []
    sfile = out / f'main_{tag or "def"}.s'
    cmd = tc.cxx + tc.cflags + tc.cxxflags + defs + ['-I', str(wf / 'host'), '-S', 'src/main.cpp', '-o', str(sfile)]
    subprocess.check_call(cmd)
    return sfile.read_text(encoding='utf-8', errors='replace').splitlines()

a = asm(None)
for tag in ('UL', 'UM'):
    b = asm(tag)
    raw_diff = list(difflib.unified_diff(a, b, lineterm='', n=0))
    changed = [ln for ln in raw_diff if ln.startswith(('+', '-')) and not ln.startswith(('+++', '---'))]
    print(f'=== ASM DIFF default vs {tag}: {len(changed)} changed lines ===')
    for ln in changed:
        print(ln[:200])
    # Also diff stripped of data sections: keep only lines inside function bodies (instructions & labels & directives other than string data)
    # Better: filter out .asciz/.ascii/.short string data lines AND section/label lines associated with string literals
    def filter_code(lines):
        out_l = []
        in_str = False
        for ln in lines:
            s = ln.strip()
            # Clang wide strings in ARM Thumb2 are emitted as .short 83, 101, ... or .ascii/.asciz
            if s.startswith('.asciz') or s.startswith('.ascii'):
                continue
            # section switches to .rodata.str... can shift order only if string sizes change; record section headers separately
            out_l.append(ln)
        return out_l
    ca, cb = filter_code(a), filter_code(b)
    cdiff = [ln for ln in difflib.unified_diff(ca, cb, lineterm='', n=0) if ln.startswith(('+', '-')) and not ln.startswith(('+++', '---'))]
    print(f'--- after removing .asciz/.ascii lines: {len(cdiff)} remaining diff lines ---')
    for ln in cdiff[:80]:
        print('  ', ln[:180])
    # Assert no instruction mnemonic line changed
    for ln in changed:
        body = ln[1:].strip()
        assert not re.match(r'^(push|pop|ldr|str|mov|movs|movw|add|adds|sub|subs|bl|b\b|cmp|beq|bne|bx|cbz|cbnz|adr|stm|ldm|vldr|vstr)\b', body), f'INSTRUCTION CHANGED: {ln}'

# Also check main.qml location consistency
q1 = (wf / 'main.qml')
q2 = (wf / 'qml/main.qml')
print('root main.qml exists:', q1.exists(), 'qml/main.qml exists:', q2.exists())
if q1.exists() and q2.exists():
    print('identical:', q1.read_bytes() == q2.read_bytes())
pv = (wf / 'preview.py').read_text(encoding='utf-8')
for ln in pv.splitlines():
    if 'main.qml' in ln or "base =" in ln:
        print('preview.py:', ln[:160])
print('ASM_CHECK_DONE')
