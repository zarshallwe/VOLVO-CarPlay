import pathlib, shutil

root = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
wf = root / "work_final"
bak = root / "up_v31_src_backup_r2"
bak.mkdir(exist_ok=True)
for rel in ["src/session.h", "src/paint.h"]:
    dst = bak / (rel.replace("/", "_"))
    if not dst.exists():
        shutil.copy2(wf / rel, dst)

p = wf / "src/session.h"
t = p.read_text(encoding="utf-8")

def rep(old, new):
    global t
    n = t.count(old)
    assert n == 1, "expected 1 occurrence, got %d for:\n%s" % (n, old[:160])
    t = t.replace(old, new)

# 1) MapUrlRoot + MapWake struct right after MapUrl
old1 = 'static const char MapUrl[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user&maneuverLayout=topAligned";'
new1 = old1 + '''
static const char MapUrlRoot[]="maps:/car/instrumentcluster";
// Live driver-display activation. On stream 111 iOS often pushes one static overview card first; if we gated
// showUI on !screen[1].count, that single preview frame permanently stopped us asking for the live scene.
// Liveness is confirmed by decrypted 111 frame rate (>=6 frames in a 3s window after an ask). Dual-URL switch
// (root URL, then 500ms later full URL) works around iOS ignoring showUI for the URL it is already on.
struct MapWake {
    bool confirmed;
    unsigned tries, phase, phaseAt, lastActAt, watchAt, lastCount, sampleFrames, sampleStart, lastFrameAt;
    enum Act : unsigned { None=0, AskTarget=1, AskRoot=2 };
    void reset() { confirmed=false; tries=phase=phaseAt=lastActAt=watchAt=lastCount=sampleFrames=sampleStart=lastFrameAt=0; }
    Act tick(bool live,unsigned count,unsigned now) {
        if(!live) { if(confirmed||tries||phase||lastActAt) reset(); return None; }
        if(watchAt==0 || now-watchAt>=500) {
            const unsigned delta = watchAt==0 ? 0u : (count>=lastCount ? count-lastCount : 0u);
            if(delta) lastFrameAt=now;
            if(watchAt!=0 && now-sampleStart>=3000) {
                if(!confirmed && lastActAt!=0 && sampleFrames+delta>=6) { confirmed=true; phase=0; }
                sampleStart=now; sampleFrames=delta;
            } else sampleFrames+=delta;
            watchAt=now; lastCount=count;
        }
        if(confirmed) {
            if(lastFrameAt!=0 && now-lastFrameAt<10000u) return None;
            reset();
        }
        if(phase==1) {
            if(now-phaseAt<500u) return None;
            phase=0; lastActAt=now;
            return AskTarget;
        }
        if(lastActAt==0) {
            lastActAt=now; tries=1; sampleStart=now; sampleFrames=0; watchAt=now; lastCount=count;
            return AskTarget;
        }
        const unsigned interval = tries<12 ? 3500u : 10000u;
        if(now-lastActAt<interval) return None;
        lastActAt=now; ++tries;
        if((tries&1u)==0) { phase=1; phaseAt=now; return AskRoot; }
        return AskTarget;
    }
};
static MapWake mapWake;'''
rep(old1, new1)

# 2) display(): physical size + restore appearance=0
rep(
'    w.set(d,"widthPhysical",map?110u:129u); w.set(d,"heightPhysical",map?83u:148u);\n'
'    w.set(d,"features",10u); w.set(d,"primaryInputDevice",1u);\n'
'    w.set(d,"cornerMasks",w.truth(false)); w.set(d,"adjacentViewAreas",w.array());\n'
'    if(map) w.set(d,"nightMode",w.truth(true));           // dark card background with white text on the cluster only',
'    // Main physical size scaled isotropically (748:856 = 144:164.6 -> 165): shrinks Dashboard cards ~10% so the map is taller.\n'
'    w.set(d,"widthPhysical",map?110u:144u); w.set(d,"heightPhysical",map?83u:165u);\n'
'    w.set(d,"features",10u); w.set(d,"primaryInputDevice",1u);\n'
'    w.set(d,"cornerMasks",w.truth(false)); w.set(d,"adjacentViewAreas",w.array());\n'
'    // 0 = automatic appearance per TANG21_APPEARANCE.md; leaving these declared lets setNightMode work on the phone.\n'
'    w.set(d,"uiAppearanceMode",0u); w.set(d,"uiAppearanceSetting",0u); w.set(d,"mapAppearanceMode",0u); w.set(d,"mapAppearanceSetting",0u);\n'
'    if(map) w.set(d,"nightMode",w.truth(true));           // dark card background with white text on the cluster only'
)

