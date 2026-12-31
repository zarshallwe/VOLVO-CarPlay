/* video.c - the unit's own H.264 decoder (Renesas OpenMAX IL, libomxr_core.dll), used the way the unit's DecoderFilterH264.dll
 * uses it, and the pictures it makes. From SensusAuto, whose decoder this is.
 *
 *   carplay.c -> queue -> [decoder thread] -> OMX -> [picture thread]: copy -> one of four pictures -> the drawing thread
 *
 * The map for the driver display (map_video.c) goes another way: the decoder thread decodes it on the processor (../h264), so that the unit's
 * decoder is the middle screen's alone. If that cannot be, or is not wanted (dim_chip), it goes the way above too.
 *
 * The parameter numbers and structures were read out of the unit's DLLs. Structures are arrays of 32-bit words here. */
#include "internal.h"

enum { STATE_LOADED = 1, STATE_IDLE = 2, STATE_RUN = 3, CMD_STATE = 0 };
enum { P_VIDEO_INIT = 0x01000004, P_PORT = 0x02000001, P_FORMAT = 0x06000001, P_STORE_UNIT = 0x7F005000, P_REORDER = 0x7F004000 };
enum { FLAG_EOS = 1, FLAG_END_OF_FRAME = 0x10, NV12 = 0x15, TRY_LATER = (int)0x80001011 };

typedef struct {                                       /* OMX_BUFFERHEADERTYPE */
  u32 size, version; u8 *data; u32 room, filled, offset; void *app, *platform, *in_private, *out_private, *mark, *mark_data;
  u32 ticks, pad, time_lo, time_hi, flags, out_port, in_port;
} omx_buffer;
typedef char buffer_check[__builtin_offsetof(omx_buffer, flags) == 0x40 && __builtin_offsetof(omx_buffer, ticks) == 0x30 ? 1 : -1];
typedef struct omx {                                   /* OMX_COMPONENTTYPE */
  u32 size, version; void *component, *app; void *get_version;
  int (*command)(struct omx *, u32, u32, void *);
  int (*get)(struct omx *, u32, void *); int (*set)(struct omx *, u32, void *);
  void *get_config, *set_config, *extension; int (*state)(struct omx *, u32 *); void *tunnel, *use;
  int (*allocate)(struct omx *, omx_buffer **, u32, void *, u32); int (*release)(struct omx *, u32, omx_buffer *);
  int (*empty)(struct omx *, omx_buffer *); int (*fill)(struct omx *, omx_buffer *);
} omx;
typedef char omx_check[__builtin_offsetof(omx, command) == 0x14 && __builtin_offsetof(omx, allocate) == 0x38 && __builtin_offsetof(omx, empty) == 0x40 ? 1 : -1];

/* ---- what is asked for ---- */
static struct { int w, h, x, y, cw, ch; } want, now;       /* now: what the open decoder was opened for */
static volatile int asked, wanted;                     /* asked: counts video_start and video_stop; wanted: 1 after a start */
static lock lk;
static HANDLE work, room, state_event, filled_event, shut_event;
static volatile int shut_for;                          /* up to which of `asked` the decoder has been closed */
volatile unsigned video_pictures;
void (*volatile video_came)(void);
volatile int video_failed;

/* ---- the queue from carplay.c ---- */
#define SLOTS 24
static struct { u8 *p; u32 n, cap, ts; int config; } slot[SLOTS];
static u32 slot_in, slot_out, slots_full;

/* ---- the pictures ---- */
static u8 *picture[4];
static u32 picture_room;
enum { OWN = SHARES, MOST = MOST_LENT };                           /* pictures from OWN on are the decoder's own buffers */
static u32 pic_ready[OWN + MOST];                      /* when each was copied out of the decoder, or came out */
static u32 pic_came[OWN + MOST];                                /* when each came from the phone */
static int pic_w, pic_h, newest = -1, showing = -1, looking = -1, before = -1, is_fresh, picture_mode;      /* before: shown until just now, the graphics may still read it */
static int share_row, share_rows, made, filling;     /* of video_share's; made: counts the changes between those and our own; filling: one is being written */
static u8 *own[4];
/* the decoder's own buffers for the drawing thread, without any copy: see video_lend in internal.h */
static int lend, held = -1, lendable, lend_rows, back[64];      /* held: the one that is kept to try it out; back: those that the decoder gets back */
static u32 lend_number, back_in, back_out;
static void let(int i) { if (i >= OWN && i != newest && i != showing && i != before) { back[back_in++ % 64] = i - OWN; SetEvent(filled_event); } }      /* with the lock */
static void forget(void)
{
  int a = newest, b = showing, c = before;
  newest = showing = before = -1;
  let(a);
  if (b != a) let(b);
  if (c != a && c != b) let(c);
}

