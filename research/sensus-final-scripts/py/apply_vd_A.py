import pathlib

W = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_VD_V45_final')

def apply_patch(rel, newline, reps):
    p = W / rel
    raw = p.read_bytes()
    txt = raw.decode('utf-8').replace('\r\n', '\n')
    orig = txt
    for idx, (old, new) in enumerate(reps):
        cnt = txt.count(old)
        assert cnt == 1, f'{rel} rep#{idx} anchor count={cnt} != 1:\n{old[:220]}'
        txt = txt.replace(old, new, 1)
    assert txt != orig
    out = txt.replace('\n', '\r\n') if newline == 'CRLF' else txt
    p.write_bytes(out.encode('utf-8'))
    print(f'PATCHED {rel}: {len(reps)} replacements OK, bytes {len(raw)} -> {len(p.read_bytes())}')

# ---------------- cpflow.h ----------------
proc_anchor = '''inline bool nameIsBtProcess(const wchar_t *pathOrName) {
    const wchar_t *exe = baseNameW(pathOrName);
    if (!exe || !*exe) return false;
    if (eqI(exe, L"SensusCarPlayBluetooth.exe")) return true;
    if (!startsWithI(exe, L"carplay") || !endsWithI(exe, L"bt.exe")) return false;
    unsigned n = 0; while (exe[n]) ++n;
    return n >= 14; // "carplay"(7) + at least one tag char + "bt.exe"(6)
}'''

proc_new = proc_anchor + '''

// VD/V45 exact process-family matchers (real-car Toolhelp names from processes_modules.txt verified):
// Own Rx = exact basename CP_RX_EXE ("CarPlayVDRx.exe"); Foreign Rx = SensusCarPlayReceiver.exe or other-tag
// CarPlayXXRx.exe holding the shared mutex; Foreign View = "CarPlay" + 2 alnum tag + ".exe" (exactly 13 chars,
// so CarPlayUW.exe / CarPlayVC.exe match while CarPlayVDRx.exe (15), CarPlayVDBt.exe (15), DiPO.exe,
// AndroidAuto.exe, QtArbiter.exe and SensusCarPlay.exe NEVER match).
inline bool isOwnRxName(const wchar_t *pathOrName, const wchar_t *ownRxName) {
    if (!ownRxName || !*ownRxName) return false;
    return eqI(baseNameW(pathOrName), ownRxName);
}

inline bool isForeignRxProcess(const wchar_t *pathOrName, const wchar_t *ownRxName) {
    return nameIsReceiverProcess(pathOrName, ownRxName) && !isOwnRxName(pathOrName, ownRxName);
}

static inline bool asciiAlnumW(wchar_t c) {
    const wchar_t l = lowerW(c);
    return (c >= L'0' && c <= L'9') || (l >= L'a' && l <= L'z');
}

inline bool isTagViewName(const wchar_t *pathOrName) {
    const wchar_t *e = baseNameW(pathOrName);
    if (!startsWithI(e, L"carplay")) return false;
    if (!asciiAlnumW(e[7]) || !asciiAlnumW(e[8])) return false;
    if (!(e[9] == L'.')) return false;
    const wchar_t c10 = lowerW(e[10]), c11 = lowerW(e[11]), c12 = lowerW(e[12]);
    if (c10 != L'e' || c11 != L'x' || c12 != L'e') return false;
    return e[13] == L'\\0';
}

inline bool isForeignViewProcess(const wchar_t *pathOrName, const wchar_t *ownViewName) {
    if (!ownViewName || !*ownViewName) return false;
    return isTagViewName(pathOrName) && !eqI(baseNameW(pathOrName), ownViewName);
}'''

logo_and_net_anchor = '// Layout / Home decision for View::put(). States: COLLAPSED=2, TILE=3, FULL=4 (main.cpp:129).'

