/* graph30.c - the phone's picture on an IHU 3.0, made and shown by the unit's own parts.
 *
 *   pictures with start codes -> queue -> [graph thread] -> DecoderFilterH264 -> a gate of ours -> DTDVideoRenderer -> the video plane
 * Both filters are the unit's (DirectShow), joined as the unit's own players join them. The renderer draws on the video plane, so no
 * picture comes back to the program: the window is left see-through where it lies, and fingers are counted on its rows.
 *
 * By Salru13, with locking by KxP, for Android Auto+ (https://github.com/aaayd/SensusAndroidAutoPlus, src/graph30.c). Changed for
 * CarPlay: the unit's own player is ended first, and the decoder is told another width.
 *
 * Seen in a car with an IHU 3.0, in December 2026, with a custom test app: CarPlay's 748x856 for five minutes, 6106 of 6112 pictures shown,
 * until the reversing camera came on and the picture stepped aside. NOT seen in a car: that it comes back by itself, as it does here now.
 * What the unit's own programs do before such a chain begins, and what is done about it here:
 *   COM              started on the graph thread, and ended there
 *   the filters      made by their class, or straight from the unit's files if they are not registered
 *   a window         none: the renderer is given no window, and the thread needs no messages (it had none there either)
 *   NDeviceLib       started once here, as the unit's FIM.exe starts it
 *   the decoder      the car's app asks the car for it ("resource 1, client 24") before it plays, so no other player had it. With CarPlay one
 *                    has: DiPO.exe loads the unit's own player, these same two filters, before each stream's first picture. So that player
 *                    is ended first (factory_stop), and nothing is opened while the display's mode says that a picture of the car's is up
 *   being in front   the car's HMI told that program when to show. Here the window's own place decides (shell.cpp), and the
 *                    display's mode is watched: when anything else takes it, the camera for one, the picture steps aside
 *   priority         none of its own there, none here
 * Never used: video plane 4, the display's registers, the car's HMI.
 *
 * The decoder's picture is not the bytes but an address of them, rows of 2048: the gate adds `from` to it and tells the renderer a
 * picture `wide` wide, which cuts the phone's margins off. The renderer draws from the top left of its window, as wide as told and
 * width x rows / columns x (ay / ax) high, cut down to a multiple of 4 (read out of the unit's DTDVideoRenderer.dll). */
#include "internal.h"
#include "graph30.h"

#define LEFT_OPEN L"\\Temp\\CarPlayCore-decoder.open"

typedef int hr;
enum { PLANE_MODE = 12, FILM_MODE = 6 };               /* the display's mode with a picture on the video plane; with the unit's own film player */
enum { CLOSE_MS = 2500, STUCK_MS = 3000, SLOW_MS = 10000 };     /* the longest wait for the end; in a filter longer than this is a hang; the same while joining */
enum { Q_MOST = 330, Q_BYTES = 12 << 20, CFG = 256 };        /* more than video.c keeps (SLOTS): after a slow opening all of that comes at once */
enum { E_PTR = (int)0x80004003, E_NOTIMP = (int)0x80004001, E_NOIF = (int)0x80004002, E_NOTCONN = (int)0x80040209, E_NOTIME = (int)0x80040249,
       E_NOALLOC = (int)0x8004020A, E_MEMORY = (int)0x8007000E };
#define FENCE() __atomic_thread_fence(__ATOMIC_SEQ_CST)
#define ADD(v, n) __atomic_add_fetch(&(v), (n), __ATOMIC_SEQ_CST)
#define SWAP(v, n) __atomic_exchange_n(&(v), (n), __ATOMIC_SEQ_CST)

/* The unit's code calls ARM code: a small ARM step in front of each function it gets. (On a PC, in the tests, the function itself.) */
#if defined(__arm__) || defined(_M_ARM)
#define DOOR(n) __asm__(".text\n.p2align 2\ndoor_" #n ":\n.word 0xE59FC004, 0xE38CC001, 0xE12FFF1C, " #n "\n"); extern void door_##n(void);
#define D(n) ((void *)((u32)door_##n & ~1u))
#else
#define DOOR(n)
#define D(n) ((void *)n)
#endif
#define OURS __attribute__((used)) static

/* the stream; the width the decoder is told; the first column shown and the place for them; how many are; the picture on the screen and the shape told for it */
static struct { int w, h, told, from, pw, ph, wide, dw, dh, ax, ay; } P;
static struct {
  unsigned kept, odd, overflow, key, pieces;           /* pictures: into the queue, unreadable, times the queue was full, whole ones, later parts of one */
  unsigned fed, decoded, drawn, fails;                 /* into the decoder, out of it, taken by the renderer, refused in a row */
  unsigned sw, sh, offered[4], bytes;                  /* the size in the stream itself; what the decoder offers; what one of its pictures holds */
  unsigned joins, plane_told;                          /* how often the renderer was asked to join; the step before the plane is in the log */
} I;

/* A step that may end badly: it is on the disk before it is taken. Never with a lock held that another thread waits for, and never in a filter's call. */
#define STEP(...) do { LOG("[step] " __VA_ARGS__); log_sync(); } while (0)

/* The decoder does not start with every width: a stream 748 wide stays black unless its firmware is told 960 (sls13n's finding, seen in cars;
 * OpenIHU's docs/carplay-fullscreen, DEC-1 and DEC-2, do it inside the filter). Here the stream's type says it, and that was seen to work. After a try
 * that fed the decoder and got nothing out, the next one tells the true width all the same. */
enum { ODD_WIDTH = 748, TOLD_WIDTH = 960 };
static int tell_true;

enum { NV2X_CODE = 0x3158324E };                       /* 'N2X1' */
enum { DECODER_STRIDE = 2048 };                        /* the decoder's NV12 output is an address of rows of this pitch (seen in a car; see the file header) */

/* ---- state ---- */
static volatile int state, quit;
/* What is on the display, for us. One variable; it changes only in display_to(), with pm held:
 *   OFF      nothing of ours, and the mode is the display's own
 *   RISING   our picture is being put up
 *   UP       it is up, and only then do the filters start
 *   LEAVING  it is taken off, and the display has not left our mode yet
 *   COVERED  something else took the display, the camera for one: the video surface is that one's now, and hidden once the display is given back
 * OFF -> RISING -> UP -> LEAVING -> OFF; from all to COVERED; COVERED -> OFF in graph30_tidy(). */
enum { OFF, RISING, UP, LEAVING, COVERED };
static volatile int display;
static void display_to(int next)
{
  static const char *const names[] = { "off", "rising", "up", "leaving", "covered" };
  if (next == display) return;
  LOG("[graph] the display: %s -> %s", names[display], names[next]);
  display = next;
}
static int ours(void) { return display == RISING || display == UP || display == LEAVING; }      /* the mode is ours, or may be */
/* And the filters, on the graph thread only: JOINED, RUNNING, PARTED (let go while something else has the display; new ones have to be made) */
enum { JOINED, RUNNING, PARTED };
static volatile int filters;
static volatile int gate;                              /* decoded pictures may go on. Any thread closes it at once, without a lock; only guard() opens it */
static volatile int mode;                              /* the display's own, from before our picture */
static volatile int contended;                         /* another program's player still has the decoder: joining is tried, but nothing runs unless the renderer joins */
static volatile u32 busy;                              /* when the graph thread went into a filter; 0: it is not in one */
static volatile u32 drawn_since;                       /* when the renderer got the picture that it is drawing; 0: it has none */
static volatile int need_key = 1, ended;
static volatile int want_x, want_y, want_w, want_h, rows;
enum { NOBODY = -2 };
static int up_x, up_y, up_w, up_h, waits = NOBODY;     /* waits: the mode of something else that has the display; the picture waits for the one it knew */
static u32 up_at, up_fed, key_since, key_asked, key_asks;
static HANDLE thread, gone, qev, qm, pm, cm;
static char why[120];

static void fail(const char *t, hr r)
{
  if (state == G30_FAILED) return;
  if (r) fmt(why, sizeof why, "%s (%x)", t, (unsigned)r); else fmt(why, sizeof why, "%s", t);
  LOGE("[graph] %s", why);
  FENCE(); state = G30_FAILED; gate = 0;
}
static u32 now_not_0(void) { u32 t = GetTickCount(); return t ? t : 1; }
static void enter(void) { busy = now_not_0(); }
static void leave(void) { busy = 0; }
int graph30_state(void)
{
  int s = state;
  u32 b = busy, d = drawn_since;
  if (d && s != G30_NONE && GetTickCount() - d > STUCK_MS && drawn_since == d) return G30_HUNG;     /* the decoder goes on without it, so nothing else would tell */
  if (b && s != G30_NONE && GetTickCount() - b > (u32)(s == G30_OPENING || filters != RUNNING ? SLOW_MS : STUCK_MS) && busy == b) return G30_HUNG;
  return s;
}
const char *graph30_error(void) { return graph30_state() == G30_HUNG ? "one of the unit's filters does not answer" : why; }
unsigned graph30_shown(void) { return I.drawn; }
int graph30_idle(void) { return filters == RUNNING && !gate && !busy; }
int graph30_rows(void) { return rows; }
static int ready(void)
{
  if (!qm) qm = CreateMutexW(0, 0, 0);
  if (!pm) pm = CreateMutexW(0, 0, 0);
  if (!cm) cm = CreateMutexW(0, 0, 0);
  if (!qev) qev = CreateEventW(0, 0, 0, 0);
  if (!gone) gone = CreateEventW(0, 1, 0, 0);
  return qm && pm && cm && qev && gone;
}
/* asked for by name, as in carplay.c: an app that needs what is not there does not start */
static void *named(const char *name) { return dll_function(LoadLibraryW(L"coredll.dll"), name); }
static int take(HANDLE m, u32 ms) { u32 r = WaitForSingleObject(m, ms); return r == 0 || r == 0x80; }

/* ---- the display: the only place that reads or sets its mode. An object is made and ended for each use, as FIM.exe does ----
 * Up: Show, RequestDisp(3), then the mode. Down: the mode back to what it was, RequestDisp(0), Hide(1). */
