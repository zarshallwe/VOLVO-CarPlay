from pathlib import Path

ROOT = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
WF = ROOT / "work_final"


def load(rel):
    p = WF / rel
    raw = p.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), rel
    crlf = b"\r\n" in raw
    return p, raw.decode("utf-8").replace("\r\n", "\n"), crlf


def save(p, text, crlf):
    out = text.replace("\n", "\r\n") if crlf else text
    p.write_bytes(out.encode("utf-8"))


def rep(text, old, new, label):
    n = text.count(old)
    assert n == 1, f"{label}: expected 1 match, got {n}"
    return text.replace(old, new, 1)


# ---------------- cpflow.h: wired lifecycle, no 12-second suicide loop ----------------
p, t, nl = load("src/cpflow.h")
t = rep(t, '''    return false;
}

// Background watchdog: while the app window is visible in the foreground and not manually stopped,''', '''    return false;
}

// Wired-only build: recognise leftover Bluetooth helper processes so a clean takeover can terminate them
// before they write shared::area->stop=1. Never matches View, receiver or OEM processes.
inline bool nameIsBtProcess(const wchar_t *pathOrName) {
    const wchar_t *exe = baseNameW(pathOrName);
    if (!exe || !*exe) return false;
    if (eqI(exe, L"SensusCarPlayBluetooth.exe")) return true;
    if (!startsWithI(exe, L"carplay") || !endsWithI(exe, L"bt.exe")) return false;
    unsigned n = 0; while (exe[n]) ++n;
    return n >= 14; // "carplay"(7) + at least one tag char + "bt.exe"(6)
}

// Background watchdog: while the app window is visible in the foreground and not manually stopped,''', "cpflow add bt matcher")
t = rep(t, '''inline bool shouldAutoRetry(bool shown, bool manualStop, bool blueWorking, bool libWorking,
                            int running, bool statusNow, unsigned nowTick, unsigned lastSpawnAt) {
    if (!shown || manualStop || blueWorking || libWorking) return false;
    if (statusNow) return false;
    if (running != 2 && running != 3) return false;
    return (unsigned)(nowTick - lastSpawnAt) >= 12000u;
}''', '''inline bool shouldAutoRetry(bool shown, bool manualStop, bool blueWorking, bool libWorking,
                            int running, bool statusNow, unsigned nowTick, unsigned lastSpawnAt) {
    (void)blueWorking; // wired-only: Bluetooth state can never gate lifecycle decisions
    if (!shown || manualStop || libWorking || statusNow) return false;
    if (running == 1) return false; // active receiver: 25 s no-progress stall detector owns this state
    if (running == 2 || running == 3 || running == 4)
        return (unsigned)(nowTick - lastSpawnAt) >= 20000u;
    if (running == 0 && lastSpawnAt)
        return (unsigned)(nowTick - lastSpawnAt) >= 25000u;
    return false;
}''', "cpflow shouldAutoRetry")
t = rep(t, '''inline StartAction startDecision(bool sharedOk, int running, bool statusNow, unsigned nowTick, unsigned lastSpawnAt) {
    if (!sharedOk) return StartNow; // caller maps !sharedOk to state(4) without spawning
    if (statusNow) return KeepHealthyReceiver; // session established: never interrupt live CarPlay audio/video on tap!
    if (running == 1 && (unsigned)(nowTick - lastSpawnAt) < 45000u) return KeepHealthyReceiver; // handshake window matches 45s stall gate
    return StartNow; // not streaming and outside startup window: clean takeover (kill stale leftovers + respawn)
}''', '''inline StartAction startDecision(bool sharedOk, int running, bool statusNow, unsigned nowTick, unsigned lastSpawnAt) {
    if (!sharedOk) return StartNow;
    if (statusNow) return KeepHealthyReceiver; // live CarPlay is never interrupted by a Logo tap
    // running==1 is a LIVE receiver process (initialising or in a session), not an exited one. Give a fresh
    // wired start 18 s, then let an explicit tap cleanly restart a stale receiver instead of ignoring the tap.
    if (running == 1 && (unsigned)(nowTick - lastSpawnAt) < 18000u) return KeepHealthyReceiver;
    return StartNow;
}''', "cpflow startDecision")
save(p, t, nl)

