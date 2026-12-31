/* tests/graph30_test.c - core/graph30.c on the PC, against stand-ins for the unit's filters, its COM and its display library.
 * The stand-ins do what was read out of the unit's files, and are strict about the order. So this shows that graph30.c does what it
 * should with them, not that the unit behaves like them. Built and run by tests/test_graph30.py.
 *
 * By Salru13 and KxP, for Android Auto+ (https://github.com/aaayd/SensusAndroidAutoPlus), changed for CarPlay. */
#include "../core/graph30.c"
#include "../core/ways.c"
#include <stdio.h>
#include <stdarg.h>

static int fails, checks;
static char said[1 << 16], calls[1 << 14];
static void check(const char *what, int ok) { checks++; printf("%s %s\n", ok ? "ok   " : "FAIL ", what); if (!ok) fails++; }
static void called(const char *f, ...) { va_list a; va_start(a, f); vsnprintf(calls + strlen(calls), sizeof calls - strlen(calls) - 1, f, a); va_end(a); }

/* ---- what internal.h promises ---- */
const wchar_t *g_data = L"";
void log_line(int level, const char *f, ...)
{
  char t[600]; va_list a; (void)level;
#ifdef _WIN32
  for (char *p = (char *)f; (p = strstr(p, "%S")); ) p[1] = 'l', memmove(p + 3, p + 2, strlen(p + 2) + 1), p[2] = 's';
#endif
  va_start(a, f); vsnprintf(t, sizeof t, f, a); va_end(a);
  if (strlen(said) + strlen(t) + 2 < sizeof said) { strcat(said, t); strcat(said, "\n"); }
}
static char path[1 << 14];                             /* what trace.c would be told */
static volatile int came_back;                         /* from the decoder: that is told beside what the thread that draws tells, so its place is not known */
void trace(int what) { size_t n = strlen(path); if (n + 2 < sizeof path) { if (what == PATH_BACK) { came_back++; return; } if (what == PATH_UNEVEN) return; path[n] = "cioxdsfwlLbyD"[what]; path[n + 1] = 0; } }
static size_t synced;                                 /* how much of `said` was on the disk */
void log_sync(void) { synced = strlen(said); }
int fmt(char *out, int cap, const char *f, ...) { va_list a; va_start(a, f); int n = vsnprintf(out, (size_t)cap, f, a); va_end(a); return n; }
static int blocks;
void *ihu_alloc(size_t n) { InterlockedIncrement((LONG *)&blocks); return calloc(1, n); }
void ihu_free(void *p) { InterlockedDecrement((LONG *)&blocks); free(p); }

static volatile LONG drawers;                          /* threads that draw, now */
static int no_drawer, late_drawer;                     /* it cannot be started; it begins so many ms later */
typedef struct { DWORD (*fn)(void *); void *arg; int draws; } begun;
static DWORD WINAPI thread_door(void *p)
{
  begun b = *(begun *)p;
  free(p);
  if (b.draws && late_drawer) Sleep((DWORD)late_drawer);
  DWORD r = b.fn(b.arg);
  if (b.draws) InterlockedDecrement(&drawers);
  return r;
}
HANDLE thread_start(const char *name, DWORD (*fn)(void *), void *arg, DWORD stack, int priority)
{
  DWORD id;
  begun *b = malloc(sizeof *b);
  (void)priority;
  b->fn = fn; b->arg = arg; b->draws = !strcmp(name, "drawing");
  if (b->draws && no_drawer) { free(b); return 0; }
  if (b->draws) InterlockedIncrement(&drawers);
  return CreateThread(0, stack, thread_door, b, 0, &id);
}

/* the one file: LEFT_OPEN */
static int file_there, file_word;
#define FILE_H ((HANDLE)0x7777)
HANDLE fake_create(const wchar_t *name, DWORD a, DWORD b, void *c, DWORD d, DWORD e, HANDLE f) { (void)name; (void)a; (void)b; (void)c; (void)d; (void)e; (void)f; file_there = 1; file_word = 0x55555555; return FILE_H; }
BOOL fake_write(HANDLE h, const void *p, DWORD n, DWORD *put, void *o) { (void)h; (void)o; memcpy(&file_word, p, n < 4 ? n : 4); *put = n; return 1; }
BOOL fake_delete(const wchar_t *name) { (void)name; file_there = 0; return 1; }
#undef CloseHandle
BOOL fake_close(HANDLE h) { return h == FILE_H ? 1 : CloseHandle(h); }
BOOL ihu_file_exists(LPCWSTR path) { (void)path; return file_there; }
void *ihu_read_file(LPCWSTR path, DWORD *size) { int *v = ihu_alloc(4); (void)path; *v = file_word; *size = 4; return v; }

/* ---- the display ---- */
static volatile int the_mode = 2, surfaces;
static void *d_make(void *o) { return o; }
static void d_end(void *o) { (void)o; }
/* the camera comes in the worst moments: right before our picture goes up, and right after the old mode has been put back */
static int before_up(void);
static volatile int comes_at_up, comes_at_back;
static int d_get(void *o) { (void)o; if (comes_at_up && before_up()) { comes_at_up = 0; the_mode = 7; } return the_mode; }
static int d_set(void *o, int m) { (void)o; called("set %d;", m); the_mode = m; if (comes_at_back && m == 2) { comes_at_back = 0; the_mode = 7; } return 1; }
static void *d_surface(void *o) { surfaces++; return o; }
static void d_surface_end(void *o) { (void)o; surfaces--; }
static void d_show(void *o, int x, int y, int w, int h, int a, int b, int c, int d) { (void)o; called("show %d,%d,%d,%d,%d%d%d%d;", x, y, w, h, a, b, c, d); }
static void d_hide(void *o, int how) { (void)o; called("hide %d;", how); }
static void d_disp(void *o, int n) { (void)o; called("disp %d;", n); }
static void d_init(void *o) { (void)o; called("init;"); }

