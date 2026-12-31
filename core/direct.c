/* direct.c - a picture straight into the display, without the renderer's second step. plane.c says when.
 * By mazzarin, from Mjolnir 0.1.26 (https://github.com/mazzarin/sensus-apps), whose lines in the log look the same. "Seen in a car" is theirs, with Mjolnir.
 *
 * The unit's renderer needs two steps for each picture, one after the other: it converts what the decoder gives into a store of its own (5 ms), and its own thread copies that into the buffer of the
 * display that is not shown, and asks for a swap. From converted to seen it took 15 to 31 ms in a car (0.1.21, 0.1.22), so the copy needs some 15: together more than one refresh of the
 * screen, 16.7 ms, and nearly each picture stayed for two. The display itself took a new one at each refresh: 255 of 255 (0.1.22). So here the first step writes into the hidden buffer at once.
 *
 * Seen in a car (0.1.23, 28 Dec): 5 ms a picture, 7 with 940x1080, and 92 to 94 of 100 pictures stayed for one refresh, 50 to 55 a second.
 *
 * Both steps are the same call to the unit's scaler, with an order of 41 words. READ in DTDVideoRenderer.dll of an IHU 3.0: they have the same size, line length and kind of colours; only the place
 * and the order of the bytes differ. So the first half of our order is the renderer's first step, and the second half is taken from the last order that it has given itself.
 * Nothing in the renderer is changed. Its guard is held for each order and each swap, and nothing is done before its own last picture is seen.
 *
 * Whether that is right shows itself before anything of it is seen: the renderer draws a picture as ever; the same one is put into the hidden buffer directly; and both buffers are compared. If they
 * are not the same, or cannot be read, all goes on as before. The driver's memory library, by which the buffers are read, is the one by which the renderer clears them.
 *
 * All of this belongs to the thread that draws, from direct_begin() to direct_end(). plane.c only says what it wants, and reads direct_state. The camera may take the display at any time: so
 * graph30.c is asked right before each swap whether it is taking the plane away. The display itself is asked by it each 100 ms, and by refuse(): what fails without the plane says nothing about this way. */
#include "internal.h"

enum { PLANE = 4, SHOWN = (int)0x80000018, SWAP = (int)0x80000084, SCALE = 0x1509 };      /* the video plane; which of its buffers is shown, a bit for each plane; the other one, please; an order for the scaler */
enum { OBJECT = 0x8D0, FILTER = 0xC, DRAWS = 0x3A0 };  /* the renderer's object, the part of it that others know as a filter, and the part that draws */
enum { BROKEN = 0x894, SEEN = 0x8A0, GUARD = 0x8B4 };  /* in the object: a picture could not be shown, and it takes none from then on; an event, set while no picture is on its way; one at a time */
enum { DEVICE = 0x38, SCALER = 0x3C, LAST = 0x44, SOURCE = 0x190, STORE = 0x1C8, STORE_2 = 0x1DC, BUFFER = 0x214, STYLE = 0x21C, HALVES = 0x224, ENABLED = 0x228, OTHER_WAY = 0x2A4 };      /* in the part that draws */
enum { WIDE = 0x148, HIGH = 0x14C, CUT_X = 0x154, CUT_Y = 0x158, CUT_W = 0x15C, CUT_H = 0x160, CHROMA_ORDER = 0x298 };      /* there, too: the decoder's picture, and what is used of it */
enum { FILTER_TABLE = 0x620, OBJECT_TABLE = 0x540, DRAWS_TABLE = 0x820 };      /* from the start of the file in memory */
static const unsigned short drawing[30] = {            /* the functions of the part that draws */
  0x92B0, 0xB310, 0xB2EC, 0x9F80, 0x92B8, 0x7230, 0x7278, 0x7254, 0x729C, 0x72D8, 0x72E0, 0x72EC, 0x72C0, 0xB988, 0x72C8,
  0x9428, 0x9448, 0x93A4, 0x9300, 0xA18C, 0xBC38, 0x90F4, 0x91D4, 0xA260, 0xA2E4, 0xA318, 0xA51C, 0x93A0, 0xA6C0, 0x931C };
