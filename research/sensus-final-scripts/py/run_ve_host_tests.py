import pathlib, re, subprocess

VPY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"
T = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp")
R = T / "sensus_final"
VE = R / "work_VE_V46_final"
UZ = R / "work_UZ_V41_final"
TDIR = R / "ve_tests"
TDIR.mkdir(parents=True, exist_ok=True)

norm = lambda s: s.replace('\r\n', '\n')
cf_txt = norm((VE / 'src/cpflow.h').read_text(encoding='utf-8'))
sh_txt = norm((VE / 'src/session.h').read_text(encoding='utf-8'))
mc_txt = norm((VE / 'src/main.cpp').read_text(encoding='utf-8'))
rx_txt = norm((VE / 'src/receiver.cpp').read_text(encoding='utf-8'))
fh_txt = norm((VE / 'src/finder.h').read_text(encoding='utf-8'))
sock_txt = norm((VE / 'src/sock.h').read_text(encoding='utf-8'))

strip_c = lambda s: re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', s)
code_m, code_cf, code_rx = strip_c(mc_txt), strip_c(cf_txt), strip_c(rx_txt)

# ---------- 1. Source red-lines & brand/version hygiene ----------
for sym in ('IPILib', 'RequestActivate', 'workerRun', 'postWorkerJob', 'LogoGate', 'memset(&p', 'isForeignViewProcess', 'CarPlayVDLogoKick', 'VD/V45', 'VC/V44', 'V45', 'VoCao'):
    assert sym not in code_m, f'forbidden in main.cpp: {sym}'
for sym in ('LogoGate', 'isOwnRxName', 'isForeignRxProcess', 'isForeignViewProcess', 'isTagViewName', 'sameTapWindow'):
    assert sym not in code_cf, f'forbidden in cpflow.h: {sym}'

assert code_m.count('L"CarPlayVELogoKick"') == 2
assert code_rx.count('L"CarPlayVELogoKick"') == 1
assert 'kick' in fh_txt

for txt, label in [(cf_txt, 'cpflow.h'), (sh_txt, 'session.h'), (mc_txt, 'main.cpp'), (rx_txt, 'receiver.cpp'), (fh_txt, 'finder.h'), (sock_txt, 'sock.h'),
                   (norm((VE/'src/dim_compact.h').read_text(encoding='utf-8')), 'dim_compact.h'),
                   (norm((VE/'qml/main.qml').read_text(encoding='utf-8')), 'main.qml'),
                   (norm((VE/'app.conf').read_text(encoding='utf-8')), 'app.conf')]:
    for bad in ('VD/V45', 'VC/V44', 'VB/V43', 'VA/V42', 'carplay ultra', 'VoCao', '全量深度取证'):
        assert bad not in txt, f'stale/bad string "{bad}" in {label}'
assert 'LogoGate' not in cf_txt, 'raw cpflow.h (including comments) still contains LogoGate!'
assert 'V45' not in cf_txt, 'raw cpflow.h still contains V45!'

# Duplicate top-level definition check in cpflow.h non-comment code (inline functions, structs, enums)
code_cf_clean = re.sub(r'\s+', ' ', code_cf)
inline_fns = re.findall(r'\binline\s+[A-Za-z_][\w:<>\s\*]*?\s+([A-Za-z_]\w*)\s*\(', code_cf_clean)
structs = re.findall(r'\bstruct\s+([A-Za-z_]\w*)\s*\{', code_cf_clean)
enums = re.findall(r'\benum\s+([A-Za-z_]\w*)\s*\{', code_cf_clean)
from collections import Counter
for label, lst in (('inline fn', inline_fns), ('struct', structs), ('enum', enums)):
    dups = {k: v for k, v in Counter(lst).items() if v > 1}
    assert not dups, f'duplicate {label} definitions in cpflow.h: {dups}'
print(f'cpflow.h symbol uniqueness: {len(inline_fns)} inline fns, {len(structs)} structs, {len(enums)} enums -> ZERO duplicates', flush=True)

conf_txt = norm((VE / 'app.conf').read_text(encoding='utf-8'))
assert 'ApplicationName = CarPlay Ultra' in conf_txt and re.search(r'(?m)^Version = 46\s*$', conf_txt) and 'VersionName = 1.0.4-VE-V46' in conf_txt
assert 'property string version: "V46"' in (VE / 'qml/main.qml').read_text(encoding='utf-8')
assert "expected_ver = 'V46'" in (VE / 'preview.py').read_text(encoding='utf-8')

