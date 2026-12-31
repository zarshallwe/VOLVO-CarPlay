/* carplay.c - the phone's CarPlay picture in full view, from the unit's own programs.
 *
 * The unit's DiPO.exe talks to the iPhone. It tells the phone how large the picture may be, puts the H.264 it gets into shared memory
 * (the "ring"), from where the unit's player takes it, and hands touches on. The menu tells it with one call what is on the screen.
 * So nothing of that is done again here. This
 *   1. writes a larger picture size (the unit has 748 x 480) to where DiPO.exe takes it from when an iPhone connects,
 *   2. makes the menu's call "CarPlay is on the screen" while the app is on the screen, so that the phone sends its picture,
 *   3. reads along in the ring, gives the pictures to a decoder of our own (video.c), and keeps large ones from the unit's player, and
 *   4. tells DiPO.exe where the picture is, and which finger is meant for it.
 * An iPhone that was connected before the app was opened was told the unit's size. If the app asks for it, it is made to connect once more: rejoin30.c.
 * Everything is in memory: when the unit restarts, it is as it was. No file or setting of the unit is changed.
 *
 * All places and names below were read out of the programs of an IHU 3.2, and of a 3.0. Before anything is written, the code of the running
 * DiPO.exe is compared with those by a checksum; with one that is not in BUILDS, this does nothing. */
#include "car.h"
#include "h264.h"

volatile unsigned carplay_sum;
volatile int carplay_plane, carplay_lent, carplay_route, carplay_link, carplay_size, carplay_live, carplay_x, carplay_y, carplay_w, carplay_h;
static volatile int wanted, full, new_size, presses, may_under;      /* from the page */
volatile int ending;

/* ---- DiPO.exe's memory. It is always loaded at 0x10000 ---- */
enum { CODE = 0x1E000, CODE_BYTES = 0x1A000 };         /* the functions that were read */
static const car car_32;
enum { PLACES = 9 };                                   /* from status to stream: looked for in its code */
/* DiPO.exe code checksums: FNV-1a over 32-bit words of VA 0x1E000..0x37FFF (ImageBase 0x10000), read via ReadProcessMemory.
 * 0x4971FD1F: IHU 3.2 of the V90CC test car; places.ui (import table slot of dipo_command_request_ui) is 0xBF124 -> cluster map supported.
 * 0x0F5D5C05: offsets found by zengchao0215 (Lysview PR #2); in THIS branch places.ui is deliberately 0, so cluster map refuses cleanly (DIM_OTHER)
 *             rather than writing an unverified import slot. Main-screen full-view size still applies if checksum matches.
 * 0xD9E75D0D: IHU 3.0 (kaamo5); kind car_30 uses the video plane, cluster map not enabled here (LIBRARY[].map=0 for CODE_30). */
static const places BUILDS[] = {
  { 0x4971FD1F, 0xC2ADC, 0xD038C, 0xD0390, 0xD0398, 0xD03A8, 0xD03AC, 0xD03B9, 0xD03BC, 0xD03ED, 0xBF124, 0x3C, 0x2C, 6, 3, 45, &car_32 },
  { 0x0F5D5C05, 0xC2ACC, 0xD037C, 0xD0380, 0xD0388, 0xD0398, 0xD039C, 0xD03A9, 0xD03AC, 0xD03DD, 0, 0x3C, 0x2C, 6, 3, 45, &car_32 },      /* found by zengchao0215 (Lysview, pull request 2) */
  { 0xD9E75D0D, 0xBBA60, 0xC9150, 0xC9154, 0xC915C, 0xC916C, 0xC9170, 0xC917D, 0xC9180, 0xC91B1, 0, 0x34, 0x24, 4, 2, 30, &car_30 },      /* an IHU 3.0, found by kaamo5 */
};
const places *build = BUILDS;                          /* the right one from known() on */
static unsigned drawn(void) { return screen_drawn; }
/* video.c and screen.c: an IHU 3.2. It stands here for the compiler to see what is in it, see run() */
enum { END_ROUNDS = 250 };                             /* 5 s. More than call() needs to take a call back: if the app is gone before, DiPO.exe waits for its second signal for ever */
static const picture_way video_way = { 0, 15, 3000, 0, END_ROUNDS, video_start, video_push, video_room, video_stop, video_closed, drawn, 0, 0, 0, 0, 0, 0, 0, 0, 0 };
static const picture_way *its_way = &video_way;        /* the one of the unit that runs */
static const u32 unit_size[6] = { 748, 480, 134, 86, 8, 60 };
/* 748x856 px at 134x153 mm, 45 fps main screen in this branch (upstream main later raised it to 60; WH keeps 45 alongside the 30 fps 111 map).
 * Both first-connect settings and the library's next-connection list are written so touch scaling and stream dimensions stay consistent. */
static u32 our_size[6] = { FULL_W, FULL_H, 134, 153, 8, 45 };
static HANDLE dipo;
static u32 dipo_id;
u32 dipo_number(void) { return dipo_id; }
static HANDLE (*open_process)(DWORD, BOOL, DWORD);
static BOOL (*read_memory)(HANDLE, const void *, void *, DWORD, DWORD *), (*write_memory)(HANDLE, void *, const void *, DWORD, DWORD *);

int peek(u32 at, void *to, u32 n)
{
  DWORD got = 0;
  return read_memory(dipo, (const void *)at, to, n, &got) && got == n;
}
u32 word(u32 at) { u32 v = 0; return peek(at, &v, 4) ? v : 0; }
int poke(u32 at, const void *from, u32 n)
{
  DWORD put = 0;
  if (write_memory(dipo, (void *)at, from, n, &put) && put == n) return 1;
  LOGE("[car] writing %u bytes at %x failed, error %u", n, at, GetLastError());
  return 0;
}
int poke_word(u32 at, u32 v) { return poke(at, &v, 4); }
int dipo_peek(u32 at, void *to, u32 n) { return peek(at, to, n); }
int dipo_poke(u32 at, const void *from, u32 n) { return poke(at, from, n); }
HANDLE dipo_process(void) { return dipo; }
u32 dipo_ui;

typedef struct { DWORD size, usage, id, heap, module, threads, parent; LONG priority; DWORD flags; wchar_t exe[260]; DWORD base, key; } process_entry;

static int rival;                                      /* Lysview runs: it writes the same places, and does not know of alone() */
/* which programs run: gives DiPO.exe's number, and tells the log who has come and gone */
static u32 programs(void)
{
  static HANDLE (*snapshot)(DWORD, DWORD);
  static BOOL (*done)(HANDLE), (*first)(HANDLE, void *), (*next)(HANDLE, void *);
  static process_entry p;
  static struct { u32 id; int there; wchar_t exe[32]; } have[96];
  static int n, before;
  static const wchar_t name[] = L"dipo.exe", other[] = L"lysview.exe";
  u32 id = 0;
  int i;
  if (!snapshot) {
    HANDLE t = dll_load("toolhelp.dll"), core = dll_load("coredll.dll");
    open_process = dll_function(core, "OpenProcess"); read_memory = dll_function(core, "ReadProcessMemory"); write_memory = dll_function(core, "WriteProcessMemory");
    done = dll_function(t, "CloseToolhelp32Snapshot"); first = dll_function(t, "Process32First"); next = dll_function(t, "Process32Next");
    snapshot = dll_function(t, "CreateToolhelp32Snapshot");
  }
  if (!snapshot || !done || !first || !next || !open_process || !read_memory || !write_memory) return 0;
  HANDLE h = snapshot(2 | 0x40000000, 0);              /* programs, without their heaps */
  if (h == INVALID_HANDLE_VALUE) return 0;
  for (i = 0; i < n; i++) have[i].there = 0;
  rival = 0;
  p.size = sizeof p;
  for (int ok = first(h, &p); ok; ok = next(h, &p)) {
    for (i = 0; name[i] && (p.exe[i] | 32) == (name[i] | 32); i++) ;
    if (!name[i] && !p.exe[i]) id = p.id;
    for (i = 0; other[i] && (p.exe[i] | 32) == (other[i] | 32); i++) ;
    if (!other[i] && !p.exe[i]) rival = 1;
    for (i = 0; i < n && have[i].id != p.id; i++) ;
    if (i == 96) continue;
    if (i == n) {
      n++; have[i].id = p.id;
      for (int k = 0; k < 32; k++) if (!(have[i].exe[k] = k < 31 ? p.exe[k] : 0)) break;
      if (before) LOG("[unit] %S has started", have[i].exe);
    }
    have[i].there = 1;
  }
  done(h);
  for (i = 0; i < n; ) if (have[i].there) i++; else { LOG("[unit] %S has ended", have[i].exe); have[i] = have[--n]; }
  before = 1;
  return id;
}

/* Two apps on this core must not both write. The first one has this name for as long as it runs; the unit takes it back when the app ends, however it does. */
static int alone(void)
{
  static HANDLE mine;
  if (mine) return 1;
  HANDLE unit = LoadLibraryW(L"coredll.dll");          /* asked for by name: no app that ran in a car has needed it, and an app that needs what is not there does not start */
  void (*clear)(DWORD) = unit ? GetProcAddressW(unit, L"SetLastError") : 0;
  if (!clear) return 1;                                /* an old 183 would look like another app */
  clear(0);
  HANDLE h = CreateMutexW(0, 0, L"CarPlayCoreOwner");
  if (h && GetLastError() == 183) { CloseHandle(h); return 0; }
  mine = h;
  return 1;
}

enum { PART = 1024 };
static u32 part[PART];                                 /* of the code; for the two below */
int checksum(u32 at, u32 bytes, u32 *sum)              /* FNV-1a over 32-bit words. 0: it cannot be read */
{
  *sum = 0x811C9DC5u;
  for (u32 n; bytes; at += n, bytes -= n) {
    n = bytes < sizeof part ? bytes : sizeof part;
    if (!peek(at, part, n)) { LOGE("[car] DiPO.exe cannot be read at %x, error %u", at, GetLastError()); return 0; }
    for (u32 i = 0; i < n / 4; i++) *sum = (*sum ^ part[i]) * 0x01000193u;
  }
  return 1;
}