typedef unsigned object[0x100 / 4];
static struct {
  void *(*mon)(void *); void (*mon_end)(void *); int (*get)(void *); int (*set)(void *, int);
  void *(*srf)(void *); void (*srf_end)(void *); void (*show)(void *, int, int, int, int, int, int, int, int); void (*hide)(void *, int); void (*disp)(void *, int);
} f;
static volatile int plane_state;                       /* 0 not looked up, 1 all there, 2 only the reading, 3 nothing */
static object surface __attribute__((aligned(64)));
static int made;

static void plane_load(void)
{
  static object lib __attribute__((aligned(64)));
  static volatile int at_it;
  int st = 3;
  if (plane_state) return;
  while (__atomic_exchange_n(&at_it, 1, __ATOMIC_ACQUIRE)) Sleep(1);
  if (!plane_state) {
    HANDLE d = LoadLibraryW(L"NDeviceLib.dll"), g = LoadLibraryW(L"GraphicsLib.dll");
    void *(*make)(void *) = d ? GetProcAddressW(d, L"??0NDeviceLibInitializer@@QAA@XZ") : 0;
    void (*init)(void *) = d ? GetProcAddressW(d, L"?Initialize@NDeviceLibInitializer@@QAAXXZ") : 0;
    if (make && init) {
      make(lib); init(lib);
      f.mon = GetProcAddressW(d, L"??0NMonitorSystem@@QAA@XZ"); f.mon_end = GetProcAddressW(d, L"??1NMonitorSystem@@UAA@XZ");
      f.get = GetProcAddressW(d, L"?GetMonitorMode@NMonitorSystem@@QAAHXZ"); f.set = GetProcAddressW(d, L"?SetMonitorMode@NMonitorSystem@@QAAHH@Z");
      if (f.mon && f.mon_end && f.get) st = 2;
    }
    if (st == 2 && g) {
      f.srf = GetProcAddressW(g, L"??0NVideoSurface@@QAA@XZ"); f.srf_end = GetProcAddressW(g, L"??1NVideoSurface@@UAA@XZ");
      f.show = GetProcAddressW(g, L"?Show@NVideoSurface@@QAAXHHHHHHHH@Z"); f.hide = GetProcAddressW(g, L"?Hide@NVideoSurface@@QAAXH@Z");
      f.disp = GetProcAddressW(g, L"?RequestDisp@NVideoSurface@@AAAXH@Z");     /* may be missing */
      if (f.set && f.srf && f.srf_end && f.show && f.hide) st = 1;
    }
    LOG("[graph] the display's library: %s", st == 1 ? "all there" : st == 2 ? "only the mode can be read" : "not there");
    __atomic_store_n(&plane_state, st, __ATOMIC_RELEASE);
  }
  __atomic_store_n(&at_it, 0, __ATOMIC_RELEASE);
}
static int plane_mode(void)                            /* -1: it cannot be read */
{
  object o __attribute__((aligned(64)));
  plane_load();
  if (plane_state == 3) return -1;
  f.mon(o);
  int m = f.get(o);
  f.mon_end(o);
  return m;
}
static int mode_set(int m) { object o __attribute__((aligned(64))); f.mon(o); int r = f.set(o, m); f.mon_end(o); return r; }
/* the old mode back, but only over our own: a third one may be the camera's */
static int put_back(int old, int also)
{
  int m = plane_mode();
  if ((m == PLANE_MODE || (also && m == old)) && old >= 0 && old != PLANE_MODE) { mode_set(old); m = plane_mode(); }
  return m >= 0 && m != PLANE_MODE;
}
/* In another mode than ours and the old one the display is somebody else's, the reversing camera's for one, and there is only one video surface.
 * Hidden then, it is the camera's picture that goes: aaayd saw that in a car, the camera's buttons were there and its picture was black. So it is
 * left as it is, and hidden once the old mode is back, see graph30_tidy. */
static int been_up;                                    /* our picture has been on the display, and `mode` is the display's own from before that */
static int plane_hide(int old)                         /* 1: the display has left the picture's mode. With pm held */
{
  if (plane_state != 1) return 0;
  put_back(old, 1);
  int now = plane_mode();
  if (now >= 0 && now != old && now != PLANE_MODE) { display_to(COVERED); return 1; }
  if (!made) { f.srf(surface); made = 1; }
  if (f.disp) f.disp(surface, 0);
  f.hide(surface, 1);
  f.srf_end(surface); made = 0;
  int left = put_back(old, 0);
  display_to(left ? OFF : LEAVING);
  return left;
}
static int plane_show(int old, int x, int y, int w, int h)     /* 0: it did not work, and what was done has been undone */
{
  if (plane_state != 1) return 0;
  if (!made) { f.srf(surface); made = 1; }
  f.show(surface, x, y, w, h, 0, 0, 0, 0);
  if (f.disp) f.disp(surface, 3);
  if (plane_mode() != old || !mode_set(PLANE_MODE)) { plane_hide(old); return 0; }     /* somebody took the display meanwhile: never over it */
  return 1;
}

/* The file that says "a program has the decoder open" is there for as long as the filters are joined. While the picture
 * is up it also holds the mode the display had before: a run that dies leaves the display in the picture's mode. */
enum { NOTE_JOINED = -1, NOTE_GONE = -2 };
static void note(int old)
{
  DWORD put;
  if (old == NOTE_GONE) { DeleteFileW(LEFT_OPEN); return; }
  HANDLE h = CreateFileW(LEFT_OPEN, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE) return;
  WriteFile(h, &old, 4, &put, 0);
  CloseHandle(h);
}
void graph30_check(void)
{
  DWORD n = 0;
  int *v = ihu_file_exists(LEFT_OPEN) ? ihu_read_file(LEFT_OPEN, &n) : 0;
  if (v && n == 4 && *v >= 0 && plane_mode() == PLANE_MODE) {
    if (ready()) { mode = *v; been_up = 1; }            /* if the camera comes just now, graph30_tidy does the rest */
    LOGE("[graph] a run ended with its picture up: the display gets mode %d back", *v);
    int alone = pm && take(pm, 150);
    LOG("[graph] the display %s", plane_hide(*v) ? "is as it was" : "does not leave the picture's mode");
    if (alone) ReleaseMutex(pm);
    note(NOTE_JOINED);
  }
  if (v) ihu_free(v);
}
/* The unit's decoder answers to events of this name: is one there, then it is at work in another program. Ours makes them too, and may leave them
 * behind in this program (own_events). From then on they cannot be told from another program's, so the safe answer counts: somebody may have it. */
static int own_events;
static int events_there(void)
{
  void (*clear)(DWORD) = named("SetLastError");
  if (clear) clear(0);                                 /* an old 183 would look like another program's */
  HANDLE e = CreateEventW(0, 0, 0, L"AVCDECResEvent");
  int there = !e || GetLastError() == 183;      /* failure is unknown: leave the decoder alone */
  if (e) CloseHandle(e);
  return there;
}

int graph30_held(void) { return events_there(); }

/* The unit's own CarPlay player, which has the decoder and the renderer when a stream begins. Read out of the unit's files: before the first picture
 * DiPO.exe asks for resource 1 as client 0x12, and DiPOAdapter.dll calls NVideoPlayerSystem::LoadFile (device 4) and Play; DipoClient.dll lets the stream
 * begin only when both are back. The player lives in another program, so it is ended with the call DiPO.exe ends it with.
 * The stream goes on: the ring's writer never looks for a reader (DipoClient.dll), and carplay.c keeps the ring empty.
 * Nothing is said to the resource manager: the claim is DiPO.exe's, which gives it back after its own Stop, if that one says 0. So a second
 * Stop is asked here, only to have in the log what DiPO.exe will get. 1: the decoder's events are gone, and with them the player. */
enum { EVENTS_GONE_MS = 1500, EVENTS_POLL_MS = 50, STOP_MS = 3000 };
static struct { void *(*make)(void *, u32); void (*end)(void *); u32 (*stop)(void *); HANDLE go, done; volatile u32 said; volatile int stuck; } player;
static u64 player_object[4096 / sizeof(u64)];          /* DiPOAdapter.dll has 20 bytes for one */

static DWORD player_thread(void *unused)               /* the calls into the other program, so that one which never comes back holds up nothing here */
{
  (void)unused;
  for (;;) {
    WaitForSingleObject(player.go, 0xFFFFFFFFu);
    memset(player_object, 0, sizeof player_object);
    player.make(player_object, 0);
    player.said = player.stop(player_object);
    player.end(player_object);
    SetEvent(player.done);
  }
  return 0;
}
static int player_ready(void)
{
  if (player.done) return 1;
  HANDLE d = LoadLibraryW(L"NDeviceLib.dll");          /* started by plane_load */
  player.make = d ? GetProcAddressW(d, L"??0NVideoPlayerSystem@@QAA@K@Z") : 0;
  player.end = d ? GetProcAddressW(d, L"??1NVideoPlayerSystem@@UAA@XZ") : 0;
  player.stop = d ? GetProcAddressW(d, L"?Stop@NVideoPlayerSystem@@QAAKXZ") : 0;
  if (!player.make || !player.end || !player.stop) { LOGE("[graph] NDeviceLib.dll has no NVideoPlayerSystem: the unit's own player cannot be ended"); return 0; }
  HANDLE done = CreateEventW(0, 0, 0, 0);
  if (!(player.go = CreateEventW(0, 0, 0, 0)) || !done || !thread_start("player", player_thread, 0, 256 * 1024, 251)) return 0;
  player.done = done;
  return 1;
}
static int player_stop(void)                           /* 0: it did not come back */
{
  if (player.stuck) return 0;
  SetEvent(player.go);
  if (!WaitForSingleObject(player.done, STOP_MS)) return 1;
  player.stuck = 1;                                    /* for good: that thread is still in there */
  LOGE("[graph] Stop has not come back after %u ms", (u32)STOP_MS);
  return 0;
}
/* 1: nobody else has the decoder any more. 0: somebody may have it. -1: the call hangs, and nothing more is to be tried */
static int factory_stop(void)
{
  int there = 1;
  if (!player_ready()) return 0;
  STEP("ending the unit's own player");
  u32 t = GetTickCount();
  if (!player_stop()) return -1;
  u32 r = player.said;
  LOG("[graph] the unit's own player: Stop says %x after %u ms", r, GetTickCount() - t);
  for (t = GetTickCount(); (there = events_there()) && GetTickCount() - t < EVENTS_GONE_MS; ) Sleep(EVENTS_POLL_MS);
  if (there && own_events) { LOG("[graph] the decoder's events are there, but our own filters left some: nobody can tell, so the decoder will not run without the renderer"); return 0; }
  if (there) { LOGE("[graph] the decoder's events are still there after %u ms", GetTickCount() - t); return 0; }
  LOG("[graph] the decoder's events are gone after %u ms: the unit's own player had them", GetTickCount() - t);
  if (!player_stop()) return -1;
  r = player.said;
  LOG("[graph] a second Stop says %x: DiPO.exe may get the same for its own%s", r, r ? ", and then does not give the video resource back until the unit restarts" : "");
  return 1;
}

