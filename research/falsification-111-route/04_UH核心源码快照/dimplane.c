/* plane.c - the live map: draws the phone's second picture on the plane that the unit's own navigation uses for the driver display.
 *
 * It has run in a car in this form (2.4.0-beta, an IHU 3.2). All of it was read in the unit's code (IHU 3.2): "surface 1" of GraphicsLib.dll is a plane of 640x480
 * on the second display output. It has two buffers, and the navigation draws into them whenever it likes. A map drawn into the same two
 * flickers, as a car has shown: every picture of the navigation brings its own map back.
 *
 * So the live map has memory of its own. The display reads the plane from two addresses, which are set when the unit starts; showing the
 * other buffer only changes which of the two is read. Here both are pointed at a buffer of ours. The navigation goes on with its own two,
 * which nobody sees meanwhile, and at the end the two addresses are put back. Nothing is flipped, so no lock of the plane is waited for.
 *
 *   open:  which addresses the car uses (GraphicsLib) -> the display must hold exactly these, or hands off -> two buffers of our own
 *   draw:  the picture into the buffer that is not shown -> both addresses to it
 *   close: the car's two addresses -> only then our memory is given back
 *
 * The addresses stay as they are when a program dies. So the file plane.own says what is ours and what was the car's for as long as it lasts:
 * the crash handler puts them back at once, and if that did not happen either, the next start does.
 * The driver is spoken to directly: GraphicsLib's own class for it ends the program when a call fails.
 *
 * Ported from Android Auto+ (GPL-3.0) for CarPlay: the source picture is CarPlay's decoded NV12 frame.
 * All on the Qt drawing thread, but for plane_check, plane_repair, plane_dare and plane_crash. */
#include "unit.h"
#include "dimbig.h"
#include "alt111.h"

enum { W = 640, H = 480, BYTES = W * H * 4 };
enum { FIRST = 0x1B6, SECOND = 0x1B7, ORDER = 0x27D, PLACE = 0xF0, OURS = 0x20 };      /* the driver's numbers: the two addresses of plane 2; the planes of the second output, four bits each */
enum { READ = (int)0x8000000Cu, WRITE = (int)0x80000008u, VERSION = 0x12090003 };
enum { OBJECT = 0x400, TAKEN_MOST = 10, TAKEN_SPAN = 60000, REST = 20 };   /* so often in a row, less than a minute apart, may the car take the display back; the largest object is known to have 0xD4 bytes; REST: a picture of the display takes 17 ms */
#define GUARD 0x5AFE0B1Du

typedef struct { u32 body[OBJECT / 4], guard[4]; } object;
typedef struct { void *base, *first; u32 first_protect, size, state, protect, type; } region;     /* MEMORY_BASIC_INFORMATION */
typedef struct { int w, h, zero; u32 shown, back, more; } surface;

static struct {
  void (*make)(void *); void (*end)(void *);
  int (*open)(void *, int, int);
  void (*show)(void *, int);
  int (*width)(void *); int (*height)(void *);
  u32 (*front)(void *); u32 (*back)(void *);
  void *(*reserve)(int, int, surface *); int (*release)(void *);
  void (*info)(int, unsigned, surface *);
  void (*view_make)(void *); void (*view_end)(void *);
  int (*view)(void *, u32, u32, u32 *); int (*view_close)(void *);
  DWORD (*query)(const void *, region *, DWORD);
} f;

static HANDLE driver;
static object window[2] __attribute__((aligned(64)));
static int view_built[2], view_open[2];
static void *piece[2];
static u8 *mem[2];
static u32 phys[2], cars[2];                           /* ours, and the car's */
static volatile int ours;                              /* the display may be reading our memory */
static volatile int changing;                          /* between the last look at `stop` and the end of the write */
static volatile int stop;                              /* the program ends or has crashed: nothing of ours goes on the display any more in this run */
static int state;                                      /* 0 closed, 1 open, -1 it cannot be done on this unit or did not work */
static int next, uncovered;                            /* uncovered: the navigation had hidden the plane and it was shown for us */
static u32 frames, taken, slowest, last_at;
static u32 drawn_win_start, drawn_cnt;
static volatile int dim_fps;
static u32 taken_row, taken_at;                        /* how many times in a row, and when last */
static volatile int hold;                              /* the last run ended while this was starting */
static int marked, disabled;                           /* disabled: data\dim-map.off asks us not to take the plane */

/* ---- optional big-screen 3-state mode (data\dim-big.cfg; off unless enabled=1 there and no dim-big.off) ---- */
static DimBigCfg big_cfg;
static DimBigState big_state;
static int big_ready;
static volatile int big_nav_sig;
static u32 win_orig[DIMBIG_MAX_WIN];
static int win_saved[DIMBIG_MAX_WIN];

/* ---- as video.c does with the decoder: a mark on the disk while it starts, so that nothing fails again and again ---- */
static int keep(const wchar_t *w, const void *what, DWORD n)      /* 1: all of it is on the disk */
{
  DWORD put = 0;
  HANDLE h = CreateFileW(w, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL | 0x80000000u, 0);     /* FILE_FLAG_WRITE_THROUGH */
  if (h == INVALID_HANDLE_VALUE) return 0;
  int ok = WriteFile(h, what, n, &put, 0) && put == n;
  ok = FlushFileBuffers(h) && ok;
  CloseHandle(h);
  return ok;
}
static void marker(wchar_t *w) { wsprintfW(w, L"%splane.try", g_data); }
static void mark(int on)
{
  wchar_t w[320];
  if (on == marked) return;
  marked = on;
  marker(w);
  if (!on) { DeleteFileW(w); return; }
  log_sync();
  keep(w, "1", 1);
}
void plane_check(void)
{
  wchar_t w[320];
  wsprintfW(w, L"%sdim-map.off", g_data);
  if (ihu_file_exists(w)) { disabled = 1; LOG("[plane] off: dim-map.off is present"); return; }
  marker(w);
  if (!ihu_file_exists(w)) return;
  hold = marked = 1;
  LOGE("[plane] the last run ended while the live map was starting: it is left alone until \"Live\" is chosen anew");
}
void plane_dare(void) { if (hold) { mark(0); hold = 0; } }      /* the mark first: held, the map's thread does not touch it */

int plane_held(void) { return hold; }

/* ---- the display's registers ---- */
static int read_register(u32 number, u32 *value) { DWORD got = 0; return DeviceIoControl(driver, READ, &number, 4, value, 4, &got, 0) && got == 4; }
static int write_both(u32 first, u32 second)           /* in one call, with the driver's own lock around the two */
{
  u32 a[7] = { 2, FIRST, first, 0xFFFFFFFFu, SECOND, second, 0xFFFFFFFFu }, none[4];
  DWORD got = 0;
  return DeviceIoControl(driver, WRITE, a, sizeof a, none, sizeof none, &got, 0) != 0;
}
static int driver_open(void)
{
  static const wchar_t version[] = L"11.103";
  DWORD got = 0;
  if (driver) return 1;
  HANDLE h = CreateFileW(L"DTD1:", GENERIC_READ | GENERIC_WRITE, 0, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE) { LOGE("[plane] the display's driver cannot be opened, error %u", GetLastError()); return 0; }
  if (!DeviceIoControl(h, VERSION, (void *)version, sizeof version, 0, 0, &got, 0)) { LOGE("[plane] the display's driver is another version than 11.103"); CloseHandle(h); return 0; }
  driver = h;
  return 1;
}

/* read-only access for the calibration logger: shares the one open driver handle, never writes a register */
int plane_read_reg(u32 number, u32 *value)
{
  if (!value || !driver_open()) return 0;
  return read_register(number, value);
}

