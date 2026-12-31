import pathlib, re, subprocess, sys

VPY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"
T = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp")
R = T / "sensus_final"
VD = R / "work_VD_V45_final"
UZ = R / "work_UZ_V41_final"
TDIR = R / "vd_tests"
TDIR.mkdir(parents=True, exist_ok=True)

norm = lambda s: s.replace('\r\n', '\n')
cf_txt = norm((VD / 'src/cpflow.h').read_text(encoding='utf-8'))
sh_txt = norm((VD / 'src/session.h').read_text(encoding='utf-8'))
mc_txt = norm((VD / 'src/main.cpp').read_text(encoding='utf-8'))
rx_txt = norm((VD / 'src/receiver.cpp').read_text(encoding='utf-8'))
fh_txt = norm((VD / 'src/finder.h').read_text(encoding='utf-8'))
sock_txt = norm((VD / 'src/sock.h').read_text(encoding='utf-8'))
uz_s = norm((UZ / 'src/session.h').read_text(encoding='utf-8'))
qml_txt = norm((VD / 'qml/main.qml').read_text(encoding='utf-8'))
conf_txt = norm((VD / 'app.conf').read_text(encoding='utf-8'))

# ---------- 1. Dead function / symbol absence gates (user explicit requirement) ----------
for sym in ('logoRxAction', 'allowLogoRestart', 'LogoRxAction', 'LogoKeepLive', 'LogoKeepHandshaking', 'LogoRestartClean',
            'startDecision', 'StartAction', 'StartNow', 'KeepHealthyReceiver', 'FinderGate', 'FinderAct', 'MapUrlFlip',
            'MapUrlPrime', 'in.explicitKickPending', 'lastRespawnAtMs'):
    assert sym not in cf_txt, f'dead/buggy symbol still in cpflow.h: {sym}'
assert 'inline bool shouldAutoRetry(' not in cf_txt, 'unused non-Rx shouldAutoRetry still present'
assert 'inline bool shouldAutoRetryRx(' in cf_txt, 'shouldAutoRetryRx must be kept (used by tickTakeover)'

for sym in ('restartingForAudio', 'restartAt', 'saveSettings(', 'restartReceiverClean', 'stopOldReceivers',
            'stopLeftoverBtProcesses', 'RequestDeactivate', 'logoRxAction', 'blueAt', 'blueBeat', 'noFrameActive',
            'noFrameSince', 'lastHalfHealAt', 'halfHeals', 'lastCleanRestartAt'):
    assert sym not in mc_txt, f'dead symbol still in main.cpp: {sym}'
# Non-preprocessor code lines must never reference CP_BT_EXE (so View PE has zero CarPlayVDBt string)
for ln in mc_txt.splitlines():
    ls = ln.strip()
    if not ls.startswith('#'):
        assert 'CP_BT_EXE' not in ls and 'Bt.exe' not in ls, f'Bt EXE reference in main.cpp code: {ls}'

assert 'mapNight' not in sh_txt and 'sendMapCmd(' not in sh_txt
assert 'kamgurgul' not in sh_txt and 'kamgurgul' not in cf_txt
assert 'maneuverLayout' not in sh_txt and 'showETA=no' not in sh_txt and 'topAligned' not in sh_txt and 'rightAligned' not in sh_txt
assert '"setNightMode"' not in sh_txt and '"uiContext"' not in sh_txt
assert 'early()' not in rx_txt and 'if(status.exported==1' not in rx_txt
assert 'programs::save(' not in rx_txt and 'stick::run(' not in rx_txt

# Version / branding hygiene (no stale version strings or lowercase store name in src/qml/app.conf)
for txt, label in [(cf_txt, 'cpflow.h'), (sh_txt, 'session.h'), (mc_txt, 'main.cpp'), (rx_txt, 'receiver.cpp'),
                   (fh_txt, 'finder.h'), (sock_txt, 'sock.h'), (qml_txt, 'main.qml'), (conf_txt, 'app.conf')]:
    for bad in ('VC/V44', 'V44', 'VB/V43', 'VA/V42', 'carplay ultra', 'logoRxAction', '全量深度取证'):
        assert bad not in txt, f'stale/bad string "{bad}" in {label}'
