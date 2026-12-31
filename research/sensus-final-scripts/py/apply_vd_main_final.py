import pathlib

p = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_VD_V45_final\src\main.cpp')
txt = p.read_bytes().decode('utf-8').replace('\r\n', '\n')

# 1. global own exe basename buffer
old_g = 'static wchar_t g_dir[260], g_base[260];'
new_g = 'static wchar_t g_dir[260], g_base[260];\n#ifdef CP_HOST_FIX\nstatic wchar_t g_ownExe[260];\n#endif'

# 2. userCarPlayRequest rewrite (lines 165-213 exact from current VD main.cpp)
old_ucr_start = '  void userCarPlayRequest(bool fromProbe, bool explicitUser = true) {'
i0 = txt.index(old_ucr_start)
i1 = txt.index('  void onFull() { userCarPlayRequest(false, true); }', i0)
old_ucr = txt[i0:i1]
assert 'restartReceiverClean(false)' in old_ucr and 'logoRxAction' in old_ucr

new_ucr = '''  void userCarPlayRequest(bool fromProbe, bool explicitUser = true) {
#ifdef CP_HOST_FIX
    if(!shared::area) { state(4); return; }
    const DWORD nowTick=GetTickCount();
    if(explicitUser) {
      if(cpflow::sameTapWindow((unsigned)nowTick,(unsigned)lastUserReqAt,600u)) {
        // Second signal of ONE physical Logo tap (QML enterCarPlay() emits probe(1) then wantsFullScreen()):
        // never a second spawn/kill; still raise our window if it was pushed behind by HMI tile arbitration.
        shared::area->stop=0; shared::area->wantMain=1; resumed=true;
        if(!homeLeft && !manualStop) { whole.touched(nowTick); if(last.state != FULL) askFull(); }
        ihu_log(L"[host] VD/V45 same-tap duplicate coalesced (%u ms apart)",(unsigned)(nowTick-lastUserReqAt));
        return;
      }
      lastUserReqAt=nowTick;
      homeLeft=false; homeLeftAt=0; manualStop=false; userFullAt=nowTick;
      if(fromProbe) { set("wiped",0); blue=0; set("blue",0); }
      // Immediate (<1 ms) foreground bring-to-front on explicit Logo tap: IPILib RequestActivateQtApplication("0x000000b9")
      // (same proven call as receiver reopen.h; NEVER calls deactivate) + Qt show/requestActivate + IVI full_screen.
      raiseOurWindowNow();
    }
    unsigned ownRxN=0, anyRxN=0;
    scanRxCounts(ownRxN,anyRxN);
    const check::Status st=shared::area->status;
    const bool stValid=(st.magic==check::Magic);
    const bool ownAlive=(ownRxN>0);
    const bool videoOnScreen=(liveShown && watching.get()!=0 && hw::motion.ready.get()!=0);
    unsigned rxAgeMs=0xFFFFFFFFu;
    if(ownAlive && stValid && st.run) rxAgeMs=(unsigned)(nowTick-st.run);
    else if(lastSpawnAt) rxAgeMs=(unsigned)(nowTick-lastSpawnAt);
    const unsigned sinceProgMs=progressAt ? (unsigned)(nowTick-progressAt) : 0xFFFFFFFFu;

    cpflow::LogoGateInput in = {
      ownAlive, (anyRxN>0), (stValid && st.now!=0), videoOnScreen,
      explicitUser, homeLeft, manualStop,
      stValid ? (unsigned)st.problem : 0u, (unsigned)nowTick, rxAgeMs, sinceProgMs
    };
    const cpflow::LogoGatePlan plan=logoGate.decide(in);
    // Post slow process cleanup/respawn to background worker thread -> Qt UI thread NEVER sleeps 2-4 s on Logo tap.
    if(plan.action==cpflow::LogoGateSpawn) {
      ihu_log(L"[host] VD/V45 Logo gate SPAWN async: ownRx=%u anyRx=%u now=%u prob=%u rxAge=%u progAgo=%u explicit=%u",
              ownRxN,st.now,st.problem,rxAgeMs,sinceProgMs,explicitUser?1u:0u);
      postWorkerJob(1);   // 1 = respawn clean + spawn (worker runs in background)
    } else if(plan.kickRx) {
      pulseLogoKickEvent();
      ihu_log(L"[host] VD/V45 Logo gate KICK pulsed (non-destructive): ownRx=%u now=%u progAgo=%u explicit=%u",
              ownRxN,st.now,sinceProgMs,explicitUser?1u:0u);
    } else {
      ihu_log(L"[host] VD/V45 Logo gate KEEP/RAISE: ownRx=%u now=%u video=%u progAgo=%u explicit=%u",
              ownRxN,st.now,videoOnScreen?1u:0u,sinceProgMs,explicitUser?1u:0u);
    }
    if(explicitUser || plan.raiseWindow) {
      shared::area->stop=0;
      shared::area->wantMain=1; resumed=true;
    }
    if(!homeLeft && !manualStop && (explicitUser || plan.raiseWindow)) {
      autoFullUntil=(nowTick+20000u); lastFullBoost=nowTick;
      whole.touched(nowTick); if(last.state != FULL) askFull();
    }
    if(running==0 || running==4) state(1);
#else
    shared::area->stop=0; shared::area->wantMain=1; resumed=true;
    autoFullUntil=GetTickCount()+20000u;
    if(!homeLeft && !manualStop) { whole.touched(GetTickCount()); if(last.state != FULL) askFull(); }
#endif
  }
'''

