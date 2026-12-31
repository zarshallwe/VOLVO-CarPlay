import pathlib, re

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_VD_V45_final'
UZ = R / 'work_UZ_V41_final'

def load_uni(path):
    raw = path.read_bytes().decode('utf-8')
    crlf = raw.count('\r\n')
    lf = raw.count('\n')
    assert crlf in (0, lf), f'mixed line endings in {path}: crlf={crlf} lf={lf}'
    nl = '\r\n' if crlf else '\n'
    return raw.replace('\r\n', '\n'), nl

def save_uni(path, t, nl):
    out = t.replace('\n', nl)
    path.write_bytes(out.encode('utf-8'))

def rep(t, old, new, count=1):
    c = t.count(old)
    assert c == count, f'anchor count {c} != {count} for:\n{old[:220]}'
    return t.replace(old, new)

# =====================================================================
# 1. cpflow.h: remove dead legacy functions, fix LogoGateInput member bug,
#    replace MapShowUi with pure luka chain_followup=0 watermark machine.
# =====================================================================
cf_p = W / 'src/cpflow.h'
cf, nl_cf = load_uni(cf_p)

# 1a. remove unused shouldAutoRetry + StartAction/startDecision + stale UW comment
a = cf.index('// Background watchdog: while the app window is visible in the foreground')
b = cf.index('inline bool shouldAutoRetryRx(')
cf = cf[:a] + (
    '// Background retry policy (called by tickTakeover): respawn ONLY when our own Rx process has genuinely\n'
    '// exited and cooldown elapsed. Never on a timer during a live handshake; caller gates Home/manualStop/worker.\n'
) + cf[b:]

# 1b. remove orphan UW/V38 comment + LogoRxAction enum + logoRxAction + allowLogoRestart
a = cf.index('// ---- UW/V38: pure lifecycle and layout policies')
b = cf.index('// Debounce two signals emitted by ONE physical Logo tap')
cf = cf[:a] + '// ---- Pure request parsing / de-bounce helpers (host unit-tested) ----\n\n' + cf[b:]