/* ---- a picture from the phone. It is also the sample the decoder gets, so it is copied once ---- */
typedef struct frame { void **vt; volatile int refs; struct frame *next; u32 n, no, came, due; u8 key, first, more; u8 d[]; } frame;
static void *frame_vt[19];
static frame *head, *tail;
static volatile u32 count, bytes, whole;               /* whole: count without later parts */
static u8 sps[CFG], pps[CFG];
static u32 nsps, npps, cfg_w, cfg_h, numbers;
static volatile u32 cfg_refs;                          /* how many pictures the decoder has to keep for later ones */
static volatile int loose;                             /* the stream has pictures that no later one needs */
/* The queue belongs to a stream, not to the filters: it takes pictures from graph30_expect() on, while those of the last stream may still be in use.
 * `stream_no` counts them; `mine` is the one that the filters were made for. Only of that one does the graph thread take or drop anything. */
static volatile u32 stream_no, mine;
static int due_w, due_h;                               /* the stream's size; 0: none is expected */
static int current(void) { return stream_no == mine; }

static void drop(frame *x) { if (!ADD(x->refs, -1)) ihu_free(x); }
static void drop_list(frame *x) { while (x) { frame *n = x->next; drop(x); x = n; } }
static frame *take_all(void) { frame *x = head; head = tail = 0; count = bytes = whole = 0; return x; }     /* qm is held */

static void begin_stream(int w, int h)                 /* qm is held. What is in the queue has been taken out before */
{
  stream_no++; due_w = w; due_h = h;
  need_key = 1; nsps = npps = cfg_w = cfg_h = numbers = 0; cfg_refs = 0; loose = 0;      /* old parameter sets do not cross over */
}
void graph30_expect(int w, int h)
{
  frame *old;
  if (!ready() || !take(qm, 1000)) return;
  old = take_all();
  begin_stream(w, h);
  ReleaseMutex(qm);
  drop_list(old);
}

static volatile int player_gone;
int graph30_alone(void) { return player_gone; }
int graph30_waiting(void) { return (int)whole; }
int graph30_room(void)
{
  if (!ready() || !take(qm, 10)) return 0;             /* before the first stream too: it is only seen that one comes if there is room for it */
  int room = Q_MOST - (int)count;
  if (bytes >= Q_BYTES) room = 0;
  ReleaseMutex(qm);
  return room > 0 ? room : 0;
}

/* one piece after the other, between start codes of three or four bytes. 0 at the end, -1: this is not such a stream */
static int next_unit(const u8 *p, u32 n, u32 *at, const u8 **q, u32 *k)
{
  u32 i = *at, j;
  if (i >= n) return 0;
  while (i < n && !p[i]) i++;
  if (i < 2 + *at || i >= n || p[i] != 1) return i >= n && *at ? 0 : -1;
  i++;
  for (j = i; j + 2 < n && (p[j + 2] > 1 || p[j] || p[j + 1]); ) j += p[j + 2] > 1 ? 3 : 1;
  if (j + 2 >= n) j = n;
  *q = p + i; *at = j;
  while (j > i && !p[j - 1]) j--;
  *k = j - i;
  return *k && !(**q & 0x80) ? 1 : -1;
}

/* the picture's size, as the stream's own settings say it, in whole blocks of 16 */
typedef struct { const u8 *p; u32 n, i; int z, left; u32 b; } bit_reader;
static u32 bit(bit_reader *s)
{
  if (!s->left) {
    u32 v = 0;
    if (s->i < s->n) { v = s->p[s->i++]; if (s->z >= 2 && v == 3) { s->z = 0; v = s->i < s->n ? s->p[s->i++] : 0; } s->z = v ? 0 : s->z + 1; }
    s->b = v; s->left = 8;
  }
  return s->b >> --s->left & 1;
}
static u32 bits(bit_reader *s, int n) { u32 v = 0; while (n--) v = v << 1 | bit(s); return v; }
static u32 ue(bit_reader *s) { int n = 0; while (!bit(s) && n < 31) n++; return (1u << n) - 1 + bits(s, n); }
static int size_of(const u8 *p, u32 n, u32 *w, u32 *h, u32 *refs)
{
  bit_reader s = { p, n, 1, 0, 0, 0 };
  u32 prof = bits(&s, 8), i, k, c;
  bits(&s, 16); ue(&s);
  if (prof == 100 || prof == 110 || prof == 122 || prof == 244 || prof == 44 || prof == 83 || prof == 86 || prof == 118 || prof == 128) {
    c = ue(&s); if (c == 3) bit(&s);
    ue(&s); ue(&s); bit(&s);
    if (bit(&s)) for (i = 0; i < (c == 3 ? 12u : 8u); i++) if (bit(&s)) {
      int last = 8, next = 8;
      for (k = 0; k < (i < 6 ? 16u : 64u); k++) { if (next) { u32 v = ue(&s); next = (last + (v & 1 ? (int)(v / 2) + 1 : -(int)(v / 2))) & 255; } if (next) last = next; }
    }
  }
  ue(&s); c = ue(&s);
  if (!c) ue(&s);
  else if (c == 1) { bit(&s); ue(&s); ue(&s); k = ue(&s); if (k > 255) return 0; while (k--) ue(&s); }
  *refs = ue(&s); bit(&s);
  *w = (ue(&s) + 1) * 16; *h = (ue(&s) + 1) * 16;
  if (!bit(&s)) *h *= 2;
  return s.i <= s.n && *w <= 4096 && *h <= 4096;
}
static int other_size(void) { return cfg_w && (cfg_w != (u32)((due_w + 15) & ~15) || cfg_h != (u32)((due_h + 15) & ~15)); }

static u32 came_at, due_at;                            /* of what is given next, see graph30_times() */
void graph30_times(unsigned came, unsigned due) { came_at = came; due_at = due; }

/* The decoder gets each piece with its length in front, and the stream's settings inside every whole picture. */
void graph30_give(const u8 *p, u32 n)
{
  static struct { const u8 *p; u32 n; } part[128];
  const u8 *q;
  u32 k, at = 0, total = 0, w, h, refs;
  int parts = 0, r, more = 0, idr = 0, pic = 0, had_s = 0, had_p = 0, full = 0, s = state, now = current();
  frame *x, *old = 0;
  if (!due_w || (now && s != G30_OPENING && s != G30_READY && s != G30_PICTURE)) return;
  while (parts < 128 && (r = next_unit(p, n, &at, &part[parts].p, &part[parts].n)) > 0) parts++;
  if (r || !parts || parts == 128) { if (I.odd++ < 5) LOGE("[graph] a picture that cannot be read, %u bytes", n); need_key = 1; return; }
  for (int i = 0; i < parts; i++) {
    q = part[i].p; k = part[i].n;
    int t = *q & 31;
    if (t == 9 || t == 12) continue;                   /* marks and filling: the decoder gets on without them */
    if (t == 7 && k <= CFG && k > 3 && size_of(q, k, &w, &h, &refs)) {
      if (w != cfg_w || h != cfg_h || refs != cfg_refs) LOG("[graph] the stream itself says %ux%u, and that %u pictures are kept", w, h, refs);
      memcpy(sps, q, k); nsps = k; had_s = 1; I.sw = cfg_w = w; I.sh = cfg_h = h; cfg_refs = refs;
    }
    if (t == 8 && k <= CFG && k > 1) { memcpy(pps, q, k); npps = k; had_p = 1; }
    if (t == 5) idr = 1;
    if (t >= 1 && t <= 5 && !(*q & 0x60) && !loose) { loose = 1; LOG("[graph] the stream has pictures that no later one needs"); }
    if (t >= 1 && t <= 5) { if (!pic && t != 3 && t != 4 && k > 1 && !(q[1] & 0x80)) more = 1; pic = 1; }     /* not the picture's first block: the rest of one */
    total += 4 + k;
  }
  if (other_size() && !now) { if (I.odd++ < 5) LOGE("[graph] the phone sends another size than was agreed"); need_key = 1; return; }
  if (other_size()) { fail("the phone sends another size than was agreed", 0); return; }
  if (!pic) return;                                    /* only the settings: kept, and sent with the next whole picture */
  if (more) { I.pieces++; if (need_key) return; }
  else if (idr) { if (!nsps || !npps) { need_key = 1; return; } if (!had_s) total += 4 + nsps; if (!had_p) total += 4 + npps; I.key++; }
  else if (need_key) return;
  if (total > (u32)(due_w * due_h * 3)) { I.odd++; need_key = 1; return; }     /* more than the decoder was promised */
  if (!(x = ihu_alloc(sizeof *x + total))) { need_key = 1; I.overflow++; return; }
  x->vt = frame_vt; x->refs = 1; x->came = came_at; x->due = due_at; x->n = total; x->key = (u8)(idr && !more); x->more = (u8)more;
  u8 *o = x->d;
#define PUT(a, m) do { o[0] = (u8)((m) >> 24); o[1] = (u8)((m) >> 16); o[2] = (u8)((m) >> 8); o[3] = (u8)(m); memcpy(o + 4, a, m); o += 4 + (m); } while (0)
  if (idr && !more && !had_s) PUT(sps, nsps);
  if (idr && !more && !had_p) PUT(pps, npps);
  for (int i = 0; i < parts; i++) { q = part[i].p; k = part[i].n; if ((*q & 31) != 9 && (*q & 31) != 12) PUT(q, k); }
  if (!take(qm, 100)) { ihu_free(x); need_key = 1; return; }
  if ((!idr || more) && need_key) { ReleaseMutex(qm); ihu_free(x); return; }     /* emptied meanwhile: what this one builds on is gone */
  if (idr && !more && (!gate || !now || need_key)) old = take_all();                     /* nothing before a whole picture is needed, unless it is being shown */
  else if (count >= Q_MOST || bytes + total > Q_BYTES) { old = take_all(); I.overflow++; full = !idr || more; }
  if (full) need_key = 1;
  else {
    if (more) x->no = numbers - 1; else { x->no = numbers++; whole++; }
    if (idr && !more) { need_key = 0; key_asks = 0; }
    if (tail) tail->next = x; else head = x;
    tail = x; count++; bytes += total; I.kept++;
  }
  ReleaseMutex(qm);
  drop_list(old);
  if (full) { ihu_free(x); return; }
  SetEvent(qev);
}

