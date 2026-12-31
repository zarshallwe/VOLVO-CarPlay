import pathlib

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_VD_V45_final'
UZ = R / 'work_UZ_V41_final'

reps = []

reps.append(('''// VD/V45: kamgurgul 1.4..1.9 active_alt_url_copy default format (libaltscreen111_gen2.c L1309).
// ItemType 3 root (map + turn card + ETA); showETA=yes explicit (absent defaults to disabled=2);
// NO maneuverLayout -> justification=0 automatic layout -> centre compact Layout 1 for our narrow safeArea
// (preserves showETAWithTurnCard=1 per luka-dev #212; no Right prime, no maneuverLayout override).
static const char MapUrl[]="maps:/car/instrumentcluster?showETA=yes&showSpeedLimit=no&showCompass=no";''',
'''// VD/V45: klusekP SensusCarPlay session.h L25 verbatim auto-layout URL (no maneuverLayout -> iOS justification 0
// automatic layout, itemType 3 root = map + turn card + ETA; showETA=yes explicit; showSpeedLimit=user; showCompass=no).
// Never flipped (no showETA=no/yes oscillation that rebuilt VB scenes), never initWithLayout override.
static const char MapUrl[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user";'''))

reps.append(('''    if(map) {
        w.set(d,"name","Instrument Cluster");
        // VD/V45 Synchronized (luka-dev #148 commit 3587c86 and #78 commit 9861081; CarKit 0x1CAFDE9CC and DashBoard 0x250529D60):
        // advertise ONLY "Instrument Cluster" (supportsInstrumentClusterContent +0xB). Omitting showsInstruments makes
        // initWithPhysicalScreenDictionary default showsInstruments (+0xD) to NO, so DashBoard sets
        // CRSUIInstrumentClusterSceneSettings.displayLocation = showsInstruments^1 = 1 (Center Console) -> cluster follows
        // the center-console navigation camera style instead of displayLocation=0 complementary overview.
        // No per-display nightMode or uiAppearance override: map follows automatic day/night; card style is HU NV12 work.
        Node *pr=w.set(d,"properties",w.array());
        w.add(pr,w.text("Instrument Cluster"));
    }''',
'''    if(map) {
        w.set(d,"name","Instrument Cluster");
        // VD/V45 Complementary (luka-dev alt_get_cluster_properties default map_view=0 = ALT_MAP_VIEW_COMPLEMENTARY):
        // advertise ["Instrument Cluster", "showsInstruments"]. Per luka alt_get_cluster_properties_n + DashBoard:
        //   has "showsInstruments" -> showsInstruments=YES -> CRSUIInstrumentClusterSceneSettings.displayLocation = 0
        //   -> Maps binds instrumentClusterCameraStyle (complementary 3D heading-navigation camera on cluster) independently
        //      from center console panoramaMapCameraStyle (full overview). displayLocation=1 (VC, omitting showsInstruments)
        //      instead mirrored the center console camera -> VC drew 2D north-up overview on cluster.
        // Proven on THIS car's iPhone + AMap by VA/V42 real photo va_real_4984.jpg: with showsInstruments present,
        // cluster drew AMap green route line, traffic lights, heading arrow and ETA. No per-display nightMode or
        // appearance override here (day/night automatic; AMap card notch/ETA styling is VD AMap-only NV12 work).
        Node *pr=w.set(d,"properties",w.array());
        w.add(pr,w.text("Instrument Cluster"));
        w.add(pr,w.text("showsInstruments"));
    }'''))