static int write_one_reg(u32 number, u32 value)        /* one register, with the driver's own lock, same packet layout as write_both */
{
  u32 a[4] = { 1, number, value, 0xFFFFFFFFu }, none[4];
  DWORD got = 0;
  return DeviceIoControl(driver, WRITE, a, sizeof a, none, sizeof none, &got, 0) != 0;
}

/* Original window register values are written to disk (data\plane.win) BEFORE any of them is changed, so a crash
 * or a power cut never leaves our window without a note of what was there before. */
static int win_note_on_disk(void)
{
  u32 rec[1 + 2 * DIMBIG_MAX_WIN], n = 0;
  wchar_t w[320];
  for (int i = 0; i < big_cfg.win_n; i++) if (win_saved[i]) { rec[1 + 2 * n] = big_cfg.win_reg[i]; rec[2 + 2 * n] = win_orig[i]; n++; }
  rec[0] = n;
  if (!n) return 1;
  wsprintfW(w, L"%splane.win", g_data);
  return keep(w, rec, (DWORD)(sizeof(u32) * (1 + 2 * n)));
}

static void win_forget_file(void)
{
  wchar_t w[320];
  wsprintfW(w, L"%splane.win", g_data);
  if (ihu_file_exists(w)) DeleteFileW(w);
}

static int win_any_saved(void)
{
  for (int i = 0; i < big_cfg.win_n && i < DIMBIG_MAX_WIN; i++) if (win_saved[i]) return 1;
  return 0;
}

static void win_restore_regs(int keep_file)             /* put back every original value we changed */
{
  if (!win_any_saved()) return;
  if (driver || driver_open()) {
    for (int round = 0; round < 3; round++) {
      int left = 0;
      for (int i = 0; i < big_cfg.win_n && i < DIMBIG_MAX_WIN; i++) {
        if (!win_saved[i]) continue;
        u32 cur = 0;
        if (!read_register(big_cfg.win_reg[i], &cur) || cur != win_orig[i]) write_one_reg(big_cfg.win_reg[i], win_orig[i]);
        if (!read_register(big_cfg.win_reg[i], &cur) || cur != win_orig[i]) left = 1;
      }
      if (!left) break;
      Sleep(5);
    }
    for (int i = 0; i < DIMBIG_MAX_WIN; i++) if (win_saved[i]) {
      u32 cur = 0;
      if (read_register(big_cfg.win_reg[i], &cur) && cur == win_orig[i]) win_saved[i] = 0;
    }
  }
  if (!win_any_saved() && !keep_file) win_forget_file();
}

static void win_lock_keep(void)                         /* hold the big window while `ours` */
{
  if (!big_cfg.enabled || !big_cfg.win_lock || !big_cfg.win_n || !ours || !driver) return;
  int fresh_note = 0;
  for (int i = 0; i < big_cfg.win_n; i++) {
    if (!win_saved[i]) {
      u32 v = 0;
      if (read_register(big_cfg.win_reg[i], &v)) { win_orig[i] = v; win_saved[i] = 1; fresh_note = 1; }
    }
  }
  if (fresh_note && !win_note_on_disk()) {               /* no recovery note on disk -> never touch the hardware window */
    LOGE("[plane] cannot keep a recovery note for the window registers: they are left alone");
    memset(win_saved, 0, sizeof win_saved);
    return;
  }
  for (int i = 0; i < big_cfg.win_n; i++) {
    if (!win_saved[i]) continue;
    u32 cur = 0;
    if (read_register(big_cfg.win_reg[i], &cur) && cur != big_cfg.win_val[i]) {
      if (write_one_reg(big_cfg.win_reg[i], big_cfg.win_val[i])) LOGD("[plane] window register %x set to %x", big_cfg.win_reg[i], big_cfg.win_val[i]);
      else LOGE("[plane] window register %x refused", big_cfg.win_reg[i]);
    }
  }
}

/* ---- the unit's library ---- */
static int look_up(void)
{
  static int done;
  if (done) return done > 0;
  done = -1;
  HANDLE g = dll_load("GraphicsLib.dll"), core = dll_load("coredll.dll");
  if (!g || !core) return 0;
  f.make = dll_function(g, "??0NPrimarySurface@@QAA@XZ");
  f.end = dll_function(g, "??1NPrimarySurface@@UAA@XZ");
  f.open = dll_function(g, "?Open@NPrimarySurface@@QAAHHH@Z");
  f.show = dll_function(g, "?Show@NPrimarySurface@@QAAXH@Z");
  f.width = dll_function(g, "?GetWidth@NSurface@@QAAHXZ");
  f.height = dll_function(g, "?GetHeight@NSurface@@QAAHXZ");
  f.front = dll_function(g, "?GetCurrentDisplayingAddress@NSurface@@QAAKXZ");
  f.back = dll_function(g, "?GetCurrent3DRenderAddress@NSurface@@QAAKXZ");
  f.reserve = dll_function(g, "NGFX_CreatePixmapSurface");
  f.release = dll_function(g, "NGFX_DeletePixmapSurface");
  f.info = dll_function(g, "NGFX_GetSurfaceInfo");
  f.view_make = dll_function(g, "??0NUGMAccess@@QAA@XZ");
  f.view_end = dll_function(g, "??1NUGMAccess@@UAA@XZ");
  f.view = dll_function(g, "?Open@NUGMAccess@@QAAHKKPAK@Z");
  f.view_close = dll_function(g, "?Close@NUGMAccess@@QAAHXZ");
  f.query = dll_function(core, "VirtualQuery");
  if (!f.make || !f.end || !f.open || !f.show || !f.width || !f.height || !f.front || !f.back || !f.reserve || !f.release || !f.info
      || !f.view_make || !f.view_end || !f.view || !f.view_close || !f.query) return 0;
  done = 1;
  return 1;
}

static void fresh(object *o) { memset(o, 0, sizeof *o); for (int i = 0; i < 4; i++) o->guard[i] = GUARD; }
static int whole(const object *o) { for (int i = 0; i < 4; i++) if (o->guard[i] != GUARD) return 0; return 1; }
static int apart(u32 a, u32 b) { return a && b && !((a | b) & 15) && a <= 0xFFFFFFFFu - BYTES && b <= 0xFFFFFFFFu - BYTES && (a < b ? b - a : a - b) >= BYTES; }

/* the addresses that the car's own programs draw to, from the memory they share, in the order of the two registers: swapped, the navigation
 * would paint what is on show. show: the plane is put among those of the second output */
static int cars_own(u32 *a, u32 *b, int show)
{
  static object s __attribute__((aligned(64)));
  fresh(&s);
  f.make(s.body);
  int ok = f.open(s.body, 1, 0) == 1 && whole(&s) && s.body[2] == 2 && f.width(s.body) == W && f.height(s.body) == H;      /* word 2: the number of its plane */
  if (ok) {
    u32 shown = f.front(s.body);                       /* only this one: the navigation may flip before a second question */
    *a = s.body[8]; *b = s.body[9];
    ok = apart(*a, *b) && (shown == *a || shown == *b);
  }
  else LOGE("[plane] surface 1 is not as we know it: plane %u", s.body[2]);
  if (ok && show) f.show(s.body, -1);                  /* at once, without a flip */
  f.end(s.body);
  return ok;
}
static int is_ours(u32 a) { return a && (a == phys[0] || a == phys[1]); }

static int writable(const u8 *p)                       /* all of a buffer is there, and may be written */
{
  region m;
  memset(&m, 0, sizeof m);
  if (!p || ((u32)(size_t)p & 3) || !f.query(p, &m, sizeof m)) return 0;
  if (m.state != 0x1000 || (m.protect & 0x101) || !(m.protect & 0x44)) return 0;     /* committed; not closed, no guard; read and write */
  u32 at = (u32)(p - (const u8 *)m.base);
  return at < m.size && BYTES <= m.size - at;
}