logo_and_net_new = '''// ---- VD/V45 pre-SETUP zombie connection predicates (pure, wrap-safe, host-unit-tested) ----
// Pre-SETUP lines (never completed SETUP, so never became `owner`) must not block finder invitations or
// hold sockets forever by sending only OPTIONS / /feedback heartbeats.
// Rules:
//  - owner (or live session) is NEVER expired by these predicates.
//  - Legacy 30 s absolute silence rule kept (non-owner only).
//  - 12 s without REAL handshake progress (stepAt = last pair-setup/pair-verify/auth-setup/info/SETUP/RECORD;
//    stepAt==0 falls back to bornAt) -> close line so iPhone can reconnect cleanly and finder resumes invites.
inline bool preSetupLineExpired(unsigned nowMs, unsigned bornAt, unsigned stepAt, unsigned heardAt, bool isOwner) {
    if (isOwner) return false;
    const unsigned h = heardAt ? heardAt : bornAt;
    if (h && (unsigned)(nowMs - h) > 30000u) return true;
    const unsigned p = stepAt ? stepAt : bornAt;
    if (p && (unsigned)(nowMs - p) > 12000u) return true;
    return false;
}

// Whether an open non-owner TCP control line genuinely represents an ongoing handshake for finder suppression:
// freshly accepted socket has 12 s to start real handshake; afterwards only real handshake progress keeps it joined.
inline bool lineCountsForFinderJoin(unsigned nowMs, unsigned bornAt, unsigned stepAt) {
    const unsigned r = stepAt ? stepAt : bornAt;
    return r != 0u && (unsigned)(nowMs - r) < 12000u;
}

// ---- VD/V45 Logo / CarPlay entry decision gate (pure state machine, host-unit-tested) ----
// Goals from user evidence:
//  - Tap Logo -> bring window forward + request fullscreen immediately (non-blocking, no 4 s UI freeze).
//  - Never mistake a foreign old CarPlayXXRx.exe for our own Rx (ownRxAlive is exact CP_RX_EXE basename match).
//  - Never kill a progressing handshake or a live session (UQ/V32 stability outside AMap cluster navigation).
//  - Unplug/replug second-time-fast root cause (stalled pre-SETUP sockets suppressing finder) fixed in Rx/finder;
//    Logo kick nudges Rx to close >4 s stalled pre-SETUP non-owner lines + immediate HTTP /connect invite.
//  - Stalled own Rx (>=15 s no handshake progress): explicit 1st tap = non-destructive kick; 2nd tap within 8 s
//    still stalled = background clean respawn; already stuck >=45 s = 1st tap straight to background clean respawn.
//  - Automatic path NEVER respawns an alive own Rx and NEVER acts when homeLeft || manualStop.
enum LogoGateAction { LogoGateNone = 0, LogoGateRaise = 1, LogoGateKick = 2, LogoGateSpawn = 3 };

struct LogoGateInput {
    bool ownRxAlive, anyRxAlive, statusNow, videoOnScreen;
    bool explicitUser, homeLeft, manualStop;
    unsigned statusProblem, nowMs, rxAgeMs, sinceProgressMs;
};

struct LogoGatePlan {
    int action;          // LogoGateAction
    bool raiseWindow;    // caller may raise/fullscreen (explicit always; auto only when !homeLeft && !manualStop)
    bool kickRx;         // pulse named auto-reset event L"CarPlayVDLogoKick"
};

struct LogoGate {
    unsigned lastSpawnAtMs = 0, lastRespawnAtMs = 0, lastKickAtMs = 0, lastAutoKickAtMs = 0;
    bool explicitKickPending = false;

    static bool elapsed(unsigned nowMs, unsigned atMs, unsigned spanMs) {
        return (unsigned)(nowMs - atMs) >= spanMs;
    }
    void noteSpawn(unsigned nowMs) {
        lastSpawnAtMs = nowMs ? nowMs : 1u;
        lastRespawnAtMs = lastSpawnAtMs;
        explicitKickPending = false;
    }
    bool respawnCooldownOk(unsigned nowMs, unsigned coolMs) const {
        if (lastRespawnAtMs && !elapsed(nowMs, lastRespawnAtMs, coolMs)) return false;
        if (lastSpawnAtMs && !elapsed(nowMs, lastSpawnAtMs, coolMs)) return false;
        return true;
    }

    LogoGatePlan decide(const LogoGateInput &in) {
        LogoGatePlan out = {LogoGateNone, false, false};
        if (!in.explicitUser && (in.homeLeft || in.manualStop)) return out;       // 1. Home/manualStop hard gate on auto
        if (in.explicitKickPending && in.sinceProgressMs < 5000u) explicitKickPending = false;

        if (in.ownRxAlive && (in.statusNow || in.videoOnScreen)) {                // 2. Live healthy session -> Keep
            out.action = LogoGateRaise;
            out.raiseWindow = in.explicitUser || (!in.homeLeft && !in.manualStop);
            return out;
        }

        if (!in.ownRxAlive) {                                                     // 3. Own Rx process not alive
            const unsigned cool = in.explicitUser ? 3500u : 10000u;
            if (respawnCooldownOk(in.nowMs, cool)) {
                out.action = LogoGateSpawn;
                out.raiseWindow = in.explicitUser || (!in.homeLeft && !in.manualStop);
                noteSpawn(in.nowMs);
            } else {
                out.action = LogoGateRaise;
                out.raiseWindow = in.explicitUser || (!in.homeLeft && !in.manualStop);
            }
            return out;
        }

        // 4. Own Rx alive, not live yet.
        const bool freshOrProgressing = (in.sinceProgressMs < 15000u) || (in.rxAgeMs < 15000u);
        const bool fatalProblem = (in.statusProblem >= 1u && in.statusProblem != 4u);

        if (in.explicitUser) {
            if (fatalProblem && in.rxAgeMs > 8000u) {
                if (respawnCooldownOk(in.nowMs, 8000u)) {
                    out.action = LogoGateSpawn; out.raiseWindow = true; noteSpawn(in.nowMs); return out;
                }
                if (elapsed(in.nowMs, lastKickAtMs, 3500u)) {
                    out.action = LogoGateKick; out.raiseWindow = true; out.kickRx = true; lastKickAtMs = in.nowMs; return out;
                }
                out.action = LogoGateRaise; out.raiseWindow = true; return out;
            }
            if (!freshOrProgressing) {
                if ((in.sinceProgressMs >= 45000u || in.rxAgeMs >= 45000u) && respawnCooldownOk(in.nowMs, 8000u)) {
                    out.action = LogoGateSpawn; out.raiseWindow = true; noteSpawn(in.nowMs); return out;
                }
                if (explicitKickPending && !elapsed(in.nowMs, lastKickAtMs, 8000u) && respawnCooldownOk(in.nowMs, 8000u)) {
                    out.action = LogoGateSpawn; out.raiseWindow = true; noteSpawn(in.nowMs); return out;
                }
                if (elapsed(in.nowMs, lastKickAtMs, 3000u)) {
                    out.action = LogoGateKick; out.raiseWindow = true; out.kickRx = true;
                    lastKickAtMs = in.nowMs; explicitKickPending = true;
                    return out;
                }
                out.action = LogoGateRaise; out.raiseWindow = true; return out;
            }
            // Fresh or actively progressing handshake (<15 s): never interrupt on Logo tap, just show window.
            out.action = LogoGateRaise; out.raiseWindow = true; return out;
        }

        // 5. Automatic path, own Rx alive: NEVER respawn; rate-limited non-destructive kick only when stalled.
        if (!freshOrProgressing && elapsed(in.nowMs, lastAutoKickAtMs, 25000u) && elapsed(in.nowMs, lastKickAtMs, 8000u)) {
            out.action = LogoGateKick; out.raiseWindow = false; out.kickRx = true;
            lastAutoKickAtMs = in.nowMs; lastKickAtMs = in.nowMs;
        }
        return out;
    }
};

''' + logo_and_net_anchor