/* the order, in words */
enum { O_LUMA, O_CHROMA, O_CHROMA_ORDER = 3, O_LUMA_ORDER, O_ROWS, O_COLUMNS, O_LINE, O_KIND, O_TO, O_TO_2, O_TO_ORDER = 13, O_TO_ROWS, O_TO_COLUMNS, O_TO_LINE, O_TO_KIND, O_HALVES,
       O_MIX = 20, O_IS_CUT, O_CUT = 36, O_CUT_H, O_CUT_W, O_CUT_X, O_CUT_Y, WORDS };
enum { NV12 = 0x42, LINE = 0x800, ALL_BYTES = 0xF, ROWS_OF = 32 };      /* the decoder's pictures: the kind, the line length, the rows are filled up to a multiple of this */
static int dot_bytes(u32 kind) { return kind == 6 ? 2 : kind == 0x15 ? 3 : kind == 0x13 ? 4 : 0; }      /* of the display's kinds; 0: another one */

enum { TRIES = 32, NOT_SEEN_MS = 100, WAIT_MS = 100, WAITS = 5 };      /* the renderer gives up after 32 tries, too */
enum { AT_ONCE_MS = 2, LATE_MS = 25, JUDGED = 120, MOST_LATE = 25, SETTLE_MS = 10000 };      /* of so many that were begun at once after the last one, so many of 100 may miss the next refresh. Not right after the opening, when the decoder catches up */
enum { MOST_MS = 24 };

typedef int (*device_call)(HANDLE, u32, void *, u32, void *, u32, u32 *, void *);
typedef int (*release_call)(HANDLE, int, int *);
static device_call device;
static release_call release;
volatile int direct_state = DIRECT_NOT;
#define WORD(p, at) (*(const volatile u32 *)((const u8 *)(p) + (at)))

/* ---- by the thread that draws ---- */
static const u8 *it;                                   /* the renderer's object; 0: not looked at yet */
static const unsigned short looks[] = { DEVICE, SCALER, BUFFER, BUFFER + 4, STYLE, HALVES, OTHER_WAY, WIDE, HIGH, CUT_X, CUT_Y, CUT_W, CUT_H, CHROMA_ORDER, 0x164, 0x180, 0x184, 0x2A8 };
enum { LOOKS = sizeof looks / sizeof *looks };
static u32 looked[LOOKS], order[WORDS];
static int waits, dull, was, pending;                  /* dull: 0, or the pictures since a dull one, with that. pending: a swap of ours has been taken and is not seen yet */
static u32 rows_filled, begun_at, seen_last, judged, late, on_since;
static struct { u32 n, scaled, scale_ms, scale_most, took[MOST_MS + 1], refused, at_once, on[4]; } sum;

