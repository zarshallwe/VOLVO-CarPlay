import sys, os, re, subprocess, shutil, types
from pathlib import Path

ROOT = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
WF = ROOT / "work_final"
PY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"
out_dir = ROOT / "uq_v32_unit"
if out_dir.exists():
    shutil.rmtree(out_dir)
out_dir.mkdir(parents=True)

def match_brace(s, open_pos):
    depth = 0
    i = open_pos
    in_str = None
    while i < len(s):
        ch = s[i]
        if in_str:
            if ch == "\\":
                i += 2; continue
            if ch == in_str:
                in_str = None
            i += 1; continue
        if ch in ('"', "'"):
            in_str = ch; i += 1; continue
        if ch == "/" and i+1 < len(s) and s[i+1] == "/":
            j = s.find("\n", i)
            i = len(s) if j < 0 else j
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise RuntimeError("unmatched brace")

# ---------- STEP A: cpflow Host unit test ----------
print("=== STEP A: cpflow unit test ===", flush=True)
cpflow_exe = out_dir / "test_cpflow.exe"
r = subprocess.run([PY, "-m", "ziglang", "c++", "-O2", "-std=c++17", "-I" + str(WF), str(ROOT / "test_cpflow_uq.cpp"), "-o", str(cpflow_exe)], capture_output=True, text=True)
if r.returncode != 0:
    print(r.stdout); print(r.stderr); raise SystemExit("cpflow compile FAILED")
r2 = subprocess.run([str(cpflow_exe)], capture_output=True, text=True)
print("cpflow stdout:", r2.stdout.strip())
print("cpflow stderr:", r2.stderr.strip()[:500])
assert r2.returncode == 0 and "PASSED" in r2.stdout, "cpflow tests FAILED"
print("STEP A PASS", flush=True)

# ---------- STEP B: real watch() + half-open heal segment from main.cpp ----------
print("=== STEP B: real watch() & half-open heal simulation ===", flush=True)
main_src = (WF / "src" / "main.cpp").read_text(encoding="utf-8")
wpos = main_src.index("  void watch() {")
wend = match_brace(main_src, main_src.index("{", wpos))
watch_code = main_src[wpos:wend+1]
assert "Never hide the launch screen into an empty black screen" in watch_code

hstart_marker = "    if(shown && last.state==FULL && !manualStop && blue!=1 && libraries::state!=libraries::Working && nowStreaming && !liveShown && watching.get()) {"
hstart = main_src.index(hstart_marker)
hend = match_brace(main_src, hstart + main_src[hstart:].index("{"))
# include the trailing else { ... } after the closing brace
after = main_src[hend+1:hend+40]
m_else = re.match(r"\s*else\s*\{", main_src[hend+1:])
assert m_else, "expected else block after heal if"
else_open = main_src.index("{", hend+1)
else_end = match_brace(main_src, else_open)
heal_code = main_src[hstart:else_end+1]
assert "halfHeals<3" in heal_code and "20000u" in heal_code and "60000u" in heal_code

harness = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vector>
using U = unsigned int;
using DWORD = unsigned int;

static DWORD g_now = 0;
DWORD GetTickCount() { return g_now; }

#define CP_HOST_FIX 1
#define FULL 5
static void ihu_log(const wchar_t*, ...) {}

struct Counter {
    U v = 0;
    U get() const { return v; }
    void put(U x) { v = x; }
};
struct AreaStatus { U now=0, magic=0, run=0, step=0; };
struct Area { AreaStatus status; U wantMain=0; };
namespace check { static const U Magic = 0x12345678u; static const U StepDone = 9u; }
namespace shared { static Area *area = nullptr; }
namespace hw {
    static Counter ended, broken, motion_dummy;
    struct Motion { Counter active, ready, drawn, takes; } motion;
}
static Counter watching;
static bool resumed = false;
static DWORD rxSpawnCount = 0;

struct QQuickWindow { void update() {} };
struct QWindow { void update() {} };
struct FakeView { template<typename T> QQuickWindow* as() { static QQuickWindow w; return &w; } };
struct LastState { int state = 1; };