apply_patch('src/cpflow.h', 'CRLF', [
    (proc_anchor, proc_new),
    ('''    enum : unsigned { TimeoutMs = 1500u, RetryMs = 1000u, Attempts = 3u, ReshowDelayMs = 1000u };''',
     '''    enum : unsigned { TimeoutMs = 1500u, RetryMs = 1000u, Attempts = 3u, ReshowDelayMs = 800u, MaxSuggestWaitMs = 2500u, SuggestShowMinGapMs = 8000u };'''),
    ('''    bool suggestPending = false;
    unsigned suggestAtMs = 0;''',
     '''    bool suggestPending = false;
    unsigned suggestAtMs = 0, suggestFirstAtMs = 0, lastShowSentAtMs = 0;
    bool suggestShowWanted = false;'''),
    ('''        clearPending();
        suggestPending = false; suggestAtMs = 0;''',
     '''        clearPending();
        suggestPending = false; suggestAtMs = suggestFirstAtMs = lastShowSentAtMs = 0;
        suggestShowWanted = false;'''),
    ('''    void onSuggestUI(unsigned nowMs) {
        if (!active || !desired) return;
        suggestPending = true; suggestAtMs = nowMs;
    }
    void tick(unsigned nowMs) {
        if (suggestPending && (unsigned)(nowMs - suggestAtMs) >= ReshowDelayMs) {
            suggestPending = false;
            // kamgurgul mibr_platform_control LIVI_NOOP (urls_not_shown=1) + gen2_d2 SUGGEST_UI ->
            // alt111_resync_arm(SUGGEST_UI) -> alt111_control_keyframe: coalesce suggestUI bursts for 1 s
            // and request ONE cluster keyframe through the single-flight queue. Never re-sends showUI
            // (iOS ignores unchanged-URL showUI per lab note) and never flips showETA or map night mode.
            ++keyframeWanted;
        }
    }''',
     '''    void onSuggestUI(unsigned nowMs) {
        if (!active || !desired) return;
        if (!suggestPending) suggestFirstAtMs = nowMs;
        suggestPending = true; suggestAtMs = nowMs;
    }
    void tick(unsigned nowMs) {
        if (!suggestPending) return;
        const bool quiet = (unsigned)(nowMs - suggestAtMs) >= ReshowDelayMs;
        const bool maxWait = (unsigned)(nowMs - suggestFirstAtMs) >= MaxSuggestWaitMs;
        if (!quiet && !maxWait) return;
        suggestPending = false;
        // VD/V45 luka-dev alt_on_control("suggestUI") -> alt_show_ui_for_mode:
        // With no maneuverLayout (justification=0 automatic layout), luka alt_show_ui_needs_auto_prime() is FALSE,
        // so on suggestUI luka ships ONE direct showUI(want_url) (chain=0, NO stopUI, NO URL/ETA flip) and iOS/CarPlay
        // binds the instrument-cluster scene URL for the current navigation app (fixes Apple->AMap switch staying on Apple).
        // Unlike VB (stopUI + showETA=no/yes flip on EVERY suggestUI, which rebuilt the scene and reset AMap to overview),
        // VD never sends stopUI on suggestUI, never changes MapUrl, and rate-limits showUI reassertions to 1 per 8 s
        // (bursts within 8 s of the last showUI emit forceKeyFrame only -> never resets AMap mid-navigation).
        const bool gapOk = !lastShowSentAtMs || (unsigned)(nowMs - lastShowSentAtMs) >= SuggestShowMinGapMs;
        if (!shownAck || gapOk) suggestShowWanted = true;
        else ++keyframeWanted;
    }'''),
    ('''        } else if (reacquiring == 1u) type = MapCmdStop;
        else if (!shownAck) type = MapCmdShow;''',
     '''        } else if (reacquiring == 1u) type = MapCmdStop;
        else if (suggestShowWanted || !shownAck) type = MapCmdShow;'''),
    ('''        if (type == MapCmdShow) mayBeVisible = true;
        else if (type == MapCmdStop) shownAck = false;''',
     '''        if (type == MapCmdShow) {
            mayBeVisible = true;
            suggestShowWanted = false;
            lastShowSentAtMs = nowMs ? nowMs : 1u;
        } else if (type == MapCmdStop) shownAck = false;'''),
    (logo_and_net_anchor, logo_and_net_new),
])

