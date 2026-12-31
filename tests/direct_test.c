/* tests/direct_test.c - core/direct.c on the PC, against a display, a scaler and a renderer that are only what was read of the unit's. They work on real memory, so a wrong picture is seen as one;
 * and they have a clock of their own, so a busy PC changes nothing. Built and run by tests/test_graph30.py.
 * By mazzarin, from Mjolnir 0.1.26 (https://github.com/mazzarin/sensus-apps). */
#include <windows.h>
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
static unsigned now_us;                                /* the clock */
static unsigned my_ticks(void) { return now_us / 1000; }
static void go_on(void);
static void my_sleep(unsigned ms) { for (ms += !ms; ms--; go_on()) now_us += 1000 - now_us % 1000; }      /* until the next tick, as on the unit */
static DWORD my_wait(HANDLE h, DWORD ms);
#undef GetTickCount
#undef Sleep
#undef WaitForSingleObject
#define WaitForSingleObject my_wait
#define GetTickCount my_ticks
#define Sleep my_sleep
#include "../core/direct.c"

static int checks, fails;
static char said[1 << 16];
static unsigned longest;
static void check(const char *what, int ok) { checks++; printf("%s  %s\n", ok ? "ok  " : "FAIL", what); if (!ok) fails++; }
void log_line(int level, const char *f, ...)
{
  char t[4000]; va_list a; (void)level;
  va_start(a, f); int n = vsnprintf(t, sizeof t, f, a); va_end(a);
  if ((unsigned)n > longest) longest = (unsigned)n;
  if (strlen(said) + (size_t)n + 2 < sizeof said) { strcat(said, t); strcat(said, "\n"); }
}
int fmt(char *out, int cap, const char *f, ...) { va_list a; va_start(a, f); int n = vsnprintf(out, (size_t)(cap > 0 ? cap : 0), f, a); va_end(a); return n < cap ? n : cap - 1; }

/* ---- the memory: the decoder's pictures, which this program can read, and the display's two buffers, which it cannot without the unit's library ---- */
enum { COLUMNS = 96, ROWS = 70, FILLED = 96, TO_LINE = 128, PICTURES = 4, FRAME = FILLED * LINE * 3 / 2, BUFFER_WORDS = TO_LINE * ROWS };
static u8 *decoded[PICTURES];
static u32 screen[2][BUFFER_WORDS], store[2][BUFFER_WORDS];
static const u32 screen_at[2] = { 0x7AA00000, 0x7AD00000 }, store_at[2] = { 0x67000000, 0x67300000 };
static int lively_one = 1;
static void picture(int i, u32 seed) { for (u32 k = 0; k < FRAME; k++) decoded[i][k] = lively_one ? (u8)((k * 7 + k / LINE * 13) ^ seed) : 16; }
static u32 dot(const u8 *luma, const u8 *chroma, u32 x, u32 y, u32 bytes) { u32 v = (u32)luma[y * LINE + x] << 16 | (u32)chroma[y / 2 * LINE + (x & ~1u)] << 8 | chroma[y / 2 * LINE + (x | 1)]; return v ^ bytes * 0x01010101u; }