/* Which build runs, by the checksum of its code. That does not say whether our places are right for it. But its code has the address of each of
 * them, as whole words, wherever it uses one (4 to 19 times each in 4971FD1F). So a build of which one is not there is left alone too. */
static int known(void)
{
  u32 sum, seen[PLACES] = { 0 };
  const places *b = BUILDS, *end = BUILDS + sizeof BUILDS / sizeof *BUILDS;
  if (!checksum(CODE, CODE_BYTES, &sum)) return LINK_CLOSED;
  carplay_sum = sum;
  while (b < end && b->sum != sum) b++;
  if (b == end) { LOGE("[car] this DiPO.exe is another one: %x. Nothing is changed", sum); return LINK_OTHER; }
  for (u32 at = CODE; at < CODE + CODE_BYTES; at += sizeof part) {
    if (!peek(at, part, sizeof part)) { LOGE("[car] DiPO.exe cannot be read at %x, error %u", at, GetLastError()); return LINK_CLOSED; }
    for (int i = 0; i < PART; i++) for (int k = 0; k < PLACES; k++) seen[k] += part[i] == (&b->status)[k];
  }
  LOG("[car] this DiPO.exe is %x; its code has our places %u %u %u %u %u %u %u %u %u times", sum, seen[0], seen[1], seen[2], seen[3], seen[4], seen[5], seen[6], seen[7], seen[8]);
  for (int k = 0; k < PLACES; k++) if (!seen[k]) { LOGE("[car] it does not use %x. Nothing is changed", (&b->status)[k]); return LINK_OTHER; }
  const picture_way *its = b->kind->way;
  LOG("[car] an %s", b->kind->name);
  if (its->under && !may_under) { LOGE("[car] its picture lies under the window, and this app's page is not made for that. Nothing is changed"); return LINK_OTHER; }
  build = b; dipo_ui = b->ui; our_size[5] = b->fps; its_way = its;
  if (its->found) its->found();
  if (its->fps) our_size[5] = its->fps();
  carplay_plane = its->under;
  return LINK_READY;
}

/* ---- the call that the menu makes. The menu's programs call each other through shared memory: a number of the function and its
 * arguments go into the callee's queue, and two events are set: one for a callee that is in a call already, one that wakes it. After the
 * answer it waits, without a limit, for the first event once more, and does nothing else until then: no iPhone, no touches, no menu.
 * Shared memory of theirs has its size in front, 4 bytes. ---- */
typedef struct { u32 bytes, room, put, got, state, data[4]; } queue;
enum { QUEUE_ROOM = 0x10400, FREE = 0, CALLED = 1, DONE = 4 };      /* 2: it runs, 3: its answer did not fit */
static volatile queue *calls;
static HANDLE calls_lock, calls_event, calls_wake;

static void *shared(const wchar_t *name)               /* only if it is there already */
{
  HANDLE h = CreateFileMappingW(INVALID_HANDLE_VALUE, 0, PAGE_READWRITE, 0, 0x100, name);
  if (h && GetLastError() != 183) { CloseHandle(h); h = 0; }
  void *p = h ? MapViewOfFile(h, 2, 0, 0, 0) : 0;
  if (!p) LOGE("[car] there is no shared memory %S", name);
  return p;
}

static int find_calls(void)
{
  static wchar_t w[80];
  const u8 *list = shared(L"UI_FUNCDB_SHAREDINFO_MEMORY");
  if (!list) return 0;
  list += 4;
  int n = *(const int *)(list + 0x80), i, mine = -1;
  for (i = 0; i < n && i < 40; i++) {
    u32 id = *(const u32 *)(list + 0x2888 + 4 * i);
    if (id == dipo_id) mine = i;
  }
  if (mine >= 0) {
    const wchar_t *wake = (const wchar_t *)(list + 0x1488 + 128 * mine);
    LOG("[car] called as %d: %S, woken by %S", mine, (const wchar_t *)(list + 0x88 + 128 * mine), wake);
    calls_wake = CreateEventW(0, 0, 0, wake);
  }
  UnmapViewOfFile(list - 4);
  if (mine < 0) { LOGE("[car] DiPO.exe is not among the %d programs that can be called", n); return 0; }
  wsprintfW(w, L"UI_FUNCDB_QUEUE_FUNCTION_%02d", mine);
  volatile queue *q = shared(w);
  if (!q) return 0;
  if (q->room != QUEUE_ROOM) { LOGE("[car] its queue has another form: %x %x", q->bytes, q->room); return 0; }
  wsprintfW(w, L"UI_FUNCDB_QUEUE_SYNC_FUNCTION_%02d", mine);
  calls_lock = CreateMutexW(0, 0, w);
  wsprintfW(w, L"UI_FUNCDB_SERVER_FUNCWAIT_%02d", mine);
  calls_event = CreateEventW(0, 0, 0, w);
  if (!calls_lock || !calls_event || !calls_wake) return 0;
  calls = q;
  return 1;
}

/* 1: the lock is ours. That is so with 0x80 too: a program ended while it had it. Taken for a failure, it would stay locked for all others. */
static int locked(HANDLE it, u32 ms) { u32 r = WaitForSingleObject(it, ms); return r == 0 || r == 0x80; }

static u32 our_word;                                   /* what say() said last */
enum { NO_WORD = 99 };
static int words_stay;                                 /* 1: a word can still be read in the queue once it is answered. Seen at our own */
int menu_was_last(void) { return words_stay && !calls->data[0] && calls->data[1] != our_word; }
/* 1: the menu has just said something that DiPO.exe has not come to yet: the word in the queue is neither ours nor the one that is noted. Only once
 * for each: a word that is still there at the next question has been taken in, or passed over. */
int unheard(u32 noted)
{
  static u32 passed = 99;
  if (!calls || calls->data[0]) return 0;
  u32 last = calls->data[1];
  if (last == noted || last == our_word || last == passed) { passed = 99; return 0; }
  passed = last;
  LOG("[car] the menu has just said %u, which is not noted yet", last);
  return 1;
}

/* words: the function's number, and what it is given. The menu fills the queue without its lock, so one that has just changed is left alone. */
/* before: what has to be done right before the words go into the queue, so that DiPO.exe cannot come to the menu's word in between. If it gives anything but SAY_DONE, nothing is called */
int call(const u32 *words, int n, int (*before)(void), const char *what)
{
  if (!calls && !find_calls()) return SAY_FAILED;
  for (int i = 0; i < 100; i++) {
    u32 put = calls->put, state = calls->state;
    Sleep(5);
    if (state != FREE || calls->state != FREE || calls->put != put || !locked(calls_lock, 200)) continue;
    int ours = calls->state == FREE && calls->put == put, may = ours && before ? before() : SAY_DONE;
    if (ours && may == SAY_DONE && words[0] && (calls->state != FREE || calls->put != put)) may = SAY_NOT;      /* the menu has filled it just now: a key can wait. Not our own word, as what take_notes() has noted belongs to it */
    if (ours && may == SAY_DONE) {
      calls->got = 0; for (int k = 0; k < n; k++) calls->data[k] = words[k];
      if (!words[0]) our_word = words[1];
      calls->put = 4 * (u32)n;
      __sync_synchronize();
      calls->state = CALLED;
      SetEvent(calls_event); SetEvent(calls_wake);
    }
    ReleaseMutex(calls_lock);
    if (may != SAY_DONE) return may;
    if (!ours) continue;
    u32 t = GetTickCount();
    while (calls->state < 3 && GetTickCount() - t < 2000) Sleep(1);
    state = calls->state;
    if (state == DONE && !words[0] && words[1] && calls->data[1] == words[1]) words_stay = 1;
    WaitForSingleObject(calls_lock, 1000);             /* it has the lock until it has cleared the event for the wait after its answer */
    calls->state = FREE;
    ReleaseMutex(calls_lock);
    SetEvent(calls_event);
    if (state == DONE) LOG("[car] %s (%u), done after %u ms", what, words[1], GetTickCount() - t);
    else LOGE("[car] %s (%u), but no answer: %u", what, words[1], state);
    return state == DONE ? SAY_DONE : SAY_FAILED;
  }
  LOGE("[car] its queue does not get free: %u", calls->state);
  return SAY_FAILED;
}
int say(u32 what, int (*before)(void)) { const u32 words[] = { 0, what }; return call(words, 2, before, "said what is on the screen"); }      /* function 0 */

/* ---- what is going on in DiPO.exe ---- */
struct car_state is;
static int phase;                                      /* see turn_to() */

/* The first iPhone after the unit's start is told the size in the settings, which is then noted down for all that follow. From then on the
 * settings only scale touches, so they have to be what the connected iPhone has. */
static int size_in(const u32 *v, int n)                /* 1: ours, 0: the unit's, -1: neither */
{
  if (!memcmp(v, our_size, 4u * (u32)(n < 5 ? n : 5)) && (n < 6 || v[5] == our_size[5] || (its_way->fps && (v[5] == 30 || v[5] == 60)))) return 1;      /* another version, or this one before it changed its mind, may have asked for another number */
  return !memcmp(v, unit_size, 4u * (u32)n) ? 0 : -1;
}
int set_settings(int ours)
{
  const u32 *to = ours ? our_size : unit_size;
  LOG("[car] picture size in the settings: %ux%u", to[0], to[1]);
  log_sync();
  return poke(is.settings, to, sizeof our_size);
}
static int set_told(int ours)
{
  const u32 *to = ours ? our_size : unit_size;
  LOG("[car] the next iPhone is told %ux%u", to[0], to[1]);
  log_sync();
  return poke(is.told + 0x18, to, 16) && poke_word(is.told + 0x10, to[5]);
}