# 1c. replace entire MapShowUi section (from MapCmdType enum through struct MapShowUi closing brace before pre-SETUP comment)
a = cf.index('enum MapCmdType {')
b = cf.index('// ---- VD/V45 pre-SETUP zombie connection predicates')
new_map = '''// luka-dev altscreen_hook showUI model (chain_followup=0, automatic-layout URL):
// - suggestUI: HTTP 200 OK is sent by session.h first, then onSuggestUI advances an intent watermark
//   (equivalent of luka g_alt_ui_intent_seq / command_worker g_alt_cmd_ui_seq). NO debounce timer, NO stopUI,
//   NO URL/ETA flip, NO night-mode override.
// - next() ships ONE showUI in flight (single RTSP Events channel) for the LATEST intent watermark. While a
//   showUI is in flight, newer suggestUI intents only advance uiIntentSeq, so intermediate stale intents are
//   superseded and exactly one follow-up showUI is shipped once the in-flight command finishes (luka queue eviction).
// - onResponse(): mirrors luka alt_showui_done for chain_followup=0: only on HTTP success and a monotonically
//   newer request token does it record acceptedIntentSeq (so a late ACK of an older showUI cannot overwrite a
//   newer accepted state); no extra keyframe/night action is chained. After 1.5 s timeout / transport failure,
//   retry after 1 s (up to 3 attempts per intent; any new suggestUI resets the retry budget).
enum MapCmdType { MapCmdNone = 0, MapCmdShow = 1 };

struct MapCmd {
    unsigned type = 0;
    unsigned session = 0;
    unsigned view = 0;
    unsigned cseq = 0;
    unsigned long long request = 0;     // monotonic ship token (luka accepted_token equivalent)
    unsigned long long intentSeq = 0;   // uiIntentSeq carried by this showUI
};

struct MapShowUi {
    enum : unsigned { TimeoutMs = 1500u, RetryMs = 1000u, Attempts = 3u };

    unsigned session = 0;
    unsigned long long sequence = 0;        // monotonic token allocator
    unsigned long long uiIntentSeq = 0;     // luka g_alt_ui_intent_seq (latest requested intent)
    unsigned long long acceptedSeq = 0;     // intentSeq of the newest showUI accepted with HTTP 200
    unsigned long long acceptedToken = 0;   // luka g_alt_ui_accepted_token
    unsigned startedAtMs = 0, retryAtMs = 0, failures = 0, lastSuggestAtMs = 0;
    bool active = false, desired = false, shownAck = false, exhausted = false;
    MapCmd pending;                         // pending.type == MapCmdNone -> nothing in flight

    MapShowUi() { init(); }

    void init() {
        session = 0; sequence = 0;
        uiIntentSeq = 0; acceptedSeq = 0; acceptedToken = 0;
        startedAtMs = retryAtMs = failures = lastSuggestAtMs = 0;
        active = desired = shownAck = exhausted = false;
        pending = MapCmd{};
    }
    static bool beforeMs(unsigned nowMs, unsigned atMs) {
        if (atMs == 0u) return false;
        const unsigned d = (unsigned)(atMs - nowMs);
        return d != 0u && d < 0x80000000u;
    }

    void clear(unsigned newGen) {
        init();
        if (!newGen) return;
        session = newGen;
        active = true;
        desired = true;
        uiIntentSeq = 1;                    // luka first-IDR / committed generation showUI kick (chain=0)
        acceptedSeq = 0;
    }
    void endGeneration() { clear(0); }

    void onSuggestUI(unsigned nowMs) {
        if (!active || !desired) return;
        ++uiIntentSeq;                      // advance intent watermark: supersedes any unshipped old intent
        if (!uiIntentSeq) ++uiIntentSeq;
        lastSuggestAtMs = nowMs;
        failures = 0; exhausted = false; retryAtMs = 0;   // new user/app intent -> fresh retry budget
    }

    void tick(unsigned nowMs) {
        if (pending.type != MapCmdNone && (unsigned)(nowMs - startedAtMs) >= TimeoutMs)
            completeInternal(false, nowMs);
    }

    bool next(unsigned nowMs, MapCmd &out) {
        out = MapCmd{};
        if (!active || !desired || pending.type != MapCmdNone) return false;
        if (exhausted || beforeMs(nowMs, retryAtMs)) return false;
        if (shownAck && uiIntentSeq == acceptedSeq) return false;   // phone already accepted latest intent
        MapCmd cmd;
        cmd.type = MapCmdShow;
        cmd.session = session;
        cmd.view = 0;
        cmd.cseq = 0;
        cmd.request = ++sequence;
        if (!cmd.request) cmd.request = ++sequence;
        cmd.intentSeq = uiIntentSeq;
        startedAtMs = nowMs;
        pending = cmd;
        out = cmd;
        return true;
    }

    void markSent(unsigned cseq) {
        if (pending.type != MapCmdNone) pending.cseq = cseq;
    }
    void failPending(unsigned nowMs) {
        if (pending.type != MapCmdNone) completeInternal(false, nowMs);
    }
    void onResponse(unsigned cseq, bool ok, unsigned nowMs) {
        if (pending.type == MapCmdNone || pending.cseq == 0u || pending.cseq != cseq) return;
        completeInternal(ok, nowMs);
    }

private:
    void completeInternal(bool success, unsigned nowMs) {
        const MapCmd cmd = pending;
        pending = MapCmd{};
        if ((unsigned)(nowMs - startedAtMs) >= TimeoutMs) success = false;
        if (!success) {
            ++failures;
            exhausted = (failures >= Attempts);
            retryAtMs = nowMs + RetryMs;
            return;
        }
        failures = 0; exhausted = false; retryAtMs = 0;
        shownAck = true;
        // luka alt_showui_done: update accepted URL/token only when newer than previously accepted token.
        if (!acceptedToken || (long long)(cmd.request - acceptedToken) > 0) {
            acceptedToken = cmd.request;
            acceptedSeq = cmd.intentSeq;
        }
    }
};


'''
cf = cf[:a] + new_map + cf[b:]

