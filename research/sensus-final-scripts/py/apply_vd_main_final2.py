import pathlib, re

p = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_VD_V45_final\src\main.cpp')
txt = p.read_bytes().decode('utf-8').replace('\r\n', '\n')
orig = txt

old_g = 'static wchar_t g_dir[260], g_base[260];'
new_g = 'static wchar_t g_dir[260], g_base[260];\n#ifdef CP_HOST_FIX\nstatic wchar_t g_ownExe[260];\n#endif'

assert txt.count(old_g) == 1
txt = txt.replace(old_g, new_g, 1)

# --- userCarPlayRequest ---
i0 = txt.index('  void userCarPlayRequest(bool fromProbe, bool explicitUser = true) {')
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
        // never a second spawn/kill; still raise our window if pushed behind by HMI tile arbitration.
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
    if(plan.action==cpflow::LogoGateSpawn) {
      ihu_log(L"[host] VD/V45 Logo gate SPAWN async: ownRx=%u anyRx=%u now=%u prob=%u rxAge=%u progAgo=%u explicit=%u",
              ownRxN,st.now,st.problem,rxAgeMs,sinceProgMs,explicitUser?1u:0u);
      postWorkerJob(1);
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
    if(shared::area) { shared::area->stop=0; shared::area->wantMain=1; }
    resumed=true;
    autoFullUntil=GetTickCount()+20000u;
    if(!homeLeft && !manualStop) { whole.touched(GetTickCount()); if(last.state != FULL) askFull(); }
#endif
  }
'''
txt = txt[:i0] + new_ucr + txt[i1:]

# --- begin autoStartAt ---
old_begin = '''    if(!sysui) return;
    look();
    settle=SETTLE;
    autoStartAt=GetTickCount()+1500;
    startTimer(20,Qt::CoarseTimer);'''
new_begin = '''    if(!sysui) return;
    look();
    settle=SETTLE;
#ifdef CP_HOST_FIX
    postWorkerJob(0);       // VD/V45: background startup clean + spawn CarPlayVDRx.exe (UI thread never sleeps)
    autoStartAt=GetTickCount()+8000;
#else
    autoStartAt=GetTickCount()+1500;
#endif
    startTimer(20,Qt::CoarseTimer);'''
assert txt.count(old_begin) == 1
txt = txt.replace(old_begin, new_begin, 1)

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
assert txt.count(old_timer) == 1
txt = txt.replace(old_timer, new_timer, 1)

old_stall = '    if(running==1 && !seen.now && now-progressAt>25000u && !rxProcessAlive(false)) state(3);'
new_stall = '    if(!jobBusy && running==1 && !seen.now && now-progressAt>25000u && !rxProcessAlive(false)) state(3);'
assert txt.count(old_stall) == 1
txt = txt.replace(old_stall, new_stall, 1)

# --- Replace restartReceiverClean ONLY (up to tickTakeover header, preserving tickTakeover itself) ---
r0 = txt.index('  bool restartReceiverClean(bool air) {')
r1 = txt.index('  void tickTakeover() {', r0)
assert r1 > r0

new_lifecycle = '''  // ---- VD/V45 non-blocking receiver lifecycle (exact own-Rx CarPlayVDRx.exe vs foreign processes) ----
  // All builds share SensusCarPlayArea22 and mutex SensusCarPlayReceiverRun. Leftover CarPlayUW/UWRx/etc. processes
  // hold the mutex and overwrite shared status/window; old Rx process death on 183 was invisible because it exited
  // before opening logs or writing status.magic. Worker thread confirms Rx process count == 0 BEFORE spawning own Rx.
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
      case K_OwnRx:       return cpflow::isOwnRxName(exe, CP_RX_EXE);
      case K_ForeignRx:   return cpflow::isForeignRxProcess(exe, CP_RX_EXE);
      case K_ForeignView: return cpflow::isForeignViewProcess(exe, g_ownExe);
      case K_Bt:          return cpflow::nameIsBtProcess(exe);
      case K_AnyRx:       return cpflow::nameIsReceiverProcess(exe, CP_RX_EXE);
    }
    return false;
  }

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
    if(!listKind(K_OwnRx,pids,64,n)) return lastRxCheckVal;
    lastRxCheckAt=now; lastRxCheckVal=(n>0);
    return lastRxCheckVal;
  }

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
    const DWORD jobT0=GetTickCount();
    const bool okStart=shared::area!=0;
    terminateKind(K_ForeignView);
    terminateKind(K_Bt);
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
    lastSpawnAt=GetTickCount();
    ihu_log(L"[host] VD/V45 background Rx clean+spawn done: spawned=%u leftoverRxAfterWait=%u elapsed=%u ms",
            spawned?1u:0u,leftRx,(unsigned)(GetTickCount()-jobT0));
    jobFailFlag=spawned?0u:1u;
    lastRxCheckAt=0;
    __atomic_store_n(&restartInProgress,0u,__ATOMIC_RELEASE);
    __atomic_store_n(&jobBusy,0u,__ATOMIC_RELEASE);
    __atomic_add_fetch(&spawnDoneSeq,1u,__ATOMIC_RELEASE);
  }

  // Runs on Qt UI thread from timerEvent — safe to touch QML properties/state here.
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
txt = txt[:r0] + new_lifecycle + txt[r1:]

