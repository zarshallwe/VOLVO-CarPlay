import sys, os, hashlib, re
sys.stdout.reconfigure(encoding="utf-8")
R = r"<LOCAL_USER>\AppData\Local\Temp\sensus_final"
W0 = os.path.join(R, "work_UY_V40_final")
W = os.path.join(R, "work_VP_V57_final")
U10 = r"<LOCAL_USER>\AppData\Local\Temp\friend_u10_src\src\SensusCarPlay-XC60-Wired\src"

# 1. plist.h = UY original + verbatim U10 bytes() appended
p0 = open(os.path.join(W0, "src", "plist.h"), encoding="utf-8").read()
p1 = open(os.path.join(U10, "plist.h"), encoding="utf-8").read()
bi = p1.index("bool bytes(")
bytes_impl = p1[bi:p1.index("}", p1.index("return true;", bi)) + 2]
ti = p0.index("bool text(")
te = p0.index("}", p0.index("return true;", ti)) + 2
p = p0[:te] + "\n    " + bytes_impl + p0[te:]
assert p.replace("\n    " + bytes_impl, "") == p0
assert "bool bytes(Ref r,const Byte *&out,unsigned &len) const" in p
open(os.path.join(W, "src", "plist.h"), "w", encoding="utf-8", newline="\n").write(p)
print("plist.h: UY original + U10 bytes() only")

# 2. iap2.h verbatim
i10 = open(os.path.join(U10, "iap2.h"), "rb").read()
ivp = open(os.path.join(W, "src", "iap2.h"), "rb").read()
assert i10 == ivp
print("iap2.h verbatim byte-equal OK:", len(ivp))

# 3. session.h edits
sp = os.path.join(W, "src", "session.h")
s0 = open(os.path.join(W0, "src", "session.h"), encoding="utf-8").read()
s = s0

def rep(old, new, count=1):
    global s
    assert s.count(old) == count, ("anchor mismatch", old[:150], s.count(old))
    s = s.replace(old, new, count)

rep('#include "flow.h"\n', '#include "flow.h"\n#include "iap2.h"\n')
rep('enum : unsigned { Control=0, Events, Screen, Map, Clock, Alive, Sound, Doors=Sound+6 };',
    'enum : unsigned { Control=0, Events, Screen, Map, Clock, Alive, Sound, Doors=Sound+6, Iap=Doors };')
rep('static S door[Doors];\nstatic unsigned port[Doors];',
    'static S door[Iap+1];\nstatic unsigned port[Iap+1];')
rep('static const char MapUrl[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user";',
    'static const char MapUrl[]="maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes";')
rep('for(;i<Doors;i++) if((door[i]=sock::door(port[i]=base+i,i>=Clock))==None) break;\n        if(i==Doors) return true;',
    'for(;i<=Iap;i++) if((door[i]=sock::door(port[i]=base+i,i>=Clock))==None) break;\n        if(i>Iap) return true;')
rep('for(unsigned i=Sound;i<Doors;i++) sock::room(door[i]);',
    'for(unsigned i=Sound;i<=Iap;i++) sock::room(door[i]);')
rep('w.set(d,"uuid",map?MapId:MainId); w.set(d,"type",map?111u:110u); w.set(d,"maxFPS",30u);',
    'w.set(d,"uuid",map?MapId:MainId); w.set(d,"type",map?111u:110u); w.set(d,"maxFPS",map?15u:30u);')
rep('w.set(d,"features",10u); w.set(d,"primaryInputDevice",1u);',
    'w.set(d,"features",map?0u:10u); if(!map) w.set(d,"primaryInputDevice",1u);')