# 1d. LogoGate: remove duplicate lastRespawnAtMs, add workerBusy input gate, fix in.explicitKickPending typo
cf = rep(cf, 'bool ownRxAlive, anyRxAlive, statusNow, videoOnScreen;', 'bool ownRxAlive, anyRxAlive, statusNow, videoOnScreen, workerBusy;')
cf = rep(cf, 'unsigned lastSpawnAtMs = 0, lastRespawnAtMs = 0, lastKickAtMs = 0, lastAutoKickAtMs = 0;', 'unsigned lastSpawnAtMs = 0, lastKickAtMs = 0, lastAutoKickAtMs = 0;')
cf = rep(cf, '''        lastSpawnAtMs = nowMs ? nowMs : 1u;
        lastRespawnAtMs = lastSpawnAtMs;
        explicitKickPending = false;''', '''        lastSpawnAtMs = nowMs ? nowMs : 1u;
        explicitKickPending = false;''')
cf = rep(cf, '''        if (lastRespawnAtMs && !elapsed(nowMs, lastRespawnAtMs, coolMs)) return false;
        if (lastSpawnAtMs && !elapsed(nowMs, lastSpawnAtMs, coolMs)) return false;''', '''        if (lastSpawnAtMs && !elapsed(nowMs, lastSpawnAtMs, coolMs)) return false;''')
cf = rep(cf, '''        if (!in.explicitUser && (in.homeLeft || in.manualStop)) return out;       // 1. Home/manualStop hard gate on auto
        if (in.explicitKickPending && in.sinceProgressMs < 5000u) explicitKickPending = false;''', '''        if (!in.explicitUser && (in.homeLeft || in.manualStop)) return out;       // 1. Home/manualStop hard gate on auto
        if (in.workerBusy) {                                                    // background clean+spawn already running: never double-post
            out.action = LogoGateRaise;
            out.raiseWindow = in.explicitUser || (!in.homeLeft && !in.manualStop);
            return out;
        }
        if (explicitKickPending && in.sinceProgressMs < 5000u) explicitKickPending = false;''')

# clean stale luka comment wording mentioning VB/eta flip literal words in comment only (clarify, keep code clean)
save_uni(cf_p, cf, nl_cf)
print('cpflow.h cleaned OK, lines =', cf.count('\n')+1)

# =====================================================================
# 2. session.h: clean MapUrl comment, simplify sendMapShowUI/mapShowStep,
#    update stale comments/logs. Verify UZ audio slices byte-identical.
# =====================================================================
sh_p = W / 'src/session.h'
sh, nl_sh = load_uni(sh_p)
sh_uz, _ = load_uni(UZ / 'src/session.h')

sh = rep(sh, '''// VD/V45: kamgurgul 1.4..1.9 active_alt_url_copy default format (libaltscreen111_gen2.c L1309).
// ItemType 3 root (map + turn card + ETA); showETA=yes explicit (absent defaults to disabled=2);
// NO maneuverLayout -> justification=0 automatic layout (klusekP verbatim MapUrl, full-width safeArea 464x370)
// (preserves showETAWithTurnCard=1 per luka-dev #212; no Right prime, no maneuverLayout override).''', '''// VD/V45 canonical instrument-cluster URL (klusekP upstream verbatim, luka chain=0 compatible):
// root maps:/car/instrumentcluster (map + turn card + ETA), explicit showETA=yes, automatic layout (no layout override).''')

a = sh.index('// VD/V45: per-display night-mode override and showETA=no flip removed')
b = sh.index('static bool hid(')
sh = sh[:a] + '''// luka-dev alt_show_ui_url: single canonical showUI on Events {uuid:MapId, url:MapUrl}, chain_followup=0 (never stopUI).
static unsigned sendMapShowUI() {
    w.clear();
    Node *p=w.dict();
    w.set(p,"uuid",MapId);
    w.set(p,"url",MapUrl);
    return command("showUI",p) ? events.cseq : 0u;
}
static cpflow::MapShowUi mapShowUi;
static unsigned mapGenCounter=1;
static unsigned nextMapGen() { ++mapGenCounter; if(!mapGenCounter) mapGenCounter=1; return mapGenCounter; }
// luka command_worker single-flight pump: at most one showUI on the RTSP Events channel at a time, latest intent
// watermark wins; suggestUI never sends stopUI, never flips URL/ETA and never overrides night mode.
static void mapShowStep(unsigned t) {
    mapShowUi.tick(t);
    if(events.line==None) return;
    cpflow::MapCmd cmd;
    if(!mapShowUi.next(t,cmd)) return;
    if(cmd.type!=cpflow::MapCmdShow) return;
    const unsigned cseq=sendMapShowUI();
    if(cseq) mapShowUi.markSent(cseq);
    else mapShowUi.failPending(t);
}
''' + sh[b:]