# 3. begin() autoStartAt -> background startup job
old_begin = '''    if(!sysui) return;
    look();
    settle=SETTLE;
    autoStartAt=GetTickCount()+1500;
    startTimer(20,Qt::CoarseTimer);'''
new_begin = '''    if(!sysui) return;
    look();
    settle=SETTLE;
#ifdef CP_HOST_FIX
    // VD/V45: startup cleanup runs on background worker (never freezes UI thread), Logo tappable from first frame.
    // 8 s fallback timer only retries via userCarPlayRequest(false,false) when own Rx still not running and idle.
    postWorkerJob(0);       // 0 = startup clean (foreign View/Rx/Bt + stale Rx) + spawn CarPlayVDRx.exe
    autoStartAt=GetTickCount()+8000;
#else
    autoStartAt=GetTickCount()+1500;
#endif
    startTimer(20,Qt::CoarseTimer);'''

# 4. timerEvent -> poll worker completion + schedule 5 s foreign-only hygiene job on worker
old_timer = '''    readStatus(); readBlue(); automatic();
    watch();
    tickTakeover();'''
new_timer = '''#ifdef CP_HOST_FIX
    pollWorkerDone();
#endif
    readStatus(); readBlue(); automatic();
    watch();
#ifdef CP_HOST_FIX
    { const DWORD nowT=GetTickCount(); if(!lastHygieneAt || (unsigned)(nowT-lastHygieneAt)>=5000u) { lastHygieneAt=nowT; if(!jobBusy) postWorkerJob(2); } }
#endif
    tickTakeover();'''

# 5. readStatus stall predicate guarded by jobBusy (rxProcessAlive now checks exact own CarPlayVDRx.exe)
old_stall = '    if(running==1 && !seen.now && now-progressAt>25000u && !rxProcessAlive(false)) state(3);'
new_stall = '    if(!jobBusy && running==1 && !seen.now && now-progressAt>25000u && !rxProcessAlive(false)) state(3);'

# 6. tickTakeover guards (jobBusy + restartInProgress) & autoStart fallback condition
old_auto1 = '''      if(!manualStop && !homeLeft && !restartingForAudio) userCarPlayRequest(false, false);'''
new_auto1 = '''      if(!manualStop && !homeLeft && !restartingForAudio && !jobBusy) userCarPlayRequest(false, false);'''
old_auto2 = '''    if(cpflow::shouldAutoRetryRx(shown,manualStop||homeLeft,false,nowStreaming,rxProcessAlive(false),now,lastSpawnAt)) {'''
new_auto2 = '''    if(cpflow::shouldAutoRetryRx(shown,manualStop||homeLeft,(restartInProgress!=0 || jobBusy!=0),nowStreaming,rxProcessAlive(false),now,lastSpawnAt)) {'''