static int from(int a, int to) { return __sync_bool_compare_and_swap(&direct_state, a, to); }
static int is_on(void) { int s = direct_state; return s == DIRECT_ON || s == DIRECT_SLOW; }
static void refuse(const char *why, plane_ours ours)
{
  if (!ours(1)) { LOG("[direct] %s, but the display is not ours any more: that says nothing", why); return; }
  LOGE("[direct] %s: the pictures are drawn as before", why);
  if (!from(DIRECT_ON, DIRECT_REFUSED) && !from(DIRECT_SLOW, DIRECT_REFUSED)) from(DIRECT_SOON, DIRECT_REFUSED);      /* not if it is not wanted any more */
}
static int functions(void)
{
  if (!device) {
    HANDLE c = LoadLibraryW(L"coredll.dll");
    if (c) { release = (release_call)GetProcAddressW(c, L"ReleaseSemaphore"); device = (device_call)GetProcAddressW(c, L"DeviceIoControl"); }
  }
  return device && release;
}
static const u8 *known(void *renderer, int (*readable)(const u8 *, u32))
{
  const u8 *o = (const u8 *)renderer - FILTER;
  if (!readable(o, OBJECT)) return 0;
  u32 file = WORD(renderer, 0) - FILTER_TABLE;
  if ((file & 0xFFF) || WORD(o, 0) != file + OBJECT_TABLE || WORD(o, DRAWS) != file + DRAWS_TABLE) return 0;
  const u8 *f = (const u8 *)file;
  if (!readable(f + DRAWS_TABLE, sizeof drawing / sizeof *drawing * 4)) return 0;
  for (u32 i = 0; i < sizeof drawing / sizeof *drawing; i++) if (WORD(f, DRAWS_TABLE + 4 * i) != file + drawing[i]) return 0;
  return o;
}
static int shown(const u8 *d)                          /* which of the two buffers; -1: it cannot be read */
{
  u32 v[3] = { 0 };
  return device((HANDLE)WORD(d, DEVICE), (u32)SHOWN, 0, 0, v, sizeof v, 0, 0) ? (int)(v[0] >> (PLANE - 1) & 1) : -1;
}
static int scale(const u8 *d, u32 at, int to)          /* the picture at `at` into that buffer. It is there when this returns: the renderer asks for the swap right after its own */
{
  u32 answer = 0, got = 0, t = GetTickCount();
  order[O_LUMA] = at; order[O_CHROMA] = at + rows_filled * LINE; order[O_TO] = WORD(d, BUFFER + 4 * to);
  int ok = device((HANDLE)WORD(d, SCALER), SCALE, order, sizeof order, &answer, sizeof answer, &got, 0);
  t = GetTickCount() - t;
  sum.scaled++; sum.scale_ms += t; if (t > sum.scale_most) sum.scale_most = t;
  sum.took[t < MOST_MS ? t : MOST_MS]++;
  return ok;
}
/* The renderer has just given an order for its second step, for the picture that lies at `at`: ours is made of what it has noted for the first one, and of the second half of that. 0: something is not
 * as it was read */
static int make_order(const u8 *d, u32 at)
{
  const volatile u32 *l = (const volatile u32 *)(d + LAST);
  int fits = (l[O_LUMA] == WORD(d, STORE) || l[O_LUMA] == WORD(d, STORE_2)) && (l[O_TO] == WORD(d, BUFFER) || l[O_TO] == WORD(d, BUFFER + 4)) && WORD(d, SOURCE) == at && dot_bytes(l[O_TO_KIND])
    && l[O_TO_ROWS] && l[O_TO_COLUMNS] && l[O_TO_COLUMNS] <= l[O_TO_LINE] && l[O_TO_LINE] <= LINE && l[O_TO_ROWS] <= LINE && WORD(d, WIDE) && WORD(d, WIDE) <= LINE && WORD(d, HIGH) && WORD(d, HIGH) <= LINE;
  LOG("[direct] the renderer's last order: from %x to %x, %u x %u in lines of %u, kind %x, bytes %x, mixed %u; the decoder's picture: %u x %u at %x, noted as %x, of it %u x %u at %u,%u", l[O_LUMA], l[O_TO], l[O_TO_COLUMNS],
    l[O_TO_ROWS], l[O_TO_LINE], l[O_TO_KIND], l[O_TO_ORDER], l[O_MIX], WORD(d, WIDE), WORD(d, HIGH), at, WORD(d, SOURCE), WORD(d, CUT_W), WORD(d, CUT_H), WORD(d, CUT_X), WORD(d, CUT_Y));
  if (!fits) return 0;
  memset(order, 0, sizeof order);
  rows_filled = (WORD(d, HIGH) + ROWS_OF - 1) & ~(u32)(ROWS_OF - 1);
  order[O_CHROMA_ORDER] = WORD(d, CHROMA_ORDER); order[O_LUMA_ORDER] = ALL_BYTES;
  order[O_ROWS] = WORD(d, HIGH) & ~3u; order[O_COLUMNS] = WORD(d, WIDE) & ~3u; order[O_LINE] = LINE; order[O_KIND] = NV12;
  for (int i = O_TO; i <= O_TO_KIND; i++) order[i] = l[i];
  order[O_IS_CUT] = order[O_CUT] = 1;
  order[O_CUT_H] = WORD(d, CUT_H); order[O_CUT_W] = WORD(d, CUT_W); order[O_CUT_X] = WORD(d, CUT_X); order[O_CUT_Y] = WORD(d, CUT_Y);
  return 1;
}