reps.append(('''    // Visible cluster lens window on the 640x480 stream (dim.h): x=88..552, y=34..413.
    // VD/V45 safeArea: area(168,34,304,380) matches dim.h lens window y=34..413 exactly.
    // Geometry check (luka-dev THIRD_PARTY_NAV_APPS L152-153, scale=0.153/(110/640)=0.8896):
    //   midX = 168 + 152 = 320, platterW = clamp(304,165,300) = 300 -> platter x=170..470 inside lens x=88..552.
    //   safeH=380 > 202 (ETA allowed); 0.3*safeH = 114 > 115*scale (102.3) -> centred Layout 1.
    //   originY=34 aligns top strip at y=34; originY+safeH=414 aligns ETA capsule bottom above native bar y=414
    //   (dim_compact.h then pastes a pure black/white ETA strip flush on row 413 and slim turn strip on row 34).
    Node *v=area(0,0,wide,high);
    Node *safe=w.set(v,"safeArea",map ? area(168,34,304,380) : area(0,0,wide,high));''',
'''    // Visible cluster lens window on the 640x480 stream (dim.h): x=88..552, y=34..413.
    // VD/V45 native full-lens safeArea: area(88,42,464,370). Stream stays native 640x480 @30 fps and physical 110x83 mm.
    // Geometry check (luka-dev THIRD_PARTY_NAV_APPS, scale=0.153/(110/640)=0.8896):
    //   midX = 88 + 232 = 320, platterW = clamp(464,165,300) = 300 -> platter x=170..470 (identical card platter width
    //   and center to VC's 300px platter, while map viewArea/width restores full 464px native lens width so AMap draws
    //   a full-width navigation map between the speedometer and tachometer instead of a narrow 304px strip).
    //   safeH=370 > 202 (ETA allowed); 0.3*safeH = 111 > 115*scale (102.3) -> centred Layout 1;
    //   originY=42 sits below stock temperature/time bar and originY+safeH=412 <= lens bottom 414 (ETA island y=362..414
    //   in dim_compact.h already verified by vd_safearea_sim NV12 test).
    Node *v=area(0,0,wide,high);
    Node *safe=w.set(v,"safeArea",map ? area(88,42,464,370) : area(0,0,wide,high));'''))

reps.append(('''static Line lines[3];
static Line *owner;''',
'''static Line lines[3];
static Line *owner;
// VD/V45 pre-SETUP progress clocks kept OUTSIDE struct Line (struct Line and 'struct Sounds {'..'static Line lines[3];'
// remain byte-identical to UZ audio baseline for sound). Plain in-memory static array, zero shared memory / no files.
// bornAt = accept time; stepAt = last real handshake request (pair-setup/pair-verify/auth-setup/info/SETUP/RECORD).
// OPTIONS heartbeats and /feedback do NOT refresh stepAt -> pre-SETUP zombies expire in 12 s instead of forever.
static struct PreClock { unsigned bornAt, stepAt; } preClock[3];
static PreClock *clockOf(const Line *l) {
    for(int i=0;i<3;i++) if(&lines[i]==l) return &preClock[i];
    return 0;
}'''))

reps.append(('''void Line::end() { if(owner==this) { endSession(); ++status->ended; } sock::close(line); line=None; n=pn=0; c.on=false; good=false; verify.open=setup.open=false; }''',
'''void Line::end() { if(owner==this) { endSession(); ++status->ended; } sock::close(line); line=None; n=pn=0; c.on=false; good=false; verify.open=setup.open=false; if(PreClock *pc=clockOf(this)) pc->bornAt=pc->stepAt=0; }'''))

reps.append(('''    owner=this; ++status->session; heard=GetTickCount();''',
'''    owner=this; ++status->session; heard=GetTickCount();
    if(PreClock *pc=clockOf(this)) { const unsigned nowT=GetTickCount(); pc->bornAt=pc->stepAt=nowT; }'''))

reps.append(('''    const bool pairSetup=ends(r.path,r.pathSize,"/pair-setup"),pairVerify=ends(r.path,r.pathSize,"/pair-verify"),auth=ends(r.path,r.pathSize,"/auth-setup"),about=ends(r.path,r.pathSize,"/info");''',
'''    const bool pairSetup=ends(r.path,r.pathSize,"/pair-setup"),pairVerify=ends(r.path,r.pathSize,"/pair-verify"),auth=ends(r.path,r.pathSize,"/auth-setup"),about=ends(r.path,r.pathSize,"/info");
    if(pairSetup || pairVerify || auth || about || begins(r.method,r.methodSize,"SETUP") || begins(r.method,r.methodSize,"RECORD")) { if(PreClock *pc=clockOf(this)) pc->stepAt=GetTickCount(); }'''))