/* ---- the display: 60 refreshes a second. The renderer's own thread: it copies a picture into the hidden buffer, asks 32 times at most for a swap, and waits until it is seen ---- */
enum { REFRESH_US = 16667, HANDLE_IS = 0x5A5A, SEEN_IS = 0x5A5B, GUARD_IS = 0x5A5C, SCALER_IS = 0x5A5D, FINAL_ORDER = 0xE };
static struct { unsigned changes_at; int shown, next, blind, deaf, refuse, busy, asked, odd, clash, seen_bad; u32 is; } D;      /* is: which picture the shown buffer ought to hold; blind: after so many it does not say what is shown */
static struct { int scale_ms, takes, idle, wrong, orders, into_shown, not_one; } X;      /* the scaler: 1: takes none; does nothing; writes something else; orders of ours */
static struct { int stage, tries, never; unsigned at; int seen, held, done; u32 at_is; } R;      /* its thread; its event; its guard: 1, the thread has it, 2, we have it */
static u32 object[OBJECT / 4 + 64];
#define FIELD(at) object[(DRAWS + (at)) / 4]
static int ask_for_swap(void)
{
  if (D.busy && !R.stage) { D.busy--; return 0; }      /* to us, not to its own thread */
  if (D.refuse && !R.stage) return 0;
  if (D.next) { D.clash++; return 0; }                 /* one is on its way */
  if (!D.deaf) { D.next = 1; D.changes_at = (now_us / REFRESH_US + 1) * REFRESH_US; }
  return 1;
}
static u32 wanted;                                     /* where the picture lies that is to be seen next */
static int holds(int buffer, u32 at)                   /* that picture, dot by dot */
{
  for (u32 y = 0; y < (ROWS & ~3u); y++) for (u32 x = 0; x < COLUMNS; x++) if (screen[buffer][y * TO_LINE + x] != dot((const u8 *)at, (const u8 *)at + FILLED * LINE, x, y, FINAL_ORDER)) return 0;
  return 1;
}
static void go_on(void)
{
  if (D.next && now_us >= D.changes_at) { D.shown = !D.shown; D.next = 0; D.seen_bad += !holds(D.shown, wanted); }
  if (R.never || !R.stage || now_us < R.at) return;
  switch (R.stage) {
  case 1: if (R.held) { R.at = now_us + 1000; return; } R.held = 1; R.at = now_us + 4000; R.stage = 2; return;
  case 2: { int to = !D.shown;
    for (u32 i = 0; i < BUFFER_WORDS; i++) screen[to][i] = store[FIELD(0x1D4) != 0][i] ^ ALL_BYTES * 0x01010101u ^ FINAL_ORDER * 0x01010101u;
    u32 *l = &FIELD(LAST); memset(l, 0, WORDS * 4); l[0] = store_at[FIELD(0x1D4) != 0]; l[4] = ALL_BYTES; l[5] = ROWS & ~3u; l[6] = COLUMNS; l[7] = TO_LINE; l[8] = 0x13;
    l[O_TO] = screen_at[to]; l[O_TO_ORDER] = FINAL_ORDER; l[O_TO_ROWS] = ROWS & ~3u; l[O_TO_COLUMNS] = COLUMNS; l[O_TO_LINE] = TO_LINE; l[O_TO_KIND] = 0x13;
    R.stage = 3; R.tries = 0; return; }
  case 3: if (ask_for_swap()) { R.stage = 4; R.at = now_us; return; } R.at = now_us + 1000; if (++R.tries < 32) return; object[BROKEN / 4] = 1; break;
  case 4: if (D.next) return; FIELD(0x1D4) = !FIELD(0x1D4); break;
  }
  R.stage = 0; R.held = 0; R.seen = 1; R.done++;
}
static void its_end(void) { for (int i = 0; !R.seen; my_sleep(1)) if (++i > 2000) { check("the renderer comes to an end with its picture", 0); exit(1); } }
static void renderer_draws(int i)                      /* as Receive does: it waits for the one before, converts, and leaves the rest to its thread */
{
  u32 at = (u32)decoded[i];
  its_end();
  for (u32 y = 0; y < ROWS; y++) for (u32 x = 0; x < COLUMNS; x++) store[FIELD(0x1D4) != 0][y * TO_LINE + x] = dot(decoded[i], decoded[i] + FILLED * LINE, x, y, ALL_BYTES);
  FIELD(SOURCE) = at; wanted = at; my_sleep(5); R.seen = 0; R.stage = 1; R.at = now_us + 1500;
}
static DWORD my_wait(HANDLE h, DWORD ms)
{
  for (;; my_sleep(1)) {
    if (h == (HANDLE)SEEN_IS && R.seen) return 0;
    if (h == (HANDLE)GUARD_IS && !R.held) { R.held = 2; return 0; }
    if ((h != (HANDLE)SEEN_IS && h != (HANDLE)GUARD_IS) || !ms--) return 0x102;
  }
}
static int my_release(HANDLE h, int n, int *before) { if (h != (HANDLE)GUARD_IS || n != 1 || before || R.held != 2) D.odd++; R.held = 0; return 1; }
static int scaler(const u32 *o)                        /* the first step of the renderer, with whatever place it is given */
{
  int i, to = o[O_TO] == screen_at[0] ? 0 : o[O_TO] == screen_at[1] ? 1 : -1;
  X.orders++;
  if (X.takes) return 0;
  my_sleep((unsigned)X.scale_ms);
  for (i = 0; i < PICTURES && o[O_LUMA] != (u32)decoded[i]; i++) {}
  if (to < 0 || i == PICTURES || o[O_CHROMA] != o[O_LUMA] + FILLED * LINE || o[2] || o[O_CHROMA_ORDER] != 0xA || o[O_LUMA_ORDER] != 0xF || o[O_ROWS] != (ROWS & ~3u) || o[O_COLUMNS] != COLUMNS || o[O_LINE] != LINE ||
      o[O_KIND] != NV12 || o[O_TO_2] || o[11] || o[12] || o[O_TO_ROWS] != (ROWS & ~3u) || o[O_TO_COLUMNS] != COLUMNS || o[O_TO_LINE] != TO_LINE || o[O_TO_KIND] != 0x13 || o[O_HALVES] || o[19] || o[O_MIX] || o[O_IS_CUT] != 1 ||
      o[O_CUT] != 1 || o[O_CUT_H] != 68 || o[O_CUT_W] != 92 || o[O_CUT_X] != 2 || o[O_CUT_Y] != 1) { X.not_one++; return 1; }
  for (int k = O_IS_CUT + 1; k < O_CUT; k++) if (o[k]) X.not_one++;
  if (to == D.shown || D.next) X.into_shown++;
  wanted = o[O_LUMA];
  if (!X.idle) for (u32 y = 0; y < o[O_ROWS]; y++) for (u32 x = 0; x < o[O_COLUMNS]; x++) screen[to][y * TO_LINE + x] = dot(decoded[i], (u8 *)o[O_CHROMA], x, y, o[O_TO_ORDER]) + (u32)(X.wrong && x == 40 && y == 16);
  return 1;
}
static int my_device(HANDLE h, u32 code, void *in, u32 in_n, void *out, u32 out_n, u32 *put, void *late)
{
  go_on();
  if (late || (h == (HANDLE)HANDLE_IS && put)) D.odd++;
  if (h == (HANDLE)HANDLE_IS && code == 0x80000018u) { if (in || in_n || out_n != 12) D.odd++; if (D.blind && !--D.blind) { D.blind = 1; return 0; } ((u32 *)out)[0] = 0x7 | (u32)D.shown << 3 | 0xF0; return 1; }
  if (h == (HANDLE)HANDLE_IS && code == 0x80000084u) { if (in_n != 4 || *(u32 *)in != 4 || out || out_n || R.held != 2) D.odd++; D.asked++; return ask_for_swap(); }
  if (h == (HANDLE)SCALER_IS && code == 0x1509) { if (in_n != 0xA4 || out_n != 4 || !put || R.held != 2 || !R.seen) D.odd++; return scaler(in); }
  D.odd++;
  return 0;
}