/* ---- COM and the filters: every object is one of these, and every method goes through method() ---- */
enum { GRAPH = 1, DEC, REN, BAG, ENUM, DEC_IN, DEC_OUT, REN_IN, REN_MEM, DEC_MEM, BASIC, WINDOW, OUT_SAMPLE, KINDS };
typedef struct thing { void **vt; int kind, refs, at; } thing;
static thing things[KINDS];
static struct {
  int com, made, offer_w, join, only_true, silent, stubborn, second, stops, stop_hangs, slow, unsynced, leak_events, hang, runs[2], style, dest[4], shape[2], told_w, got, in_w, in_h, bad_stream, order_bad;
  int keeps_ms, steps, numbered, back, both, none_free, most_out;     /* each picture lies elsewhere; older ones after newer ones, two at once, no sample free; samples out at most */
  int read_late;                                       /* the decoder was stopped while a thread that it does not know of read its picture, or held one */
  volatile int stuck, in_renderer;                     /* the renderer does not come back; so many are in it */
  u32 address, last, first;
  void *relay, *relay_mem;
  HANDLE events, player;                               /* player: the unit's own one, which has the decoder and the renderer while this is there */
} W;
static void *p_make(void *o, u32 n) { (void)n; return o; }
static void p_end(void *o) { (void)o; }
static u32 p_stop(void *o)
{
  (void)o; called("player stop;");
  if (!W.stops && synced != strlen(said)) W.unsynced++;
  if (W.stop_hangs) Sleep(INFINITE);
  if (W.stops++) return (u32)W.second;
  if (!W.stubborn && W.player) { CloseHandle(W.player); W.player = 0; }
  return 0;
}
static u32 picture_address = 0x40000000;
static struct { thing t; u32 word, was; } sample[4];   /* the decoder's: four, as in the unit's file */
static int samples_out(void) { int n = 0; for (int i = 0; i < 4; i++) n += sample[i].t.refs != 0; return n; }
static thing *of(int kind) { things[kind].kind = kind; return &things[kind]; }
static hr query(thing *o, const guid *g, void **out)
{
  thing *t = 0;
  if (is(g, &IUNK) || (o->kind == GRAPH && is(g, &IGRAPH)) || ((o->kind == DEC || o->kind == REN) && is(g, &IFILTER)) || (o->kind >= DEC_IN && o->kind <= REN_IN && is(g, &IPIN))) t = o;
  else if (o->kind == DEC && is(g, &IBAG)) t = of(BAG);
  else if (o->kind == REN && is(g, &IBASICV)) t = of(BASIC);
  else if (o->kind == REN && is(g, &IWINDOW)) t = of(WINDOW);
  else if (o->kind == REN_IN && is(g, &IMEMIN)) t = of(REN_MEM);
  else if (o->kind == DEC_IN && is(g, &IMEMIN)) t = of(DEC_MEM);
  *out = t;
  if (!t) return E_NOIF;
  t->refs++;
  return 0;
}
enum { STEP_BYTES = 0x1000 };
static hr decode(void *given)
{
  u8 *d = 0; int n = M(given, 11)(given), key = !M(given, 7)(given), i;
  M(given, 3, u8 **)(given, &d);
  for (int at = 0; at < n; ) { u32 k = (u32)d[at] << 24 | d[at + 1] << 16 | d[at + 2] << 8 | d[at + 3]; if (!k || at + 4 + (int)k > n) { W.bad_stream++; return 0; } at += 4 + (int)k; }
  if (!W.got && (!key || (d[4] & 31) != 7)) W.order_bad++;     /* the first one must be whole, with the stream's settings in front */
  W.got++;
  if (W.runs[0] != 2 || W.runs[1] != 2) { W.order_bad++; return 0; }
  if (W.silent) return 0;
  if (W.slow) Sleep((DWORD)W.slow);
  for (;; W.none_free++, Sleep(1)) { for (i = 0; i < 4 && sample[i].t.refs; i++) ; if (i < 4) break; }
  sample[i].t.vt = things[OUT_SAMPLE].vt; sample[i].t.kind = OUT_SAMPLE; sample[i].t.at = i;
  sample[i].word = sample[i].was = picture_address + (u32)(W.steps ? W.numbered++ * STEP_BYTES : 0);
  ADD(sample[i].t.refs, 1);
  int out = samples_out(); if (out > W.most_out) W.most_out = out;
  hr r = M(W.relay_mem, 6, void *)(W.relay_mem, &sample[i].t);
  M(&sample[i].t, 2)(&sample[i].t);
  return r;
}
static int method(thing *o, int i, int a, int b, int c, int d)
{
  if (i == 0) return query(o, (const guid *)a, (void **)b);
  if (i == 1) return ADD(o->refs, 1);
  if (i == 2 && o->kind == OUT_SAMPLE && o->refs == 1 && sample[o->at].word != sample[o->at].was) W.order_bad++;     /* the address must be as it was afterwards */
  if (i == 2) return ADD(o->refs, -1);
  if ((o->kind == DEC || o->kind == REN) && (i == 5 || i == 6) && synced != strlen(said)) W.unsynced++;     /* a step is on the disk before it is taken */
  if (W.player && (o->kind == DEC || o->kind == REN) && (i == 5 || i == 6)) W.order_bad++;     /* never run beside the unit's own player */
  switch (o->kind * 100 + i) {
  case GRAPH * 100 + 3: called("add %d;", ((thing *)a)->kind); ((thing *)a)->refs++; return 0;
  case GRAPH * 100 + 4: ((thing *)a)->refs--; return 0;
  case GRAPH * 100 + 9: return 0;
  case DEC * 100 + 4: case REN * 100 + 4: if (o->kind == DEC && apart && (W.in_renderer || waiting)) W.read_late++; W.runs[o->kind - DEC] = 0; called("stop %d;", o->kind); return 0;
  case DEC * 100 + 5: case REN * 100 + 5: if (W.hang == o->kind) Sleep(INFINITE); W.runs[o->kind - DEC] = 1; called("pause %d;", o->kind); return 0;
  case DEC * 100 + 6: case REN * 100 + 6: W.runs[o->kind - DEC] = 2; called("run %d;", o->kind); return 0;
  case DEC * 100 + 10: case REN * 100 + 10: of(ENUM)->at = o->kind == DEC ? DEC_IN : REN_IN; of(ENUM)->refs++; *(void **)a = of(ENUM); return 0;
  case BAG * 100 + 4: called("mode %d;", **(int **)(b + 8)); return 0;
  case ENUM * 100 + 3: { int k = o->at; if (k != DEC_IN && k != DEC_OUT && k != REN_IN) return 1; o->at = k == DEC_IN ? DEC_OUT : 0; of(k)->refs++; *(void **)b = of(k); *(u32 *)c = 1; return 0; }
  case DEC_IN * 100 + 9: case REN_IN * 100 + 9: *(u32 *)a = 0; return 0;
  case DEC_OUT * 100 + 9: *(u32 *)a = 1; return 0;
  case DEC_IN * 100 + 4: {                               /* our pin connects to the decoder's way in */
    const media_type *t = (const media_type *)b; const video_info *v = t->p;
    if (!is(&t->sub, &H264) || v->four != 0x31637661 || (W.only_true && v->w == 960)) return (int)0x8004022A;
    W.in_w = v->w; W.in_h = v->h;
    if (W.leak_events && !W.events) W.events = CreateEventW(0, 0, 0, L"AVCDECResEvent");
    return 0; }
  case DEC_OUT * 100 + 3: {                              /* the decoder offers its picture to what it believes is the renderer */
    static media_type t; static video_info v;
    if (b && ((const video_info *)((const media_type *)b)->p)->w != W.in_w) return (int)0x8004022A;     /* its own width, or it is not its type */
    memset(&t, 0, sizeof t); memset(&v, 0, sizeof v);
    t.major = VIDS; t.sub = b ? ((const media_type *)b)->sub : NV2X; t.format = VIDEO2; t.n = sizeof v; t.p = &v; v.w = W.offer_w ? W.offer_w : W.in_w; v.h = W.in_h; v.image = (u32)(v.w * 736 * 3 / 2);
    W.relay = (void *)a;
    hr r = M(W.relay, 4, void *, const media_type *)(W.relay, o, &t);
    if (r < 0) return b || r != (hr)0x80004005 ? r : (int)0x80040207;     /* without a type E_FAIL becomes "no acceptable types" */
    r = ask(W.relay, &IMEMIN, &W.relay_mem);
    return r < 0 ? r : M(W.relay_mem, 4, void *, u32)(W.relay_mem, 0, 0); }
  case REN_MEM * 100 + 4: return 0;
  case REN_IN * 100 + 4: { const media_type *t = (const media_type *)b; const video_info *v = t->p; W.told_w = v->w; W.shape[0] = (int)v->ax; W.shape[1] = (int)v->ay;
    if (W.player) return (int)0x80004005;
    if (W.join) return W.join;
    return is(&t->sub, &NV2X) && v->four == 0x3158324E ? 0 : (int)0x8004022A; }
  case REN_IN * 100 + 5: case DEC_IN * 100 + 5: case DEC_OUT * 100 + 5: return 0;
  case BASIC * 100 + 31: if ((a | b | c | d) & 3) return (int)0x80070057; W.dest[0] = a; W.dest[1] = b; W.dest[2] = c; W.dest[3] = d; called("place %d,%d,%d,%d;", a, b, c, d); return 0;
  case WINDOW * 100 + 9: W.style = a; called("style %d;", a); return 0;
  case WINDOW * 100 + 10: *(int *)a = W.style; return 0;
  case DEC_MEM * 100 + 6: return decode((void *)a);
  case REN_MEM * 100 + 6: {
    u8 *p = 0; M((void *)a, 3, u8 **)((void *)a, &p);
    if (the_mode != 12 || W.runs[1] != 2) W.order_bad++;         /* never a picture while the plane is not ours */
    if (ADD(W.in_renderer, 1) != 1) W.both++;
    if (W.steps && *(u32 *)p < W.address) W.back++;
    if (!W.last) W.first = *(u32 *)p;
    W.address = *(u32 *)p; W.last++; if (W.keeps_ms) Sleep((u32)W.keeps_ms);
    while (W.stuck) Sleep(5);
    ADD(W.in_renderer, -1);
    return 0; }
  case OUT_SAMPLE * 100 + 3: *(void **)a = &sample[o->at].word; return 0;
  case OUT_SAMPLE * 100 + 11: return 4;
  }
  printf("FAIL  a method nobody is known to use: kind %d, number %d\n", o->kind, i); fails++;
  return E_NOTIMP;
}
#define F(i) static int f##i(thing *o, int a, int b, int c, int d) { return method(o, i, a, b, c, d); }
F(0) F(1) F(2) F(3) F(4) F(5) F(6) F(7) F(8) F(9) F(10) F(11) F(12) F(13) F(14) F(15) F(16) F(17) F(18) F(19) F(20) F(21) F(22) F(23) F(24) F(25) F(26) F(27) F(28) F(29) F(30) F(31)
static void *table[32] = { f0, f1, f2, f3, f4, f5, f6, f7, f8, f9, f10, f11, f12, f13, f14, f15, f16, f17, f18, f19, f20, f21, f22, f23, f24, f25, f26, f27, f28, f29, f30, f31 };
static hr c_init(void *a, u32 b) { (void)a; (void)b; W.com++; return 0; }
static void c_end(void) { W.com--; }
static hr c_make(const guid *c, void *a, u32 b, const guid *i, void **out)
{
  thing *t = of(is(c, &C_GRAPH) ? GRAPH : is(c, &C_DEC) ? DEC : REN);
  (void)a; (void)b; (void)i;
  if (W.com != 1) fails++;
  W.made++; t->refs++; *out = t;
  return 0;
}
static void *c_alloc(u32 n) { return malloc(n); }
static void late_error(DWORD e) { SetLastError(e); }
static BOOL late_free(HANDLE dll) { (void)dll; return 1; }
void *dll_function(HANDLE dll, const char *name) { (void)dll; return !strcmp(name, "SetLastError") ? (void *)late_error : !strcmp(name, "FreeLibrary") ? (void *)late_free : 0; }
HANDLE fake_load(const wchar_t *name) { (void)name; return (HANDLE)1; }
void *fake_function(HANDLE dll, const wchar_t *name)
{
  static const struct { const wchar_t *name; void *f; } all[] = {
    { L"CoInitializeEx", c_init }, { L"CoUninitialize", c_end }, { L"CoCreateInstance", c_make }, { L"CoTaskMemAlloc", c_alloc },
    { L"??0NDeviceLibInitializer@@QAA@XZ", d_make }, { L"?Initialize@NDeviceLibInitializer@@QAAXXZ", d_init },
    { L"??0NVideoPlayerSystem@@QAA@K@Z", p_make }, { L"??1NVideoPlayerSystem@@UAA@XZ", p_end }, { L"?Stop@NVideoPlayerSystem@@QAAKXZ", p_stop },
    { L"??0NMonitorSystem@@QAA@XZ", d_make }, { L"??1NMonitorSystem@@UAA@XZ", d_end }, { L"?GetMonitorMode@NMonitorSystem@@QAAHXZ", d_get }, { L"?SetMonitorMode@NMonitorSystem@@QAAHH@Z", d_set },
    { L"??0NVideoSurface@@QAA@XZ", d_surface }, { L"??1NVideoSurface@@UAA@XZ", d_surface_end }, { L"?Show@NVideoSurface@@QAAXHHHHHHHH@Z", d_show },
    { L"?Hide@NVideoSurface@@QAAXH@Z", d_hide }, { L"?RequestDisp@NVideoSurface@@AAAXH@Z", d_disp } };
  (void)dll;
  for (unsigned i = 0; i < sizeof all / sizeof *all; i++) if (!wcscmp(all[i].name, name)) return all[i].f;
  return 0;
}