# 3) safeArea
rep(
'    // Top-aligned compact platter centred on x=320: keeps the self-car arrow off the corners and clear of the\n'
'    // car\'s top bar (line ~25) and the thin line above the trip data (~line 420 after overscan). safeH=356 also\n'
'    // clears iOS\'s automatic centre-layout gate (0.3*safeH > 115*scale) if the URL hint were ignored.\n'
'    Node *v=area(0,0,wide,high);\n'
'    Node *safe=w.set(v,"safeArea",map ? area(168,44,304,356) : area(0,0,wide,high));',
'    // Top-aligned compact platter centred on x=320. With SrcY0=9, SrcH=462->480 overscan, source y=56 maps to\n'
'    // screen line 49 (below the native top bar at ~28) and source y=400 maps to screen line 406 (above the\n'
'    // native thin line at ~418). safeW=304 keeps ETA km text visible; 0.3*safeH=103.2 > 115*scale=102.4.\n'
'    Node *v=area(0,0,wide,high);\n'
'    Node *safe=w.set(v,"safeArea",map ? area(168,56,304,344) : area(0,0,wide,high));'
)

# 4) askMapTarget / askMapRoot
rep(
'''static void askMap() {
    w.clear();
    Node *p=w.dict();
    w.set(p,"uuid",MapId); w.set(p,"url",MapUrl);
    const bool shown=command("showUI",p);
    const bool key=wholePicture(MapId);
    const bool nk=nightFor(MapId,true);
    ihu_log(L"[events] asked for the driver display: %u %u, night %u",shown,key,nk);
    mapAsked=GetTickCount(); ++mapTries;
}''',
'''static void askMapTarget() {
    w.clear();
    Node *p=w.dict();
    w.set(p,"uuid",MapId); w.set(p,"url",MapUrl);
    const bool shown=command("showUI",p);
    const bool key=wholePicture(MapId);
    const bool nk=nightFor(MapId,true);
    ihu_log(L"[events] driver display target asked: %u %u, night %u, map frames %u",shown,key,nk,screen[1].count);
    mapAsked=GetTickCount();
}
static void askMapRoot() {
    w.clear();
    Node *p=w.dict();
    w.set(p,"uuid",MapId); w.set(p,"url",MapUrlRoot);
    const bool shown=command("showUI",p);
    ihu_log(L"[events] driver display root url switch: %u, map frames %u",shown,screen[1].count);
}'''
)

# 5) RECORD fresh start resets mapWake
rep(
'    if(begins(r.method,r.methodSize,"RECORD")) { status->live=status->now=1; return answer(line,c,r,200,0,0,0); }',
'    if(begins(r.method,r.methodSize,"RECORD")) { const bool freshStart=!status->now; status->live=status->now=1; if(freshStart) mapWake.reset(); return answer(line,c,r,200,0,0,0); }'
)

# 6) endSession resets mapWake
rep(
'    clock_.phone=Address{}; mapAsked=mapTries=0;',
'    clock_.phone=Address{}; mapAsked=mapTries=0; mapWake.reset();'
)

# 7) step() askMap replacement + wantMap without socket requirement
rep(
'    if(events.line!=None && status->now && screen[0].wanted && !screen[1].count && mapTries<4 && (!mapTries || t-mapAsked>5000)) askMap();',
'''    switch(mapWake.tick(events.line!=None && status->now,screen[1].count,t)) {
    case MapWake::AskTarget: askMapTarget(); break;
    case MapWake::AskRoot: askMapRoot(); break;
    default: break;
    }'''
)
rep(
'        if(wantMap && screen[1].line!=None && t-keyAt[1]>1000) { wantMap=0; keyAt[1]=t; wholePicture(MapId); }',
'        if(wantMap && t-keyAt[1]>1000) { wantMap=0; keyAt[1]=t; wholePicture(MapId); }'
)

p.write_text(t, encoding="utf-8")
print("session.h updated OK; length:", len(t))
print("mapTries refs remaining (unused static? check):", t.count("mapTries"))