/* ---- the unit's library for its memory ---- */
static int mapped, no_library, no_map, maps;
static BOOL my_memory(HANDLE h, DWORD what, void *in, DWORD in_n, void *out, DWORD out_n, DWORD *put)
{
  u32 *w = in;
  if (h != (HANDLE)0x77 || in_n != 8 || put) { D.odd++; return 0; }
  if (what == LET_GO) { if ((w[0] != (u32)screen[0] && w[0] != (u32)screen[1]) || w[1] != TO_LINE * (ROWS & ~3u) * 4 || out || out_n) D.odd++; mapped--; return 1; }
  if (what != MAP_IT || out_n != 4 || w[1] != TO_LINE * (ROWS & ~3u) * 4) { D.odd++; return 0; }
  if (no_map && no_map == 1 + mapped) return 0;
  for (int i = 0; i < 2; i++) if (w[0] == screen_at[i]) { *(u32 *)out = (u32)screen[i]; mapped++; maps++; return 1; }
  D.odd++;
  return 0;
}
static HANDLE my_library(const wchar_t *name) { return no_library || wcscmp(name, L"PhysicalMemory.dll") ? INVALID_HANDLE_VALUE : (HANDLE)0x77; }
HANDLE fake_load(const wchar_t *name) { (void)name; return (HANDLE)1; }
HANDLE dll_load(const char *name) { (void)name; return (HANDLE)1; }
void *dll_function(HANDLE dll, const char *name) { (void)dll; return !strcmp(name, "LoadKernelLibrary") ? (void *)my_library : !strcmp(name, "KernelLibIoControl") ? (void *)my_memory : 0; }
static int no_call;
void *fake_function(HANDLE dll, const wchar_t *name) { (void)dll; return no_call == 1 ? 0 : !wcscmp(name, L"DeviceIoControl") ? (void *)my_device : no_call == 2 || wcscmp(name, L"ReleaseSemaphore") ? 0 : (void *)my_release; }