uz_s = norm((UZ / 'src/session.h').read_text(encoding='utf-8'))
def fblock(txt, marker):
    i = txt.index(marker); b = txt.index('{', i); depth = 0
    for j in range(b, len(txt)):
        if txt[j] == '{': depth += 1
        elif txt[j] == '}':
            depth -= 1
            if depth == 0: return txt[i:j+1]
    raise ValueError(marker)
def seg(t, a, b):
    i = t.index(a); j = t.index(b, i)
    return t[i:j]
for m in ('static void format(Node *to', 'static void latency(Node *to', 'static bool change(unsigned type) {', 'static void fingers() {', 'struct Sounds {'):
    assert fblock(sh_txt, m) == fblock(uz_s, m), m
for a, b in [('static void format(Node *to', 'static Node *area('), ('struct Sounds {', 'static Line lines[3];'),
             ('    a=w.set(r,"audioLatencies",w.array());', '    a=w.set(r,"extendedFeatures",w.array());')]:
    assert seg(sh_txt, a, b) == seg(uz_s, a, b), a
print('Static source, version/brand hygiene, LogoKick contract & UZ audio byte-identity gates: PASS', flush=True)

# ---------- 2. test_ve_cpflow.cpp ----------
def extract_fn(src, sig):
    i = src.index(sig)
    b = src.index('{', i); depth = 0
    for j in range(b, len(src)):
        if src[j] == '{': depth += 1
        elif src[j] == '}':
            depth -= 1
            if depth == 0: return src[i:j+1]
    raise AssertionError('unbalanced ' + sig)

tc_vd = norm((R / 'vd_tests/test_vd_cpflow.cpp').read_text(encoding='utf-8'))
f_pre = extract_fn(tc_vd, 'static void testPreSetupAndHelpers()')
pre_lines = f_pre.splitlines()
filtered = [l for l in pre_lines if 'sameTapWindow' not in l or l.lstrip().startswith('//')]
filtered = [l for l in pre_lines if 'sameTapWindow' not in l]
f_pre = '\n'.join(l for l in filtered if not l.lstrip().startswith('// sameTapWindow'))
f_pre_clean = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', f_pre)
assert 'sameTapWindow' not in f_pre_clean and sum(1 for l in pre_lines if 'CHECK' in l and 'sameTapWindow' in l) == 3
f_pump = extract_fn(tc_vd, 'static bool pumpStep(')
f_map = extract_fn(tc_vd, 'static void testMapShowUiLuka()')
f_lay = extract_fn(tc_vd, 'static void testLayoutFullDecision()')
for bad in ('LogoGate', 'isOwnRxName', 'isForeign', 'isTagView', 'sameTapWindow'):
    assert bad not in f_pre and bad not in f_pump and bad not in f_map and bad not in f_lay