/* ---- COM, only what is used ---- */
typedef struct { u32 a, b, c, d; } guid;
#define DS(x) { x, 0x11CE0AD4, 0x20003AB0, 0x70A70BAF }           /* 56a868xx-0ad4-11ce-b03a-0020af0ba770 */
#define FOURCC(x) { x, 0x00100000, 0xAA000080, 0x719B3800 }
static const guid IUNK = { 0, 0, 0xC0, 0x46000000 }, IPIN = DS(0x56A86891), IFILTER = DS(0x56A86895), ISAMPLE = DS(0x56A8689A), IMEMIN = DS(0x56A8689D),
  IGRAPH = DS(0x56A868A9), IWINDOW = DS(0x56A868B4), IBASICV = DS(0x56A868B5), IBAG = { 0x55272A00, 0x11CE42CB, 0xAA003581, 0x51B84B00 },
  IFACTORY = { 1, 0, 0xC0, 0x46000000 }, C_GRAPH = { 0xE436EBB3, 0x11CE524F, 0x2000539F, 0x70A70BAF },
  C_DEC = { 0xC0D6622F, 0x4F4BB27A, 0x1611BAAD, 0xCBCBFF7F }, C_REN = { 0xFF979EF3, 0x41B6921D, 0xB1468BB0, 0x7CC398BB },
  VIDS = FOURCC(0x73646976), H264 = FOURCC(0x34363248), NV2X = FOURCC(0x5832564E), VIDEO2 = { 0xF72A76A0, 0x11D0EB0A, 0x0000E4AC, 0xBA16CCC0 };
static int is(const guid *a, const guid *b) { return a->a == b->a && a->b == b->b && a->c == b->c && a->d == b->d; }
typedef struct { guid major, sub; u32 fixed, temporal, sample; guid format; void *unk; u32 n; void *p; } media_type;
typedef struct { u32 source[4], target[4], rate, errors, time[2], interlace, protect, ax, ay, control, spare; u32 size; int w, h; unsigned short planes, bits; u32 four, image, rest[4]; } video_info;
typedef char sizes_check[sizeof(media_type) == 0x48 && sizeof(video_info) == 0x70 ? 1 : -1];
typedef struct { void **vt; } com;
#define M(o, i, ...) ((hr (*)(void *, ##__VA_ARGS__))((com *)(o))->vt[i])
static hr ask(void *o, const guid *g, void *out) { *(void **)out = 0; return M(o, 0, const guid *, void *)(o, g, out); }
static void let_go(void *pp) { void **p = pp, *o = *p; *p = 0; if (o) M(o, 2)(o); }

/* Both types as the unit's own players give them. Into the decoder: the true size, three bytes a point. Out of it: rows in whole 32, a byte and a half a point. */
static media_type t_in, t_out, t_dec;                 /* into the decoder; what the renderer is told; the same as the decoder itself would say it */
static video_info v_in, v_out, v_dec;
static void type(media_type *t, video_info *v, const guid *sub, u32 four, u32 image)
{
  memset(t, 0, sizeof *t); memset(v, 0, sizeof *v);
  t->major = VIDS; t->sub = *sub; t->temporal = 1; t->sample = image; t->format = VIDEO2; t->n = sizeof *v; t->p = v;
  v->time[0] = 333333; v->size = 40; v->w = P.w; v->h = P.h; v->planes = 1; v->bits = 12; v->four = four; v->image = image;
}

/* ---- the picture as a sample ---- */
OURS hr s_ask(frame *x, const guid *g, void **o) { if (!o) return E_PTR; *o = 0; if (!is(g, &IUNK) && !is(g, &ISAMPLE)) return E_NOIF; ADD(x->refs, 1); *o = x; return 0; }
OURS hr s_hold(frame *x) { return ADD(x->refs, 1); }
OURS hr s_drop(frame *x) { int r = ADD(x->refs, -1); if (!r) ihu_free(x); return r; }
OURS hr s_data(frame *x, u8 **o) { if (!o) return E_PTR; *o = x->d; return 0; }
OURS hr s_size(frame *x) { return (hr)x->n; }
OURS hr s_notime(frame *x) { (void)x; return E_NOTIME; }     /* no time on a live picture, so none is early or late */
OURS hr s_yes(frame *x) { (void)x; return 0; }
OURS hr s_no(frame *x) { (void)x; return 1; }
OURS hr s_key(frame *x) { return !x->key; }
OURS hr s_first(frame *x) { return !x->first; }
OURS hr s_type(frame *x, void **o) { (void)x; if (!o) return E_PTR; *o = 0; return 1; }
OURS hr s_number(frame *x, u32 *a, u32 *b) { if (!a || !b) return E_PTR; a[0] = x->no; a[1] = 0; b[0] = x->no + 1; b[1] = 0; return 0; }
DOOR(s_ask) DOOR(s_hold) DOOR(s_drop) DOOR(s_data) DOOR(s_size) DOOR(s_notime) DOOR(s_yes) DOOR(s_no) DOOR(s_key) DOOR(s_first) DOOR(s_type) DOOR(s_number)

/* ---- our end that feeds the decoder: a bare pin ---- */
static struct { void **vt; void *peer; } src;
static void *src_vt[18];
static void *(*co_alloc)(u32);
OURS hr o_ask(void *s, const guid *g, void **o) { if (!o) return E_PTR; *o = 0; if (!is(g, &IUNK) && !is(g, &IPIN)) return E_NOIF; *o = s; return 0; }
OURS hr o_one(void *s) { (void)s; return 1; }
OURS hr o_not(void *s) { (void)s; return E_NOTIMP; }
OURS hr o_ok(void *s) { (void)s; return 0; }
OURS hr o_part(void *s) { (void)s; if (!src.peer) return 1; let_go(&src.peer); return 0; }
OURS hr o_peer(void *s, void **o) { (void)s; if (!o) return E_PTR; *o = src.peer; if (!*o) return E_NOTCONN; M(*o, 1)(*o); return 0; }
OURS hr o_type(void *s, media_type *t)                /* the caller frees the format */
{
  (void)s;
  if (!t) return E_PTR;
  memcpy(t, &t_in, sizeof *t);
  if (!(t->p = co_alloc(sizeof v_in))) return E_MEMORY;
  memcpy(t->p, &v_in, sizeof v_in);
  return 0;
}
OURS hr o_info(void *s, u32 *i) { if (!i) return E_PTR; memset(i, 0, 8 + 256); i[1] = (u32)s; ((unsigned short *)(i + 2))[0] = 'U'; ((unsigned short *)(i + 2))[1] = 't'; return 0; }
OURS hr o_way(void *s, u32 *d) { (void)s; if (!d) return E_PTR; *d = 1; return 0; }
OURS hr o_name(void *s, unsigned short **o) { (void)s; if (!o) return E_PTR; if (!(*o = co_alloc(8))) return E_MEMORY; (*o)[0] = 'U'; (*o)[1] = 't'; (*o)[2] = 0; return 0; }
OURS hr o_takes(void *s, const media_type *t) { (void)s; return t && is(&t->major, &VIDS) && is(&t->sub, &H264) ? 0 : 1; }
DOOR(o_ask) DOOR(o_one) DOOR(o_not) DOOR(o_ok) DOOR(o_part) DOOR(o_peer) DOOR(o_type) DOOR(o_info) DOOR(o_way) DOOR(o_name) DOOR(o_takes)