void video_push(const u8 *p, u32 n, u32 ts, int config)
{
  lock_in(&lk);
  if (slot_in - slot_out >= SLOTS || !wanted) {
    if (slots_full++ < 5) LOGE("[video] a picture is lost: %s", wanted ? "the decoder does not keep up" : "nothing is started");
    lock_out(&lk);
    return;
  }
  u32 i = slot_in % SLOTS;
  if (slot[i].cap < n) {
    u32 cap = (n + 65536) & ~65535u;
    if (slot[i].p) ihu_free(slot[i].p);
    slot[i].p = ihu_alloc(cap);
    slot[i].cap = slot[i].p ? cap : 0;
  }
  if (slot[i].cap >= n) { copy_fast(slot[i].p, p, n); slot[i].n = n; slot[i].ts = ts; slot[i].config = config; slot_in++; }
  else LOGE("[video] no memory for a picture of %u bytes", n);
  lock_out(&lk);
  SetEvent(work);
}

int video_room(void) { return SLOTS - (int)(slot_in - slot_out); }

/* ---- the decoder ---- */
static struct {
  HANDLE dll; int (*init)(void), (*deinit)(void), (*get)(omx **, const char *, void *, void *), (*release)(omx *), (*log_mode)(u32);
} lib;
#ifndef SECOND
int omx_open;                                          /* decoders of both copies of this file: OMX_Deinit ends it for all of them */
#else
extern int omx_open;
#endif
static omx *dec;
static volatile u32 at_state;
static volatile int in_hand;                           /* taker() is at work on one of the decoder's buffers, without the lock */
static volatile int broken;                            /* errors since the last picture */
#define PORT_WORDS 24
static u32 port[2][PORT_WORDS];
static u32 first_port;
static omx_buffer *in_all[MOST], *out_all[MOST];
static omx_buffer *in_free[MOST], *out_full[64];
static volatile u32 in_put, in_got, out_put, out_got;
static u32 fed, fed_bytes, ready_told;

static int on_omx_event(omx *h, void *app, u32 event, u32 a, u32 b, void *p)
{
  (void)h; (void)app; (void)p;
  if (event == 0) { LOGD("[video] done: command %u, %u", a, b); if (a == CMD_STATE) { at_state = b; SetEvent(state_event); } }
  else if (event == 1) { LOGE("[video] the decoder reports error %x (%u)", a, b); if (a != 0x80001005u) broken++; }
  else if (event == 3) LOG("[video] the decoder has new settings for port %u (%x)", a, b);
  else LOGD("[video] decoder event %u: %x %x", event, a, b);
  return 0;
}
static int on_emptied(omx *h, void *app, omx_buffer *b) { (void)h; (void)app; lock_in(&lk); in_free[in_put++ % MOST] = b; lock_out(&lk); SetEvent(room); return 0; }
static int on_filled(omx *h, void *app, omx_buffer *b) { (void)h; (void)app; lock_in(&lk); out_full[out_put++ % 64] = b; lock_out(&lk); SetEvent(filled_event); return 0; }
static void *const callbacks[3] = { (void *)on_omx_event, (void *)on_emptied, (void *)on_filled };

static int go_to(u32 state, const char *name)
{
  ResetEvent(state_event);
  int e = dec->command(dec, CMD_STATE, state, 0);
  LOGD("[video] to state %s: %x", name, e);
  return e;
}
static int reached(u32 state, const char *name)
{
  for (u32 t = GetTickCount(); GetTickCount() - t < 2000; ) { if (at_state == state) return 1; WaitForSingleObject(state_event, 50); }
  LOGE("[video] the decoder does not reach the state %s", name);
  return 0;
}

#ifdef SECOND
/* ---- on the processor ---- */
#include "../h264/decoder.h"
volatile int dim_chip, map_lost;
unsigned map_ms;                                       /* all the time it took so far */
static struct { int on, given_up, opened, tried, wait, key; soft_picture p; u32 ts, kept, n, sum, most; u8 *in; u32 room; } soft;      /* wait: p is not taken over yet; key: only a whole picture helps */
static void soft_keep(void);