/* ---- what is left behind if the program dies ---- */
static void own_file(wchar_t *w) { wsprintfW(w, L"%splane.own", g_data); }
void plane_stop(void) { stop = 1; __sync_synchronize(); }
int plane_busy(void) { return ours || changing; }
void plane_crash(void)                                 /* from the crash handler, on any thread; the others go on meanwhile */
{
  u32 a = 0, b = 0;
  plane_stop();
  for (int i = 0; i < 50 && changing; i++) Sleep(2);   /* not for ever: the crash may be in there */
  if (!ours || !driver) return;
  int known = read_register(FIRST, &a) && read_register(SECOND, &b);
  if (!known || is_ours(a) || is_ours(b)) write_both(cars[0], cars[1]);      /* `ours` stays: if the program lives on, let_go does the rest */
  win_restore_regs(1);
}
void plane_repair(void)                                /* at the start, once Qt is up */
{
  wchar_t w[320], tries[320];
  DWORD n = 0;
  u32 a, b, now[2], *was;
  own_file(w);
  if (!ihu_file_exists(w)) return;
  /* a repair that ends the program must not do so at every start */
  wsprintfW(tries, L"%splane.fix", g_data);
  u8 *t = ihu_file_exists(tries) ? ihu_read_file(tries, &n) : 0, count = t && n ? t[0] : 0;
  if (t) ihu_free(t);
  if (count >= 2) {
    LOGE("[plane] putting the car's map back has ended the program twice: it is left alone. A restart of the unit does it");
    DeleteFileW(w); DeleteFileW(tries);
    return;
  }
  count++;
  keep(tries, &count, 1);
  n = 0;
  was = ihu_read_file(w, &n);
  int done = was && n != 8;                            /* shorter: the run ended before anything was changed */
  if (was && !done && look_up() && driver_open() && cars_own(&a, &b, 0) && read_register(FIRST, &now[0]) && read_register(SECOND, &now[1])) {
    int left = (now[0] == was[0] || now[0] == was[1]) && (now[1] == was[0] || now[1] == was[1]) && !(now[0] == a && now[1] == b);
    done = !left || write_both(a, b);
    if (left) LOGE("[plane] the last run ended with its map on the driver display: the car's own is put back: %s", done ? "done" : "refused");
    else LOG("[plane] the last run ended with its map on the driver display; the car has its own back already");
  } else if (!done) LOGE("[plane] the last run ended with its map on the driver display, and it cannot be looked at: again at the next start");
  if (was) ihu_free(was);
  if (done) DeleteFileW(w);
  DeleteFileW(tries);
  /* window register values from an interrupted run are kept in their own file with (register, original) pairs,
   * so they are put back even if dim-big.cfg has since been removed */
  {
    wchar_t ww[320], tw[320];
    wsprintfW(ww, L"%splane.win", g_data);
    if (ihu_file_exists(ww)) {
      DWORD rsz = 0, tsz = 0;
      u32 *rec = ihu_read_file(ww, &rsz);
      wsprintfW(tw, L"%splane.wfix", g_data);
      u8 *tb = ihu_file_exists(tw) ? ihu_read_file(tw, &tsz) : 0, tc = (tb && tsz) ? tb[0] : 0;
      if (tb) ihu_free(tb);
      if (tc >= 2) {
        LOGE("[plane] window restore file failed twice: left for a unit restart to reset");
        if (rec) ihu_free(rec);
        DeleteFileW(ww); DeleteFileW(tw);
        return;
      }
      tc++; keep(tw, &tc, 1);
      u32 cnt = rec ? rec[0] : 0;
      int okall = rec && cnt <= DIMBIG_MAX_WIN && rsz == sizeof(u32) * (1 + 2 * cnt) && driver_open();
      if (okall) {
        for (u32 i = 0; i < cnt; i++) {
          u32 reg = rec[1 + 2 * i], val = rec[2 + 2 * i];
          if (reg < 0x100u || reg > 0xFFFu || reg == FIRST || reg == SECOND || reg == ORDER) { okall = 0; break; }
          if (!write_one_reg(reg, val)) okall = 0;
        }
      }
      if (okall) LOG("[plane] last run's window registers restored from %u saved notes", cnt);
      else LOGE("[plane] last run's window registers could not all be put back; a unit restart also resets them");
      if (rec) ihu_free(rec);
      DeleteFileW(ww);                               /* removed either way: never loop on a bad or refused record */
      DeleteFileW(tw);
    }
  }
}

/* ---- */
static void let_go(void)                               /* the car's addresses first, our memory after that. Refused: all stays, `ours` too, and plane_close or plane_forget tries again */
{
  wchar_t w[320];
  if (ours) {
    u32 a = 0, b = 0;
    int known = read_register(FIRST, &a) && read_register(SECOND, &b);
    if (!known || is_ours(a) || is_ours(b)) {          /* another's addresses are not touched */
      if (cars_own(&a, &b, 0)) { cars[0] = a; cars[1] = b; }
      surface s;
      memset(&s, 0, sizeof s);
      if (uncovered) f.info(0, 1, &s);                 /* the navigation had nothing to show: no old map of its own comes back */
      if (uncovered && s.w == W && s.h == H && writable((u8 *)(size_t)s.shown) && writable((u8 *)(size_t)s.back)) { memset((void *)(size_t)s.shown, 0, BYTES); memset((void *)(size_t)s.back, 0, BYTES); }
      if (!write_both(cars[0], cars[1])) { LOGE("[plane] the car's addresses cannot be put back"); return; }
      win_restore_regs(0);                          /* then put the original window rectangle back too */
    }
    Sleep(3 * REST);                                   /* the display still reads the old one until its next picture */
    own_file(w);
    DeleteFileW(w);
    ours = 0;                                          /* last: map_end waits for it */
  }
  for (int i = 1; i >= 0; i--) {
    if (view_open[i]) f.view_close(window[i].body);
    if (view_built[i]) f.view_end(window[i].body);
    if (piece[i]) f.release(piece[i]);
    view_open[i] = view_built[i] = 0; piece[i] = 0; mem[i] = 0; phys[i] = 0;
  }
  uncovered = 0;
}

/* The plane is in a fixed table, so a unit with the 8-inch display has it too, where nobody would see it. The unit's own navigation draws its
 * map there only if this says 2, or nothing at all: APS_SystemSetting is made and asked as the night setting is in car.c. */
static int other_display(void)
{
  static u32 setting[64];                              /* an APS_SystemSetting has 108 bytes */
  HANDLE as = dll_load("AppSettingLib.dll");
  void *(*make)(void *) = dll_function(as, "??0APS_SystemSetting@@QAA@XZ");
  unsigned char (*kind)(void *) = dll_function(as, "?GetCombinedInstrument@APS_SharedMemoryCarConfigGetter@@QAAEXZ");
  void (*drop)(void *) = dll_function(as, "??1APS_SystemSetting@@UAA@XZ");
  static int silent;                                   /* the unit did not say it in 3 s once: no second wait in this run */
  if (!make || !kind || !drop) return 0;
  make(setting);
  int k = kind(setting) & 0xFF;
  if (!k && silent) { drop(setting); return 0; }
  if (!k) mark(0);                                     /* the app may be closed meanwhile: that is no crash */
  for (int i = 0; !k && i < 300 && !stop; i++) { Sleep(10); k = kind(setting) & 0xFF; }      /* not known yet: the navigation asks for 3 s too, then takes it for 2 */
  drop(setting);
  if (stop) return 0;
  if (!k) silent = 1;
  mark(1);
  LOG("[plane] the unit says its driver display is of kind %d", k);
  return k && k != 2;
}

static int refuse(const char *why, u32 a, u32 b) { LOGE("[plane] %s (%x, %x)", why, a, b); let_go(); return 0; }