# ---------------- finder.h: always call with our own MAC ----------------
p, t, nl = load("src/finder.h")
t = rep(t, '''#ifdef CP_HOST_FIX
    u8 origMac[6]; memcpy(origMac,pairing::me.mac,6);
    cpflow::FinderState fstate={0,0};
    enum : unsigned { EscalateMs=10000u };
#endif
''', "", "finder escalation declarations")
old = t[t.index("#ifdef CP_HOST_FIX\n        const unsigned nowT=GetTickCount();"):]
end_marker = "#endif\n    }\n    for(int i=0;i<Refs;i++) drop(i);"
assert old.count(end_marker) == 1
block = old[:old.index(end_marker) + len("#endif\n")]
new = '''        // Wired-only: always announce and call with our own Device ID. Borrowing the factory DiPO MAC made
        // its port-7000 service collide with ours and could send the phone into a long reconnect backoff.
        if(joined) { tries=1; pause=3000; asked=GetTickCount(); }
        if(stage==5 && !joined && tries<1000000u && (!tries || GetTickCount()-asked>pause)) {
            ++tries;
            const bool yes=ask(pairing::me.mac);
            pause=yes ? 2500 : 1500;
            asked=GetTickCount();
        }
'''
t = t.replace(block, new, 1)
save(p, t, nl)

# ---------------- main.cpp ----------------
p, t, nl = load("src/main.cpp")
t = rep(t, '''  check::Status seen={};
  DWORD readAt=0,changedAt=0;''', '''  check::Status seen={};
  DWORD readAt=0,changedAt=0,progressAt=0;''', "main progressAt member")
t = rep(t, '''    const check::Status s=shared::area ? shared::area->status : check::Status{};
    if(s.magic==check::Magic && s.run!=0 &&
       (s.run!=seen.run || s.ms!=seen.ms || s.step!=seen.step || s.now!=seen.now || s.problem!=seen.problem)) {
      seen=s; changedAt=now; publish();
      if(s.step==check::StepDone) { if(running==1 || running==0) state(2); }
      else if(running!=1) state(1);
    }
    if(running==1 && now-changedAt>45000) state(3);''', '''    const check::Status s=shared::area ? shared::area->status : check::Status{};
    if(s.magic==check::Magic && s.run!=0) {
      // s.ms advances every 500 ms and is NOT handshake progress. Only real state transitions refresh progressAt.
      const bool progress=s.run!=seen.run || s.step!=seen.step || s.now!=seen.now || s.problem!=seen.problem ||
        s.joined!=seen.joined || s.phone!=seen.phone || s.paired!=seen.paired || s.verified!=seen.verified ||
        s.session!=seen.session || s.live!=seen.live;
      seen=s; publish();
      if(progress) progressAt=now;
      if(s.step==check::StepDone) { if(running!=0) state(2); }
      else if(running==0 || running==2 || running==3) state(1);
    }
    // A live but quiet session is healthy; only a receiver that never reaches RECORD can be declared stalled.
    if(running==1 && !seen.now && now-progressAt>25000u) state(3);''', "main readStatus")