static int soft_begin(void)
{
  if (dim_chip || soft.given_up) return 0;
  if (++soft.opened > 4) { LOGE("[video] the processor's decoder has stopped too often"); soft.given_up = 1; return 0; }
  keep_mark(L"soft-try", 1);                           /* should it end the program, the next start does without it */
  soft.on = soft.tried = soft_open();
  soft.wait = 0; soft.key = 1; soft.n = soft.sum = soft.most = 0;
  if (!soft.on) { LOGE("[video] the processor's decoder cannot begin: %s", soft_said()); soft.given_up = 1; keep_mark(L"soft-try", 0); return 0; }
  LOG("[video] decoding on the processor");
  return 1;
}
static void soft_end(void)
{
  soft_close();
  soft.on = soft.wait = 0;
  if (soft.tried) { soft.tried = 0; keep_mark(L"soft-try", 0); }
}
static int soft_give(const u8 *a, u32 an, const u8 *b, u32 bn, u32 ts)
{
  u32 n = an + bn, t = GetTickCount();
  int whole = 0;
  for (u32 i = 0; i + 3 < bn && !whole; i++) whole = !b[i] && !b[i + 1] && b[i + 2] == 1 && (b[i + 3] & 31) == 5;
  if (soft.key && !whole) return 1;
  if (soft.room < n + SOFT_PADDING) {
    if (soft.in) ihu_free(soft.in);
    soft.room = n + n / 2 + 65536; soft.in = ihu_alloc(soft.room);
    if (!soft.in) { soft.room = 0; return 0; }
  }
  if (an) copy_fast(soft.in, a, an);
  copy_fast(soft.in + an, b, bn);
  memset(soft.in + n, 0, SOFT_PADDING);
  soft.wait = 0;                                       /* the picture before is no longer ours */
  if (soft_decode(soft.in, (int)n, &soft.p) != 1) { LOGE("[video] a broken picture of %u bytes: %s", n, soft_said()); soft.key = 1; map_lost = 1; return 0; }
  soft.key = 0; soft.wait = 1; soft.ts = ts;
  t = GetTickCount() - t;
  soft.n++; soft.sum += t; map_ms += t;
  if (t > soft.most) soft.most = t;
  if (soft.n == 100) { soft.tried = 0; keep_mark(L"soft-try", 0); }
  if (soft.n % 900 == 100) { LOG("[video] on the processor: %u pictures, %u ms each, at most %u", soft.n, soft.sum / soft.n, soft.most); soft.opened = 0; }
  soft_keep();
  return 1;
}
#endif

static void show_port(const char *when, const u32 *p)
{
  LOG("[video] port %u, %s: %u buffers (at least %u) of %u bytes, %ux%u, row %d, rows %u, coding %x, colour %x", p[2], when, p[4], p[5], p[6], p[12], p[13], (int)p[14], p[15], p[19], p[20]);
}

static int shut(void)
{
#ifdef SECOND
  if (soft.on) soft_end();
#endif
  if (!dec) return 0;
#ifndef SECOND
  lock_in(&lk);                                        /* its buffers go: first nobody may look at them any more */
  lend = lendable = 0; held = -1; back_out = back_in;
  if (newest >= OWN) newest = -1;
  if (showing >= OWN) showing = -1;
  if (before >= OWN) before = -1;
  lock_out(&lk);
  screen_buffers_gone();
#endif
  LOG("[video] closing the decoder, %u pictures were given to it, %u kB", fed, fed_bytes >> 10);
  if (at_state == STATE_RUN && !go_to(STATE_IDLE, "idle")) reached(STATE_IDLE, "idle");
  if (at_state == STATE_IDLE) go_to(STATE_LOADED, "loaded");
  lock_in(&lk); picture_mode = 0; lock_out(&lk);       /* from here on taker() takes no other one in hand */
  for (int i = 0; in_hand && i < 500; i++) Sleep(1);
  if (in_hand) LOGE("[video] a picture is still being copied after half a second");
  for (int i = 0; i < MOST; i++) {
    if (in_all[i]) dec->release(dec, first_port, in_all[i]);
    if (out_all[i]) dec->release(dec, first_port + 1, out_all[i]);
    in_all[i] = out_all[i] = 0;
  }
  reached(STATE_LOADED, "loaded");
  int e = lib.release(dec), f = __sync_sub_and_fetch(&omx_open, 1) == 0 && lib.deinit ? lib.deinit() : 0;
  LOGD("[video] released: %x %x", e, f);
  dec = 0;
  return 0;
}

#ifndef SECOND
int video_more, video_sorted;
static int unsorted;                                   /* this decoder was told not to sort */
static int more;                                       /* this decoder was asked for more buffers */
static int set_port(u32 *p)
{
  u32 had = p[4];
  more = 0;
  if (p[2] != first_port && video_more) {              /* the screen keeps three: the newest, the one on show, and that before it. The decoder is to have as many as ever */
    p[4] = p[5] + 3;
    if (!dec->set(dec, P_PORT, p)) { more = 1; return 0; }
    LOG("[video] no more than %u buffers can be had", had);
    p[4] = had;
  }
  return dec->set(dec, P_PORT, p);
}
static void can_lend(int x, int y)
{
  const u32 *p = port[1];
  int good = more && p[4] >= p[5] + 3 && p[14] == SHARE_ROW && p[15] && !x && !y;
  for (u32 i = 0; i < p[4] && good; i++) good = !((u32)out_all[i]->data & 15) && out_all[i]->room >= p[14] * p[15] * 3 / 2;
  if (more && !good) LOG("[video] the buffers cannot be used by the graphics themselves");
  lock_in(&lk); lendable = good; lend = 0; held = -1; back_out = back_in; lend_rows = (int)p[15]; lend_number++; lock_out(&lk);
}
int video_buffers(u8 **data, int *rows, u32 *number)
{
  int n = 0;
  if (!work) return 0;
  lock_in(&lk);
  if (lendable) {
    n = (int)port[1][4]; *rows = lend_rows; *number = lend_number;
    for (int i = 0; i < n; i++) data[i] = out_all[i]->data;
  }
  lock_out(&lk);
  return n;
}
void video_lend(int how, u32 number)
{
  if (!work) return;
  lock_in(&lk);
  if (lendable && number == lend_number) {
    if (held >= 0) { back[back_in++ % 64] = held; held = -1; }
    if (lend == LEND_ALL && how != LEND_ALL && newest >= OWN) forget();
    lend = how;
  }
  lock_out(&lk);
  SetEvent(filled_event);
}
int video_held(void) { return lend == LEND_ONE ? held : -1; }
#else
static int set_port(u32 *p) { return dec->set(dec, P_PORT, p); }
#endif

