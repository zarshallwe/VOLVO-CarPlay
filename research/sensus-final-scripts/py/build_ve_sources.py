import pathlib, json, shutil, hashlib, difflib, re

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
T = R.parent
# Delete obsolete Plan-A draft script so it can never be executed by mistake
stale = T / 'apply_ve_v46.py'
if stale.exists():
    stale.unlink()
    print('Deleted obsolete draft T/apply_ve_v46.py')

UY = R / 'work_UY_V40_final'
VD = R / 'work_VD_V45_final'
UZ = R / 'work_UZ_V41_final'
VE = R / 'work_VE_V46_final'
sha = lambda b: hashlib.sha256(b).hexdigest()

def tree_snap(root):
    out = {}
    for p in root.rglob('*'):
        if p.is_file() and 'out' not in p.relative_to(root).parts and '__pycache__' not in p.parts:
            out[p.relative_to(root).as_posix()] = sha(p.read_bytes())
    return out

uy_snap = tree_snap(UY)
vd_snap = tree_snap(VD)
(R / 've_uy_mother_snapshot.json').write_text(json.dumps(uy_snap, indent=2), encoding='utf-8')
(R / 've_vd_mother_snapshot.json').write_text(json.dumps(vd_snap, indent=2), encoding='utf-8')
print(f'Mother snapshots saved (read-only): UY={len(uy_snap)} files, VD={len(vd_snap)} files')

# Protect historical VBF/ZIP incl. VD (known failed on car, still protect file integrity from overwrite)
prot = []
vd_prev = json.loads((R / 'vd_v45_result.json').read_text(encoding='utf-8'))
prot.append((pathlib.Path(vd_prev['vbf_path']), vd_prev['vbf_sha256']))
prot.append((pathlib.Path(vd_prev['zip_path']), vd_prev['zip_sha256']))
for p, h in prot:
    assert p.is_file() and sha(p.read_bytes()) == h, ('protected historical file changed before VE build', p)

if VE.exists():
    shutil.rmtree(VE)
shutil.copytree(UY, VE, ignore=shutil.ignore_patterns('out', '__pycache__', '.git', '*.pyc'))
print('Fresh VE tree created from pure UY mother:', VE)

manifest = {}

def read_lf(rel):
    return (VE / rel).read_bytes().decode('utf-8'), nl_of((VE / rel).read_bytes().decode('utf-8'))

def nl_of(s):
    return '\r\n' if '\r\n' in s else '\n'

def write_pres(rel, s_lf, nl):
    clean_lf = s_lf.replace('\r\n', '\n')
    (VE / rel).write_bytes(clean_lf.replace('\n', nl).encode('utf-8'))

def rep(rel, old_lf, new_lf, count=1):
    s = read_lf(rel)[0]
    nl = nl_of(s)
    old = old_lf.replace('\n', nl)
    new = new_lf.replace('\n', nl)
    c = s.count(old)
    assert c == count, f'{rel}: anchor count {c} != {count} for:\n{old_lf[:200]}'
    write_pres(rel, s.replace(old, new), nl)
    manifest.setdefault(rel, []).append({'old': old_lf.replace('\n', nl), 'new': new, 'kind': 'pair', 'count': count})

def replace_all_ver(rel, old_s, new_s, expected_min=1):
    s_lf = read_lf(rel)[0].replace('\r\n', '\n')
    c = s_lf.count(old_s)
    assert c >= expected_min, (rel, old_s, c)
    s2 = s_lf.replace(old_s, new_s)
    # store LF pair, apply on LF in inverse verifier too (normalize LF for compare)
    write_pres(rel, s2, nl_of(read_lf(rel)[0]))
    manifest.setdefault(rel, []).append({'old': old_s, 'new': new_s, 'kind': 'lf_all', 'count': c})
    return c

# ---- 1. app.conf / qml / preview ----
rep('app.conf', 'ApplicationName = carplay ultra', 'ApplicationName = CarPlay Ultra')
rep('app.conf', 'Version = 40', 'Version = 46')
rep('app.conf', 'VersionName = 1.0.4-beta', 'VersionName = 1.0.4-VE-V46')
s_ac, nl_ac = read_lf('app.conf')
m = re.search(r'^ViewProcess[ \t]*=[ \t]*SensusCarPlay\.exe[ \t]*(?=\r?$)', s_ac, re.M)
assert m, 'ViewProcess anchor missing'
old_vp = m.group(0)
new_vp = old_vp[:old_vp.index('=') + 1] + ' CarPlayVE.exe'
rep('app.conf', old_vp, new_vp)