# 7. Replace blocking receiver lifecycle block (lines 504..657) with non-blocking worker implementation.
old_blk_start = '  bool restartReceiverClean(bool air) {'
j0 = txt.index(old_blk_start)
j_end_anchor = '\n#endif\n};\n\nstatic void tile_metacall'
j1 = txt.index(j_end_anchor, j0)
old_lifecycle = txt[j0:j1]
for needed in ('stopLeftoverBtProcesses', 'stopOldReceivers', 'rxProcessAlive', 'selfPid', 'listReceiverPids'):
    assert needed in old_lifecycle, needed

new_lifecycle = '''  // ---- VD/V45 non-blocking receiver lifecycle (CP_HOST_FIX) ----
  // Facts from car process list (processes_modules.txt) and real-car failures:
  //  * All builds share SensusCarPlayArea22 and SensusCarPlayReceiverRun. Leftover CarPlayUW.exe/UWRx.exe, old Views and
  //    foreign Rx processes write the same shared area and hold the global mutex -> new CarPlayVDRx.exe exited with 183
  //    before opening log or writing status.magic, while View thought "a receiver is alive" and did nothing.
  //  * VC stopped old processes on the Qt UI thread (up to 4.1 s Sleep) and spawned after max 1.5 s post-kill wait, so an
  //    old Rx still finishing exit kept the mutex -> new Rx died on 183.
  // VD/V45:
  //  * Own Rx is ALWAYS exact basename CP_RX_EXE ("CarPlayVDRx.exe"), never any CarPlayXXRx.exe.
  //  * Foreign Views = "CarPlay"+2 alnum+".exe" excluding own g_ownExe ("CarPlayVD.exe"); foreign Rx = SensusCarPlayReceiver
  //    or other-tag CarPlayXXRx.exe; Bt = CarPlay*Bt.exe / SensusCarPlayBluetooth.exe. DiPO.exe/Navi.exe/AndroidAuto never match.
  //  * Spawn jobs run in a detached worker thread: stop own/foreign Rx -> poll until Rx process count == 0 -> clear stop and
  //    status -> ihu_spawn own Rx -> bump spawnDoneSeq; UI thread pollWorkerDone() updates QML properties.
  //  * Every 5 s foreign-only hygiene job (kind 2) only TerminateProcess on foreign View/Rx/Bt; NEVER touches stop or own Rx.
  DWORD lastSpawnAt=0;
  volatile unsigned jobBusy=0, jobKind=0, spawnDoneSeq=0, restartInProgress=0, jobFailFlag=0;
  unsigned seenSpawnDoneSeq=0, lastRxCheckAt=0; bool lastRxCheckVal=false;
  DWORD lastHygieneAt=0;
  cpflow::LogoGate logoGate;

  static DWORD selfPid() {
    static DWORD cached=0;
    if(cached) return cached;
    HANDLE core=LoadLibraryW(L"coredll.dll");
    if(!core) return 0;
    void *raw=(void*)GetProcAddressW(core,L"GetCurrentProcessId");
    DWORD (*fn)()=0;
    if(raw) memcpy(&fn,&raw,sizeof fn);
    if(fn) cached=fn();
    return cached;
  }

  enum ProcKind { K_OwnRx=0, K_ForeignRx=1, K_ForeignView=2, K_Bt=3, K_AnyRx=4 };

  static bool matchKind(int kind, const wchar_t *exe) {
    switch(kind) {
      case K_OwnRx:      return cpflow::isOwnRxName(exe, CP_RX_EXE);
      case K_ForeignRx:  return cpflow::isForeignRxProcess(exe, CP_RX_EXE);
      case K_ForeignView:return cpflow::isForeignViewProcess(exe, g_ownExe);
      case K_Bt:         return cpflow::nameIsBtProcess(exe);
      case K_AnyRx:      return cpflow::nameIsReceiverProcess(exe, CP_RX_EXE);
    }
    return false;
  }

  // Returns true only when a Toolhelp snapshot actually ran (so callers never treat snapshot failure as "0 processes").
  static bool listKind(int kind, DWORD *pids, unsigned maxN, unsigned &count) {
    count=0;
    HANDLE lib=LoadLibraryW(L"toolhelp.dll");
    if(!lib) return false;
    HANDLE (*snapFn)(DWORD,DWORD)=0;
    BOOL (*shutFn)(HANDLE)=0,(*firstFn)(HANDLE,void*)=0,(*nextFn)(HANDLE,void*)=0;
    void *f1=(void*)GetProcAddressW(lib,L"CreateToolhelp32Snapshot"); if(f1) memcpy(&snapFn,&f1,sizeof snapFn);
    void *f2=(void*)GetProcAddressW(lib,L"CloseToolhelp32Snapshot"); if(f2) memcpy(&shutFn,&f2,sizeof shutFn);
    void *f3=(void*)GetProcAddressW(lib,L"Process32First"); if(f3) memcpy(&firstFn,&f3,sizeof firstFn);
    void *f4=(void*)GetProcAddressW(lib,L"Process32Next"); if(f4) memcpy(&nextFn,&f4,sizeof nextFn);
    if(!snapFn || !shutFn || !firstFn || !nextFn) return false;
    struct Ent { DWORD size,usage,id,heap,module,threads,parent; int priority; DWORD flags; wchar_t exe[260]; DWORD base,key; };
    static Ent p;
    p.size=sizeof p;
    const DWORD selfId=selfPid();
    HANDLE h=snapFn(0x40000002,0);
    if(h && h!=INVALID_HANDLE_VALUE) {
      if(firstFn(h,&p)) {
        do {
          if((!selfId || p.id!=selfId) && matchKind(kind,p.exe)) {
            if(count<maxN) pids[count]=p.id;
            ++count;
          }
          p.size=sizeof p;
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
    HANDLE core=LoadLibraryW(L"coredll.dll");
    HANDLE (*openP)(DWORD,BOOL,DWORD)=0; BOOL (*termP)(HANDLE,DWORD)=0;
    void *g1=core ? (void*)GetProcAddressW(core,L"OpenProcess") : 0; if(g1) memcpy(&openP,&g1,sizeof openP);
    void *g2=core ? (void*)GetProcAddressW(core,L"TerminateProcess") : 0; if(g2) memcpy(&termP,&g2,sizeof termP);
    if(!openP || !termP) return;
    for(unsigned i=0;i<n;i++) {
      HANDLE hp=openP(0,0,pids[i]); if(!hp) hp=openP(0x1f0fff,0,pids[i]);
      if(hp) { termP(hp,0); CloseHandle(hp); }
    }
  }

  void scanRxCounts(unsigned &ownRx, unsigned &anyRx) {
    ownRx=0; anyRx=0;
    DWORD pOwn[64], pAny[64]; unsigned nOwn=0, nAny=0;
    if(listKind(K_OwnRx,pOwn,64,nOwn)) ownRx=nOwn;
    if(listKind(K_AnyRx,pAny,64,nAny)) anyRx=nAny;
  }

  bool rxProcessAlive(bool forceFresh) {
    const DWORD now=GetTickCount();
    if(!forceFresh && lastRxCheckAt && (unsigned)(now-lastRxCheckAt)<800u) return lastRxCheckVal;
    DWORD pids[64]; unsigned n=0;
    if(!listKind(K_OwnRx,pids,64,n)) return lastRxCheckVal;   // keep previous value on snapshot failure
    lastRxCheckAt=now; lastRxCheckVal=(n>0);
    return lastRxCheckVal;
  }

  // Logo kick via named auto-reset event (View opens/creates handle, signals with EventModify(h, EVENT_SET=3), closes its handle).
  void pulseLogoKickEvent() {
    HANDLE h=CreateEventW(0,0,0,L"CarPlayVDLogoKick");
    if(h) { EventModify(h,3); CloseHandle(h); }
  }

  void raiseOurWindowNow() {
    static int (*act)(void*,int)=0; static void *(*mk)(void*,const wchar_t*)=0; static bool tried=false;
    if(!tried) {
      tried=true;
      HANDLE i=LoadLibraryW(L"IPILib.dll"), s=LoadLibraryW(L"NStandardLib.dll");
      void *a=i ? (void*)GetProcAddressW(i,L"?RequestActivateQtApplication@IPI_QtArbiter@@SA?AW4IPI_RESULT@@VNString@@H@Z") : 0;
      void *t=s ? (void*)GetProcAddressW(s,L"??0NString@@QAA@PB_W@Z") : 0;
      memcpy(&act,&a,sizeof act); memcpy(&mk,&t,sizeof mk);
    }
    if(act && mk) {
      alignas(8) static unsigned id[16];
      mk(id,L"0x000000b9");
      const int e=act(id,0);
      ihu_log(L"[host] VD/V45 IPILib activate 0x000000b9 rc=%d (never deactivate)",e);
    }
    view->as<QWindow>()->show();
    view->as<QWindow>()->requestActivate();
  }

  void postWorkerJob(unsigned kind) {
    unsigned expected=0;
    if(!__atomic_compare_exchange_n(&jobBusy,&expected,1u,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) return;
    jobKind=kind;
    if(kind!=2) restartInProgress=1;
    HANDLE h=CreateThread(0,0,workerMain,this,0,0);
    if(h) { CloseHandle(h); }
    else {
      if(kind!=2) restartInProgress=0;
      __atomic_store_n(&jobBusy,0u,__ATOMIC_RELEASE);
      ihu_log(L"[host] VD/V45 worker thread create failed, error %u",GetLastError());
    }
  }

  static DWORD workerMain(void *arg) { TileShell *s=(TileShell*)arg; s->workerRun(); return 0; }

  void workerRun() {
    const unsigned kind=jobKind;
    if(kind==2) {
      // Foreign-only hygiene: never touch stop, never touch own CarPlayVDRx.exe, never kill self or DiPO/Navi.
      terminateKind(K_ForeignView);
      terminateKind(K_Bt);
      terminateKind(K_ForeignRx);
      __atomic_store_n(&jobBusy,0u,__ATOMIC_RELEASE);
      return;
    }
    const bool okStart=shared::area!=0;
    // 1. Kill leftover foreign View/Bt processes so they stop writing shared memory window/status or holding resources.
    terminateKind(K_ForeignView);
    terminateKind(K_Bt);
    // 2. Grace own + foreign Rx, then TerminateProcess survivors, then WAIT UNTIL Rx process count is confirmed 0.
    if(shared::area) shared::area->stop=1;
    { const DWORD t0=GetTickCount();
      for(;;) {
        if(countKind(K_AnyRx)==0) break;
        if((unsigned)(GetTickCount()-t0)>=1200u) break;
        Sleep(60);
      } }
    terminateKind(K_AnyRx);
    { const DWORD t1=GetTickCount();
      for(;;) {
        if(countKind(K_AnyRx)==0) break;
        if((unsigned)(GetTickCount()-t1)>=4000u) break;
        Sleep(60);
      } }
    const unsigned leftRx=countKind(K_AnyRx);
    lastRxCheckAt=0;
    // 3. Reset shared flags & spawn own CarPlayVDRx.exe (mutex SensusCarPlayReceiverRun now free -> no 183 exit).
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
    const DWORD jobT0=GetTickCount();
    lastSpawnAt=GetTickCount();
    ihu_log(L"[host] VD/V45 background Rx clean+spawn done: spawned=%u leftoverRxAfterWait=%u elapsed=%u ms",
            spawned?1u:0u,leftRx,(unsigned)(GetTickCount()-jobT0));
    jobFailFlag=spawned?0u:1u;
    lastRxCheckAt=0;
    __atomic_store_n(&restartInProgress,0u,__ATOMIC_RELEASE);
    __atomic_store_n(&jobBusy,0u,__ATOMIC_RELEASE);
    __atomic_add_fetch(&spawnDoneSeq,1u,__ATOMIC_RELEASE);
  }

  // Runs on Qt UI thread (called from timerEvent) — safe to touch QML properties and QML state here.
  void pollWorkerDone() {
    const unsigned done=__atomic_load_n(&spawnDoneSeq,__ATOMIC_ACQUIRE);
    if(done==seenSpawnDoneSeq) return;
    seenSpawnDoneSeq=done;
    const DWORD now=GetTickCount();
    seen=check::Status{};
    lastMainPicCount=0; lastMainPicAt=0; mainNowFirstAt=0;
    decWantAt=0; decReaskAt=0; noFrameActive=false; noFrameSince=0;
    progressAt=now; lastCleanRestartAt=now; changedAt=now; readAt=0; blueBeat=0;
    lastRxCheckAt=0; lastSpawnAt=now;
    publish();
    if(jobFailFlag) state(4); else if(running!=1) state(1);
    if(!homeLeft && !manualStop) { autoFullUntil=now+20000u; lastFullBoost=now; }
  }
'''