/* ---- the renderer ---- */
enum { FILE_BYTES = 0x10000 };
static u8 *file;                                       /* its file in memory */
static u32 before[OBJECT / 4 + 64];
static u8 file_before[FILE_BYTES];
static void put32(u32 at, u32 v) { memcpy(file + at, &v, 4); }
static int none_readable;
static unsigned gone_at, taken_at;                      /* from then on the plane is being taken down; the display is the camera's */
static int is_ours(int closely) { return now_us < gone_at && (!closely || now_us < taken_at); }
static int can_read(const u8 *p, u32 n)
{
  const u8 *o = (const u8 *)object, *s = (const u8 *)screen;
  if (none_readable) return 0;
  return (p >= o && p + n <= o + OBJECT) || (p >= file && p + n <= file + FILE_BYTES) || (p >= s && p + n <= s + sizeof screen);
}
static void begin(void)
{
  if (!file) { u8 *p = malloc(2 * FILE_BYTES); file = (u8 *)(((u32)p + FILE_BYTES - 1) & ~(u32)(FILE_BYTES - 1)); for (int i = 0; i < PICTURES; i++) decoded[i] = malloc(FRAME); }
  memset(file, 0, FILE_BYTES); memset(object, 0, sizeof object); memset(screen, 0x11, sizeof screen);
  memset(&D, 0, sizeof D); memset(&X, 0, sizeof X); memset(&R, 0, sizeof R); R.seen = 1; X.scale_ms = 6;
  for (u32 i = 0; i < 30; i++) put32(DRAWS_TABLE + 4 * i, (u32)file + drawing[i]);
  object[0] = (u32)file + OBJECT_TABLE; object[FILTER / 4] = (u32)file + FILTER_TABLE; object[DRAWS / 4] = (u32)file + DRAWS_TABLE; object[SEEN / 4] = SEEN_IS; object[GUARD / 4] = GUARD_IS;
  FIELD(DEVICE) = HANDLE_IS; FIELD(SCALER) = SCALER_IS; FIELD(ENABLED) = 1; FIELD(BUFFER) = screen_at[0]; FIELD(BUFFER + 4) = screen_at[1]; FIELD(STORE) = store_at[0]; FIELD(STORE_2) = store_at[1];
  FIELD(WIDE) = COLUMNS; FIELD(HIGH) = ROWS; FIELD(CUT_W) = 92; FIELD(CUT_H) = 68; FIELD(CUT_X) = 2; FIELD(CUT_Y) = 1; FIELD(CHROMA_ORDER) = 0xA; FIELD(0x164) = TO_LINE; FIELD(0x180) = COLUMNS; FIELD(0x184) = ROWS & ~3u;
  now_us = 100 * REFRESH_US + 700; said[0] = 0; longest = 0; none_readable = no_call = no_library = no_map = mapped = maps = 0; gone_at = taken_at = ~0u; lively_one = 1; device = 0; release = 0; memory = 0;
  for (int i = 0; i < PICTURES; i++) picture(i, (u32)i * 0x35 + 1);
  direct_want(0); direct_want(1); direct_begin();
}
static void *filter(void) { return (u8 *)object + FILTER; }
static void as_ever(int i) { renderer_draws(i); direct_check(filter(), (u32)decoded[i], can_read, is_ours); }
static int directly(int i) { if (!direct_draw(filter(), (u32)decoded[i], is_ours)) return 0; return direct_seen(is_ours) != 0; }
static void begun(void) { begin(); as_ever(0); }
static int has(const char *t) { return strstr(said, t) != 0; }
static int right(void) { return !D.odd && !D.clash && !D.seen_bad && !X.into_shown && !X.not_one && R.held != 2 && !mapped && !object[BROKEN / 4]; }
static void keep(void) { memcpy(before, object, sizeof object); memcpy(file_before, file, FILE_BYTES); }
static int same(void) { return !memcmp(before, object, sizeof object) && !memcmp(file_before, file, FILE_BYTES); }
/* it is refused for that reason, nothing has been asked of the scaler or the display, and the renderer goes on */
static int refused(const char *why) { int ok = direct_state == DIRECT_REFUSED && has(why) && !X.orders && !directly(1) && !X.orders && right(); if (!ok) printf("      %d, %d orders\n%s", direct_state, X.orders, said); return ok; }
static int goes_on(void) { int n = D.seen_bad; renderer_draws(1); its_end(); return D.seen_bad == n && holds(D.shown, (u32)decoded[1]) && !object[BROKEN / 4]; }