u10s = open(os.path.join(U10, "session.h"), encoding="utf-8").read()
pi = u10s.index("static void addDisplayPanel(")
pe = u10s.index("static unsigned info()")
panels_impl = u10s[pi:pe]
rep('static unsigned info() {\n', panels_impl + 'static unsigned info() {\n')
rep('    display(a,false); display(a,true);\n    a=w.set(r,"hidDevices",w.array());',
    '    display(a,false); display(a,true);\n    addDisplayPanels(r,true);\n    a=w.set(r,"hidDevices",w.array());')

push_fn = '''enum EventKind : unsigned { EventOther=0, EventViewArea=1, EventShowUI=2, EventIap=3 };
struct EventPending { unsigned cseq,kind,arg,at; };
enum : unsigned { EventQueueSize=64 };
static EventPending eventQueue[EventQueueSize];
static unsigned eventHead,eventTail;
static void pushEvent(unsigned cseq,unsigned kind,unsigned arg,unsigned at) {
    if(!cseq) return;
    if(eventTail-eventHead>=EventQueueSize) ++eventHead;
    eventQueue[eventTail++%EventQueueSize]={cseq,kind,arg,at};
}
static bool popEvent(unsigned cseq,EventPending &out) {
    while(eventHead!=eventTail && !eventQueue[eventHead%EventQueueSize].cseq) ++eventHead;
    if(eventHead==eventTail) return false;
    EventPending &head=eventQueue[eventHead%EventQueueSize];
    if(cseq && head.cseq!=cseq) return false;
    out=head; head.cseq=0; ++eventHead;
    while(eventHead!=eventTail && !eventQueue[eventHead%EventQueueSize].cseq) ++eventHead;
    return true;
}
static void resetEventsQueue() { memset(eventQueue,0,sizeof eventQueue); eventHead=eventTail=0; }
'''
rep('static void endEvents() {', push_fn + 'static void endEvents() {')
rep('static bool command(const char *type,Node *params) {',
    'static bool command(const char *type,Node *params,unsigned kind=EventOther,unsigned arg=0) {')
rep('    if(!n || !send(events.line,events.c,t,message,n)) return false;\n    return true;\n}',
    '    if(!n || !send(events.line,events.c,t,message,n)) return false;\n    pushEvent(events.cseq,kind,arg,GetTickCount());\n    return true;\n}')
rep('    const bool shown=command("showUI",p);\n    const bool key=wholePicture(MapId);\n    ihu_log(L"[events] asked for the driver display: %u %u",shown,key);\n    mapAsked=GetTickCount(); ++mapTries;',
    '    const bool shown=command("showUI",p,EventShowUI,0);\n'
    '    // U10: showUI and forceKeyFrame are not sent back-to-back; wholePicture(MapId) is throttled in step().\n'
    '    ihu_log(L"[events] asked for the driver display: %u",shown);\n'
    '    mapAsked=GetTickCount(); ++mapTries;')

