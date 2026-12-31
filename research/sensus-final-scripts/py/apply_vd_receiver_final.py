import pathlib

p = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_VD_V45_final\src\receiver.cpp')
txt = p.read_bytes().decode('utf-8').replace('\r\n', '\n')

reps = [
    (
        'static bool early() { return GetTickCount()<180000; }',
        '// VD/V45: port bind (with SO_REUSEADDR in sock.h) and firewall rules must retry even when the car has been on\n'
        '// for hours (old 180 s uptime cap cut off retries at 180 s after boot -> TIME_WAIT after an old Rx died blocked entry).\n'
        'static bool stopRequested() { return shared::area && shared::area->stop; }\n'
        'static void sleepInterruptible(unsigned ms) { for(unsigned at=0; at<ms && !stopRequested(); at+=100u) { const unsigned s=ms-at<100u?ms-at:100u; Sleep(s); } }',
    ),
    (
        'for(int i=0;i<20 && !open && early() && !shared::area->stop;i++) { Sleep(3000); open=session::openDoors(); }',
        'for(int i=0;i<20 && !open && !stopRequested();i++) { ihu_log(L"[receiver] VD/V45 doors busy, retry %u",i+1); sleepInterruptible(1500); if(stopRequested()) break; open=session::openDoors(); }',
    ),
    (
        '    HANDLE thread[4]={};\n    if(!status.problem) {\n        const u8 *at=0;',
        '    HANDLE thread[4]={};\n'
        '    HANDLE logoKick=CreateEventW(0,0,0,L"CarPlayVDLogoKick");   // named auto-reset event shared with View (each opens its own handle)\n'
        '    if(!status.problem && !stopRequested()) {\n        const u8 *at=0;',
    ),
    (
        'for(int i=0;i<20 && e && !wall::engine && early() && !shared::area->stop;i++) { ihu_log(L"[receiver] the firewall is not there yet: %x",e); Sleep(3000); e=openWall(); }',
        'for(int i=0;i<20 && e && !wall::engine && !stopRequested();i++) { ihu_log(L"[receiver] VD/V45 firewall retry %u: %x",i+1,e); sleepInterruptible(1500); if(stopRequested()) break; e=openWall(); }',
    ),
    (
        'ihu_log(L"[receiver] VD/V45 UY own-MAC finder + luka Synchronized cluster + kamgurgul keyframe D2, 111 640x480");',
        'ihu_log(L"[receiver] VD/V45 showsInstruments complementary + safeArea 464 + luka direct showUI suggestUI, 111 640x480");',
    ),
    (
        '            session::step(status.now ? 10 : 100);\n            const unsigned t=GetTickCount();\n            finder::joined=session::lines[0].line!=sock::None || session::lines[1].line!=sock::None || session::lines[2].line!=sock::None;',
        '            session::step(status.now ? 10 : 100);\n'
        '            const unsigned t=GetTickCount();\n'
        '            if(logoKick && WaitForSingleObject(logoKick,0)==0) {\n'
        '                ihu_log(L"[receiver] VD/V45 Logo kick event: closed stalled pre-SETUP lines=%u",session::closeStalledPreSetup(4000));\n'
        '                finder::kick=1;\n'
        '            }\n'
        '            finder::joined=session::finderJoinedNow(t);',
    ),
    (
        '        wall::close();\n    }',
        '        wall::close();\n    }\n'
        '    if(logoKick) { CloseHandle(logoKick); logoKick=0; }',
    ),
]

for idx, (old, new) in enumerate(reps):
    cnt = txt.count(old)
    assert cnt == 1, f'receiver.cpp rep#{idx} count={cnt} != 1:\n{old[:220]}'
    txt = txt.replace(old, new, 1)

assert 'early()' not in txt
assert txt.count('CloseHandle(logoKick)') == 1
assert 'session::finderJoinedNow(t)' in txt and 'CarPlayVDLogoKick' in txt
for bad in ('VC/V44', 'VB/V43', 'VA/V42', 'UZ/V41'):
    assert bad not in txt, ('stale version literal', bad)

# Stack frame hygiene: all new locals are tiny scalars; no large arrays added to functions.
p.write_bytes(txt.replace('\n', '\r\n').encode('utf-8'))
print('receiver.cpp PATCHED OK, replacements=', len(reps))
