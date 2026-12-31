
#include <cstdio>
#include <vector>
#include <tuple>
#include <cassert>

struct MapWake {
    bool confirmed, askedOnce, watching, hasFrameAt;
    unsigned tries, phase, phaseAt, lastActAt, watchAt, lastCount, sampleFrames, sampleStart, lastFrameAt;
    enum Act : unsigned { None=0, AskTarget=1, AskRoot=2 };
    MapWake() { reset(); }
    void reset() { confirmed=askedOnce=watching=hasFrameAt=false; tries=phase=phaseAt=lastActAt=watchAt=lastCount=sampleFrames=sampleStart=lastFrameAt=0; }
    Act tick(bool live,unsigned count,unsigned now) {
        if(!live) { if(confirmed||tries||phase||askedOnce||watching) reset(); return None; }
        if(!watching || now-watchAt>=500) {
            const unsigned delta = watching && count>=lastCount ? count-lastCount : 0u;
            if(delta) { lastFrameAt=now; hasFrameAt=true; }
            if(watching && now-sampleStart>=3000) {
                if(!confirmed && askedOnce && sampleFrames+delta>=6) { confirmed=true; phase=0; }
                sampleStart=now; sampleFrames=delta;
            } else if(watching) sampleFrames+=delta;
            else { sampleStart=now; sampleFrames=0; }
            watching=true; watchAt=now; lastCount=count;
        }
        if(confirmed) {
            if(hasFrameAt && now-lastFrameAt<10000u) return None;
            reset();
        }
        if(phase==1) {
            if(now-phaseAt<500u) return None;
            phase=0; lastActAt=now;
            return AskTarget;
        }
        if(!askedOnce) {
            askedOnce=true; lastActAt=now; tries=1;
            sampleStart=now; sampleFrames=0; watching=true; watchAt=now; lastCount=count;
            return AskTarget;
        }
        const unsigned interval = tries<12 ? 3500u : 10000u;
        if(now-lastActAt<interval) return None;
        lastActAt=now; ++tries;
        if((tries&1u)==0) { phase=1; phaseAt=now; return AskRoot; }
        return AskTarget;
    }
};

static int checks = 0;
#define CHECK(cond, msg) do { ++checks; if(!(cond)) { std::printf("FAIL line %d: %s\n", __LINE__, msg); return 1; } } while(0)