rep('static void onEvents() {\n',
    'static iap2::Engine iapEngine;\n'
    'static iap2::PackageReader iapPkg;\n'
    'static bool iapEnabled;\n'
    'static unsigned liveAt;\n'
    'static unsigned mapKeyAt,mapAt;\n'
    'static bool sendIapCommand(const u8 *data,unsigned len,void *) {\n'
    '    if(events.line==None || !data || !len) return false;\n'
    '    w.clear();\n'
    '    Node *p=w.dict();\n'
    '    w.set(p,"data",w.data(data,len));\n'
    '    return command("iAPSendMessage",p,EventIap,0);\n'
    '}\n'
    'static void handleIapSendMessage(const plist::Reader &p,Ref root) {\n'
    '    if(!iapEnabled || !p.is(p.get(root,"type"),"iAPSendMessage")) return;\n'
    '    const Ref dataRef=p.get(p.get(root,"params"),"data");\n'
    '    const u8 *raw=0;\n'
    '    unsigned rawLen=0;\n'
    '    if(p.bytes(dataRef,raw,rawLen) && rawLen) {\n'
    '        iapEngine.sendFn=sendIapCommand;\n'
    '        iapEngine.feed(raw,rawLen,GetTickCount());\n'
    '    }\n'
    '}\n'
    'struct IapStream {\n'
    '    S line;\n'
    '    pairing::Cipher c;\n'
    '    u8 box[16384],plain[16384];\n'
    '    unsigned n,pn;\n'
    '    bool wanted;\n'
    '    void end() {\n'
    '        if(line!=None || wanted) ihu_log(L"[iAP2] tunnel closed (rx=%u tx=%u rg=%u man=%u lane=%u)",\n'
    '                                        iapEngine.rxFrames,iapEngine.txFrames,iapEngine.rgUpdates,\n'
    '                                        iapEngine.maneuverUpdates,iapEngine.laneUpdates);\n'
    '        sock::close(line); line=None; n=pn=0; c.on=false; wanted=false;\n'
    '        iapPkg.reset();\n'
    '        iapEngine.reset();\n'
    '    }\n'
    '    void begin(const u8 *shared,const char *seed) {\n'
    '        char salt[64]="DataStream-Salt";\n'
    '        unsigned k=15;\n'
    '        for(;*seed && k<63;) salt[k++]=*seed++;\n'
    '        salt[k]=0;\n'
    '        end();\n'
    '        pairing::derive(c.read,shared,32,salt,"DataStream-Output-Encryption-Key");\n'
    '        c.in=c.out=0; c.on=true;\n'
    '        wanted=true;\n'
    '        ihu_log(L"[iAP2] tunnel armed, waiting connect on port %u",port[Iap]);\n'
    '    }\n'
    '    void read() {\n'
    '        if(n>=sizeof box) { ihu_log(L"[iAP2] tunnel rx buffer full"); end(); return; }\n'
    '        const int got=sock::receive(line,box+n,sizeof box-n);\n'
    '        if(got<=0) { ihu_log(L"[iAP2] tunnel closed by phone"); end(); return; }\n'
    '        n+=(unsigned)got; heard=GetTickCount();\n'
    '        if(!c.open(box,n,plain,pn,sizeof plain)) {\n'
    '            ihu_log(L"[iAP2] tunnel decrypt failed");\n'
    '            end();\n'
    '            return;\n'
    '        }\n'
    '        const bool ok=iapPkg.feed(plain,pn,[](const u8 *body,unsigned blen) {\n'
    '            iapEngine.sendFn=sendIapCommand;\n'
    '            iapEngine.feed(body,blen,GetTickCount());\n'
    '        });\n'
    '        pn=0;\n'
    '        if(!ok) end();\n'
    '    }\n'
    '};\n'
    'static IapStream iapStream;\n'
    'static void onEvents() {\n')

old_refuse = [ln for ln in s0.splitlines(True) if 'the phone refuses a command' in ln][0]
assert old_refuse.startswith('        if(begins(r.method')
rep(old_refuse + '        else answer(events.line,events.c,r,200,0,0,0);\n',
    '        if(begins(r.method,r.methodSize,"RTSP/") || begins(r.method,r.methodSize,"HTTP/")) {\n'
    '            const unsigned code=r.pathSize==3 ? decimal(r.path,r.pathSize) : 0u;\n'
    '            EventPending ev={};\n'
    '            if(popEvent(r.cseq,ev)) {\n'
    '                if(code!=200) ihu_log(L"[events] reply %u CSeq %u kind %u (%u body bytes)",code,ev.cseq,ev.kind,r.size);\n'
    '            } else if(code!=200) ihu_log(L"[events] unexpected reply %u (cseq %u, %u body bytes)",code,r.cseq,r.size);\n'
    '        } else {\n'
    '            plist::Reader p;\n'
    '            if(ends(r.path,r.pathSize,"/command") && p.open(r.body,r.size)) handleIapSendMessage(p,p.root());\n'
    '            answer(events.line,events.c,r,200,0,0,0);\n'
    '        }\n')

