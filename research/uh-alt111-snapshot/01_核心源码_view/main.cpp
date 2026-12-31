/* main.cpp - LysviewUG.exe (UH-V24, 0.6.2-uh): started by QtArbiter when the tile or the non-resident boot service opens it.
 *
 * It registers with the unit under the ID on its command line (args.h), shows qml\main.qml with the unit's own Qt 5.1, answers
 * the HMI (shell.cpp) and gets the phone's picture from the unit's own CarPlay programs (carplay.c).
 * Production build: the calibration collector (dimprobe.c) is not compiled in, so no diagnostic banner or USB probe can run. */
#include "view.h"
#include "args.h"

void operator delete(void *) noexcept {}                 /* nothing here is ever freed */
void operator delete(void *, unsigned int) noexcept {}

extern "C" { wchar_t g_base[260]; }
static HANDLE alive_event;                                /* named "LysviewUG_Alive" stays open while this process runs */

static QString qs(const wchar_t *s) { return QString::fromWCharArray((const ushort_t *)s, (int)ihu_wcslen(s)); }
static void on_qt_message(QtMsgType type, const QMessageLogContext &, const QString &text) { LOG("[qt %d] %S", (int)type, (const wchar_t *)text.utf16()); }

extern "C" int ihu_main(void)
{
  static prog_args args;
  static wchar_t data[300];
  wchar_t dir[260], path[320], qdir[300];
  int n = (int)GetModuleFileNameW(0, dir, 260);
  while (n > 0 && dir[n - 1] != L'\\') n--;
  dir[n] = 0;                                              /* ...0x000000B9/app/ */
  int b = n - 1;
  while (b > 0 && dir[b - 1] != L'\\') b--;
  for (int i = 0; i < b; i++) g_base[i] = dir[i];
  wsprintfW(path, L"%sdata", g_base);
  CreateDirectoryW(path, 0);
  wsprintfW(data, L"%sdata\\", g_base);
  g_data = data;
  log_start();
  args_get(&args);
  LOG("[view] Lysview " APP_VERSION " [UH-V24] in %S, %d arguments: %S; ihu_main at %x", dir, args.argc - 1, ihu_cmdline ? ihu_cmdline : L"(none)", (unsigned)ihu_main);
  log_run();
  alive_event = CreateEventW(0, 1, 0, L"LysviewUH_Alive");
  LOG("[view] UH-V24 alive event %s; boot service exits by itself", alive_event ? "created" : "not created");
  plane_check();                                           /* previous crash marker and dim-map.off before any drawing */

  wsprintfW(qdir, L"%sqml", dir);
  wsprintfW(path, L"%s\\main.qml", qdir);

  carplay_start();                                         /* before Qt, which takes up to ten seconds while the unit starts: the iPhone may connect meanwhile */

  /* Qt objects live for the whole process: allocated generously, never freed */
  qInstallMessageHandler(on_qt_message);
  new (ihu_alloc(1024)) QGuiApplication(args.argc, args.argv, 0x050100);
  QQuickView *view = new (ihu_alloc(1024)) QQuickView(0);
  LOG("[view] Qt is up");
  view->setResizeMode(QQuickView::SizeRootObjectToView);
  {                                                        /* the whole screen, see-through, as the unit composes apps */
    QSurfaceFormat f = view->window()->requestedFormat();
    f.setSamples(8);                                       /* as in SPAppstore and Doom, whose windows are known to come up */
    view->window()->setFormat(f);
    view->window()->resize(768, 1024);
    view->quickWindow()->setColor(QColor(Qt::transparent));
    view->quickWindow()->setClearBeforeRendering(true);
  }

  ViewShell *shell = shell_start(view);
  view->setSource(QUrl::fromLocalFile(qs(path)));
  shell_qml_loaded(shell);
  plane_repair();                                          /* if a previous run died while owning the DIM plane */
  LOG("[view] UH-V24 entering the event loop (no calibration collector in this build)");
  plane_big_worker_start();                                 /* single DIM plane-2 owner thread (30 fps) */
  ui111_start();                                            /* independent CarPlay type=111 instrument stream host */
  int rc = QGuiApplication::exec();
  plane_stop();
  plane_big_worker_join(2000);
  ui111_stop();
  carplay_end();
  plane_close();
  if (alive_event) { CloseHandle(alive_event); alive_event = 0; }
  LOG("[view] exit %d", rc);
  Sleep(400);
  return rc;
}