/* ---- the gate between decoder and renderer: the decoder believes it talks to the renderer's pin, and every picture passes here ---- */
static struct { void **pin; void **mem; void *to, *to_mem; } mid;
static void *mid_vt[18], *mem_vt[9];
#define ON(i, ...) M(mid.to, i, ##__VA_ARGS__)(mid.to
OURS hr m_ask(void *s, const guid *g, void **o) { (void)s; if (!o) return E_PTR; *o = is(g, &IUNK) || is(g, &IPIN) ? (void *)&mid.pin : is(g, &IMEMIN) ? (void *)&mid.mem : 0; return *o ? 0 : E_NOIF; }
enum { JOIN_LINES = 40 };                              /* in the log, for one try */
OURS hr m_join(void *s, void *from, const media_type *t)
{
  (void)s;
  if (!t) return E_PTR;
  I.offered[0] = t->sub.a;
  if (t->p && t->n >= sizeof(video_info) && is(&t->format, &VIDEO2)) { const video_info *v = t->p; I.offered[1] = (u32)v->w; I.offered[2] = (u32)v->h; I.offered[3] = v->image; }
  hr r = ON(4, void *, const media_type *), from, &t_out);
  if (I.joins++ < JOIN_LINES) {
    LOG("[graph] the decoder offers %ux%u, %u bytes, type %x; the renderer is told %dx%d, type %x, and says %x", I.offered[1], I.offered[2], I.offered[3], I.offered[0], v_out.w, v_out.h, t_out.sub.a, (unsigned)r);
  }
  return r;
}
OURS hr m_part(void *s) { (void)s; return ON(5)); }
OURS hr m_peer(void *s, void *a) { (void)s; return ON(6, void *), a); }
OURS hr m_type(void *s, void *a) { (void)s; return ON(7, void *), a); }
OURS hr m_info(void *s, void *a) { (void)s; return ON(8, void *), a); }
OURS hr m_way(void *s, void *a) { (void)s; return ON(9, void *), a); }
OURS hr m_name(void *s, void *a) { (void)s; return ON(10, void *), a); }
OURS hr m_takes(void *s, void *a) { (void)s; return ON(11, void *), a); }
OURS hr m_types(void *s, void *a) { (void)s; return ON(12, void *), a); }
OURS hr m_inside(void *s, void *a, void *b) { (void)s; return ON(13, void *, void *), a, b); }
OURS hr m_end(void *s) { (void)s; return ON(14)); }
static void drop_waiting(void);
OURS hr m_flush(void *s) { (void)s; drop_waiting(); return ON(15)); }
OURS hr m_flushed(void *s) { (void)s; return ON(16)); }
OURS hr m_noalloc(void *s, void **o) { (void)s; if (!o) return E_PTR; *o = 0; return E_NOALLOC; }
OURS hr m_alloc(void *s, void *a, u32 b) { (void)s; hr r = M(mid.to_mem, 4, void *, u32)(mid.to_mem, a, b); LOG("[graph] the renderer and the decoder's memory: %x", (unsigned)r); return r; }
OURS hr m_wants(void *s, void *a) { (void)s; return M(mid.to_mem, 5, void *)(mid.to_mem, a); }
/* ---- drawing on a thread of its own: by mazzarin, for Mjolnir (https://github.com/mazzarin/sensus-apps) ----
 * As the unit joins them, the decoder's thread gives each picture to the renderer itself and waits until it is on the screen. The renderer needs about 13 ms for one and
 * then waits for the next refresh, the decoder needs about 8 (both from logs of a car): together never less than two refreshes, so 30 pictures a second at most.
 * Here the picture is only laid down for drawer(), and the decoder goes on. Two wait at most (see next_picture()): a newer one takes the place of the oldest, so nothing piles up. Seen in a car with Mjolnir: up to
 * 35 were shown in a second, but only about 30 of 51 to 59 while something was scrolled, nearly each for two refreshes. The second one is for the renderer's own copy, which takes some 15 ms (Mjolnir 0.1.22).
 * What is laid down is a sample with an address in the decoder's own memory. The sample is kept (the decoder has four of them, and three are needed here); what lies at that
 * address stays as long as later pictures build on it. So this is only done if the stream says that LEAST_REFS or more are kept (an iPhone says 4) and that each one is
 * needed. Otherwise the decoder waits as before, and so it does with the first one: that may carry a new type, which the renderer has to see. */
enum { LEAST_REFS = 3, DRAW_PRIORITY = 249 };
static volatile int inside;                            /* somebody is in the filters with a picture, or holds one of the decoder's samples */
static void *volatile waiting;                         /* the newest picture that is not drawn yet, a sample of the decoder's; 0: none */
static void *volatile older;                           /* the one before it. Not kept for WAY_NEWEST */
static volatile int drawing;                           /* drawer() has a picture, or is just taking it */
static volatile u32 draw_run;                          /* the thread that this is not the number of ends */
static volatile int apart;                             /* 1: drawer() is there */
static volatile int laid;                              /* 1: and it has been given a picture. Both stay as they were until the next opening */
static HANDLE draw_go, draw_thread;
volatile int graph30_own_drawing = 1;
static hr (*co_init)(void *, u32);
static void (*co_end)(void);

/* A sample has no number of its own. Written by the decoder's thread while nobody else knows the sample, read by the one that draws. */
static struct { void *volatile sample; volatile u32 no; } number[8];
static u32 number_of(void *sample) { for (int i = 0; i < 8; i++) if (number[i].sample == sample) return number[i].no; return 0; }
static void number_is(void *sample, u32 no)
{
  int free = 0;
  for (int i = 7; i >= 0; i--) if (!number[i].sample) free = i;
  for (int i = 0; i < 8; i++) if (number[i].sample == sample) free = i;
  number[free].no = no; FENCE(); number[free].sample = sample;
}

/* Far behind, as after a slow opening, while the decoder has to wait for the renderer: only some pictures are drawn, so that it catches up. Not none: carplay.c and
 * watch() would take that for a decoder that gives nothing. */
enum { BEHIND = 3, BEHIND_DRAWN = 15 };
static int skipped(void) { return whole > BEHIND && I.decoded % BEHIND_DRAWN != 1; }
static hr give_on(void *sample);
static int in_turn(void) { return !apart || loose || cfg_refs < LEAST_REFS; }
int graph30_apart(void) { return apart && laid; }
int graph30_in_turn(void) { return gate && state == G30_PICTURE && current() && in_turn(); }

/* When the last one was seen. If the renderer draws it is when it had taken that one: the one before is on the screen then, and this one follows with the next swap */
static volatile u32 shown_at;
static void seen(u32 no, u32 now) { trace(PATH_SEEN); shown_at = now; ways_seen(no - 1, now); }
static void *renderer(void);
static int on_way;                                     /* drawer() only: a picture went into the display directly and is not seen yet, */
static u32 direct_no;                                  /* this one */
static int readable(const u8 *p, u32 n)                /* all of it; 0 if it is not known */
{
  static int (*is_bad)(const void *, u32);
  if (!is_bad) is_bad = named("IsBadReadPtr");
  return is_bad && !is_bad(p, n);
}
static int plane_is_ours(int closely) { return gate && display == UP && state == G30_PICTURE && (!closely || plane_mode() == PLANE_MODE); }      /* hide() ends `gate` before it touches the display */
static hr draw(void *sample, int newer)                /* by one thread at a time. newer: there is a newer one */
{
  int moved = P.from != 0, may = graph30_apart() && !in_turn() && plane_is_ours(0);      /* may: drawer() is here, and the plane is on */
  u8 *d = 0;
  if ((moved || (may && direct_state >= DIRECT_SOON && I.bytes == 4)) && (I.bytes != 4 || M(sample, 3, u8 **)(sample, &d) < 0 || !d || ((u32)d & 3))) {
    if (moved) { fail("the decoder's picture is not an address", 0); return 0; }
    d = 0;
  }
  if (moved) *(u32 *)d += (u32)P.from;
  trace(newer ? PATH_DRAW_OLDER : PATH_DRAW);
  drawn_since = now_not_0();
  int direct = may && d ? direct_draw(renderer(), *(u32 *)d, plane_is_ours) : 0;
  hr r = direct ? 0 : M(mid.to_mem, 6, void *)(mid.to_mem, sample);
  drawn_since = 0;
  if (direct < 0) { if (moved) *(u32 *)d -= (u32)P.from; return 0; }
  if (direct) { on_way = 1; direct_no = number_of(sample); } else if (!r) seen(number_of(sample), GetTickCount());
  if (!r && !direct && may && d) direct_check(renderer(), *(u32 *)d, readable, plane_is_ours);
  if (moved) *(u32 *)d -= (u32)P.from;
  if (!r) { if (!I.drawn++) LOG("[graph] the renderer has taken the first picture"); I.fails = 0; if (gate && state == G30_READY) state = G30_PICTURE; }
  else { if (!I.fails) LOGE("[graph] the renderer refuses a picture: %x", (unsigned)r); if (ADD(I.fails, 1) >= 30) fail("the renderer does not take the pictures", r); }
  return r;
}
static void drop_waiting(void)                         /* any thread */
{
  ADD(inside, 1);
  void *x = SWAP(waiting, 0), *y = SWAP(older, 0);
  if (x) M(x, 2)(x);
  if (y) M(y, 2)(y);
  ADD(inside, -1);
}
/* ---- which one is next, and when: see WAY_ in internal.h ----
 * SECOND and ORDER need one more of the decoder's four samples: one is drawn, two wait, and the fourth is free for the next picture, once the renderer has let go the one before. What lies in the
 * older one's memory stays only if the stream keeps one picture more than otherwise. It is the first half of a draw alone that reads it.
 * SECOND: a single one waits for a while after the last one, so that it is not seen at the very next refresh, unless another one comes. ORDER does that only with a map, where some 30 a second come,
 * 15 or 50 ms apart. direct.c knows how long; for the renderer it is SECOND_MS: so long after the last one a draw can still begin and be seen after two refreshes, 33 ms. */