/* ---- a phone's stream ---- */
static u8 stream[4096]; static int bit_at;
static void put(u32 v, int n) { while (n--) { if (v >> n & 1) stream[bit_at >> 3] |= (u8)(0x80 >> (bit_at & 7)); bit_at++; } }
static void put_ue(u32 v) { int n = 0; v++; while (v >> (n + 1)) n++; put(0, n); put(v, n + 1); }
static u32 keeps = 4;                                  /* so many pictures are kept for later ones, as an iPhone says it */
static int settings_of(int w, int h)                   /* start code, the settings for w x h, start code, the second settings */
{
  memset(stream, 0, sizeof stream); stream[3] = 1; bit_at = 32;
  put(0x67, 8); put(66, 8); put(0, 8); put(31, 8); put_ue(0); put_ue(0); put_ue(0); put_ue(0); put_ue(keeps); put(0, 1); put_ue((u32)(w + 15) / 16 - 1); put_ue((u32)(h + 15) / 16 - 1); put(1, 1); put(1, 1); put(0, 1); put(0, 1); put(1, 1);
  int n = (bit_at + 7) / 8;
  memcpy(stream + n, "\0\0\0\1\x68\xCE\x38\x80", 8);
  return n + 8;
}
static void picture_of(int kind) { u8 p[300] = { 0, 0, 0, 1, (u8)kind, 0x88 }; memset(p + 6, 0x5A, sizeof p - 6); graph30_give(p, sizeof p); }
static void picture(int whole) { picture_of(whole ? 0x65 : 0x41); }
static int until(volatile int *what, int is_, int ms) { for (int t = 0; t < ms && *what != is_; t += 5) Sleep(5); return *what == is_; }
static int until_state(int s, int ms) { for (int t = 0; t < ms && graph30_state() != s; t += 5) Sleep(5); return graph30_state() == s; }
static int refs(void) { int n = 0; for (int i = 1; i < KINDS; i++) if (i != OUT_SAMPLE) n += things[i].refs; return n; }
static int before_up(void) { return gate && display == OFF; }
static int untouched(void) { return !strstr(calls, "show") && !strstr(calls, "disp") && !strstr(calls, "hide"); }
static void up(void) { graph30_open(1280, 720, 320, 640, 748, 856); graph30_give(stream, (u32)settings_of(1280, 720)); graph30_place(10, 56, 748, 856); picture(1); until_state(G30_PICTURE, 3000); }
static void fresh(void) { for (int i = 0; i < KINDS; i++) things[i].vt = table, things[i].refs = 0; HANDLE e = W.events; memset(&W, 0, sizeof W); W.events = e; calls[0] = said[0] = 0; }

static HANDLE pm_held, pm_release;
static DWORD WINAPI hold_renderer_lock(void *unused)
{
  (void)unused;
  WaitForSingleObject(pm, INFINITE);
  SetEvent(pm_held);
  WaitForSingleObject(pm_release, INFINITE);
  ReleaseMutex(pm);
  return 0;
}

#define CARPLAY() graph30_open(748, 856, 0, 748, 748, 856)
#define PLACE() graph30_place(10, 56, 748, 856)
#define SHOWN() (CARPLAY(), PLACE(), n = settings_of(748, 856), graph30_give(stream, (u32)n), picture(1), until_state(G30_PICTURE, 3000))
#define GIVEN(x) (picture_address + (u32)((x) - 1) * STEP_BYTES)
#define ALL_BACK() (!samples_out() && !refs() && !W.com && !drawers && !waiting && !older && !inside && !drawing)

static int one_waits(int ms)                           /* one is being drawn, for so long, and a newer one waits */
{
  W.keeps_ms = ms;
  picture(0); if (!until(&W.in_renderer, 1, 1000)) return 0;
  picture(0); picture(0); return until((volatile int *)&I.decoded, 4, 1000) && waiting && W.in_renderer;
}

static void own_thread(void)
{
  int n;
  /* 7: drawing on a thread of its own */
  fresh(); W.steps = 1; check("the picture comes up", SHOWN() && drawers == 1 && !graph30_in_turn() && graph30_apart());
  until(&drawing, 0, 500); *path = 0; picture(0); until((volatile int *)&I.drawn, 2, 1000); Sleep(30); check("the way of a picture is told step by step", !strcmp(path, "iods"));
  graph30_close(); fresh(); W.steps = 1; SHOWN(); until(&drawing, 0, 500); W.keeps_ms = 40;
  DWORD began = GetTickCount(); for (int i = 0; i < 20; i++) { picture(0); Sleep(4); } until((volatile int *)&I.decoded, 21, 3000); began = GetTickCount() - began;
  check("the decoder does not wait for the renderer", I.decoded == 21 && began < 20 * 40 / 2 && !W.none_free);
  until(&drawing, 0, 500); Sleep(120);
  check("a newer picture takes the place of the one that waits, and the last one is drawn for sure", I.drawn >= 3 && I.drawn < 14 && W.last == I.drawn && W.address == GIVEN(21) && !W.back);
  check("never two in the renderer at once, and one sample is always left for the decoder", !W.both && W.most_out <= 3 && !W.order_bad);
  check("closes: the thread has ended, all is given back", graph30_close() && ALL_BACK() && the_mode == 2);
  check("what was drawn is still known", graph30_apart()); check("an opening that fails at once has nothing to do with that", !graph30_open(8, 8, 0, 8, 748, 856) && graph30_state() == G30_FAILED && !graph30_apart()); state = G30_NONE;
  fresh(); W.steps = 1; late_drawer = 150; CARPLAY(); PLACE(); graph30_give(stream, (u32)n); picture(1); for (int i = 0; i < 4; i++) picture(0);
  check("the first picture is drawn, however late the thread is: it may carry a new type", until_state(G30_PICTURE, 3000) && W.first == GIVEN(1)); late_drawer = 0; Sleep(60); check("and all is given back", graph30_close() && ALL_BACK());
  fresh(); W.steps = 1; SHOWN(); int both = one_waits(200), before = (int)W.last;
  began = GetTickCount(); check("closed while one is drawn and one waits: the first is waited for, the other is not drawn any more", both && graph30_close() && (int)W.last == before && !W.in_renderer && !W.order_bad && !W.read_late && GetTickCount() - began < 1000 && !strstr(said, "still on its way") && ALL_BACK());
  fresh(); W.steps = 1; SHOWN(); both = one_waits(200); calls[0] = 0; the_mode = 7;
  check("the camera comes while one is drawn and one waits: the filters are let go", both && until_state(G30_READY, 1000) && until(&file_there, 0, 1000) && !refs() && !samples_out() && !drawers && graph30_covered() && !W.read_late && !strcmp(calls, "stop 3;stop 2;") && !strstr(said, "still on its way"));
  the_mode = 2; graph30_tidy(); W.keeps_ms = 0; check("and afterwards it is there again, with a new thread", SHOWN() && drawers == 1 && graph30_close() && ALL_BACK());
  fresh(); W.steps = 1; SHOWN(); both = one_waits(200); before = (int)W.last; graph30_place(0, 0, 0, 0); until((volatile int *)&the_mode, 2, 1000); Sleep(250); PLACE(); Sleep(250);
  check("its place is gone while one is drawn and one waits, and comes back: that one is not drawn any more", both && (int)W.last == before && !waiting && !samples_out()); picture(1); check("it goes on with a whole picture", until_state(G30_PICTURE, 2000) && !W.order_bad && !W.both && graph30_close() && ALL_BACK());

  keeps = LEAST_REFS - 1; fresh(); W.steps = 1; SHOWN(); W.keeps_ms = 20; for (int i = 0; i < 6; i++) { picture(0); until((volatile int *)&whole, 0, 500); }
  check("a stream that keeps too few pictures: each one is waited for, as before", graph30_in_turn() && until((volatile int *)&I.drawn, 7, 1000) && I.decoded == 7 && !W.both && W.most_out == 1 && strstr(said, "that 2 pictures are kept") && graph30_close() && ALL_BACK()); keeps = 4;
  fresh(); W.steps = 1; SHOWN(); check("until one comes that no later one needs", !graph30_in_turn()); W.keeps_ms = 20; for (int i = 0; i < 6; i++) { picture_of(i & 1 ? 0x41 : 0x01); until((volatile int *)&whole, 0, 500); }
  check("from then on it is so, too", graph30_in_turn() && until((volatile int *)&I.drawn, 7, 1000) && I.decoded == 7 && !W.both && strstr(said, "no later one needs") && graph30_close() && ALL_BACK());
  fresh(); SHOWN(); check("the next stream is looked at anew", !graph30_in_turn() && graph30_close());
  graph30_own_drawing = 0; fresh(); W.steps = 1; check("not wanted: there is no such thread, and the decoder draws itself", SHOWN() && !drawers && graph30_in_turn() && !graph30_apart()); W.keeps_ms = 20; for (int i = 0; i < 5; i++) { picture(0); until((volatile int *)&whole, 0, 500); }
  check("each picture then", until((volatile int *)&I.drawn, 6, 1000) && W.most_out == 1 && !W.both && graph30_close() && ALL_BACK()); graph30_own_drawing = 1;
  no_drawer = 1; fresh(); check("the thread cannot be started: the same", SHOWN() && !drawers && graph30_in_turn() && strstr(said, "no thread for the drawing") && graph30_close() && ALL_BACK()); no_drawer = 0;

  fresh(); W.steps = 1; SHOWN(); calls[0] = 0; W.stuck = 1; picture(0); until(&W.in_renderer, 1, 1000);
  check("the renderer does not come back, while the decoder goes on: that is noticed", until_state(G30_HUNG, STUCK_MS + 1500) && strstr(graph30_error(), "does not answer"));
  graph30_close(); check("closing takes nothing away from under it, and says so", strstr(said, "still on its way") && !strstr(calls, "drop") && state != G30_PICTURE);
  check("nor is the decoder stopped, whose memory it may be reading", strstr(calls, "stop 3;") && !strstr(calls, "stop 2;") && !W.read_late);
  check("and nothing new is begun, which would wait for it without an end", CARPLAY() == 0 && strstr(said, "never come back") && graph30_state() >= G30_FAILED && !strstr(calls, "add"));
  check("the program ends like that: it hears of it", !graph30_end()); ended = 0;
  W.stuck = 0; check("when it does come back the thread ends", until((volatile int *)&drawers, 0, 2000) && !inside && !samples_out());
  state = G30_NONE; check("but the decoder was never closed: it is left alone until the unit has restarted", file_there && CARPLAY() == -1 && !strstr(calls, "add"));
  for (int i = 0; i < KINDS; i++) things[i].refs = 0;
  state = G30_NONE; blocks = 0; file_there = left_behind = 0; the_mode = 2; fresh(); W.steps = 1; SHOWN(); calls[0] = 0; W.stuck = 1; picture(0); until(&W.in_renderer, 1, 1000); the_mode = 7;
  check("the camera comes while the renderer does not come back: the picture steps aside, nothing is taken away from under it, and the file stays", until((volatile int *)&left_behind, 1, 3000) && !ours() && file_there && strstr(said, "still on its way") && !strstr(calls, "drop"));
  W.stuck = 0; until((volatile int *)&drawers, 0, 2000); graph30_close(); check("it comes back later: the decoder was never closed all the same, so the file still stays", !inside && file_there);
  for (int i = 0; i < KINDS; i++) things[i].refs = 0;
  graph30_tidy(); been_up = 0; display = OFF;
  state = G30_NONE; blocks = 0; file_there = left_behind = 0; the_mode = 2; fresh(); check("and the next one is as good as new", SHOWN() && graph30_state() == G30_PICTURE && drawers == 1 && graph30_close() && ALL_BACK());
}

