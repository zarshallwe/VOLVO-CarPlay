#include <cstdio>
#include <cstdlib>
#include "src/cpflow.h"

static int checks = 0;
static void expect(bool cond, const char *msg) {
    ++checks;
    if (!cond) { std::printf("FAIL: %s\n", msg); std::exit(1); }
}

int main() {
    using namespace cpflow;
    // --- Process name matching ---
    expect(nameIsReceiverProcess(L"CarPlayUYRx.exe", L"CarPlayUYRx.exe"), "UX Rx match");
    expect(nameIsReceiverProcess(L"CarPlayUWRx.exe", L"CarPlayUYRx.exe"), "old UW Rx leftover match");
    expect(nameIsReceiverProcess(L"CarPlayUVRx.exe", L"CarPlayUYRx.exe"), "old UV Rx leftover match");
    expect(nameIsReceiverProcess(L"\\HDD3\\Qt\\0x000000B9\\app\\CarPlayUTRx.exe", L"CarPlayUYRx.exe"), "full path older UT Rx match");
    expect(nameIsReceiverProcess(L"SensusCarPlayReceiver.exe", L"CarPlayUYRx.exe"), "orig Rx match");
    expect(!nameIsReceiverProcess(L"CarPlayUY.exe", L"CarPlayUYRx.exe"), "own View CarPlayUX excluded");
    expect(!nameIsReceiverProcess(L"CarPlayUYBt.exe", L"CarPlayUYRx.exe"), "Bt exe not receiver");
    expect(!nameIsReceiverProcess(L"DiPO.exe", L"CarPlayUYRx.exe"), "OEM DiPO excluded");
    expect(!nameIsReceiverProcess(L"HMIManager.exe", L"CarPlayUYRx.exe"), "HMIManager excluded");
    expect(nameIsBtProcess(L"CarPlayUYBt.exe") && nameIsBtProcess(L"SensusCarPlayBluetooth.exe"), "Bt helper recognized");
    expect(!nameIsBtProcess(L"CarPlayUYRx.exe"), "Rx not Bt helper");

    // --- logoRxAction (upstream klusekP: NEVER kill a living Rx process) ---
    const unsigned STEP_DONE = 6;
    unsigned comboCount = 0;
    for (int aliveI = 0; aliveI < 2; ++aliveI)
    for (int nowI = 0; nowI < 2; ++nowI)
    for (int probI = 0; probI < 2; ++probI)
    for (int endedI = 0; endedI < 2; ++endedI)
    for (int spawnI = 0; spawnI < 2; ++spawnI)
    for (int vidI = 0; vidI < 2; ++vidI)
    for (int idleIdx = 0; idleIdx < 4; ++idleIdx)
    for (int elIdx = 0; elIdx < 4; ++elIdx) {
        const unsigned idles[4] = {0u, 9999u, 10000u, 120000u};
        const unsigned els[4] = {0u, 19999u, 50000u, 999999u};
        bool alive = aliveI != 0;
        LogoRxAction act = logoRxAction(alive, nowI != 0, probI != 0, 3, STEP_DONE, endedI ? 1u : 0u,
                                        spawnI != 0, els[elIdx], 20000u, vidI != 0, idles[idleIdx]);
        if (alive) {
            expect(act != LogoRestartClean, "LIVING Rx process is NEVER restarted on icon tap regardless of idle/ended/timeout");
            expect(act == (nowI ? LogoKeepLive : LogoKeepHandshaking), "Living Rx returns KeepLive when status.now else KeepHandshaking");
        } else {
            expect(act == LogoRestartClean, "Dead Rx process -> clean restart");
        }
        ++comboCount;
    }
    expect(comboCount == 1024u, "exhaustive 1024 logoRxAction combinations exercised");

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

    std::printf("ALL %d UY upstream-aligned cpflow checks PASSED\n", checks);
    return 0;
}