static int told_ours(void) { u32 t[4]; return is.told && peek(is.told + 0x18, t, sizeof t) && size_in(t, 4) == 1; }

static int between;                                    /* the iPhone's session has been ended by rejoin30.c, and the next one has not begun */
static int sizes(void)                                 /* does what the page has asked for; gives carplay_size, or -1: out of reach */
{
  u32 v[6], t[4];
  int wish = new_size, alone = is.session <= 1 || !is.told || between;      /* no iPhone, or none has been told a size yet, though the first may be connecting */
  if (!is.settings || !peek(is.settings, v, sizeof v)) return 0;
  if (build->kind->told_late && is.told && peek(is.told + 0x18, t, sizeof t) && size_in(t, 4) < 0) {      /* nothing has been written there yet: it may be anything */
    static u32 unknown;
    if (unknown != is.told) { unknown = is.told; LOGE("[car] what iPhones are told is not a size we know, left alone: %x: %x %x %x %x", is.told, t[0], t[1], t[2], t[3]); }
    new_size = 0;                                      /* no iPhone would get the size that is wished for */
    return size_in(v, 6) > 0 ? 3 : 0;
  }
  int has = size_in(v, 6), next = is.told && peek(is.told + 0x18, t, sizeof t) ? size_in(t, 4) : has;      /* this iPhone, the next one */
  if (has < 0 || next < 0) {
    if (!wish) return 0;
    LOGE("[car] not the size that was expected, left alone: %ux%u, %ux%u mm, %x, %u a second; next %d", v[0], v[1], v[2], v[3], v[4], v[5], next);
    return -1;
  }
  if (wish) {
    if (is.told && (next != (wish > 0) || (wish > 0 && its_way->fps && word(is.told + 0x10) != our_size[5])) && !set_told(wish > 0)) return -1;
    if (is.told || is.session <= 1) new_size = 0;      /* or the first iPhone is just connecting: once more when it is noted down */
    next = wish > 0;
  }
  int to = alone ? next : carplay_w != FULL_W ? has : carplay_h == FULL_H ? 1 : carplay_h == (int)unit_size[1] ? 0 : has;
  if ((to != has || (to && v[5] != our_size[5])) && !set_settings(to)) return -1;
  return to ? next ? 2 : 3 : next ? 1 : 0;
}

/* ---- the unit's player: its decoder is set up for 748 x 480. See guard() ---- */
enum { ALL, FIRST, NONE };                             /* what it gets of the stream: all; to be seen by the first picture; nothing */
static volatile int player_gets;
static const volatile u32 *guarded;                    /* once the guard runs: how much is in the ring */

/* An iPhone that has connected tells DiPO.exe who has the screen: the car. Until that has come, nothing may be noted or asked: DiPO.exe would take our
 * note back, and have the menu switch to its own CarPlay page at the phone's next word. DiPO.exe keeps something of each such word at input + 0x40: 0, 1
 * or 2. Only its keys use it, and look for 1 and 2. So a 3 put there while the iPhone connects is gone once its first word has come. */
#define NOT_YET 3u
static u32 connected;                                  /* since when; 0: it was when the app started, or it has been asked since */
static void await_word(void)                           /* at each look, whether or not the page wants the picture just then */
{
  static int put, before = -1;
  if (is.session == 4 && before != 4) connected = before >= 0 ? GetTickCount() | 1 : 0;
  before = (int)is.session;
  if (is.session != 2 && is.session != 3) { if (is.session != 4) put = 0; return; }
  if (!put && is.input && build->kind->words) put = poke_word(is.input + 0x40, NOT_YET);
}
static int word_came(void) { return !is.input || word(is.input + 0x40) != NOT_YET; }

/* DipoClient.dll makes a screen for each connection, adds it to a list (its 0x572B4) and never takes one out. What it tells an iPhone is always the first one's
 * (0x576B4), while the client leads to the newest. So from the second connection on, what is written to the client's reaches nobody. Read in the DipoClient.dll
 * that belongs to 4971FD1F; for 0F5D5C05 places.ui is not known, and the client's is used as before.
 * As none is ever taken out, the first one stays the first: the list is only gone through when a new connection has brought a new screen. */
static struct { u32 at, first, newest; } listed;       /* where the library keeps its list, the first one in it, and the newest at that time. 0: not known yet, or DiPO.exe is another one */
static u32 told_32(u32 client)
{
  enum { UI = 0x730E8, SCREENS = 0xA24FC, ARRAY = 0x156, COUNT = 0x1C / 4, ITEMS = 0x20 / 4 };      /* UI: see map.c. An array: its kind, ..., how many, where they are */
  u32 newest = client ? word(client + build->told) : 0, array[ITEMS + 1], size[4];
  if (listed.first && (!newest || newest == listed.newest)) return listed.first;
  if (!listed.at) {
    u32 ui = build->ui ? word(build->ui) : 0;
    if (ui <= UI || (ui - UI) & 0xFFF) return newest;
    listed.at = ui - UI + SCREENS;
  }
  u32 list = word(listed.at);
  if (!list || !peek(list, array, sizeof array) || (array[0] & 0xFFFF) != ARRAY || !array[COUNT]) return newest;
  u32 first = word(array[ITEMS]);
  if (!first || !peek(first + 0x18, size, sizeof size) || size_in(size, 4) < 0) return newest;      /* nothing is written to what does not look like a screen of ours */
  listed.newest = newest; listed.first = first;
  return first;
}

static void who_has(void)                              /* what the menu said last, and who has the screen */
{
  is.status = word(build->status); is.owner = is.screen ? word(is.screen + 0x1C) : 0;
  if (build->kind->left_over && phase != OURS) build->kind->left_over();      /* the screen is not left over from a loan while it is ours: that is the camera, whose word comes in a moment */
}

int look(void)                                         /* 0: DiPO.exe is not there any more */
{
  static u32 told[4] = { 99, 99, 99, 99 };
  static int refused;                                  /* this DiPO.exe cannot be written: the page says that it is out of reach */
  u32 client;
  u8 stream = 0;
  if (!peek(build->client, &client, 4)) { refused = 0; memset(&listed, 0, sizeof listed); return 0; }      /* the next one may be written, and has a list of its own */
  is.client = client; is.settings = client ? word(client + build->settings) : 0; is.told = build->kind->told(client);
  if (is.settings) is.settings += 0x60;
  is.screen = word(build->screen); is.input = word(build->input);
  is.session = word(build->session); who_has();
  peek(build->stream, &stream, 1); is.stream = stream;
  u32 turns = build->kind->guides ? word(build->input + 4) : 0, route = turns ? word(turns + 8) : 0;      /* DiPOAppAppState: who guides. A route in the car's own navigation ends the iPhone's, and the other way round. */
  if (route <= 2 && (int)route != carplay_route) LOG("[car] a route is guided by %s", !route ? "nobody" : route == 1 ? "the iPhone" : "the car's own navigation, which ends one of the iPhone's");
  if (route <= 2) carplay_route = (int)route;
  if (guarded && !is.stream && (player_gets == ALL || !*guarded)) player_gets = FIRST;
  if (told[0] != is.session || told[1] != is.status || told[2] != is.owner || told[3] != is.stream)
    LOG("[car] iPhone %u, on the screen %u, owner %u, stream %u", told[0] = is.session, told[1] = is.status, told[2] = is.owner, told[3] = is.stream);
  await_word();
  int phone = is.session == 3 || is.session == 4;
  int size = refused ? 0 : sizes();
  if (size < 0) refused = 1;
  if (refused) size = new_size = 0;
  carplay_size = size;
  carplay_link = refused ? LINK_CLOSED : phone ? LINK_PHONE : LINK_READY;
  return 1;
}

int wanted_full(void) { return !ending && wanted && full == PLACE_FULL; }
void between_sessions(void) { between = 1; if (ending) new_size = -1; look(); between = 0; }

/* ---- the picture's place, for touches ---- */
static u32 area_was[4];
static void place_touches(const u32 *a)
{
  u32 v[4], thread = word(is.input + 8);
  if (is.input && peek(is.input + 0xC, v, 16) && memcmp(v, a, 16)) {
    if (!area_was[2]) memcpy(area_was, v, 16);
    LOG("[car] touches: from %u,%u %ux%u to %u,%u %ux%u", v[0], v[1], v[2], v[3], a[0], a[1], a[2], a[3]);
    poke(is.input + 0xC, a, 16);
  }
  if (thread && peek(thread + 0xF0, v, 16) && memcmp(v, a, 16)) poke(thread + 0xF0, a, 16);
}

/* ---- taking the screen for the phone, and giving it back ---- */
/* Who has the screen, for us. One variable, and it changes only in turn_to():
 *   IDLE     not to be shown, or no iPhone
 *   CONNECTING  to be shown, and the iPhone's connection is not complete yet
 *   WAITING  to be shown, and the car has the screen: the phone is asked as soon as the menu says something that allows it
 *   OURS     the phone has the screen and its picture is here
 *   LENT     it was ours or about to be, and the car has it for the camera, a call or while the screen is dark. On a 3.0 also while the page is not in full view
 * IDLE -> CONNECTING -> WAITING -> OURS -> LENT -> WAITING; WAITING -> LENT if the car needs the screen before the phone was asked; OURS -> WAITING where the menu takes the screen for good; from all to IDLE at the end.
 * What leads from one to the next is what DiPO.exe has noted. That stays until the next word, so it does not matter when it is read. */
void turn_to(int next)
{
  static const char *const names[] = { "idle", "connecting", "waiting", "ours", "lent" };
  if (next == phase) return;
  LOG("[car] the screen: %s -> %s", names[phase], names[next]);
  phase = next;
}
static const u8 no = 0;
u32 said;
static int lent_to_car(u32 owner) { return owner >= OWNER_LENT && owner < build->phone; }