rep('    screen[0].end(); screen[1].end(); endEvents();',
    '    screen[0].end(); screen[1].end(); iapStream.end(); endEvents();\n'
    '    iapEnabled=false; liveAt=0; mapKeyAt=mapAt=0;')
rep('            } else ihu_log(L"[session] stream %u is not known here",type);',
    '            } else if(type==130) {\n'
    '                char clientUuid[64]={};\n'
    '                p.text(p.get(s,"clientTypeUUID"),clientUuid,sizeof clientUuid);\n'
    '                if(iapEnabled && !memcmp(clientUuid,iap2::ClientTypeUuid,sizeof iap2::ClientTypeUuid-1)) {\n'
    '                    char seedText[32]={};\n'
    '                    idText(p,p.get(s,"seed"),seedText);\n'
    '                    iapStream.begin(verify.shared,seedText);\n'
    '                    Node *o=w.add(all,w.dict());\n'
    '                    w.set(o,"type",130u); w.set(o,"streamID",1u); w.set(o,"dataPort",port[Iap]);\n'
    '                    ihu_log(L"[iAP2] SETUP type 130 matched, dataPort %u",port[Iap]);\n'
    '                } else {\n'
    '                    wchar_t wu[64]; wide(wu,clientUuid,plist::length(clientUuid));\n'
    '                    ihu_log(L"[session] DataStream 130 ignored (enabled=%u): %s",iapEnabled?1u:0u,wu);\n'
    '                }\n'
    '            } else ihu_log(L"[session] stream %u is not known here",type);')
rep('    bool second=false;\n    for(unsigned i=0;i<p.items(offered) && i<40;i++) {',
    '    bool second=false; iapEnabled=false;\n    for(unsigned i=0;i<p.items(offered) && i<40;i++) {')
rep('        second|=p.is(p.item(offered,i),"altScreen");',
    '        second|=p.is(p.item(offered,i),"altScreen");\n'
    '        if(p.is(p.item(offered,i),"iAPChannel")) iapEnabled=true;')
rep('    w.add(f,w.text("viewAreas")); w.add(f,w.text("altScreen"));',
    '    w.add(f,w.text("viewAreas")); w.add(f,w.text("altScreen"));\n'
    '    if(iapEnabled) w.add(f,w.text("iAPChannel"));')
rep('if(begins(r.method,r.methodSize,"RECORD")) { status->live=status->now=1; return answer(line,c,r,200,0,0,0); }',
    'if(begins(r.method,r.methodSize,"RECORD")) { status->live=status->now=1; liveAt=GetTickCount(); return answer(line,c,r,200,0,0,0); }')
rep('            else if(type==100 || type==101) { sounds[type-100].end(); if(type==100) status->soundKind=0; }',
    '            else if(type==130) iapStream.end();\n'
    '            else if(type==100 || type==101) { sounds[type-100].end(); if(type==100) status->soundKind=0; }')
rep('    events.line=None;\n    screen[0].pictures=',
    '    events.line=None;\n'
    '    iapEnabled=false; liveAt=0; mapKeyAt=mapAt=0;\n'
    '    iapStream.line=None; iapStream.n=iapStream.pn=0; iapStream.c.on=false; iapStream.wanted=false;\n'
    '    iapPkg.reset(); iapEngine.reset();\n'
    '    resetEventsQueue();\n'
    '    screen[0].pictures=')
rep('    enum { Lines=3, Count=Doors+Lines+3 };', '    enum { Lines=3, Count=Iap+1+Lines+4 };')
rep('    for(unsigned i=0;i<Doors;i++) list[i]=door[i];\n    for(unsigned i=0;i<Lines;i++) list[Doors+i]=lines[i].line;\n    list[Doors+3]=events.line; list[Doors+4]=screen[0].line; list[Doors+5]=screen[1].line;',
    '    for(unsigned i=0;i<=Iap;i++) list[i]=door[i];\n    for(unsigned i=0;i<Lines;i++) list[Iap+1+i]=lines[i].line;\n    list[Iap+4]=events.line; list[Iap+5]=screen[0].line; list[Iap+6]=screen[1].line; list[Iap+7]=iapStream.line;')