cpflow_cpp = r'''#include <cstdio>
#include <cstring>
#include <cstdint>
#include <initializer_list>
#include "cpflow.h"

static int failures = 0;
#define CHECK(cond) do { if(!(cond)) { std::printf("FAIL line %d: %s\n", __LINE__, #cond); ++failures; } } while(0)

/*__VD_PURE_TESTS__*/

static void testUyLogoAndMatchers() {
    using namespace cpflow;
    unsigned tested = 0;
    for (int alive=0; alive<2; ++alive)
    for (int now=0; now<2; ++now)
    for (int prob=0; prob<2; ++prob)
    for (int ended=0; ended<2; ++ended)
    for (int recent=0; recent<2; ++recent)
    for (int vid=0; vid<2; ++vid)
    for (unsigned idle : {0u, 9000u, 30000u}) {
        const LogoRxAction a = logoRxAction(alive!=0, now!=0, prob!=0, 3u, 9u, ended?1u:0u, recent!=0, 5000u, 20000u, vid!=0, idle);
        if (alive) {
            CHECK(a != LogoRestartClean);
            CHECK(a == (now ? LogoKeepLive : LogoKeepHandshaking));
        } else {
            CHECK(a == LogoRestartClean);
        }
        ++tested;
    }
    CHECK(tested == 192u);

    const wchar_t *ownRx = L"CarPlayVERx.exe";
    CHECK(nameIsReceiverProcess(L"CarPlayVERx.exe", ownRx));
    CHECK(nameIsReceiverProcess(L"\\HDD3\\Qt\\0x000000B9\\app\\CarPlayVERx.exe", ownRx));
    CHECK(nameIsReceiverProcess(L"carplayverx.EXE", ownRx));
    CHECK(!nameIsReceiverProcess(L"CarPlayVE.exe", ownRx));
    CHECK(!nameIsReceiverProcess(L"CarPlayVERx.exe.tmp", ownRx));
    CHECK(!nameIsReceiverProcess(L"DiPO.exe", ownRx));
    CHECK(!nameIsReceiverProcess(L"SensusCarPlay.exe", ownRx));
    CHECK(!nameIsReceiverProcess(L"CarPlayVEBt.exe", ownRx));
    CHECK(!nameIsReceiverProcess(L"", ownRx));
    CHECK(!nameIsReceiverProcess(L"r", ownRx));
    CHECK(!nameIsReceiverProcess(L"rx.exe", ownRx));
    CHECK(!nameIsReceiverProcess(nullptr, ownRx));

    CHECK(nameIsBtProcess(L"CarPlayVEBt.exe"));
    CHECK(nameIsBtProcess(L"SensusCarPlayBluetooth.exe"));
    CHECK(!nameIsBtProcess(L"CarPlayVE.exe"));
    CHECK(!nameIsBtProcess(L"CarPlayVERx.exe"));
    CHECK(!nameIsBtProcess(L""));
    CHECK(!nameIsBtProcess(nullptr));

    CHECK(shouldAutoRetryRx(true, false, false, false, false, 30000u, 0u));
    CHECK(!shouldAutoRetryRx(true, true, false, false, false, 30000u, 0u));
}

int main() {
    testUyLogoAndMatchers();
    testPreSetupAndHelpers();
    testMapShowUiLuka();
    testLayoutFullDecision();
    if (failures) { std::printf("VE CPFLOW TESTS FAILED: %d\n", failures); return 1; }
    std::printf("PASS: VE cpflow (UY logoRxAction 192-case matrix, UY matchers bounds, preSetup 12s/30s & wrap clocks, MapShowUi watermark + 200k random invariants, layoutFullDecision)\n");
    return 0;
}
'''
cpflow_cpp = cpflow_cpp.replace('/*__VD_PURE_TESTS__*/', f_pre + '\n\n' + f_pump + '\n\n' + f_map + '\n\n' + f_lay)
(TDIR / 'test_ve_cpflow.cpp').write_text(cpflow_cpp, encoding='utf-8')

# ---------- 3. test_ve_info_plist.cpp ----------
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

vd_t = norm((R / 'vd_tests/test_vd_info_plist.cpp').read_text(encoding='utf-8'))
a_ns = vd_t.index('namespace session {')
b_ns = vd_t.index('\n}\n\nnamespace session_uz {', a_ns) + 3
ns_ve = 'namespace session {\n' + slices_from(sh_txt) + '\n}\n'
info_cpp = (vd_t[:a_ns] + ns_ve + vd_t[b_ns:]).replace('VD /info bplist', 'VE /info bplist')
(TDIR / 'test_ve_info_plist.cpp').write_text(info_cpp, encoding='utf-8')

# ---------- 4. test_ve_toolhelp.cpp (REAL listReceiverPids from VE main.cpp, byte-exact extraction) ----------
list_fn = extract_fn(mc_txt, 'static bool listReceiverPids(')
assert 'memset' not in list_fn and 'p.size=sizeof p;' in list_fn