int main() {
    // S0: session not live -> never asks anything
    {
        MapWake w;
        for (unsigned t = 0; t <= 60000; t += 10) {
            CHECK(w.tick(false, 0, t) == MapWake::None, "S0 must be silent when session not live");
        }
    }
    // S1: THE EXACT BUG ON CAR V30 -> phone pushes 1 preview frame on 111, count becomes 1, then nothing until showUI arrives at 2nd retry;
    //     verify count=1 NEVER blocks asking, dual-URL switch happens at retry 2 (3.5s root -> 4.0s target), and once frames flow it goes silent.
    {
        MapWake w;
        unsigned count = 0;
        std::vector<std::pair<unsigned, unsigned>> acts; // (tick, Act)
        for (unsigned t = 0; t <= 30000; t += 10) {
            // Preview frame 1 arrives at 400ms and stops (stuck on static preview widget)
            if (t == 400) count = 1;
            // After target URL of 2nd attempt arrives at 4.0s, phone starts live map at 10fps starting at 4.3s
            if (t >= 4300 && t % 100 == 0) count++;
            MapWake::Act a = w.tick(true, count, t);
            if (a != MapWake::None) acts.push_back({t, (unsigned)a});
        }
        for (auto &pr : acts) std::printf("  S1 act at %u ms: type %u\n", pr.first, pr.second);
        CHECK(acts.size() == 3, "S1 expected exactly 3 actions (AskTarget, AskRoot, AskTarget), then silent once live");
        CHECK(acts[0].first == 0 && acts[0].second == MapWake::AskTarget, "S1 first ask immediate target");
        CHECK(acts[1].first == 3500 && acts[1].second == MapWake::AskRoot, "S1 retry2 root at 3500ms");
        CHECK(acts[2].first == 4000 && acts[2].second == MapWake::AskTarget, "S1 retry2 target at 4000ms (500ms gap)");
        CHECK(w.confirmed == true, "S1 confirmed after live frames");
        std::printf("S1 PASS (overview-card count=1 unstuck via dual-URL switch, then silent once live; actions=%zu)\n", acts.size());
    }
    // S2: Already confirmed live, then stream freezes (0 new frames) -> auto re-wake after 10s drought with AskTarget immediately
    {
        MapWake w;
        unsigned count = 0;
        int asksAfterConfirm = 0;
        unsigned firstRewakeAt = 0;
        bool confirmedAtSet = false;
        for (unsigned t = 0; t <= 90000; t += 10) {
            // Once first target ask goes out at t=0, simulate slow trickle then real stream from t=600..20000 (10fps -> confirms around t=3000)
            if (t >= 600 && t < 20000 && t % 100 == 0) count++;
            // After t=20000 phone stops sending 111 frames (drought begins)
            MapWake::Act a = w.tick(true, count, t);
            if (w.confirmed && !confirmedAtSet) { confirmedAtSet = true; }
            if (confirmedAtSet && a != MapWake::None) {
                ++asksAfterConfirm;
                if (firstRewakeAt == 0) firstRewakeAt = t;
            }
        }
        CHECK(confirmedAtSet, "S2 should have confirmed during active phase");
        CHECK(firstRewakeAt >= 30000 && firstRewakeAt <= 31000, "S2 rewake should fire ~10s after last frame (last frame near t=20000, last sample <=20500 -> rewake <=30500)");
        CHECK(asksAfterConfirm >= 12 && asksAfterConfirm <= 24, "S2 rewake keeps bounded retry cadence during continued 60s drought");
        std::printf("S2 PASS (10s drought auto-recovery: firstRewakeAt=%u ms, asks=%d)\n", firstRewakeAt, asksAfterConfirm);
    }
    // S3: Session drops mid dual-URL phase=1 -> phase cleared, no stale second-leg send after reconnect until fresh immediate target
    {
        MapWake w;
        unsigned count = 5; // static preview frames already present
        CHECK(w.tick(true, count, 1000) == MapWake::AskTarget, "S3 initial target");
        // advance to first retry (tries=2 -> AskRoot)
        unsigned t = 1000;
        MapWake::Act a = MapWake::None;
        while (t < 6000 && a == MapWake::None) { t += 10; a = w.tick(true, count, t); }
        CHECK(a == MapWake::AskRoot, "S3 reached AskRoot phase=1");
        // Session drops 200ms later (mid phase=1) -> tick(false) resets and returns None
        CHECK(w.tick(false, count, t + 200) == MapWake::None, "S3 drop must be silent");
        CHECK(w.phase == 0 && w.tries == 0, "S3 phase reset on drop");
        // Reconnect: first live tick immediately returns AskTarget (no waiting 3.5s, no stale phase)
        CHECK(w.tick(true, count, t + 1000) == MapWake::AskTarget, "S3 reconnect immediate fresh AskTarget");
        std::printf("S3 PASS (drop mid dual-URL switch resets cleanly, reconnect asks immediately)\n");
    }
    // S4: 32-bit GetTickCount wraparound safety
    {
        MapWake w;
        unsigned base = 0xFFFFFF00u;
        CHECK(w.tick(true, 0, base) == MapWake::AskTarget, "S4 initial before wrap");
        bool sawRoot = false, sawTarget = false;
        for (unsigned k = 1; k <= 500; ++k) {
            unsigned t = base + k * 10u; // wraps through 0
            MapWake::Act a = w.tick(true, 0, t);
            if (a == MapWake::AskRoot) { sawRoot = true; CHECK(k * 10u >= 3500u - 500u, "S4 root not premature"); }
            if (sawRoot && a == MapWake::AskTarget) { sawTarget = true; break; }
        }
        CHECK(sawRoot && sawTarget, "S4 dual-URL completes across 32-bit tick wraparound");
        std::printf("S4 PASS (32-bit tick wraparound safe)\n");
    }
    std::printf("ALL %d MapWake checks PASSED\n", checks);
    return 0;
}