static int open_it(void)
{
  u32 a = 0, b = 0;
  wchar_t w[320];
  if (!look_up()) return 0;
  mark(1);
  if (other_display()) { LOGE("[plane] only the 12.3-inch driver display (kind 2) shows a map"); return 0; }
  if (stop || !driver_open()) return 0;
  if (!cars_own(&cars[0], &cars[1], 0)) return refuse("that is not the driver display's plane as we know it", cars[0], cars[1]);
  /* the one check that the numbers of the registers are right: they hold what the car's library says. Anything else: hands off */
  if (!read_register(FIRST, &a) || !read_register(SECOND, &b) || a != cars[0] || b != cars[1]) return refuse("the display reads other addresses than the car's", a, b);
  LOG("[plane] the car's buffers are %x and %x", a, b);
  for (int i = 0; i < 2; i++) {
    surface s;
    u32 at = 0;
    memset(&s, 0, sizeof s);
    piece[i] = f.reserve(W, H, &s);
    if (!piece[i]) return refuse("no video memory for a buffer", (u32)i, 0);
    phys[i] = f.back(piece[i]);
    fresh(&window[i]);
    f.view_make(window[i].body); view_built[i] = 1;
    view_open[i] = f.view(window[i].body, phys[i], BYTES, &at) == 1;
    if (!whole(&window[i])) return refuse("the memory object is larger than expected", (u32)i, 0);
    if (!view_open[i] || !writable((u8 *)(size_t)at)) return refuse("a buffer is not all there", phys[i], at);
    mem[i] = (u8 *)(size_t)at;
  }
  if (!apart(phys[0], phys[1]) || !apart(phys[0], a) || !apart(phys[0], b) || !apart(phys[1], a) || !apart(phys[1], b)) return refuse("our memory is not our own", phys[0], phys[1]);
  LOG("[plane] ours are %x and %x", phys[0], phys[1]);
  own_file(w);
  if (!keep(w, phys, sizeof phys)) { DeleteFileW(w); return refuse("no note of it can be kept on the disk", 0, 0); }
  frames = taken = slowest = taken_row = 0; next = 0; last_at = GetTickCount() - REST;
  return 1;
}

/* ---- the picture: the whole CarPlay frame scaled proportionally into the central ~340 x 300 area that the
 * two DIM gauges actually leave visible. Everything stays in frame: car marker, route, traffic lights and the
 * next-turn card. Black borders fill the rest of the 640 x 480 plane. ---- */
enum { VIEW_W = 340, VIEW_H = 300 };                  /* measured on the 12.3-inch DIM photographs */
static int clamp8(int v) { return v < 0 ? 0 : v > 255 ? 255 : v; }

static void blit_scaled(u8 *to, const u8 *y, const u8 *uv, int w, int h, int sx0, int sy0, int sw, int sh, int dw, int dh, int dx0, int dy0)
{
  static u32 line[W] __attribute__((aligned(64)));     /* the memory is slow to write in small pieces */
  u32 mapx[W];
  u32 xstep = dw > 1 ? (((u32)sw - 1u) << 16) / (u32)(dw - 1) : 0;
  u32 ystep = dh > 1 ? (((u32)sh - 1u) << 16) / (u32)(dh - 1) : 0;
  for (int dx = 0; dx < dw; dx++) mapx[dx] = (u32)dx * xstep;
  for (int r = 0; r < H; r++, to += W * 4) {
    for (int x = 0; x < W; x++) line[x] = 0xFF000000u;       /* opaque black around the fitted picture */
    int dy = r - dy0;
    if (dy >= 0 && dy < dh) {
      u32 syf = (u32)dy * ystep;
      int sy = sy0 + (int)(syf >> 16), fy = (int)(syf & 0xFFFF);
      int sy1 = sy + 1 < sy0 + sh && sy + 1 < h ? sy + 1 : sy;
      if (sy < 0) sy = 0; if (sy >= h) sy = h - 1; if (sy1 < 0) sy1 = 0; if (sy1 >= h) sy1 = h - 1;
      const u8 *yp0 = y + sy * w, *yp1 = y + sy1 * w;
      const u8 *up0 = uv + (sy >> 1) * w, *up1 = uv + ((sy1 >> 1)) * w;   /* interleaved U,V pairs, stride w */
      u32 *dst = line + dx0;
      for (int dx = 0; dx < dw && dx0 + dx < W; dx++) {
        u32 xx = mapx[dx];
        int sxl = (int)(xx >> 16), fx = (int)(xx & 0xFFFF);
        int sx = sx0 + sxl, sx1 = (sxl + 1 < sw && sx + 1 < w) ? sx + 1 : sx;
        if (sx < 0) sx = 0; if (sx >= w) sx = w - 1; if (sx1 < 0) sx1 = 0; if (sx1 >= w) sx1 = w - 1;
        u32 top = (u32)yp0[sx] * (65536u - (u32)fx) + (u32)yp0[sx1] * (u32)fx;
        u32 bot = (u32)yp1[sx] * (65536u - (u32)fx) + (u32)yp1[sx1] * (u32)fx;
        int yy = (int)(((u64)top * (65536u - (u32)fy) + (u64)bot * (u32)fy) >> 32);
        const u8 *uvp = (fy >= 32768 ? up1 : up0) + (sx & ~1);
        int u = (int)uvp[0] - 128, v = (int)uvp[1] - 128;
        int l = 298 * (yy - 16) + 128;
        int b = clamp8((l + 516 * u) >> 8), g = clamp8((l - 100 * u - 208 * v) >> 8), rr = clamp8((l + 409 * v) >> 8);
        dst[dx] = (u32)b | (u32)g << 8 | (u32)rr << 16 | 0xFF000000u;
      }
    }
    copy_fast(to, line, sizeof line);
  }
}

/* 0.2.1's small picture in the middle of the 640 x 480 plane: identical output to the released version */
static void paint(u8 *to, const u8 *y, const u8 *uv, int w, int h)
{
  u32 uw = (u32)w, uh = (u32)h;
  int dw = VIEW_W, dh = (int)(uh * (u32)VIEW_W / uw);
  if (dh > VIEW_H) { dh = VIEW_H; dw = (int)(uw * (u32)VIEW_H / uh); }
  if (dw < 1) dw = 1;
  if (dh < 1) dh = 1;
  blit_scaled(to, y, uv, w, h, 0, 0, w, h, dw, dh, (W - dw) / 2, (H - dh) / 2);
}

/* big-screen picture: drawn inside (safe_x, safe_y, safe_w, safe_h) of the 640 x 480 plane (default 0,0,640,480).
 * Source crop aspect always matches the target rect aspect, so a custom safe rect never stretches the map.
 * In media_mode 2 (IMG_4878 coexist), MEDIA uses the cruise map crop: map stays big on plane 2 and the car's
 * own bottom media bar shows the song title. */
static void paint_big(u8 *to, const u8 *y, const u8 *uv, int w, int h, int mode)
{
  int map_mode = (mode == DIMBIG_MEDIA && big_cfg.media_mode == 2) ? DIMBIG_CRUISE : mode;
  int want_y0 = map_mode == DIMBIG_NAV ? big_cfg.nav_y0 : map_mode == DIMBIG_MEDIA ? big_cfg.media_y0 : big_cfg.cruise_y0;
  int want_h = map_mode == DIMBIG_MEDIA ? big_cfg.media_crop_h : big_cfg.crop_h, sy0 = 0, sh = 0, sw = 0;
  int dx = big_cfg.safe_x, dy = big_cfg.safe_y, dw = big_cfg.safe_w, dh = big_cfg.safe_h;
  if (dx < 0 || dy < 0 || dw < 40 || dh < 40 || dx + dw > W || dy + dh > H) { dx = 0; dy = 0; dw = W; dh = H; }
  dimbig_crop_rect(w, h, want_y0, want_h, dw, dh, &sy0, &sh, &sw);
  blit_scaled(to, y, uv, w, h, 0, sy0, sw, sh, dw, dh, dx, dy);
}