/* ---- the display's memory, as the renderer gets at it to clear it. Only for the comparison ---- */
enum { MAP_IT = 1, LET_GO = 2, BY_NUMBER_LOAD = 1671, BY_NUMBER_CALL = 1489 };      /* coredll.dll's numbers for the two functions, by which the unit's own programs get them */
static HANDLE memory;
static BOOL (*ask_memory)(HANDLE, DWORD, void *, DWORD, void *, DWORD, DWORD *);
static void *function_or_number(HANDLE dll, const char *name, u32 number) { void *f = dll_function(dll, name); return f ? f : GetProcAddressW(dll, (const wchar_t *)number); }
static void unmap(volatile u32 *va, u32 bytes) { u32 where[2] = { (u32)va, bytes }; if (va) ask_memory(memory, LET_GO, where, sizeof where, 0, 0, 0); }
static volatile u32 *map(u32 at, u32 bytes, int (*readable)(const u8 *, u32))
{
  u32 where[2] = { at, bytes }, va = 0;
  if (!memory) {
    HANDLE core = dll_load("coredll.dll");
    HANDLE (*load)(const wchar_t *) = core ? function_or_number(core, "LoadKernelLibrary", BY_NUMBER_LOAD) : 0;
    ask_memory = core ? function_or_number(core, "KernelLibIoControl", BY_NUMBER_CALL) : 0;
    HANDLE m = load && ask_memory ? load(L"PhysicalMemory.dll") : 0;
    if (!m || m == INVALID_HANDLE_VALUE) return 0;
    memory = m;
  }
  if (!ask_memory(memory, MAP_IT, where, sizeof where, &va, sizeof va, 0) || !va) return 0;
  if (readable((const u8 *)va, 4) && readable((const u8 *)va + bytes - 4, 4)) return (volatile u32 *)va;
  unmap((volatile u32 *)va, bytes);
  return 0;
}

enum { EACH_ROW = 16, EACH_WORD = 8, LEAST_LIVELY = 200, EACH_DULL = 8 };      /* one row of so many is compared; one word of so many is spoiled before; so many must not be like the first one; after a dull picture one of so many is looked at */
typedef struct { u32 row, rows, words; } lines;        /* bytes from one row to the next; how many rows; words of 4 bytes in one */
static u32 lively(const volatile u32 *a, const lines *l) { u32 n = 0; for (u32 y = 0; y < l->rows; y += EACH_ROW) for (u32 x = 0; x < l->words; x++) n += a[y * l->row / 4 + x] != a[0]; return n; }
/* What lies there from before could be the very same picture. So it is spoiled, or an order that does nothing would look right */
static void spoil(volatile u32 *a, const lines *l) { for (u32 y = 0; y < l->rows; y += EACH_ROW) for (u32 x = 0; x < l->words; x += EACH_WORD) a[y * l->row / 4 + x] ^= 0xFFFFFFFFu; }
static u32 differ(const volatile u32 *a, const volatile u32 *b, const lines *l, u32 *all)
{
  u32 n = 0, told = 0;
  *all = 0;
  for (u32 y = 0; y < l->rows; y += EACH_ROW) for (u32 x = 0; x < l->words; x++) {
    u32 p = a[y * l->row / 4 + x], q = b[y * l->row / 4 + x];
    ++*all;
    if (p == q) continue;
    if (n++ % 997 == 0 && told++ < 6) LOG("[direct] row %u, word %u: %x as ever, %x directly", y, x, p, q);
  }
  return n;
}