#define TRY(what, call) do { int e_ = (call); LOGD("[video] " what ": %x", e_); if (e_) { LOGE("[video] " what " failed: %x", e_); return 0; } } while (0)

static int open_decoder(int w, int h)
{
  u32 init[4] = { 16, 0 }, unit[4] = { 16, 0 };
  if (!lib.dll) {
    if (!(lib.dll = dll_load("libomxr_core.dll"))) return 0;
    lib.init = dll_function(lib.dll, "OMX_Init"); lib.deinit = dll_function(lib.dll, "OMX_Deinit");
    lib.get = dll_function(lib.dll, "OMX_GetHandle"); lib.release = dll_function(lib.dll, "OMX_FreeHandle"); lib.log_mode = dll_function(lib.dll, "OMXR_SetLogMode");
    if (!lib.init || !lib.get || !lib.release) { lib.dll = 0; return 0; }
  }
  if (lib.log_mode) lib.log_mode(0);
  broken = 0; at_state = STATE_LOADED;
  in_put = in_got = out_put = out_got = 0; fed = fed_bytes = ready_told = 0;
  TRY("OMX_Init", lib.init());
  TRY("OMX_GetHandle", lib.get(&dec, "OMX.RENESAS.VIDEO.DECODER.H264", 0, (void *)callbacks));
  if (!dec) return 0;
  __sync_add_and_fetch(&omx_open, 1);
  TRY("video ports", dec->get(dec, P_VIDEO_INIT, init));
  first_port = init[3];
  LOGD("[video] %u ports from %u", init[2], init[3]);
  for (u32 i = 0; i < 2; i++) {
    u32 *p = port[i];
    memset(p, 0, sizeof port[i]);
    p[0] = 0x60; p[2] = first_port + i;
    TRY("port settings", dec->get(dec, P_PORT, p));
    show_port("as it was", p);
    p[12] = (u32)w; p[13] = (u32)h;
    if (i) { p[14] = (u32)((w + 31) & ~31); p[15] = (u32)((h + 31) & ~31); p[20] = NV12; }
    TRY("port settings wanted", set_port(p));
  }
  u32 f[7] = { 0x1C, 0, first_port + 1, 0, 0, NV12, 0 };
  int e = dec->set(dec, P_FORMAT, f);
  LOGD("[video] output colour NV12: %x", e);
  unit[2] = first_port;
  e = dec->get(dec, P_STORE_UNIT, unit);
  if (!e) { unit[3] = 0; e = dec->set(dec, P_STORE_UNIT, unit); }
  LOGD("[video] whole pictures at a time: %x", e);
#ifndef SECOND
  /* It sorts the pictures, for streams whose order to be shown is another one than that in which they come. For that it keeps each until the next has
   * come: a whole picture later, or a second, if the phone sends none (runs 29 to 34 in a car). The iPhone's come in the right order. */
  unsorted = 0;
  if (!video_sorted) {
    u32 order[4] = { 0x10, 0, first_port + 1, 0 }, was = 9;
    e = dec->get(dec, P_REORDER, order);
    if (!e) { was = order[3]; order[3] = 0; e = dec->set(dec, P_REORDER, order); }
    unsorted = !e;
    LOG("[video] pictures come out as they are decoded: %x, it was %u", e, was);
  }
#endif
  for (u32 i = 0; i < 2; i++) { port[i][0] = 0x60; port[i][2] = first_port + i; TRY("port settings read back", dec->get(dec, P_PORT, port[i])); show_port("now", port[i]); }
  if (port[0][4] > MOST || port[1][4] > MOST || !port[0][4] || !port[1][4]) { LOGE("[video] a number of buffers that cannot be"); return 0; }

  if (go_to(STATE_IDLE, "idle")) return 0;
  for (u32 k = 0; k < 2; k++) for (u32 i = 0; i < port[k][4]; i++) {
    omx_buffer *b = 0;
    int r = dec->allocate(dec, &b, first_port + k, 0, port[k][6]);
    if (r || !b) { LOGE("[video] buffer %u of port %u: %x", i, first_port + k, r); return 0; }
    if (!i) LOGD("[video] buffers of port %u: header size %x version %x, %u bytes at %x", first_port + k, b->size, b->version, b->room, (u32)b->data);
    if (k && b->size >= 0x50 && b->size < 0x100) {     /* does it say where the picture is for other chips? */
      const u32 *q = (const u32 *)(const void *)b;
      LOGD("[video] output buffer %u: %x %x %x %x, %x %x %x %x, %x %x %x %x, %x %x %x %x, %x %x %x %x", i, q[0], q[1], q[2], q[3], q[4], q[5], q[6], q[7], q[8], q[9], q[10], q[11], q[12], q[13], q[14], q[15], q[16], q[17], q[18], q[19]);
    }
    (k ? out_all : in_all)[i] = b;
    if (!k) { lock_in(&lk); in_free[in_put++ % MOST] = b; lock_out(&lk); }
  }
  if (!reached(STATE_IDLE, "idle")) return 0;
  if (go_to(STATE_RUN, "running") || !reached(STATE_RUN, "running")) return 0;
  lock_in(&lk); picture_mode = 1; lock_out(&lk);
  for (u32 i = 0; i < port[1][4]; i++) {
    int r = dec->fill(dec, out_all[i]);
    if (r) { LOGE("[video] giving output buffer %u: %x", i, r); return 0; }
  }
#ifndef SECOND
  can_lend(now.x, now.y);
#endif
  LOG("[video] the decoder runs");
  return 1;
}