toolhelp_cpp = r'''#include <cstdio>
#include <cstring>
#include <cstdint>
#include <cstddef>
#include <initializer_list>
#include <cwchar>
#include <vector>
#include "cpflow.h"

using DWORD = unsigned long;
using BOOL = int;
using HANDLE = void*;
#define INVALID_HANDLE_VALUE ((HANDLE)(intptr_t)-1)
#define CP_RX_EXE L"CarPlayVERx.exe"
static_assert(sizeof(wchar_t) == 2, "WinCE wchar_t must be 2 bytes");

struct EntLayout { DWORD size,usage,id,heap,module,threads,parent; int priority; DWORD flags; wchar_t exe[260]; DWORD base,key; };

static DWORD selfPid() { return 1000u; }
static HANDLE LoadLibraryW(const wchar_t*) { return (HANDLE)(intptr_t)0x1234; }

struct MockProc { DWORD pid; const wchar_t *exe; };
static std::vector<MockProc> g_procs;
static int nextCallCount = 0, shutCallCount = 0;

static void fillEnt(void *vp, unsigned idx) {
    DWORD *d = (DWORD*)vp;
    d[0] = (DWORD)sizeof(EntLayout);
    d[offsetof(EntLayout, id) / sizeof(DWORD)] = g_procs[idx].pid;
    wchar_t *ex = (wchar_t*)((unsigned char*)vp + offsetof(EntLayout, exe));
    int i = 0;
    for (; i < 259 && g_procs[idx].exe[i]; ++i) ex[i] = g_procs[idx].exe[i];
    ex[i] = 0;   // MUST NUL-terminate at current length!
}

static HANDLE mockSnap(DWORD, DWORD) { return (HANDLE)(intptr_t)0x5555; }
static BOOL mockShut(HANDLE) { ++shutCallCount; return 1; }
static BOOL mockFirst(HANDLE, void *vp) {
    if (g_procs.empty()) return 0;
    fillEnt(vp, 0);
    DWORD *d = (DWORD*)vp;
    d[offsetof(EntLayout, key) / sizeof(DWORD)] = 1u;  // cursor index of NEXT process lives in key
    return 1;
}
static BOOL mockNext(HANDLE, void *vp) {
    ++nextCallCount;
    DWORD *d = (DWORD*)vp;
    const unsigned idx = d[offsetof(EntLayout, key) / sizeof(DWORD)];
    if (idx >= g_procs.size()) return 0;
    fillEnt(vp, idx);
    d[offsetof(EntLayout, key) / sizeof(DWORD)] = idx + 1u;
    return 1;
}
static void* GetProcAddressW(HANDLE, const wchar_t *name) {
    if (!wcscmp(name, L"CreateToolhelp32Snapshot")) return reinterpret_cast<void*>(reinterpret_cast<uintptr_t>(&mockSnap));
    if (!wcscmp(name, L"CloseToolhelp32Snapshot")) return reinterpret_cast<void*>(reinterpret_cast<uintptr_t>(&mockShut));
    if (!wcscmp(name, L"Process32First")) return reinterpret_cast<void*>(reinterpret_cast<uintptr_t>(&mockFirst));
    if (!wcscmp(name, L"Process32Next")) return reinterpret_cast<void*>(reinterpret_cast<uintptr_t>(&mockNext));
    return nullptr;
}

/*__LIST_FN__*/

int main() {
    static_assert(offsetof(EntLayout, key) == 560 && sizeof(EntLayout) == 564, "Ent layout check");
    g_procs = {
        {1000u, L"CarPlayVERx.exe"},
        {2001u, L"CarPlayVERx.exe"},
        {2002u, L"SensusCarPlay.exe"},
        {2003u, L"CarPlayVE.exe"},
        {2004u, L"DiPO.exe"},
        {2005u, L"CarPlayVDRx.exe"},
        {2006u, L"SensusCarPlayBluetooth.exe"},
        {2007u, L"CarPlayVEBt.exe"},
        {2008u, L"System"},
        {2010u, L"SensusCarPlayReceiver.exe"},
    };
    nextCallCount = shutCallCount = 0;
    DWORD pids[16] = {}; unsigned cnt = 0;
    const bool ok = realListWrapper(pids, 16, cnt);
    bool has2001=false, has2005=false, has2010=false;
    for (unsigned k=0; k<cnt; ++k) { if (pids[k]==2001u) has2001=true; if (pids[k]==2005u) has2005=true; if (pids[k]==2010u) has2010=true; }
    if (!ok || nextCallCount > 20 || shutCallCount != 1 || cnt != 3 || !has2001 || !has2005 || !has2010) {
        std::printf("FAIL listReceiverPids: ok=%d nextCalls=%d shut=%d cnt=%u p0=%u p1=%u p2=%u\n", (int)ok, nextCallCount, shutCallCount, (unsigned)cnt, (unsigned)pids[0], (unsigned)pids[1], (unsigned)pids[2]);
        return 1;
    }
    const int uyNextCalls = nextCallCount;

    // Falsification control: VD's exact loop with memset(&p,0,sizeof p) before nextFn on identical cursor model
    EntLayout p;
    std::memset(&p, 0, sizeof p); p.size = sizeof p;
    unsigned vdIter = 0;
    HANDLE h = mockSnap(0, 0);
    if (mockFirst(h, &p)) {
        bool more = true;
        while (more && vdIter < 5000u) {
            ++vdIter;
            std::memset(&p, 0, sizeof p);   // VD bug line
            p.size = sizeof p;
            more = mockNext(h, &p) != 0;
        }
    }
    if (vdIter < 5000u) {
        std::printf("FAIL falsification control: VD memset loop terminated early at %u\n", vdIter);
        return 2;
    }
    // Empty snapshot termination check
    g_procs.clear(); nextCallCount = 0; cnt = 0;
    if (!realListWrapper(pids, 16, cnt) || cnt != 0 || nextCallCount != 0) { std::printf("FAIL empty snapshot\n"); return 3; }

    std::printf("PASS: real UY listReceiverPids terminates on cursor model (nextCalls=%d for 9 procs, all target Rx PIDs once, self & View excluded, empty snapshot 0 loops); VD memset loop stuck >%u iters on identical model\n", uyNextCalls, vdIter);
    return 0;
}
'''
toolhelp_cpp = toolhelp_cpp.replace('/*__LIST_FN__*/', list_fn + '\n\nstatic bool realListWrapper(DWORD *p, unsigned m, unsigned &c) { return listReceiverPids(p, m, c, false); }')
(TDIR / 'test_ve_toolhelp.cpp').write_text(toolhelp_cpp, encoding='utf-8')