/* 1: both ways give the same. The guard is held */
static int same_both_ways(const u8 *d, u32 at, int (*readable)(const u8 *, u32), plane_ours ours)
{
  int now = shown(d), well = 0;
  u32 bytes = dot_bytes(order[O_TO_KIND]), all = 0, wrong = 0, t = GetTickCount();
  lines l = { order[O_TO_LINE] * bytes, order[O_TO_ROWS], order[O_TO_COLUMNS] * bytes / 4 };
  if (now < 0) { refuse("the display does not say which buffer is shown", ours); return 0; }
  volatile u32 *a = map(WORD(d, BUFFER + 4 * now), l.row * l.rows, readable), *b = a ? map(WORD(d, BUFFER + 4 * !now), l.row * l.rows, readable) : 0;
  if (!a || !b) { LOGE("[direct] error %u", GetLastError()); refuse("the display's memory cannot be read", ours); }
  else if (lively(a, &l) < LEAST_LIVELY) dull = 1;      /* too dull to tell: another one is waited for */
  else {
    dull = 0;
    spoil(b, &l);
    if (!scale(d, at, !now)) { LOGE("[direct] error %u", GetLastError()); refuse("the scaler does not take the order", ours); }
    else if ((wrong = differ(a, b, &l, &all)) != 0) { LOG("[direct] %u of %u words are not the same", wrong, all); refuse("the picture is not the same", ours); }
    else { well = 1; LOG("[direct] the same picture both ways: %u words compared, %u ms; the scaler needed %u ms", all, GetTickCount() - t, sum.scale_ms); }
  }
  unmap(a, l.row * l.rows); unmap(b, l.row * l.rows);
  return well;
}

void direct_check(void *renderer, u32 at, int (*readable)(const u8 *, u32), plane_ours ours)
{
  if (direct_state != DIRECT_SOON) return;
  if (dull && dull++ % EACH_DULL) return;
  if (!functions()) { refuse("the driver cannot be asked", ours); return; }
  const u8 *o = it ? it : known(renderer, readable), *d;
  if (!o) { refuse("the renderer is not the known one", ours); return; }
  d = o + DRAWS;
  if (WORD(o, BROKEN)) { refuse("the renderer has given up", ours); return; }
  if (WaitForSingleObject((HANDLE)WORD(o, SEEN), WAIT_MS)) { if (++waits >= WAITS) refuse("the renderer does not come to an end with a picture", ours); return; }
  waits = 0;
  if (!WORD(d, ENABLED)) return;                       /* the plane is not on yet */
  if (!WORD(d, DEVICE) || WORD(d, DEVICE) == ~0u || !WORD(d, SCALER) || WORD(d, SCALER) == ~0u || WORD(d, OTHER_WAY) || WORD(d, HALVES) || WORD(d, STYLE) == 2 || !WORD(d, BUFFER) || !WORD(d, BUFFER + 4) || WORD(d, BUFFER) == WORD(d, BUFFER + 4)) {
    LOG("[direct] handles %x and %x, other way %u, halves %u, style %u, buffers %x and %x", WORD(d, DEVICE), WORD(d, SCALER), WORD(d, OTHER_WAY), WORD(d, HALVES), WORD(d, STYLE), WORD(d, BUFFER), WORD(d, BUFFER + 4));
    refuse("the renderer draws in another way", ours); return;
  }
  HANDLE guard = (HANDLE)WORD(o, GUARD);
  if (WaitForSingleObject(guard, WAIT_MS)) { refuse("the renderer's guard is held by another", ours); return; }
  int same = 0;
  if (ours(0)) { if (make_order(d, at)) same = same_both_ways(d, at, readable, ours); else refuse("its order is not as it was read", ours); }
  release(guard, 1, 0);
  if (!same) return;
  it = o; seen_last = 0; judged = late = 0; on_since = GetTickCount();
  for (int i = 0; i < LOOKS; i++) looked[i] = WORD(d, looks[i]);
  from(DIRECT_SOON, DIRECT_ON);
}