struct Shell {
    FakeView *view = nullptr;
    int running = 0;
    bool shown = false;
    LastState last;
    int mainError = 0;
    int blue = 0;
    bool manualStop = false;
    bool liveShown = false; bool noFrameActive = false;
    DWORD decWantAt = 0, decReaskAt = 0, noFrameSince = 0, lastHalfHealAt = 0;
    unsigned halfHeals = 0;
    int setPlayingVal = 0, setCount = 0;
    int restartCount = 0;

    void fitVideo() {}
    void set(const char *k, int v) { if(strcmp(k,"playing")==0) { setPlayingVal=v; setCount++; } }
    bool restartReceiverClean(bool air) { restartCount++; rxSpawnCount++; (void)air; return true; }

__WATCH_CODE__

    void healTick(DWORD now, U nowStreamingFlag) {
        const U nowStreaming = nowStreamingFlag;
__HEAL_CODE__
    }
};
namespace libraries { static int state = 0; static const int Working = 1; }

static Area g_area;
static FakeView g_view;
static int failures = 0;
#define EXPECT(c, msg) do { if(!(c)) { printf("FAIL: %s (now=%u ms)\n", msg, g_now); failures++; } } while(0)

int main() {
    shared::area = &g_area;
    Shell s;
    s.view = &g_view;
    s.shown = true;
    s.last.state = FULL;
    s.running = 1;
    g_area.status.magic = check::Magic;
    g_area.status.run = 1;
    g_area.status.step = 5; // not StepDone

    // Scenario 1: just got in car, wireless phone not in RECORD yet (status.now=0). 60s full screen: never black.
    g_now = 0; g_area.status.now = 0; hw::motion.active.put(0); hw::motion.ready.put(0); watching.put(0);
    s.liveShown = false; s.halfHeals = 0; s.noFrameActive = false; s.noFrameSince = 0; s.lastHalfHealAt = 0;
    for(U ms=0; ms<=60000u; ms+=100u) {
        g_now = ms;
        s.watch();
        EXPECT(s.setPlayingVal == 0, "S1 status.now=0 playing must stay 0 (logo visible)");
    }
    printf("S1 (status.now=0 60s): playing stayed 0, logo always visible -> PASS\n");

    // Scenario 2: RECORD arrived (status.now=1) but 110 stream never sends frames. 35s full screen.
    g_now = 0; g_area.status.now = 1; hw::motion.active.put(0); hw::motion.ready.put(0); hw::motion.drawn.put(0);
    hw::ended.put(0); hw::broken.put(0); watching.put(0);
    s.liveShown = false; s.decWantAt = 0; s.decReaskAt = 0; s.noFrameActive = false; s.noFrameSince = 0; s.lastHalfHealAt = 0; s.halfHeals = 0; s.restartCount = 0;
    s.setPlayingVal = 0;
    int reaskFirstMs = -1;
    bool sawWantMain = false;
    for(U ms=0; ms<=35000u; ms+=100u) {
        g_now = ms;
        s.watch();
        if(g_area.wantMain) { sawWantMain = true; if(reaskFirstMs<0) reaskFirstMs = (int)ms; g_area.wantMain = 0; }
        EXPECT(s.setPlayingVal == 0, "S2 playing must stay 0 throughout missing 110 stream (NO black screen possible)");
        // Heal runs on timer AFTER watch(); clear cooldown simulation only via real restart (lastHalfHealAt set by heal itself)
        // To avoid restart resetting decWantAt counters unexpectedly in the test shell, capture heal separately below.
        s.healTick(ms, 1);
        if(ms >= 20000u && ms < 80000u) {
            // first heal expected near 20s
        }
    }
    EXPECT(sawWantMain && reaskFirstMs >= 7900 && reaskFirstMs <= 8300, "S2 wantMain re-ask triggered around 8s");
    EXPECT(s.restartCount >= 1 && s.restartCount <= 2, "S2 half-open auto heal restarted cleanly (bounded count)");
    printf("S2 (RECORD but no 110 stream 35s): playing always 0, reask at %d ms, bounded heals=%d -> PASS\n", reaskFirstMs, s.restartCount);

    // Scenario 2b: verify heal cooldown explicitly without watch() interference (20s -> 1st, 2nd NOT before +60s, max 3).
    Shell h;
    h.view = &g_view; h.shown = true; h.last.state = FULL; h.running = 1;
    watching.put(1); h.liveShown = false; h.manualStop = false; h.blue = 0;
    h.noFrameActive = false; h.noFrameSince = 0; h.lastHalfHealAt = 0; h.halfHeals = 0; h.restartCount = 0;
    std::vector<int> healTimes;
    for(U ms=0; ms<=240000u; ms+=100u) {
        g_now = ms;
        int before = h.restartCount;
        h.healTick(ms, 1);
        if(h.restartCount != before) healTimes.push_back((int)ms);
        EXPECT(h.liveShown == false, "S2b liveShown false");
    }
    EXPECT(healTimes.size() == 3, "S2b max 3 auto heals (no infinite loop)");
    if(healTimes.size() == 3) {
        EXPECT(healTimes[0] == 20000, "S2b first heal at 20s");
        EXPECT(healTimes[1] == healTimes[0]+60000, "S2b second heal at exact +60s cooldown");
        EXPECT(healTimes[2] == healTimes[1]+60000, "S2b third heal at exact +60s cooldown");
    }
    printf("S2b (pure half-open timeline): heal timestamps(ms) = %d, %d, %d (total %zu, capped at 3) -> PASS\n",
           healTimes.size()>0?healTimes[0]:-1, healTimes.size()>1?healTimes[1]:-1, healTimes.size()>2?healTimes[2]:-1, healTimes.size());

    // Scenario 3: status.now=1, phone delivers 110 stream at 3.5s -> playing becomes 1 on that exact tick and stays 1.
    g_now = 0; g_area.status.now = 1; hw::motion.active.put(0); hw::motion.ready.put(0); hw::motion.drawn.put(0);
    hw::ended.put(0); hw::broken.put(0); watching.put(0);
    s.liveShown = false; s.decWantAt = 0; s.decReaskAt = 0; s.noFrameActive = false; s.noFrameSince = 0; s.lastHalfHealAt = 0; s.halfHeals = 0; s.restartCount = 0;
    s.setPlayingVal = 0;
    int playingFirstMs = -1;
    bool stableAfterFirst = true;
    for(U ms=0; ms<=60000u; ms+=100u) {
        g_now = ms;
        if(ms == 3500u) { hw::motion.active.put(1); hw::motion.ready.put(1); }
        if(ms == 20000u) { hw::motion.ready.put(0); } // static map: no new frame for a while -> must NOT flicker!
        s.watch();
        s.healTick(ms, 1);
        if(ms < 3500u) EXPECT(s.setPlayingVal == 0, "S3 before first frame playing must be 0");
        if(ms >= 3500u && playingFirstMs < 0) { if(s.setPlayingVal == 1) playingFirstMs = (int)ms; }
        if(playingFirstMs >= 0 && ms > (U)playingFirstMs && s.setPlayingVal != 1) stableAfterFirst = false;
    }
    EXPECT(playingFirstMs == 3500, "S3 playing turned 1 at exact first decoded frame tick");
    EXPECT(stableAfterFirst, "S3 once live, playing stays 1 even when ready temporarily drops (no flicker)");
    EXPECT(s.restartCount == 0, "S3 zero false heals while live");
    printf("S3 (stream arrives at 3.5s): playing first=1 at %d ms, no flicker, heals=%d -> PASS\n", playingFirstMs, s.restartCount);

    // Scenario 4: session drops (status.now -> 0) at 70s -> playing returns to 0 (logo), never black.
    g_area.status.now = 0; g_now = 70000u;
    s.watch();
    EXPECT(s.setPlayingVal == 0 && watching.get() == 0, "S4 session drop returns to logo cleanly");
    printf("S4 (session drop): playing=0, watching=0 -> PASS\n");

    if(failures) { printf("TOTAL FAILURES: %d\n", failures); return 1; }
    printf("ALL WATCH + HEAL REAL-CODE SIMULATIONS PASSED\n");
    return 0;
}
'''
harness = harness.replace("__WATCH_CODE__", watch_code).replace("__HEAL_CODE__", heal_code)
# move libraries namespace above Shell (healTick references libraries::state)
harness = harness.replace("namespace libraries { static int state = 0; static const int Working = 1; }\n", "")
harness = harness.replace("struct Shell {", "namespace libraries { static int state = 0; static const int Working = 1; }\n\nstruct Shell {")

cpp_path = out_dir / "watch_sim.cpp"
cpp_path.write_text(harness, encoding="utf-8")
exe_path = out_dir / "watch_sim.exe"
r = subprocess.run([PY, "-m", "ziglang", "c++", "-O2", "-std=c++17", "-UNDEBUG", str(cpp_path), "-o", str(exe_path)], capture_output=True, text=True)
if r.returncode != 0:
    print(r.stdout); print(r.stderr); raise SystemExit("watch_sim compile FAILED")
r2 = subprocess.run([str(exe_path)], capture_output=True, text=True)
print(r2.stdout)
if r2.stderr:
    print("stderr:", r2.stderr[:500])
assert r2.returncode == 0 and "ALL WATCH + HEAL REAL-CODE SIMULATIONS PASSED" in r2.stdout, "watch/heal simulation FAILED"
print("STEP B PASS", flush=True)

# ---------- STEP C: real Qt QML engine preview test on updated main.qml ----------
print("=== STEP C: real main.qml preview.py --test ===", flush=True)
sys.path.insert(0, str(ROOT))
import importlib.util
spec = importlib.util.spec_from_file_location("bp", str(ROOT / "build_v30_4point_packages.py"))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)

qml_app = out_dir / "qml_app"
if qml_app.exists():
    shutil.rmtree(qml_app)
shutil.copytree(WF / "qml", qml_app / "qml")
# preview test only needs qml + manifest? check run_preview_test signature: (app_dir, out_dir)
# Provide ManifestFile.ini from gold so loader finds app.conf if needed.
gold_app = Path(r"<LOCAL_USER>\AppData\Local\Temp\ui25_ref_unpack\HDD3\Qt\0x000000B9\app")
shutil.copy2(gold_app / "ManifestFile.ini", qml_app / "ManifestFile.ini")
preview_out = out_dir / "qml_preview_out"
preview_out.mkdir(parents=True, exist_ok=True)
psrc = (WF / "preview.py").read_text(encoding="utf-8")
assert psrc.count("expected_ver = 'V30'") == 1
psrc = psrc.replace("expected_ver = 'V30'", "expected_ver = 'V32'", 1)
psrc = (psrc.replace("base = Path(__file__).resolve().parent", f'base = Path(r"{qml_app}")', 1)
        .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir2 = Path(r'{preview_out}'); out_dir2.mkdir(parents=True, exist_ok=True)", 1)
        .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir2 / f'test_{mode}_launch_mid.png'", 1)
        .replace("str(base / 'out/test_tile.png')", "str(out_dir2 / 'test_tile.png')", 1))
wpy = out_dir / "run_preview_v32.py"
wpy.write_text(psrc, encoding="utf-8")
qr = subprocess.run([bp.VPY, "-X", "utf8", str(wpy), "--test"], capture_output=True, text=True,
                    env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
print("preview rc:", qr.returncode, "stdout tail:", qr.stdout.strip()[-100:])
if qr.returncode != 0: print(qr.stderr[-1500:])
assert qr.returncode == 0 and qr.stdout.strip().endswith("OK")
print("STEP C PASS (main.qml QML engine test OK)", flush=True)
print("ALL STEP A/B/C PASSED", flush=True)