u32 wait_status(u32 v, u32 from)                       /* a call is only noted down; its one thread for all of this comes to it later. Gives v or NOT_TAKEN_IN, or what the menu said meanwhile, if that is not `from` and nothing else would tell of it */
{
  u32 t = GetTickCount();
  for (; GetTickCount() - t < 3000; Sleep(5)) {
    if (v == SAID_CARPLAY && !build->kind->wiped && lent_to_car(word(is.screen + 0x1C))) return NOT_TAKEN_IN;      /* the camera or a call was quicker: take() goes on from there */
    u32 now = word(build->status);
    if (now == v) { LOG("[car] %u taken in after %u ms", v, GetTickCount() - t); return v; }
    if (build->kind->wiped && now != from) { LOG("[car] the menu said %u just before our %u", now, v); return now; }
  }
  LOGE("[car] %u is not taken in", v);
  return NOT_TAKEN_IN;
}

int car_takes(void)                                    /* the menu says that something else is on the screen; that is news, as CarPlay is noted as what it said last */
{
  if (!poke_word(build->status, SAID_CARPLAY) || !say(SAID_OTHER, 0)) return 0;
  u32 now = wait_status(SAID_OTHER, SAID_CARPLAY);
  if (now == SAID_OTHER && word(build->status) == SAID_OTHER) poke_word(build->status, said);      /* anything else is the menu's own word, and stays. Not taken in yet: it has to be news still when it is */
  if (now != SAID_OTHER && now != NOT_TAKEN_IN) build->kind->wiped(SAID_OTHER, now);
  return now == SAID_OTHER;
}

/* While the camera, a call or a dark screen has the screen that was ours, it is lent to the car. If the menu says "CarPlay" at the end, DiPO.exe asks
 * the phone, and when that answers, has the menu switch to its own CarPlay page, which ends this app. Nothing done after that word would be sure to
 * come before the answer. But DiPO.exe passes over a word that it has noted already. So "CarPlay" is noted while the screen is still lent: then only
 * another word gives the screen back, and of "CarPlay" there remains the mark at input + 0x38, which stays. Both can be read at any later time. */
static int ours_to_come;                               /* our own "CarPlay" is still on its way to DiPO.exe: the next mark is that one's */
static u32 lent_word, lent_over;                       /* what the menu said; since when it is over */
static int is_lent(void) { return lent_to_car(is.owner); }
static void lend(void)
{
  turn_to(LENT); lent_word = is.status; carplay_lent = 1; ours_to_come = 0;
  if (is.input) poke_word(is.input + 0x38, 0);         /* DiPO.exe does the same, but only after it has noted the word: until then the mark is an old one */
  LOG("[car] the screen is lent; \"CarPlay\" is noted meanwhile: %d", poke_word(build->status, SAID_CARPLAY));
}

/* As the screen is already noted as the phone's, DiPO.exe asks the phone but does not ask the menu to switch to its own CarPlay page,
 * which would end this one. Then its note of what the menu said is put back, so that the menu's next word counts as news. */
static u8 it_asks;                                     /* 0: the phone has the screen already, and DiPO.exe only gets the touches ready with our word */
static int take_notes(void)                            /* see say(): all that DiPO.exe is to find when it comes to our word */
{
  if (word(build->status) != said || word(is.screen + 0x1C) != is.owner || unheard(said)) return SAY_NOT;      /* what look() saw may be 40 ms old, and the camera's word would be lost */
  return poke_word(is.screen + 0x1C, OWNER_PHONE) && poke_word(build->ask_kind, 0) && poke(build->ask_not, &no, 1) && poke(build->ask, &it_asks, 1) ? SAY_DONE : SAY_FAILED;
}
static int take(u32 no_after)                          /* TAKE_... no_after: see allow() */
{
  said = is.status;
  if (!is.screen) return TAKE_FAILED;
  u32 had = is.owner;
  int may = build->kind->allow ? build->kind->allow(no_after) : TAKE_DONE;
  if (may != TAKE_DONE && may != TAKE_HAS) return may;
  it_asks = may != TAKE_HAS;
  if (!it_asks) had = OWNER_PHONE;
  LOG(it_asks ? "[car] asking the phone for its screen; the menu said %u" : "[car] the phone has its screen already; the menu said %u", said);
  log_sync();
  int done = say(SAID_CARPLAY, take_notes);
  if (done != SAY_DONE) {
    if (done == SAY_FAILED) poke(build->ask, &no, 1);
    if (word(is.screen + 0x1C) == OWNER_PHONE) poke_word(is.screen + 0x1C, had);      /* allow() may have noted it, too */
    return done == SAY_NOT ? TAKE_AGAIN : TAKE_FAILED;
  }
  turn_to(OURS);
  return build->kind->taken(wait_status(SAID_CARPLAY, said));
}

static int taken_32(u32 in)
{
  if (in == SAID_CARPLAY) poke_word(build->status, said);
  /* The camera or a call may have come in between. Its word may be the one that was just written over, but who has the screen was noted before that. */
  is.status = word(build->status); is.owner = word(is.screen + 0x1C);
  if (is_lent()) {
    if (is.status == said || is.status == SAID_CARPLAY) is.status = is.owner == 2 ? SAID_CAMERA : SAID_OFF;
    LOG("[car] the car took the screen at the same moment");
    poke(build->ask, &no, 1);                          /* if DiPO.exe comes to our word only now, the phone must not be asked */
    lend();
    ours_to_come = in != SAID_CARPLAY && calls->data[1] == SAID_CARPLAY;     /* the car's word came before ours. The other way round, its word is the last one in the queue */
    return TAKE_DONE;
  }
  return in == SAID_CARPLAY ? TAKE_DONE : TAKE_FAILED;
}
static const car car_32 = { "IHU 3.2", &video_way, 1, 1, 0, told_32, 0, taken_32, 0, 0, 0 };

static void give_back(void)
{
  if (phase != OURS) return;
  turn_to(WAITING);
  is.status = word(build->status); is.owner = word(is.screen + 0x1C);
  LOG("[car] giving the screen back; the menu said %u, owner %u", is.status, is.owner);
  if (is.status != said) return;                       /* the menu has done it */
  poke(build->ask, &no, 1);                                   /* if it has not asked yet, it must not: the phone's answer would bring up the unit's own CarPlay */
  if (is.owner >= build->phone) car_takes();
}

/* The menu said "CarPlay" at the end of the loan, which was passed over: the car takes the screen, and then the phone is asked as ever */
static int not_on_again(void) { return word(build->status) != SAID_CARPLAY || unheard(SAID_CARPLAY) ? SAY_NOT : SAY_DONE; }      /* the camera may be on once more, and our word would wipe that out */
static u32 not_before;                                 /* the menu has just said something else, which DiPO.exe is to note first; 0: no */
static int loan_ends(void)                             /* 0: DiPO.exe could not be told, or the menu has just said something else */
{
  int wipes = build->kind->wiped != 0;
  int done = say(SAID_OTHER, wipes ? not_on_again : 0);
  if (done == SAY_NOT) not_before = (GetTickCount() + NOTED_MS) | 1;
  if (done != SAY_DONE) return 0;
  u32 now = wait_status(SAID_OTHER, SAID_CARPLAY);
  if (wipes && now != SAID_OTHER && now != NOT_TAKEN_IN) build->kind->wiped(SAID_OTHER, now);
  return 1;
}

/* The iPhone's connection can end and come back while the camera or a call has the screen (seen in a car by mazzarin, Mjolnir 0.1.30). DiPO.exe notes the car as the owner then, though the camera is still there, and the
 * "CarPlay" at its end would bring up the car's own page, which ends this app. So a loan goes on until the menu says something else, with an iPhone or without: its last word is still in the queue's memory. */
static int menu_word(void) { return words_stay && calls && !calls->data[0] ? (int)calls->data[1] : -1; }      /* -1: not known */
static int without_phone;                              /* it was away during the loan: it may be too soon to ask it afterwards */
static int loan_stays(void)                            /* LENT, and the iPhone is away: lent_look() finds out when the loan is over. 0: it could not */
{
  if (ending || menu_word() < 0) return 0;
  if (!without_phone) LOG("[car] the iPhone is gone; the screen stays lent until the menu says something else");
  without_phone = 1;
  return 1;
}

/* LENT, after each look() */
static void lent_look(u32 now)
{
  int marked = is.input && word(is.input + 0x38) == 1, w = menu_word();
  if (marked && ours_to_come) { ours_to_come = marked = 0; poke_word(is.input + 0x38, 0); }
  if (is_lent() && is.status != SAID_CARPLAY) { lend(); return; }      /* a call during the camera, or the like */
  if (is.owner == OWNER_CAR && is.status == SAID_CARPLAY && !marked && w >= 0 && w <= SAID_CALL) {      /* another session has begun or ended */
    poke_word(is.screen + 0x1C, is.owner = build->phone - 1); is.status = lent_word;
    return;
  }
  if (not_before && (int)(now - not_before) >= 0) not_before = 0;
  static int ended;                                    /* at the last look, too: by now DiPO.exe has come to it */
  int ends = without_phone && !ours_to_come && w > SAID_CALL, over = marked || (ends && ended);      /* without an iPhone DiPO.exe leaves no mark, and one may have come since */
  ended = ends;
  if (is_lent() && (!over || not_before)) { is.status = lent_word; return; }
  turn_to(WAITING); carplay_lent = 2; lent_over = now;
  LOG("[car] no longer lent; the menu says %u, owner %u, \"CarPlay\" %d", is.status, is.owner, marked);
  if (is_lent()) { if (!loan_ends()) { turn_to(LENT); carplay_lent = 1; is.status = lent_word; return; } }      /* the menu's "CarPlay" still has to be passed over: at the next look */
  else if (is.status == SAID_CARPLAY && !marked) poke_word(build->status, SAID_OTHER);      /* our note came just after the menu's word */
  who_has();
}

