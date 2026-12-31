#include <cstdio>
#include <cstdlib>
#include <cassert>

struct MapClusterPolicy {
    bool armed;
    unsigned firstFrameAt, lastShowAt, lastSuggestAt;
    unsigned long long anchorCount;
    bool suggestPending;
    unsigned initTries;
    void reset() { armed=false; firstFrameAt=lastShowAt=lastSuggestAt=0; anchorCount=0; suggestPending=false; initTries=0; }
    void onSuggest(unsigned now) { suggestPending=true; lastSuggestAt=now; }
    // Returns 1 when showUI (+ nightMode) should be sent on this step() tick.
    int step(unsigned now, bool live, unsigned long long frames) {
        if(!live) { reset(); return 0; }
        if(!frames) { armed=false; return 0; }   // keep suggestPending across empty stream (deferred to first IDR)
        if(!armed) { armed=true; firstFrameAt=now; lastShowAt=0; initTries=0; anchorCount=frames; }
        if(suggestPending && (unsigned)(now-lastSuggestAt)>=400u && (!lastShowAt || (unsigned)(now-lastShowAt)>=2000u)) {
            suggestPending=false; lastShowAt=now; anchorCount=frames; firstFrameAt=now; initTries=3;
            return 1;
        }
        if(initTries<3 && !suggestPending) {
            if(initTries==0) {
                if((unsigned)(now-firstFrameAt)>=600u) { lastShowAt=now; initTries=1; anchorCount=frames; return 1; }
            } else if((unsigned)(now-lastShowAt)>=3000u) {
                if(frames-anchorCount < 6ull) { lastShowAt=now; ++initTries; anchorCount=frames; return 1; }
                initTries=3;
            }
        }
        return 0;
    }
};

static int failures = 0;
#define CHECK(cond, msg) do { if(!(cond)) { std::printf("FAIL line %d: %s\n", __LINE__, msg); ++failures; } } while(0)