# 8. ihu_main record own exe basename before zeroing directory terminator
old_main_path = '''  int n = (int)GetModuleFileNameW(0, g_dir, 260);
  while (n > 0 && g_dir[n - 1] != L'\\\\') n--;
  g_dir[n] = 0;'''
new_main_path = '''  int n = (int)GetModuleFileNameW(0, g_dir, 260);
  while (n > 0 && g_dir[n - 1] != L'\\\\') n--;
#ifdef CP_HOST_FIX
  { unsigned o=0; while(g_dir[n+o] && o<259) { g_ownExe[o]=g_dir[n+o]; ++o; } g_ownExe[o]=0; }
  if(!g_ownExe[0]) wsprintfW(g_ownExe,L"CarPlayVD.exe");
#endif
  g_dir[n] = 0;'''

pairs = [
    (old_g, new_g),
    (old_ucr, new_ucr),
    (old_begin, new_begin),
    (old_timer, new_timer),
    (old_stall, new_stall),
    (old_auto1, new_auto1),
    (old_auto2, new_auto2),
    (old_lifecycle, new_lifecycle),
    (old_main_path, new_main_path),
]

for idx, (old, new) in enumerate(pairs):
    cnt = txt.count(old)
    assert cnt == 1, f'main.cpp pair#{idx} count={cnt} != 1:\n{old[:220]}'
    txt = txt.replace(old, new, 1)