t = rep(t, '''  void readBlue() {
    if(!shared::area) return;
    auto &b=shared::area->blue;
    if(blue!=1) { if(blue || !b.beat || b.done) return; blue=1; blueAt=GetTickCount(); }      // one that an earlier window has started
    if(b.beat!=blueBeat) { blueBeat=b.beat; blueAt=GetTickCount(); }
    if(__atomic_load_n(&b.done,__ATOMIC_ACQUIRE)) blue=2; else if(GetTickCount()-blueAt>15000) { blue=3; shared::area->stop=1; }
    if(blue==1 && running>1) b.stop=1;
    set("hotspot",(int)b.hotspot); set("knocks",(int)b.knocks); set("far",(int)b.far);
    set("blueStep",(int)b.step); set("blueError",(int)b.error); set("blue",blue);
  }''', '''  void readBlue() {
    // Wired-only: no Bluetooth heartbeat may stop or gate the receiver.
    blue=0;
    set("hotspot",0); set("knocks",0); set("far",0);
    set("blueStep",0); set("blueError",0); set("blue",0);
  }''', "main readBlue")
t = rep(t, '''    if(what==5) {
      if(!shared::area) return;
      if(blue==1) { shared::area->blue.stop=1; return; }
      if(running==1) return;
    }
    if(blue==1) return;
''', "", "main remove wireless probe")
t = rep(t, '''#ifdef CP_HOST_FIX
    if(what!=1 && what!=5) return;
    const bool air=what==5;
    set("wiped",0); blue=0; set("blue",0);''', '''#ifdef CP_HOST_FIX
    if(what!=1) return; // wireless probe(5) is deliberately absent in this wired-only build
    set("wiped",0); blue=0; set("blue",0);''', "main CP probe header")
t = rep(t, '''    if(!restartReceiverClean(air)) return;
#else''', '''    if(!restartReceiverClean(false)) return;
#else''', "main restart false")
t = rep(t, '''#endif
    if(!air) return;
    set("blueStep",0); set("blueError",0); set("hotspot",0); set("knocks",0); set("far",0);
    wsprintfW(path,L"%s" CP_BT_EXE,g_dir);
    if(ihu_spawn(path,0)) { blue=1; blueAt=GetTickCount(); }
    else { ihu_log(L"[host] the wireless test did not start, error %u",GetLastError()); blue=3; shared::area->stop=1; }
    set("blue",blue);
  }''', '''#endif
#ifndef CP_HOST_FIX
    if(!air) return;
    set("blueStep",0); set("blueError",0); set("hotspot",0); set("knocks",0); set("far",0);
    wsprintfW(path,L"%s" CP_BT_EXE,g_dir);
    if(ihu_spawn(path,0)) { blue=1; blueAt=GetTickCount(); }
    else { ihu_log(L"[host] the wireless test did not start, error %u",GetLastError()); blue=3; shared::area->stop=1; }
    set("blue",blue);
#endif
  }''', "main BT spawn guard")
t = rep(t, '''    int dw,dh;
    if(upw*ush > uph*usw) {
      dh=ph; dw=(int)(uph*usw/ush);
    } else {
      dw=pw; dh=(int)(upw*ush/usw);
    }
    if(dw<1) dw=1; if(dh<1) dh=1;''', '''    int dw,dh;
    if(upw>=usw && uph>=ush) {
      // Native 748x856 source pixels map to exactly 748x856 physical pixels: no crop, upscale or interpolation.
      dw=(int)usw; dh=(int)ush;
    } else if(upw*ush > uph*usw) {
      dh=ph; dw=(int)(uph*usw/ush); // only an unusually small layout gets aspect-preserving containment
    } else {
      dw=pw; dh=(int)(upw*ush/usw);
    }
    if(dw<1) dw=1; if(dh<1) dh=1;''', "main fitVideo native")
t = rep(t, '''  bool restartReceiverClean(bool air) {
    ihu_log(L"[host] clean takeover (stop leftovers and start fresh receiver)");
    stopOldReceivers();''', '''  bool restartReceiverClean(bool air) {
    (void)air; // wired-only
    ihu_log(L"[host] clean takeover (stop leftovers and start fresh wired receiver)");
    stopLeftoverBtProcesses();
    stopOldReceivers();''', "main restart cleanup")