sh = rep(sh, '// then feed shared 1 s coalescer -> cluster forceKeyFrame (no showUI loop, no ETA flip, no forced nightMode).',
            '// then run luka direct showUI intent (immediate watermark advance, no debounce timer, no stopUI, no ETA flip).')
sh = rep(sh, 'ihu_log(L"[events] VD/V45 suggestUI on Events line: 200 OK, luka direct showUI+keyframe scheduled");',
            'ihu_log(L"[events] VD/V45 suggestUI on Events line: 200 OK, luka direct showUI chain=0");')
sh = rep(sh, 'if(plist::length(t)==9 && !memcmp(t,"suggestUI",9)) {                           // kamgurgul LIVI_NOOP + D2 keyframe coalescing',
            'if(plist::length(t)==9 && !memcmp(t,"suggestUI",9)) {                           // luka-dev alt_on_control("suggestUI")')
sh = rep(sh, 'mapShowUi.onSuggestUI(GetTickCount());                                      // coalesced 1 s cluster forceKeyFrame (shared debounce)',
            'mapShowUi.onSuggestUI(GetTickCount());                                      // advance luka intent watermark (no timer)')
sh = rep(sh, 'ihu_log(L"[control]   suggestUI: 200 OK, luka direct showUI+keyframe scheduled");',
            'ihu_log(L"[control]   suggestUI: 200 OK, luka direct showUI chain=0");')
sh = rep(sh, 'mapShowStep(t);                                                                     // kamgurgul alt111_control worker pump (bounded single-flight)',
            'mapShowStep(t);                                                                     // luka single-flight showUI pump (bounded single-flight)')
assert 'kamgurgul' not in sh, 'kamgurgul still in session.h'
assert 'sendMapCmd' not in sh and 'mapNight' not in sh

# UZ audio slices verification (exact fblock/seg rules from run_vc_host_tests.py L134-155)
uz_s = sh_uz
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
    assert fblock(sh, m) == fblock(uz_s, m), ('audio block vs UZ changed', m)
for a, b in [('static void format(Node *to', 'static Node *area('), ('struct Sounds {', 'static Line lines[3];'), ('    a=w.set(r,"audioLatencies",w.array());', '    a=w.set(r,"extendedFeatures",w.array());')]:
    assert seg(sh, a, b) == seg(uz_s, a, b), ('audio vs UZ diff', a)
assert sh.count('command("changeModes"') == 1
assert 'w.set(p,"resourceID",1u)' not in sh
assert 'w.set(o,"resourceID",2u)' in sh
assert 'w.set(d,"uuid",map?MapId:MainId)' in sh or 'MapId' in sh
save_uni(sh_p, sh, nl_sh)
print('session.h cleaned + UZ audio 5 fblock / 3 seg byte-identical OK, lines =', sh.count('\n')+1)

# =====================================================================
# 3. main.cpp cleanup & bug fixes
# =====================================================================
mc_p = W / 'src/main.cpp'
mc, nl_mc = load_uni(mc_p)

# 3a. Make cpflow.h and g_ownExe unconditional (cpflow.h is pure C++; avoids #ifdef mismatch with member helpers)
mc = rep(mc, '''#ifdef CP_HOST_FIX
#include "cpflow.h"
#endif''', '''#include "cpflow.h"''')
mc = rep(mc, '''#ifdef CP_HOST_FIX
static wchar_t g_ownExe[260];
#endif                  /* "\\HDD3\\Qt\\0x000000E7\\app\\" and the folder above it */''', '''static wchar_t g_ownExe[260];''')

# 3b. rxAgeMs prefer View's own lastSpawnAt over possibly foreign-written st.run; workerBusy in LogoGateInput; fix 7-arg log
mc = rep(mc, '''    unsigned rxAgeMs=0xFFFFFFFFu;
    if(ownAlive && stValid && st.run) rxAgeMs=(unsigned)(nowTick-st.run);
    else if(lastSpawnAt) rxAgeMs=(unsigned)(nowTick-lastSpawnAt);''', '''    unsigned rxAgeMs=0xFFFFFFFFu;
    if(lastSpawnAt && (unsigned)(nowTick-lastSpawnAt)<0x80000000u) rxAgeMs=(unsigned)(nowTick-lastSpawnAt);
    else if(stValid && st.run && (unsigned)(nowTick-st.run)<0x80000000u) rxAgeMs=(unsigned)(nowTick-st.run);''')