int main(void)
{
  begin(); renderer_draws(0); its_end(); keep(); direct_check(filter(), (u32)decoded[0], can_read, is_ours); printf("%s", said);
  check("the renderer has drawn one: the same picture directly is the same", direct_state == DIRECT_ON && has("the same picture both ways") && X.orders == 1);
  check("nothing of that is seen, nothing in the renderer is changed, and the memory is given back", !D.asked && right() && same());
  { int well = 1; u32 t = my_ticks(); for (int i = 0; i < 200; i++) { picture((i + 1) % 4, (u32)i * 7 + 3); well &= directly((i + 1) % 4) && holds(D.shown, (u32)decoded[(i + 1) % 4]); }
    t = my_ticks() - t; check("200 pictures: each one is on the screen when it is said to be, dot by dot", well && right()); check("at each refresh of the screen", t > 3300 && t < 3380); check("and it stays with that", direct_state == DIRECT_ON && same()); }
  said[0] = 0; direct_end(); printf("%s", said); check("the log tells how long the scaler took and how many made it", has("200 pictures directly") && has("6:20") && has("begun at once after the last one: 199; seen after one refresh 199, two 0") && longest < 1000);
  check("the renderer draws the next one as if nothing had been", goes_on() && right()); check("and then directly again", directly(2) && holds(D.shown, (u32)decoded[2]) && right());

  begun(); check("right after one of the renderer's own, which is still on its way: that one is seen first", (renderer_draws(1), directly(2)) && R.done == 2 && holds(D.shown, (u32)decoded[2]) && right());
  check("how long a draw is to wait for the refresh after the next: it is done in the middle between the two", direct_rest() == 19); X.scale_ms = 30; for (int i = 0; i < 40; i++) directly(i % 4); check("never less than a little", direct_rest() == 5);
  begun(); X.scale_ms = 18; for (int i = 0; i < 295; i++) directly(i % 4); check("too slow for each refresh: not judged in the first ten seconds, when the decoder catches up", direct_state == DIRECT_ON && !has("missed")); for (int i = 0; i < 115; i++) directly(i % 4); check("nor too soon after them", direct_state == DIRECT_ON);
  for (int i = 0; i < 20; i++) directly(i % 4); check("but then it is said, and goes on directly", direct_state == DIRECT_SLOW && has("missed the next refresh") && directly(1) && right());
  begun(); X.scale_ms = 18; for (int i = 0; i < 500; i++) { directly(i % 4); my_sleep(20); } check("pauses between them say nothing of that", direct_state == DIRECT_ON);
  begun(); for (int i = 0; i < 1200; i++) { X.scale_ms = i % 6 ? 6 : 18; directly(i % 4); } check("one of six too late: no matter", direct_state == DIRECT_ON && right());

  begin(); X.wrong = 1; as_ever(0); check("one dot is not the same: it is not done, and never seen", direct_state == DIRECT_REFUSED && has("the picture is not the same") && has("1 of ") && has("row 16, word 40:") && !D.asked && right() && !directly(1) && goes_on());
  begin(); renderer_draws(0); X.idle = 1; as_ever(0); check("the scaler says yes and does nothing, and the very same picture lay there: noticed", holds(D.shown, (u32)decoded[0]) && direct_state == DIRECT_REFUSED && has("not the same") && !D.asked && right() && goes_on());
  begin(); X.takes = 1; as_ever(0); check("the scaler takes no such order", direct_state == DIRECT_REFUSED && has("does not take the order") && right() && goes_on());
  begin(); lively_one = 0; picture(0, 0); for (int i = 0; i < 200; i++) as_ever(0); check("a picture all in one colour tells nothing, however often it comes: another one is waited for", direct_state == DIRECT_SOON && !X.orders && right()); check("only one of eight is looked at", maps > 40 && maps <= 2 * 200 / EACH_DULL + 2);
  lively_one = 1; for (int i = 0; i < EACH_DULL; i++) as_ever(1); check("which comes", direct_state == DIRECT_ON && right());
  begin(); no_library = 1; as_ever(0); check("the display's memory cannot be read, so nothing can be compared: it is not done", refused("memory cannot be read") && goes_on());
  begin(); no_map = 1; as_ever(0); check("nor one of the buffers", refused("memory cannot be read") && goes_on()); begin(); no_map = 2; as_ever(0); check("nor the other one, and the first is given back", refused("memory cannot be read") && goes_on());

  begun(); FIELD(0x180) = 80; { int n = X.orders; check("another size: the renderer draws, and it is compared once more", !directly(1) && direct_state == DIRECT_SOON && X.orders == n && has("180 has become 50 from 60") && right()); }
  begun(); direct_state = DIRECT_SLOW; FIELD(CUT_X) = 4; check("the same if it was too slow", !directly(1) && direct_state == DIRECT_SOON); FIELD(CUT_X) = 2; as_ever(1); check("and all is well again", direct_state == DIRECT_ON && directly(2) && right());
  begun(); FIELD(ENABLED) = 0; check("the plane is off: the renderer knows what to do", !directly(1) && direct_state == DIRECT_ON && X.orders == 1); FIELD(ENABLED) = 1; check("on again", directly(1) && right());
  begun(); object[BROKEN / 4] = 1; check("the renderer has given up: it is to say so itself", !directly(1) && X.orders == 1); object[BROKEN / 4] = 0;
  begun(); check("another renderer than the one that was looked at", !direct_draw((u8 *)filter() + 4, (u32)decoded[1], is_ours) && X.orders == 1);
  begun(); direct_want(0); check("it is not wanted any more", !directly(1) && X.orders == 1 && direct_state == DIRECT_NOT && direct_rest() == 0); as_ever(1); check("nor looked at", X.orders == 1);

  begun(); D.busy = 5; check("a swap is refused at first: asked again", directly(1) && direct_state == DIRECT_ON && right()); said[0] = 0; direct_end(); check("and counted", has("refused 5 times"));
  begun(); directly(1); D.refuse = 1; { int n = D.asked; check("always refused: it ends after as many tries as the renderer itself makes", !directly(2) && direct_state == DIRECT_REFUSED && D.asked == n + 32 && has("the display takes no swap") && right()); } check("and the renderer draws on", goes_on());
  begun(); directly(1); D.deaf = 1; { u32 t = my_ticks(); check("taken, but never seen: it ends after a tenth of a second", !directly(2) && direct_state == DIRECT_REFUSED && my_ticks() - t < 130 && has("taken, but not seen")); } D.deaf = 0; check("and the renderer draws on", goes_on());
  begun(); D.blind = 1; check("the display does not say what is shown: nothing is asked of the scaler", !directly(1) && direct_state == DIRECT_REFUSED && X.orders == 1 && right());
  begun(); D.blind = 2; check("nor any more afterwards", direct_draw(filter(), (u32)decoded[1], is_ours) && !direct_seen(is_ours) && direct_state == DIRECT_REFUSED && has("does not say any more"));
  begin(); D.blind = 1; as_ever(0); check("nor when it is compared", direct_state == DIRECT_REFUSED && !X.orders && right());
  begun(); X.takes = 1; check("the scaler takes no more: the renderer draws that very picture", !directly(1) && direct_state == DIRECT_REFUSED && !D.asked && right() && goes_on());
  begun(); R.held = 1; check("the guard cannot be had", !directly(1) && direct_state == DIRECT_REFUSED && X.orders == 1); R.held = 0;
  begun(); direct_draw(filter(), (u32)decoded[1], is_ours); direct_want(0); D.deaf = 1; D.next = 0; direct_seen(is_ours); check("it is not wanted any more just as a swap fails: that stays so", direct_state == DIRECT_NOT);
  begun(); check("nothing is on its way: nothing is waited for", !direct_seen(is_ours));

  /* the camera, a call or the home key: hide() ends the gate, and then takes the plane down; the camera takes the display first, without a word. Neither says anything about this way */
  begun(); directly(1); { int n = X.orders, a = D.asked; gone_at = now_us; check("the plane goes before the draw: the picture is dropped, and nothing is asked of the scaler or the display", direct_draw(filter(), (u32)decoded[2], is_ours) == -1 && X.orders == n && D.asked == a && direct_state == DIRECT_ON && right()); }
  begun(); directly(1); R.never = 1; renderer_draws(3); { int n = X.orders, a = D.asked; gone_at = now_us + 3000; R.never = 0; check("while the renderer's last one is waited for: the same", direct_draw(filter(), (u32)decoded[2], is_ours) == -1 && X.orders == n && D.asked == a && direct_state == DIRECT_ON && R.held != 2); }
  begun(); directly(1); { int a = D.asked; gone_at = now_us + 3000; check("while the scaler works: no swap any more", direct_draw(filter(), (u32)decoded[2], is_ours) == -1 && D.asked == a && direct_state == DIRECT_ON && right()); }
  begun(); directly(1); D.refuse = 1; { int a = D.asked; gone_at = now_us + 15000; check("while a swap is asked for: no further one", direct_draw(filter(), (u32)decoded[2], is_ours) == -1 && D.asked > a && D.asked < a + 20 && direct_state == DIRECT_ON && !has("no swap") && right()); }
  begun(); directly(1); D.refuse = 1; taken_at = now_us; check("the camera has the display, and it takes no swap: no verdict, and the renderer does as ever", direct_draw(filter(), (u32)decoded[2], is_ours) == 0 && direct_state == DIRECT_ON && has("that says nothing") && right());
  begun(); directly(1); D.deaf = 1; direct_draw(filter(), (u32)decoded[2], is_ours); { u32 t = my_ticks(); gone_at = now_us + 5000; check("the plane goes before the picture is seen: no verdict, and no long wait", !direct_seen(is_ours) && direct_state == DIRECT_ON && my_ticks() - t < 10); }
  begun(); directly(1); D.deaf = 1; direct_draw(filter(), (u32)decoded[2], is_ours); taken_at = now_us; check("the camera takes the display before: no verdict", !direct_seen(is_ours) && direct_state == DIRECT_ON && !has("drawn as before"));
  begin(); renderer_draws(0); its_end(); gone_at = now_us; direct_check(filter(), (u32)decoded[0], can_read, is_ours); check("the plane goes before the comparison", direct_state == DIRECT_SOON && !X.orders && !maps && right());
  begin(); X.wrong = 1; taken_at = 0; as_ever(0); check("a comparison while the camera has the display: no verdict", direct_state == DIRECT_SOON && has("that says nothing") && right());

  /* another renderer, and what the car's thread may do at any time */
  begun(); for (int i = 0; i < 9; i++) directly(i % 4); direct_draw(filter(), (u32)decoded[1], is_ours); direct_end(); direct_seen(is_ours); said[0] = 0; direct_end(); check("ended with one on its way, and seen afterwards", has("10 pictures directly")); direct_begin(); said[0] = 0; direct_end(); check("begun anew: nothing is left to tell", !said[0] && direct_state == DIRECT_SOON);
  begun(); check("begun anew: it is compared anew, and not before", (direct_begin(), !directly(1)) && X.orders == 1 && (as_ever(2), direct_state == DIRECT_ON) && X.orders == 2 && directly(3) && right());
  begun(); direct_state = DIRECT_REFUSED; direct_begin(); check("another renderer: what was refused is looked at once more", direct_state == DIRECT_SOON); direct_want(0); direct_begin(); check("not if it is not wanted", direct_state == DIRECT_NOT);
  begun(); direct_draw(filter(), (u32)decoded[1], is_ours); direct_want(1); check("wanted anew while one is on its way: that one is seen all the same", direct_seen(is_ours) != 0 && direct_state == DIRECT_SOON && right()); as_ever(2); check("and it goes on", directly(3) && right());

  begin(); R.never = 1; renderer_draws(0); for (int i = 0; i < 4; i++) direct_check(filter(), (u32)decoded[0], can_read, is_ours); check("the renderer still has the last picture: it is asked again later", direct_state == DIRECT_SOON && !X.orders); direct_check(filter(), (u32)decoded[0], can_read, is_ours);
  check("but not for ever", direct_state == DIRECT_REFUSED && !X.orders && has("come to an end"));
  begin(); FIELD(ENABLED) = 0; as_ever(0); check("the plane is not on yet: later", direct_state == DIRECT_SOON && !X.orders && right());
  begin(); renderer_draws(0); its_end(); object[BROKEN / 4] = 1; direct_check(filter(), (u32)decoded[0], can_read, is_ours); check("the renderer has given up before", direct_state == DIRECT_REFUSED && !X.orders);
  begin(); object[GUARD / 4] = 0; direct_check(filter(), (u32)decoded[0], can_read, is_ours); check("its guard cannot be had", refused("guard is held"));
  begin(); none_readable = 1; as_ever(0); check("the object cannot be read", refused("not the known one"));
  begin(); no_call = 1; as_ever(0); check("no such function on the unit", refused("cannot be asked")); begin(); no_call = 2; as_ever(0); check("nor the other one", refused("cannot be asked"));
  begin(); object[FILTER / 4] += 4; as_ever(0); check("another table", refused("not the known one"));
  begin(); object[0] += 4; as_ever(0); check("another object", refused("not the known one"));
  begin(); object[DRAWS / 4] += 4; as_ever(0); check("another part that draws", refused("not the known one"));
  int all_seen = 1;
  for (u32 i = 0; i < 30; i++) { begin(); put32(DRAWS_TABLE + 4 * i, (u32)file + drawing[i] + 4); as_ever(0); all_seen &= refused("not the known one"); }
  check("one other function among the thirty", all_seen);
  static const struct { u32 at, is; } wrong[] = { { DEVICE, 0 }, { DEVICE, 0xFFFFFFFF }, { SCALER, 0 }, { SCALER, 0xFFFFFFFF }, { OTHER_WAY, 1 }, { HALVES, 1 }, { STYLE, 2 }, { BUFFER, 0 }, { BUFFER + 4, 0 }, { BUFFER + 4, 0x7AA00000 } };
  all_seen = 1;
  for (u32 i = 0; i < sizeof wrong / sizeof *wrong; i++) { begin(); renderer_draws(0); its_end(); FIELD(wrong[i].at) = wrong[i].is; direct_check(filter(), (u32)decoded[0], can_read, is_ours); all_seen &= refused("draws in another way"); }
  check("no handle, in halves, in another way, one buffer only", all_seen);
  static const struct { u32 word, is; } other[] = { { O_LUMA, 0x60000000 }, { O_TO, 0x60000000 }, { O_TO_KIND, 0x42 }, { O_TO_ROWS, 0 }, { O_TO_ROWS, 0x801 }, { O_TO_COLUMNS, 0 }, { O_TO_COLUMNS, TO_LINE + 1 }, { O_TO_LINE, 0x801 } };
  all_seen = 1;
  for (u32 i = 0; i < sizeof other / sizeof *other; i++) { begin(); renderer_draws(0); its_end(); (&FIELD(LAST))[other[i].word] = other[i].is; direct_check(filter(), (u32)decoded[0], can_read, is_ours); all_seen &= refused("not as it was read"); }
  static const struct { u32 at, is; } field[] = { { SOURCE, 0x1000 }, { WIDE, 0 }, { WIDE, 0x801 }, { HIGH, 0 }, { HIGH, 0x801 } };
  for (u32 i = 0; i < sizeof field / sizeof *field; i++) { begin(); renderer_draws(0); its_end(); FIELD(field[i].at) = field[i].is; direct_check(filter(), (u32)decoded[0], can_read, is_ours); all_seen &= refused("not as it was read"); }
  check("its last order is another one than expected: nothing is done", all_seen);
  check("each line fits into the log", longest < 1000);
  printf("%d checks, %d failed\n", checks, fails);
  return fails != 0;
}