/* the app ends meanwhile: DiPO.exe is to take in the menu's next word, or the one that it passed over */
static void lent_end(void)
{
  if (phase == LENT && word(build->status) == SAID_CARPLAY) {
    int marked = is.input && word(is.input + 0x38) == 1;
    poke_word(build->status, lent_word);
    if (marked) say(SAID_CARPLAY, 0);
  }
  carplay_lent = 0;
}

/* ---- the ring. A record is its length, the data, and zeros up to a multiple of 4; it goes on at the start of the data where it does not
 * fit. Each picture is two records: 8 bytes of time, then H.264. The writer moves `put` on after the length and after the data. */
#define RING 0x70800u
typedef struct { u32 magic, put, got, used, readers, stop; u8 data[RING]; } ring_map;      /* stop: the reader is to end, once it is empty */
static volatile ring_map *ring;
static HANDLE ring_lock, ring_event;
static u8 *picture;
static u32 at, seen, was_behind;                       /* where we are; `put` a round ago: what is before it has surely arrived in memory */
static u32 first_seen, got_before, got_moved;
static int begun, need_key, lost;
static struct { u32 pictures, bytes, keys, most, freed; } count;
static u32 keys_all;
u32 carplay_keys(void) { return keys_all; }
u32 picture_left;
static u32 time_left(const void *eight)                /* most likely nanoseconds, see ways.c */
{
  enum { NS = 1000000, MOST_MS = 200 };
  u32 v[2];
  memcpy(v, eight, sizeof v);
  return v[1] || v[0] / NS > MOST_MS ? 0 : v[0] / NS;
}
static u32 came;                                       /* when the last picture did */
static h264_sps stream_is;

/* The unit's player is set up for 748 x 480 and its decoder fails with anything larger. So larger pictures are taken out before it sees them,
 * and it goes on waiting for its first one, as it does while nothing moves on the phone. Of the threads that wait for the ring's event only the
 * most urgent one is woken: this one. Two signals are not for it and are given back: "stop", for which the player is waited for, and pictures of
 * the unit's own size. read_ring() finds the pictures all the same, as it goes by `put` only. This runs from an iPhone's connection on, as the
 * unit's own CarPlay page may be the one that asks for the pictures. */
static struct { u32 hidden, slipped; } gate;

static int first_is_large(void)                        /* at `got`: 8 bytes of time with their length, a picture's length, its first unit's length, that unit */
{
  u8 b[64];
  h264_sps s;
  for (u32 i = 0; i < sizeof b; i++) b[i] = ring->data[(ring->got + 16 + i) % RING];
  u32 n = (u32)b[0] << 24 | b[1] << 16 | b[2] << 8 | b[3];
  return h264_read_sps(&s, b + 4, n < 60 ? n : 60) && (s.width > (int)unit_size[0] || s.height > (int)unit_size[1]);
}

static DWORD guard(void *unused)
{
  u32 left = 0;                                        /* where `got` was put last */
  (void)unused;
  touch_stack(2);
  for (;;) {
    if (player_gets == ALL) { Sleep(20); continue; }
    DWORD r = WaitForSingleObject(ring_event, 100);
    if (r && r != 258) { LOGE("[ring] its event cannot be waited for: %x", r); player_gets = ALL; continue; }
    if (!locked(ring_lock, 1000)) continue;
    if (ring->used) {
      if (player_gets == FIRST) player_gets = !ring->stop && first_is_large() ? NONE : ALL;
      if (player_gets == NONE && ring->got != left) gate.slipped++;
      if (player_gets == NONE && *(volatile u32 *)(ring->data + ring->got % RING) == 8) { ring->got = ring->put; ring->used = 0; gate.hidden++; }
    }
    left = ring->got;
    int others = ring->used || ring->stop;
    if (others) SetEvent(ring_event);
    ReleaseMutex(ring_lock);
    if (others) Sleep(10);                             /* so that it is the other one that waits now */
  }
  return 0;
}

static int open_ring(void)
{
  if (!ring) {
    volatile ring_map *r = shared(L"DIPOQUEUEMEM");
    if (!r) return 0;
    if (r->magic != 0x11435612) { LOGE("[ring] another form: %x", r->magic); return 0; }
    ring_lock = CreateMutexW(0, 0, L"DIPOQUEUELOCK"); ring_event = CreateEventW(0, 0, 0, L"DIPOQUEUEEVENT");
    if (!(picture = ihu_alloc(RING)) || !ring_lock || !ring_event) return 0;
    ring = r;
    if (thread_start("guard", guard, 0, 0, 100)) guarded = &r->used;
  }
  at = seen = ring->put; was_behind = 0;
  got_before = ring->got; got_moved = GetTickCount();
  begun = 0; first_seen = 0; need_key = 1; lost = 0;
  LOG("[ring] open: put %u, got %u, used %u, %u open it", ring->put, ring->got, ring->used, ring->readers);
  return 1;
}

/* what is done for each picture or in each round is given its way by run() */
#define IN_RUN static inline __attribute__((always_inline))
IN_RUN void show_picture(const picture_way *way, u32 n, u32 now)
{
  static int odd;
  h264_info i;
  h264_take(&i, picture, n);
  if (!i.starts || i.bad) { if (odd++ < 5) { char h[80]; LOGE("[ring] %u bytes that are no H.264: %s", n, hex_text(h, sizeof h, picture, n, 16)); } return; }
  count.pictures++; count.bytes += n; came = now;
  if (way->under) { trace_size(n); trace(PATH_CAME); }
  if (n > count.most) count.most = n;
  if (way->under && is.status == SAID_CAMERA) return;      /* nothing is opened beside the camera there: it has the same video surface */
  if (i.sps) {
    h264_sps s;
    char h[200];
    LOG("[ring] settings in %u bytes, units %x: %s", n, i.types, hex_text(h, sizeof h, i.sps, i.sps_bytes, 40));
    if (!h264_read_sps(&s, i.sps, i.sps_bytes) || s.width > FULL_W || s.height > FULL_H) { LOGE("[ring] a picture of %dx%d cannot be shown", s.width, s.height); return; }
    if (s.width != stream_is.width || s.height != stream_is.height || !carplay_w) {
      stream_is = s;
      LOG("[ring] the phone sends %dx%d, profile %d, level %d", s.width, s.height, s.profile, s.level);
      way->start((s.width + way->block) & ~way->block, (s.height + way->block) & ~way->block, 0, 0, s.width, s.height);
      carplay_x = FULL_X + (FULL_W - s.width) / 2; carplay_y = FULL_Y + (FULL_H - s.height) / 2; carplay_h = s.height; carplay_w = s.width;
    }
    need_key = 0;
  }
  if (i.types & 1 << 5) { count.keys++; keys_all++; }
  if (need_key) return;                                /* nothing to begin with yet */
  way->push(picture, n, now, i.body == ~0u);          /* settings alone go in front of the next picture */
}

/* How long the unit's player has to have left the ring alone before it is emptied. Once is enough to know it, or if it has been ended by us: a moving
 * map fills the ring within a second on a 3.0 (96 % were seen), so there it is way->again_ms from then on. */
enum { IDLE_MS = 1000 };
IN_RUN void read_ring(const picture_way *way, u32 now)
{
  u32 end = seen, behind = (ring->put - at + RING) % RING;
  seen = ring->put;
  __sync_synchronize();
  if (behind < was_behind) { LOGE("[ring] overtaken by the writer"); at = seen; was_behind = 0; lost = 1; return; }
  if (ring->got != got_before || !ring->used) { got_before = ring->got; got_moved = now; if (first_seen) begun = 1; }
  if (!begun) {                                        /* the unit's player goes first: it gets its decoder before we ask for one */
    was_behind = behind;
    if (behind && !first_seen) { first_seen = now; got_moved = now; LOG("[ring] something comes"); }
    /* on a 3.0 that player is ended for our picture anyway, and at 60 a second the ring is full before the two seconds are over */
    if (!first_seen || (now - first_seen < 2000 && !(way->under && ring->used > RING / 4 * 3))) return;
    LOG("[ring] the unit's player has taken nothing for %u ms", now - first_seen);
    begun = 1;
  }
  while (way->room() > 1) {
    if (at == RING && end != RING) at = 0;
    if (at == end || at + 4 == end) break;             /* nothing, or only its length */
    u32 n = *(volatile u32 *)(ring->data + at), from = at + 4, part = RING - from;
    if (!n || n > RING - 8) { LOGE("[ring] a length of %x at %u", n, at); at = seen; lost = 1; break; }
    if (n < part) part = n;
    copy_fast(picture, (const void *)(ring->data + from), part);
    copy_fast(picture + part, (const void *)ring->data, n - part);
    u32 next = part < n ? ((n + 3) & ~3u) - part : from + ((n + 3) & ~3u);
    if ((ring->put - at + RING) % RING < behind) { LOGE("[ring] overtaken by the writer while reading"); at = ring->put; lost = 1; break; }
    behind = (ring->put - next + RING) % RING;
    at = next;
    if (n != 8) { show_picture(way, n, now); if (way->under) picture_left = 0; } else if (way->under) { trace_stamp(picture); picture_left = time_left(picture); }
  }
  was_behind = (ring->put - at + RING) % RING;
  if (ring->used > RING / 2 && now - got_moved > (way->under && (count.freed || way->alone()) ? way->again_ms : IDLE_MS) && was_behind < RING / 4 && locked(ring_lock, 20)) {
    ring->got = ring->put; ring->used = 0;             /* the unit's player does not read: the writer would wait for it, half a second for each picture */
    SetEvent(ring_event);
    ReleaseMutex(ring_lock);
    if (!count.freed++) LOG("[ring] the unit's player does not read any more: the ring is emptied for it");
    got_moved = now;
  }
}