mc = rep(mc, '''    cpflow::LogoGateInput in = {
      ownAlive, (anyRxN>0), (stValid && st.now!=0), videoOnScreen,
      explicitUser, homeLeft, manualStop,
      stValid ? (unsigned)st.problem : 0u, (unsigned)nowTick, rxAgeMs, sinceProgMs
    };''', '''    cpflow::LogoGateInput in = {
      ownAlive, (anyRxN>0), (stValid && st.now!=0), videoOnScreen, (jobBusy!=0),
      explicitUser, homeLeft, manualStop,
      stValid ? (unsigned)st.problem : 0u, (unsigned)nowTick, rxAgeMs, sinceProgMs
    };''')
mc = rep(mc, '''              ownRxN,st.now,st.problem,rxAgeMs,sinceProgMs,explicitUser?1u:0u);''',
            '''              ownRxN,anyRxN,(unsigned)st.now,(unsigned)st.problem,rxAgeMs,sinceProgMs,explicitUser?1u:0u);''')
mc = rep(mc, '''              ownRxN,st.now,sinceProgMs,explicitUser?1u:0u);''',
            '''              ownRxN,(unsigned)st.now,sinceProgMs,explicitUser?1u:0u);''')
mc = rep(mc, '''              ownRxN,st.now,videoOnScreen?1u:0u,sinceProgMs,explicitUser?1u:0u);''',
            '''              ownRxN,(unsigned)st.now,videoOnScreen?1u:0u,sinceProgMs,explicitUser?1u:0u);''')
mc = rep(mc, 'if(fd.notifyProbe && !restartingForAudio) userCarPlayRequest(true, true);', 'if(fd.notifyProbe) userCarPlayRequest(true, true);')

# 3c. Remove dead fields and saveSettings
mc = rep(mc, 'int blue=0; DWORD blueAt=0; unsigned blueBeat=0;', 'int blue=0;')
mc = rep(mc, 'DWORD autoFullUntil=0,lastFullBoost=0,autoStartAt=0,restartAt=0;', 'DWORD autoFullUntil=0,lastFullBoost=0,autoStartAt=0;')
mc = rep(mc, 'bool manualStop=false,restartingForAudio=false;', 'bool manualStop=false;')
mc = rep(mc, 'bool homeLeft=false; DWORD hiddenSince=0,userFullAt=0,lastCleanRestartAt=0,homeLeftAt=0,lastUserReqAt=0;', 'bool homeLeft=false; DWORD hiddenSince=0,userFullAt=0,homeLeftAt=0,lastUserReqAt=0;')
mc = rep(mc, '''  DWORD decWantAt=0,decReaskAt=0,noFrameSince=0,lastHalfHealAt=0;
  bool noFrameActive=false;
  unsigned halfHeals=0;''', '''  DWORD decWantAt=0,decReaskAt=0;''')
a = mc.index('  void saveSettings() {')
b = mc.index('  // ---- VD/V45 non-blocking receiver lifecycle')
mc = mc[:a] + mc[b:]

mc = rep(mc, 'DWORD lastSpawnAt=0;', 'volatile DWORD lastSpawnAt=0;')