rep('qml/main.qml', 'property string version: "V40"', 'property string version: "V46"')
rep('preview.py', "expected_ver = 'V40'", "expected_ver = 'V46'")

# ---- 2. src/main.cpp: UY verbatim + tag literal + ONLY Option-2 pure SetEvent in the 2 keep branches ----
c_tag = replace_all_ver('src/main.cpp', 'UY/V40', 'VE/V46', expected_min=3)
s_m = read_lf('src/main.cpp')[0].replace('\r\n', '\n')
for m2 in re.finditer(r'V40', s_m):
    assert 'UY/V40' in s_m[max(0, m2.start()-4):m2.end()+4], 'unexpected bare V40 in main.cpp'

nudge = '      { HANDLE hk=CreateEventW(0,0,0,L"CarPlayVELogoKick"); if(hk) { SetEvent(hk); CloseHandle(hk); } }   // VE/V46 opt2: pure nudge, no kill'
a_keep_live = '      ihu_log(L"[host] VE/V46 probe(1): live session alive -> KEEP receiver, wake main picture and go full, now=%u joined=%u videoOn=%u idle=%u",st.now,st.joined,videoOnScreen?1u:0u,mainIdleMs);'
a_keep_hs = '      ihu_log(L"[host] VE/V46 probe(1): fresh handshake in progress -> KEEP receiver, age=%u ms",st.ms);'
rep('src/main.cpp', a_keep_live, a_keep_live + '\n' + nudge)
rep('src/main.cpp', a_keep_hs, a_keep_hs + '\n' + nudge)

# ---- 3. src/cpflow.h: UY verbatim + ONLY pure blkA (httpStatusCode/cseqNumber/MapShowUi) & blkB (preSetup helpers) from VD ----
shutil.copyfile(UY / 'src/cpflow.h', VE / 'src/cpflow.h')
c_vd = (VD / 'src/cpflow.h').read_bytes().decode('utf-8').replace('\r\n', '\n')
# In VD cpflow.h order: httpStatusCode, cseqNumber, MapCmd/MapShowUi, THEN preSetup block, THEN LogoGate comment+code.
# Slice cleanly at COMMENT BLOCK BOUNDARIES so preSetup functions appear ONCE and ZERO LogoGate text (even comments) enters.
i1 = c_vd.index('inline unsigned httpStatusCode(')
j1 = c_vd.index('// ---- VD/V45 pre-SETUP zombie connection predicates', i1)
blkA = c_vd[i1:j1]
k1 = j1
k2 = c_vd.index('// ---- VD/V45 Logo / CarPlay entry decision gate', k1)
blkB = c_vd[k1:k2].replace('VD/V45', 'VE/V46')

for sym_once in ('inline unsigned httpStatusCode(', 'inline bool cseqNumber(', 'struct MapShowUi {', 'struct MapCmd {'):
    assert blkA.count(sym_once) == 1, ('blkA uniqueness failed', sym_once, blkA.count(sym_once))
assert 'preSetupLineExpired' not in blkA and 'LogoGate' not in blkA and 'VD/V45' not in blkA
assert blkB.count('inline bool preSetupLineExpired(') == 1 and blkB.count('inline bool lineCountsForFinderJoin(') == 1
assert 'LogoGate' not in blkB and 'VD/V45' not in blkB and 'enum LogoGateAction' not in blkB

ins = ('// ---- VE/V46 Rx-side pure helpers from VD (httpStatusCode, cseqNumber, MapShowUi, preSetup helpers) ----\n'
       + blkA + blkB
       + '// ---- end VE/V46 Rx-side pure helpers ----\n\n')