static u32 free_memory(void)                           /* in MB, of the whole unit */
{
  static void (*status)(u32 *);
  u32 m[8] = { sizeof m };
  if (!status) status = dll_function(dll_load("coredll.dll"), "GlobalMemoryStatus");
  if (status) status(m);
  return m[3] >> 20;
}

/* ---- the full size is set as soon as the unit has started the app, as the iPhone connects at about the same time. data\\full-try is there for
 * the first minute of that: if a start finds it, the last one ended badly, and this one leaves the size alone. ---- */
enum { SETTLE_MS = 60000 };
static u32 trying;                                     /* since when; 0: not */
static const wchar_t *kept(wchar_t *w, const wchar_t *name) { wsprintfW(w, L"%s%s", core->data, name); return w; }      /* from several threads: the room is the caller's */
static int there(const wchar_t *name) { wchar_t w[300]; return GetFileAttributesW(kept(w, name)) != 0xFFFFFFFFu; }
static void no_mark(const wchar_t *name) { wchar_t w[300]; DeleteFileW(kept(w, name)); }
static int leave_mark(const wchar_t *name)
{
  wchar_t w[300];
  HANDLE h = CreateFileW(kept(w, name), GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE) { LOGE("[car] %S cannot be written, error %u", name, GetLastError()); return 0; }
  CloseHandle(h);
  return 1;
}
int has_mark(const wchar_t *name) { return there(name); }
void keep_mark(const wchar_t *name, int on) { if (on) leave_mark(name); else no_mark(name); }

/* the map for the driver display: whether it was on, and whether the unit went down with it (map.c) */
void map_mark(int rate) { keep_mark(L"dim-30", rate == 30); keep_mark(L"dim-60", rate == 60); }
void map_trying(int on) { if (on) leave_mark(L"map-try"); else { no_mark(L"map-try"); no_mark(L"map-try-2"); } }
void map_asking(int on) { static int is; if (is != on) keep_mark(L"key-try", is = on); }
static void map_remembered(void)
{
  if (there(L"key-try")) { LOGE("[map] the last start ended while the iPhone was asked for a whole picture of the map: not asked any more"); no_mark(L"key-try"); leave_mark(L"key-bad"); }
  int rate = there(L"dim-60") ? 60 : there(L"dim-30") ? 30 : 0;
  dim_chip = there(L"map-chip");                       /* up to 0.3.0 the page had a choice, in dim-chip: not read any more */
  if (there(L"soft-try")) { LOGE("[map] the last start ended while the processor's decoder began: the unit's own is used"); no_mark(L"soft-try"); dim_chip = 1; leave_mark(L"map-chip"); }
  if (!rate) return;
  if (there(L"map-try-2") && there(L"map-try")) { LOGE("[map] twice the unit went down while the iPhone connected: it is left off"); map_trying(0); map_mark(0); dim_state = DIM_GIVEN_UP; return; }
  if (there(L"map-try")) { LOG("[map] the unit went down while the iPhone connected"); leave_mark(L"map-try-2"); no_mark(L"map-try"); }
  LOG("[map] it was on, %d a second", rate);
  map_was_on(rate);
}

static void first_size(void)
{
  if (there(L"full-try")) { LOG("[car] the last start ended within a minute, so the size is left alone this time"); no_mark(L"full-try"); return; }
  if (!leave_mark(L"full-try")) return;
  trying = GetTickCount() | 1;                         /* perhaps one ahead of the clock */
  new_size = 1;
}

/* ---- the place of a picture that lies under the window, which has to be known before the first picture can come: from the page's thread, when the app's
 * place changes, and from ours, when the picture's does ---- */
static lock placing;
static void place_under(void)
{
  static int x, y, w, h;
  if (!its_way->under) return;
  lock_in(&placing);
  int to_w = full == PLACE_FULL && carplay_live > 0 && !ending ? carplay_w : 0, to_h = to_w ? carplay_h : 0, to_x = to_w ? carplay_x : 0, to_y = to_w ? carplay_y : 0;
  if (to_x != x || to_y != y || to_w != w || to_h != h) its_way->place(x = to_x, y = to_y, w = to_w, h = to_h);
  lock_out(&placing);
}

/* ---- the thread that does all this ---- */
static __attribute__((noinline)) void end_live(int how)
{
  LOG("[car] end (%d): %u pictures, %u key pictures, %u kB, the largest %u bytes, emptied %u times; decoded %u, drawn %u", how, count.pictures, count.keys, count.bytes >> 10, count.most, count.freed, video_pictures, its_way->shown());
  if (gate.hidden) LOG("[ring] the unit's player: %u pictures kept from it, %u times it was faster", gate.hidden, gate.slipped);
  gate.hidden = gate.slipped = 0;
  lent_end(); give_back(); without_phone = 0;
  if (area_was[2]) place_touches(area_was);
  if (its_way->under) { carplay_w = 0; place_under(); }  /* before the filters go: an opening one would still put the picture up */
  its_way->stop();
  carplay_w = 0; memset(&stream_is, 0, sizeof stream_is); memset(&count, 0, sizeof count);
  turn_to(IDLE);
  carplay_live = how;
}

/* how many pictures a second come, are decoded and are drawn, every five seconds: whether the decoder and the screen keep up */
IN_RUN void speed(const picture_way *way, u32 now)
{
  static u32 from, came_then, decoded_then, drawn_then;
  static int least;
  int room = way->room();
  u32 t = now - from;
  if (!from || t > 8000 || count.pictures < came_then) { from = now | 1; came_then = count.pictures; decoded_then = video_pictures; drawn_then = way->shown(); least = room; return; }
  if (room < least) least = room;
  if (t < 5000) return;
  LOG("[speed] a second: %u came, %u decoded, %u drawn; the decoder's queue had at least %d places free", (count.pictures - came_then) * 1000 / t, (video_pictures - decoded_then) * 1000 / t, (way->shown() - drawn_then) * 1000 / t, least);
  dim_watch((count.pictures - came_then) * 1000 / t, (video_pictures - decoded_then) * 1000 / t, (way->shown() - drawn_then) * 1000 / t);
  from = now | 1; came_then = count.pictures; decoded_then = video_pictures; drawn_then = way->shown(); least = room;
}

/* OURS and LENT: whether DiPO.exe has noted another word of the menu's; it does so after it has done what belongs to it. The menu's call goes through
 * memory that is open here too: only after a call is there anything to read in DiPO.exe */
static int menu_news(u32 now)
{
  static u32 last_call, called;
  if (calls && calls->data[1] != last_call) { last_call = calls->data[1]; called = now | 1; }
  if (!called) return 0;
  if ((int)(now - called) > 100) called = 0;
  return word(build->status) != (phase == OURS ? said : SAID_CARPLAY);
}

enum { SILENT_MS = 3000, OPENING_MOST_MS = 30000 };    /* pictures come and none is decoded (the first one: way->first_ms); one that is opening is waited for */
static __attribute__((noinline)) void put_back(void)   /* the app ends: the unit gets its own size. noinline: it is rare */
{
  int size = carplay_size, late = build->kind->told_late;
  if ((!size && !late) || !look()) return;
  if (build->kind->again) build->kind->again->closing();
  if (late ? told_ours() : is.told != 0) set_told(0);  /* the next one is told so even if none is there now */
  if (size && is.settings) set_settings(0);
  log_sync();
}

/* 1: DiPO.exe has been found, and is one that is known */
static int find(u32 now)
{
  static u32 searched;
  static int may;                                      /* the page may come after us */
  int retry = may != may_under;
  if (!retry && searched && now - searched < 2000) return 0;
  may = may_under;
  searched = now | 1;
  if ((carplay_link < 0 && carplay_link != LINK_RIVAL && !retry) || !(dipo_id = programs())) return 0;
  if (rival || !alone()) { if (carplay_link != LINK_RIVAL) LOG("[car] another app shows CarPlay in this way already: nothing is changed"); carplay_link = LINK_RIVAL; return 0; }
  dipo = open_process(0, 0, dipo_id);
  if (!dipo) dipo = open_process(0x1F0FFF, 0, dipo_id);
  LOG("[car] DiPO.exe is process %x, handle %x, error %u", dipo_id, (u32)dipo, dipo ? 0 : GetLastError());
  carplay_link = dipo ? known() : LINK_CLOSED;
  if (carplay_link > 0 && build->kind->again) { our_word = NO_WORD; build->kind->again->found(); }      /* 0 would be the camera, which can come before we have said anything */
  return carplay_link > 0;
}

static void settle(u32 now) { if (ending || (int)(now - trying) > SETTLE_MS) { trying = 0; no_mark(L"full-try"); } }

/* All that is done while DiPO.exe is there, every 4 ms. 1: the app ends; 0: DiPO.exe has ended.
 * It is in the program twice, from this one source: worker() gives each its `way` as a constant, so the compiler leaves out of the one for a 3.2 all
 * that asks for way->under, and calls the decoder directly: a round costs a 3.2 no more than without a 3.0. */