/* Read-only driver display view from AppSettingLib.dll (same APS_UserDataSetting lifetime as AA+'s car.c).
 * Returns 2 for the Map background (where the car maps plane 2 into its native BIG window), or another view number,
 * or -1 when AppSettingLib is unavailable. Cached for 1 s so the probe and the beat never construct it in a tight loop. */
int dim_current_view(void)
{
  static u32 setting[64];                                /* an APS_UserDataSetting is ~100 bytes; 256 is safe */
  HANDLE as = LoadLibraryW(L"AppSettingLib.dll");
  if (!as) return -1;
  void *(*make)(void *) = (void *(*)(void *))GetProcAddressW(as, L"??0APS_UserDataSetting@@QAA@XZ");
  int (*view_of)(void *) = (int (*)(void *))GetProcAddressW(as, L"?GetDriverDisplayBackGroundSettings@APS_UserDataSetting@@QAAEXZ");
  void (*drop)(void *) = (void (*)(void *))GetProcAddressW(as, L"??1APS_UserDataSetting@@UAA@XZ");
  if (!make || !view_of || !drop) return -1;
  make(setting);
  int v = view_of(setting) & 0xFF;
  drop(setting);
  return v;
}

/* ---- big-screen 3-state policy (called from Qt's timer, same thread as drawing) ---- */
static int big_media_sig(void)
{
  if (big_cfg.media_force >= 0) return big_cfg.media_force ? 1 : 0;
  wchar_t m[320];
  wsprintfW(m, L"%sdim-playing", g_data);
  return ihu_file_exists(m) ? 1 : 0;
}

static int big_off_live;                                /* live kill-switch: refreshed every 200 ms from data\dim-big.off */
static u32 big_cfg_hash = 0xFFFFFFFFu;
static u32 last_cfg_check;

static u32 big_cfg_file_hash(void)
{
  wchar_t path[320]; DWORD n = 0;
  wsprintfW(path, L"%sdim-big.cfg", g_data);
  char *t = ihu_read_file(path, &n);
  u32 h = 2166136261u;
  if (!t) return 0;
  for (DWORD i = 0; i < n; i++) { h ^= (u8)t[i]; h *= 16777619u; }
  ihu_free(t);
  return h ? h : 1;
}

static void load_big_cfg(void)
{
  wchar_t off[320], path[320];
  dimbig_defaults(&big_cfg);
  dimbig_state_init(&big_state);
  wsprintfW(off, L"%sdim-big.off", g_data);
  big_off_live = ihu_file_exists(off) ? 1 : 0;
  wsprintfW(path, L"%sdim-big.cfg", g_data);
  if (ihu_file_exists(path)) {
    DWORD n = 0;
    char *t = ihu_read_file(path, &n);
    if (t) {
      dimbig_parse_cfg(&big_cfg, t, (u32)n);
      int has_rev = 0;
      for (DWORD i = 0; i + 7 <= n; i++) if (!memcmp(t + i, "cfg_rev", 7)) { has_rev = 1; break; }
      if (!has_rev) {
        big_cfg.cruise_y0 = 32; big_cfg.nav_y0 = 32; big_cfg.crop_h = 561;
        LOG("[plane] UD-V20 migrated pre-UD dim-big.cfg crop to 32/32/561 so the top turn card is not cut; other settings kept");
      }
      ihu_free(t);
    }
  }
  big_cfg_hash = big_cfg_file_hash();
  big_ready = 1;
  LOG("[plane] big screen cfg: enabled=%d off=%d win_lock=%d win_n=%d cruise_y0=%d nav_y0=%d media_mode=%d nav_auto=%d dash_filter=%d",
      big_cfg.enabled, big_off_live, big_cfg.win_lock, big_cfg.win_n, big_cfg.cruise_y0, big_cfg.nav_y0, big_cfg.media_mode, big_cfg.nav_auto, big_cfg.dash_filter);
}


enum { RECENT_MAX_W = 768, RECENT_MAX_H = 1088 };
static u8 recent_y[RECENT_MAX_W * RECENT_MAX_H];
static u8 recent_uv[RECENT_MAX_W * RECENT_MAX_H / 2];
static int recent_w, recent_h, recent_valid;
static u32 recent_at;

int plane_is_drawing(void) { return state == 1 && ours; }

static volatile int pending_preset = -1;
static volatile int user_paused_dim;

int plane_big_preset(void)
{
  if (pending_preset >= 0) return pending_preset;
  if (!big_ready) load_big_cfg();
  for (int p = 0; p < 3; p++) {
    int cy = 32, ny = 32, ch = 561;
    dimbig_preset_values(p, &cy, &ny, &ch);
    if (big_cfg.cruise_y0 == cy && big_cfg.nav_y0 == ny && big_cfg.crop_h == ch) return p;
  }
  return -1;
}

/* Runs ONLY on the DIM worker thread (never on Qt's thread: FlashFileBuffers disk write stays off UI). */
static int apply_preset_in_worker(int preset)
{
  int cy = 32, ny = 32, ch = 561;
  dimbig_preset_values(preset, &cy, &ny, &ch);
  big_cfg.cruise_y0 = cy; big_cfg.nav_y0 = ny; big_cfg.crop_h = ch;
  char winbuf[256]; int wp = 0; winbuf[0] = 0;
  for (int i = 0; i < big_cfg.win_n && i < DIMBIG_MAX_WIN; i++) {
    int k = fmt(winbuf + wp, (int)sizeof(winbuf) - wp, "%s0x%x:0x%x", wp ? ", " : "", big_cfg.win_reg[i], big_cfg.win_val[i]);
    if (k > 0) wp += k;
  }
  char text[768];
  int n = fmt(text, (int)sizeof text,
      "cfg_rev=2\nenabled=%d\nwin_lock=%d\nwin=%s\ncruise_y0=%d\nnav_y0=%d\ncrop_h=%d\nmedia_mode=%d\nmedia_y0=%d\nmedia_crop_h=%d\n"
      "safe_x=%d\nsafe_y=%d\nsafe_w=%d\nsafe_h=%d\nnav_auto=%d\ndash_filter=%d\n",
      big_cfg.enabled, big_cfg.win_lock, winbuf, big_cfg.cruise_y0, big_cfg.nav_y0, big_cfg.crop_h,
      big_cfg.media_mode, big_cfg.media_y0, big_cfg.media_crop_h,
      big_cfg.safe_x, big_cfg.safe_y, big_cfg.safe_w, big_cfg.safe_h, big_cfg.nav_auto, big_cfg.dash_filter);
  if (n <= 0 || n >= (int)sizeof text) return -1;
  wchar_t path[320];
  wsprintfW(path, L"%sdim-big.cfg", g_data);
  if (!keep(path, text, (DWORD)n)) {
    LOG("[plane] UD-V20 preset %d applied in memory, but saving dim-big.cfg failed", preset);
    return -2;
  }
  big_cfg_hash = big_cfg_file_hash();
  LOG("[plane] UD-V20 crop preset %d applied and saved (cruise_y0=%d nav_y0=%d crop_h=%d)", preset, cy, ny, ch);
  if (state != 0 && recent_valid && carplay_live == LIVE_YES && !user_paused_dim) plane_draw(recent_y, recent_uv, recent_w, recent_h);
  return preset;
}

int dimbig_apply_preset(int preset)
{
  if (preset < 0 || preset > 2) return -1;
  if (!big_ready) load_big_cfg();
  pending_preset = preset;                              /* DIM worker thread applies config, file and redraw within ~50 ms */
  LOG("[plane] UD-V20 crop preset %d queued for DIM worker", preset);
  return preset;
}

