/* boot_qt.cpp - Qt service host for LysviewBootUG.exe (UH-V24).
 * QtArbiter starts services with "0x<PackageID> 0x<RunID> ...". Qt's application object
 * registers argv[2] when constructed and reports the service started when exec() runs.
 * The main thread therefore remains in exec(); the C autostart worker runs separately. */
#include <ihu/ihu.h>
#include "../view/args.h"

class QCoreApplication {
public:
  QCoreApplication(int &argc, char **argv, int flags);
  static int exec();
};

inline void *operator new(unsigned int, void *p) { return p; }
extern "C" int boot_run(void);

static DWORD serve(void *arg)
{
  (void)arg;
  boot_run();
  return 0; /* the Qt event loop on the main thread remains alive */
}

static int svc_qt_run(int *argc, char **argv)
{
  new (ihu_alloc(1024)) QCoreApplication(*argc, argv, 0x050100);
  return QCoreApplication::exec();
}

extern "C" int ihu_main(void)
{
  static prog_args a;
  DWORD tid = 0;
  HANDLE h;
  args_get(&a);
  if (a.argc >= 3 && (h = CreateThread(0, 0, serve, 0, 0, &tid)) != 0) {
    CloseHandle(h);
    return svc_qt_run(&a.argc, a.argv);
  }
  return (int)serve(0);
}
