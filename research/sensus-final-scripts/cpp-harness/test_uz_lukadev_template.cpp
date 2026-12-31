#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <string>
#include <vector>

static int failures = 0;
#define CHECK(cond) do { if(!(cond)) { std::printf("FAIL line %d: %s\n", __LINE__, #cond); ++failures; } } while(0)

static const unsigned None = 0;
static std::vector<std::string> order;
static unsigned showUICalls = 0, nightCalls = 0, deferLogs = 0, answerCalls = 0;
static unsigned mock_nurls = 0;

namespace plist {
static unsigned length(const char *s) { return (unsigned)std::strlen(s); }
}

struct MockP {
    int root() { return 1; }
    int get(int, const char*) { return 2; }
    unsigned items(int) { return mock_nurls; }
};

struct MockReq {};
struct MockStatus { unsigned now = 1; };
struct MockStream { int line = 0; unsigned long long count = 0; bool wanted = false; };

static int line = 7;
static int c = 1;
static MockReq r;
static MockP p;
static char t[40] = "suggestUI";
static MockStatus stObj;
static MockStatus *status = &stObj;
static struct { int line = 5; } events;
static MockStream screen[2];
static bool mapKicked = false;

static bool answer(int, int, const MockReq&, unsigned code, const char*, const unsigned char*, unsigned) {
    ++answerCalls;
    order.push_back("answer200");
    return code == 200;
}
static bool askMap() { ++showUICalls; order.push_back("showUI"); return true; }
static bool mapNight(bool on) { ++nightCalls; order.push_back(on ? "setNightMode1" : "setNightMode0"); return true; }
static void ihu_log(const wchar_t *fmt, ...) {
    if(std::wcsstr(fmt, L"deferred to first-IDR")) ++deferLogs;
}

static bool handleSuggestUICommand() {
//@INSERT_SUGGEST_BLOCK@
    return false;
}

static void runStepBlock() {
//@INSERT_STEP_BLOCK@
}

static void resetWorld() {
    order.clear(); showUICalls = nightCalls = deferLogs = answerCalls = 0;
    mock_nurls = 0; mapKicked = false;
    std::strcpy(t, "suggestUI");
    stObj.now = 1; events.line = 5;
    screen[0].line = 10; screen[0].count = 10; screen[0].wanted = true;
    screen[1].line = 11; screen[1].count = 0; screen[1].wanted = true;
}

int main() {
    resetWorld();
    screen[1].line = (int)None; screen[1].wanted = true; screen[1].count = 0;
    bool r1 = handleSuggestUICommand();
    CHECK(r1 && answerCalls == 1 && showUICalls == 0 && nightCalls == 0);
    CHECK(order.size() == 1 && order[0] == "answer200");
    CHECK(deferLogs == 1);

    resetWorld();
    screen[1].count = 0; screen[1].line = 11; screen[1].wanted = true;
    bool r2 = handleSuggestUICommand();
    CHECK(r2 && order.size() == 2 && order[0] == "answer200" && order[1] == "showUI");
    CHECK(showUICalls == 1 && nightCalls == 0 && deferLogs == 0);
    runStepBlock();
    CHECK(mapKicked == false && showUICalls == 1);

    resetWorld();
    runStepBlock();
    CHECK(showUICalls == 0 && order.empty());
    screen[1].count = 1;
    runStepBlock();
    CHECK(mapKicked == true && showUICalls == 1 && nightCalls == 1);
    CHECK(order.size() == 2 && order[0] == "showUI" && order[1] == "setNightMode1");
    for(int i = 0; i < 2000; ++i) { screen[1].count = 2 + i; runStepBlock(); }
    CHECK(showUICalls == 1 && nightCalls == 1 && order.size() == 2);

    resetWorld(); screen[1].count = 5; mock_nurls = 0;
    handleSuggestUICommand();
    handleSuggestUICommand();
    handleSuggestUICommand();
    CHECK(showUICalls == 3 && nightCalls == 0);
    CHECK(order.size() == 6);
    for(int i = 0; i < 3; ++i) CHECK(order[2*i] == "answer200" && order[2*i+1] == "showUI");

    resetWorld(); std::strcpy(t, "modesChanged");
    bool r5 = handleSuggestUICommand();
    CHECK(!r5 && answerCalls == 0 && showUICalls == 0);
    std::strcpy(t, "disableBluetooth");
    CHECK(!handleSuggestUICommand() && showUICalls == 0);

    resetWorld();
    screen[1].count = 5; runStepBlock();
    CHECK(mapKicked && showUICalls == 1 && nightCalls == 1);
    screen[1].count = 0; screen[1].line = (int)None; screen[1].wanted = false; runStepBlock();
    CHECK(mapKicked == false && showUICalls == 1);
    screen[1].line = 12; screen[1].wanted = true; screen[1].count = 1; runStepBlock();
    CHECK(mapKicked && showUICalls == 2 && nightCalls == 2);
    stObj.now = 0; screen[1].count = 0; runStepBlock();
    screen[1].count = 1; runStepBlock();
    CHECK(showUICalls == 2 && nightCalls == 2);
    CHECK(handleSuggestUICommand() == true);
    CHECK(showUICalls == 2);

    unsigned rng = 123456789u;
    auto rnd = [&]() { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return rng; };
    resetWorld();
    for(int it = 0; it < 60000; ++it) {
        unsigned op = rnd() % 5u;
        if(op == 0) stObj.now = rnd() & 1u;
        else if(op == 1) events.line = (rnd() & 1u) ? 5 : (int)None;
        else if(op == 2) {
            if(rnd() & 1u) screen[1].count = 0;
            else screen[1].count += 1 + (rnd() % 30);
        } else if(op == 3) {
            screen[1].line = (rnd() & 1u) ? 11 : (int)None;
            screen[1].wanted = (rnd() & 1u) != 0;
        } else {
            bool expComm = (events.line != (int)None && stObj.now && screen[1].line != (int)None && screen[1].wanted);
            order.clear(); answerCalls = 0;
            unsigned prevShow = showUICalls, prevNight = nightCalls;
            mock_nurls = rnd() % 5u;
            handleSuggestUICommand();
            CHECK(answerCalls == 1 && order[0] == "answer200");
            if(expComm) CHECK(order.size() == 2 && order[1] == "showUI" && showUICalls == prevShow + 1);
            else CHECK(order.size() == 1 && showUICalls == prevShow);
            CHECK(nightCalls == prevNight);
        }
        if(op != 4) {
            unsigned prevShow = showUICalls, prevNight = nightCalls;
            bool expectKick = (screen[1].count != 0 && !mapKicked && events.line != (int)None && stObj.now && screen[1].line != (int)None);
            runStepBlock();
            if(screen[1].count == 0) CHECK(mapKicked == false);
            if(expectKick) {
                CHECK(mapKicked == true && showUICalls == prevShow + 1 && nightCalls == prevNight + 1);
                CHECK(order[order.size()-2] == "showUI" && order[order.size()-1] == "setNightMode1");
            } else {
                CHECK(showUICalls == prevShow && nightCalls == prevNight);
            }
        }
    }

    if(failures) { std::printf("FAILED %d checks\n", failures); return 1; }
    std::printf("ALL LUKA-DEV VERBATIM LOGIC SUITES PASSED (7 scenario groups + 60000 fuzz ops)\n");
    return 0;
}