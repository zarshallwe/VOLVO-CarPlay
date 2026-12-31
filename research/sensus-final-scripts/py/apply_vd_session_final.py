import pathlib

R = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W = R / 'work_VD_V45_final'
UZ = R / 'work_UZ_V41_final'

reps = [
    (
        'static const char MapUrl[]="maps:/car/instrumentcluster?showETA=yes&showSpeedLimit=no&showCompass=no";',
        'static const char MapUrl[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user";',
    ),
    (
        'NO maneuverLayout -> justification=0 automatic layout -> centre compact Layout 1 for our narrow safeArea',
        'NO maneuverLayout -> justification=0 automatic layout (klusekP verbatim MapUrl, full-width safeArea 464x370)',
    ),
    (
        '// VD/V45 Synchronized (luka-dev #148 commit 3587c86 and #78 commit 9861081; CarKit 0x1CAFDE9CC and DashBoard 0x250529D60):\n'
        '        // advertise ONLY "Instrument Cluster" (supportsInstrumentClusterContent +0xB). Omitting showsInstruments makes\n'
        '        // initWithPhysicalScreenDictionary default showsInstruments (+0xD) to NO, so DashBoard sets\n'
        '        // CRSUIInstrumentClusterSceneSettings.displayLocation = showsInstruments^1 = 1 (Center Console) -> cluster follows\n'
        '        // the center-console navigation camera style instead of displayLocation=0 complementary overview.',
        '// VD/V45 Complementary (luka-dev alt_get_cluster_properties default map_view=0 = ALT_MAP_VIEW_COMPLEMENTARY):\n'
        '        // advertise ["Instrument Cluster", "showsInstruments"] -> showsInstruments=YES -> displayLocation = 0 ->\n'
        '        // DashBoard CRSUIInstrumentClusterSceneSettings.displayLocation = 0 (Instrument Cluster) and Maps binds\n'
        '        // complementary instrumentClusterCameraStyle (3D heading navigation camera on cluster) independently from\n'
        '        // center console panoramaMapCameraStyle (full overview). Omitting showsInstruments sets displayLocation=1\n'
        '        // (mirror center console camera -> VC produced 2D overview on cluster). AMap cluster route proof on this\n'
        '        // exact car: VA-era real photo va_real_4984.jpg drew green route + lights + ETA with showsInstruments present.',
    ),
    (
        '        w.add(pr,w.text("Instrument Cluster"));\n    }',
        '        w.add(pr,w.text("Instrument Cluster"));\n        w.add(pr,w.text("showsInstruments"));\n    }',
    ),
    (
        '// VD/V45 safeArea: area(168,34,304,380) matches dim.h lens window y=34..413 exactly.',
        '// VD/V45 safeArea: area(88,42,464,370) restores full 464px native lens width for navigation view.',
    ),
    (
        'map ? area(168,34,304,380) : area(0,0,wide,high)',
        'map ? area(88,42,464,370) : area(0,0,wide,high)',
    ),
    (
        'static Line lines[3];\nstatic Line *owner;',
        'static Line lines[3];\nstatic Line *owner;\n'
        '// VD/V45 pre-SETUP progress clocks OUTSIDE struct Line and outside all sound-audio slices (audio byte-identical to\n'
        '// audio baseline build). bornAt=accept tick; stepAt=last real handshake request tick (pair-setup/pair-verify/auth/\n'
        '// info/SETUP/RECORD). OPTIONS heartbeats and /feedback never refresh stepAt -> pre-SETUP zombies die in 12 s.\n'
        'static struct PreClock { unsigned bornAt, stepAt; } preClock[3];\n'
        'static PreClock *clockOf(const Line *l) {\n'
        '    for(int i=0;i<3;i++) if(&lines[i]==l) return &preClock[i];\n'
        '    return 0;\n'
        '}',
    ),
    (
        'void Line::end() { if(owner==this) { endSession(); ++status->ended; } sock::close(line); line=None; n=pn=0; c.on=false; good=false; verify.open=setup.open=false; }',
        'void Line::end() { if(owner==this) { endSession(); ++status->ended; } sock::close(line); line=None; n=pn=0; c.on=false; good=false; verify.open=setup.open=false; if(PreClock *pc=clockOf(this)) pc->bornAt=pc->stepAt=0; }',
    ),
    (
        'owner=this; ++status->session; heard=GetTickCount();',
        'owner=this; ++status->session; heard=GetTickCount();\n'
        '    if(PreClock *pc=clockOf(this)) { const unsigned nowT=GetTickCount(); pc->bornAt=pc->stepAt=nowT; }',
    ),
    (
        'const bool pairSetup=ends(r.path,r.pathSize,"/pair-setup"),pairVerify=ends(r.path,r.pathSize,"/pair-verify"),auth=ends(r.path,r.pathSize,"/auth-setup"),about=ends(r.path,r.pathSize,"/info");',
        'const bool pairSetup=ends(r.path,r.pathSize,"/pair-setup"),pairVerify=ends(r.path,r.pathSize,"/pair-verify"),auth=ends(r.path,r.pathSize,"/auth-setup"),about=ends(r.path,r.pathSize,"/info");\n'
        '    if(pairSetup || pairVerify || auth || about || begins(r.method,r.methodSize,"SETUP") || begins(r.method,r.methodSize,"RECORD")) { if(PreClock *pc=clockOf(this)) pc->stepAt=GetTickCount(); }',
    ),
    (
        'ihu_log(L"[events] VD/V45 suggestUI on Events line: 200 OK, coalesced cluster keyframe in 1s");',
        'ihu_log(L"[events] VD/V45 suggestUI on Events line: 200 OK, luka direct showUI+keyframe scheduled");',
    ),
    (
        'ihu_log(L"[control]   suggestUI: 200 OK, coalesced cluster keyframe in 1s");',
        'ihu_log(L"[control]   suggestUI: 200 OK, luka direct showUI+keyframe scheduled");',
    ),
    (
        '    for(Line &l:lines) l.line=None;\n    for(unsigned i=Sound;i<Doors;i++) sock::room(door[i]);',
        '    for(Line &l:lines) l.line=None;\n    for(int i=0;i<3;i++) preClock[i].bornAt=preClock[i].stepAt=0;\n    for(unsigned i=Sound;i<Doors;i++) sock::room(door[i]);',
    ),
    (
        '    for(Line &l:lines) if(l.line!=None && &l!=owner && t-l.heardAt>30000) { ihu_log(L"[control] an idle line is closed"); l.end(); }',
        '    // VD/V45: close non-owner pre-SETUP lines with no REAL handshake progress for 12 s (or 30 s silent bytes).\n'
        '    // OPTIONS and /feedback keep heardAt fresh but never stepAt, so a zombie socket cannot hold the pool forever.\n'
        '    for(Line &l:lines) {\n'
        '        if(l.line==None) continue;\n'
        '        const PreClock *pc=clockOf(&l);\n'
        '        const bool exp=cpflow::preSetupLineExpired(t, pc?pc->bornAt:0u, pc?pc->stepAt:0u, l.heardAt, &l==owner);\n'
        '        if(exp) { ihu_log(L"[control] VD/V45 closing idle/stalled pre-SETUP line"); l.end(); }\n'
        '    }',
    ),
    (
        'if(l) { l->line=s; l->from=from; l->heardAt=GetTickCount(); } else sock::close(s);',
        'if(l) { l->line=s; l->from=from; l->heardAt=GetTickCount(); if(PreClock *pc=clockOf(l)) pc->bornAt=pc->stepAt=l->heardAt; } else sock::close(s);',
    ),
    (
        'static void finish() { for(Line &l:lines) if(l.line!=None) l.end(); endSession(); for(S &s:door) { sock::close(s); s=None; } }\n}',
        'static void finish() { for(Line &l:lines) if(l.line!=None) l.end(); endSession(); for(S &s:door) { sock::close(s); s=None; } }\n\n'
        '// VD/V45 finder join truth: live session OR a control line actively handshaking (born/step < 12 s). A bare idle\n'
        '// TCP socket that only answers OPTIONS no longer suppresses finder HTTP invites (replug-second-time root cause).\n'
        'static bool finderJoinedNow(unsigned t) {\n'
        '    if(owner || (status && status->now)) return true;\n'
        '    for(int i=0;i<3;i++) {\n'
        '        if(lines[i].line==None) continue;\n'
        '        if(cpflow::lineCountsForFinderJoin(t, preClock[i].bornAt, preClock[i].stepAt)) return true;\n'
        '    }\n'
        '    return false;\n'
        '}\n'
        '// Logo kick: close non-owner lines with no real handshake progress for >= ms (never closes owner/live session).\n'
        'static unsigned closeStalledPreSetup(unsigned ms) {\n'
        '    const unsigned t=GetTickCount(); unsigned closed=0;\n'
        '    for(int i=0;i<3;i++) {\n'
        '        Line &l=lines[i];\n'
        '        if(l.line==None || &l==owner) continue;\n'
        '        const unsigned ref=preClock[i].stepAt ? preClock[i].stepAt : (preClock[i].bornAt ? preClock[i].bornAt : l.heardAt);\n'
        '        if(ref && (unsigned)(t-ref)>=ms) { l.end(); ++closed; }\n'
        '    }\n'
        '    return closed;\n'
        '}\n'
        '}',
    ),
]

p = W / 'src/session.h'
txt = p.read_bytes().decode('utf-8').replace('\r\n', '\n')
for idx, (old, new) in enumerate(reps):
    cnt = txt.count(old)
    assert cnt == 1, f'session.h rep#{idx} count={cnt} != 1:\n{old[:200]}'
    txt = txt.replace(old, new, 1)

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
assert 'map ? area(88,42,464,370) : area(0,0,wide,high)' in txt and 'map ? area(168,34,304,380)' not in txt and 'map ? area(168,8,304,414)' not in txt
assert txt.count('mapShowUi.endGeneration()') >= 2

p.write_bytes(txt.replace('\n', '\r\n').encode('utf-8'))
print('session.h PATCHED + pre-write audio identity & cut anchors VERIFIED OK')