static omx_buffer *free_input(void)
{
  for (u32 t = GetTickCount(); GetTickCount() - t < 1000; ) {
    omx_buffer *b = 0;
    lock_in(&lk); if (in_got != in_put) b = in_free[in_got++ % MOST]; lock_out(&lk);
    if (b) return b;
    WaitForSingleObject(room, 50);
  }
  LOGE("[video] the decoder has not taken a picture for a second");
  return 0;
}

/* one picture, or the stream's settings and the picture after them: in pieces if it is larger than a buffer */
static int give(const u8 *a, u32 an, const u8 *b, u32 bn, u32 ts)
{
#ifdef SECOND
  if (soft.on) return soft_give(a, an, b, bn, ts);
#endif
  u32 at = 0, all = an + bn;
  u64 us = (u64)ts * 1000u;
  while (at < all) {
    omx_buffer *q = free_input();
    if (!q) return 0;
    u32 n = 0;
    while (n < q->room && at < all) {
      const u8 *from = at < an ? a + at : b + (at - an);
      u32 k = at < an ? an - at : all - at;
      if (k > q->room - n) k = q->room - n;
      copy_fast(q->data + n, from, k);
      n += k; at += k;
    }
    q->filled = n; q->offset = 0; q->ticks = 0;
    q->time_lo = (u32)us; q->time_hi = (u32)(us >> 32);
    q->flags = at == all ? FLAG_END_OF_FRAME : 0;
    int e;
    for (int i = 0; (e = dec->empty(dec, q)) == TRY_LATER && i < 100; i++) Sleep(5);
    if (e) {
      LOGE("[video] the decoder does not take %u bytes: %x", n, e);
      lock_in(&lk); in_free[in_put++ % MOST] = q; lock_out(&lk);
      return 0;
    }
  }
  fed++; fed_bytes += all;
  return 1;
}

/* ---- the thread that feeds the decoder ---- */
static DWORD decoder(void *unused)
{
  static u8 config[1024];
  u32 config_n = 0, config_all = 0;
  int seen = 0, open = 0, bad = 0;
  (void)unused;
  touch_stack(16);
  for (;;) {
#ifdef SECOND
    WaitForSingleObject(work, soft.wait ? 5 : 250);
    if (soft.wait && seen == asked) soft_keep();
#else
    WaitForSingleObject(work, 250);
#endif
    if (seen != asked) {
      seen = asked;
      shut();
#ifdef SECOND
      soft.opened = 0;
#endif
      config_n = config_all = 0; open = 0; bad = 0;
      lock_in(&lk);
      if (!wanted) { forget(); slot_out = slot_in; }
      lock_out(&lk);
      shut_for = seen; SetEvent(shut_event);
    }
    while (wanted && seen == asked) {
      u32 i, have;
      lock_in(&lk); have = slot_in - slot_out; i = slot_out % SLOTS; lock_out(&lk);
      if (!have) break;
      /* the slot is ours until slot_out moves on */
      if (!open) {
        lock_in(&lk); now = want; lock_out(&lk);
#ifdef SECOND
        open = soft_begin() || open_decoder(now.w, now.h) ? 1 : -1;
#else
        open = open_decoder(now.w, now.h) ? 1 : -1;
        if (open < 0 && (more || unsorted)) { LOGE("[video] not with more buffers and unsorted: once more, as ever"); shut(); video_more = 0; video_sorted = 1; open = open_decoder(now.w, now.h) ? 1 : -1; }
#endif
        if (open < 0) { LOGE("[video] there will be no picture"); video_failed = 1; shut(); }
      }
      if (slot[i].config) {
        char h[200];
        LOG("[video] the stream's settings, %u bytes: %s", slot[i].n, hex_text(h, sizeof h, slot[i].p, slot[i].n, 48));
        if (slot[i].n <= sizeof config) { memcpy(config, slot[i].p, slot[i].n); config_n = config_all = slot[i].n; } else LOGE("[video] settings too large");
      } else if (open > 0) {
        if (fed < 3 || slot[i].n > 200000) { char h[80]; LOGD("[video] picture %u, %u bytes, time %u: %s", fed, slot[i].n, slot[i].ts, hex_text(h, sizeof h, slot[i].p, slot[i].n, 16)); }
        if (give(config, config_n, slot[i].p, slot[i].n, slot[i].ts)) { config_n = 0; bad = 0; } else bad++;
        if (bad > 3 || broken > 20) {
          LOGE("[video] the decoder is started anew");
          shut(); open = 0; bad = 0; config_n = config_all;
        }
      }
      lock_in(&lk); if (seen == asked) slot_out++; lock_out(&lk);
    }
  }
  return 0;
}