reps.append(('''            // UQ real-car verified path: phone suggestUI arrives on Events (events.line). Answer 200 first (never -6714),
            // then feed shared 1 s coalescer -> cluster forceKeyFrame (no showUI loop, no ETA flip, no forced nightMode).''',
'''            // VD/V45 luka-dev suggestUI path: phone suggestUI arrives on Events (events.line). Answer HTTP 200 first (never -6714),
            // then feed shared debouncer (800 ms quiet / 2500 ms max wait) -> mapShowStep single-flight pump sends ONE direct
            // showUI(MapUrl) (luka auto-layout non-prime path, NO stopUI, NO URL flip) + forceKeyFrame.'''))
reps.append(('''                    ihu_log(L"[events] VD/V45 suggestUI on Events line: 200 OK, coalesced cluster keyframe in 1s");''',
'''                    ihu_log(L"[events] VD/V45 suggestUI on Events line: 200 OK, luka direct showUI+keyframe scheduled");'''))

reps.append(('''        if(plist::length(t)==9 && !memcmp(t,"suggestUI",9)) {                           // kamgurgul LIVI_NOOP + D2 keyframe coalescing
            const bool ok200=answer(line,c,r,200,0,0,0);                                // HTTP 200 OK first (synchronous write)
            mapShowUi.onSuggestUI(GetTickCount());                                      // coalesced 1 s cluster keyframe (shared debounce)
            ihu_log(L"[control]   suggestUI: 200 OK, coalesced cluster keyframe in 1s");
            return ok200;
        }''',
'''        if(plist::length(t)==9 && !memcmp(t,"suggestUI",9)) {                           // luka-dev alt_on_control("suggestUI")
            const bool ok200=answer(line,c,r,200,0,0,0);                                // HTTP 200 OK first (synchronous write)
            mapShowUi.onSuggestUI(GetTickCount());                                      // debounced direct showUI(MapUrl) via single-flight step pump
            ihu_log(L"[control]   suggestUI: 200 OK, luka direct showUI+keyframe scheduled");
            return ok200;
        }'''))

reps.append(('''    for(Line &l:lines) l.line=None;
    for(unsigned i=Sound;i<Doors;i++) sock::room(door[i]);''',
'''    for(Line &l:lines) l.line=None;
    for(int i=0;i<3;i++) preClock[i].bornAt=preClock[i].stepAt=0;
    for(unsigned i=Sound;i<Doors;i++) sock::room(door[i]);'''))

reps.append(('''    for(Line &l:lines) if(l.line!=None && &l!=owner && t-l.heardAt>30000) { ihu_log(L"[control] an idle line is closed"); l.end(); }''',
'''    // VD/V45: close pre-SETUP lines that have gone 12 s without REAL handshake progress (OPTIONS/feedback heartbeats
    // alone do not count) or 30 s since last byte; owner (live session) is never touched. Frees line pool from zombies.
    for(Line &l:lines) {
        if(l.line==None) continue;
        const PreClock *pc=clockOf(&l);
        const bool exp=cpflow::preSetupLineExpired(t, pc?pc->bornAt:0u, pc?pc->stepAt:0u, l.heardAt, &l==owner);
        if(exp) { ihu_log(L"[control] VD/V45 closing idle/stalled pre-SETUP line"); l.end(); }
    }'''))

reps.append(('''            if(l) { l->line=s; l->from=from; l->heardAt=GetTickCount(); } else sock::close(s);''',
'''            if(l) { l->line=s; l->from=from; l->heardAt=GetTickCount(); if(PreClock *pc=clockOf(l)) pc->bornAt=pc->stepAt=l->heardAt; } else sock::close(s);'''))

