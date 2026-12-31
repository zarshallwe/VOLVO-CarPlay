#pragma once
// When CarPlay is chosen in the list on the driver display, the radio puts its own CarPlay into the fourth tile and ends
// the app that was there: ours, and with its window the sound. The phone and the map stay, they are the receiver's.
// Here the radio is asked to open the app again, as Homebrew does it for "Start with car" (SPAppstore, core/platform).
// Only after such a choice: a window that the driver has closed stays closed.
// The radio notes which app each tile belongs to. An app opened this way is not noted: the fourth tile stays the radio's own
// CarPlay, the next choice does not close us, and after Home the driver sees that tile instead of ours (logi35). So that tile
// is a door: when the radio puts its own CarPlay on the screen, ours is opened in its place. If it still runs, unseen, it is
// closed first, as the radio does it; opening an app that runs was never tried.
namespace reopen {
enum : unsigned { Settled=2000, Silent=1000, Patience=8000, Tries=2, Door=700, Closing=3000 };      // ms: the radio's change of tiles; no sign of the window; for one opening; from the door; for closing
static int (*activate)(void*,int),(*deactivate)(void*); static void *(*text)(void*,const wchar_t*);
static volatile unsigned chosen;                          // when, 0 never (wheel.h)
static volatile unsigned door;                            // when the radio's own CarPlay came on the screen, 0 never (wheel.h)
static unsigned closing;                                  // when ours was asked to end
static unsigned began,asked,tries,again;                  // again: when the tiles are to hear anew what plays
static bool looked;
enum : unsigned { Hidden=1200, Seen=3500 };              // ms: after which a window that was asked stays hidden; that long it has to be seen after a choice
static unsigned full;                                     // how often the window was asked to come on the whole screen
static unsigned forward;                                  // after a choice: when the hidden window was asked to come forward
static void (*opens)();                                   // called when we open the app (fourth.h)
static void (*hides)();                                   // called when it stays hidden after a choice (fourth.h)
static bool library() {
    HANDLE i=LoadLibraryW(L"IPILib.dll"),s=LoadLibraryW(L"NStandardLib.dll");
    void *a=i ? (void*)GetProcAddressW(i,L"?RequestActivateQtApplication@IPI_QtArbiter@@SA?AW4IPI_RESULT@@VNString@@H@Z") : 0,*t=s ? (void*)GetProcAddressW(s,L"??0NString@@QAA@PB_W@Z") : 0;
    void *d=i ? (void*)GetProcAddressW(i,L"?RequestDeactivateQtApplication@IPI_QtArbiter@@SA?AW4IPI_RESULT@@VNString@@@Z") : 0;
    memcpy(&deactivate,&d,sizeof d);
    memcpy(&activate,&a,sizeof a); memcpy(&text,&t,sizeof t);
    if(!a || !t) ihu_log(L"[reopen] the radio cannot open apps");
    return a && t;
}
static void open() {
    alignas(8) static unsigned id[16];                    // an object of the radio's, which it takes apart itself
    const unsigned t=GetTickCount();
    text(id,L"0x000000b9");
    if(opens) opens();
    const int e=activate(id,0);
    ihu_log(L"[reopen] our window is gone and the radio is asked to open it, time %u: %d (0 is good), %u ms",tries,e,GetTickCount()-t);
}
static void close() {
    alignas(8) static unsigned id[16];
    text(id,L"0x000000b9");
    const int e=deactivate(id);
    ihu_log(L"[reopen] our app runs unseen; the radio is asked to end ours: %d (0 is good)",e);
}
// The radio's own CarPlay is on the screen, and this phone is with us
static void enter(unsigned window,bool seen) {
    const unsigned t=GetTickCount();
    if(!door || (int)(t-door)<(int)Door) return;
    const bool there=window && (int)(t-window)<(int)Silent;
    if(began || chosen || (there && seen)) { if(!closing) door=0; return; }      // on its way already, or what is seen is ours
    if(!looked) { looked=true; library(); }
    if(!activate || !text) { door=0; return; }
    if(there) {
        if(!closing && deactivate) { closing=t|1; close(); return; }
        if(closing && (int)(t-closing)<(int)Closing) return;
        ihu_log(L"[reopen] our app does not end, it is left as it is"); closing=0; door=0; return;
    }
    // Gone: from here on as after a choice
    closing=0; door=0; chosen=(t-Settled)|1;
}
// window: the last sign of the app's window; seen: it is on the screen. True once when the tiles are to be told again
static bool step(unsigned window,bool seen) {
    enter(window,seen);
    const unsigned t=GetTickCount(),c=chosen;
    if(c && c!=began) { began=c; asked=tries=forward=0; again=(c+3000)|1; }
    if(began && (int)(t-began)>=(int)Settled) {
        const bool there=window && (int)(t-window)<(int)Silent;
        if(there) {
            if(asked) { ihu_log(L"[reopen] our window is back after %u ms",t-asked); again=(t+2000)|1; asked=0; began=0; chosen=0; }
            else if(seen) { if((int)(t-began)>(int)Seen) { began=0; chosen=0; } }     // it was never closed
            // Hidden, but not ended (logi36): it is asked to come forward, and else left alone. Ended and opened anew it stayed hidden as
            // well, and the sound was gone (logi38): the window plays it, seen or not.
            else if(!forward) { forward=t|1; ++full; if(opens) opens(); if(hides) hides(); }
            else if((int)(t-forward)>=(int)Hidden) { ihu_log(L"[reopen] our window stays hidden after the choice, and plays on"); began=0; chosen=0; }
        } else if(!asked || (int)(t-asked)>(int)Patience) {
            if(!looked) { looked=true; library(); }
            if(!activate || !text || tries>=Tries) { if(tries) ihu_log(L"[reopen] our window does not come back"); began=0; chosen=0; }
            else { ++tries; open(); asked=GetTickCount()|1; }
        }
    }
    if(again && (int)(t-again)>=0) { again=0; return true; }
    return false;
}
}