/* ---- the thread that takes the pictures ---- */

#ifndef SECOND
/* 64 bytes with each access. The decoder's memory is slow to read, in small pieces most of all. n: a multiple of 4 */
void copy_large(u8 *to, const u8 *from, u32 n)
{
  u32 left = n / 64;
  if (left) __asm__ volatile("1: vldmia %1!, {d0-d7}\n vstmia %0!, {d0-d7}\n subs %2, %2, #1\n bne 1b"
    : "+r"(to), "+r"(from), "+r"(left) : : "d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7", "cc", "memory");
  if (n % 64) copy_fast(to, from, n % 64);
}
#endif

/* which of the two ways is the faster one on this unit: the first pictures are taken over in both in turn */
enum { TRIES = 60 };
static u32 tried, took[2];
static int way(void) { return tried < TRIES ? (int)(tried & 1) : took[1] < took[0]; }
static void way_took(u32 ms)
{
  if (tried >= TRIES) return;
  took[tried & 1] += ms;
  if (++tried == TRIES) LOG("[video] taking %u pictures over: %u ms the unit's way, %u ms in large pieces, which is used from now on: %s", TRIES / 2, took[0], took[1], took[1] < took[0] ? "large pieces" : "the unit's way");
}

/* how old the pictures are, counted from when they came from the phone */
static struct { u32 n, decoded, most; } age;
static struct { u32 n, drawn, most; } age_drawn;
static u32 skipped;
void video_drawn(void)
{
  u32 a;
  lock_in(&lk); a = showing >= 0 ? GetTickCount() - pic_came[showing] : 99999; lock_out(&lk);
  if (a > 5000) return;
  age_drawn.drawn += a; age_drawn.n++;
  if (a > age_drawn.most) age_drawn.most = a;
  if (age_drawn.n < 200) return;
  LOG("[delay] a picture is decoded %u ms after it came (at most %u), and drawn after %u ms (at most %u); %u were left out for newer ones", age.n ? age.decoded / age.n : 0, age.most, age_drawn.drawn / age_drawn.n, age_drawn.most, skipped);
  memset(&age, 0, sizeof age); memset(&age_drawn, 0, sizeof age_drawn); skipped = 0;
}
u32 video_waited(void) { lock_in(&lk); u32 a = showing >= 0 ? GetTickCount() - pic_ready[showing] : 0; lock_out(&lk); return a; }
static u32 came_at(const omx_buffer *b)               /* give() has put it there, and the decoder hands it on */
{
  u32 now = GetTickCount();
  u64 us = (u64)now * 1000u - ((u64)b->time_hi << 32 | b->time_lo);
  return us >> 32 ? 0 : now - (u32)us / 1000u;         /* a division of 64 bits is not to be had here */
}

#ifndef SECOND
static void share(u8 *const *to, int row, int rows)    /* with the lock */
{
  if (!to && !share_row) return;
  for (int i = 0; i < 4; i++) { if (!share_row) own[i] = picture[i]; picture[i] = to ? to[i] : own[i]; }
  share_row = to ? row : 0; share_rows = rows;
  forget(); made++;
}
void video_share(u8 *const *to, int row, int rows) { if (!work) return; lock_in(&lk); share(to, row, rows); lock_out(&lk); }
int video_writes(void) { return filling; }
#endif

static int to_fill(u32 need, u32 w, u32 h, int *row, int *rows, int *mark)      /* one of the four that nobody looks at; -1: no memory. row, rows: how it lies there */
{
  int to;
#ifndef SECOND
  if (share_row && (w > (u32)share_row || h > (u32)share_rows)) { lock_in(&lk); share(0, 0, 0); lock_out(&lk); LOG("[video] %ux%u is too large for the memory shared with the graphics", w, h); }
#endif
  lock_in(&lk); int ours = !share_row; lock_out(&lk);
  if (ours && picture_room < need) {
    lock_in(&lk);
    forget(); looking = -1;
    for (int i = 0; i < 4; i++) picture[i] = ihu_alloc(need);     /* the old ones are left: one may be on its way to the screen */
    picture_room = picture[0] && picture[1] && picture[2] && picture[3] ? need : 0;
    lock_out(&lk);
    if (!picture_room) { LOGE("[video] no memory for pictures"); return -1; }
  }
  lock_in(&lk);
  for (to = 0; to == newest || to == showing || to == looking || to == before; to++) ;
  *row = share_row ? share_row : (int)w; *rows = share_row ? share_rows : (int)h; *mark = made; filling = 1;
  lock_out(&lk);
  return to;
}

