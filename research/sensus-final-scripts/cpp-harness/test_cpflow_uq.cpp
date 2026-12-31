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
    // 1. Receiver matcher must stay byte-for-byte compatible with the protected UP behaviour.
    expect(nameIsReceiverProcess(L"SensusCarPlayReceiver.exe", L"CarPlayUQRx.exe"), "orig receiver match");
    expect(nameIsReceiverProcess(L"CarPlayULRx.exe", L"CarPlayUQRx.exe"), "UL leftover receiver match");
    expect(nameIsReceiverProcess(L"CarPlayUPRx.exe", L"CarPlayUQRx.exe"), "UP receiver match");
    expect(nameIsReceiverProcess(L"CarPlayUQRx.exe", L"CarPlayUQRx.exe"), "UQ receiver match");
    expect(nameIsReceiverProcess(L"\\HDD3\\Qt\\0x000000B9\\app\\CarPlayUQRx.exe", L"CarPlayUQRx.exe"), "full path match");
    expect(nameIsReceiverProcess(L"\\SD\\apps/carplayuqrx.EXE", L"CarPlayUQRx.exe"), "mixed slash case match");
    expect(!nameIsReceiverProcess(L"CarPlayUQ.exe", L"CarPlayUQRx.exe"), "View excluded");
    expect(!nameIsReceiverProcess(L"CarPlayUQBt.exe", L"CarPlayUQRx.exe"), "BT excluded");
    expect(!nameIsReceiverProcess(L"CarPlayRx.exe", L"CarPlayUQRx.exe"), "tagless Rx excluded");
    expect(!nameIsReceiverProcess(L"SensusCarPlayBluetooth.exe", L"CarPlayUQRx.exe"), "orig BT excluded");
    expect(!nameIsReceiverProcess(L"DiPO.exe", L"CarPlayUQRx.exe"), "DiPO excluded");

    // 1b. Wired-only BT cleanup matcher: only helper processes, never View/Rx/OEM.
    expect(nameIsBtProcess(L"SensusCarPlayBluetooth.exe"), "orig BT helper match");
    expect(nameIsBtProcess(L"CarPlayUPBt.exe"), "UP BT helper match");
    expect(nameIsBtProcess(L"\\HDD3\\Qt\\0x000000B9\\app\\CarPlayUQBt.exe"), "UQ BT full path match");
    expect(nameIsBtProcess(L"carplayuqbt.EXE"), "case-insensitive BT match");
    expect(!nameIsBtProcess(L"CarPlayUQ.exe"), "BT matcher excludes View");
    expect(!nameIsBtProcess(L"CarPlayUQRx.exe"), "BT matcher excludes receiver");
    expect(!nameIsBtProcess(L"CarPlayBt.exe"), "BT matcher excludes tagless name");
    expect(!nameIsBtProcess(L"DiPO.exe"), "BT matcher excludes DiPO");
    expect(!nameIsBtProcess(L""), "BT matcher excludes empty");

    // 2. Explicit Logo tap. A running receiver gets an 18 s fresh-start window, not 45 s of ignored taps.
    expect(startDecision(false, 0, false, 5000u, 0u) == StartNow, "shared memory absent");
    expect(startDecision(true, 1, true, 999999u, 10u) == KeepHealthyReceiver, "live session never interrupted");
    expect(startDecision(true, 1, false, 1000u, 1000u) == KeepHealthyReceiver, "fresh start kept");
    expect(startDecision(true, 1, false, 1000u + 17999u, 1000u) == KeepHealthyReceiver, "17.999 s kept");
    expect(startDecision(true, 1, false, 1000u + 18000u, 1000u) == StartNow, "18 s stale tap restarts");
    expect(startDecision(true, 1, false, 500000u, 0u) == StartNow, "zombie receiver restarts");
    expect(startDecision(true, 0, false, 5000u, 4500u) == StartNow, "stopped starts");
    expect(startDecision(true, 2, false, 5000u, 4500u) == StartNow, "exited starts");
    expect(startDecision(true, 3, false, 5000u, 4500u) == StartNow, "stalled starts");
    expect(startDecision(true, 4, false, 5000u, 4500u) == StartNow, "failed starts");

    // 3. Background retry: active receiver is never killed; exited/stalled states use 20 s cooldown.
    expect(!shouldAutoRetry(true, false, false, false, 1, false, 999999u, 0u), "never background-kill running receiver");
    expect(!shouldAutoRetry(true, false, false, false, 3, true, 999999u, 0u), "streaming never retried");
    expect(!shouldAutoRetry(false, false, false, false, 3, false, 999999u, 0u), "Home exit is absolute veto");
    expect(!shouldAutoRetry(true, true, false, false, 3, false, 999999u, 0u), "manualStop is absolute veto");
    expect(!shouldAutoRetry(true, false, false, true, 3, false, 999999u, 0u), "library work veto");
    expect(!shouldAutoRetry(true, false, false, false, 3, false, 19999u, 0u), "stalled before cooldown");
    expect(shouldAutoRetry(true, false, false, false, 3, false, 20000u, 0u), "stalled after cooldown");
    expect(shouldAutoRetry(true, false, true, false, 3, false, 20000u, 0u), "wired ignores legacy BT state");
    expect(shouldAutoRetry(true, false, false, false, 2, false, 20000u, 0u), "exited after cooldown");
    expect(!shouldAutoRetry(true, false, false, false, 4, false, 19999u, 0u), "failed before cooldown");
    expect(shouldAutoRetry(true, false, false, false, 4, false, 20000u, 0u), "failed after cooldown");
    expect(!shouldAutoRetry(true, false, false, false, 0, false, 999999u, 0u), "never-started stays silent");
    expect(!shouldAutoRetry(true, false, false, false, 0, false, 24999u, 1000u), "stopped before fallback cooldown");
    expect(shouldAutoRetry(true, false, false, false, 0, false, 26000u, 1000u), "stopped fallback after 25 s");

    // 4. Legacy finderStep pure state machine retained unchanged (not called by wired finder loop).
    const unsigned ESC = 10000u;
    FinderState st = {0, 0};
    expect(finderStep(st, false, false, false, true, 50000u, ESC) == FinderNoOp && st.part == 0, "stage!=5 no borrow");
    expect(finderStep(st, false, true, false, true, 100000u, ESC) == FinderNoOp, "stage5 t0");
    expect(finderStep(st, false, true, false, true, 109999u, ESC) == FinderNoOp && st.part == 0, "before window");
    expect(finderStep(st, false, true, false, true, 110001u, ESC) == FinderBorrowFactoryMac && st.part == 1, "legacy transition intact");
    expect(finderStep(st, false, true, false, true, 125000u, ESC) == FinderNoOp && st.part == 1, "no duplicate");
    expect(finderStep(st, false, true, true, true, 126000u, ESC) == FinderNoOp && st.part == 1, "joined keeps state");
    expect(finderStep(st, true, false, false, true, 128000u, ESC) == FinderRestoreOwnMac && st.part == 0 && st.since == 0, "leave restores");
    FinderState st2 = {0, 0};
    expect(finderStep(st2, false, true, false, false, 299000u, ESC) == FinderNoOp && st2.part == 0, "unknown factory never borrowed");

    std::printf("ALL %d UQ cpflow unit checks PASSED\n", checks);
    return 0;
}