assert 'ApplicationName = CarPlay Ultra' in conf_txt
assert 'Version = 45' in conf_txt
assert 'property string version: "V45"' in qml_txt

# ---------- 2. Logic & structural contract gates ----------
def extract_fn(src, sig):
    i = src.index(sig)
    b = src.index('{', i); depth = 0
    for j in range(b, len(src)):
        if src[j] == '{': depth += 1
        elif src[j] == '}':
            depth -= 1
            if depth == 0: return src[i:j+1]
    raise AssertionError('unbalanced ' + sig)

# User-carPlayRequest: UI thread NEVER sleeps (no 4 s UI freeze)
ucr = extract_fn(mc_txt, 'void userCarPlayRequest(')
assert 'Sleep(' not in ucr and 'sleepInterruptible(' not in ucr, 'Sleep inside userCarPlayRequest UI thread path!'
assert 'raiseOurWindowNow();' in ucr and 'logoGate.decide(in)' in ucr
# lastUserReqAt=nowTick only inside explicitUser block
pre_u, _ = mc_txt.split('lastUserReqAt=nowTick;', 1)
assert pre_u.rstrip().endswith('}'), 'lastUserReqAt=nowTick not inside closing brace of explicitUser block'
# Every non-definition userCarPlayRequest call has explicit 2nd argument
for l in mc_txt.splitlines():
    ls = l.strip()
    if 'userCarPlayRequest(' in ls and not ls.startswith('void userCarPlayRequest(') and not ls.startswith('//'):
        assert ',' in ls.split('userCarPlayRequest(', 1)[1], f'implicit explicitUser call: {ls}'

# workerRun never touches audio air/blue buffers and never calls Qt publish/set/state on worker thread
wr = extract_fn(mc_txt, 'void workerRun()')
for bad in ('.blue', '.air', 'publish(', 'set("', 'state('):
    assert bad not in wr, f'workerRun must not touch {bad}'
assert '__atomic_store_n(&jobBusy,0u,__ATOMIC_RELEASE)' in wr

# finder.h UY own-MAC & 8s/1.5s cadence kept + kick logic correct
assert 'const bool yes=ask(pairing::me.mac);' in fh_txt
assert 'pause=yes ? 8000 : 1500;' in fh_txt
assert 'finder::kick' in rx_txt and 'finder::joined=session::finderJoinedNow(t);' in rx_txt

# sock.h SO_REUSEADDR signature check: WinCE Api struct defines int (*option)(unsigned,int,int,const void*,int) bound to setsockopt
assert 'int (*option)(unsigned,int,int,const void*,int);' in sock_txt
assert 'L"setsockopt"' in sock_txt
assert 'api.option((unsigned)s,0xffff,4,&one,4);' in sock_txt

# session.h suggestUI handlers: HTTP 200 first, onSuggestUI second, NO sendMapShowUI/mapNight direct inside handler blocks
ev_i = sh_txt.index('// then run luka direct showUI intent')
ev_seg = sh_txt[ev_i:ev_i+650]
assert ev_seg.index('answer(events.line,events.c,r,200,0,0,0)') < ev_seg.index('mapShowUi.onSuggestUI(GetTickCount())')
ctl_i = sh_txt.index('// luka-dev alt_on_control("suggestUI")')
ctl_seg = sh_txt[ctl_i:ctl_i+520]
assert ctl_seg.index('answer(line,c,r,200,0,0,0)') < ctl_seg.index('mapShowUi.onSuggestUI(GetTickCount())')
for seg_s in (ev_seg, ctl_seg):
    assert 'sendMapShowUI' not in seg_s and 'setNightMode' not in seg_s

# displays map properties contains showsInstruments; displayLocation = showsInstruments ^ 1 = 0
assert 'w.add(pr,w.text("showsInstruments"));' in sh_txt
assert 'MapUrl[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user"' in sh_txt
assert 'area(88,42,464,370)' in sh_txt