reps.append(('''static void finish() { for(Line &l:lines) if(l.line!=None) l.end(); endSession(); for(S &s:door) { sock::close(s); s=None; } }
}''',
'''static void finish() { for(Line &l:lines) if(l.line!=None) l.end(); endSession(); for(S &s:door) { sock::close(s); s=None; } }

// VD/V45 finder join truth: a live session OR a control line that is actively handshaking (born/step < 12 s ago).
// A bare TCP socket idle for minutes (OPTIONS-only zombie) no longer suppresses finder invitations.
static bool finderJoinedNow(unsigned t) {
    if(owner || (status && status->now)) return true;
    for(int i=0;i<3;i++) {
        if(lines[i].line==None) continue;
        if(cpflow::lineCountsForFinderJoin(t, preClock[i].bornAt, preClock[i].stepAt)) return true;
    }
    return false;
}
// Explicit Logo kick: immediately close non-owner control lines with no real handshake progress for >= ms
// (never closes owner or any live session), so the immediate HTTP /connect invite lands on clean sockets.
static unsigned closeStalledPreSetup(unsigned ms) {
    const unsigned t=GetTickCount(); unsigned closed=0;
    for(int i=0;i<3;i++) {
        Line &l=lines[i];
        if(l.line==None || &l==owner) continue;
        const unsigned ref=preClock[i].stepAt ? preClock[i].stepAt : (preClock[i].bornAt ? preClock[i].bornAt : l.heardAt);
        if(ref && (unsigned)(t-ref)>=ms) { l.end(); ++closed; }
    }
    return closed;
}
}'''))

p = W / 'src/session.h'
txt = p.read_bytes().decode('utf-8').replace('\r\n', '\n')
for idx, (old, new) in enumerate(reps):
    cnt = txt.count(old)
    assert cnt == 1, f'session.h rep#{idx} count={cnt} != 1:\n{old[:200]}'
    txt = txt.replace(old, new, 1)

# --- Pre-write verification on IN-MEMORY txt (nothing on disk touched if any check fails) ---
uz_s = (UZ / 'src/session.h').read_text(encoding='utf-8').replace('\r\n', '\n')
def fblock(t, marker):
    i = t.index(marker); b = t.index('{', i); depth = 0
    for j in range(b, len(t)):
        if t[j] == '{': depth += 1
        elif t[j] == '}':
            depth -= 1
            if depth == 0: return t[i:j+1]
    raise ValueError('unbalanced ' + marker)
def seg(t, a, b):
    i = t.index(a); j = t.index(b, i); return t[i:j]

for m in ('static void format(Node *to', 'static void latency(Node *to', 'static bool change(unsigned type) {', 'static void fingers() {', 'struct Sounds {'):
    assert fblock(txt, m) == fblock(uz_s, m), ('audio block vs UZ changed', m)
for a, b in [('static void format(Node *to', 'static Node *area('), ('struct Sounds {', 'static Line lines[3];'), ('    a=w.set(r,"audioLatencies",w.array());', '    a=w.set(r,"extendedFeatures",w.array());')]:
    assert seg(txt, a, b) == seg(uz_s, a, b), ('audio vs UZ diff', a)

for a, b in [('static const char MainId[]=', '\n'),
             ('static const char MapUrl[]=', 'static const char ListType[]'),
             ('enum : unsigned { Width=', '};'),
             ('static plist::Writer w;', '#define FINGER'),
             ('#define FINGER', 'static char macText[18];'),
             ('static char macText[18];', '// ---- the lines')]:
    s0 = txt.index(a); s1 = txt.index(b, s0)
    assert s1 > s0, ('cut anchor broken', a, b)

assert txt.count('command("changeModes"') == 1 and 'w.set(p,"resourceID",1u)' not in txt and 'w.set(o,"resourceID",2u)' in txt
assert 'MapUrlFlip' not in txt and 'mapNight' not in txt
assert 'MapUrl[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user";' in txt
assert 'area(88,42,464,370)' in txt and 'area(168,34,304,380)' not in txt and 'area(168,8,304,414)' not in txt
assert txt.count('mapShowUi.endGeneration()') >= 2
for bad in ('VC/V44', 'VB/V43', 'VA/V42', 'UZ/V41'):
    assert bad not in txt, ('stale version literal in comments/code', bad)

p.write_bytes(txt.replace('\n', '\r\n').encode('utf-8'))
print('session.h PATCHED + pre-write UZ audio identity & cut anchors VERIFIED OK')