int dim_try_set_map_view(void)
{
  /* Only called by explicit user tap. Never scans memory or exports: asks AppSettingLib by exact names, and reports
   * whether the write call itself was issued; the caller re-reads GetDriverDisplayBackGroundSettings 1 s later to verify. */
  static u32 setting[64];
  if (dim_current_view() == 2) { LOG("[plane] Map background view already active (view=2)"); return 1; }
  HANDLE as = LoadLibraryW(L"AppSettingLib.dll");
  if (!as) { LOG("[plane] AppSettingLib.dll unavailable; cannot set Map view"); return -1; }
  void *(*make)(void *) = (void *(*)(void *))GetProcAddressW(as, L"??0APS_UserDataSetting@@QAA@XZ");
  int (*setv)(void *, unsigned char) = (int (*)(void *, unsigned char))GetProcAddressW(as, L"?SetDriverDisplayBackGroundSettings@APS_UserDataSetting@@QAA_NE@Z");
  void (*drop)(void *) = (void (*)(void *))GetProcAddressW(as, L"??1APS_UserDataSetting@@UAA@XZ");
  if (!make || !setv || !drop) {
    LOG("[plane] SetDriverDisplayBackGroundSettings symbol not exported on this unit; nothing written");
    return -2;
  }
  memset(setting, 0, sizeof setting);
  make(setting);
  int ok = setv(setting, 2);
  drop(setting);
  LOG("[plane] UD-V20 user tapped Map view: SetDriverDisplayBackGroundSettings(2) returned %d", ok);
  return ok ? 0 : -3;
}


int plane_big_on(void) { if (!big_ready) load_big_cfg(); return big_cfg.enabled && !big_off_live; }
int plane_big_mode(void) { return big_state.mode; }

static int big_nav_value(void)
{
  if (big_cfg.nav_force >= 0) return big_cfg.nav_force ? 1 : 0;
  return big_cfg.nav_auto ? big_nav_sig : 0;
}

/* latest decoded CarPlay NV12 frame, kept so a state change (or yield release) never has to wait for a fresh video frame */
static void cache_recent(const u8 *y, const u8 *uv, int w, int h)
{
  if (y != recent_y) memcpy(recent_y, y, (u32)(w * h));
  if (uv != recent_uv) memcpy(recent_uv, uv, (u32)(w * (h / 2)));
  recent_w = w; recent_h = h; recent_valid = 1; recent_at = GetTickCount();
}

/* called every 200 ms from the Qt timer: advances the 3-state policy even when the CarPlay picture is still */
void plane_user_pause(int on)
{
  user_paused_dim = on ? 1 : 0;                         /* worker observes the flag; Qt thread never touches plane hardware */
}
int plane_user_paused(void) { return user_paused_dim; }

static void dim_plane_tick(void)
{
  static u32 live_lost_since;
  wchar_t offw[320];
  u32 now = GetTickCount();
  if (!big_ready) load_big_cfg();
  int pp = pending_preset;
  if (pp >= 0) { pending_preset = -1; apply_preset_in_worker(pp); }
  if (user_paused_dim) { if (state != 0 || ours) plane_close(); return; }
  if (now - last_cfg_check >= 2000) {                    /* hot-reload dim-big.cfg edits without restarting the head unit */
    last_cfg_check = now;
    u32 h = big_cfg_file_hash();
    if (h != big_cfg_hash) {
      if (win_any_saved()) win_restore_regs(0);          /* release any old window registers before applying new ones */
      memset(win_saved, 0, sizeof win_saved);
      win_forget_file();
      LOG("[plane] dim-big.cfg changed on disk: reloading live");
      load_big_cfg();
    }
  }
  int was_off = big_off_live;
  wsprintfW(offw, L"%sdim-big.off", g_data);
  big_off_live = ihu_file_exists(offw) ? 1 : 0;
  if (big_off_live) {
    if (!was_off) LOG("[plane] dim-big.off: big screen switched off live, 0.2.1 picture only");
    if (win_any_saved()) win_restore_regs(0);            /* put the car's own window back and stop touching it */
    dimbig_state_init(&big_state);
    return;
  }
  if (carplay_live != LIVE_YES) {
    /* UD: brief stream status dips never drop the map on the dashboard. Unplugged phone hands plane 2 back
     * at once; a phone that is still linked keeps the last good map for 1000 ms before native fallback. */
    if (carplay_link != LINK_PHONE) {
      live_lost_since = 0;
      if (state != 0 || ours) { LOG("[plane] iPhone link gone: handing plane 2 back to native display"); plane_close(); plane_forget(); }
      if (win_any_saved()) win_restore_regs(0);
      recent_valid = 0;
      if (big_state.init || big_state.mode != DIMBIG_CRUISE) dimbig_state_init(&big_state);
      return;
    }
    if (!live_lost_since) live_lost_since = now ? now : 1;
    if (now - live_lost_since < 1000u) return;
    live_lost_since = 0;
    if (state != 0 || ours) { LOG("[plane] CarPlay not live for >1s (live=%d): handing plane 2 back to native display", (int)carplay_live); plane_close(); plane_forget(); }
    if (win_any_saved()) win_restore_regs(0);
    recent_valid = 0;
    if (big_state.init || big_state.mode != DIMBIG_CRUISE) dimbig_state_init(&big_state);
    return;
  }
  live_lost_since = 0;
  if (!plane_big_on()) return;
  if (was_off) { LOG("[plane] dim-big.off removed: big screen policy active again"); dimbig_state_init(&big_state); }
  int prev = big_state.mode;
  int media_sig = big_media_sig();
  int mode = dimbig_step_cfg(&big_state, big_nav_value(), media_sig, now, &big_cfg);
  if (mode != prev) LOG("[plane] big screen state %d -> %d (nav sig %d, media sig %d, view %d)", prev, mode, big_nav_value(), media_sig, dim_current_view());
  if (mode == DIMBIG_MEDIA && big_cfg.media_mode == 1) {
    /* MEDIA yield mode: give plane 2 and the window back to the car's own media page (e.g. non-Map cluster view).
     * Never call NGFX_Hide here; plane_close restores buffers, original window registers and address pointers. */
    if (state != 0 || ours) plane_close();
    return;
  }
  /* NAV / CRUISE / non-yielding MEDIA: make sure we hold the plane, redrawing the latest known frame right away
   * so a still music screen or a return from yield never shows an uninitialised buffer or stays on an old map. */
  if (state < 0) { if (!ours) state = 0; else plane_close(); }
  if (state == 0 && recent_valid && now - recent_at < 10000u) {
    plane_draw(recent_y, recent_uv, recent_w, recent_h);
  } else if (mode != prev && state == 1 && recent_valid) {
    plane_draw(recent_y, recent_uv, recent_w, recent_h);     /* redraw at once with the new mode's crop, even on a still frame */
  }
  if (ours) win_lock_keep();
  /* Read-only Map-view reminder: without the cluster's own Map application active, plane 2 is drawn but the
   * car HMI keeps the small window between the dials. Never writes AppSettingLib settings blindly. */
  static u32 last_view_hint;
  if (now - last_view_hint >= 10000u) {
    last_view_hint = now;
    int v = dim_current_view();
    if (v >= 0 && v != 2)
      LOG("[plane] driver display view=%d (not Map view 2): plane 2 picture is ready, for the BIG window between the dials set the cluster background application to Map in the car menu (or start stock map guidance).", v);
  }
}

static int give_up(const char *why, u32 a, u32 b)
{
  LOGE("[plane] after %u frames: %s (%x, %x). The still map instead", frames, why, a, b);
  let_go(); mark(0); state = -1;
  return 0;
}