rep('    if(events.line!=None && status->now && screen[0].wanted && !screen[1].count && mapTries<4 && (!mapTries || t-mapAsked>5000)) askMap();\n    if(events.line!=None && status->now) {',
    '    // U10: iAP2 detect/ack/retransmit timers run independent of RECORD; showUI follows U10 cadence.\n'
    '    if(events.line!=None && iapEnabled && (iapStream.line!=None || iapEngine.state!=iap2::Engine::Idle)) {\n'
    '        iapEngine.sendFn=sendIapCommand;\n'
    '        iapEngine.tick(t);\n'
    '    }\n'
    '    if(events.line!=None && status->now && status->offers==1 && screen[0].wanted) {\n'
    '        const bool firstReady=!mapTries && (screen[1].count || (screen[1].line!=None && t-mapAt>=1500) || (liveAt && t-liveAt>=1500));\n'
    '        const bool retry=mapTries && !status->decoder && !screen[1].count && mapTries<4 && t-mapAsked>5000;\n'
    '        if(firstReady || retry) { askMap(); mapKeyAt=t; }\n'
    '        if(!status->decoder && screen[1].line!=None) {\n'
    '            if(t-mapKeyAt>=1200 && (wantMap || t-mapAt>=2000)) { wantMap=0; mapKeyAt=t; wholePicture(MapId); }\n'
    '        }\n'
    '    }\n'
    '    if(events.line!=None && status->now) {')
rep('        for(unsigned i=0;i<2;i++) if(screen[i].line!=None && *want[i] && t-keyAt[i]>1000) { *want[i]=0; keyAt[i]=t; wholePicture(i?MapId:MainId); }',
    '        if(screen[0].line!=None && *want[0] && t-keyAt[0]>1000) { *want[0]=0; keyAt[0]=t; wholePicture(MainId); }')
rep('    for(unsigned i=0;i<Lines;i++) if(ready[Doors+i] && lines[i].line==list[Doors+i]) lines[i].read();\n    if(ready[Doors+3] && events.line==list[Doors+3]) onEvents();\n    for(unsigned i=0;i<2;i++) if(ready[Doors+4+i] && screen[i].line==list[Doors+4+i]) screen[i].read();',
    '    for(unsigned i=0;i<Lines;i++) if(ready[Iap+1+i] && lines[i].line==list[Iap+1+i]) lines[i].read();\n    if(ready[Iap+4] && events.line==list[Iap+4]) onEvents();\n    for(unsigned i=0;i<2;i++) if(ready[Iap+5+i] && screen[i].line==list[Iap+5+i]) { if(i==1) mapAt=t; screen[i].read(); }\n    if(ready[Iap+7] && iapStream.line==list[Iap+7]) iapStream.read();')
rep('    for(unsigned i=Control;i<=Map;i++) {', '    for(unsigned i=Control;i<=Iap;i++) {')
rep('        } else {\n            Stream &t2=screen[i-Screen];',
    '        } else if(i==Iap) {\n'
    '            if(!iapStream.wanted || iapStream.line!=None) { sock::close(s); continue; }\n'
    '            iapStream.line=s; iapStream.n=iapStream.pn=0;\n'
    '            iapEngine.sendFn=sendIapCommand;\n'
    '            iapEngine.start(GetTickCount());\n'
    '            ihu_log(L"[iAP2] tunnel open");\n'
    '        } else {\n            Stream &t2=screen[i-Screen];')

open(sp, "w", encoding="utf-8", newline="\n").write(s)
print("session.h patched. Old len:", len(s0), "new len:", len(s))