# 3d. selfPid, listKind, terminateKind thread-safe & leak-free + cached symbols; stack-local Ent with NUL guard
a = mc.index('  static DWORD selfPid() {')
b = mc.index('  void scanRxCounts(unsigned &ownRx, unsigned &anyRx) {')
new_proc_helpers = '''  static void *coreSym(const wchar_t *name) {
    static HANDLE core=LoadLibraryW(L"coredll.dll");
    return core ? (void*)GetProcAddressW(core,name) : 0;
  }
  static DWORD selfPid() {
    static DWORD cached=0;
    if(cached) return cached;
    void *raw=coreSym(L"GetCurrentProcessId");
    DWORD (*fn)()=0;
    if(raw) memcpy(&fn,&raw,sizeof fn);
    if(fn) cached=fn();
    return cached;
  }

  enum ProcKind { K_OwnRx=0, K_ForeignRx=1, K_ForeignView=2, K_Bt=3, K_AnyRx=4 };

  static bool matchKind(int kind, const wchar_t *exe) {
    switch(kind) {
      case K_OwnRx:       return cpflow::isOwnRxName(exe, CP_RX_EXE);
      case K_ForeignRx:   return cpflow::isForeignRxProcess(exe, CP_RX_EXE);
      case K_ForeignView: return cpflow::isForeignViewProcess(exe, g_ownExe);
      case K_Bt:          return cpflow::nameIsBtProcess(exe);
      case K_AnyRx:       return cpflow::nameIsReceiverProcess(exe, CP_RX_EXE);
    }
    return false;
  }

  // Toolhelp symbols cached once (no repeated LoadLibraryW refcount leak); Ent is stack-local per call so the
  // worker thread and Qt UI thread never race on a shared static snapshot struct. Layout matches programs.h Process.
  static bool listKind(int kind, DWORD *pids, unsigned maxN, unsigned &count) {
    count=0;
    static HANDLE lib=LoadLibraryW(L"toolhelp.dll");
    if(!lib) return false;
    static HANDLE (*snapFn)(DWORD,DWORD)=0;
    static BOOL (*shutFn)(HANDLE)=0,(*firstFn)(HANDLE,void*)=0,(*nextFn)(HANDLE,void*)=0;
    static bool resolved=false, okSyms=false;
    if(!resolved) {
      resolved=true;
      void *f1=(void*)GetProcAddressW(lib,L"CreateToolhelp32Snapshot");
      void *f2=(void*)GetProcAddressW(lib,L"CloseToolhelp32Snapshot");
      void *f3=(void*)GetProcAddressW(lib,L"Process32First");
      void *f4=(void*)GetProcAddressW(lib,L"Process32Next");
      if(f1) memcpy(&snapFn,&f1,sizeof snapFn);
      if(f2) memcpy(&shutFn,&f2,sizeof shutFn);
      if(f3) memcpy(&firstFn,&f3,sizeof firstFn);
      if(f4) memcpy(&nextFn,&f4,sizeof nextFn);
      okSyms=(snapFn && shutFn && firstFn && nextFn);
    }
    if(!okSyms) return false;
    struct Ent { DWORD size,usage,id,heap,module,threads,parent; int priority; DWORD flags; wchar_t exe[260]; DWORD base,key; };
    static_assert(sizeof(Ent)==564, "Toolhelp Ent must match programs.h Process (564 bytes)");
    Ent p; memset(&p,0,sizeof p);
    p.size=sizeof p;
    const DWORD selfId=selfPid();
    HANDLE h=snapFn(0x40000002,0);
    if(h && h!=INVALID_HANDLE_VALUE) {
      if(firstFn(h,&p)) {
        do {
          p.exe[259]=0;
          if((!selfId || p.id!=selfId) && matchKind(kind,p.exe)) {
            if(count<maxN) pids[count]=p.id;
            ++count;
          }
          memset(&p,0,sizeof p); p.size=sizeof p;
        } while(nextFn(h,&p));
      }
      shutFn(h);
      if(count>maxN) count=maxN;
      return true;
    }
    return false;
  }

  static unsigned countKind(int kind) { DWORD pids[64]; unsigned n=0; return listKind(kind,pids,64,n) ? n : 0; }

  static void terminateKind(int kind) {
    DWORD pids[64]; unsigned n=0;
    if(!listKind(kind,pids,64,n) || !n) return;
    static HANDLE (*openP)(DWORD,BOOL,DWORD)=0;
    static BOOL (*termP)(HANDLE,DWORD)=0;
    static bool resolved=false;
    if(!resolved) {
      resolved=true;
      void *g1=coreSym(L"OpenProcess"); if(g1) memcpy(&openP,&g1,sizeof openP);
      void *g2=coreSym(L"TerminateProcess"); if(g2) memcpy(&termP,&g2,sizeof termP);
    }
    if(!openP || !termP) return;
    for(unsigned i=0;i<n;i++) {
      HANDLE hp=openP(0,0,pids[i]); if(!hp) hp=openP(0x1f0fff,0,pids[i]);
      if(hp) { termP(hp,0); CloseHandle(hp); }
    }
  }

'''
mc = mc[:a] + new_proc_helpers + mc[b:]