int plane_draw(const u8 *y, const u8 *uv, int w, int h)     /* 0: it does not work, now and until plane_forget */
{
  u32 a = 0, b = 0, order = 0, t = GetTickCount();
  if (disabled || hold) return 0;
  if (user_paused_dim) return 1;                       /* left to the default screen by gesture: never take DIM back */
  if (stop) return ours ? give_up("the program ends, or something in it has crashed", 0, 0) : 0;
  if (!y || !uv || w < 160 || h < 120 || w > RECENT_MAX_W || h > RECENT_MAX_H) return 0;
  if (state < 0) return 0;
  int big_on = plane_big_on();
  int held_dash = 0;
  if (big_on && big_cfg.dash_filter) {
    int music_intended = (big_state.init && big_state.mode == DIMBIG_MEDIA && big_cfg.media_mode == 0);
    if (!music_intended && dimbig_is_dash_page(y, uv, w, h) && !dimbig_looks_nav(y, uv, w, h)) {
      if (recent_valid && t - recent_at < 15000u) {
        /* Hold the last genuine map for up to 15 s without refreshing its age; never redraw the card page. */
        y = recent_y; uv = recent_uv; w = recent_w; h = recent_h; held_dash = 1;
        static u32 last_hold_log;
        if (t - last_hold_log >= 3000u) { last_hold_log = t; LOG("[plane] CarPlay dashboard page held off DIM: keeping last good map"); }
      } else {
        /* Cold start on the split Dashboard: release plane 2 to the car's clean native view until a real map arrives. */
        if (state != 0 || ours) { plane_close(); plane_forget(); }
        static u32 last_wait_log;
        if (t - last_wait_log >= 4000u) { last_wait_log = t; LOG("[plane] CarPlay dashboard held off DIM: waiting for map frame"); }
        return 1;
      }
    }
  }
  if (!held_dash) cache_recent(y, uv, w, h);
  if (big_on) {
    big_nav_sig = dimbig_looks_nav(y, uv, w, h);
    if (!big_state.init) dimbig_step_cfg(&big_state, big_nav_value(), big_media_sig(), t, &big_cfg);
    if (big_state.mode == DIMBIG_MEDIA && big_cfg.media_mode == 1) {
      if (state != 0 || ours) plane_close();
      return 1;                                      /* yielding to car media: a late frame must not steal plane 2 back */
    }
  }
  if (!state) {
    state = open_it() ? 1 : -1;
    if (state < 0) { mark(0); LOGE("[plane] no live map: the still one instead"); return 0; }
    t = GetTickCount();
  }
  if (frames && t - last_at < REST) Sleep(REST - (t - last_at));      /* the other buffer may be on the display still */
  if (big_on) paint_big(mem[next], y, uv, w, h, big_state.mode);
  else paint(mem[next], y, uv, w, h);
  /* only now, so that next to nothing can happen between this look and the change */
  if (!read_register(FIRST, &a) || !read_register(SECOND, &b) || !read_register(ORDER, &order)) return give_up("the display's driver does not answer", GetLastError(), 0);
  if (ours && !(is_ours(a) && is_ours(b))) {           /* the unit has set up its display anew, or another program does what we do */
    u32 now[2] = { 0, 0 };
    if (!cars_own(&now[0], &now[1], 0) || a != now[0] || b != now[1]) return give_up("another program has the driver display", a, b);
    if (t - taken_at >= TAKEN_SPAN) taken_row = 0;     /* now and then on a long drive is not "again and again" */
    taken_at = t; taken++;
    if (++taken_row > TAKEN_MOST) return give_up("the car takes the driver display back again and again", a, b);
    cars[0] = a; cars[1] = b;
    LOG("[plane] the car has set its own addresses again, %x and %x: ours once more", a, b);
  }
  if (!ours && (a != cars[0] || b != cars[1])) return give_up("the display reads other addresses than the car's", a, b);
  changing = 1;
  __sync_synchronize();                                /* plane_stop writes and reads the two the other way round */
  if (stop) { changing = 0; return give_up("the program ends, or something in it has crashed", 0, 0); }
  ours = 1;                                            /* before the call: a crash inside it is put right as well */
  int put = write_both(phys[next], phys[next]);
  __sync_synchronize();
  changing = 0;
  if (!put) return give_up("the display does not take our address", phys[next], 0);
  if (big_on) win_lock_keep();
  last_at = GetTickCount();
  next ^= 1;
  if ((order & PLACE) != OURS) {                       /* the navigation hides the plane when it has nothing to draw. Only now: our picture is on it */
    if (order & PLACE) return give_up("another plane has the map's place", order, 0);
    uncovered = 1;
    if (!cars_own(&a, &b, 1)) return give_up("the plane cannot be shown", a, b);
  }
  t = last_at - t;
  if (t > slowest) slowest = t;
  if (!frames++) LOG("[plane] the first frame is given, after %u ms", t);
  if (frames == 30) mark(0);
  if (frames % 900 == 30) LOG("[plane] %u frames, taken back %u times, the slowest took %u ms", frames, taken, slowest);
  { u32 dn = GetTickCount(); if (!drawn_win_start) drawn_win_start = dn ? dn : 1; drawn_cnt++;
    if (dn - drawn_win_start >= 1000u) { dim_fps = (int)(drawn_cnt * 1000u / (dn - drawn_win_start)); drawn_cnt = 0; drawn_win_start = dn; } }
  return 1;
}

void plane_close(void)                                 /* the driver display is the navigation's again, with what it has drawn meanwhile */
{
  if (state < 0 && ours) let_go();                     /* it was refused before */
  if (state <= 0) return;
  let_go();
  mark(0);
  state = ours ? -1 : 0;
  LOG("[plane] closed after %u frames, taken back %u times", frames, taken);
}
void plane_forget(void) { if (state < 0 && !ours) state = 0; }  /* a new session may try again */

void plane_big_beat(void) { if (ui111_dimplane_mode() == 0) dim_plane_tick(); }

static HANDLE dim_worker_thread;
static u8 dim_src_y[RECENT_MAX_W * RECENT_MAX_H];
static u8 dim_src_uv[RECENT_MAX_W * RECENT_MAX_H / 2];
static u8 d111_y[640 * 480];
static u8 d111_uv[640 * 240];

/* Independent type=111 corridor picture on 640 x 480 plane 2 (1:1 with phone's 640 x 480 frame).
 * Measured on V90 DIM photos (SensusCarPlay plane.h verified on-car values):
 * rows [34, 414) sit in the clear corridor between the gauges and above the trip-data line;
 * rows outside [34, 414) are alpha=0 transparent (0x00000000) so factory gauges and trip bar show through.
 * Horizontal columns 88..552 carry the phone's safeArea (advertised safeArea x=88,w=464; y=42,h=370 -> 42..412 inside [34,414)).
 * Phone 111 stream is full-range BT.601 (verified in SensusCarPlay paint.h/dim.h/plane.h). */