/* ---- direct.c, which has a test of its own: here it only says how it was asked ---- */
volatile int direct_state;
static volatile int begins, ends;                      /* once each for each thread that draws, before the first picture and after the last */
static struct { volatile int checks, draws, seens, waits; int bad, says_on, refuses, scale_ms, seen_ms, fails, out_at_seen, on_way, stays; u32 rest, checked, drawn, came_at[200]; void *renderer; } Y;
void direct_begin(void) { if (begins != ends || drawing) Y.bad++; begins++; }
void direct_end(void) { if (begins != ends + 1 || drawing || Y.on_way) Y.bad++; ends++; }
static void until_gone(plane_ours ours) { Y.waits++; for (int i = 0; ours(0) && i < 1000; i++) Sleep(1); }
void direct_check(void *renderer, u32 at, int (*readable)(const u8 *, u32), plane_ours ours)
{
  if (W.in_renderer || !drawing || !inside || !readable || !samples_out() || Y.on_way || begins != ends + 1) Y.bad++;
  if (direct_state != DIRECT_SOON) return;
  if (gate && !ours(1)) Y.bad++;
  Y.renderer = renderer; Y.checked = at; Y.checks++; if (Y.says_on) direct_state = DIRECT_ON;
}
int direct_draw(void *renderer, u32 at, plane_ours ours)
{
  if (direct_state < DIRECT_ON) return 0;
  if (W.in_renderer || !drawing || !inside || !samples_out() || renderer != G.ren || Y.on_way) Y.bad++;
  if (Y.refuses) { Y.refuses--; return 0; }
  if (Y.stays == 1) { until_gone(ours); return ours(0) ? 0 : -1; }
  Y.drawn = at; if (Y.scale_ms) Sleep((u32)Y.scale_ms); Y.on_way = 1; Y.draws++;
  return 1;
}
void direct_want(int on) { direct_state = on ? DIRECT_SOON : DIRECT_NOT; }
u32 direct_rest(void) { return Y.rest; }
u32 direct_seen(plane_ours ours) { if (!Y.on_way) Y.bad++; if (Y.stays == 2) { until_gone(ours); Y.on_way = 0; Y.seens++; return 0; } Y.out_at_seen = samples_out(); if (Y.seen_ms) Sleep((u32)Y.seen_ms); Y.on_way = 0; u32 t = GetTickCount(); if (Y.seens < 200) Y.came_at[Y.seens] = t; Y.seens++; return Y.fails ? 0 : t; }
/* ---- which one is drawn next. Pictures of the decoder's, without the thread that draws ---- */
static void *decoded_one(int i, u32 no) { sample[i].t.vt = table; sample[i].t.kind = OUT_SAMPLE; sample[i].t.at = i; sample[i].t.refs = 1; number_is(&sample[i].t, no); return &sample[i].t; }
static int next_is(u32 want, int waits, int left)      /* its number, or 0; whether it says "not yet"; how many are still there after it */
{
  int wait, newer; void *x = next_picture(&wait, &newer);
  u32 no = x ? number_of(x) : 0;
  int now_left = (waiting != 0) + (older != 0), ok = no == want && wait == waits && now_left == left && newer == (x && waiting);
  if (!ok) printf("      number %u, waits %d, %d left, newer %d\n", no, wait, now_left, newer);
  if (x) { drawn_no = no; shown_at = GetTickCount(); M(x, 2)(x); }
  return ok;
}
#define LAID(o, w) (drop_waiting(), older = (o) ? decoded_one(0, o) : 0, waiting = (w) ? decoded_one(1, w) : 0)
#define NONE_LEFT() (drop_waiting(), !samples_out())
static void choosing(void)
{
  memset(sample, 0, sizeof sample); fresh(); cfg_refs = 4; loose = 0; drawn_no = 10; shown_at = GetTickCount();
  LAID(0, 14); check("as ever: the newest one", next_is(14, 0, 0) && NONE_LEFT());
  ways_change(WAY_SECOND); drawn_no = 10; shown_at = GetTickCount();
  LAID(11, 12); check("each second one: the one after the next is there, and the next is left out", next_is(12, 0, 0) && NONE_LEFT());
  LAID(14, 15); check("a newer one is there as well: it stays for later", next_is(14, 0, 1)); check("which is not yet its time", next_is(0, 1, 1) && NONE_LEFT());
  LAID(0, 15); shown_at = GetTickCount() - SECOND_MS; check("no further one has come: then it is", next_is(15, 0, 0) && NONE_LEFT());
  LAID(17, 18); check("many are late: the older one", next_is(17, 0, 1) && NONE_LEFT()); LAID(20, 21); check("and again, without a jump", next_is(20, 0, 1) && NONE_LEFT());
  LAID(0, 0); check("none is there", next_is(0, 0, 0)); drawn_no = 0; LAID(0, 1); shown_at = GetTickCount() - 1000; check("the first one of all is drawn", next_is(1, 0, 0) && NONE_LEFT());
  cfg_refs = 3; drawn_no = 10; LAID(12, 13); check("a stream that keeps only three pictures: its memory may be used again too soon, so the newest one", next_is(13, 0, 0) && NONE_LEFT());
  cfg_refs = 4; loose = 1; drawn_no = 10; LAID(12, 13); check("the same if there are pictures that no later one needs", next_is(13, 0, 0) && NONE_LEFT()); loose = 0;
  drawn_no = 10; LAID(12, 13); ways_change(WAY_NEWEST); check("the way changes while two wait: the newest one, and none is lost", next_is(13, 0, 0) && NONE_LEFT());
  ways_change(WAY_ORDER); drawn_no = 10; for (int i = 0; i < 60; i++) ways_out(GetTickCount()); shown_at = GetTickCount();
  LAID(11, 12); check("each one in its order, as many come: the next one", next_is(11, 0, 1)); check("and at once the one after it", next_is(12, 0, 0) && NONE_LEFT()); LAID(0, 13); check("a single one, too", next_is(13, 0, 0) && NONE_LEFT());
  LAID(16, 17); check("more than two were late: no waiting", next_is(16, 0, 1) && next_is(17, 0, 0) && NONE_LEFT());
  cfg_refs = 3; drawn_no = 20; LAID(21, 22); check("only three pictures are kept: the newest one", next_is(22, 0, 0) && NONE_LEFT()); cfg_refs = 4;
  ways_anew(); drawn_no = 30; LAID(0, 31); shown_at = GetTickCount(); check("few come, as with a map: a single one waits, so that it is not seen at the very next refresh", next_is(0, 1, 1) && NONE_LEFT());
  LAID(31, 32); check("but not if there are two", next_is(31, 0, 1) && NONE_LEFT()); Y.rest = 12; LAID(0, 33); drawn_no = 32; shown_at = GetTickCount() - 13; check("direct.c says how long that is", next_is(33, 0, 0) && NONE_LEFT());
  LAID(0, 34); shown_at = GetTickCount() - 5; check("and not sooner", next_is(0, 1, 1) && NONE_LEFT()); Y.rest = 0; drawn_no = 33; LAID(0, 34); shown_at = GetTickCount() - 13; check("else it is the time for the renderer", next_is(0, 1, 1) && NONE_LEFT());
  ways_change(WAY_NEWEST); cfg_refs = 0;
}
static void at_60(int pictures)                        /* as an iPhone sends them while something is scrolled */
{
  u32 t = GetTickCount();
  for (int i = 1; i <= pictures; i++) { u32 now = GetTickCount(); graph30_times(now, now + 17); picture(0); while ((int)(GetTickCount() - t) < i * 50 / 3) Sleep(1); }
}
static void in_each_way(void)
{
  int n;
  for (int w = 0; w < WAY_COUNT; w++) {
    fresh(); W.steps = 1; W.slow = 6; W.keeps_ms = w == WAY_ORDER ? 12 : 24; SHOWN(); Sleep(50); *path = 0; came_back = 0; ways_change(w); W.back = W.most_out = 0; int fed = (int)I.fed;
    at_60(90); until((volatile int *)&I.decoded, 91, 1000); Sleep(60);
    tally *t = &now_is[w][1]; int all_in = (int)I.fed - fed == 90 && I.decoded == 91; u32 even = t->on[1] * 100 / (t->steps ? t->steps : 1);
    printf("      %s: %u steps, on %u %u %u %u; %d samples out at most, none free %d times\n", names[w], t->steps, t->on[0], t->on[1], t->on[2], t->on[3], W.most_out, W.none_free);
    check("all go through the decoder, none back in time, and never two at once in the renderer", all_in && came_back == 90 && !W.back && !W.both && t->steps > 20);
    if (w == WAY_SECOND) check("each second one: nearly each step goes on by two pictures, and one sample is left for the decoder", even >= 85 && W.most_out <= 4 && W.none_free < 20);
    if (w == WAY_NEWEST) check("the older one is never drawn", !strchr(path, 'D'));
    if (w == WAY_ORDER) check("each one: nearly each step goes on by one picture, and one sample is left for the decoder", t->on[0] * 100 / (t->steps ? t->steps : 1) >= 85 && W.most_out <= 4 && W.none_free < 20);
    ways_change(WAY_NEWEST); *said = 0; ways_end(); check("the log tells of it", strstr(said, "in all") && strstr(said, names[w]) && !now_is[w][1].steps && !all[w][1].steps);
    graph30_close(); check("and all is given back", ALL_BACK() && !older);
  }
  fresh(); W.steps = 1; SHOWN(); W.keeps_ms = 300; ways_change(WAY_SECOND); *path = 0; for (int i = 0; i < 5; i++) { picture(0); Sleep(20); } check("a draw takes long: two wait", waiting && older && number_of(waiting) == number_of(older) + 1); W.keeps_ms = 10; Sleep(400); check("then the older one comes first, and the recorder knows", strchr(path, 'D') != 0); graph30_close(); ways_change(WAY_NEWEST);
  fresh(); W.steps = 1; SHOWN(); W.keeps_ms = 200; ways_change(WAY_SECOND); for (int i = 0; i < 5; i++) { picture(0); Sleep(20); } check("it ends while two wait", waiting && older); graph30_close(); check("both are given back", ALL_BACK() && !older && !W.read_late); ways_change(WAY_NEWEST);
  fresh(); W.steps = 1; SHOWN(); ways_change(WAY_SECOND); Sleep(100); *path = 0;
  for (int i = 0; i < 20; i++) { picture(0); Sleep(50); }
  check("as on a map, with time between them: each one is shown", (n = 0, 1) && ({ for (char *p = path; *p; p++) n += *p == 's'; n >= 19; })); graph30_close(); ways_change(WAY_NEWEST); ways_end();
}