# tickTakeover guards (now outside replaced block, apply cleanly on preserved body)
old_auto1 = '      if(!manualStop && !homeLeft && !restartingForAudio) userCarPlayRequest(false, false);'
new_auto1 = '      if(!manualStop && !homeLeft && !restartingForAudio && !jobBusy) userCarPlayRequest(false, false);'
assert txt.count(old_auto1) == 1
txt = txt.replace(old_auto1, new_auto1, 1)

old_auto2 = '    if(cpflow::shouldAutoRetryRx(shown,manualStop||homeLeft,false,nowStreaming,rxProcessAlive(false),now,lastSpawnAt)) {'
new_auto2 = '    if(cpflow::shouldAutoRetryRx(shown,manualStop||homeLeft,(restartInProgress!=0 || jobBusy!=0),nowStreaming,rxProcessAlive(false),now,lastSpawnAt)) {'
assert txt.count(old_auto2) == 1
txt = txt.replace(old_auto2, new_auto2, 1)

# Remove leftover old #ifdef CP_HOST_FIX .. #endif block after tickTakeover (old lastSpawnAt/selfPid/listReceiverPids/...)
k0 = txt.index('#ifdef CP_HOST_FIX\n  DWORD lastSpawnAt=0;\n  static DWORD selfPid()')
k1_mark = '#endif\n};\n\nstatic void tile_metacall'
k1 = txt.index(k1_mark, k0) + len('#endif')
removed_block = txt[k0:k1]
for sym in ('selfPid', 'listReceiverPids', 'rxProcessAlive', 'stopLeftoverBtProcesses', 'stopOldReceivers', 'lastSpawnAt'):
    assert sym in removed_block, ('unexpected removed block missing ' + sym)
txt = txt[:k0] + txt[k1:]

# ihu_main basename capture
old_mp = "  int n = (int)GetModuleFileNameW(0, g_dir, 260);\n  while (n > 0 && g_dir[n - 1] != L'\\\\') n--;\n  g_dir[n] = 0;"
new_mp = ("  int n = (int)GetModuleFileNameW(0, g_dir, 260);\n  while (n > 0 && g_dir[n - 1] != L'\\\\') n--;\n"
          "#ifdef CP_HOST_FIX\n"
          "  { unsigned o=0; while(g_dir[n+o] && o<259) { g_ownExe[o]=g_dir[n+o]; ++o; } g_ownExe[o]=0; }\n"
          "  if(!g_ownExe[0]) wsprintfW(g_ownExe,L\"CarPlayVD.exe\");\n"
          "#endif\n"
          "  g_dir[n] = 0;")
assert txt.count(old_mp) == 1, 'ihu_main path anchor count=' + str(txt.count(old_mp))
txt = txt.replace(old_mp, new_mp, 1)

# ---- Pre-write static integrity checks ----
def pp_balance(s):
    bal = 0
    for ln in s.splitlines():
        ls = ln.strip()
        if ls.startswith('#ifdef') or ls.startswith('#ifndef') or ls.startswith('#if '):
            bal += 1
        elif ls.startswith('#endif'):
            bal -= 1
            assert bal >= 0, 'unbalanced #endif'
    return bal

assert pp_balance(orig) == 0 and pp_balance(txt) == 0, ('preprocessor #if/#endif balance broken', pp_balance(orig), pp_balance(txt))
assert txt.count('void tickTakeover()') == 1
assert txt.count('DWORD lastSpawnAt=0;') == 1
assert txt.count('void userCarPlayRequest(') == 1
assert txt.count('static DWORD selfPid()') == 1
assert 'restartReceiverClean' not in txt and 'stopOldReceivers' not in txt and 'stopLeftoverBtProcesses' not in txt
assert 'RequestDeactivate' not in txt and 'logoRxAction' not in re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', txt) and 'allowLogoRestart' not in re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', txt)
assert 'userCarPlayRequest(false, false)' in txt and 'userCarPlayRequest(false, true)' in txt and 'userCarPlayRequest(true, true)' in txt
assert 'lastUserReqAt=nowTick;' in txt
pre_u = txt.split('lastUserReqAt=nowTick;', 1)[0]
assert pre_u.rstrip().endswith('}')
for bad in ('VC/V44', 'VB/V43', 'VA/V42', 'UZ/V41', 'carplay ultra'):
    assert bad not in txt, ('forbidden residual in main.cpp', bad)
code_nc = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', txt)
assert 'CP_BT_EXE' not in '\n'.join(l for l in code_nc.splitlines() if not l.lstrip().startswith('#')), 'CP_BT_EXE referenced in code -> CarPlayVDBt string would enter View PE'

# Ensure tickTakeover body still intact and well-formed
tt0 = txt.index('  void tickTakeover() {')
tt1 = txt.index('};', tt0)
tt_body = txt[tt0:tt1]
for tok in ('restartingForAudio', 'autoFullUntil', 'shouldAutoRetryRx', 'no receiver process alive and cooldown elapsed'):
    assert tok in tt_body, ('tickTakeover body incomplete, missing ' + tok)

p.write_bytes(txt.replace('\n', '\r\n').encode('utf-8'))
print('main.cpp PATCHED OK, lines=', len(txt.splitlines()))