enum { SECOND_MS = 27 };
static u32 drawn_no;                                   /* the last one that drawer() took */
static int further(void) { int w = ways_now(); return w == WAY_NEWEST || cfg_refs <= LEAST_REFS || loose ? 0 : w == WAY_SECOND ? 2 : 1; }      /* so many after the last one is the next one; 0: the newest */
static void skip_one(void *x) { if (x) { trace(PATH_SKIPPED); M(x, 2)(x); } }
/* 0: none is there, or, with *wait, not yet. Whatever comes out belongs to the caller. *newer: a newer one is left */
static void *next_picture(int *wait, int *newer)
{
  u32 now = GetTickCount(), rest = direct_rest();
  int by = further();
  *wait = *newer = 0;
  if (by) {
    void *o = older, *w = waiting;                     /* only their numbers are looked at: they are not ours yet */
    if (o && (int)(number_of(o) - drawn_no) >= by) {
      o = SWAP(older, 0);
      if (o && (int)(number_of(o) - drawn_no) > 0) { *newer = waiting != 0; return o; }
      skip_one(o);
    } else if (w && (int)(number_of(w) - drawn_no) == 1 && (by == 2 || !ways_many(now)) && now - shown_at < (rest ? rest : SECOND_MS)) { *wait = 1; return 0; }
  }
  void *x = SWAP(waiting, 0);
  skip_one(SWAP(older, 0));
  return x;
}
static DWORD drawer(void *number)
{
  u32 mine = (u32)number;
  int has_com = co_init(0, 0) >= 0;                      /* the decoder's own thread, which gave the pictures to the renderer so far, has it too */
  direct_begin();
  while (mine == draw_run) {
    ADD(inside, 1); ADD(drawing, 1);                   /* before it takes the picture: whoever sees neither of them finds none that is on its way */
    int wait, newer;
    void *x = next_picture(&wait, &newer);
    int none = !x;
    on_way = 0;
    if (x && gate && mine == draw_run) { drawn_no = number_of(x); draw(x, newer); }
    if (x) M(x, 2)(x);
    if (on_way) { u32 at = direct_seen(plane_is_ours); if (at) seen(direct_no, at); }      /* the decoder has its sample back meanwhile */
    ADD(drawing, -1); ADD(inside, -1);
    if (wait) Sleep(1); else if (none) WaitForSingleObject(draw_go, 100);
  }
  direct_end();
  if (has_com) co_end();
  return 0;
}
static void drawer_start(void)                         /* graph thread, before the filters run */
{
  apart = 0;
  drawn_no = 0;
  if (!graph30_own_drawing) { LOG("[graph] the decoder draws its pictures itself, one after the other"); return; }
  if (!draw_go) draw_go = CreateEventW(0, 0, 0, 0);
  if (draw_go) draw_thread = thread_start("drawing", drawer, (void *)ADD(draw_run, 1), 128 * 1024, DRAW_PRIORITY);
  if (draw_thread) apart = 1; else LOGE("[graph] no thread for the drawing, error %u: the decoder does it itself", GetLastError());
}
/* The picture is laid down, and the decoder goes on; or it waits until it is drawn. */
static void lay_down(void *sample, int wait)
{
  M(sample, 1)(sample);
  laid = 1;
  void *old = SWAP(waiting, sample);
  if (old && further()) old = SWAP(older, old);
  skip_one(old);
  SetEvent(draw_go);
  while (wait && gate && (waiting || (FENCE(), drawing))) Sleep(1);      /* in this order, the other way round than drawer() */
}
OURS hr m_picture(void *s, void *sample)
{
  (void)s;
  ADD(inside, 1);
  hr r = give_on(sample);
  ADD(inside, -1);
  return r;
}
static hr give_on(void *sample)
{
  if (!sample) return E_PTR;
  trace(PATH_OUT);
  I.decoded++;
  number_is(sample, ways_out(GetTickCount()) + 1);     /* from 1 on: 0 is none */
  if (!I.bytes) { I.bytes = (u32)M(sample, 11)(sample); LOG("[graph] the first picture has come out of the decoder: it holds %u bytes", I.bytes); }
  if (!gate) return 0;
  int wait = in_turn();
  if (wait && skipped()) return 0;
  if (!apart) return draw(sample, 0);
  lay_down(sample, wait || I.decoded == 1);            /* what the renderer says about it is counted in draw(); the decoder would end for good if it heard of it */
  return 0;
}
OURS hr m_pictures(void *s, void **a, int n, int *done) { if (!a || !done) return E_PTR; *done = 0; for (int i = 0; i < n; i++) { hr r = m_picture(s, a[i]); if (r) return r; ++*done; } return 0; }
DOOR(m_ask) DOOR(m_join) DOOR(m_part) DOOR(m_peer) DOOR(m_type) DOOR(m_info) DOOR(m_way) DOOR(m_name) DOOR(m_takes) DOOR(m_types) DOOR(m_inside)
DOOR(m_end) DOOR(m_flush) DOOR(m_flushed) DOOR(m_noalloc) DOOR(m_alloc) DOOR(m_wants) DOOR(m_picture) DOOR(m_pictures)

static void tables(void)
{
  void *a[19] = { D(s_ask), D(s_hold), D(s_drop), D(s_data), D(s_size), D(s_notime), D(s_yes), D(s_key), D(s_yes), D(s_no), D(s_yes), D(s_size), D(s_yes), D(s_type), D(s_yes), D(s_first), D(s_yes), D(s_number), D(s_yes) };
  void *b[18] = { D(o_ask), D(o_one), D(o_one), D(o_not), D(o_not), D(o_part), D(o_peer), D(o_type), D(o_info), D(o_way), D(o_name), D(o_takes), D(o_not), D(o_not), D(o_ok), D(o_ok), D(o_ok), D(o_ok) };
  void *c[18] = { D(m_ask), D(o_one), D(o_one), D(o_not), D(m_join), D(m_part), D(m_peer), D(m_type), D(m_info), D(m_way), D(m_name), D(m_takes), D(m_types), D(m_inside), D(m_end), D(m_flush), D(m_flushed), D(o_ok) };
  void *d[9] = { D(m_ask), D(o_one), D(o_one), D(m_noalloc), D(m_alloc), D(m_wants), D(m_picture), D(m_pictures), D(o_ok) };
  memcpy(frame_vt, a, sizeof a); memcpy(src_vt, b, sizeof b); memcpy(mid_vt, c, sizeof c); memcpy(mem_vt, d, sizeof d);
  src.vt = src_vt; mid.pin = mid_vt; mid.mem = mem_vt;
}

/* ---- joining and letting go, on the graph thread ---- */
static hr (*co_make)(const guid *, void *, u32, const guid *, void *);
static struct { int com; HANDLE dll[2]; void *graph, *dec, *ren, *din, *dout, *rin, *dmem; } G;
static void *renderer(void) { return G.ren; }

/* as it is registered; otherwise straight from the unit's own file, and nothing is written in the registry */
static int make(const guid *c, const wchar_t *file, int i, void **out)
{
  hr (*get)(const guid *, const guid *, void *);
  void *fac = 0;
  *out = 0;
  hr r = co_make(c, 0, 1, &IFILTER, out);
  if (r >= 0 && *out) return 1;
  LOG("[graph] %S is not registered (%x): taken from the file", file, (unsigned)r);
  *out = 0;
  if (!(G.dll[i] = LoadLibraryW(file)) || !(get = GetProcAddressW(G.dll[i], L"DllGetClassObject"))) return 0;
  r = get(c, &IFACTORY, &fac);
  if (r < 0 || !fac) return 0;
  r = M(fac, 3, void *, const guid *, void *)(fac, 0, &IFILTER, out);
  let_go(&fac);
  return r >= 0 && *out;
}
static void *pin(void *filter, u32 way)
{
  void *e = 0, *p;
  u32 n, d;
  if (M(filter, 10, void *)(filter, &e) < 0 || !e) return 0;
  for (int i = 0; i < 8; i++) {
    p = 0; n = 0;
    if (M(e, 3, u32, void *, u32 *)(e, 1, &p, &n) || !p) break;
    d = 9;
    if (M(p, 9, u32 *)(p, &d) >= 0 && d == way) { let_go(&e); return p; }
    let_go(&p);
  }
  let_go(&e);
  return 0;
}
#define TRY(t, x) do { hr r_ = (x); if (r_ < 0) { fail(t, r_); return 0; } } while (0)
#define HAVE(t, x) do { if (!(x)) { fail(t, 0); return 0; } } while (0)

/* the stream as the decoder is told of it, and its pictures as it would offer them */
static void stream_type(void)
{
  type(&t_in, &v_in, &H264, 0x31637661, (u32)(P.told * P.h * 3));     /* 'avc1' */
  v_in.w = P.told; v_in.target[2] = v_in.source[2] = (u32)P.told; v_in.target[3] = v_in.source[3] = (u32)P.h;
  type(&t_dec, &v_dec, &NV2X, NV2X_CODE, (u32)P.told * (((u32)P.h + 31) & ~31u) * 3 / 2);
  v_dec.w = P.told;
}

