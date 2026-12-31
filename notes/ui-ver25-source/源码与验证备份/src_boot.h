#pragma once
// "Start with the car" is out again. In 1.0.0 the switch named the receiver as the app's service (ServiceProcessName1). The radio
// did start it, but it waits for a service to report through the radio's Qt, which the receiver does without on purpose: so
// the radio took the app for one that is still starting, and its window never came up (seen in the car). The manifest names
// no service any more. What 1.0.0 has left in the data folder goes.
namespace boot {
static void clean(const wchar_t *base) {
    static wchar_t file[340];
    wsprintfW(file,L"%sdata\\autostart",base); DeleteFileW(file);
    wsprintfW(file,L"%sdata\\autostart-try",base); DeleteFileW(file);
}
// Homebrew has put an update of this app where the radio takes it from. It cannot replace programs that run.
static bool update() {
    static WIN32_FIND_DATAW e;
    HANDLE h=FindFirstFileW(L"\\HDD3\\homebrew\\Store\\qta\\0x000000B9.zip",&e);
    if(h==INVALID_HANDLE_VALUE) return false;
    FindClose(h);
    return true;
}
}