# ---------- 5. test_ve_ucr.cpp (REAL userCarPlayRequest from VE main.cpp) ----------
ucr_fn = extract_fn(mc_txt, 'void userCarPlayRequest(')
ucr_test_cpp = r'''#include <cstdio>
#include <cstring>
#include <cstdint>
#include <string>

using DWORD = unsigned long;
using BOOL = int;
using HANDLE = void*;

static DWORD g_now = 100000u;
static DWORD GetTickCount() { return g_now; }
static int sleepCalls = 0;
static void Sleep(DWORD) { ++sleepCalls; }
static void ihu_log(const wchar_t*, ...) {}
#define CP_RX_EXE L"CarPlayVERx.exe"
#include "cpflow.h"

static void set(const char*, int) {}

namespace check {
struct Status { unsigned now=0, problem=0, step=0, ended=0, ms=0, main=0, joined=0; };
static const unsigned StepDone=9;
}
namespace shared {
struct Area { unsigned stop=0, wantMain=0; check::Status status; };
static Area areaObj;
static Area *area = nullptr;
}
namespace hw {
struct MotionFlagT { unsigned v=0; unsigned get() const { return v; } };
struct MotionObjT { MotionFlagT ready; };
static MotionObjT motion;
}

static struct WatchT { unsigned v=0; unsigned get() const { return v; } } watching;
static bool liveShown=false, resumed=false, homeLeft=false, manualStop=false, blue=false;
static DWORD homeLeftAt=0, userFullAt=0, autoFullUntil=0, lastFullBoost=0, lastSpawnAt=0, lastCleanRestartAt=0, lastMainPicAt=0, mainNowFirstAt=0;
static unsigned running=4;
static const int FULL=4;
static struct LastT { int state=FULL; } last;
static struct WholeT { int touches=0; void touched(DWORD) { ++touches; } } whole;
static int askFullCalls=0;
static void askFull() { ++askFullCalls; }
static void state(int) {}
static int restartCleanCalls=0;
static bool restartReceiverClean(bool) { ++restartCleanCalls; return true; }
static bool g_rxAlive=false;
static bool rxProcessAlive(bool) { return g_rxAlive; }

static int g_createEventCalls=0, g_setEventCalls=0, g_closeHandleCalls=0;
static std::string g_lastEventName;
static HANDLE mockCreateEventW(void*, int, int, const wchar_t *name) {
    ++g_createEventCalls;
    std::string s; for (const wchar_t *p=name; p && *p; ++p) s += (char)*p;
    g_lastEventName = s;
    return (HANDLE)(intptr_t)0x7777;
}
static BOOL mockSetEvent(HANDLE h) { if ((intptr_t)h != 0x7777) return 0; ++g_setEventCalls; return 1; }
static BOOL CloseHandle(HANDLE h) { if ((intptr_t)h != 0x7777) return 0; ++g_closeHandleCalls; return 1; }
#define CreateEventW mockCreateEventW
#define SetEvent mockSetEvent

static int failures = 0;
#define CHECK(c) do { if(!(c)) { std::printf("FAIL UCR line %d: %s\n", __LINE__, #c); ++failures; } } while(0)

/*__UCR_FN__*/

int main() {
    // Case A: Rx alive, live session (LogoKeepLive)
    shared::areaObj = shared::Area{}; shared::area = &shared::areaObj;
    check::Status st; st.now=1; st.joined=2; st.ms=5000; shared::area->status=st;
    g_rxAlive=true; running=4; last.state=2; homeLeft=false; manualStop=false; blue=false;
    lastCleanRestartAt=0; restartCleanCalls=0; sleepCalls=0; askFullCalls=0;
    g_createEventCalls=g_setEventCalls=g_closeHandleCalls=0;
    userCarPlayRequest(true);
    CHECK(restartCleanCalls==0);
    CHECK(g_setEventCalls==1 && g_createEventCalls==1 && g_closeHandleCalls==1);
    CHECK(g_lastEventName == "CarPlayVELogoKick");
    CHECK(sleepCalls==0);
    CHECK(shared::area->wantMain==1 && resumed);
    CHECK(askFullCalls==1);

    // Case B: Rx alive, handshaking (LogoKeepHandshaking)
    shared::areaObj = shared::Area{}; st = check::Status{}; st.now=0; st.ms=3000; shared::area->status=st;
    last.state=2; lastCleanRestartAt=0; restartCleanCalls=0; sleepCalls=0; askFullCalls=0; blue=false;
    g_createEventCalls=g_setEventCalls=g_closeHandleCalls=0;
    userCarPlayRequest(true);
    CHECK(restartCleanCalls==0);
    CHECK(g_setEventCalls==1 && g_createEventCalls==1 && g_closeHandleCalls==1);
    CHECK(sleepCalls==0);

    // Case C: Rx dead (LogoRestartClean) -> UY clean restart runs, ZERO LogoKick SetEvent in restart branch
    g_rxAlive=false; last.state=2; lastCleanRestartAt=0; restartCleanCalls=0; sleepCalls=0; blue=false;
    g_createEventCalls=g_setEventCalls=g_closeHandleCalls=0;
    userCarPlayRequest(true);
    CHECK(restartCleanCalls==1);
    CHECK(g_setEventCalls==0 && g_createEventCalls==0);

    if (failures) { std::printf("UCR TEST FAILED (%d)\n", failures); return 1; }
    std::printf("PASS: real VE userCarPlayRequest -> KeepLive & KeepHandshaking emit EXACTLY 1 non-blocking SetEvent on CarPlayVELogoKick with 0 restarts & 0 Sleep; LogoRestartClean does 1 UY restart and 0 LogoKick\n");
    return 0;
}
'''
ucr_test_cpp = ucr_test_cpp.replace('/*__UCR_FN__*/', ucr_fn)
(TDIR / 'test_ve_ucr.cpp').write_text(ucr_test_cpp, encoding='utf-8')

