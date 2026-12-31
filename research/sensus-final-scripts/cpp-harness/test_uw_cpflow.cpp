#include <cstdio>
#include <cstdlib>
#include <cwchar>
#include "src/cpflow.h"

static int checks = 0;
static void expect(bool cond, const char *msg) {
    ++checks;
    if (!cond) { std::printf("FAIL: %s\n", msg); std::exit(1); }
}

int main() {
    using namespace cpflow;
    expect(nameIsReceiverProcess(L"CarPlayUWRx.exe", L"CarPlayUWRx.exe"), "UW Rx match");
    expect(nameIsReceiverProcess(L"CarPlayUVRx.exe", L"CarPlayUWRx.exe"), "old UV Rx leftover match");
    expect(nameIsReceiverProcess(L"SensusCarPlayReceiver.exe", L"CarPlayUWRx.exe"), "orig Rx match");
    expect(nameIsReceiverProcess(L"\\HDD3\\Qt\\0x000000B9\\app\\CarPlayUTRx.exe", L"CarPlayUWRx.exe"), "full path older Rx match");
    expect(!nameIsReceiverProcess(L"CarPlayUW.exe", L"CarPlayUWRx.exe"), "own View CarPlayUW excluded");
    expect(!nameIsReceiverProcess(L"CarPlayUWBt.exe", L"CarPlayUWRx.exe"), "Bt exe excluded");
    expect(!nameIsReceiverProcess(L"DiPO.exe", L"CarPlayUWRx.exe"), "OEM DiPO excluded");
    expect(!nameIsReceiverProcess(L"HMIManager.exe", L"CarPlayUWRx.exe"), "HMIManager excluded");

    const unsigned STEP_DONE = 6;
    expect(logoRxAction(false, false, false, 1, STEP_DONE, 0, false, 0, 20000u) == LogoRestartClean, "no process -> restart clean");
    expect(logoRxAction(true, true, false, 5, STEP_DONE, 0, false, 120000u, 20000u) == LogoKeepLive, "live session -> keep receiver");
    expect(logoRxAction(true, false, false, 2, STEP_DONE, 1, false, 200000u, 20000u) == LogoRestartClean, "ended session zombie -> restart clean");
    expect(logoRxAction(true, false, false, STEP_DONE, STEP_DONE, 0, false, 50000u, 20000u) == LogoRestartClean, "StepDone zombie -> restart clean");
    expect(logoRxAction(true, false, true, 2, STEP_DONE, 0, false, 3000u, 20000u) == LogoRestartClean, "problem!=0 -> restart clean");
    expect(logoRxAction(true, false, false, 3, STEP_DONE, 0, false, 5000u, 20000u) == LogoKeepHandshaking, "5s fresh handshake -> keep");
    expect(logoRxAction(true, false, false, 3, STEP_DONE, 0, false, 19999u, 20000u) == LogoKeepHandshaking, "19.999s handshake -> keep");
    expect(logoRxAction(true, false, false, 3, STEP_DONE, 0, true, 0, 20000u) == LogoKeepHandshaking, "recentSpawn guard -> keep");
    expect(logoRxAction(true, false, false, 2, STEP_DONE, 0, false, 20001u, 20000u) == LogoRestartClean, "stale >=20s handshake -> restart clean");

    {
        bool homeLeft = false;
        unsigned userFullAt = 0, hiddenSince = 0;
        bool shown = true;
        int prev = 4;
        const unsigned t0 = 100000u;

        LayoutFullDecision d1 = layoutFullDecision(prev, 3, shown, true, 0, homeLeft, false);
        expect(d1.setHomeLeft && d1.cancelPending && !d1.requestOpen && !d1.notifyProbe, "Home 4->3 sets suppression and cancels pending");
        if (d1.setHomeLeft) homeLeft = true;
        prev = 3;

        LayoutFullDecision d2 = layoutFullDecision(prev, 2, shown, false, 0, homeLeft, false);
        expect(!d2.setHomeLeft && d2.cancelPending && !d2.requestOpen && !d2.notifyProbe, "Home 3->2 hidden no request");
        shown = false; hiddenSince = t0 + 10; prev = 2;

        unsigned hiddenFor = (t0 + 11) - hiddenSince;
        LayoutFullDecision d3 = layoutFullDecision(prev, 3, shown, true, hiddenFor, homeLeft, false);
        expect(!d3.requestOpen && !d3.notifyProbe && !d3.clearHomeLeft, "CRITICAL: 1ms after Home bounce to TILE must NOT pull back");
        shown = true;
        expect(homeLeft, "homeLeft stays latched after Home bounce");
        prev = 3;

        homeLeft = false; userFullAt = t0 + 60000;
        bool userPending = (t0 + 60100) - userFullAt < 4000;
        expect(userPending, "user tap marks userPending");
        LayoutFullDecision dBounce = layoutFullDecision(4, 3, true, true, 0, homeLeft, userPending);
        expect(!dBounce.setHomeLeft && dBounce.cancelPending, "bounce within 4s of explicit user tap does not latch suppression");
        LayoutFullDecision dFull = layoutFullDecision(3, 4, true, true, 0, homeLeft, true);
        expect(!dFull.requestOpen, "already FULL needs no open request");

        homeLeft = true; userFullAt = 0;
        LayoutFullDecision dIcon = layoutFullDecision(2, 3, false, true, 5000u, homeLeft, false);
        expect(dIcon.requestOpen && dIcon.clearHomeLeft && dIcon.notifyProbe, "after 5s on Home tapping app icon opens fullscreen");
    }

    expect(layoutFullDecision(2, 3, false, true, 0, false, false).requestOpen, "first boot TILE auto-opens full");

    expect(!endedRxShouldExit(false, false, 1000u, 999999u), "never self-exit if session never came up");
    expect(!endedRxShouldExit(true, true, 1000u, 999999u), "never self-exit while status.now==1 (Home live map)");
    expect(!endedRxShouldExit(true, false, 0u, 999999u), "noLiveSince not started -> no exit");
    expect(!endedRxShouldExit(true, false, 1000u, 1000u + 14999u), "14.999s -> still waiting");
    expect(endedRxShouldExit(true, false, 1000u, 1000u + 15000u), "15s -> clean exit");
    expect(endedRxShouldExit(true, false, 1000u, 1000u + 60000u), "60s -> clean exit");

    expect(FinderOwnWindowMs == 6000u, "UW finder own window 6s");
    {
        FinderState st = {0, 0};
        expect(finderStep(st, false, false, false, true, 50000u, FinderOwnWindowMs) == FinderNoOp, "stage!=5 no borrow");
        expect(finderStep(st, false, true, false, true, 100000u, FinderOwnWindowMs) == FinderNoOp && st.part == 0, "t=0 sets window");
        expect(finderStep(st, false, true, false, true, 105999u, FinderOwnWindowMs) == FinderNoOp && st.part == 0, "5.999s still own MAC");
        expect(finderStep(st, false, true, false, true, 106000u, FinderOwnWindowMs) == FinderBorrowFactoryMac && st.part == 1, "6.0s borrows factory MAC");
        expect(finderStep(st, false, true, false, true, 120000u, FinderOwnWindowMs) == FinderNoOp && st.part == 1, "no duplicate borrow");
        expect(finderStep(st, true, false, false, true, 121000u, FinderOwnWindowMs) == FinderRestoreOwnMac && st.part == 0 && st.since == 0, "phone left restores own MAC");
        FinderState st2 = {0, 0};
        expect(finderStep(st2, false, true, false, false, 100000u, FinderOwnWindowMs) == FinderNoOp, "unknown factory t0");
        expect(finderStep(st2, false, true, false, false, 999999u, FinderOwnWindowMs) == FinderNoOp && st2.part == 0, "unknown factory never borrows");
    }

    std::printf("ALL %d UW cpflow unit checks PASSED\n", checks);
    return 0;
}