IN_RUN int run(const picture_way *way, u32 looked)
{
  u32 no_after = 0, listed = 0, changed = 0, since = 0, tries = 0, decoded = 0, decoded_at = 0, given = 0, reported = 0;
  static u32 connecting;                               /* since when the iPhone that is still connecting is waited for; 0: none is */
  static u32 asked_at;                                 /* static: rarely needed, and the loop is short of registers */
  const rejoin_way *again = way->under ? build->kind->again : 0;
  for (;; Sleep(4)) {
    u32 now = GetTickCount();
    if (trying) settle(now);
    if (ending) return 1;
    if (now - listed > 2000) { listed = now; programs(); }
    int go = full && wanted && (full == PLACE_FULL || !way->under), once_more = 0;
    if (way->under) trace_watch(now, 0);
    if (phase && way->under) { way->round(0); place_under(); }
    int news = phase >= OURS && menu_news(now);
    if (again && phase == OURS && decoded_at == since && is.owner == OWNER_PHONE && word(is.screen + 0x1C) == OWNER_CAR) news = 1;      /* asked, and it says no: what follows on that is soon */
    if (news || now - looked >= (phase ? 40u : 250u)) {
      looked = now;
      if (way->under) way->round(1);
      if (!look()) {
        LOGE("[car] DiPO.exe has ended");
        map_gone(); pinch_gone(); into_gone();
        calls = 0; area_was[2] = 0; player_gets = ALL; carplay_link = LINK_NONE; carplay_size = 0;      /* its handle stays open: the other thread may be using it */
        if (phase >= WAITING) { turn_to(WAITING); end_live(LIVE_NO); }      /* there is nobody to give it back to */
        return 0;
      }
      if (again) once_more = again->due() == DUE_NOW;             /* the connected iPhone has the small size, and can connect once more */
    }
    map_beat(now, (int)is.session);
    if (pinch_wakes) pinch_beat(now, (int)is.session);
    static int opened;
    if (!opened && carplay_link == LINK_PHONE) { opened = 1; open_ring(); }
    /* the camera was there before the iPhone */
    if (phase < WAITING && looked == now && go && carplay_link == LINK_PHONE && is_lent() && is.status <= SAID_CALL) { without_phone = 1; lend(); carplay_live = LIVE_ASKED; }
    if (phase < WAITING) {
      if (!go) { connecting = 0; if (phase) turn_to(IDLE); if (carplay_live > 0) carplay_live = LIVE_NO; continue; }
      /* An iPhone that is still connecting (3) is not asked yet: its connection then takes the screen anew, and DiPO.exe has the menu switch to its
       * own CarPlay page, which ends this app (seen once in a car). The same after it has connected (4), three of eight times in cars, until its first
       * word has come: see await_word. That it was asked a second after connecting has always been well in cars, so it is not asked before that either.
       * After 5 seconds it is asked all the same. */
      if (carplay_link != LINK_PHONE) { if (phase) turn_to(IDLE); connecting = 0; if (carplay_live > 0) carplay_live = LIVE_NO; continue; }
      if (is.session != 4) {
        if (!connecting) { connecting = now | 1; LOG("[car] the iPhone is still connecting: it is asked after that"); }
        turn_to(CONNECTING); carplay_live = LIVE_ASKED;
        if ((int)(now - connecting) < 5000) continue;
      } else if (connected) {
        u32 t = now - connected;
        if ((int)t < 1000 || (t < 5000 && !word_came())) { turn_to(CONNECTING); carplay_live = LIVE_ASKED; continue; }
        LOG("[car] connected for %u ms; the iPhone's first word has come: %d", t, word_came());
      }
      connecting = connected = 0;
      int due = again ? again->due() : DUE_NOT;
      if (due == DUE_NOW) { carplay_live = again->go(); looked = 0; continue; }
      if (due) { carplay_live = LIVE_NOT_BACK; continue; }      /* until it is unplugged: the next look is in time for that */
      LOG("[car] CarPlay is to be shown; size %d", carplay_size);
      tries = 0; changed = now - 1000;
      video_failed = 0;                                /* a failure of the last try does not end this one */
      if (way->anew) way->anew();
      carplay_live = LIVE_ASKED;
      if (!open_ring()) { wanted = 0; end_live(LIVE_NO_RING); continue; }
      turn_to(WAITING);
    }
    /* Full view is left while the screen is lent, by the key for the home screen for one. The menu says "CarPlay" at the end all the same, and that still
     * has to be passed over. So only the picture ends here, and the rest when the loan is over and the page has had time to see that. In a tile (a 3.2) the
     * picture goes on anyway */
    int waits = way->under && !go && carplay_lent && carplay_link == LINK_PHONE;
    if (waits && carplay_live > 0) { LOG("[car] not in full view any more: the end of the loan is waited for"); carplay_live = LIVE_NO; }
    int away = phase == LENT && carplay_link != LINK_PHONE && (go || way->under) && loan_stays();
    if (way->under && go && !away && carplay_live == LIVE_NO) carplay_live = LIVE_ASKED;
    if (away && carplay_live > 0) carplay_live = LIVE_NO;
    if (!waits && !away && (!go || carplay_link != LINK_PHONE)) { LOG("[car] %s", !wanted ? "stopped" : !full ? "not on the screen any more" : "the iPhone is gone"); end_live(LIVE_NO); continue; }
    if (once_more) { LOG("[car] the iPhone's picture is small, and it may connect once more now"); end_live(LIVE_ASKED); continue; }      /* it had to wait: a call, the camera */

    if (phase == OURS && is.status != said) {          /* the menu shows something else: a call, the camera, a message. It has taken the screen back itself */
      LOG("[car] the menu now says %u, it said %u", is.status, said);
      tries = 0; changed = now;
      if (is_lent()) lend(); else turn_to(WAITING);
      if (way->under) { way->stop(); carplay_w = 0; need_key = 1; carplay_live = LIVE_ASKED; }      /* the picture is away before the camera comes, and new filters are made for it afterwards */
    } else if (phase == WAITING && is_lent()) lend();      /* the camera once more, before the phone was asked: "CarPlay" at its end would end this app just the same */
    else if (phase == LENT && looked == now) {
      lent_look(now);
      if (phase != LENT) { tries = 0; changed = now; }
      if (phase != LENT && without_phone) { without_phone = 0; if (!go) carplay_lent = 0; turn_to(IDLE); continue; }      /* it is asked as after any connection */
    }
    if (carplay_lent == 2 && now - lent_over > 3000) carplay_lent = 0;
    if (waits && phase == WAITING) { if (is_lent()) lend(); changed = now; continue; }      /* the phone is not asked before the page is in full view again */
    int covered = way->under && way->covered();  /* the camera, though the menu may say nothing of it: nothing is asked of the phone or the menu meanwhile */
    if (covered) changed = now;
    /* if the menu said "CarPlay" last and this page is there all the same for three seconds, that is out of date */
    int at_once = no_after && phase == WAITING && !covered;      /* the iPhone has said no, and a yes may be right behind it: see phone_took_it() in car30.c */
    if (phase == WAITING && (at_once ? 1 : is.status == SAID_MEDIA || is.status == SAID_OTHER ? now - changed > 500 : is.status == SAID_CARPLAY && full == PLACE_FULL && now - changed > 3000)) {
      int took = tries++ < 3 ? take(at_once ? no_after : 0) : TAKE_FAILED;
      no_after = 0;
      if (took == TAKE_AGAIN) { tries--; changed = GetTickCount(); looked = changed - 1000; continue; }      /* that was no try: the menu's new word is looked at first */
      if (!took) { LOGE("[car] given up after %u tries", tries); int how = tries > 3 ? LIVE_NO_PICTURE : LIVE_NO_ANSWER; wanted = 0; end_live(how); continue; }
      since = decoded_at = asked_at = GetTickCount(); decoded = video_pictures; need_key = 1; lost = 0; given = count.pictures;
      continue;
    }
    if (is.status == SAID_CAMERA || is.status == SAID_CALL) changed = now;      /* half a second after it ends */
    read_ring(way, now);
    if (phase != OURS) continue;
    if (covered) { since = decoded_at = now; decoded = video_pictures; given = count.pictures; continue; }
    if (way->under && way->opening() && now - asked_at < OPENING_MOST_MS) { since = decoded_at = now; given = count.pictures; }
    speed(way, now);

    if (video_pictures != decoded) { decoded = video_pictures; decoded_at = now; given = count.pictures; carplay_live = LIVE_YES; if (now - since > 20000) tries = 0; }
    if (carplay_w) {
      const u32 a[4] = { (u32)carplay_x, (u32)carplay_y, (u32)carplay_w, (u32)carplay_h };
      if (looked == now) { place_touches(a); if (is.input && !word(is.input + 0x38)) poke_word(is.input + 0x38, 1); }
    }
    if (now - reported > (now - since < 20000 ? 1000u : 10000u)) {
      reported = now;
      LOGD("[ring] %u pictures, %u kB, the largest %u; decoded %u, drawn %u; used %u, %u kept from the unit's player; %u MB free", count.pictures, count.bytes >> 10, count.most, video_pictures, way->shown(), ring->used, gate.hidden, free_memory());
    }
    if (video_failed) { wanted = 0; end_live(LIVE_NO_DECODER); continue; }
    if (again && looked == now && decoded_at == since) {
      int said_no = again->answer(now - since, carplay_w || way->opening());
      if (said_no == ANSWER_NO) { turn_to(WAITING); tries = 0; changed = now; no_after = (now - since) | 1; continue; }
      if (said_no == ANSWER_NEVER) { wanted = 0; end_live(LIVE_NOT_BACK); continue; }
    }
    if (is.owner == OWNER_CAR && decoded_at != since && now - since > 1500) { LOG("[car] the phone has given the screen back"); wanted = 0; end_live(LIVE_NO); continue; }
    /* it begins anew where a key picture is needed: the phone sends one only at the start */
    const char *why = lost ? "a piece is missing" : decoded_at != since && !is.stream && is.owner == OWNER_PHONE ? "the stream has ended, though nobody else wants the screen" : decoded_at == since && now - since > 12000 ? "no picture came"
      : way->under && carplay_w && way->wants_key() && now - decoded_at > (tries > 1 ? 3000u : 300u) ? "the decoder waits for a whole picture"
      : count.pictures - given > 20 && now - decoded_at > (decoded_at == since ? way->first_ms : SILENT_MS) ? "pictures come, but none can be decoded" : 0;
    if (why) {
      LOGE("[car] once more: %s; the last picture came %u ms ago, %u MB free", why, now - came, free_memory());
      if (count.pictures - given > 20 && now - decoded_at > SILENT_MS) video_sorted = 1;      /* perhaps it is that */
      if (way->under) way->stop();                     /* what still waits for the decoder is of the old stream */
      give_back(); changed = now; carplay_w = 0; carplay_live = LIVE_ASKED;
    }
  }
}

