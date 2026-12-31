import pathlib, re

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_VD_V45_final'
UZ = R / 'work_UZ_V41_final'

strip_c = lambda s: re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', lambda m: '\n'*m.group(0).count('\n'), s)

def pp_stack_check(rel, txt):
    stack = []
    for i, ln in enumerate(txt.splitlines(), 1):
        ls = ln.strip()
        if re.match(r'#\s*(ifdef|ifndef|if)\b', ls):
            stack.append((i, ls[:40]))
        elif re.match(r'#\s*(elif|else)\b', ls):
            if not stack: print(f'{rel}:{i} stray #else/#elif', ls)
        elif re.match(r'#\s*endif\b', ls):
            if not stack: print(f'{rel}:{i} stray #endif')
            else: stack.pop()
    if stack: print(f'{rel} unclosed #if:', stack)
    return len(stack) == 0

def brace_check(rel, txt):
    c = strip_c(txt)
    # remove string and char literals
    c = re.sub(r'L?"(?:\\.|[^"\\])*"', '""', c)
    c = re.sub(r"L?'(?:\\.|[^'\\])'", "''", c)
    b = 0
    for ch in c:
        if ch == '{': b += 1
        elif ch == '}': b -= 1
        if b < 0: break
    p = 0
    for ch in c:
        if ch == '(': p += 1
        elif ch == ')': p -= 1
    print(f'{rel}: final brace depth={b}, paren balance={p}')

files = ['src/cpflow.h', 'src/session.h', 'src/main.cpp', 'src/receiver.cpp', 'src/finder.h', 'src/sock.h', 'src/dim_compact.h', 'src/dim.h']
for f in files:
    t = (W / f).read_text(encoding='utf-8')
    pp_stack_check(f, t)
    brace_check(f, t)

# --- Dead member functions & variables in main.cpp TileShell ---
mc = (W / 'src/main.cpp').read_text(encoding='utf-8').replace('\r\n', '\n')
mc_code = strip_c(mc)
print('\n=== main.cpp member function candidates with low occurrence count ===')
# find method defs inside TileShell: lines like "  <type> name(...) {" or "  void name(...) {" or "  static ... name(...) {"
for m in re.finditer(r'^\s{2}(?:static\s+)?(?:bool|void|int|unsigned|DWORD)\s+([A-Za-z_]\w*)\s*\([^;{]*\)\s*\{', mc, re.M):
    name = m.group(1)
    uses = len(re.findall(r'\b' + re.escape(name) + r'\b', mc_code))
    if uses <= 2:
        print(f'  method {name}: occurrences={uses}')

print('\n=== main.cpp member variable declarations and usage counts ===')
for name in ['pressed','keysLogged','blue','blueAt','blueBeat','changedAt','restartAt','restartingForAudio','lastHalfHealAt',
             'halfHeals','noFrameActive','noFrameSince','audioMode','nightModeSet','fullAgain','phone','settle','blank',
             'lastCleanRestartAt','lastMainPicCount','lastMainPicAt','mainNowFirstAt','seenSpawnDoneSeq','lastHygieneAt',
             'jobKind','jobFailFlag','restartInProgress','lastFullBoost','logoGate','lastRxCheckAt','lastRxCheckVal',
             'hiddenSince','userFullAt','lastUserReqAt','manualStop','homeLeft','homeLeftAt','autoStartAt','described','frames']:
    uses = len(re.findall(r'\b' + re.escape(name) + r'\b', mc_code))
    if uses <= 3:
        print(f'  field {name}: occurrences={uses}')

print('\n=== cpflow.h inline function reference counts across ALL src/*.cpp *.h (excluding cpflow.h self & comments) ===')
all_src = {}
for p in (W / 'src').glob('*'):
    if p.suffix in ('.h', '.cpp', '.c'):
        all_src[p.name] = strip_c(p.read_text(encoding='utf-8', errors='ignore').replace('\r\n', '\n'))
cf = all_src['cpflow.h']
for m in re.finditer(r'\b(?:inline\s+)?(?:bool|unsigned|int|void|size_t|LogoRxAction|LayoutFullDecision)\s+([A-Za-z_]\w*)\s*\(', cf):
    name = m.group(1)
    if name in ('decide', 'tick', 'next', 'init', 'clear', 'endGeneration', 'markSent', 'onResponse', 'completeInternal', 'onSuggestUI', 'elapsed', 'noteSpawn', 'respawnCooldownOk'):
        # class methods: check bare call in session.h/main.cpp or method name
        ext = sum(t.count(name + '(') for n, t in all_src.items() if n != 'cpflow.h')
    else:
        ext = sum(len(re.findall(r'\b' + re.escape(name) + r'\b', t)) for n, t in all_src.items() if n != 'cpflow.h')
    print(f'  cpflow::{name}: external file references = {ext}')

print('\n=== session.h mapShowStep + pump body ===')
sh = (W / 'src/session.h').read_text(encoding='utf-8').replace('\r\n', '\n')
k0 = sh.index('// kamgurgul worker pump')
if k0 < 0: k0 = sh.index('mapShowStep')
print(sh[max(0, k0-200):k0+2200])

print('\n=== finder.h kick loop excerpt ===')
fh = (W / 'src/finder.h').read_text(encoding='utf-8').replace('\r\n', '\n')
k1 = fh.index('kicked=1')
print(fh[k1-600:k1+1400])

print('\n=== Stale / legacy string grep across src and qml and app.conf ===')
pats = ['VC/V44', 'V44', 'carplay ultra', 'logoRxAction', 'allowLogoRestart', 'FinderGate', 'FinderAct', 'MapUrlFlip', 'MapUrlPrime',
        'probe(2)', 'probe(3)', 'probe(4)', 'probe(5)', 'probe(6)', 'probe(7)', 'probe(8)', '全量深度取证', '导出日志',
        'topAligned', 'rightAligned', 'maneuverLayout', 'showETA=no', 'kamgurgul', 'carplay ul']
for base_name in ('src', 'qml'):
    for p in sorted((W / base_name).rglob('*')):
        if not p.is_file() or p.suffix not in ('.h', '.cpp', '.c', '.qml'): continue
        t = p.read_text(encoding='utf-8', errors='ignore')
        for i, l in enumerate(t.splitlines(), 1):
            for pat in pats:
                if pat in l:
                    print(f'{p.relative_to(W).as_posix()}:{i} [{pat}]: {l.strip()[:130]}')
                    break
for i, l in enumerate((W / 'app.conf').read_text(encoding='utf-8').splitlines(), 1):
    if 'carplay ultra' in l: print(f'app.conf:{i}: {l}')
