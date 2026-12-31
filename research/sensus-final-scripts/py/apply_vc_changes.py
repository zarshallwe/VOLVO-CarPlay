import pathlib, shutil, hashlib

R = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
VB = R / "work_VB_V43_final"
UY = R / "work_UY_V40_final"
VC = R / "work_VC_V44_final"
assert VC.is_dir() and VB.is_dir() and UY.is_dir()


def rep(text, old, new, cnt=1):
    c = text.count(old)
    assert c == cnt, f"anchor count {c} != {cnt} for:\n{old[:220]}"
    return text.replace(old, new)


def load(rel):
    return (VC / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


PENDING = {}


def save(rel, txt):
    PENDING[rel] = txt


# 1. finder.h byte-identical to UY/V40 (own identity.bin MAC forever; no part, no boost, no factory MAC borrow)
PENDING["src/finder.h"] = (UY / "src/finder.h").read_bytes()

# 2. receiver.cpp: drop finder boost block and version log
rx = load("src/receiver.cpp")
rx = rep(rx,
         '        ihu_log(L"[receiver] VB/V43 logo-boost finder (on-demand klusekP Part 3) + kamgurgul alt111_control showUI, 111 640x480");\n'
         '        unsigned lastFinderBoostAt=0; bool haveFinderBoost=false;\n',
         '        ihu_log(L"[receiver] VC/V44 UY own-MAC finder + luka Synchronized cluster + kamgurgul keyframe D2, 111 640x480");\n')
rx = rep(rx,
         '            // A finger must not wait.\n'
         '            // VB/V43: wantMain=1 from View (Logo/tile/takeover) while disconnected boosts finder straight to\n'
         '            // proven Part 3 (factory MAC) via atomic flag; debounced to once per 4 s. Area layout unchanged.\n'
         '            if(!status.now && !finder::joined && shared::area && __atomic_load_n(&shared::area->wantMain,__ATOMIC_ACQUIRE)) {\n'
         '                const unsigned nowB=GetTickCount();\n'
         '                if(!haveFinderBoost || (unsigned)(nowB-lastFinderBoostAt)>=4000u) {\n'
         '                    haveFinderBoost=true; lastFinderBoostAt=nowB;\n'
         '                    __atomic_store_n(&finder::boost,1u,__ATOMIC_RELEASE);\n'
         '                }\n'
         '            }\n',
         '            // VC/V44: wantMain is handled by session.h forceKeyFrame (stream 110); finder keeps UY own-MAC flow.\n')
assert "boost" not in rx.lower() or "logo-boost" not in rx
assert "VB/V43" not in rx
save("src/receiver.cpp", rx)

# 3. cpflow.h: logoRxAction + allowLogoRestart, delete FinderGate/FinderAct, simplify MapShowUi to initial showUI + suggest keyframe
cf = load("src/cpflow.h")
start = cf.index("// VB/V43 receiver decision on a Logo / user request.")
end = cf.index("// Debounce two signals emitted by ONE physical Logo tap")
new_logo_block = '''// VC/V44 receiver decision on a Logo / explicit-open request (pure function, host unit-tested).
// Evidence from session.h / finder.h source audit:
//  - status.now becomes 1 ONLY on receiving RECORD (session.h:694). Idle pre-connect TCP pools (finder::joined=1)
//    and half-open sessions stuck at SETUP + keep-alive have status.now==0 forever while `heard` keeps refreshing.
//  - `finder::joined` (1) stops the finder from sending HTTP /ctrl-int/1/connect, so those limbo states never heal
//    until the phone's own multi-tens-of-seconds timeout fires ("plugged in, only connects after tens of seconds").
// Rules:
//   - !rxProcessAlive                                    -> LogoRestartClean (caller cooldown applies)
//   - videoOnScreen (main decoder actually presenting)   -> LogoKeepLive (never kill a visible session / audio)
//   - statusProblem 1..3 (fatal startup faults)          -> LogoRestartClean
//   - statusNow (RECORD received)                        -> LogoKeepLive, identical to stable UY/V40 (wantMain=1
//                                                          triggers stream-110 forceKeyFrame within 1 s; never
//                                                          kills audio/session on a transient UI stall).
//   - !statusNow and no fatal problem (idle pre-connect pool OR SETUP/keep-alive limbo):
//       sinceSpawnMs < 15000 ms (fresh-process grace)    -> LogoKeepHandshaking (let clean Bonjour/SETUP/RECORD land)
//       sinceSpawnMs >= 15000 ms                         -> LogoRestartClean (first explicit Logo tap closes all
//                                                          stale sockets/owner and restarts clean own-MAC finder).
inline LogoRxAction logoRxAction(bool rxProcessAlive, bool statusNow, unsigned statusProblem,
                                 bool videoOnScreen, unsigned sinceSpawnMs) {
    if (!rxProcessAlive) return LogoRestartClean;
    if (videoOnScreen) return LogoKeepLive;
    if (statusProblem >= 1u && statusProblem <= 3u) return LogoRestartClean;
    if (statusNow) return LogoKeepLive;
    return (sinceSpawnMs < 15000u) ? LogoKeepHandshaking : LogoRestartClean;
}

// Pure wrap-safe cooldown gate for clean restarts. Explicit user taps: 8 s between clean restarts and 8 s after
// last spawn for an alive process (3 s after spawn for a dead process so a crashed Rx revives promptly).
// Automatic paths use 20 s cooldowns and are additionally gated by !homeLeft && !manualStop at the call site.
inline bool allowLogoRestart(bool rxProcessAlive, bool explicitUser, unsigned nowMs,
                             unsigned lastCleanRestartMs, unsigned lastSpawnMs) {
    const unsigned cool = explicitUser ? 8000u : 20000u;
    if (lastCleanRestartMs && (unsigned)(nowMs - lastCleanRestartMs) < cool) return false;
    const unsigned spawnGuard = rxProcessAlive ? cool : (explicitUser ? 3000u : 10000u);
    if (lastSpawnMs && (unsigned)(nowMs - lastSpawnMs) < spawnGuard) return false;
    return true;
}

'''
cf = cf[:start] + new_logo_block + cf[end:]
assert "FinderGate" not in cf and "FinderAct" not in cf and "finder::boost" not in cf

# MapShowUi: remove flip/reshow (never send showETA=no, never re-show unchanged URL, never force nightMode)
cf = rep(cf, "    bool flip = false;                  // SHOW with MapUrlFlip (showETA=no); real MapUrl SHOW follows\n", "")
cf = rep(cf,
         "    bool active = false, desired = false, shownAck = false, mayBeVisible = false, flip = false, reshowPending = false, exhausted = false;",
         "    bool active = false, desired = false, shownAck = false, mayBeVisible = false, exhausted = false;")
cf = rep(cf,
         "        active = desired = shownAck = mayBeVisible = flip = reshowPending = exhausted = false;",
         "        active = desired = shownAck = mayBeVisible = exhausted = false;")
cf = rep(cf,
         "    void tick(unsigned nowMs) {\n"
         "        if (suggestPending && (unsigned)(nowMs - suggestAtMs) >= ReshowDelayMs) {\n"
         "            suggestPending = false;\n"
         "            reshow(true);\n"
         "        }\n"
         "    }\n"
         "\n"
         "    // Verbatim semantics of kamgurgul alt111_control_reshow(c, c->session, flip).\n"
         "    void reshow(bool flipArg) {\n"
         "        if (!active || !desired) return;\n"
         "        if (exhausted) { clearPending(); retryAtMs = 0; failures = 0; exhausted = false; }\n"
         "        if (flipArg) {\n"
         "            flip = true; reshowPending = false;\n"
         "            return;\n"
         "        }\n"
         "        if (pending.type == MapCmdShow && !pending.flip) { reshowPending = true; return; }\n"
         "        if (reacquiring || !shownAck) return;\n"
         "        shownAck = false;\n"
         "    }\n",
         "    void tick(unsigned nowMs) {\n"
         "        if (suggestPending && (unsigned)(nowMs - suggestAtMs) >= ReshowDelayMs) {\n"
         "            suggestPending = false;\n"
         "            // kamgurgul mibr_platform_control LIVI_NOOP (urls_not_shown=1) + gen2_d2 SUGGEST_UI ->\n"
         "            // alt111_resync_arm(SUGGEST_UI) -> alt111_control_keyframe: coalesce suggestUI bursts for 1 s\n"
         "            // and request ONE cluster keyframe through the single-flight queue. Never re-sends showUI\n"
         "            // (iOS ignores unchanged-URL showUI per lab note) and never flips showETA or map night mode.\n"
         "            ++keyframeWanted;\n"
         "        }\n"
         "    }\n")
cf = rep(cf, "        else if (!shownAck || flip) type = MapCmdShow;", "        else if (!shownAck) type = MapCmdShow;")
cf = rep(cf, "        cmd.flip = (type == MapCmdShow && flip);\n", "")
cf = rep(cf, "        if (cmd.flip) { flip = false; shownAck = false; }\n", "")
cf = rep(cf, "            if (cmd.type == MapCmdShow && !cmd.flip) reshowPending = false;\n", "")
cf = rep(cf, "            if (cmd.flip) break;\n", "")
cf = rep(cf,
         "            if (reshowPending) {\n"
         "                reshowPending = false;\n"
         "                shownAck = false;\n"
         "                reacquiring = 0;\n"
         "                acknowledgedView = -1;\n"
         "                break;\n"
         "            }\n",
         "")
assert "cmd.flip" not in cf and "reshowPending" not in cf and "MapUrlFlip" not in cf
cf = cf.replace("VB/V43", "VC/V44")
save("src/cpflow.h", cf)

# 4. session.h edits
sh = load("src/session.h")
sh = rep(sh,
         '// Exact alt111_url_eta_off(MapUrl) from kamgurgul alt111_profile.c (issue #35 suggestUI flip URL).\n'
         'static const char MapUrlFlip[]="maps:/car/instrumentcluster?showETA=no&showSpeedLimit=no&showCompass=no";\n',
         '')
sh = rep(sh,
         '    w.set(d,"uiAppearanceMode",0u); w.set(d,"uiAppearanceSetting",0u); w.set(d,"mapAppearanceMode",0u); w.set(d,"mapAppearanceSetting",0u);\n'
         '    if(map) {\n'
         '        w.set(d,"name","Instrument Cluster");\n'
         '        w.set(d,"nightMode",w.truth(true));\n'
         '        // luka-dev L756-760 (map_view==0): Instrument Cluster -> supportsInstrumentClusterContent;\n'
         '        // showsInstruments -> showsInstruments=YES -> displayLocation = YES^1 = 0 (Instrument Cluster 3D/overview,\n'
         '        // NOT Center Console mirror). initWithPhysicalScreenDictionary defaults showsInstruments to NO if omitted!\n'
         '        Node *pr=w.set(d,"properties",w.array());\n'
         '        w.add(pr,w.text("Instrument Cluster")); w.add(pr,w.text("showsInstruments"));\n'
         '    }\n',
         '    if(map) {\n'
         '        w.set(d,"name","Instrument Cluster");\n'
         '        // VC/V44 Synchronized (luka-dev #148 commit 3587c86 and #78 commit 9861081; CarKit 0x1CAFDE9CC and DashBoard 0x250529D60):\n'
         '        // advertise ONLY "Instrument Cluster" (supportsInstrumentClusterContent +0xB). Omitting showsInstruments makes\n'
         '        // initWithPhysicalScreenDictionary default showsInstruments (+0xD) to NO, so DashBoard sets\n'
         '        // CRSUIInstrumentClusterSceneSettings.displayLocation = showsInstruments^1 = 1 (Center Console) -> cluster follows\n'
         '        // the center-console navigation camera style instead of displayLocation=0 complementary overview.\n'
         '        // No per-display nightMode or uiAppearance override: map follows automatic day/night; card style is HU NV12 work.\n'
         '        Node *pr=w.set(d,"properties",w.array());\n'
         '        w.add(pr,w.text("Instrument Cluster"));\n'
         '    }\n')
sh = rep(sh,
         '    // VB/V43 safeArea: UQ real-car proven area(168,8,304,414) (UQ photos measured single-row top card ~y=49..127\n'
         '    // and bottom ETA ~y=344..402, both inside dim.h visible y=34..413; platter x=170..470 inside x=88..552).\n'
         '    // Geometry check (luka-dev L152-153, scale=0.153/(110/640)=0.8896): safeW=304 < 660*scale (587) -> narrow;\n'
         '    // 0.3*safeH=124.2 > 115*scale (102.3) -> centre Layout 1; safeH=414 > 202 -> ETA allowed;\n'
         '    // platter width = clamp(304,165,300) = 300 px (protocol maximum width: full Chinese text on one row, no "...").\n'
         '    // Centered at x = 168 + 304/2 = 320 (platter occupies x=170..470, inside x=88..552 with ~82 px margin to gauges).\n'
         '    Node *v=area(0,0,wide,high);\n'
         '    Node *safe=w.set(v,"safeArea",map ? area(168,8,304,414) : area(0,0,wide,high));\n',
         '    // VC/V44 safeArea: area(168,34,304,380) matches dim.h lens window y=34..413 exactly.\n'
         '    // Geometry check (luka-dev THIRD_PARTY_NAV_APPS L152-153, scale=0.153/(110/640)=0.8896):\n'
         '    //   midX = 168 + 152 = 320, platterW = clamp(304,165,300) = 300 -> platter x=170..470 inside lens x=88..552.\n'
         '    //   safeH=380 > 202 (ETA allowed); 0.3*safeH = 114 > 115*scale (102.3) -> centred Layout 1.\n'
         '    //   originY=34 aligns top strip at y=34; originY+safeH=414 aligns ETA capsule bottom above native bar y=414\n'
         '    //   (dim_compact.h then pastes a pure black/white ETA strip flush on row 413 and slim turn strip on row 34).\n'
         '    Node *v=area(0,0,wide,high);\n'
         '    Node *safe=w.set(v,"safeArea",map ? area(168,34,304,380) : area(0,0,wide,high));\n')

sh = rep(sh,
         '// Per-display night mode addressed by cluster UUID (luka-dev): only the instrument display turns dark (black cards, white text),\n'
         '// the main screen keeps its own day/night state because it advertises no per-display nightMode override here and root nightMode stays false.\n'
         'static bool mapNight(bool on) { w.clear(); Node *p=w.dict(); w.set(p,"uuid",MapId); w.set(p,"nightMode",w.truth(on)); return command("setNightMode",p); }\n'
         '// VB/V43 kamgurgul command_showui / command_stopui / command_update_view / command_force_keyframe:\n'
         '// bare single command on Events {uuid:MapId, ...}; no bundled keyframe, no prime URL, no chain.\n'
         '// kind: 0=showUI (flip selects MapUrlFlip else MapUrl), 1=stopUI, 2=updateViewArea, 3=forceKeyFrame.\n'
         'static unsigned sendMapCmd(int kind,unsigned viewIndex,bool flip) {\n'
         '    w.clear();\n'
         '    Node *p=w.dict();\n'
         '    w.set(p,"uuid",MapId);\n'
         '    const char *name="forceKeyFrame";\n'
         '    if(kind==0) { name="showUI"; w.set(p,"url",flip?MapUrlFlip:MapUrl); }\n',
         '// VC/V44: per-display night-mode override and showETA=no flip removed (luka #212 ETA loss risk; card black done in NV12).\n'
         '// kamgurgul command_showui / command_stopui / command_update_view / command_force_keyframe:\n'
         '// bare single command on Events {uuid:MapId, ...}; showUI always uses the single canonical MapUrl.\n'
         '// kind: 0=showUI (MapUrl), 1=stopUI, 2=updateViewArea, 3=forceKeyFrame.\n'
         'static unsigned sendMapCmd(int kind,unsigned viewIndex) {\n'
         '    w.clear();\n'
         '    Node *p=w.dict();\n'
         '    w.set(p,"uuid",MapId);\n'
         '    const char *name="forceKeyFrame";\n'
         '    if(kind==0) { name="showUI"; w.set(p,"url",MapUrl); }\n')
sh = rep(sh,
         '// kamgurgul worker pump: tick releases coalesced 1 s suggestUI -> alt111_control_reshow; next() emits at most one\n'
         '// command in flight. Single-view profile never needs updateViewArea after SHOW ACK (keyframe follows only).\n',
         '// kamgurgul worker pump: tick releases coalesced 1 s suggestUI -> one cluster forceKeyFrame; next() emits at most one\n'
         '// command in flight. Single-view profile never needs updateViewArea after SHOW ACK (keyframe follows only).\n')
sh = rep(sh,
         '    if(cmd.type==cpflow::MapCmdShow) cseq=sendMapCmd(0,cmd.view,cmd.flip);\n'
         '    else if(cmd.type==cpflow::MapCmdStop) cseq=sendMapCmd(1,cmd.view,false);\n'
         '    else if(cmd.type==cpflow::MapCmdView) cseq=sendMapCmd(2,cmd.view,false);\n'
         '    else cseq=sendMapCmd(3,cmd.view,false);\n',
         '    if(cmd.type==cpflow::MapCmdShow) cseq=sendMapCmd(0,cmd.view);\n'
         '    else if(cmd.type==cpflow::MapCmdStop) cseq=sendMapCmd(1,cmd.view);\n'
         '    else if(cmd.type==cpflow::MapCmdView) cseq=sendMapCmd(2,cmd.view);\n'
         '    else cseq=sendMapCmd(3,cmd.view);\n')
sh = rep(sh,
         '            if(cpflow::cseqNumber(r.cseqText,r.cseqSize,rcseq) && mapShowUi.onResponse(rcseq,code==200u,GetTickCount())==cpflow::MapResNightSync) mapNight(true);\n'
         '        }\n'
         '        else answer(events.line,events.c,r,200,0,0,0);\n',
         '            if(cpflow::cseqNumber(r.cseqText,r.cseqSize,rcseq)) mapShowUi.onResponse(rcseq,code==200u,GetTickCount());\n'
         '        }\n'
         '        else {\n'
         '            // UQ real-car verified path: phone suggestUI arrives on Events (events.line). Answer 200 first (never -6714),\n'
         '            // then feed shared 1 s coalescer -> cluster forceKeyFrame (no showUI loop, no ETA flip, no forced nightMode).\n'
         '            answer(events.line,events.c,r,200,0,0,0);\n'
         '            static plist::Reader pe;\n'
         '            if(pe.open(r.body,r.size)) {\n'
         '                char et[24]={};\n'
         '                if(pe.text(pe.get(pe.root(),"type"),et,sizeof et) && plist::length(et)==9 && !memcmp(et,"suggestUI",9)) {\n'
         '                    mapShowUi.onSuggestUI(GetTickCount());\n'
         '                    ihu_log(L"[events] VC/V44 suggestUI on Events line: 200 OK, coalesced cluster keyframe in 1s");\n'
         '                }\n'
         '            }\n'
         '        }\n')
sh = rep(sh,
         '        if(plist::length(t)==9 && !memcmp(t,"suggestUI",9)) {                           // kamgurgul mibr_platform_control L5038-5048 (issue #35 RESHOW)\n'
         '            const unsigned nurls=p.items(p.get(p.get(p.root(),"params"),"urls"));\n'
         '            const bool ok200=answer(line,c,r,200,0,0,0);                                // HTTP 200 OK first (synchronous write)\n'
         '            mapShowUi.onSuggestUI(GetTickCount());                                      // coalesced 1 s reshow + showETA flip on Events worker\n'
         '            ihu_log(L"[control]   suggestUI (urls=%u): 200 OK, reshow in 1s",nurls);\n'
         '            return ok200;\n'
         '        }\n',
         '        if(plist::length(t)==9 && !memcmp(t,"suggestUI",9)) {                           // kamgurgul LIVI_NOOP + D2 keyframe coalescing\n'
         '            const bool ok200=answer(line,c,r,200,0,0,0);                                // HTTP 200 OK first (synchronous write)\n'
         '            mapShowUi.onSuggestUI(GetTickCount());                                      // coalesced 1 s cluster forceKeyFrame (shared debounce)\n'
         '            ihu_log(L"[control]   suggestUI: 200 OK, coalesced cluster keyframe in 1s");\n'
         '            return ok200;\n'
         '        }\n')
assert "mapNight" not in sh and "MapUrlFlip" not in sh
# Make sure narrow string "showsInstruments" is completely gone from session.h code (only inside comment text without quotes)
assert '"showsInstruments"' not in sh
assert '"setNightMode"' not in sh
sh = sh.replace("VB/V43", "VC/V44")
save("src/session.h", sh)

# 5. main.cpp edits
mc = load("src/main.cpp")
ms = mc.index("  // VB/V43: single entry for explicit Logo/tile/icon requests")
me = mc.index("  void onFull() { userCarPlayRequest(false); }") + len("  void onFull() { userCarPlayRequest(false); }")
new_ucr = '''  // VC/V44 single entry for explicit Logo/tile/launcher requests (explicitUser=true) and automatic lifecycle
  // paths (explicitUser=false). Automatic calls NEVER clear manualStop/homeLeft, NEVER kill a live Rx process,
  // NEVER touch lastUserReqAt (so a background timer can never swallow a real user's Logo tap into same-tap coalescing),
  // and NEVER pull full screen after physical Home.
  void userCarPlayRequest(bool fromProbe, bool explicitUser = true) {
    if(!shared::area) { state(4); return; }
    const DWORD nowTick=GetTickCount();
    if(explicitUser) {
      if(cpflow::sameTapWindow((unsigned)nowTick,(unsigned)lastUserReqAt,600u)) {
        // Second signal of ONE physical Logo tap (QML enterCarPlay() emits probe(1) then wantsFullScreen()):
        shared::area->stop=0; shared::area->wantMain=1; resumed=true;
        if(!homeLeft && !manualStop && last.state != FULL) { whole.touched(nowTick); askFull(); }
        ihu_log(L"[host] VC/V44 same-tap duplicate signal coalesced (%u ms apart)",(unsigned)(nowTick-lastUserReqAt));
        return;
      }
      lastUserReqAt=nowTick;
      homeLeft=false; homeLeftAt=0; manualStop=false; userFullAt=nowTick;
      if(fromProbe) { set("wiped",0); blue=0; set("blue",0); }
    }
    const check::Status st=shared::area->status;
    const bool alive=rxProcessAlive(true);
    const bool videoOnScreen=(liveShown && watching.get()!=0 && hw::motion.ready.get()!=0);
    const unsigned sinceSpawnMs=lastSpawnAt ? (unsigned)(nowTick-lastSpawnAt) : 0xFFFFFFFFu;
    cpflow::LogoRxAction act=cpflow::logoRxAction(alive,st.now!=0,(unsigned)st.problem,videoOnScreen,sinceSpawnMs);
    if(!explicitUser) {
      if(!alive && (homeLeft || manualStop)) act=cpflow::LogoKeepLive;  // automatic path stays parked after Home
      else if(alive) act=(st.now || videoOnScreen) ? cpflow::LogoKeepLive : cpflow::LogoKeepHandshaking;
    }
    if(act==cpflow::LogoKeepLive || act==cpflow::LogoKeepHandshaking) {
      shared::area->stop=0;
      shared::area->wantMain=1; resumed=true;   // session.h step() turns wantMain into stream-110 forceKeyFrame within 1 s
      ihu_log(L"[host] VC/V44 request KEEP receiver (%s): alive=%u now=%u joined=%u videoOn=%u age=%u ms explicit=%u",
              act==cpflow::LogoKeepLive ? L"live" : L"handshake/grace",alive?1u:0u,st.now,st.joined,videoOnScreen?1u:0u,sinceSpawnMs,explicitUser?1u:0u);
    } else {
      const bool allowRst=cpflow::allowLogoRestart(alive,explicitUser,(unsigned)nowTick,(unsigned)lastCleanRestartAt,(unsigned)lastSpawnAt);
      const bool permitted=explicitUser || (!homeLeft && !manualStop);
      if(allowRst && permitted) {
        lastCleanRestartAt=nowTick;
        ihu_log(L"[host] VC/V44 clean restart of receiver: alive=%u now=%u age=%u ms explicit=%u",alive?1u:0u,st.now,sinceSpawnMs,explicitUser?1u:0u);
        if(!restartReceiverClean(false)) return;
      } else {
        if(shared::area) { shared::area->stop=0; shared::area->wantMain=1; resumed=true; }
        ihu_log(L"[host] VC/V44 clean restart throttled/blocked (age=%u ms sinceRst=%u sinceSpawn=%u homeLeft=%u manualStop=%u)",
                sinceSpawnMs,lastCleanRestartAt?(unsigned)(nowTick-lastCleanRestartAt):0u,lastSpawnAt?(unsigned)(nowTick-lastSpawnAt):0u,homeLeft?1u:0u,manualStop?1u:0u);
      }
    }
    // 20 s auto-fullscreen window (own-MAC handshake + SETUP/RECORD completes in seconds, no 65 s Part-3 tail).
    // Physical Home / manualStop always win: they zero autoFullUntil and block askFull().
    autoFullUntil=(homeLeft||manualStop)?0u:(nowTick+20000u);
    lastFullBoost=nowTick;
    if(!homeLeft && !manualStop) { whole.touched(nowTick); if(last.state != FULL) askFull(); }
    if(running==0 || running==4) state(1);
  }
  void onFull() { userCarPlayRequest(false, true); }'''
mc = mc[:ms] + new_ucr + mc[me:]
mc = rep(mc, "    userCarPlayRequest(true);\n  }\n  void begin() {", "    userCarPlayRequest(true, true);\n  }\n  void begin() {")
mc = rep(mc, "if(fd.notifyProbe && !restartingForAudio) userCarPlayRequest(true);",
              "if(fd.notifyProbe && !restartingForAudio) userCarPlayRequest(true, true);")
mc = rep(mc, "autoFullUntil=nowT+90000; manualStop=false;", "autoFullUntil=nowT+20000; manualStop=false;")
mc = rep(mc, "if(!manualStop && !homeLeft && !restartingForAudio) userCarPlayRequest(true, false);",
              "if(!manualStop && !homeLeft && !restartingForAudio) userCarPlayRequest(false, false);")
mc = rep(mc, "autoFullUntil=homeLeft?0:(GetTickCount()+90000);", "autoFullUntil=homeLeft?0:(GetTickCount()+20000);")
mc = rep(mc, "autoFullUntil=homeLeft?0:(now+90000);", "autoFullUntil=homeLeft?0:(now+20000);")
assert "90000" not in mc, f"remaining 90000 in main.cpp: {[l for l in mc.splitlines() if '90000' in l]}"
mc = mc.replace("VB/V43", "VC/V44")
save("src/main.cpp", mc)

# 6. dim.h hook: apply dim_compact once per decoded frame in drawOwn() and EGL fallback draw()
dh = load("src/dim.h")
dh = rep(dh, '#include "plane.h"\n', '#include "plane.h"\n#include "dim_compact.h"\n')
dh = rep(dh,
         '                    for(U i=0;i<2;i++) {\n'
         '                        const U format=i?0x190A:0x1909;\n',
         '                    dim_compact::apply(motion.pixels,vw,vh);   // once per fresh decoded frame before texture upload\n'
         '                    for(U i=0;i<2;i++) {\n'
         '                        const U format=i?0x190A:0x1909;\n')
dh = rep(dh,
         '        good=plane::draw(motion.pixels,motion.vw,motion.vh,Top,Lines);\n',
         '        dim_compact::apply(motion.pixels,motion.vw,motion.vh);   // once per ready frame, while decoder waits on ready==1\n'
         '        good=plane::draw(motion.pixels,motion.vw,motion.vh,Top,Lines);\n')
assert dh.count("dim_compact::apply(") == 2
save("src/dim.h", dh)

# 7. Version identity metadata
qml = load("qml/main.qml")
qml = rep(qml, '  property string version: "V43"', '  property string version: "V44"')
save("qml/main.qml", qml)

pv = load("preview.py")
pv = rep(pv, "expected_ver = 'V43'", "expected_ver = 'V44'")
save("preview.py", pv)

ac = load("app.conf")
ac = rep(ac, "Version = 43\n", "Version = 44\n")
ac = rep(ac, "VersionName = 1.0.4-beta\n", "VersionName = 1.0.4-VC-V44\n")
save("app.conf", ac)

# Flush all staged files atomically only after all assertions above passed.
for rel, val in PENDING.items():
    if isinstance(val, bytes):
        (VC / rel).write_bytes(val)
    else:
        (VC / rel).write_text(val, encoding="utf-8", newline="\n")

# Remove stale VB snapshot manifest from VC tree if present
snap_file = VC / "_snapshot_hashes.json"
if snap_file.exists():
    snap_file.unlink()

# 8. Post-edit static verification sweep
for rel in ("src/finder.h", "src/receiver.cpp", "src/cpflow.h", "src/session.h", "src/main.cpp"):
    t = (VC / rel).read_text(encoding="utf-8")
    assert "VB/V43" not in t, f"stale VB/V43 in {rel}"
    assert "finder::boost" not in t
assert '"showsInstruments"' not in (VC / "src/session.h").read_text(encoding="utf-8")
assert '"uiContext"' not in (VC / "src/session.h").read_text(encoding="utf-8")
assert 'command("changeModes"' in (VC / "src/session.h").read_text(encoding="utf-8")

# Audio file hashes unchanged vs VB/UZ
expected_audio = {
    "voice.h": "080438fd4fe60dcc74a2acc7a23a4b32ee9d18c711fbcdd748e3543efdad620a",
    "lent.h": "ee34c1247a4cd00de6b1a4816903dc73f78289e7834a7556160f4519bc42dd0a",
    "route.h": "b29ba6adcaad7e628c9393dee81641fbe13b33c22f1df15191b1552397080c79",
    "mix.h": "c92ff00c902900950dbe34c2eac0ca6f95dddbd48ad243aa7ab9ef9ca62c728e",
}
for name, h in expected_audio.items():
    got = hashlib.sha256((VC / "src" / name).read_bytes()).hexdigest()
    assert got == h, f"audio hash mismatch {name}: {got}"

# finder.h byte-identical to UY
assert (VC / "src/finder.h").read_bytes() == (UY / "src/finder.h").read_bytes()

# List files that differ from VB (source set)
vb_files = {p.relative_to(VB).as_posix() for p in VB.rglob("*") if p.is_file() and "out" not in p.parts and p.name != "_snapshot_hashes.json"}
vc_files = {p.relative_to(VC).as_posix() for p in VC.rglob("*") if p.is_file() and "out" not in p.parts and p.name != "_snapshot_hashes.json"}
added = sorted(vc_files - vb_files)
removed = sorted(vb_files - vc_files)
changed = sorted(f for f in (vb_files & vc_files) if (VB / f).read_bytes() != (VC / f).read_bytes())
print("Added files vs VB:", added)
print("Removed files vs VB:", removed)
print("Changed files vs VB:", changed)
print("finder.h == UY/V40 byte-identical: OK")
print("Audio 4 headers SHA256 == locked values: OK")
print("ALL SOURCE EDITS APPLIED AND STATIC ASSERTIONS PASSED")
