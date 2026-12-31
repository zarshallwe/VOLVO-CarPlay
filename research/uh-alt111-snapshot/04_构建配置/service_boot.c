/* boot.c - autostart worker for LysviewBootUG.exe (UH-V24).
 * No log files and no USB access. The only optional control file is data\boot.off,
 * written solely when the user toggles the panel's autostart button. */
#include <ihu/ihu.h>
#include "boot_policy.h"

static wchar_t off_path[320], try_path[320];

static int exists_w(const wchar_t *p)
{
  return GetFileAttributesW(p) != 0xFFFFFFFFu;
}

static int view_alive(void)
{
  HANDLE h;
  int there;
  SetLastError(0);
  h = CreateEventW(0, 1, 0, L"LysviewUH_Alive");
  there = h && GetLastError() == 183; /* ERROR_ALREADY_EXISTS */
  if (h) CloseHandle(h);
  return there;
}

typedef struct {
  int (*open_app)(void *id, int value);
  DWORD info[4];
  volatile int result;
} arbiter_call;

static int (*activate_app)(void *, int);
static arbiter_call call_slots[64];
static int slot_used[64], next_slot;
static void *iface_buf(void) { static DWORD buf[512]; return buf; }
static DWORD call_thread(void *arg) { arbiter_call *c = (arbiter_call *)arg; c->result = c->open_app(c->info, 0); return 0; }

static int open_lysview(void)
{
  static void *(*text)(void *, const wchar_t *);
  static void *(*instance)(void);
  static void (*make)(void *);
  static int ready;
  wchar_t id[] = L"0x000000B9";
  DWORD tid = 0;
  int slot, idx, k;

  if (!ready) {
    HANDLE std = LoadLibraryW(L"NStandardLib.dll");
    HANDLE ipi = LoadLibraryW(L"IPILib.dll");
    if (!std || !ipi) return -100;
    text = (void *(*)(void *, const wchar_t *))GetProcAddressW(std, L"??0NString@@QAA@PB_W@Z");
    activate_app = (int (*)(void *, int))GetProcAddressW(ipi, L"?RequestActivateQtApplication@IPI_QtArbiter@@SA?AW4IPI_RESULT@@VNString@@H@Z");
    instance = (void *(*)(void))GetProcAddressW(ipi, L"?GetInstance@IPI_ExternalInterface@@KAPAV1@XZ");
    make = (void (*)(void *))GetProcAddressW(ipi, L"??_FIPI_ExternalInterface@@QAAXXZ");
    if (!text || !activate_app || !instance || !make) return -101;
    if (!instance()) {
      make(iface_buf());
      if (!instance()) return -102;
    }
    ready = 1;
  }

  slot = next_slot;
  for (k = 0; k < 64; k++) {
    idx = (slot + k) % 64;
    if (!slot_used[idx]) { slot = idx; break; }
  }
  slot_used[slot] = 1;
  next_slot = (slot + 1) % 64;

  arbiter_call *c = &call_slots[slot];
  memset(c, 0, sizeof *c);
  c->open_app = activate_app;
  c->result = -1;
  text(c->info, id);
  HANDLE h = CreateThread(0, 0, call_thread, c, 0, &tid);
  if (!h) { slot_used[slot] = 0; return -103; }
  if (WaitForSingleObject(h, 5000) != WAIT_OBJECT_0) {
    CloseHandle(h);
    return -104; /* its slot remains reserved: the worker may still finish */
  }
  CloseHandle(h);
  slot_used[slot] = 0;
  return c->result;
}

static void make_paths(void)
{
  wchar_t exe[260];
  int n = (int)GetModuleFileNameW(0, exe, 260), i, j, k;
  static const wchar_t offrel[] = L"data\\boot.off";
  static const wchar_t tryrel[] = L"data\\autostart-try";
  if (n <= 0) { off_path[0] = try_path[0] = 0; return; }
  i = n;
  while (i > 0 && exe[i - 1] != L'\\') i--;
  if (i > 0) i--;
  while (i > 0 && exe[i - 1] != L'\\') i--;
  for (j = 0; j < i && j < 290; j++) off_path[j] = try_path[j] = exe[j];
  for (k = 0; offrel[k] && j < 319; k++) off_path[j++] = offrel[k];
  off_path[j] = 0;
  j = i;
  for (k = 0; tryrel[k] && j < 319; k++) try_path[j++] = tryrel[k];
  try_path[j] = 0;
}

int boot_run(void)
{
  BootPolicy pol;
  int g, last_rc = -999;
  make_paths();
  /* UD's one-shot marker caused every other cold start to be skipped. Never recreate it. */
  if (try_path[0]) DeleteFileW(try_path);

  g = boot_policy_gate(GetTickCount(), off_path[0] && exists_w(off_path), view_alive());
  while (g == BOOT_ACT_WAIT) {
    Sleep(500);
    g = boot_policy_gate(GetTickCount(), off_path[0] && exists_w(off_path), view_alive());
  }
  if (g == BOOT_ACT_EXIT_OFF || g == BOOT_ACT_ALREADY) return 0;

  boot_policy_init(&pol, GetTickCount());
  for (;;) {
    unsigned int now = GetTickCount();
    int alive, wait;
    if (off_path[0] && exists_w(off_path)) break;
    alive = view_alive();
    wait = boot_policy_next(&pol, now, last_rc, alive);
    if (wait < 0) break;
    if (wait > 0 || alive) {
      Sleep((DWORD)(wait > 0 && wait < 500 ? wait : 500));
      continue;
    }
    last_rc = open_lysview();
    boot_policy_tried(&pol, GetTickCount());
    Sleep(500);
  }
  return 0;
}