int main() {
    // 1. Stream socket open but 0 frames (not first-IDR yet): never showUI
    {
        MapClusterPolicy p; p.reset();
        CHECK(p.step(1000, true, 0) == 0, "0 frames -> no showUI");
        CHECK(p.step(5000, true, 0) == 0, "still 0 frames after 4s -> no showUI");
    }
    // 2. suggestUI arrives BEFORE any frame -> deferred, fires after first frames + 400ms (luka-dev defer)
    {
        MapClusterPolicy p; p.reset();
        p.onSuggest(1000);
        CHECK(p.step(1200, true, 0) == 0, "suggestUI before IDR deferred");
        // first frame at t=1300 (only 300ms after suggest at 1000 -> must wait until 1400ms)
        CHECK(p.step(1300, true, 1) == 0, "suggestUI debounce not met yet (300ms)");
        CHECK(p.step(1399, true, 1) == 0, "399ms since suggest -> still debounce");
        int act = p.step(1400, true, 1);
        CHECK(act == 1, "400ms debounce met -> showUI fires even though initial 600ms timer not done");
        CHECK(!p.suggestPending, "pending cleared after fire");
        CHECK(p.initTries == 3, "suggestUI fire completes initial attempts so no extra blind repeat");
    }
    // 3. Normal startup with 102B static first frame (V40 bug scenario): showUI fires 600ms after first frame, and re-asserts if still static
    {
        MapClusterPolicy p; p.reset();
        unsigned long long frames = 1; // 102B default static map frame arrived at t=67995
        CHECK(p.step(67995, true, frames) == 0, "at first frame t=67995 arm timer");
        CHECK(p.step(68594, true, frames) == 0, "599ms elapsed -> not yet");
        CHECK(p.step(68595, true, frames) == 1, "600ms elapsed -> showUI #1 fires despite count>0!");
        // still static 3s later (frames still 1): re-assert #2
        CHECK(p.step(71594, true, 2) == 0, "before 3000ms gap (frames grew by 1) -> wait");
        CHECK(p.step(71595, true, 2) == 1, "3000ms gap and frames grew by only 1 (<6) -> re-assert #2");
        // still static 3s later: re-assert #3 (last one)
        CHECK(p.step(74595, true, 3) == 1, "3000ms gap and still static -> re-assert #3");
        // never again after 3 tries
        CHECK(p.step(100000, true, 3) == 0, "no more blind re-asserts after max 3 tries");
    }
    // 4. Live map advancing after initial showUI: stops re-asserting immediately (never reset map camera)
    {
        MapClusterPolicy p; p.reset();
        CHECK(p.step(1000, true, 1) == 0, "arm");
        CHECK(p.step(1600, true, 1) == 1, "showUI #1");
        // frames advance 25fps -> in 3s frame count goes from 1 to 76 (>= 6 growth)
        CHECK(p.step(4600, true, 76) == 0, "live map advancing -> stop re-asserting, camera untouched");
        CHECK(p.step(20000, true, 500) == 0, "never re-assert again during live map");
    }
    // 5. suggestUI 288ms burst (real log: 288ms gap between two suggestUIs) coalesced by 400ms debounce into ONE showUI
    {
        MapClusterPolicy p; p.reset();
        p.step(1000, true, 1); p.step(1600, true, 1); // initial showUI at t=1600
        // suggestUI #1 at t=2000, suggestUI #2 at t=2288 (288ms later)
        p.onSuggest(2000);
        CHECK(p.step(2000, true, 50) == 0, "immediate no fire");
        // 400ms after first suggest is 2400, but 2000ms rate-limit from lastShowAt(1600) is 3600!
        CHECK(p.step(2400, true, 50) == 0, "2000ms min gap from last showUI not met -> keep pending, do NOT drop");
        CHECK(p.suggestPending, "pending retained during rate-limit cooldown");
        // suggest #2 at 2288: 400ms after newest suggest is 2688, still < 3600 -> still waits, pending kept
        p.onSuggest(2288);
        CHECK(p.step(2688, true, 50) == 0, "still inside 2000ms throttle window -> keep waiting");
        CHECK(p.suggestPending, "last suggestion never dropped in throttle window");
        // t=3600: 2000ms since lastShowAt AND >400ms since last suggest (2288+400=2688) -> fire once
        CHECK(p.step(3600, true, 50) == 1, "throttle expired -> fires exactly once");
        CHECK(p.step(3601, true, 50) == 0, "no duplicate fire on next tick");
    }
    // 6. Normal suggestUI 21s later (real log 21~69s groups) fires 400ms after suggest
    {
        MapClusterPolicy p; p.reset();
        p.step(1000, true, 1); p.step(1600, true, 10);
        p.onSuggest(30000);
        CHECK(p.step(30399, true, 10) == 0, "399ms no");
        CHECK(p.step(30400, true, 10) == 1, "400ms yes");
    }
    // 7. Link loss resets state; reconnect starts fresh 600ms timer
    {
        MapClusterPolicy p; p.reset();
        p.step(1000, true, 5); p.step(1600, true, 5); // shown once
        CHECK(p.step(2000, false, 5) == 0, "link down -> no showUI, reset");
        CHECK(p.step(2100, true, 100) == 0, "reconnect arm fresh (not immediate)");
        CHECK(p.step(2700, true, 100) == 1, "reconnect 600ms -> showUI");
    }
    // 8. GetTickCount 32-bit wrap-around safety (unsigned subtraction)
    {
        MapClusterPolicy p; p.reset();
        unsigned base = 0xFFFFFFF0u; // 16 ticks before wrap
        CHECK(p.step(base, true, 1) == 0, "arm near wrap");
        // wrap occurs at +16 ticks; 600ms later = base + 600 (wraps unsigned)
        CHECK(p.step(base + 599u, true, 1) == 0, "before wrap+600 -> 0");
        CHECK(p.step(base + 600u, true, 1) == 1, "wrap+600 -> 1");
        p.onSuggest(base + 610u);
        CHECK(p.step(base + 1009u, true, 1) == 0, "wrap suggest 399ms no");
        // note 2000ms throttle from lastShowAt (base+600): base+2610 must pass
        CHECK(p.step(base + 2610u, true, 1) == 1, "wrap suggest throttle+debounce passed");
    }

    // 9. Mutual exclusion: suggestUI waiting for 400ms debounce must NOT be preempted by initial static re-assert (no double showUI)
    {
        MapClusterPolicy p; p.reset();
        p.step(1000, true, 1);   // arm
        CHECK(p.step(1600, true, 1) == 1, "initial showUI #1 at 1600 (initTries=1)");
        // suggestUI arrives at t=3500, wants to fire at t=3900 (400ms debounce)
        // Meanwhile initTries=1, lastShowAt=1600 -> at t=4600 (3000ms later) it would have re-asserted. Set suggest closer:
        p.reset();
        p.step(1000, true, 1);
        CHECK(p.step(1600, true, 1) == 1, "initial showUI #1 at 1600");
        // Make initial re-assert due BEFORE suggest debounce expires: lastShowAt=1600 -> due at 4600
        p.onSuggest(4250); // debounce expires at 4650 (>4600 initial due)
        CHECK(p.step(4600, true, 1) == 0, "at 4600 initial re-assert is blocked by suggestPending (no preempt)");
        CHECK(p.suggestPending, "suggestPending still true at 4600");
        CHECK(p.step(4650, true, 1) == 1, "at 4650 suggestUI fires showUI ONCE");
        CHECK(!p.suggestPending, "suggestPending cleared after suggest fire");
        CHECK(p.initTries == 3, "after suggestUI fire, initial blind re-assert is permanently retired (camera safe)");
        CHECK(p.step(50000, true, 1) == 0, "never any blind re-assert after suggestUI-driven mode");
    }

    if(failures) { std::printf("UNIT TEST FAILED: %d failures\n", failures); return 1; }
    std::printf("ALL 9 MAPCLUSTERPOLICY SUITES PASSED (0 failures)\n");
    return 0;
}