int direct_draw(void *renderer, u32 at, plane_ours ours)
{
  const u8 *o = it, *d;
  u32 plane = PLANE;
  if (!is_on() || !o || o != (const u8 *)renderer - FILTER) return 0;
  d = o + DRAWS;
  HANDLE guard = (HANDLE)WORD(o, GUARD);
  if (WaitForSingleObject((HANDLE)WORD(o, SEEN), WAIT_MS)) return 0;      /* its own last picture is still on its way */
  if (WaitForSingleObject(guard, WAIT_MS)) { refuse("the renderer's guard is held by another", ours); return ours(0) ? 0 : -1; }
  int same = 1;                                        /* only now, as the wait may have been long */
  for (int i = 0; i < LOOKS && same; i++) if (WORD(d, looks[i]) != looked[i]) {      /* another size, another place: it is compared once more */
    LOG("[direct] %x has become %x from %x", looks[i], WORD(d, looks[i]), looked[i]);
    if (!from(DIRECT_ON, DIRECT_SOON)) from(DIRECT_SLOW, DIRECT_SOON);
    same = 0;
  }
  int gone = !ours(0);
  if (gone || !same || WORD(o, BROKEN) || !WORD(d, ENABLED)) { release(guard, 1, 0); return gone ? -1 : 0; }      /* if the plane is there, the renderer knows what it does then */
  begun_at = GetTickCount();
  const char *why = 0;
  if ((was = shown(d)) < 0) why = "the display does not say which buffer is shown";
  else if (!scale(d, at, !was)) why = "the scaler does not take the order";
  else for (int tries = 0; !(gone = !ours(0)) && !device((HANDLE)WORD(d, DEVICE), (u32)SWAP, &plane, sizeof plane, 0, 0, 0, 0); sum.refused++) {
    if (++tries >= TRIES) { why = "the display takes no swap"; break; }
    Sleep(1);
  }
  if (why) LOGE("[direct] error %u", GetLastError());
  release(guard, 1, 0);
  if (why) refuse(why, ours);
  if (gone || why) return ours(0) ? 0 : -1;
  pending = 1;
  return 1;
}

u32 direct_rest(void)                                  /* it is done in the middle between the next refresh and the one after that */
{
  enum { MIDDLE_MS = 25, LEAST_MS = 5 };
  u32 ms = sum.scaled ? sum.scale_ms / sum.scaled : 0;
  return !is_on() ? 0 : ms + LEAST_MS < MIDDLE_MS ? MIDDLE_MS - ms : LEAST_MS;
}
u32 direct_seen(plane_ours ours)
{
  if (!pending) return 0;
  pending = 0;
  u32 t = GetTickCount(), now;
  int s;
  while ((s = shown(it + DRAWS)) == was && GetTickCount() - t <= NOT_SEEN_MS && ours(0)) Sleep(1);
  now = GetTickCount();
  if (s == was || s < 0) { refuse(s < 0 ? "the display does not say any more which buffer is shown" : "a swap is taken, but not seen", ours); return 0; }
  sum.n++;
  if (seen_last && begun_at - seen_last <= AT_ONCE_MS) {
    u32 ms = now - seen_last, r = screen_steps(ms);
    sum.at_once++; sum.on[r < 1 ? 0 : r < 4 ? r - 1 : 3]++;
    if (now - on_since > SETTLE_MS) { judged++; late += ms > LATE_MS; }
    if (judged >= JUDGED) {
      if (late * 100 > judged * MOST_LATE && from(DIRECT_ON, DIRECT_SLOW)) LOG("[direct] %u of %u missed the next refresh: each second picture is even, each one would not be", late, judged);
      judged = late = 0;
    }
  }
  seen_last = now;
  return now ? now : 1;
}

void direct_begin(void)                                /* another renderer now, whatever was known of the last one */
{
  it = 0; waits = dull = pending = 0; seen_last = judged = late = 0;
  memset(&sum, 0, sizeof sum);
  for (int s = DIRECT_REFUSED; s <= DIRECT_SLOW; s++) from(s, DIRECT_SOON);
}
void direct_end(void)
{
  char t[(MOST_MS + 1) * 12];
  int at = 0;
  if (!sum.scaled) return;
  t[0] = 0;
  for (int i = 0; i <= MOST_MS; i++) if (sum.took[i]) at += fmt(t + at, (int)sizeof t - at, " %d:%u", i, sum.took[i]);
  LOG("[direct] %u pictures directly; the scaler needed %u ms in the mean, %u at most, ms:times%s; a swap was refused %u times", sum.n, sum.scale_ms / sum.scaled, sum.scale_most, t, sum.refused);
  LOG("[direct] begun at once after the last one: %u; seen after one refresh %u, two %u, three %u, more %u", sum.at_once, sum.on[0], sum.on[1], sum.on[2], sum.on[3]);
}

/* ---- by plane.c, on any thread, at any time ---- */
void direct_want(int on) { direct_state = on ? DIRECT_SOON : DIRECT_NOT; }