t = rep(t, '''    shared::area->air.on=air;
    seen=check::Status{};
    publish();
    wchar_t path[320];''', '''    shared::area->air.on=0;
    seen=check::Status{};
    publish();
    wchar_t path[320];''', "main force air off")
t = rep(t, '''    lastSpawnAt=GetTickCount();
    if(!ihu_spawn(path,0))''', '''    lastSpawnAt=GetTickCount(); progressAt=lastSpawnAt;
    if(!ihu_spawn(path,0))''', "main progress reset")
# Generalise the existing snapshot helper with an optional BT filter (default keeps all old call sites intact).
t = rep(t, '''  static bool listReceiverPids(DWORD *pids,unsigned maxN,unsigned &count) {''', '''  static bool listReceiverPids(DWORD *pids,unsigned maxN,unsigned &count,bool btOnly=false) {''', "main pid helper signature")
t = rep(t, '''          if((!selfId || p.id!=selfId) && count<maxN && cpflow::nameIsReceiverProcess(p.exe,CP_RX_EXE)) pids[count++]=p.id;''', '''          const bool wanted=btOnly ? cpflow::nameIsBtProcess(p.exe) : cpflow::nameIsReceiverProcess(p.exe,CP_RX_EXE);
          if((!selfId || p.id!=selfId) && count<maxN && wanted) pids[count++]=p.id;''', "main pid helper filter")
t = rep(t, '''  void stopOldReceivers() {
    if(shared::area) shared::area->stop=1;''', '''  void stopLeftoverBtProcesses() {
    DWORD pids[16]; unsigned n=0;
    if(!listReceiverPids(pids,16,n,true) || !n) return;
    HANDLE core=LoadLibraryW(L"coredll.dll");
    HANDLE (*openP)(DWORD,BOOL,DWORD)=0; BOOL (*termP)(HANDLE,DWORD)=0;
    void *g1=core ? (void*)GetProcAddressW(core,L"OpenProcess") : 0; if(g1) memcpy(&openP,&g1,sizeof openP);
    void *g2=core ? (void*)GetProcAddressW(core,L"TerminateProcess") : 0; if(g2) memcpy(&termP,&g2,sizeof termP);
    if(openP && termP) for(unsigned i=0;i<n;i++) {
      HANDLE hp=openP(0,0,pids[i]); if(!hp) hp=openP(0x1f0fff,0,pids[i]);
      if(hp) { termP(hp,0); CloseHandle(hp); }
    }
    const DWORD began=GetTickCount();
    while((unsigned)(GetTickCount()-began)<600u) {
      if(!listReceiverPids(pids,16,n,true) || !n) break;
      Sleep(60);
    }
  }
  void stopOldReceivers() {
    if(shared::area) shared::area->stop=1;''', "main stop BT helper")
save(p, t, nl)

# ---------------- paint.h: full UV + nearest sampling ----------------
p, t, nl = load("src/paint.h")
t = rep(t, '''            // Strictly isotropic source UV overscan (us == vs = 0.97167056 -> src x 10.44..737.25, y 15.75..847.50,
            // exact 748:856 aspect ratio, zero horizontal stretch). Cuts outer black corner arcs down to tiny ~90-deg
            // corners while keeping right green bar (src x<=729, +8px margin) and Dock bottom icons (src y<=844) intact.
            "attribute vec2 p; varying mediump vec2 uv; void main(){gl_Position=vec4(p,0.,1.);uv=(p*vec2(.5,-.5)+.5)*vec2(0.97167056,0.97167056)+vec2(0.01395778,0.01839953);}",''', '''            // Full source UV: every one of the 748x856 source pixels is retained. hw::where is native-sized,
            // so texel centres coincide with physical pixels and no edge controls are cropped or magnified.
            "attribute vec2 p; varying mediump vec2 uv; void main(){gl_Position=vec4(p,0.,1.);uv=p*vec2(.5,-.5)+.5;}",''', "paint UV")