/* What is shown of the stream: `wide` columns and all rows, as large as fits the place, in their own shape. */
static int gcd(int a, int b) { while (b) { int c = a % b; a = b; b = c; } return a; }
static void shape(int wide)
{
  P.wide = wide;
  P.dw = P.pw & ~3; P.dh = (P.dw * P.h / wide) & ~3;       /* the renderer wants multiples of 4 */
  if (P.dh > (P.ph & ~3)) { P.dh = P.ph & ~3; P.dw = (P.dh * wide / P.h) & ~3; }
  int g = gcd(P.dw * P.h, P.dh * wide);
  P.ax = P.dw * P.h / g; P.ay = P.dh * wide / g;
  type(&t_out, &v_out, &NV2X, NV2X_CODE, (u32)wide * (((u32)P.h + 31) & ~31u) * 3 / 2);
  v_out.w = wide; v_out.ax = (u32)P.ax; v_out.ay = (u32)P.ay;
  rows = P.dh;
}
static hr join(void)                                   /* the decoder to the renderer, in the shape that is set */
{
  STEP("joining the decoder to the renderer: %d columns, %d rows", P.wide, P.h);
  hr r = M(G.dout, 3, void *, const media_type *)(G.dout, &mid.pin, 0), q;
  if (r >= 0) return r;
  q = M(G.dout, 3, void *, const media_type *)(G.dout, &mid.pin, &t_dec);
  LOG("[graph] joining: %x without a type, %x with the decoder's", (unsigned)r, (unsigned)q);
  return q;
}
static int build(void)
{
  HANDLE o = LoadLibraryW(L"ole32.dll");
  u32 lines = (u32)(P.h + 31) & ~31u;
  void *x;
  HAVE("ole32.dll is missing", o);
  co_init = GetProcAddressW(o, L"CoInitializeEx"); co_end = GetProcAddressW(o, L"CoUninitialize");
  co_make = GetProcAddressW(o, L"CoCreateInstance"); co_alloc = GetProcAddressW(o, L"CoTaskMemAlloc");
  HAVE("COM is missing", co_init && co_end && co_make && co_alloc);
  hr r = co_init(0, 0);
  LOG("[graph] COM on this thread: %x", (unsigned)r);
  if (r >= 0) G.com = 1; else if (r != (hr)0x80010106) TRY("COM does not start", r);
  r = co_make(&C_GRAPH, 0, 1, &IGRAPH, &G.graph);
  if (r >= 0 && !G.graph) r = (hr)0x80004005;
  TRY("no filter graph can be made", r);
  HAVE("the unit's decoder is not found", make(&C_DEC, L"\\Windows\\DecoderFilterH264.dll", 0, &G.dec));
  if (ask(G.dec, &IBAG, &x) >= 0 && x) {               /* the number is pointed at */
    u32 one = 1, v[4] = { 0, 0, 0, 0 };
    v[2] = (u32)&one;
    r = M(x, 4, const wchar_t *, void *)(x, L"DecMode", v);
    let_go(&x);
    LOG("[graph] the decoder's mode is set: %x", (unsigned)r);
  }
  HAVE("the unit's renderer is not found", make(&C_REN, L"\\Windows\\DTDVideoRenderer.dll", 1, &G.ren));
  TRY("the decoder does not go into the graph", M(G.graph, 3, void *, const wchar_t *)(G.graph, G.dec, L"AA+ H264"));
  TRY("the renderer does not go into the graph", M(G.graph, 3, void *, const wchar_t *)(G.graph, G.ren, L"AA+ picture"));
  HAVE("the decoder has no way in", G.din = pin(G.dec, 0));
  stream_type();
  STEP("the decoder is given the stream's type: %dx%d, told as %d wide", P.w, P.h, P.told);
  r = M(G.din, 4, void *, const media_type *)(G.din, &src, &t_in);
  if (r < 0 && P.told != P.w) {
    LOG("[graph] the decoder does not take a stream told as %d wide (%x); now the true width", P.told, (unsigned)r);
    P.told = P.w; stream_type();
    r = M(G.din, 4, void *, const media_type *)(G.din, &src, &t_in);
  }
  TRY("the decoder does not take the stream", r);
  src.peer = G.din; M(G.din, 1)(G.din);
  LOG("[graph] the decoder takes a stream of %dx%d, told as %d wide", P.w, P.h, P.told);
  HAVE("the decoder has no way out", G.dout = pin(G.dec, 1));
  HAVE("the renderer has no way in", G.rin = pin(G.ren, 0));
  mid.to = G.rin;
  TRY("the renderer takes no pictures from memory", ask(G.rin, &IMEMIN, &mid.to_mem));
  r = join();
  LOG("[graph] the decoder offers %ux%u, %u bytes a picture, type %x; joined to the renderer: %x", I.offered[1], I.offered[2], I.offered[3], I.offered[0], (unsigned)r);
  if (r < 0 && contended) { fail("another player still has the decoder, and the renderer does not join", r); return 0; }     /* and so the decoder is never run beside it */
  TRY("the renderer does not take the stream", r);
  /* seen in a car when another program had just been ended with its picture up: half the width, and no joining */
  HAVE("the decoder offers another size than the stream's", !I.offered[1] || (I.offered[1] == (u32)P.told && I.offered[2] >= (u32)P.h && I.offered[2] <= lines));
  TRY("the decoder takes no pictures from memory", ask(G.din, &IMEMIN, &G.dmem));
  return 1;
}
/* All that may touch the display waits until the plane is up: place, way of drawing, and the start. Until then the filters are only joined. */
static int begin(void)
{
  void *x;
  hr r, q;
  if (ask(G.ren, &IBASICV, &x) >= 0 && x) {
    r = M(x, 31, int, int, int, int)(x, 0, 0, P.dw, P.dh);     /* left, top, width, height */
    let_go(&x);
    LOG("[graph] the picture's place 0,0 %dx%d, shape %d:%d: %x", P.dw, P.dh, P.ax, P.ay, (unsigned)r);
    TRY("the renderer refuses the picture's place", r);
  }
  if (ask(G.ren, &IWINDOW, &x) >= 0 && x) {            /* 0, then 5, as the unit's players set it */
    int got = -1;
    r = M(x, 9, int)(x, 0); q = M(x, 9, int)(x, 5);
    M(x, 10, int *)(x, &got);
    let_go(&x);
    LOG("[graph] the way of drawing: %x %x, now %d", (unsigned)r, (unsigned)q, got);
  }
  drawer_start();
  STEP("the decoder gets ready");
  TRY("the decoder does not get ready", M(G.dec, 5)(G.dec));     /* each filter by itself: the graph's own start stood still on such a unit */
  STEP("the renderer gets ready");
  TRY("the renderer does not get ready", M(G.ren, 5)(G.ren));
  STEP("the decoder runs");
  TRY("the decoder does not run", M(G.dec, 6, u32, u32, u32)(G.dec, 0, 0, 0));
  STEP("the renderer runs");
  TRY("the renderer does not run", M(G.ren, 6, u32, u32, u32)(G.ren, 0, 0, 0));
  return 1;
}
enum { INSIDE_MS = 500, INSIDE_POLL_MS = 5 };
static int left_behind;                                /* filters have been left as they were: the decoder stays open for as long as this program is there */
static int down(void)                                  /* the renderer first: it lets go of a decoder that waits in it. 1: all is given back, and nothing was left behind earlier */
{
  int drawn = 1;                                       /* drawer() has ended, or there was none */
  gate = 0; FENCE();
  ADD(draw_run, 1);                                    /* it ends after the picture that it is drawing */
  if (draw_go) SetEvent(draw_go);
  if (G.ren) M(G.ren, 4)(G.ren);
  if (draw_thread) { drawn = !WaitForSingleObject(draw_thread, INSIDE_MS); CloseHandle(draw_thread); draw_thread = 0; }
  drop_waiting();
  if (G.dec && drawn) M(G.dec, 4)(G.dec);              /* only now: it does not know that drawer() reads its memory, and may give that back. If that goes on, it is left running */
  for (int i = 0; inside && i < INSIDE_MS / INSIDE_POLL_MS; i++) Sleep(INSIDE_POLL_MS);
  drop_waiting();                                      /* laid down when drawer() had ended already */
  if (inside || !drawn) {                              /* never seen. What it is using is not given back then */
    fail("a picture is still on its way through the filters", 0);
    memset(&G, 0, sizeof G); src.peer = 0; mid.to = 0; mid.to_mem = 0;
    left_behind = 1;
    return 0;
  }
  if (G.graph) { if (G.rin) M(G.graph, 9, void *)(G.graph, G.rin); if (G.dout) M(G.graph, 9, void *)(G.graph, G.dout); if (G.din) M(G.graph, 9, void *)(G.graph, G.din); }
  let_go(&src.peer);
  if (G.graph && G.ren) M(G.graph, 4, void *)(G.graph, G.ren);
  if (G.graph && G.dec) M(G.graph, 4, void *)(G.graph, G.dec);
  let_go(&mid.to_mem); let_go(&G.dmem); let_go(&G.rin); mid.to = 0; let_go(&G.dout); let_go(&G.din); let_go(&G.ren); let_go(&G.dec); let_go(&G.graph);
  if (G.com) co_end();
  G.com = 0;
  BOOL (*let)(HANDLE) = named("FreeLibrary");
  for (int i = 0; i < 2; i++) { if (G.dll[i] && let) let(G.dll[i]); G.dll[i] = 0; }
  return !left_behind;
}

/* ---- on the screen and off it ---- */
static int hide(void)                                  /* any thread. The renderer lock covers the transition; 1: the display has left the picture's mode */
{
  frame *old = 0;
  int was = gate || ours();                            /* what waits for its place is kept: the phone is often faster than the window */
  gate = 0; FENCE();                                   /* first, and without the lock: a thread that is stuck in show is not waited for */
  int mine_ = !pm || take(pm, 150);
  if (state == G30_PICTURE) state = G30_READY;
  if (mine_ && ours()) { int left = plane_hide(mode); LOG("[graph] the picture is taken off the screen: the display %s", left ? "is as it was" : "does NOT leave its mode yet"); if (left) note(NOTE_JOINED); }
  int off = mine_ && !ours();
  if (mine_ && pm) ReleaseMutex(pm);
  if (was && qm && take(qm, 50)) { if (current()) { old = take_all(); need_key = 1; } ReleaseMutex(qm); drop_list(old); }
  return off;
}
static int show(int old)
{
  int ok = 0;
  if (!take(pm, 150)) return 0;
  up_w = want_w; FENCE();
  up_x = want_x; up_y = want_y; up_h = want_h; FENCE();
  if (display == OFF && gate && up_w > 0 && up_w == want_w && plane_mode() == old) {     /* the camera may have come since: its surface is the same one */
    mode = old; display_to(RISING); FENCE();
    note(old);
    ok = plane_show(old, up_x, up_y, up_w, up_h);
    LOG("[graph] the picture is put on the screen at %d,%d %dx%d, the mode was %d: %s", up_x, up_y, up_w, up_h, old, ok ? "up" : "refused, and undone");
    if (ok && gate) { been_up = 1; up_at = GetTickCount(); up_fed = I.fed; display_to(UP); }
    else { if (plane_hide(old)) note(NOTE_JOINED); ok = 0; }      /* a hide that came meanwhile wins */
  }
  if (!ok) gate = 0;
  ReleaseMutex(pm);
  return ok;
}
/* What plane_hide has left up is taken away once the display is in its old mode again, or in ours, if that is what the camera gives back: then it is
 * put back from here. Any thread but Qt's, now and then. */
void graph30_tidy(void)
{
  if (display != COVERED) return;
  int m = plane_mode();
  if ((m != mode && m != PLANE_MODE) || !take(pm, 150)) return;
  if (display == COVERED) { plane_hide(mode); LOG("[graph] the display is in mode %d again: what was left of the picture %s", m, display == COVERED ? "stays for now" : "is taken away"); }
  ReleaseMutex(pm);
}
/* The filters are let go while something else has the display. Kept ones refused the pictures afterwards, eight times of eighteen in aaayd's car, and
 * new ones took them every time. Nothing is joined again here: once the old mode is back graph30_wants_key says so, and carplay.c begins anew. */
static void part(int m)                                /* graph thread */
{
  if (filters == PARTED || ours()) return;
  STEP("letting the filters go, as the display is in mode %d", m);
  enter(); int all = down(); leave();
  filters = PARTED; waits = m;
  if (all) note(NOTE_GONE);                            /* else the decoder is still open, and is left alone until the unit has restarted */
}
int graph30_covered(void) { return display == COVERED; }          /* until graph30_tidy has seen the display given back */
/* Is the display somebody else's now? After our picture has been up, any other mode than the one from before it may be the camera's, for however long
 * it stays. It may also be a new one of the car's own. That is not guessed: when CarPlay is asked for from the beginning, by the user or by an iPhone
 * that connects (graph30_anew), the mode that is there then counts as the car's own. */