assert 'LogoGate' not in ins and 'VD/V45' not in ins and 'V45' not in ins
assert ins.count('preSetupLineExpired') == 1 and ins.count('lineCountsForFinderJoin') == 1
assert '// ---- VE/V46 Rx pure helpers' not in (UY / 'src/cpflow.h').read_text(encoding='utf-8')
anchor_lf = 'struct LayoutFullDecision {'
assert (UY / 'src/cpflow.h').read_bytes().decode('utf-8').replace('\r\n', '\n').count(anchor_lf) == 1
s_cf, nl_cf = read_lf('src/cpflow.h')
anchor = anchor_lf.replace('\n', nl_cf)
ins_t = ins.replace('\n', nl_cf)
assert s_cf.count(anchor) == 1
write_pres('src/cpflow.h', s_cf.replace(anchor, ins_t + anchor), nl_cf)
manifest['src/cpflow.h'] = [{'old_lf': (ins_t + anchor).replace(nl_cf, '\n'), 'new_lf': anchor_lf, 'kind': 'restore_lf_block'}]

# ---- 4. Rx / session / finder / dim / sock: VD versions (keep all untested user features verbatim) ----
c_sess = replace_all_ver_src = None
# session.h: VD text with only string/comment tag VD/V45 -> VE/V46
s_sess_raw = (VD / 'src/session.h').read_bytes().decode('utf-8')
nl_s = nl_of(s_sess_raw)
s_sess_lf = s_sess_raw.replace('\r\n', '\n')
cnt_sess = s_sess_lf.count('VD/V45')
assert cnt_sess >= 3, cnt_sess
s_sess_ve = s_sess_lf.replace('VD/V45', 'VE/V46')
(VE / 'src/session.h').write_bytes(s_sess_ve.replace('\n', nl_s).encode('utf-8'))
manifest['src/session.h'] = [{'old_s': 'VD/V45', 'new_s': 'VE/V46', 'kind': 'rev_str_lf', 'count': cnt_sess, 'pre_new': s_sess_lf.count('VE/V46')}]

# receiver.cpp: VD text with CarPlayVDLogoKick -> CarPlayVELogoKick and VD/V45 -> VE/V46
s_rx_raw = (VD / 'src/receiver.cpp').read_bytes().decode('utf-8')
nl_rx = nl_of(s_rx_raw)
s_rx_lf = s_rx_raw.replace('\r\n', '\n')
cnt_ev = s_rx_lf.count('CarPlayVDLogoKick')
assert cnt_ev == 1, cnt_ev
s_rx_lf2 = s_rx_lf.replace('CarPlayVDLogoKick', 'CarPlayVELogoKick')
cnt_rx_tag = s_rx_lf2.count('VD/V45')
assert cnt_rx_tag >= 3, cnt_rx_tag
s_rx_ve = s_rx_lf2.replace('VD/V45', 'VE/V46')
(VE / 'src/receiver.cpp').write_bytes(s_rx_ve.replace('\n', nl_rx).encode('utf-8'))
manifest['src/receiver.cpp'] = [
    {'old_s': 'CarPlayVDLogoKick', 'new_s': 'CarPlayVELogoKick', 'kind': 'rev_str_lf', 'count': cnt_ev, 'pre_new': s_rx_lf.count('CarPlayVELogoKick')},
    {'old_s': 'VD/V45', 'new_s': 'VE/V46', 'kind': 'rev_str_lf', 'count': cnt_rx_tag, 'pre_new': s_rx_lf2.count('VE/V46')},
]

for name in ('finder.h', 'dim.h', 'sock.h'):
    shutil.copyfile(VD / 'src' / name, VE / 'src' / name)
# finder.h & dim_compact.h: copy VD then normalize ONLY comment tag VD/V45 -> VE/V46 (non-comment code proven byte-identical below)
for name in ('finder.h', 'dim_compact.h'):
    raw_vd = (VD / 'src' / name).read_bytes().decode('utf-8')
    nl_f = nl_of(raw_vd)
    raw_lf = raw_vd.replace('\r\n', '\n')
    cnt_f = raw_lf.count('VD/V45')
    assert cnt_f >= 1, (name, cnt_f)
    new_lf = raw_lf.replace('VD/V45', 'VE/V46')
    (VE / 'src' / name).write_bytes(new_lf.replace('\n', nl_f).encode('utf-8'))
    manifest[f'src/{name}'] = [{'old_s': 'VD/V45', 'new_s': 'VE/V46', 'kind': 'rev_vd', 'count': cnt_f, 'pre_new': raw_lf.count('VE/V46')}]