static __attribute__((noinline)) int run_32(u32 now) { return run(&video_way, now); }
static __attribute__((noinline)) int run_30(u32 now) { return run(&plane_way, now); }

static DWORD worker(void *unused)
{
  int ready = 0;
  (void)unused;
  touch_stack(8);
  for (;; Sleep(100)) {
    u32 now = GetTickCount();
    if (trying) settle(now);
    if (ending) break;
    if (its_way->under) its_way->round(1);             /* DiPO.exe has ended, and the display may not be as it was yet */
    if (find(now) && (ready = its_way->under ? run_30(now) : run_32(now))) break;
  }
  /* the unit's own CarPlay page comes next, perhaps: it needs the unit's size */
  if (ready) put_back();
  if (its_way->under) trace_watch(GetTickCount(), 1);
  map_trying(0); map_asking(0);                        /* an orderly end: the unit did not go down */
  if (phase >= WAITING) end_live(LIVE_NO);
  ending = 2;                                          /* not before: carplay_end() then waits for the decoder, which end_live() stops */
  return 0;
}

/* ---- fingers. DiPO.exe gets all touches itself, keeps the last 60 of them, and passes on those of one finger: which, the menu tells it, by the
 * number of the finger and the time from when it counts. We take both from what it keeps. ---- */
typedef struct { u32 finger, time, down, x, y; } touch;

/* IPILib needs its one IPI_ExternalInterface in the process and does not look whether it is there; without it the program ends at the first tap. */
static int (*finger_call(void))(BYTE, const u32 *, u32)
{
  static u32 room[512];                                /* 0x600 bytes are enough for it */
  HANDLE ipi = dll_load("IPILib.dll");
  void *(*have)(void) = dll_function(ipi, "?GetInstance@IPI_ExternalInterface@@KAPAV1@XZ");
  void (*make)(void *) = dll_function(ipi, "??_FIPI_ExternalInterface@@QAAXXZ");
  int (*name)(BYTE, const u32 *, u32) = dll_function(ipi, "?NotifyTouchEvent@IPI_DiPO@@SA?AW4IPI_RESULT@@EPAKK@Z");
  if (!have || !make || !name) return 0;
  log_sync();
  if (!have()) make(room);
  LOG("[touch] IPILib's object: %x", (u32)have());
  return have() ? name : 0;
}

/* The times are the lowest 16 bits of the unit's clock and begin anew every 65.5 seconds: here they are made whole. Compared as they
 * are, no touch arrives any more after that. */
static u32 whole(u32 time) { u32 now = GetTickCount() + 1000; return now - (u16)(now - time); }
static int apart(u32 a, u32 b) { int d = (int)(a - b); return d < 0 ? -d : d; }

/* The touches that DiPO.exe keeps, copied only when there are new ones: this is asked 125 times a second, and mostly nobody touches the screen. A new one goes
 * behind the last, so the end of the list moves; once it has KEPT_MOST of them the end stays, and the last one is another. DiPO.exe may be at work on the list
 * during a copy, so what was found changed is copied once more the next time, and is taken as it is only then. */
enum { KEPT_MOST = 60 };
static struct { u32 first, end; int settled; touch t[64]; } fingered;      /* settled: 2 once the copy is what is there */
static int kept_now(u32 first, u32 end)                /* how many there are in fingered.t */
{
  touch last;
  int n = (int)(end - first) / (int)sizeof(touch);
  if (n < 1 || n > 64) { fingered.settled = 0; return 0; }
  if (fingered.settled && (first != fingered.first || end != fingered.end)) fingered.settled = 0;
  if (fingered.settled == 2 && n >= KEPT_MOST && (!peek(end - sizeof last, &last, sizeof last) || memcmp(&last, &fingered.t[n - 1], sizeof last))) fingered.settled = 0;
  if (fingered.settled == 2) return n;
  if (!peek(first, fingered.t, (u32)n * sizeof(touch))) { fingered.settled = 0; return 0; }
  fingered.first = first; fingered.end = end; fingered.settled++;
  return n;
}

/* A touch is passed on when the page says that it was pressed. The unit does not tell the page of every swipe, so one that begins on the
 * picture is passed on without that; a tap is not, as it may be meant for something of the unit's over the picture. */
static DWORD fingers(void *unused)
{
  const touch *t = fingered.t;
  int (*name_finger)(BYTE, const u32 *, u32) = 0;
  int done = 0, waits = 0, named = 0, tried = 0, mode = PLACE_NONE;
  u32 before = 0, named_at = 0, second = 0;            /* second: another finger that was down while one was passed on */
  (void)unused;
  touch_stack(4);
  for (;; Sleep(carplay_live == LIVE_YES ? 8 : 200)) {
    u32 k[4] = { 0 }, thread, now = GetTickCount();
    int n = 0, i, from = -1;
    if (full != mode) { mode = full; fingered.settled = 0; done = presses; waits = 0; before = now | 1; }      /* what was touched in the other place is not for this one */
    if (carplay_live == LIVE_YES && !tried++) name_finger = finger_call();
    if (carplay_live != LIVE_YES || !name_finger) { fingered.settled = 0; waits = 0; done = presses; continue; }
    if (full != PLACE_FULL) { waits = 0; done = presses; continue; }      /* in the tile a tap is for the page, and a swipe for the unit */
    int pressed = done != presses;
    thread = word(is.input + 8);
    if (thread && peek(thread + 0x100, k, 16) && !k[0]) n = kept_now(k[2], k[3]);
    else fingered.settled = 0;                             /* meanwhile the list is emptied, and can come to the same length again */
    if (k[0]) {                                        /* one is being passed on, and all further ones of that number */
      touch t2;
      if (k[3] - k[2] >= sizeof t2 && k[3] - k[2] <= sizeof fingered.t && peek(k[3] - sizeof t2, &t2, sizeof t2) && t2.down) second = t2.finger;
      if (pinch_wakes) pinch_look();
      done = presses; waits = 0; continue;
    }
    if (second) {                                      /* the first one has let go. The other one was there with it: what it still does is no touch of its own */
      if (pinch_wakes) pinch_look();
      if (n && t[n - 1].finger == second && t[n - 1].down && now - whole(t[n - 1].time) < 300) { before = whole(t[n - 1].time); done = presses; waits = 0; continue; }
      second = 0; before = now | 1;
    }
    for (i = n - 1; i >= 0 && t[i].finger == t[n - 1].finger && (!before || (int)(whole(t[i].time) - before) > 0); i--) {
      if (t[i].down) from = i; else if (from >= 0) break;      /* the touch before, of the same number */
    }
    if (from >= 0 && (int)(now - whole(t[from].time)) > 1500) from = -1;      /* an old one, that was not for the picture */
    int swipe = 0;
    if (from >= 0 && !pressed && now - named_at > 100) {       /* until then DiPO.exe may still have what was just passed on */
      const touch *f = &t[from];
      for (i = from + 1; i < n; i++) if (t[i].down && apart(t[i].x, f->x) + apart(t[i].y, f->y) > 24) swipe = 1;
      /* what is outside the picture is kept as "up, in its corner": this one came in from there */
      if (from && !f[-1].down && f[-1].x == (u32)carplay_x && f[-1].y == (u32)carplay_y && whole(f->time) - whole(f[-1].time) < 60) swipe = 0;
    }
    if (from < 0 || (!pressed && !swipe)) {
      if (pressed && ++waits > 50) {
        LOGD("[touch] a press that DiPO.exe does not have; %d kept, the last one %u ms ago, clock %u", n, n ? now - whole(t[n - 1].time) : 0, now);
        done = presses; waits = 0;
      }
      continue;
    }
    before = whole(t[n - 1].time); named_at = now; done = presses; waits = 0;
    if (!named++) log_sync();
    if (carplay_plane) trace(PATH_FINGER);
    /* shortcut: of a touch during which the 16 bits begin anew, what came after that and before this call is left out; matters once in thousands */
    int e = name_finger(1, &t[from].finger, t[from].time);
    fingered.settled = 0;                                  /* it empties the list */
    /* not where it was: other apps can read the log, and places on a keyboard are what was typed */
    LOGD("[touch] finger %u from %u: %d; %d kept%s", t[from].finger, t[from].time, e, n, swipe ? "; a swipe that the page was not told of" : "");
  }
  return 0;
}

void carplay_start(void) { lock_init(&placing); pieces_init(); map_remembered(); pinch_remembered(); first_size(); thread_start("carplay", worker, 0, 128 * 1024, 249); thread_start("fingers", fingers, 0, 0, 249); }
void carplay_resize(void) { new_size = 1; }
void carplay_rate(void) { our_size[5] = its_way->fps(); if (!ending && (carplay_size == 1 || carplay_size == 2)) new_size = 1; }      /* only if the large size is wanted at all */
void carplay_show(int on) { if (on && carplay_live < 0) carplay_live = LIVE_NO; wanted = on; }
void carplay_on(int place) { full = place; place_under(); }
void carplay_under(void) { may_under = 1; }
void carplay_press(void) { presses++; }
void carplay_end(void)
{
  display_show(0);                                     /* the driver display is the car's again */
  ending = 1;
  place_under();                                       /* the picture goes at once */
  for (int i = 0; i < its_way->end_rounds && (ending != 2 || display_state > 0); i = rejoining ? 0 : i + 1) Sleep(20);      /* without the last step of that the iPhone would have no session */
  screen_end();
  its_way->closed(); map_closed();                     /* not before the car's decoder is free again, and its display as it was */
}