/* ---- pictures that go into the display directly ---- */
static void wants_direct(int state_is) { memset(&Y, 0, sizeof Y); Y.says_on = 1; Y.scale_ms = 6; direct_state = state_is; }
static void directly(void)
{
  int n;
  fresh(); W.steps = 1; wants_direct(DIRECT_NOT); SHOWN(); for (int i = 0; i < 5; i++) { picture(0); Sleep(40); } check("not wanted: the renderer draws them all, and nothing is asked", W.last == 6 && !Y.checks && !Y.draws && !Y.seens); graph30_close();
  fresh(); W.steps = 1; wants_direct(DIRECT_SOON); SHOWN(); picture(0); until((volatile int *)&I.drawn, 2, 1000); Sleep(50);
  check("wanted: one that the renderer has drawn is compared, with the renderer that is in use", Y.checks == 1 && W.last == 2 && Y.checked == W.address && Y.checked == GIVEN(2) && Y.renderer == G.ren && !Y.draws);
  *path = 0; picture(0); until(&Y.seens, 1, 1000); Sleep(30); check("the next one goes there directly, and the renderer gets none", Y.draws == 1 && Y.drawn == GIVEN(3) && W.last == 2 && I.drawn == 3 && !Y.bad);
  check("the decoder has its sample back before that one is seen", Y.out_at_seen == 0); { char *d = strpbrk(path, "dD"), *e = strchr(path, 's'); check("it is noted as seen when it is", d && e && d < e && shown_at == Y.came_at[0]); }
  Y.refuses = 1; picture(0); until((volatile int *)&I.drawn, 4, 1000); Sleep(30); check("one that cannot go there is drawn by the renderer", W.last == 3 && W.address == GIVEN(4) && Y.draws == 1 && Y.seens == 1 && !Y.bad);
  Y.fails = 1; { u32 was = shown_at; picture(0); until(&Y.seens, 2, 1000); Sleep(30); check("one that is never seen is not noted as seen", shown_at == was && Y.draws == 2); } Y.fails = 0;
  direct_state = DIRECT_REFUSED; picture(0); until((volatile int *)&W.last, 4, 1000); Sleep(30); check("given up: the renderer draws on", W.last == 4 && W.address == GIVEN(6) && Y.draws == 2 && Y.checks == 1);
  direct_state = DIRECT_SLOW; picture(0); until(&Y.draws, 3, 1000); Sleep(30); check("slow is still directly", Y.draws == 3 && W.last == 4);
  n = Y.draws; the_mode = 7; until((volatile int *)&gate, 0, 1000); for (int i = 0; i < 4; i++) { picture(0); Sleep(20); } check("the camera: nothing goes there any more", Y.draws == n && !gate && !Y.on_way);
  graph30_close(); the_mode = 2; graph30_tidy(); check("all is given back", ALL_BACK() && !older && !W.read_late && !W.order_bad && !graph30_covered() && !Y.bad);

  for (int how = 0; how < 4; how++) {                  /* the camera, or full view is left, while one is in the scaler, or on its way to the screen */
    int camera = how & 1, n; u32 t;
    fresh(); W.steps = 1; wants_direct(DIRECT_ON); SHOWN(); picture(0); until(&Y.seens, 1, 1000); Sleep(30); int last = W.last, drawn = (int)I.drawn; Y.stays = 1 + how / 2; *path = 0; picture(0); check(how / 2 ? "one is on its way to the screen" : "one is in the scaler", until(&Y.waits, 1, 1000)); Sleep(20);
    t = GetTickCount(); if (camera) the_mode = 7; else graph30_place(0, 0, 0, 0); until((volatile int *)&drawing, 0, 1000); t = GetTickCount() - t;
    check(camera ? "the camera comes: the picture is let go within its next look at the display" : "full view is left: at once", !gate && t < 260 && W.last == last && !samples_out() && !Y.on_way && !strchr(path, 's') && !Y.bad);
    if (!(how / 2)) check("it is not counted as drawn", (int)I.drawn == drawn);
    graph30_close(); the_mode = 2; graph30_tidy(); check("all is given back", ALL_BACK() && !older && !W.read_late && !W.order_bad && begins == ends && !Y.bad);
  }
  { int was = begins; fresh(); W.steps = 1; wants_direct(DIRECT_ON); SHOWN(); picture(0); until(&Y.seens, 1, 1000); check("each thread that draws begins once", begins == was + 1 && ends == was); graph30_close(); check("and ends once, after its last picture", ends == was + 1 && !Y.bad); }

  fresh(); W.steps = 1; wants_direct(DIRECT_SOON); up(); until_state(G30_PICTURE, 3000); picture(0); until(&Y.checks, 1, 1000); check("a picture of which only a part is shown: the place of that part is told", Y.checked == W.address && P.from && Y.checks == 1);
  picture(0); until(&Y.draws, 1, 1000); Sleep(30); { u32 there = Y.drawn; int back = 1; for (int i = 0; i < 4; i++) if (sample[i].t.refs) back = 0; check("directly as well, and what the decoder gave is as it was", there == GIVEN(3) + (u32)P.from && back && !Y.bad); } graph30_close(); check("all is given back again", ALL_BACK());

  fresh(); W.steps = 1; W.slow = 6; wants_direct(DIRECT_SOON); Y.seen_ms = 8; SHOWN(); ways_change(WAY_ORDER); picture(0); until(&Y.checks, 1, 1000); at_60(90); until((volatile int *)&I.decoded, 92, 1000); Sleep(60);
  { tally *t = &now_is[WAY_ORDER][1]; printf("      directly: %d draws, on %u %u %u %u; %d samples out at most, none free %d times\n", Y.draws, t->on[0], t->on[1], t->on[2], t->on[3], W.most_out, W.none_free);
    check("60 a second, each one directly: nearly none is left out", Y.draws >= 80 && t->on[0] * 100 / (t->steps ? t->steps : 1) >= 85 && !W.back && !Y.bad && W.none_free < 20); }
  ways_change(WAY_NEWEST); ways_end(); Y.seen_ms = 300; for (int i = 0; i < 3; i++) picture(0); until(&Y.on_way, 1, 1000); { u32 t = GetTickCount(); graph30_close(); check("closed while one is on its way: that is waited for", !Y.on_way && GetTickCount() - t < 900 && ALL_BACK() && !W.read_late && !Y.bad); }

  keeps = 1; fresh(); W.steps = 1; wants_direct(DIRECT_SOON); SHOWN(); for (int i = 0; i < 5; i++) { picture(0); until((volatile int *)&whole, 0, 500); } Sleep(50); check("the decoder has to wait for each picture: the renderer draws them", !Y.checks && !Y.draws && W.last == 6); graph30_close(); keeps = 4;
  graph30_own_drawing = 0; fresh(); W.steps = 1; wants_direct(DIRECT_ON); SHOWN(); for (int i = 0; i < 5; i++) { picture(0); until((volatile int *)&whole, 0, 500); } Sleep(50); check("the decoder draws itself: the same", !Y.checks && !Y.draws && W.last == 6); graph30_close(); graph30_own_drawing = 1;
  wants_direct(DIRECT_NOT);
}

/* core/plane.c on the real graph30.c, from the program's start on, in the order in which carplay.c's read_ring() uses the two: a picture is only taken
 * out of the ring if there is room for it, and only then is it known that a stream comes. */