t = rep(t, '''            for(U k=0;k<4;k++) TexParameteri(texture,0x2800+k,k<2?0x2601:0x812F);''', '''            for(U k=0;k<4;k++) TexParameteri(texture,0x2800+k,k<2?0x2600:0x812F); // GL_NEAREST: no resampling blur''', "paint nearest")
save(p, t, nl)

# ---------------- plane.h: exact 640x480 one-to-one sampling ----------------
p, t, nl = load("src/plane.h")
t = rep(t, '''// ---- the picture: NV12, full range, BT.601. The source 640x480 matches the plane's size; draw all 480 lines
// with a mild centred overscan (1.03896x both ways) so the map runs under the gauge arcs and leaves no black band.
// Screen centre 320 stays on source centre 320, and every buffer row is written on every frame.
enum : U { SrcX0=12, SrcY0=9, SrcW=616, SrcH=462 };''', '''// ---- the picture: NV12, full range, BT.601. Source and plane are both exactly 640x480.
// Zero overscan: colL[x]=x, colC[x/2]=x and sr=r, hence one source pixel per physical pixel with no crop,
// resampling or stretching. Every buffer row is written on every frame.
enum : U { SrcX0=0, SrcY0=0, SrcW=640, SrcH=480 };''', "plane 1to1")
save(p, t, nl)

# ---------------- dim.h: card finishing on the decoder's private copy ----------------
p, t, nl = load("src/dim.h")
t = rep(t, '''#include "plane.h"
namespace dim {''', '''#include "plane.h"
#include "dim_edge.h"
namespace dim {''', "dim include")
t = rep(t, '''        good=plane::draw(motion.pixels,motion.vw,motion.vh,Top,Lines);''', '''        if(motion.vw==640 && motion.vh==480) dim_edge::apply(motion.pixels);
        good=plane::draw(motion.pixels,motion.vw,motion.vh,Top,Lines);''', "dim apply")
save(p, t, nl)