# ---------------- finder.h ----------------
apply_patch('src/finder.h', 'CRLF', [
    ('static volatile unsigned stop,joined;', 'static volatile unsigned stop,joined,kick;'),
    ('''        if(joined) { tries=1; pause=3000; asked=now; connFails=0; }
        if(stage==5 && !joined && tries<1000000u && (!tries || now-asked>pause)) {''',
     '''        // VD/V45: kick (from View Logo tap via Rx) drops any backoff and sends ONE immediate HTTP /connect invite
        // even when a stale pre-SETUP socket set joined=1 (never over a live RECORD session status->now).
        // Normal UY/V40 pause=yes?8000:1500 resumes right after that single kick ask.
        unsigned kicked=0;
        if(kick) { kick=0; kicked=1; }
        if(kicked) { pause=0; if(tries>=1000000u) tries=0; }
        if(joined && !kicked) { tries=1; pause=3000; asked=now; connFails=0; }
        if(stage==5 && (!joined || (kicked && !status->now)) && tries<1000000u && (kicked || !tries || now-asked>pause)) {'''),
])

# ---------------- sock.h (LF) ----------------
apply_patch('src/sock.h', 'LF', [
    ('static bool bind(S s,const Address &a) { return !api.bind((unsigned)s,a.b,(int)size()); }',
     'static bool bind(S s,const Address &a) { if(s==None) return false; if(api.option) { const int one=1; api.option((unsigned)s,0xffff,4,&one,4); } return !api.bind((unsigned)s,a.b,(int)size()); }'),
])

# ---------------- app.conf (CRLF) ----------------
apply_patch('app.conf', 'CRLF', [
    ('ApplicationName = carplay ultra', 'ApplicationName = CarPlay Ultra'),
])

print('BATCH A PATCHES APPLIED SUCCESSFULLY')