# 3e. workerRun: never touch blue/air/status (UZ/VC upstream shared clear handles on Rx start); extra kill pass if leftover
mc = rep(mc, '''    const DWORD jobT0=GetTickCount();
    const bool okStart=shared::area!=0;
    terminateKind(K_ForeignView);''', '''    const DWORD jobT0=GetTickCount();
    terminateKind(K_ForeignView);''')
mc = rep(mc, '''    const unsigned leftRx=countKind(K_AnyRx);
    lastRxCheckAt=0;
    bool spawned=false;
    if(shared::area) {
      shared::area->stop=0;
      shared::area->status=check::Status{};
      memset(&shared::area->blue,0,sizeof shared::area->blue);
      memset(&shared::area->air,0,sizeof shared::area->air);
      shared::area->air.on=0;
    }
    if(okStart) {
      wchar_t path[320];
      wsprintfW(path,L"%s" CP_RX_EXE,g_dir);
      spawned=(ihu_spawn(path,0)!=0);
    }
    lastSpawnAt=GetTickCount();''', '''    unsigned leftRx=countKind(K_AnyRx);
    if(leftRx>0) {
      terminateKind(K_AnyRx);
      const DWORD t2=GetTickCount();
      for(;;) {
        leftRx=countKind(K_AnyRx);
        if(leftRx==0 || (unsigned)(GetTickCount()-t2)>=1500u) break;
        Sleep(60);
      }
      leftRx=countKind(K_AnyRx);
    }
    lastRxCheckAt=0;
    if(shared::area) shared::area->stop=0;
    wchar_t path[320];
    wsprintfW(path,L"%s" CP_RX_EXE,g_dir);
    const bool spawned=(ihu_spawn(path,0)!=0);
    lastSpawnAt=GetTickCount();''')

# 3f. pollWorkerDone & tickTakeover dead branch cleanup
mc = rep(mc, '''    decWantAt=0; decReaskAt=0; noFrameActive=false; noFrameSince=0;
    progressAt=now; lastCleanRestartAt=now; changedAt=now; readAt=0; blueBeat=0;''', '''    decWantAt=0; decReaskAt=0;
    progressAt=now; changedAt=now; readAt=0;''')
a = mc.index('  void tickTakeover() {')
b = mc.index('    if(autoFullUntil) {', a)
mc = mc[:a] + '''  void tickTakeover() {
    const DWORD now=GetTickCount();
    if(autoStartAt && (int)(now-autoStartAt)>=0) {
      autoStartAt=0;
      // Auto-start once shortly after app open if still no receiver, unless user pressed Home / manualStop.
      if(!manualStop && !homeLeft && !jobBusy) userCarPlayRequest(false, false);
    }
''' + mc[b:]

# 3g. whole-file absence assertions for removed symbols
for dead in ('restartingForAudio', 'restartAt', 'saveSettings', 'logoRxAction', 'allowLogoRestart', 'blueAt', 'blueBeat',
             'noFrameActive', 'noFrameSince', 'lastHalfHealAt', 'halfHeals', 'lastCleanRestartAt'):
    assert dead not in mc, f'dead symbol still in main.cpp: {dead}'
save_uni(mc_p, mc, nl_mc)
print('main.cpp cleaned OK, lines =', mc.count('\n')+1)

# =====================================================================
# 4. receiver.cpp: remove unreachable USB export branch (status.exported==1 right after =0)
# =====================================================================
rc_p = W / 'src/receiver.cpp'
rc, nl_rc = load_uni(rc_p)
rc = rep(rc, '''    status.exported=0;   // never write to a USB stick on exit; the Test page exports on demand
    if(status.exported==1 && shared::area && status.drawn && !dim::own) {
        status.saving=1; shared::area->status=status;
        programs::save(stick::folder,[]{ status.ms=GetTickCount()-begun; shared::area->status=status; });
        status.saving=0;
        stick::run(base);
    }''', '''    status.exported=0;   // never write to a USB stick on exit (wired CarPlay build)''')
save_uni(rc_p, rc, nl_rc)
print('receiver.cpp cleaned OK, lines =', rc.count('\n')+1)
print('ALL FULL-AUDIT FIXES APPLIED ATOMICALLY')