# changeModes screen resourceID=1 never sent; resourceID=2 present
assert sh_txt.count('command("changeModes"') == 1
assert 'w.set(p,"resourceID",1u)' not in sh_txt
assert 'w.set(o,"resourceID",2u)' in sh_txt

# UZ audio source-level byte equality (5 fblock + 3 seg)
def fblock(txt, marker):
    i = txt.index(marker); b = txt.index('{', i); depth = 0
    for j in range(b, len(txt)):
        if txt[j] == '{': depth += 1
        elif txt[j] == '}':
            depth -= 1
            if depth == 0: return txt[i:j+1]
    raise ValueError('unbalanced ' + marker)

def seg(t, a, b):
    i = t.index(a); j = t.index(b, i)
    return t[i:j]

for m in ('static void format(Node *to', 'static void latency(Node *to', 'static bool change(unsigned type) {', 'static void fingers() {', 'struct Sounds {'):
    assert fblock(sh_txt, m) == fblock(uz_s, m), ('audio block vs UZ changed', m)
for a, b in [('static void format(Node *to', 'static Node *area('), ('struct Sounds {', 'static Line lines[3];'),
             ('    a=w.set(r,"audioLatencies",w.array());', '    a=w.set(r,"extendedFeatures",w.array());')]:
    assert seg(sh_txt, a, b) == seg(uz_s, a, b), ('audio seg vs UZ diff', a)

print('Static source contract, dead-code absence & UZ audio byte-identity gates: PASS')

# ---------- 3. Build test_vd_info_plist.cpp from real VD session.h + real UZ session.h slices ----------
def slices_from(s):
    def cut(a, b):
        i = s.index(a); j = s.index(b, i)
        return s[i:j]
    id_decl = cut('static const char MainId[]=', '\n') + '\n'
    url_decl = cut('static const char MapUrl[]=', 'static const char ListType[]')
    dim_decl = cut('enum : unsigned { Width=', '};') + '};\n'
    writer_block = cut('static plist::Writer w;', '#define FINGER')
    hid_block = cut('#define FINGER', 'static char macText[18];')
    info_block = cut('static char macText[18];', '// ---- the lines')
    return 'using plist::Big; using plist::Ref; using plist::Node;\n' + id_decl + url_decl + dim_decl + writer_block + hid_block + info_block

vc_t2 = norm((T / 'vc_tests' / 'test_vc_info_plist.cpp').read_text(encoding='utf-8'))
head = vc_t2[:vc_t2.index('namespace session {')]
ns_vd = 'namespace session {\n' + slices_from(sh_txt) + '\n}\n\n'
ns_uz = 'namespace session_uz {\n' + slices_from(uz_s) + '\n}\n\n'
body = vc_t2[vc_t2.index('\nstatic int failures = 0;'):]

def trep(old, new):
    global body
    assert body.count(old) == 1, f'template anchor count {body.count(old)} != 1:\n{old[:180]}'
    body = body.replace(old, new, 1)

trep('// VC: no per-display nightMode override on map or main (auto day/night)', '// VD: no per-display nightMode override on map or main (auto day/night)')
trep('''            checkRect(r, safe, 168, 34, 304, 380);   // VC/V44 safeArea area(168,34,304,380)''',
     '''            checkRect(r, safe, 88, 42, 464, 370);   // VD/V45 safeArea area(88,42,464,370) -> native width restored''')
body = body.replace('unsigned platterW = sw < 165u ? 165u : (sw > 300u ? 300u : sw);\n            CHECK(platterW == 300u && sh == 380u && sh > 202u);',
                    'unsigned platterW = sw < 165u ? 165u : (sw > 300u ? 300u : sw);\n            CHECK(platterW == 300u && sh == 370u && sh > 202u);')
trep('''            CHECK(r.small(r.get(safe, "originYPixels")) == 34u);
            CHECK(r.small(r.get(safe, "originYPixels")) + sh == 414u);''',
     '''            CHECK(r.small(r.get(safe, "originYPixels")) == 42u);
            CHECK(r.small(r.get(safe, "originYPixels")) + sh == 412u);   // avoids top bar (34) and bottom crop (414)
            // Map lens canvas remains full native 640x480 (only safeArea drawing width widened to 464, card disk still 300 centred)
            CHECK(r.small(r.get(v0, "widthPixels")) == 640u && r.small(r.get(v0, "heightPixels")) == 480u);''')

