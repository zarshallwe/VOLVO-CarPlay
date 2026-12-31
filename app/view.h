/* view.h - what the C++ files of the example share */
#pragma once
#include "qt_min.h"
#include "carplay_core.h"
#include "util.h"

extern "C" wchar_t g_base[260];                      /* the app's folder on the unit, "...\0x000000DC\" */
extern "C" wchar_t g_data[300];                      /* "...\0x000000DC\data\" */

inline void *operator new(unsigned int, void *p) { return p; }

extern const QMetaObject *const qobject_meta_import __asm__("__imp_?staticMetaObject@QObject@@2UQMetaObject@@B");

/* shell.cpp */
class ViewShell;
ViewShell *shell_start(QQuickView *view);            /* before the QML is loaded */
void shell_qml_loaded(ViewShell *shell);             /* after it */
bool shell_plain();                                  /* before the window is made: whether to try it without anti-aliasing */