# Compile & run all 4 test programs in opt and UBSan modes
for name in ('test_ve_cpflow', 'test_ve_info_plist', 'test_ve_toolhelp', 'test_ve_ucr'):
    for mode, extra in [('opt', ['-O2']), ('ubsan', ['-O1', '-g', '-fsanitize=undefined', '-fno-sanitize-recover=all'])]:
        exe = TDIR / f'{name}_{mode}.exe'
        cmd = [VPY, '-m', 'ziglang', 'c++'] + extra + [
            '-std=c++17', '-Wall', '-Wextra', '-Wno-unused-parameter', '-Wno-unused-function', '-Werror', '-Wframe-larger-than=3900',
            '-I', str(VE / 'src'), str(TDIR / f'{name}.cpp'), '-o', str(exe)
        ]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
        if p.returncode != 0:
            print(f'COMPILE FAIL {name} {mode}:\n{p.stdout}\n{p.stderr}')
            raise SystemExit(1)
        r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
        print(f'--- {name} [{mode}] rc={r.returncode} ---\n{r.stdout.strip()}', flush=True)
        if r.stderr.strip():
            print('stderr:', r.stderr.strip(), flush=True)
        if r.returncode != 0:
            raise SystemExit(1)
print('ALL VE HOST C++ UNIT/SLICE TESTS PASSED IN OPT AND UBSAN MODES', flush=True)