#ifdef SECOND
static void soft_keep(void)                            /* no more of them than are drawn behind the wheel; the last one always */
{
  u32 t = GetTickCount();
  if (t - soft.kept < (u32)map_gap()) return;
  int w = (soft.p.w < now.cw ? soft.p.w : now.cw) & ~1, h = (soft.p.h < now.ch ? soft.p.h : now.ch) & ~1, row, rows, mark, to = to_fill((u32)(w * h * 3 / 2), (u32)w, (u32)h, &row, &rows, &mark);
  soft.wait = 0; soft.kept = t;
  if (to < 0) return;
  (void)row; (void)rows; (void)mark;                   /* never shared */
  u8 *o = picture[to];
  for (int i = 0; i < h; i++, o += w) copy_fast(o, soft.p.y + i * soft.p.row, (u32)w);
  for (int i = 0; i < h / 2; i++, o += w) row_mixed(o, soft.p.u + i * soft.p.uv_row, soft.p.v + i * soft.p.uv_row, w / 2);
  lock_in(&lk);
  pic_w = w; pic_h = h; newest = to; is_fresh = 1; pic_came[to] = soft.ts;
  lock_out(&lk);
  video_pictures++;
}
#endif

static void keep(const omx_buffer *b)
{
  const u32 *p = port[1];
  u32 row = p[14], rows = p[15] ? p[15] : p[13], w = (u32)now.cw, h = (u32)now.ch, t = GetTickCount(), need;
  static u32 slow, most, sum, count;
  int to, to_row, to_rows, mark;
  if (!row) row = (u32)((now.w + 31) & ~31);
  if (b->room && row * rows + row * h / 2 > b->room) { LOGE("[video] a picture smaller than it should be: %u bytes, row %u, rows %u", b->room, row, rows); return; }
  need = w * h * 3 / 2;
  if ((to = to_fill(need, w, h, &to_row, &to_rows, &mark)) < 0) return;
  const u8 *y = b->data + b->offset + row * (u32)now.y + (u32)now.x, *uv = b->data + b->offset + row * rows + row * (u32)(now.y / 2) + (u32)now.x;
  u8 *o = picture[to], *colours = o + to_row * to_rows;
  int large = way() && !((w | row | (u32)to_row | (u32)y | (u32)uv | (u32)o) & 3);
  if (large) {
    for (u32 i = 0; i < h; i++, y += row, o += to_row) copy_large(o, y, w);
    for (u32 i = 0; i < h / 2; i++, uv += row, colours += to_row) copy_large(colours, uv, w);
  } else {
    for (u32 i = 0; i < h; i++, y += row, o += to_row) copy_fast(o, y, w);
    for (u32 i = 0; i < h / 2; i++, uv += row, colours += to_row) copy_fast(colours, uv, w);
  }
  if (to_row != (int)w) (void)*(volatile u32 *)(void *)(((u32)colours - (u32)to_row) & ~3u);      /* read back: all has arrived in the unit's memory */
  lock_in(&lk);
  filling = 0;
  if (mark != made) { lock_out(&lk); return; }         /* the pictures lie elsewhere since then: the next one */
  int old = newest;
  pic_w = (int)w; pic_h = (int)h; newest = to; is_fresh = 1; pic_came[to] = came_at(b); pic_ready[to] = GetTickCount();
  let(old);
  lock_out(&lk);
  video_pictures++;
  if (video_came) video_came();
  t = GetTickCount() - t;
  way_took(t);
  if (t > most) most = t;
  sum += t;
  if (t > 15) slow++;
  if (++count == 300) { LOGD("[video] taking a picture over: %u ms on average, %u at most, %u of 300 over 15 ms", sum / 300, most, slow); count = sum = most = slow = 0; }
}

static void refill(omx_buffer *b)
{
  b->filled = 0; b->offset = 0; b->flags = 0;
  int e = dec ? dec->fill(dec, b) : -1;
  if (e && picture_mode) LOGE("[video] giving an output buffer back: %x", e);
}
static int number_of(const omx_buffer *b) { for (int i = 0; i < MOST; i++) if (out_all[i] == b) return i; return -1; }
static int kept(const omx_buffer *b)                   /* a picture that is wanted. 1: the decoder does not get its buffer back yet */
{
  int k = number_of(b), stays = 0;
  if (k >= 0 && lend == LEND_ALL && !b->offset) {
    lock_in(&lk);
    if (lend == LEND_ALL) {
      int old = newest;
      pic_w = now.cw; pic_h = now.ch; newest = OWN + k; is_fresh = 1; pic_came[OWN + k] = came_at(b); pic_ready[OWN + k] = GetTickCount();
      let(old);
      stays = 1;
    }
    lock_out(&lk);
    if (stays) { video_pictures++; if (video_came) video_came(); return 1; }
  }
  keep(b);
  lock_in(&lk);
  if (k >= 0 && lend == LEND_ONE && held < 0 && !b->offset) { held = k; stays = 1; }
  lock_out(&lk);
  return stays;
}