u32 picture_left;
#define shown plane_shown
#define seen plane_seen
#define let_go plane_let_go
#define show plane_show_
#define stop plane_stop_
#define start plane_start_
#define join plane_join
#undef lock_init
#undef lock_in
#undef lock_out
#define lock_init(l) ((l)->cs[0] = (int)CreateMutexW(0, 0, 0))
#define lock_in(l) WaitForSingleObject((HANDLE)(l)->cs[0], INFINITE)
#define lock_out(l) ReleaseMutex((HANDLE)(l)->cs[0])
#include "../core/plane.c"
#undef shown
#undef seen
#undef let_go
#undef show
#undef stop
#undef start
#undef join
volatile unsigned video_pictures;
static char marks[200];                                /* the files in data: "name;" for each */
static char *mark_at(const wchar_t *name) { static char t[40]; int n = 0; while (name[n]) t[n] = (char)name[n], n++; t[n++] = ';'; t[n] = 0; char *at = marks; while (*at && strncmp(at, t, (size_t)n)) at = strchr(at, ';') + 1; return *at ? at : 0; }
int has_mark(const wchar_t *name) { return mark_at(name) != 0; }
void keep_mark(const wchar_t *name, int on)
{
  char *at = mark_at(name);
  if (!on && at) { char *next = strchr(at, ';') + 1; memmove(at, next, strlen(next) + 1); }
  if (on && !at) { at = marks + strlen(marks); while (*name) *at++ = (char)*name++; *at++ = ';'; *at = 0; }
}
static int rate_asked;
void carplay_rate(void) { rate_asked++; }
volatile int video_failed;
void touch_stack(int pages) { (void)pages; }
static int from_ring(const u8 *p, u32 n, int begins)   /* 1: it could be taken */
{
  if (plane_way.room() <= 1) return 0;
  if (begins) { plane_way.start(748, 856, 0, 0, 748, 856); plane_way.place(10, 56, 748, 856); }
  plane_way.push(p, n, 0, begins);
  return 1;
}
static int result(void)
{
  printf("%d checks, %d failed\n", checks, fails);
  if (fails) printf("%s\n%s\n", calls, said);
  return fails != 0;
}
static int first_picture(void)
{
  u8 p[300] = { 0, 0, 0, 1, 0x65, 0x88 };
  memset(p + 6, 0x5A, sizeof p - 6);
  fresh();
  plane_way.found(); plane_way.round(1); plane_way.anew();
  check("60 a second are asked for", plane_way.fps() == 60 && !*marks);
  for (int again = 0; again < 2; again++) {
    unsigned before = video_pictures;
    p[4] = 0x65;
    check(again ? "a second stream: there is room" : "the very first picture: there is room for it, though nothing has been made yet", from_ring(stream, (u32)settings_of(748, 856), 1) && from_ring(p, sizeof p, 0));
    p[4] = 0x41;
    for (int i = 0; i < 200 && video_pictures < before + 5; i++) { Sleep(20); from_ring(p, sizeof p, 0); plane_way.round(1); }      /* on a busy PC a newer one may take the place of one that waits */
    if (!again) check("while it is not known to go well there is a mark", !strcmp(marks, "draw-try;") && graph30_apart());
    check("and it is shown", video_pictures >= before + 5 && !video_failed && the_mode == 12);
    plane_way.stop(); plane_way.place(0, 0, 0, 0);
    for (int i = 0; i < 100 && shut_for != asked; i++) Sleep(20);
    check("then the display is as it was, and the mark is gone", the_mode == 2 && !refs() && !*marks);
  }
  plane_way.closed(); check("the end", the_mode == 2 && !blocks && !file_there);
  printf("%d checks, %d failed\n", checks, fails);
  if (fails) printf("%s\n%s\n", calls, said);
  return fails != 0;
}

/* What goes straight into the display is tried as well, but later. The filters, the queue and the thread that draws are the real ones; the clock that judge() is told is made up */
static u32 tick;
static void time_goes(int seconds) { for (int i = 0; i < seconds * 2; i++) { tick += 500; WaitForSingleObject((HANDLE)lk.cs[0], INFINITE); judge(tick, G30_PICTURE); ReleaseMutex((HANDLE)lk.cs[0]); } }
static void marked(const char *what, const char *are) { for (int i = 0; i < 100 && strcmp(marks, are); i++) Sleep(10); check(what, !strcmp(marks, are)); if (strcmp(marks, are)) printf("      there are %s\n", marks); }
static u8 slice[300] = { 0, 0, 0, 1, 0x65, 0x88 };
static void pictures(int n) { for (int i = 0; i < n; i++) { slice[4] = 0x41; from_ring(slice, sizeof slice, 0); Sleep(4); } }
static int stream_up(int state_is)                     /* a new start of the program, with the marks that are there */
{
  own.off = own.proven = direct.off = direct.proven = all_shown = 0; graph30_own_drawing = 1; tick = GetTickCount() | 1;      /* odd, as judge() notes a time as now | 1: from an even one a wait would be 1 ms short at its last half second */
  wants_direct(state_is); Y.scale_ms = 1;
  plane_way.found(); plane_way.anew();
  slice[4] = 0x65;
  if (!from_ring(stream, (u32)settings_of(748, 856), 1) || !from_ring(slice, sizeof slice, 0)) return 0;
  return until(&joined, 1, 3000) && until_state(G30_PICTURE, 3000);      /* round_() asks judge() only from then on */
}
static void stream_down(void) { plane_way.stop(); plane_way.place(0, 0, 0, 0); for (int i = 0; i < 100 && shut_for != asked; i++) Sleep(20); }
static void piles(int on) { if (on) ADD(whole, PILE + 1); else ADD(whole, -(PILE + 1)); }
static int trials(void)
{
  memset(slice + 6, 0x5A, sizeof slice - 6);
  fresh();
  check("the first time only the thread that draws is tried", stream_up(DIRECT_NOT)); marked("only that has a mark", "draw-try;");
  pictures(140); check("nothing goes straight into the display", !Y.checks && !Y.draws && direct_state == DIRECT_NOT);
  time_goes(1); check("each second one is shown", ways_now() == WAY_SECOND);
  up_from = graph30_shown() - PROVEN; time_goes(21); marked("it has gone well", "draw-ok;"); stream_down(); marked("and that stays", "draw-ok;");

  check("the next time the other one is tried", stream_up(DIRECT_NOT)); marked("with a mark of its own", "draw-ok;direct-try;");
  pictures(10); until(&Y.draws, 3, 1000); check("they go straight into the display", Y.checks == 1 && Y.draws >= 3 && !Y.bad);
  time_goes(1); check("then each one is shown", ways_now() == WAY_ORDER && direct_since);
  time_goes(21); marked("not well yet, with so few pictures", "draw-ok;direct-try;");
  direct_from = graph30_shown() - PROVEN; time_goes(21); marked("it has gone well", "draw-ok;direct-ok;"); stream_down(); marked("and that stays", "draw-ok;direct-ok;");

  check("they pile up later on", stream_up(DIRECT_NOT)); pictures(10); until(&Y.draws, 3, 1000); time_goes(21); check("as it was", direct_state == DIRECT_ON && ways_now() == WAY_ORDER);
  piles(1); time_goes(11); check("first the renderer draws again, each second one", direct_state == DIRECT_NOT && ways_now() == WAY_SECOND && graph30_own_drawing);
  time_goes(11); check("then the newest one is shown", ways_now() == WAY_NEWEST && graph30_own_drawing);
  time_goes(5); piles(0); time_goes(1); marked("each has its time; and the next start tries all again", "draw-ok;direct-ok;");
  piles(1); time_goes(11); piles(0); marked("they still pile up: it is given up for good, 30 a second", "direct-ok;draw-old;"); check("the decoder draws", !graph30_own_drawing && plane_way.fps() == 30); stream_down();
  check("and so it is from then on", stream_up(DIRECT_NOT) && !graph30_own_drawing && direct_state == DIRECT_NOT); stream_down();

  strcpy(marks, "draw-ok;"); check("refused", stream_up(DIRECT_NOT)); marked("while it is looked at there is a mark", "draw-ok;direct-try;"); direct_state = DIRECT_REFUSED; time_goes(1);
  marked("that is no bad end: the next start looks again", "draw-ok;"); check("the renderer draws in this run", direct.off && ways_now() == WAY_SECOND && graph30_own_drawing); stream_down();
  check("also with the next stream", stream_up(DIRECT_NOT)); marked("the next start does", "draw-ok;direct-try;"); pictures(5); until(&Y.draws, 1, 1000); time_goes(1);
  judge(tick, G30_FAILED); marked("the picture fails soon after: not again", "draw-ok;direct-old;"); check("60 a second all the same", graph30_own_drawing && plane_way.fps() == 60); stream_down();
  strcpy(marks, "draw-ok;direct-try;"); check("the last run ended in it", stream_up(DIRECT_NOT) && direct_state == DIRECT_NOT); marked("this one does without", "draw-ok;direct-try-2;"); stream_down();
  strcat(marks, "direct-try;"); check("once more", stream_up(DIRECT_NOT) && direct_state == DIRECT_NOT); check("not any more", mark_at(L"direct-old") && !mark_at(L"direct-try") && mark_at(L"draw-ok")); stream_down();
  plane_way.closed(); check("the end", the_mode == 2 && !blocks && !file_there && begins == ends && !Y.bad);
  return result();
}