# ---------------- session.h: map wake, layout, suggestUI, automatic map appearance ----------------
p, t, nl = load("src/session.h")
t = rep(t, '''static const char MapUrl[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user&maneuverLayout=topAligned";
static const char MapUrlRoot[]="maps:/car/instrumentcluster";''', '''static const char MapUrl[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no&maneuverLayout=topAligned";
static const char MapUrlRoot[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no&maneuverLayout=topAligned";''', "session URLs")
start = t.index("// Live driver-display activation.")
end = t.index("static MapWake mapWake;", start) + len("static MapWake mapWake;")
new_wake = '''// Low-frame-rate-safe driver-display activation. A stationary cluster map may produce far fewer than 2 fps;
// frame COUNT PROGRESS, not fps, confirms liveness. Never alternate URLs or repeatedly reset the map camera.
struct MapWake {
    bool confirmed, askedOnce;
    unsigned tries, lastActAt, lastCount, lastFrameAt;
    enum Act : unsigned { None=0, AskTarget=1, AskRoot=2 }; // AskRoot retained for source compatibility; never emitted
    MapWake() { reset(); }
    void reset() { confirmed=askedOnce=false; tries=lastActAt=lastCount=lastFrameAt=0; }
    Act tick(bool live,unsigned count,unsigned now) {
        if(!live) { if(confirmed || askedOnce || tries || lastCount) reset(); return None; }
        if(count!=lastCount) { lastCount=count; lastFrameAt=now; confirmed=true; }
        if(!askedOnce) {
            askedOnce=true; tries=1; lastActAt=now;
            if(count) { confirmed=true; lastFrameAt=now; }
            return AskTarget;
        }
        if(!confirmed) {
            const unsigned interval=tries<3 ? 20000u : 60000u; // bounded backoff; no 3.5 s camera reset loop
            if(now-lastActAt<interval) return None;
            lastActAt=now; ++tries;
            return AskTarget;
        }
        // Once frames arrived, only a genuinely dead stream earns a gentle re-ask (45 s quiet + 30 s cooldown).
        if(lastFrameAt && now-lastFrameAt>=45000u && now-lastActAt>=30000u) {
            lastActAt=now; ++tries;
            return AskTarget;
        }
        return None;
    }
};
static MapWake mapWake;
static unsigned mapSuggestAt=0,mapSuggestDone=0;'''
t = t[:start] + new_wake + t[end:]
t = rep(t, '''    w.set(d,"features",10u); w.set(d,"primaryInputDevice",1u);
    w.set(d,"cornerMasks",w.truth(false)); w.set(d,"adjacentViewAreas",w.array());
    // 0 = automatic appearance per TANG21_APPEARANCE.md; leaving these declared lets setNightMode work on the phone.
    w.set(d,"uiAppearanceMode",0u); w.set(d,"uiAppearanceSetting",0u); w.set(d,"mapAppearanceMode",0u); w.set(d,"mapAppearanceSetting",0u);
    if(map) w.set(d,"nightMode",w.truth(true));           // dark card background with white text on the cluster only
    // Top-aligned compact platter centred on x=320. With SrcY0=9, SrcH=462->480 overscan, source y=56 maps to
    // screen line 49 (below the native top bar at ~28) and source y=400 maps to screen line 406 (above the
    // native thin line at ~418). safeW=304 keeps ETA km text visible; 0.3*safeH=103.2 > 115*scale=102.4.
    Node *v=area(0,0,wide,high);
    Node *safe=w.set(v,"safeArea",map ? area(168,56,304,344) : area(0,0,wide,high));''', '''    w.set(d,"features",map?0u:10u); w.set(d,"primaryInputDevice",map?0u:1u);
    w.set(d,"cornerMasks",w.truth(false)); w.set(d,"adjacentViewAreas",w.array());
    // No uiAppearance*/mapAppearance* declarations and no per-map nightMode override: the map follows iOS/AutoNavi
    // automatic day/night. Cards are independently finished to black/white by dim_edge.h on the car side.
    // Measured UP geometry: turn top=originY-6 and ETA bottom=originY+safeH+54. originY=8, safeH=414 therefore
    // puts them at source rows 2 and 476; dim_edge bridges the remaining 2/3 rows to the native black frames.
    Node *v=area(0,0,wide,high);
    Node *safe=w.set(v,"safeArea",map ? area(168,8,304,414) : area(0,0,wide,high));''', "session display geometry")
t = rep(t, '''        if(begins(r.method,r.methodSize,"RTSP/") || begins(r.method,r.methodSize,"HTTP/")) { if(!begins(r.path,r.pathSize,"200")) ihu_log(L"[events] the phone refuses a command: %u%u%u",r.pathSize>2?r.path[0]-'0':0,r.pathSize>2?r.path[1]-'0':0,r.pathSize>2?r.path[2]-'0':0); }
        else answer(events.line,events.c,r,200,0,0,0);''', '''        if(begins(r.method,r.methodSize,"RTSP/") || begins(r.method,r.methodSize,"HTTP/")) { if(!begins(r.path,r.pathSize,"200")) ihu_log(L"[events] the phone refuses a command: %u%u%u",r.pathSize>2?r.path[0]-'0':0,r.pathSize>2?r.path[1]-'0':0,r.pathSize>2?r.path[2]-'0':0); }
        else {
            answer(events.line,events.c,r,200,0,0,0);
            // Third-party navigation announces its instrument-cluster URL with suggestUI. Acknowledge first,
            // then coalesce requests and apply our known full-parameter URL later in step() (no recursive command).
            static plist::Reader pr;
            if(pr.open(r.body,r.size)) {
                char type[24]={};
                if(pr.text(pr.get(pr.root(),"type"),type,sizeof type) && plist::length(type)==9 && !memcmp(type,"suggestUI",9)) {
                    const Ref urls=pr.get(pr.get(pr.root(),"params"),"urls");
                    for(unsigned i=0;i<pr.items(urls) && i<8;i++) {
                        char u[160]={};
                        if(pr.text(pr.item(urls,i),u,sizeof u) && begins(u,plist::length(u),"maps:/car/instrumentcluster")) {
                            mapSuggestAt=GetTickCount()|1u;
                            ihu_log(L"[events] phone suggested the instrument cluster");
                            break;
                        }
                    }
                }
            }
        }''', "session suggestUI parser")