a_p = body.index('            // VC/V44 Synchronized (luka #148 / #78): properties =')
b_p = body.index('            CHECK(r.is(r.get(d, "name"), "Instrument Cluster"));', a_p)
new_props_url = '''            // VD/V45 Complementary (luka map_view=0 default): properties = ["Instrument Cluster","showsInstruments"] -> showsInstruments=YES -> displayLocation=0
            plist::Ref props = r.get(d, "properties");
            CHECK(props.at != 0 && r.items(props) == 2);
            CHECK(r.is(r.item(props, 0), "Instrument Cluster"));
            CHECK(r.is(r.item(props, 1), "showsInstruments"));
            CHECK(arrHasText(r, props, "showsInstruments"));
            unsigned showsInstruments = arrHasText(r, props, "showsInstruments") ? 1u : 0u;
            unsigned displayLocation = showsInstruments ^ 1u;
            CHECK(displayLocation == 0u);

            // VD/V45 initialURL is klusekP canonical MapUrl (showETA=yes, automatic layout, no layout override)
            CHECK(r.is(r.get(d, "initialURL"), "maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user"));
            CHECK(r.is(r.get(d, "initialURL"), session::MapUrl));
            char iu[256];
            CHECK(r.text(r.get(d, "initialURL"), iu, sizeof iu));
            CHECK(std::strstr(iu, "Aligned") == 0 && std::strstr(iu, "Layout") == 0);
            CHECK(std::strstr(iu, "showETA=yes") != 0);
            CHECK(std::strstr(iu, "showETA=no") == 0);
'''
body = body[:a_p] + new_props_url + body[b_p:]
trep('PASS: VC /info bplist round-trip (displays+displayPanels MainId/MapId, Synchronized properties=[Instrument Cluster] only -> displayLocation=1, no nightMode/appearance override, safeArea 168,34,304x380 -> bottom=414, initialURL=MapUrl showETA=yes no maneuverLayout, audio blocks byte-identical vs UZ)',
     'PASS: VD /info bplist round-trip (displays+displayPanels MainId/MapId, native 640x480@30fps lens + 748x856@50fps main, showsInstruments=YES -> displayLocation=0, full-width safeArea 88,42,464x370 -> bottom=412/right=552, card platter 300 centred at x=170..470, initialURL=klusekP MapUrl showETA=yes auto layout, audio bplist deep-equal vs fresh UZ)')

(TDIR / 'test_vd_info_plist.cpp').write_text(head + ns_vd + ns_uz + body, encoding='utf-8')

# ---------- 4. Compile and run in opt (-O2) and UBSan modes ----------
for name in ['test_vd_cpflow', 'test_vd_info_plist']:
    for mode, extra in [('opt', ['-O2']), ('ubsan', ['-O1', '-g', '-fsanitize=undefined', '-fno-sanitize-recover=all'])]:
        exe = TDIR / f'{name}_{mode}.exe'
        cmd = [VPY, '-m', 'ziglang', 'c++'] + extra + ['-std=c++17', '-Wall', '-Wextra', '-Werror', '-Wframe-larger-than=3900',
               '-I', str(VD / 'src'), str(TDIR / f'{name}.cpp'), '-o', str(exe)]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
        if p.returncode != 0:
            print(f'COMPILE FAIL {name} {mode}:\n{p.stdout}\n{p.stderr}')
            raise SystemExit(1)
        r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
        print(f'--- {name} [{mode}] rc={r.returncode} ---')
        print(r.stdout.strip())
        if r.stderr.strip():
            print('stderr:', r.stderr.strip())
        if r.returncode != 0:
            raise SystemExit(1)
print('ALL VD HOST C++ TESTS PASSED IN NORMAL (opt) AND UBSAN MODES')