static int others(int m) { return m == PLANE_MODE || m == FILM_MODE || display == COVERED || (been_up && m != mode); }
void graph30_anew(void) { if (display == OFF) been_up = 0; }
/* It is fed and shows nothing: that is the end of this try. If nothing even came out, the width it was told may be why. */
enum { SILENT_FED = 10, SILENT_MS = 6000 };
static void watch(u32 t)
{
  if (filters != RUNNING || state != G30_READY || I.fed - up_fed < SILENT_FED || t - up_at <= SILENT_MS) return;
  FENCE();
  if (!gate) return;                                   /* hide() on another thread is just taking the picture away: it ends `gate` before it changes `state`. Found by kaamo5 (Lysview) */
  if (P.w == ODD_WIDTH && !I.decoded) { tell_true = !tell_true; LOG("[graph] nothing came out of the decoder: the next try tells it %s", tell_true ? "the true width" : "the other width"); }
  fail("pictures go into the decoder and none comes out", 0);
}
/* each round of the graph thread: is the picture wanted, may it be up, and is the display still ours */
static void guard(void)
{
  static u32 looked;
  u32 t = GetTickCount();
  int s = state, m;
  if (!want_w) { if (ours() || gate) hide(); return; }
  if (ours() && (want_x != up_x || want_y != up_y || want_w != up_w || want_h != up_h)) hide();
  if (t - looked < 100) return;                        /* the display tells nobody that its mode has changed: it has to be read */
  looked = t;
  m = plane_mode();
  if (ours()) {
    if (m != PLANE_MODE) { LOG("[graph] the display went to mode %d: the picture steps aside", m); hide(); part(m); }
    else watch(t);
    return;
  }
  if (s != G30_READY && s != G30_PICTURE) return;
  if (m < 0 || m == PLANE_MODE || m == FILM_MODE || m != mode) {
    if (waits != m) { waits = m; LOG("[graph] the display is in mode %d, which is another's: the picture waits", m); }
    return;
  }
  waits = NOBODY;
  if (need_key || filters == PARTED || display == COVERED || !current()) return;      /* and the gate stays closed: nothing may reach the renderer before its plane is up */
  if (!I.plane_told) { I.plane_told = 1; STEP("the plane comes up"); return; }     /* that took time: the mode is read anew before anything is shown */
  gate = 1; FENCE();
  show(m);
  if (!want_w) hide();
}
int graph30_wants_key(void)
{
  u32 t = GetTickCount();
  int s = state;
  if (!want_w || (!need_key && filters != PARTED) || waits != NOBODY || !current() || (s != G30_READY && s != G30_PICTURE)) { key_since = 0; return 0; }
  if (!key_since) { key_since = t ? t : 1; return 0; }
  if (t - key_since < 1000 || (key_asked && t - key_asked < 3000)) return 0;
  if (++key_asks > 5) { fail("the phone sends no whole picture", 0); return 0; }
  key_asked = t ? t : 1;
  return 1;
}
void graph30_place(int x, int y, int w, int h)
{
  if (w <= 0 || h <= 0) {
    want_w = 0;
    if (qev) SetEvent(qev);                 /* the graph thread hides without blocking Qt */
    if (!thread) hide();
    return;
  }
  want_w = 0; FENCE(); want_x = x; want_y = y; want_h = h; FENCE(); want_w = w; FENCE();
  if (qev) SetEvent(qev);
}

static DWORD run(void *unused)
{
  frame *x;
  int fresh = 1;
  u32 bad = 0;
  (void)unused;
  note(NOTE_JOINED);
  enter();
  if (build()) { leave(); if (state == G30_OPENING) state = G30_READY; LOG("[graph] joined; nothing is started and the display is untouched"); } else leave();
  while (!quit && state != G30_FAILED) {
    guard();
    if (!gate || display != UP) { fresh = 1; WaitForSingleObject(qev, 100); continue; }
    if (filters == JOINED) { enter(); int k = begin(); leave(); if (!k) break; filters = RUNNING; LOG("[graph] the filters run"); continue; }
    if (!take(qm, 1000)) continue;
    if ((x = current() ? head : 0)) { head = x->next; if (!head) tail = 0; count--; whole -= !x->more; bytes -= x->n; x->next = 0; }
    ReleaseMutex(qm);
    if (!x) { WaitForSingleObject(qev, 100); continue; }
    if (fresh && !x->key) { drop(x); need_key = 1; continue; }
    x->first = (u8)fresh; fresh = 0;
    if (!I.fed) STEP("the first picture goes into the decoder: %u bytes", x->n);
    if (!x->more) ways_in(x->came, x->due);
    trace(PATH_IN);
    enter(); hr r = M(G.dmem, 6, void *)(G.dmem, x); leave();
    trace(PATH_BACK);
    if (r && !x->more) ways_refused();
    drop(x); I.fed++;
    if (r) bad++; else bad = 0;
    if (r && bad == 1) LOGE("[graph] the decoder refuses a picture: %x", (unsigned)r);
    if (bad >= 30) fail("the decoder does not take the pictures", r);
  }
  hide();
  STEP("letting the filters go");
  enter(); int all = down(); leave();
  if (all && !ours()) note(NOTE_GONE);
  LOG("[graph] the filters are let go: %u pictures went in, %u came out, %u were taken by the renderer; %u whole ones, %u unreadable, queue full %u times, %u in parts",
      I.fed, I.decoded, I.drawn, I.key, I.odd, I.overflow, I.pieces);
  SetEvent(gone);
  return 0;
}

static int close_thread(void)
{
  if (!thread) return 1;
  quit = 1; SetEvent(qev);
  if (WaitForSingleObject(gone, CLOSE_MS)) { fail("one of the unit's filters does not answer", 0); return 0; }
  CloseHandle(thread); thread = 0;
  if (state != G30_FAILED) state = G30_NONE;
  if (!own_events && !contended && events_there()) { own_events = 1; LOG("[graph] the decoder's events stay behind in this program: they say nothing from now on"); }
  return 1;
}

int graph30_open(int w, int h, int from, int wide, int pw, int ph)
{
  static int told;
  frame *old;
  int m;
  if (ended || !ready() || !take(cm, 200)) return 0;
  hide();
  if ((thread && !close_thread()) || ours()) { ReleaseMutex(cm); LOGE("[graph] the last try has not let go yet"); return 0; }
  why[0] = 0; state = G30_NONE;
  if (inside) { fail("a picture of the last run has never come back from the filters", 0); ReleaseMutex(cm); return 0; }      /* the next one would be waited for without an end */
  apart = laid = 0;
  m = plane_mode();
  LOG("[graph] %dx%d, columns %d to %d, for a place of %dx%d; the display's mode is %d", w, h, from, from + wide, pw, ph, m);
  if (others(m)) { ReleaseMutex(cm); LOG("[graph] so the car itself has a picture up: its decoder is left alone"); return -1; }
  if (ihu_file_exists(LEFT_OPEN)) { ReleaseMutex(cm); if (!(told & 1)) LOGE("[graph] a program has ended with the decoder open: it is left alone until the unit has restarted"); told |= 1; return -1; }
  told &= ~2;
  if (plane_state != 1) { fail("the display's library is not as expected", 0); ReleaseMutex(cm); return 0; }
  if (w < 16 || h < 16 || w > 1920 || h > 1088 || from < 0 || wide < 16 || from + wide > w || ((from | wide) & 1) || pw < 16 || ph < 16 || pw > 768 || ph > 1024) {
    fail("a size that cannot be", 0); ReleaseMutex(cm); return 0;
  }
  contended = 0; player_gone = 0;
  if (events_there()) {
    int r = factory_stop();
    if (r < 0) { fail("the unit's own player does not end", 0); ReleaseMutex(cm); return 0; }
    contended = !r; player_gone = r;
  }
  if (ended) { ReleaseMutex(cm); return 0; }           /* the program ends meanwhile */
  m = plane_mode();                                    /* ending that player may have changed it */
  if (others(m)) { ReleaseMutex(cm); LOG("[graph] the display's mode is %d now: the decoder is left alone", m); return -1; }
  mode = m;                                      /* do not overwrite a mode change during joining */
  P.w = w; P.h = h; P.from = from; P.pw = pw; P.ph = ph;
  P.told = w == ODD_WIDTH && !tell_true ? TOLD_WIDTH : w;
  shape(wide);
  memset(&I, 0, sizeof I);
  memset((void *)number, 0, sizeof number); ways_anew();
  tables();
  gate = quit = 0; filters = JOINED; busy = drawn_since = 0; waits = NOBODY; key_since = key_asked = key_asks = 0;
  if (!take(qm, 100)) { fail("the queue is held", 0); ReleaseMutex(cm); return 0; }
  old = 0;
  if (current() || due_w != w || due_h != h) { old = take_all(); begin_stream(w, h); }      /* nobody has said that it comes: what is there is of another one */
  I.sw = cfg_w; I.sh = cfg_h;
  mine = stream_no; state = G30_OPENING; FENCE();
  ReleaseMutex(qm);
  drop_list(old);
  ResetEvent(gone);
  if (!(thread = thread_start("graph", run, 0, 128 * 1024, 251))) { fail("no thread", 0); ReleaseMutex(cm); return 0; }
  for (u32 t = GetTickCount(); state == G30_OPENING && GetTickCount() - t < SLOW_MS; ) Sleep(10);
  m = graph30_state();
  ReleaseMutex(cm);
  if (m == G30_OPENING) fail("the unit's filters do not answer while they are joined", 0);
  return m == G30_READY || m == G30_PICTURE;
}

int graph30_close(void)
{
  int r;
  frame *old = 0;
  hide();
  if (qm && take(qm, 50)) {                 /* release frames queued before a place existed */
    if (current()) { old = take_all(); need_key = 1; }
    ReleaseMutex(qm);
    drop_list(old);
  }
  if (!cm) return 1;
  if (!take(cm, 200)) return 0;
  r = close_thread();
  if (r) { rows = 0; if (filters == PARTED) filters = JOINED; player_gone = 0; }
  ReleaseMutex(cm);
  return r && hide();
}

int graph30_end(void) { ended = 1; want_w = 0; int r = graph30_close(); graph30_tidy(); return r && !inside; }      /* inside: drawer() has not come back from the renderer, see down() */
