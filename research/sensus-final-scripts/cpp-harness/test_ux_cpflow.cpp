#include <cstdio>
#include <cstdlib>
#include "src/cpflow.h"
#include "src/mapwake.h"

static int checks = 0;
static void expect(bool cond, const char *msg) {
    ++checks;
    if (!cond) { std::printf("FAIL: %s\n", msg); std::exit(1); }
}

int main() {
    using namespace cpflow;
    // --- Process name matching ---
    expect(nameIsReceiverProcess(L"CarPlayUXRx.exe", L"CarPlayUXRx.exe"), "UX Rx match");
    expect(nameIsReceiverProcess(L"CarPlayUWRx.exe", L"CarPlayUXRx.exe"), "old UW Rx leftover match");
    expect(nameIsReceiverProcess(L"CarPlayUVRx.exe", L"CarPlayUXRx.exe"), "old UV Rx leftover match");
    expect(nameIsReceiverProcess(L"\\HDD3\\Qt\\0x000000B9\\app\\CarPlayUTRx.exe", L"CarPlayUXRx.exe"), "full path older UT Rx match");
    expect(nameIsReceiverProcess(L"SensusCarPlayReceiver.exe", L"CarPlayUXRx.exe"), "orig Rx match");
    expect(!nameIsReceiverProcess(L"CarPlayUX.exe", L"CarPlayUXRx.exe"), "own View CarPlayUX excluded");
    expect(!nameIsReceiverProcess(L"CarPlayUWBt.exe", L"CarPlayUXRx.exe"), "Bt exe not receiver");
    expect(!nameIsReceiverProcess(L"DiPO.exe", L"CarPlayUXRx.exe"), "OEM DiPO excluded");
    expect(!nameIsReceiverProcess(L"HMIManager.exe", L"CarPlayUXRx.exe"), "HMIManager excluded");
    expect(nameIsBtProcess(L"CarPlayUXBt.exe") && nameIsBtProcess(L"SensusCarPlayBluetooth.exe"), "Bt helper recognized");
    expect(!nameIsBtProcess(L"CarPlayUXRx.exe"), "Rx not Bt helper");

    // --- logoRxAction (11 params) ---
    const unsigned STEP_DONE = 6;
    expect(logoRxAction(false, false, false, 1, STEP_DONE, 0, false, 0, 20000u, false, 0) == LogoRestartClean, "no process -> restart clean");
    expect(logoRxAction(false, true, false, 5, STEP_DONE, 0, false, 50000u, 20000u, false, 99999u) == LogoRestartClean, "stale status.now=1 but process DEAD -> restart clean");
    expect(logoRxAction(true, true, false, 5, STEP_DONE, 0, false, 120000u, 20000u, true, 999999u) == LogoKeepLive, "videoOnScreen=true -> NEVER kill even if idle counter large");
    expect(logoRxAction(true, true, false, 5, STEP_DONE, 0, false, 120000u, 20000u, false, 9999u) == LogoKeepLive, "statusNow and main packet <10s ago -> KEEP (fast Home return)");
    expect(logoRxAction(true, true, false, 5, STEP_DONE, 0, false, 120000u, 20000u, false, 0u) == LogoKeepLive, "statusNow just started (mainIdleMs=0) -> KEEP");
    expect(logoRxAction(true, true, false, 5, STEP_DONE, 0, false, 120000u, 20000u, false, 10000u) == LogoRestartClean, "CRITICAL UW zombie: status.now=1 but no picture on screen and 10s no main packet -> RESTART");
    expect(logoRxAction(true, false, false, 2, STEP_DONE, 1, false, 200000u, 20000u, false, 0) == LogoRestartClean, "statusEnded=1 -> restart clean");
    expect(logoRxAction(true, false, false, STEP_DONE, STEP_DONE, 0, false, 50000u, 20000u, false, 0) == LogoRestartClean, "StepDone statusNow=0 -> restart clean");
    expect(logoRxAction(true, false, true, 2, STEP_DONE, 0, false, 3000u, 20000u, false, 0) == LogoRestartClean, "problem!=0 -> restart clean");
    expect(logoRxAction(true, false, false, 3, STEP_DONE, 0, false, 5000u, 20000u, false, 0) == LogoKeepHandshaking, "5s fresh handshake -> keep (do not interrupt)");
    expect(logoRxAction(true, false, false, 3, STEP_DONE, 0, false, 19999u, 20000u, false, 0) == LogoKeepHandshaking, "19.999s handshake -> keep");
    expect(logoRxAction(true, false, false, 3, STEP_DONE, 0, true, 0, 20000u, false, 0) == LogoKeepHandshaking, "recentSpawn guard -> keep");
    expect(logoRxAction(true, false, false, 2, STEP_DONE, 0, false, 20001u, 20000u, false, 0) == LogoRestartClean, "stale >=20s handshake -> restart clean");

    // --- layoutFullDecision (8 params): Home protection + icon reopen ---
    {
        // Full -> Tile (Home, window visible as tile)
        LayoutFullDecision a = layoutFullDecision(4, 3, true, true, 0, false, false, 0);
        expect(a.setHomeLeft && a.cancelPending && !a.requestOpen && !a.clearHomeLeft, "Home 4->3 latches homeLeft and cancels pending");
        // Full -> hidden/Collapsed (Home minimize, isShown=false)
        LayoutFullDecision b = layoutFullDecision(4, 2, true, false, 0, false, false, 0);
        expect(b.setHomeLeft && b.cancelPending && !b.requestOpen, "CRITICAL: Home 4->2 immediate minimize (isShown=false) still latches homeLeft");
        // userPending=true within 4s of explicit user tap does not latch
        LayoutFullDecision c = layoutFullDecision(4, 3, true, true, 0, false, true, 0);
        expect(!c.setHomeLeft && c.cancelPending && !c.requestOpen, "bounce within 4s of explicit user tap does not latch homeLeft");

        // After Home latch, normal TILE (wasShown=true) never reopens
        expect(!layoutFullDecision(3, 3, true, true, 0, true, false, 5000u).requestOpen, "TILE->TILE with homeLeft never reopens");
        // HMI bounce from hidden into TILE 200 ms after Home latch must NOT reopen
        LayoutFullDecision d = layoutFullDecision(2, 3, false, true, 200, true, false, 200u);
        expect(!d.requestOpen && !d.clearHomeLeft && !d.notifyProbe, "Home bounce to TILE within 2.5s must NOT pull back");
        // At exact 2500 ms boundary still not > 2500
        expect(!layoutFullDecision(2, 3, false, true, 2500, true, false, 2500u).requestOpen, "2500ms boundary inclusive-safe (must be >2500)");
        // User returns to launcher for 10 s then taps app icon (window hidden->shown in TILE): opens full + probe(1)
        LayoutFullDecision e = layoutFullDecision(2, 3, false, true, 10000, true, false, 10000u);
        expect(e.requestOpen && e.clearHomeLeft && e.notifyProbe && !e.setHomeLeft, "after 10s on launcher, tapping app icon opens full and triggers logo action");
        // Even on icon reopen, if userPending somehow true (not possible after 2.5s unless new tap) guard holds
        expect(!layoutFullDecision(2, 3, false, true, 10000, true, true, 10000u).requestOpen, "userPending guard on branch 2");
        // Already FULL -> stays no-op
        expect(!layoutFullDecision(4, 4, true, true, 0, false, false, 0).requestOpen, "FULL->FULL no-op");
    }

    // --- shouldAutoRetryRx & endedRxShouldExit ---
    expect(!shouldAutoRetryRx(true, false, false, false, true, 999999u, 0u), "autoRetry never respawns while Rx process alive");
    expect(!shouldAutoRetryRx(true, true, false, false, false, 999999u, 0u), "autoRetry respects manualStop (Home latch sets manualStop=true)");
    expect(!shouldAutoRetryRx(false, false, false, false, false, 999999u, 0u), "autoRetry never respawns while window hidden on Home");
    expect(shouldAutoRetryRx(true, false, false, false, false, 19999u, 0u), "never-spawned yet (lastSpawnAt==0) starts immediately");
    expect(!shouldAutoRetryRx(true, false, false, false, false, 10000u + 19999u, 10000u), "autoRetry 20s cooldown from lastSpawnAt");
    expect(shouldAutoRetryRx(true, false, false, false, false, 10000u + 20000u, 10000u), "autoRetry after 20s when process dead and foreground");

    expect(!endedRxShouldExit(false, false, 1000u, 999999u), "never self-exit if session never came up");
    expect(!endedRxShouldExit(true, true, 1000u, 999999u), "never self-exit while status.now==1");
    expect(!endedRxShouldExit(true, false, 1000u, 1000u + 14999u), "14.999s -> still waiting");
    expect(endedRxShouldExit(true, false, 1000u, 1000u + 15000u), "15s -> clean exit");

    // --- MapWake 111 state machine ---
    // 1. Not live (main screen has 0 frames or status.now==0): NEVER asks even if count nonzero
    {
        MapWake w;
        for (unsigned t = 0; t < 120000u; t += 1000u)
            expect(w.tick(false, 500u, t, 1u) == MapWake::None, "main not ready -> never pull 111");
    }
    // 2. Main first frame arrives: asks immediately (AskTarget), even with stale count from old session
    {
        MapWake w;
        w.tick(false, 622u, 0u, 1u); // stale count 622 from previous session
        expect(w.tick(true, 622u, 5995u, 1u) == MapWake::AskTarget, "first live tick asks target URL immediately");
        // Never returns AskRoot anywhere; and stale count does NOT auto-confirm
        // Retries at +5s, +10s, +15s -> total 4 asks, then stops forever while static
        expect(w.tick(true, 622u, 9995u, 1u) == MapWake::None, "before 5s no retry");
        expect(w.tick(true, 622u, 10995u, 1u) == MapWake::AskTarget, "retry #2 at 5s");
        expect(w.tick(true, 622u, 15995u, 1u) == MapWake::AskTarget, "retry #3 at 10s");
        expect(w.tick(true, 622u, 20995u, 1u) == MapWake::AskTarget, "retry #4 at 15s");
        for (unsigned t = 21000u; t < 180000u; t += 1370u) {
            MapWake::Act a = w.tick(true, 622u, t, 1u);
            expect(a != MapWake::AskRoot, "MapWake NEVER switches URL (AskRoot forbidden)");
            expect(a == MapWake::None, "after 4 unconfirmed asks, NEVER spams showUI again while placeholder/static");
        }
    }
    // 3. Confirmation by NEW frame stops retries and never asks while frames flow
    {
        MapWake w;
        expect(w.tick(true, 100u, 10000u, 1u) == MapWake::AskTarget, "initial ask");
        expect(w.tick(true, 100u, 15000u, 1u) == MapWake::AskTarget, "2nd ask before any frame");
        expect(w.tick(true, 101u, 15200u, 1u) == MapWake::None, "new frame 101 confirms and stops retry");
        unsigned t = 16000u, cnt = 101u;
        unsigned asks = 0;
        for (int k = 0; k < 6000; ++k) { // 60s of 25fps flow
            t += 40u; cnt += 1u;
            MapWake::Act a = w.tick(true, cnt, t, 1u);
            expect(a != MapWake::AskRoot, "never AskRoot during flow");
            if (a != MapWake::None) ++asks;
        }
        expect(asks == 0, "0 re-asks during 60s continuous 25fps 111 frames");
        // Stream goes silent: at +44.999s no ask, at >=45s since last frame AND >=60s since last ask -> gentle re-ask once
        expect(w.tick(true, cnt, t + 44999u, 1u) == MapWake::None, "44.999s silence -> no ask");
        expect(w.tick(true, cnt, t + 45000u, 1u) == MapWake::AskTarget, "45s silence (and >=60s since last ask) -> one watchdog re-ask");
        expect(w.tick(true, cnt, t + 50000u, 1u) == MapWake::None, "cooldown 60s since last ask prevents rapid re-ask");
    }
    // 4. Main stream 110 teardown + re-SETUP (mainSerial changes) re-aligns 111 once
    {
        MapWake w;
        w.tick(true, 10u, 1000u, 1u);
        w.tick(true, 11u, 1200u, 1u); // confirmed=true
        // 110 restarts with mainSerial=2, 111 still has old count 11 and lastActAt=1000 (>5s ago) -> immediate re-ask
        expect(w.tick(true, 11u, 20000u, 2u) == MapWake::AskTarget, "110 main stream serial change triggers immediate 111 re-align showUI");
        // If 111 responds with new frame, confirms again and stops
        expect(w.tick(true, 12u, 20200u, 2u) == MapWake::None, "111 new frame after 110 restart confirms alignment");
        expect(w.tick(true, 13u, 30000u, 2u) == MapWake::None, "no further asks after re-align confirmed");
        // If !live intervenes (session dropped) then live again, reset re-asks once
        expect(w.tick(false, 13u, 40000u, 2u) == MapWake::None, "not live -> none");
        expect(w.tick(true, 13u, 60000u, 2u) == MapWake::AskTarget, "live after drop re-asks initial target");
        expect(w.tick(true, 14u, 61000u, 2u) == MapWake::None, "new frame after re-live confirms");
    }

    std::printf("ALL %d UX cpflow + mapwake unit checks PASSED\n", checks);
    return 0;
}