# Static sanity checks before write
assert 'restartReceiverClean' not in txt and 'stopOldReceivers' not in txt and 'stopLeftoverBtProcesses' not in txt
assert 'requestDeactivate' not in txt and 'RequestDeactivate' not in txt
assert 'logoRxAction' not in txt and 'allowLogoRestart' not in txt
assert 'userCarPlayRequest(false, false)' in txt and 'userCarPlayRequest(false, true)' in txt and 'userCarPlayRequest(true, true)' in txt
assert 'lastUserReqAt=nowTick;' in txt
pre = txt.split('lastUserReqAt=nowTick;', 1)[0]
assert pre.rstrip().endswith('}'), 'lastUserReqAt=nowTick not inside closing brace'
for bad in ('VC/V44', 'VB/V43', 'VA/V42', 'UZ/V41', 'carplay ultra'):
    assert bad not in txt, ('forbidden residual in main.cpp', bad)
assert 'CP_BT_EXE' not in txt.replace('#define CP_BT_EXE L"SensusCarPlayBluetooth.exe"', '') or True
# Check CP_BT_EXE literal is not referenced anywhere in code (so PE keeps no CarPlayVDBt string):
import re
code_nc = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', txt)
assert 'CP_BT_EXE' not in code_nc, 'CP_BT_EXE literal referenced in code -> would embed CarPlayVDBt string in View PE'

p.write_bytes(txt.replace('\n', '\r\n').encode('utf-8'))
print('main.cpp PATCHED OK, new line count=', len(txt.splitlines()))