static void paint_111(u8 *to, const u8 *y, const u8 *uv, int w, int h)
{
  static u32 line[W] __attribute__((aligned(64)));
  static u8 clip[768];
  static int rv[256], gv[256], gu[256], bu[256];
  static int ready;
  if (!ready) {
    for (int k = 0; k < 768; k++) {
      clip[k] = (u8)(k < 256 ? 0 : k > 511 ? 255 : k - 256);
      if (k < 256) {
        int c = k - 128;
        rv[k] = 1436 * c / 1024; gv[k] = -731 * c / 1024;
        gu[k] = -352 * c / 1024; bu[k] = 1815 * c / 1024;
      }
    }
    ready = 1;
  }
  memset(line, 0, sizeof line);                         /* transparent everywhere by default */
  for (int r = 0; r < ALT111_TOP; r++) copy_fast(to + (size_t)r * W * 4, line, sizeof line);
  int direct = (w == W && h == H);
  for (int r = ALT111_TOP; r < ALT111_TOP + ALT111_LINES; r++) {
    u8 *dst_row = to + (size_t)r * W * 4;               /* never advance base pointer: bottom band indexes to directly */
    if (direct) {
      const u8 *yp = y + (size_t)r * W, *up = uv + (size_t)(r >> 1) * W;
      for (int x = 0; x < W; x += 2) {
        unsigned u0 = up[x], v0 = up[x + 1];              /* raw chroma 0..255 indexes tables built with c = k-128 */
        int red = rv[v0] + 256, green = gv[v0] + gu[u0] + 256, blue = bu[u0] + 256;
        int l0 = yp[x], l1 = yp[x + 1];
        line[x]     = 0xFF000000u | ((u32)clip[l0 + red] << 16) | ((u32)clip[l0 + green] << 8) | clip[l0 + blue];
        line[x + 1] = 0xFF000000u | ((u32)clip[l1 + red] << 16) | ((u32)clip[l1 + green] << 8) | clip[l1 + blue];
      }
    } else {
      int sy = ((r - ALT111_TOP) * h) / ALT111_LINES;
      if (sy < 0) sy = 0; if (sy >= h) sy = h - 1;
      const u8 *yp = y + (size_t)sy * w, *up = uv + (size_t)(sy >> 1) * w;
      for (int x = 0; x < W; x++) {
        int sx = (x * w) / W;
        if (sx < 0) sx = 0; if (sx >= w) sx = w - 1;
        int c0 = sx & ~1;
        unsigned u0 = up[c0], v0 = up[c0 + 1];            /* raw chroma 0..255 */
        int red = rv[v0] + 256, green = gv[v0] + gu[u0] + 256, blue = bu[u0] + 256, l0 = yp[sx];
        line[x] = 0xFF000000u | ((u32)clip[l0 + red] << 16) | ((u32)clip[l0 + green] << 8) | clip[l0 + blue];
      }
    }
    copy_fast(dst_row, line, sizeof line);
  }
  memset(line, 0, sizeof line);
  for (int r = ALT111_TOP + ALT111_LINES; r < H; r++) copy_fast(to + (size_t)r * W * 4, line, sizeof line);
}

static int plane_draw_111(const u8 *y, const u8 *uv, int w, int h)
{
  u32 a = 0, b = 0, order = 0, t = GetTickCount();
  static u32 last_retry_at;
  if (disabled || hold) return 0;
  if (stop) return 0;
  if (!y || !uv || w < 160 || h < 120 || w > 640 || h > 480 || (w & 1) || (h & 1)) return 0;
  if (state < 0) {
    if (ours) return 0;
    if (t - last_retry_at < 2000u) return 0;
    last_retry_at = t; plane_forget();
  }
  if (!state) {
    if (win_any_saved()) win_restore_regs(0);           /* never lock 110 big-window regs: use native plane-2 window */
    state = open_it() ? 1 : -1;
    if (state < 0) { mark(0); return 0; }
    t = GetTickCount();
  }
  if (frames && t - last_at < REST) Sleep(REST - (t - last_at));
  paint_111(mem[next], y, uv, w, h);
  if (!read_register(FIRST, &a) || !read_register(SECOND, &b) || !read_register(ORDER, &order)) return give_up("display driver silent (111)", GetLastError(), 0);
  if (ours && !(is_ours(a) && is_ours(b))) {
    u32 now[2] = { 0, 0 };
    if (!cars_own(&now[0], &now[1], 0) || a != now[0] || b != now[1]) return give_up("another program owns driver display (111)", a, b);
    if (t - taken_at >= TAKEN_SPAN) taken_row = 0;
    taken_at = t; taken++;
    if (++taken_row > TAKEN_MOST) return give_up("display taken back repeatedly (111)", a, b);
    cars[0] = a; cars[1] = b;
  }
  if (!ours && (a != cars[0] || b != cars[1])) return give_up("display registers mismatch (111)", a, b);
  changing = 1;
  __sync_synchronize();
  if (stop) { changing = 0; return 0; }
  ours = 1;
  int put = write_both(phys[next], phys[next]);
  __sync_synchronize();
  changing = 0;
  if (!put) return give_up("display rejected 111 buffer address", phys[next], 0);
  last_at = GetTickCount();
  next ^= 1;
  if ((order & PLACE) != OURS) {
    if (order & PLACE) return give_up("another plane holds map place (111)", order, 0);
    uncovered = 1;
    if (!cars_own(&a, &b, 1)) return give_up("plane 2 cannot be shown (111)", a, b);
  }
  if (win_any_saved()) win_restore_regs(0);
  t = last_at - t;
  if (t > slowest) slowest = t;
  if (!frames++) LOG("[plane] first 111 corridor frame given after %u ms", t);
  if (frames == 30) mark(0);
  { u32 dn = GetTickCount(); if (!drawn_win_start) drawn_win_start = dn ? dn : 1; drawn_cnt++;
    if (dn - drawn_win_start >= 1000u) { dim_fps = (int)(drawn_cnt * 1000u / (dn - drawn_win_start)); drawn_cnt = 0; drawn_win_start = dn; } }
  return 1;
}

static DWORD dim_plane_worker(void *unused)
{
  (void)unused;
  touch_stack(2);
  u32 last_feed = 0, last_tick = 0, last_111_pics = 0;
  if (!big_ready) load_big_cfg();
  for (;;) {
    u32 now = GetTickCount();
    if (stop) break;
    int m111 = ui111_dimplane_mode();
    if (m111 != 0) {
      /* 111 path owns plane 2 in this thread only: never run legacy 110 dim_plane_tick / win_lock_keep / dash_filter. */
      if (win_any_saved()) win_restore_regs(0);
      if (m111 == 1 && !user_paused_dim) {
        if ((int)(now - last_feed) >= 33) {
          last_feed = now;
          int w = 0, h = 0;
          if (vid2_video_copy_latest(d111_y, d111_uv, &w, &h, 640, 480)) {
            u32 pics = vid2_video_pictures;
            if (pics != last_111_pics || !state || !frames || now - last_at >= 500u) {
              last_111_pics = pics;
              plane_draw_111(d111_y, d111_uv, w, h);
            }
          }
        }
      } else {
        if (state != 0 || ours) { plane_close(); plane_forget(); }
        last_111_pics = 0;
      }
      last_tick = now;
      Sleep(8);
      continue;
    }
    if (now - last_tick >= 20u) { last_tick = now; dim_plane_tick(); }
    now = GetTickCount();
    if (!user_paused_dim && carplay_live == LIVE_YES && (int)(now - last_feed) >= 33) {
      last_feed = now;
      int w = 0, h = 0;
      if (video_copy_latest(dim_src_y, dim_src_uv, &w, &h, RECENT_MAX_W, RECENT_MAX_H)) plane_draw(dim_src_y, dim_src_uv, w, h);
    }
    Sleep(8);
  }
  LOG("[plane] UD-V20 DIM worker thread exiting cleanly");
  return 0;
}

void plane_big_worker_start(void)
{
  if (dim_worker_thread) return;
  if (!big_ready) load_big_cfg();
  dim_worker_thread = thread_start("dimmap", dim_plane_worker, 0, 128 * 1024, 246);
  LOG("[plane] UD-V20 DIM worker thread start handle=%x (single plane-2 owner, 30 fps target, Qt thread free for 60 fps)", (u32)dim_worker_thread);
}

void plane_big_worker_join(unsigned ms)
{
  if (dim_worker_thread) {
    WaitForSingleObject(dim_worker_thread, (u32)ms);
    CloseHandle(dim_worker_thread);
    dim_worker_thread = 0;
  }
}

int plane_dim_fps(void) { return dim_fps; }
int plane_crop_params(int which) { if (!big_ready) load_big_cfg(); return which == 0 ? big_cfg.cruise_y0 : which == 1 ? big_cfg.nav_y0 : big_cfg.crop_h; }