# ---- 5. Byte-exact inverse restoration proofs ----
# For exact-line and lf_all entries in main.cpp, normalize to LF to verify byte equality with UY LF-normalized (or exact raw)
for rel, entries in manifest.items():
    if entries[0]['kind'] == 'rev_vd':
        cur_lf = (VE / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        base_lf = (VD / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        for e in reversed(entries):
            assert cur_lf.count(e['new_s']) == e['count'] + e.get('pre_new', 0)
            cur_lf = cur_lf.replace(e['new_s'], e['old_s'])
        assert cur_lf == base_lf, f'VD-base comment-tag inverse mismatch: {rel}'
    elif rel in ('src/session.h', 'src/receiver.cpp'):
        cur_lf = (VE / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        base_lf = (VD / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        for e in reversed(entries):
            expected = e['count'] + e.get('pre_new', 0)
            assert cur_lf.count(e['new_s']) == expected, (rel, e['new_s'], cur_lf.count(e['new_s']), expected)
            cur_lf = cur_lf.replace(e['new_s'], e['old_s'])
        assert cur_lf == base_lf, f'VD-base inverse mismatch: {rel}'
    elif 'kind' in entries[0] and entries[0]['kind'] == 'restore_lf_block':
        cur_lf = (VE / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        base_lf = (UY / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
        for e in reversed(entries):
            assert cur_lf.count(e['old_lf']) == 1
            cur_lf = cur_lf.replace(e['old_lf'], e['new_lf'], 1)
        assert cur_lf == base_lf, f'UY-base block inverse mismatch: {rel}'
    else:
        cur_raw = (VE / rel).read_bytes().decode('utf-8')
        for e in reversed(entries):
            c = cur_raw.count(e['new'])
            assert c >= e['count'], (rel, 'inverse missing', e['old'][:80], c, e['count'])
            cur_raw = cur_raw.replace(e['new'], e['old'], e['count'])
        assert cur_raw.encode('utf-8') == (UY / rel).read_bytes(), f'UY-base byte-exact inverse mismatch: {rel}'
print('INVERSE RESTORATION PROOF: main.cpp==UY(exact bytes), cpflow.h==UY(exact bytes), session.h/receiver.cpp==VD(LF exact): ALL PASS')

(R / 've_edit_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')

# ---- 6. Hard static red-line gates ----
fmap = lambda r: {p.relative_to(r).as_posix(): p for p in r.rglob('*') if p.is_file() and 'out' not in p.relative_to(r).parts and '__pycache__' not in p.parts}
fu, fv = fmap(UY), fmap(VE)
added, removed = sorted(set(fv)-set(fu)), sorted(set(fu)-set(fv))
changed = sorted(k for k in fu if k in fv and fu[k].read_bytes() != fv[k].read_bytes())
print('ADDED vs UY:', added)
print('REMOVED vs UY:', removed)
print('CHANGED vs UY:', changed)
assert added == ['src/dim_compact.h'] and removed == []
assert changed == sorted(['app.conf', 'preview.py', 'qml/main.qml', 'src/cpflow.h', 'src/dim.h', 'src/finder.h', 'src/main.cpp', 'src/receiver.cpp', 'src/session.h', 'src/sock.h']), changed
strip_c0 = lambda s: re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', s.replace('\r\n', '\n'))
for rel in ('src/finder.h', 'src/dim_compact.h', 'src/dim.h', 'src/sock.h', 'src/session.h', 'src/receiver.cpp'):
    ve_s = (VE / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
    vd_s = (VD / rel).read_bytes().decode('utf-8').replace('\r\n', '\n')
    assert 'VD/V45' not in ve_s and 'V45' not in ve_s, (rel, 'stale V45 tag remains')
    ve_code_cmp = strip_c0(ve_s).replace('CarPlayVELogoKick', 'CarPlayVDLogoKick').replace('VE/V46', 'VD/V45')
    assert ve_code_cmp == strip_c0(vd_s), f'{rel}: NON-COMMENT code differs from VD!'

# Top-level duplicate definition check in cpflow.h (non-comment code)
cf_code_clean = re.sub(r'\s+', ' ', strip_c0((VE / 'src/cpflow.h').read_text(encoding='utf-8')))
from collections import Counter
for label, pat in (('inline fn', r'\binline\s+[A-Za-z_][\w:<>\s\*]*?\s+([A-Za-z_]\w*)\s*\('),
                   ('struct', r'\bstruct\s+([A-Za-z_]\w*)\s*\{'),
                   ('enum', r'\benum\s+([A-Za-z_]\w*)\s*\{')):
    dups = {k: v for k, v in Counter(re.findall(pat, cf_code_clean)).items() if v > 1}
    assert not dups, f'duplicate cpflow.h {label} definitions: {dups}'
print('cpflow.h top-level duplicate symbol gate: ZERO duplicates')

m_txt = (VE / 'src/main.cpp').read_text(encoding='utf-8').replace('\r\n', '\n')
cf_txt = (VE / 'src/cpflow.h').read_text(encoding='utf-8').replace('\r\n', '\n')
sh_txt = (VE / 'src/session.h').read_text(encoding='utf-8').replace('\r\n', '\n')
rx_txt = (VE / 'src/receiver.cpp').read_text(encoding='utf-8').replace('\r\n', '\n')

strip_c = lambda s: re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', s)
for bad in ('IPILib', 'RequestActivate', 'workerRun', 'postWorkerJob', 'LogoGate', 'memset(&p', 'isForeignViewProcess', 'isOwnRxName', 'CarPlayVDLogoKick', 'VD/V45', 'VC/V44'):
    assert bad not in strip_c(m_txt), ('forbidden in main.cpp', bad)
# listReceiverPids must be UY verbatim: no memset, writes p.size=sizeof p inside loop
assert 'p.size=sizeof p;' in m_txt and 'memset(&p' not in m_txt

# cpflow must have zero LogoGate or View-kill helpers, and UY logoRxAction verbatim
for bad in ('LogoGate', 'isOwnRxName', 'isForeignRxProcess', 'isForeignViewProcess', 'isTagViewName', 'sameTapWindow'):
    assert bad not in strip_c(cf_txt), ('forbidden in cpflow.h', bad)
u_cf = (UY / 'src/cpflow.h').read_text(encoding='utf-8').replace('\r\n', '\n')
def cut(s, a, b):
    i = s.index(a); return s[i:s.index(b, i)]
assert cut(cf_txt, 'enum LogoRxAction {', 'struct LayoutFullDecision') .count('logoRxAction') == 1
assert 'logoRxAction(bool rxProcessAlive' in cf_txt

# session.h checks (VD features kept!)
assert 'MapShowUi' in sh_txt and 'preSetupLineExpired' in sh_txt and 'finderJoinedNow' in sh_txt and 'closeStalledPreSetup' in sh_txt
assert 'displayPanels' in sh_txt and 'initialVideoStreams' in sh_txt and 'showsInstruments' in sh_txt
assert 'area(88,42,464,370)' in sh_txt and 'map?30u:50u' in re.sub(r'\s+', '', sh_txt) and 'map?110u:134u' in re.sub(r'\s+', '', sh_txt) and 'map?83u:153u' in re.sub(r'\s+', '', sh_txt)
code_s_ve = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', sh_txt)
assert code_s_ve.count('command("changeModes"') == 1
ch_ns = re.sub(r'\s+', '', cut(sh_txt, 'static bool change(unsigned type) {', 'static void fingers()'))
assert '"resourceID",2u' in ch_ns and 'resourceID",1u' not in ch_ns
for lit in re.findall(r'"([^"\n]*)"', code_s_ve):
    assert 'setNightMode' != lit and 'maneuverLayout' not in lit and lit != 'showETA=no' and not lit.endswith('Aligned') and lit != 'uiContext', ('forbidden literal', lit)
assert 'early(' not in re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', rx_txt)
assert 'CarPlayVELogoKick' in rx_txt and 'CarPlayVDLogoKick' not in rx_txt
assert 'programs::save(' not in re.sub(r'//[^\n]*', '', rx_txt) and 'stick::run(' not in re.sub(r'//[^\n]*', '', rx_txt)

# Audio 4 files + UZ blocks byte-identical
audio_sha = {
    'voice.h': '080438fd4fe60dcc74a2acc7a23a4b32ee9d18c711fbcdd748e3543efdad620a',
    'lent.h':  'ee34c1247a4cd00de6b1a4816903dc73f78289e7834a7556160f4519bc42dd0a',
    'route.h': 'b29ba6adcaad7e628c9393dee81641fbe13b33c22f1df15191b1552397080c79',
    'mix.h':   'c92ff00c902900950dbe34c2eac0ca6f95dddbd48ad243aa7ab9ef9ca62c728e',
}
for n, h in audio_sha.items():
    assert sha((VE / 'src' / n).read_bytes()) == h and sha((UZ / 'src' / n).read_bytes()) == h

def fblock(txt, marker):
    i = txt.index(marker); b = txt.index('{', i); depth = 0
    for j in range(b, len(txt)):
        if txt[j] == '{': depth += 1
        elif txt[j] == '}':
            depth -= 1
            if depth == 0: return txt[i:j+1]
    raise ValueError(marker)
uz_s = (UZ / 'src/session.h').read_text(encoding='utf-8').replace('\r\n', '\n')
for mk in ('static void format(Node *to', 'static void latency(Node *to', 'static bool change(unsigned type) {', 'static void fingers() {', 'struct Sounds {'):
    assert fblock(sh_txt, mk) == fblock(uz_s, mk), mk
for a, b in [('static void format(Node *to', 'static Node *area('), ('struct Sounds {', 'static Line lines[3];'),
             ('    a=w.set(r,"audioLatencies",w.array());', '    a=w.set(r,"extendedFeatures",w.array());')]:
    assert cut(sh_txt, a, b) == cut(uz_s, a, b), (a, b)

# Check non-preprocessor CP_BT_EXE refs in main.cpp (for PE string expectation awareness)
nonpp_bt = [l.strip() for l in strip_c(m_txt).splitlines() if l.strip() and not l.strip().startswith('#') and 'CP_BT_EXE' in l]
print('main.cpp non-preprocessor lines referencing CP_BT_EXE (for awareness):', nonpp_bt)

# diff main.cpp functions to confirm ONLY LogoKeepLive & LogoKeepHandshaking gained 1 SetEvent line
def extract_fn(text, name):
    pat = re.compile(r'^[ \t]*(?:inline\s+|static\s+|virtual\s+)*[A-Za-z_][\w:<>,\s\*&]*\s+\b' + re.escape(name) + r'\s*\(', re.M)
    for mm in pat.finditer(text):
        bpos = text.find('{', mm.end()); scpos = text.find(';', mm.end())
        if bpos != -1 and (scpos == -1 or bpos < scpos):
            s0 = mm.start(); depth = 0
            for i in range(bpos, len(text)):
                if text[i] == '{': depth += 1
                elif text[i] == '}':
                    depth -= 1
                    if depth == 0: return text[s0:i+1]
    raise ValueError(name)
for fn in ('userCarPlayRequest', 'listReceiverPids', 'restartReceiverClean', 'stopOldReceivers', 'tickTakeover', 'onProbe'):
    a_fn = extract_fn(m_txt.replace('VE/V46', 'UY/V40'), fn)
    u_fn = extract_fn((UY/'src/main.cpp').read_text(encoding='utf-8').replace('\r\n', '\n'), fn)
    if fn in ('userCarPlayRequest',):
        cleaned = '\n'.join(l for l in a_fn.splitlines() if 'CarPlayVELogoKick' not in l)
        assert cleaned == u_fn, f'{fn}: non-nudge body differs from UY!'
        added_lines = [l for l in a_fn.splitlines() if 'CarPlayVELogoKick' in l]
        assert len(added_lines) == 2, added_lines
        print(f'{fn}: EXACT UY BODY + EXACTLY 2 NON-BLOCKING SetEvent NUDGES (in LogoKeepLive & LogoKeepHandshaking only): PASS')
    else:
        assert a_fn == u_fn, f'{fn} differs from UY!'
        print(f'{fn}: 100% BYTE-IDENTICAL TO UY: PASS')

print('ALL VE SOURCE STRUCTURAL & BRAND & AUDIO GATES PASSED')