t = rep(t, '''    clock_.phone=Address{}; mapAsked=mapTries=0; mapWake.reset();''', '''    clock_.phone=Address{}; mapAsked=mapTries=0; mapWake.reset(); mapSuggestAt=mapSuggestDone=0;''', "session suggest reset")
t = rep(t, '''    if(clock_.phone.b[0] && t-clock_.last>=1000) askTime();
    switch(mapWake.tick(events.line!=None && status->now,screen[1].count,t)) {''', '''    if(clock_.phone.b[0] && t-clock_.last>=1000) askTime();
    if(mapSuggestAt && events.line!=None && status->now && (int)(t-mapSuggestAt)>=350) {
        mapSuggestAt=0;
        if(t-mapSuggestDone>=15000u) { mapSuggestDone=t; askMapTarget(); wholePicture(MapId); }
    } else if(events.line==None || !status->now) mapSuggestAt=0;
    switch(mapWake.tick(events.line!=None && status->now,screen[1].count,t)) {''', "session suggest step")
t = rep(t, '''    case MapWake::AskRoot: askMapRoot(); break;''', '''    case MapWake::AskRoot: askMapTarget(); break;''', "session no root switch")
t = rep(t, '''    if(events.line!=None && status->now && wantNight!=nightSent) { if(night(wantNight!=0)) { nightSent=wantNight; nightFor(MapId,true); } }''', '''    if(events.line!=None && status->now && wantNight!=nightSent) { if(night(wantNight!=0)) nightSent=wantNight; }''', "session global night only")
save(p, t, nl)

# ---------------- voice.h: bounded unmute after reconnect ----------------
p, t, nl = load("src/voice.h")
t = rep(t, '''    HANDLE out=0; unsigned k=0,written=0; int e=1; bool good=true; unsigned c,rate,chunk,in,came,ended;
next:''', '''    HANDLE out=0; unsigned k=0,written=0,unmuteEnd=0,unmuteNext=0; int e=1; bool good=true,unmuteArmed=false; unsigned c,rate,chunk,in,came,ended;
next:''', "voice unmute declarations")
t = rep(t, '''    good=true; stuck=false; written=0;''', '''    good=true; stuck=false; written=0; unmuteArmed=false; unmuteEnd=unmuteNext=0;''', "voice unmute reset")
t = rep(t, '''        const unsigned now=GetTickCount();
        if(in!=s.in) { in=s.in; came=now; }''', '''        const unsigned now=GetTickCount();
        // Reconnect/source switching can leave the media DSP muted. Retry only during the first 4.5 s of music;
        // afterwards a driver's deliberate mute remains untouched. ::voice::media avoids the local bool 'media'.
        if(s.kind==1 && !s.call && carPlays()) {
            if(!unmuteArmed) { unmuteArmed=true; unmuteEnd=now+4500u; unmuteNext=now; }
            if((int)(unmuteEnd-now)>0 && (int)(now-unmuteNext)>=0 && mute && ::voice::media) {
                mute(::voice::media,0); unmuteNext=now+900u;
            }
        }
        if(in!=s.in) { in=s.in; came=now; }''', "voice unmute window")
save(p, t, nl)

# ---------------- QML version ----------------
p, t, nl = load("qml/main.qml")
t = rep(t, 'property string version: "V31"', 'property string version: "V32"', "qml version")
save(p, t, nl)

print("UQ source replacements applied successfully")