int main(int argc, char **argv)
{
  setvbuf(stdout, 0, _IONBF, 0);                       /* what was checked is seen even if the rest hangs */
  if (argc > 1 && !strcmp(argv[1], "drawing")) { own_thread(); return result(); }      /* runs of their own: they take some seconds */
  if (argc > 1 && !strcmp(argv[1], "ways")) { choosing(); in_each_way(); return result(); }
  if (argc > 1 && !strcmp(argv[1], "directly")) { directly(); return result(); }
  if (argc > 1 && !strcmp(argv[1], "trial")) return trials();
  if (argc > 1) return first_picture();                /* and here nothing may have been made before */
  int n;

  /* 0: the run before died with its picture up */
  fresh(); file_there = 1; file_word = 2; the_mode = 12; graph30_check();
  check("a run that died with its picture up: the display gets its old mode back, and nothing is left up", the_mode == 2 && !graph30_covered() && file_word == -1);
  file_there = 1; file_word = 2; the_mode = 12; comes_at_back = 1; CloseHandle(pm); pm = 0; been_up = mode = 0; graph30_check();
  check("the camera comes just then: its surface is left alone", !comes_at_back && the_mode == 7 && graph30_covered());
  the_mode = 2; graph30_tidy(); check("and when it has gone CarPlay can be asked for again", !graph30_covered());
  file_there = 0; plane_state = been_up = mode = 0;

  /* 1: a good day */
  fresh();
  check("opens: joined", graph30_open(1280, 720, 320, 640, 748, 856) == 1 && graph30_state() == G30_READY);
  check("the display's library was started once, and nothing else was done to the display", !strcmp(calls, "init;add 2;mode 1;add 3;") || !strcmp(calls, "init;mode 1;add 2;add 3;"));
  check("the decoder was promised the whole stream, the renderer the middle of it in the shape of the place", W.in_w == 1280 && W.in_h == 720 && W.told_w == 640 && W.shape[0] == 561 && W.shape[1] == 560 && graph30_rows() == 840);
  check("the file that says the decoder is open is there", file_there && file_word == -1);
  n = settings_of(1280, 720); graph30_give(stream, (u32)n); picture(1);
  Sleep(300);
  check("nothing runs and nothing is shown before the picture has a place", !W.got && !W.runs[0] && the_mode == 2 && !strstr(calls, "show"));
  calls[0] = 0;
  graph30_place(10, 56, 748, 856);
  check("with a place the picture comes up", until_state(G30_PICTURE, 3000));
  check("in the order of the unit's own players: Show, RequestDisp(3), the mode; then the place, the way of drawing, and the start",
        !strcmp(calls, "show 10,56,748,856,0000;disp 3;set 12;place 0,0,748,840;style 0;style 5;pause 2;pause 3;run 2;run 3;"));
  check("the renderer gets the address of column 320, and the decoder's own stays as it was", W.address == picture_address + 320 && !W.order_bad && !W.bad_stream);
  check("while it is up the file holds the display's old mode", file_there && file_word == 2);
  for (int i = 0; i < 5; i++) { picture(0); Sleep(20); }
  Sleep(100);
  check("every picture reaches the renderer", W.last == 6 && graph30_shown() == 6);

  calls[0] = 0; the_mode = 7;                           /* the camera, say, takes the display */
  check("another mode on the display: the picture steps aside", until_state(G30_READY, 1000) && until(&file_there, 0, 1000));
  check("neither that mode nor the one video surface is touched: the camera has it. The filters are let go", !strcmp(calls, "stop 3;stop 2;") && the_mode == 7 && !refs() && graph30_covered());
  n = (int)W.last; picture(0); picture(0); graph30_tidy(); Sleep(400);
  check("nothing is drawn meanwhile, no whole picture is asked for, and the surface still is the camera's", (int)W.last == n && !graph30_wants_key() && the_mode == 7 && untouched());
  calls[0] = 0; the_mode = 2; Sleep(300); picture(1); Sleep(200);
  check("when the old mode is back nothing goes to filters that are gone", !calls[0] && the_mode == 2 && graph30_covered());
  graph30_tidy();
  check("what was left of the picture is taken away now", !strcmp(calls, "set 2;disp 0;hide 1;") && !surfaces && !graph30_covered());
  for (n = 0; n < 400 && !graph30_wants_key(); n++) Sleep(10);
  check("and it says that it has to begin anew", n < 400);
  check("closes, and all is given back", graph30_close() && !refs() && !W.com && !blocks && !file_there);
  up(); check("with new filters the picture is back", graph30_state() == G30_PICTURE && the_mode == 12 && !W.order_bad);
  calls[0] = 0; the_mode = 7;
  check("ended while the camera is up: its surface is left alone", graph30_close() && untouched() && the_mode == 7 && !file_there);
  graph30_tidy(); check("for as long as it is", untouched() && surfaces);
  the_mode = 2; graph30_tidy(); check("and is hidden afterwards", !strcmp(calls, "stop 3;stop 2;set 2;disp 0;hide 1;") && !surfaces);
  calls[0] = 0; comes_at_up = 1; up();
  check("the camera comes right before the picture goes up: it does not go up", !comes_at_up && untouched() && the_mode == 7);
  the_mode = 2; up(); graph30_place(0, 0, 0, 0); until((volatile int *)&file_word, -1, 1000); graph30_close(); up(); calls[0] = 0; comes_at_back = 1; graph30_close();
  check("the camera comes just as the picture goes away: its surface is left alone", !comes_at_back && untouched() && the_mode == 7);
  the_mode = 2; graph30_tidy(); check("and hidden afterwards", strstr(calls, "hide 1;") && !surfaces);
  up(); check("and up again", graph30_state() == G30_PICTURE);

  the_mode = 7; until_state(G30_READY, 1000); until(&file_there, 0, 1000); calls[0] = 0; the_mode = 12; Sleep(150); graph30_tidy();
  check("the camera gives our own mode back: the display gets its old one all the same", !strcmp(calls, "set 2;disp 0;hide 1;") && the_mode == 2 && !graph30_covered());
  for (n = 0; n < 400 && !graph30_wants_key(); n++) Sleep(10);
  check("and the picture can begin anew", n < 400); graph30_close(); up(); check("which it does", graph30_state() == G30_PICTURE);
  the_mode = 7; until_state(G30_READY, 1000); until(&file_there, 0, 1000); graph30_close(); calls[0] = 0; W.made = 0;
  for (n = 0; n < 3; n++) { if (graph30_open(1280, 720, 320, 640, 748, 856) != -1) break; graph30_tidy(); graph30_anew(); Sleep(300); }
  check("asked to open while the camera is up: it waits however long that takes, and the camera's mode is not taken for the car's own", n == 3 && !W.made && untouched() && the_mode == 7 && graph30_covered());
  the_mode = 2; graph30_tidy(); up(); check("and opens after it", graph30_state() == G30_PICTURE && !graph30_covered());
  the_mode = 7; until_state(G30_READY, 1000); until(&file_there, 0, 1000); graph30_give(stream, (u32)settings_of(800, 480));
  check("a stream that does not fit comes meanwhile: failed", graph30_state() == G30_FAILED && graph30_covered());
  the_mode = 2; graph30_tidy(); check("and that is seen once the display is given back", !graph30_covered());
  graph30_close(); up(); graph30_close(); the_mode = 7; calls[0] = 0;
  check("closed in time, before the camera came: opening waits as well", graph30_open(1280, 720, 320, 640, 748, 856) == -1 && untouched());
  Sleep(1500); check("asked again much later it still does: it may be the camera for all that time", graph30_open(1280, 720, 320, 640, 748, 856) == -1 && untouched());
  graph30_anew(); check("CarPlay is asked for from the beginning: a mode that is there then is the car's own", graph30_open(1280, 720, 320, 640, 748, 856) == 1 && graph30_state() == G30_READY);
  graph30_close(); the_mode = 2; Sleep(50); graph30_anew(); up();
  check("and all is as before", graph30_state() == G30_PICTURE && the_mode == 12);

  calls[0] = 0; graph30_place(0, 0, 0, 0);
  until((volatile int *)&file_word, -1, 1000);         /* the graph thread takes it away, so that Qt's is not held up; the file is its last step */
  check("no place: away, the old mode first", !strcmp(calls, "set 2;disp 0;hide 1;") && the_mode == 2 && file_word == -1);
  graph30_place(10, 56, 748, 856); picture(1);
  check("and back", until_state(G30_PICTURE, 2000));
  /* seen in a car: the phone was faster than the window, its first whole picture was thrown away, and the next one was refused */
  graph30_place(0, 0, 0, 0); until(&surfaces, 0, 1000); Sleep(100);     /* hide() empties the queue last */
  picture(1); picture(0); graph30_place(10, 56, 0, 0); Sleep(150);
  graph30_place(10, 56, 748, 856);
  check("a whole picture that came before the place is kept, and shown without asking for another", until_state(G30_PICTURE, 2000) && !graph30_wants_key());
  pm_held = CreateEventW(0, 0, 0, 0); pm_release = CreateEventW(0, 1, 0, 0);
  HANDLE holder = CreateThread(0, 0, hold_renderer_lock, 0, 0, 0);
  check("a second thread holds the renderer lock", holder && WaitForSingleObject(pm_held, 1000) == 0);
  calls[0] = 0;
  check("a busy renderer lock is not touched", !hide() && !strstr(calls, "hide 1;") && !strstr(calls, "disp 0;") && ours());
  SetEvent(pm_release);
  if (holder) WaitForSingleObject(holder, INFINITE);
  CloseHandle(holder); CloseHandle(pm_held); CloseHandle(pm_release);
  check("hide retries after the renderer lock is released", hide() && the_mode == 2 && !ours());
  calls[0] = 0;
  check("closes", graph30_close() && graph30_state() == G30_NONE);
  check("the display is as it was (hidden just before), the renderer was stopped before the decoder", the_mode == 2 && !strcmp(calls, "stop 3;stop 2;"));
  check("everything is given back: references, COM, memory, the file", !refs() && !W.com && !blocks && !file_there && !surfaces);

  /* 2: the car itself */
  fresh(); the_mode = 12;
  check("the car's own picture is up: nothing is made", graph30_open(1280, 720, 320, 640, 748, 856) == -1 && !W.made && the_mode == 12 && !calls[0]);
  the_mode = 2; file_there = 1;
  check("a program died with the decoder open: nothing is made", graph30_open(1280, 720, 320, 640, 748, 856) == -1 && !W.made);
  file_there = 0;
  fresh();

  /* 3: the decoder as it was after another program had been ended with its picture up */
  fresh(); W.offer_w = 640; W.join = (int)0x80004005;
  graph30_open(1280, 720, 320, 640, 748, 856);
  check("half the width and no joining: it fails", graph30_state() == G30_FAILED);
  graph30_close();
  check("and lets everything go in order, the display untouched", !refs() && !W.com && !blocks && !file_there && !strstr(calls, "show") && !strstr(calls, "set") && !strstr(calls, "run") && the_mode == 2);
  fresh(); W.offer_w = 640;
  check("another size alone is refused as well", graph30_open(1280, 720, 320, 640, 748, 856) == 0 && strstr(graph30_error(), "another size") && graph30_close() && !refs());

  /* 4: a phone that sends another size; a decoder that keeps its events */
  fresh(); W.leak_events = 1;
  check("opens again", graph30_open(1280, 720, 320, 640, 748, 856) == 1);
  n = settings_of(800, 480); graph30_give(stream, (u32)n);
  check("another size than agreed: failed, and said", graph30_state() == G30_FAILED && strstr(said, "the stream itself says 800x480"));
  graph30_close();
  check("events that our own filters left behind do not keep us out", graph30_open(1280, 720, 320, 640, 748, 856) == 1 && strstr(said, "stay behind"));
  graph30_close(); CloseHandle(W.events); W.events = 0;

  fresh(); up(); ADD(inside, 1);                       /* added, as drawer() may still be counted in it */
  check("a picture is still on its way through the filters: they are not given back under it, and that is said", graph30_state() == G30_PICTURE && (graph30_close(), strstr(said, "still on its way")) && !strstr(calls, "drop"));
  check("and the file stays, as the decoder is still open", file_there);
  ADD(inside, -1); state = G30_NONE; blocks = 0; file_there = left_behind = 0; the_mode = 2;

  /* 6: CarPlay, 748 wide, with the unit's own player loaded, as DiPO.exe does before each stream */
#define PLAYER() (W.player = CreateEventW(0, 0, 0, L"AVCDECResEvent"))
  fresh(); PLAYER();
  check("held is seen", graph30_held());
  check("the unit's own player is ended, then all of the picture joins", CARPLAY() == 1 && !W.player && W.stops == 2 && strstr(calls, "player stop;player stop;mode"));
  check("the decoder is told 960, the renderer 748", W.in_w == 960 && W.in_h == 856 && W.told_w == 748 && P.wide == 748 && P.from == 0);
  check("nobody else takes anything from the stream then", graph30_alone());
  check("nothing has run, the display is untouched", !strstr(calls, "run") && !strstr(calls, "show") && the_mode == 2);
  graph30_place(10, 56, 748, 856); n = settings_of(748, 856); graph30_give(stream, (u32)n); picture(1);
  check("the picture is on the plane", until_state(G30_PICTURE, 3000) && the_mode == 12 && W.address == picture_address && !W.order_bad && W.dest[2] == 748 && W.dest[3] == 856);
  check("each step was on the disk before it was taken", !W.unsynced && strstr(said, "[step] ending the unit's own player") && strstr(said, "[step] the first picture goes into the decoder"));
  check("closes, and all is given back", graph30_close() && !refs() && !W.com && the_mode == 2 && !file_there && !graph30_alone());
  fresh(); PLAYER();
  check("the next stream loads that player again: it is ended again", CARPLAY() == 1 && !W.player && graph30_close());
  fresh(); PLAYER(); W.second = 7;
  check("what the second Stop says is in the log", CARPLAY() == 1 && strstr(said, "a second Stop says 7") && graph30_close());

  own_events = 0; fresh(); PLAYER(); W.stubborn = 1;
  check("the player does not go: the join fails, and nothing ever runs", CARPLAY() == 0 && strstr(graph30_error(), "another player") && !strstr(calls, "run") && !strstr(calls, "pause") && !strstr(calls, "show") && !W.order_bad);
  graph30_close(); check("and all is given back", !refs() && !W.com && the_mode == 2);
  CloseHandle(W.player); W.player = 0;

  fresh(); PLAYER(); W.stubborn = 1;
  CARPLAY(); graph30_close(); CloseHandle(W.player); W.player = 0;
  check("events that were another's are not taken for our own later", !own_events);
  own_events = 1; fresh(); PLAYER(); W.stubborn = 1;
  check("the player does not go, after our own filters left events too: still nothing runs", CARPLAY() == 0 && !strstr(calls, "run") && !strstr(calls, "pause") && !W.order_bad);
  graph30_close(); CloseHandle(W.player); W.player = 0; own_events = 0;

  fresh(); PLAYER(); W.join = (int)0x80004005;
  check("the renderer does not join: failed, and nothing runs", CARPLAY() == 0 && graph30_state() == G30_FAILED && !strstr(calls, "run") && !strstr(calls, "show"));
  graph30_close(); check("all is given back", !refs() && !W.com && the_mode == 2);

  fresh(); W.only_true = 1;
  check("a decoder that does not take 960 is told 748", CARPLAY() == 1 && W.in_w == 748 && W.told_w == 748 && graph30_close());

  fresh(); W.leak_events = 1;
  check("our own filters leave their events behind", CARPLAY() == 1 && graph30_close() && own_events);
  W.join = (int)0x80004005; W.stops = 0;
  check("they cannot be told from another player's: without the renderer the decoder does not run", CARPLAY() == 0 && !strstr(calls, "run") && !strstr(calls, "pause"));
  graph30_close(); W.join = 0;
  check("but the renderer may still be joined", CARPLAY() == 1 && graph30_close());
  CloseHandle(W.events); W.events = 0; own_events = 0;

  fresh(); W.silent = 1;
  CARPLAY(); graph30_place(10, 56, 748, 856); n = settings_of(748, 856); graph30_give(stream, (u32)n); picture(1);
  check("one picture went in and the stream ends: that says nothing about the width", until(&W.got, 1, 3000) && graph30_close() && !tell_true);
  fresh(); W.silent = 1;
  CARPLAY(); graph30_place(10, 56, 748, 856); graph30_give(stream, (u32)n); picture(1);
  for (int i = 0; i < SILENT_FED + 2; i++) { Sleep(20); picture(0); }
  check("a decoder that is fed and stays silent: given up, and said", until_state(G30_FAILED, SILENT_MS + 2000) && strstr(graph30_error(), "none comes out"));
  graph30_close(); fresh();
  check("the next try tells the true width", CARPLAY() == 1 && W.in_w == 748 && graph30_close());
  filters = RUNNING; state = G30_READY; I.fed = up_fed + SILENT_FED; I.decoded = 1; gate = 0; watch(up_at + SILENT_MS + 1);
  check("a picture that is just being taken away on another thread is no silent decoder", state == G30_READY);
  gate = 1; watch(up_at + SILENT_MS + 1); check("and one that stays is", state == G30_FAILED); filters = JOINED; state = G30_NONE; gate = 0;

  /* a slow opening leaves seconds of pictures waiting */
  graph30_own_drawing = 0; fresh(); W.slow = 35;
  CARPLAY(); n = settings_of(748, 856); graph30_give(stream, (u32)n); picture(1);
  for (int i = 0; i < 200; i++) picture(0);
  graph30_place(10, 56, 748, 856);
  check("far behind: the first picture is drawn at once", until_state(G30_PICTURE, 1000) && whole > 100 && !I.overflow);
  Sleep(1200);
  check("and some of those that follow, while it catches up", I.drawn >= 3 && I.drawn < I.decoded / 4 && whole > BEHIND && graph30_state() == G30_PICTURE);
  check("letting go is on the disk before it is done", graph30_close() && !W.unsynced && strstr(said, "[step] letting the filters go"));
  graph30_own_drawing = 1; fresh(); W.steps = 1; W.keeps_ms = 25; W.slow = 4; CARPLAY(); graph30_give(stream, (u32)n); picture(1); for (int i = 0; i < 200; i++) picture(0);
  PLACE(); check("the same with a thread that draws: nobody waits for the renderer, and the picture is up to date soon", until_state(G30_PICTURE, 1000) && until((volatile int *)&I.decoded, 201, 5000) && I.drawn > 18 && I.drawn < 100 && (Sleep(100), W.address == GIVEN(201)) && !W.both && !W.order_bad && graph30_close() && ALL_BACK());

  /* the queue takes pictures before the filters are there, and while those of the last stream are still in use */
  fresh(); graph30_expect(748, 856); n = settings_of(748, 856); graph30_give(stream, (u32)n); picture(1); picture(0); picture(0);
  check("what comes before the filters are joined is kept", graph30_waiting() == 3);
  graph30_place(10, 56, 748, 856);
  check("and shown from its beginning", CARPLAY() == 1 && until_state(G30_PICTURE, 3000) && until(&W.got, 3, 1000) && !W.order_bad && !graph30_wants_key());
  graph30_expect(748, 480); graph30_give(stream, (u32)settings_of(748, 480)); picture(1); picture(0); Sleep(300);
  check("the next stream comes while the old filters run: they get nothing of it", W.got == 3 && graph30_waiting() == 2 && graph30_state() == G30_PICTURE);
  check("and letting them go loses nothing of it", graph30_close() && graph30_waiting() == 2 && graph30_open(748, 480, 0, 748, 748, 856) == 1 && until_state(G30_PICTURE, 3000) && until(&W.got, 5, 1000) && W.in_h == 480 && !W.order_bad);
  graph30_expect(0, 0); picture(1); check("none is expected: nothing is taken", !graph30_waiting() && graph30_close() && !refs() && !blocks);

  /* 5: a filter that never answers */
  fresh(); W.hang = REN;
  graph30_open(1280, 720, 320, 640, 748, 856); graph30_place(10, 56, 748, 856); n = settings_of(1280, 720); graph30_give(stream, (u32)n); picture(1);
  check("the plane comes up, the renderer hangs", until((volatile int *)&the_mode, 12, 2000));
  graph30_place(0, 0, 0, 0);                           /* the graph thread would take it away, and hangs: so closing does it */
  check("closing gives up after a while, and the file stays: the decoder may still be open", !graph30_close() && file_there && graph30_open(1280, 720, 320, 640, 748, 856) != 1);
  check("but the picture is away", the_mode == 2);

  graph30_place(0, 0, 0, 0); state = G30_NONE; thread = 0; display = OFF; file_there = 0; the_mode = 2;     /* that thread hangs for good; the rest of this goes on without it */
  fresh(); PLAYER(); W.stop_hangs = 1;
  DWORD t = GetTickCount();
  check("a Stop that does not come back: given up in time, and nothing is made", CARPLAY() == 0 && GetTickCount() - t < STOP_MS + 1000 && !W.made && strstr(graph30_error(), "does not end"));
  t = GetTickCount();
  check("and it is not called again", CARPLAY() == 0 && GetTickCount() - t < 1000 && !W.made && W.stops == 0);

  printf("%d checks, %d failed\n", checks, fails);
  if (fails) printf("%s\n%s\n", calls, said);
  return fails != 0;
}