static DWORD taker(void *unused)
{
#ifdef SECOND
  u32 last = 0;
#endif
  (void)unused;
  touch_stack(8);
  for (;;) {
    WaitForSingleObject(filled_event, 250);
    for (;;) {
      omx_buffer *b = 0;
      int run;
      lock_in(&lk); if (back_out != back_in) b = out_all[back[back_out++ % 64]]; run = picture_mode; in_hand = b && run; lock_out(&lk);
      if (b) { if (run) refill(b); continue; }
      lock_in(&lk); run = picture_mode; if (out_got != out_put) b = out_full[out_got++ % 64]; in_hand = b && run; lock_out(&lk);
      if (!b) break;
      if (!run) continue;
      if (b->filled) {
        if (!ready_told) { ready_told = 1; LOG("[video] the first picture has come out: %u bytes, flags %x, brightness of its middle %u", b->filled, b->flags, b->data[b->offset + port[1][14] * (u32)(now.h / 2) + (u32)now.w / 2]); }
        broken = 0;                                    /* it copes */
        u32 a = GetTickCount() - came_at(b);
        if (a < 5000) { age.decoded += a; age.n++; if (a > age.most) age.most = a; }
#ifdef SECOND                                          /* no more than are drawn. The wait comes first, so that the newest one is always taken, also when no other follows */
        u32 gap = (u32)map_gap(), gone = GetTickCount() - last;
        if (gone < gap) Sleep(gap - gone);
        last = GetTickCount();
#endif
        int newer;
        lock_in(&lk); newer = out_got != out_put; lock_out(&lk);
        if (newer) { skipped++; video_pictures++; } else if (kept(b)) continue;
      } else LOGD("[video] an empty buffer has come out, flags %x", b->flags);
      refill(b);
    }
  }
  return 0;
}

#ifdef SECOND
const u8 *video_look(const u8 **uv, int *w, int *h)
{
  const u8 *r = 0;
  if (!work) return 0;
  lock_in(&lk);
  if (newest >= 0) { looking = newest; r = picture[newest]; *w = pic_w; *h = pic_h; *uv = r + pic_w * pic_h; }
  lock_out(&lk);
  return r;
}
#endif

const u8 *video_take(const u8 **uv, int *w, int *h, int *fresh, int *which)
{
  const u8 *r = 0;
  if (!work) return 0;
  lock_in(&lk);
  if (newest >= 0) {
    *fresh = is_fresh || showing != newest; is_fresh = 0; *w = pic_w; *h = pic_h;
    if (showing != newest) { int old = before; before = showing; showing = newest; let(old); }
    if (newest >= OWN) { r = out_all[newest - OWN]->data; *uv = r + SHARE_ROW * lend_rows; *which = newest; }
    else { r = picture[newest]; *uv = r + (share_row ? share_row * share_rows : pic_w * pic_h); *which = share_row ? newest : -1; }
  }
  lock_out(&lk);
  return r;
}

static void threads(void)
{
  if (work) return;
  lock_init(&lk);
  room = CreateEventW(0, 0, 0, 0); state_event = CreateEventW(0, 0, 0, 0); filled_event = CreateEventW(0, 0, 0, 0); shut_event = CreateEventW(0, 0, 0, 0); work = CreateEventW(0, 0, 0, 0);
#ifdef SECOND
  thread_start("map decoder", decoder, 0, 256 * 1024, 252);      /* after all that the middle screen needs, Qt's drawing (251) too */
  thread_start("map pictures", taker, 0, 128 * 1024, 252);
#else
  thread_start("decoder", decoder, 0, 256 * 1024, 246);
  thread_start("pictures", taker, 0, 128 * 1024, 250);   /* after carplay.c's thread (249): Lysview's author saw copying at 246, 60 times a second, keep that one from the ring until the stream was lost */
#endif
}

void video_start(int w, int h, int x, int y, int cw, int ch)
{
  threads();
  lock_in(&lk);
  want.w = w; want.h = h; want.x = x; want.y = y; want.cw = cw; want.ch = ch;
  slot_out = slot_in; slots_full = 0; video_failed = 0; wanted = 1; asked++;
  lock_out(&lk);
  SetEvent(work);
}

void video_stop(void)
{
  if (!work) return;
  lock_in(&lk); wanted = 0; asked++; lock_out(&lk);
  SetEvent(work);
}

void video_closed(void)                                /* after video_stop: comes back once the decoder is closed. The time is only for one that hangs */
{
  if (!work) return;
  u32 t = GetTickCount();
  while (shut_for != asked && GetTickCount() - t < 3000) WaitForSingleObject(shut_event, 50);
  if (shut_for != asked) LOGE("[video] the decoder does not close");
  else LOG("[video] closed, waited for %u ms", GetTickCount() - t);
}
