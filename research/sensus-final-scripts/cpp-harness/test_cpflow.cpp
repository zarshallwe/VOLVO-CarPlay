#include <cstdio>
#include <cstdlib>
#include <cwchar>
#include "src/cpflow.h"

static int checks = 0;
static void expect(bool cond, const char *msg) {
    ++checks;
    if (!cond) {
        std::printf("FAIL: %s\n", msg);
        std::exit(1);
    }
}

int main() {
    using namespace cpflow;
    // 1. Receiver process name matcher (must NEVER touch View EXE, Bluetooth EXE, OEM processes).
    expect(nameIsReceiverProcess(L"SensusCarPlayReceiver.exe", L"CarPlayUNRx.exe"), "orig receiver match");
    expect(nameIsReceiverProcess(L"CarPlayULRx.exe", L"CarPlayUNRx.exe"), "UL leftover receiver match");
    expect(nameIsReceiverProcess(L"CarPlayUMRx.exe", L"CarPlayUNRx.exe"), "UM leftover receiver match");
    expect(nameIsReceiverProcess(L"CarPlayUNRx.exe", L"CarPlayUNRx.exe"), "UN receiver match");
    expect(nameIsReceiverProcess(L"CarPlayUPRx.exe", L"CarPlayUNRx.exe"), "UP receiver match");
    expect(nameIsReceiverProcess(L"\\HDD3\\Qt\\0x000000B9\\app\\CarPlayUNRx.exe", L"CarPlayUNRx.exe"), "full path match");
    expect(nameIsReceiverProcess(L"\\SD\\apps/carplayulrx.EXE", L"CarPlayUNRx.exe"), "lowercase mixed slash match");
    expect(!nameIsReceiverProcess(L"CarPlayUN.exe", L"CarPlayUNRx.exe"), "must NOT match own View CarPlayUN.exe");
    expect(!nameIsReceiverProcess(L"CarPlayUNBt.exe", L"CarPlayUNRx.exe"), "must NOT match own BT CarPlayUNBt.exe");
    expect(!nameIsReceiverProcess(L"CarPlayULBt.exe", L"CarPlayUNRx.exe"), "must NOT match UL BT");
    expect(!nameIsReceiverProcess(L"CarPlaySOMEthing.exe", L"CarPlayUNRx.exe"), "CarPlay...thing.exe must not match");
    expect(!nameIsReceiverProcess(L"CarPlayRx.exe", L"CarPlayUNRx.exe"), "13-char CarPlayRx.exe excluded");
    expect(!nameIsReceiverProcess(L"SensusCarPlay.exe", L"CarPlayUNRx.exe"), "orig View EXE excluded");
    expect(!nameIsReceiverProcess(L"SensusCarPlayBluetooth.exe", L"CarPlayUNRx.exe"), "orig BT EXE excluded");
    expect(!nameIsReceiverProcess(L"DiPO.exe", L"CarPlayUNRx.exe"), "DiPO excluded");
    expect(!nameIsReceiverProcess(L"Navi.exe", L"CarPlayUNRx.exe"), "Navi excluded");
    expect(!nameIsReceiverProcess(L"", L"CarPlayUNRx.exe"), "empty excluded");

    // 2. startDecision semantics on explicit Logo tap.
    // Streaming: NEVER restart, never interrupt music/navigation, even if lastSpawnAt is ancient.
    expect(startDecision(true, 1, true, 999999u, 10u) == KeepHealthyReceiver, "streaming always keep alive");
    // Fresh handshake <45s: keep alive so we don't reset pairing/RTSP mid-handshake on wireless startup.
    expect(startDecision(true, 1, false, 1000u + 5000u, 1000u) == KeepHealthyReceiver, "fresh 5s handshake kept");
    expect(startDecision(true, 1, false, 1000u + 11999u, 1000u) == KeepHealthyReceiver, "11.999s handshake kept");
    expect(startDecision(true, 1, false, 1000u + 25000u, 1000u) == KeepHealthyReceiver, "25s wireless handshake kept (no 12s kill)");
    expect(startDecision(true, 1, false, 1000u + 44999u, 1000u) == KeepHealthyReceiver, "44.999s handshake kept");
    // Stuck/not streaming past 45s (including background zombie receiver): clean takeover.
    expect(startDecision(true, 1, false, 1000u + 45001u, 1000u) == StartNow, "45s non-streaming stale => restart clean");
    expect(startDecision(true, 1, false, 500000u, 0u) == StartNow, "zombie running==1 with lastSpawnAt=0 => clean takeover");
    // running 0 (stopped), 2 (exited), 3 (stalled), 4 (failed): always clean spawn when user taps.
    expect(startDecision(true, 0, false, 5000u, 0u) == StartNow, "running==0 => StartNow");
    expect(startDecision(true, 2, false, 5000u, 4500u) == StartNow, "running==2 (exited) => StartNow even right after lastSpawn");
    expect(startDecision(true, 3, false, 5000u, 4500u) == StartNow, "running==3 (stalled) => StartNow");
    expect(startDecision(false, 0, false, 5000u, 0u) == StartNow, "sharedOk false handled by caller");

    // 3. Background watchdog shouldAutoRetry (NEVER touches manualStop, Home exit !shown, streaming, handshake running==1).
    expect(shouldAutoRetry(true, false, false, false, 3, false, 13000u, 0u), "auto retry stalled running==3 after 12s");
    expect(!shouldAutoRetry(true, false, false, false, 3, false, 11999u, 0u), "no auto retry before 12s cooldown");
    expect(!shouldAutoRetry(true, false, false, false, 1, false, 999999u, 0u), "NEVER auto-restart running==1 handshake behind user's back");
    expect(!shouldAutoRetry(false, false, false, false, 3, false, 999999u, 0u), "user pressed Home (!shown): never yank back");
    expect(!shouldAutoRetry(true, true, false, false, 3, false, 999999u, 0u), "manualStop: never auto retry");
    expect(!shouldAutoRetry(true, false, true, false, 3, false, 999999u, 0u), "bluetooth working: never retry");
    expect(!shouldAutoRetry(true, false, false, true, 3, false, 999999u, 0u), "libraries working: never retry");
    expect(!shouldAutoRetry(true, false, false, false, 3, true, 999999u, 0u), "already streaming (statusNow): never retry");

    // 4. finderStep full timeline simulation (the heart of plug-free takeover).
    const unsigned ESC = 10000u;
    FinderState st = {0, 0};
    // Not stage 5 yet (phone not resolved): never escalate.
    expect(finderStep(st, false, false, false, true, 50000u, ESC) == FinderNoOp && st.part == 0, "stage!=5 no borrow");
    // Stage 5 starts at tick 100000: first window starts counting.
    expect(finderStep(st, false, true, false, true, 100000u, ESC) == FinderNoOp, "stage 5 t=0 no borrow yet");
    // 9.999s elapsed: still own MAC, no borrow.
    expect(finderStep(st, false, true, false, true, 109999u, ESC) == FinderNoOp && st.part == 0, "before 10s window stays own MAC");
    // 10s elapsed with knownFactory: MUST borrow factory MAC and switch part -> 1.
    expect(finderStep(st, false, true, false, true, 110001u, ESC) == FinderBorrowFactoryMac && st.part == 1, "10s no-show borrows factory MAC");
    // Already borrowed: further ticks never emit a second BorrowFactoryMac.
    expect(finderStep(st, false, true, false, true, 125000u, ESC) == FinderNoOp && st.part == 1, "no duplicate borrow while part==1");
    // Phone JOINS on borrowed identity: never touch MAC, part stays 1 (truthful to current pairing::me.mac).
    expect(finderStep(st, false, true, true, true, 126000u, ESC) == FinderNoOp && st.part == 1, "joined keeps current MAC and part untouched");
    // Phone briefly drops session but Bonjour (stage 5) is still present: still part==1, keep using factory MAC (no re-borrow loop).
    expect(finderStep(st, false, true, false, true, 127000u, ESC) == FinderNoOp && st.part == 1, "session drop while stage==5 keeps factory identity");
    // Phone actually LEAVES Bonjour (stage==0): restore our own MAC, part resets to 0!
    expect(finderStep(st, true, false, false, true, 128000u, ESC) == FinderRestoreOwnMac && st.part == 0 && st.since == 0, "phone left => restore own MAC and reset state");
    // Next time stage==0 repeats (no extra restore events).
    expect(finderStep(st, true, false, false, true, 128100u, ESC) == FinderNoOp && st.part == 0, "repeated stage==0 stays clean without repeat restore");
    // Phone returns: 10s window restarts fresh from new arrival.
    expect(finderStep(st, false, true, false, true, 130000u, ESC) == FinderNoOp, "return t=0");
    expect(finderStep(st, false, true, false, true, 139000u, ESC) == FinderNoOp, "return t=9s");
    expect(finderStep(st, false, true, false, true, 140001u, ESC) == FinderBorrowFactoryMac && st.part == 1, "return 10s borrows again cleanly");

    // Sub-case: factory MAC NOT known yet (knownFactory=false): must NEVER borrow zeros/garbage.
    FinderState st2 = {0, 0};
    expect(finderStep(st2, false, true, false, false, 200000u, ESC) == FinderNoOp, "unknown factory at t0");
    expect(finderStep(st2, false, true, false, false, 299000u, ESC) == FinderNoOp && st2.part == 0, "unknown factory at 99s still no borrow");
    // Once factory MAC becomes known later (at t=300000), if 10s already elapsed it can borrow immediately:
    expect(finderStep(st2, false, true, false, true, 300000u, ESC) == FinderBorrowFactoryMac && st2.part == 1, "once factory becomes known and window elapsed, borrow");

    std::printf("ALL %d cpflow unit checks PASSED\n", checks);
    return 0;
}