# 4. version fingerprints only
rp = os.path.join(W, "src", "receiver.cpp")
rc = open(rp, encoding="utf-8").read()
rc0 = open(os.path.join(W0, "src", "receiver.cpp"), encoding="utf-8").read()
assert rc == rc0 and rc.count("UY/V40") == 1
rc = rc.replace("UY/V40 upstream-klusekP 111 640x480 1:1, no self-exit",
                "VP/V57 UY-V40 base + friend U10 iAP2/111 verbatim cluster, V90 dim 1:1, no self-exit")
open(rp, "w", encoding="utf-8", newline="\n").write(rc)

mp = os.path.join(W, "src", "main.cpp")
mc = open(mp, encoding="utf-8").read()
mc0 = open(os.path.join(W0, "src", "main.cpp"), encoding="utf-8").read()
assert mc == mc0
n = mc.count("UY/V40 probe(1):")
assert n >= 3, n
mc = mc.replace("UY/V40 probe(1):", "VP/V57 probe(1):")
open(mp, "w", encoding="utf-8", newline="\n").write(mc)
print("main.cpp fingerprint lines replaced:", n)

ac = open(os.path.join(W, "app.conf"), encoding="utf-8").read()
assert re.search(r"^Version = 40$", ac, re.M)
ac = re.sub(r"(?m)^Version = 40$", "Version = 57", ac)
open(os.path.join(W, "app.conf"), "w", encoding="utf-8", newline="\n").write(ac)
q = open(os.path.join(W, "qml", "main.qml"), encoding="utf-8").read()
assert q.count('property string version: "V40"') == 1
q = q.replace('property string version: "V40"', 'property string version: "V57"')
open(os.path.join(W, "qml", "main.qml"), "w", encoding="utf-8", newline="\n").write(q)
pv = open(os.path.join(W, "preview.py"), encoding="utf-8").read()
assert pv.count("expected_ver = 'V40'") == 1
pv = pv.replace("expected_ver = 'V40'", "expected_ver = 'V57'")
open(os.path.join(W, "preview.py"), "w", encoding="utf-8", newline="\n").write(pv)

# 5. diff gates vs UY
def fmap(root):
    out = {}
    for root2, dirs, files in os.walk(root):
        rel = os.path.relpath(root2, root)
        dirs[:] = [d for d in dirs if not (rel == "." and d == "out") and d != "__pycache__"]
        for f in files:
            if f.endswith(".pyc"): continue
            p2 = os.path.join(root2, f)
            out[os.path.relpath(p2, root).replace("\\", "/")] = hashlib.sha256(open(p2, "rb").read()).hexdigest()
    return out
m0, m1 = fmap(W0), fmap(W)
added = sorted(set(m1) - set(m0))
removed = sorted(set(m0) - set(m1))
modified = sorted(k for k in set(m0) & set(m1) if m0[k] != m1[k])
print("ADDED vs UY:", added)
print("REMOVED vs UY:", removed)
print("MODIFIED vs UY:", modified)
assert added == ["src/iap2.h"], added
assert removed == [], removed
assert modified == ["app.conf", "preview.py", "qml/main.qml", "src/main.cpp", "src/plist.h", "src/receiver.cpp", "src/session.h"], modified

# 6. V90 geometry/audio must stay byte identical
for f in ("dim.h", "plane.h", "wall.h", "decoder.h", "chip.h", "pairing.h", "crypto.h", "status.h", "sock.h"):
    assert m0["src/" + f] == m1["src/" + f], f
assert "area(88,42,464,370)" in s
assert s.count("maps:/car/instrumentcluster") == 1
assert "maneuverLayout=topAligned&showETA=yes" in s
assert "displayPanels" in s and "showsInstruments" in s and "iAPSendMessage" in s and "iAPChannel" in s
assert "inside.c" not in s and "altScreenSuggestUIURLs" not in s and "luka" not in s.lower()
print("VP FILE DIFF GATES + V90 GEOMETRY PRESERVATION PASS")
