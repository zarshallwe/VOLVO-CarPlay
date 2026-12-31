/* plane.c - the way of an IHU 3.0 for the middle screen's pictures: the unit's own filters decode them and show them on its video plane, which lies
 * under the window (graph30.c). No picture comes back to the program; video_pictures counts those that the plane has shown.
 *
 *   carplay.c -> the queue in graph30.c -> [graph thread] -> the unit's filters
 *
 * Joining the filters can take seconds, so it is done on a thread of its own. The queue takes pictures from start() on. */
#include "internal.h"
#include "graph30.h"

/* ---- 60 pictures a second, and a thread that only draws (graph30.c). Without that thread the display shows fewer if more come than 30: the decoder and the
 * renderer wait for each other. So the two go together, and are given up together: then the iPhone is asked for 30, and the decoder draws, as up to CarPlay
 * Core's version of 29 December 2026. By mazzarin, for Mjolnir (https://github.com/mazzarin/sensus-apps); here it is given up after two bad ends and not after one, as the first may
 * only have been the ignition.
 * Then, once that has gone well, the way straight into the display (direct.c), also by mazzarin. If that is not to be, all goes on without it, still with 60.
 *
 * Each of the two is a trial: a mark in data is there from the filters' opening until it has gone well for a while, once: a start that finds it knows that the last run ended in it.
 * With "-2" that has happened once, and one start did without; "-ok": it has gone well; "-old": given up for good. They are written on plane()'s thread, as the disk can take half a second. ---- */
typedef struct {
  const wchar_t *try, *try_2, *ok, *old;
  const char *what;
  int off;                                             /* not in this run */
  int proven;                                          /* ok is there */
  volatile int trying;                                 /* try is there. Written by plane()'s thread */
  volatile int went_well, given_up, over;              /* for plane()'s thread to write down. over: it has not been found out in this run */
} trial;
static trial own = { .try = L"draw-try", .try_2 = L"draw-try-2", .ok = L"draw-ok", .old = L"draw-old", .what = "the pictures were drawn on a thread of their own" };
static trial direct = { .try = L"direct-try", .try_2 = L"direct-try-2", .ok = L"direct-ok", .old = L"direct-old", .what = "the pictures went straight into the display" };
enum { FPS_QUICK = 60, FPS_SAFE = 30 };
enum { PROVEN_MS = 20000, PROVEN = 100 };              /* it has gone well: for so long, and with so many pictures */
enum { PILE = 15, PILE_MS = 10000 };                   /* so many wait for the decoder for so long: it does not keep up. Not counted in the first PROVEN_MS, when those of the opening are caught up with */
static u32 up_since, piled, direct_since;              /* of these filters; carplay.c's thread */
static unsigned up_from, direct_from;
static int all_shown;                                  /* they have piled up in this run: no picture waits for its turn any more, see WAY_ */

static void found_one(trial *t)
{
  t->proven = has_mark(t->ok);
  if (has_mark(t->try)) {
    int twice = has_mark(t->try_2);
    if (!t->proven) {
      keep_mark(twice ? t->old : t->try_2, 1);
      t->off = 1;
      LOGE("[plane] an earlier run ended while %s for the first time: %s", t->what, twice ? "not any more" : "not this time");
    }
    keep_mark(t->try, 0);
  }
  if (has_mark(t->old)) t->off = 1;
}
static void found(void)                                /* before any iPhone is told anything by this run */
{
  graph30_check();
  found_one(&own); found_one(&direct);
  if (own.off) graph30_own_drawing = 0;
  LOG("[plane] %d pictures a second are asked for%s", graph30_own_drawing ? FPS_QUICK : FPS_SAFE, !graph30_own_drawing || direct.off ? "" : own.proven ? ", straight into the display if that is possible" : ", straight into the display later");
}
static u32 fps(void) { return graph30_own_drawing ? FPS_QUICK : FPS_SAFE; }
static int try_one(trial *t)                           /* 0: it cannot be marked, so it is not tried */
{
  if (t->proven || t->trying) return 1;
  keep_mark(t->try, 1);
  t->trying = has_mark(t->try);
  if (!t->trying) { LOGE("[plane] without its mark it is not tried that %s", t->what); t->off = 1; }
  return t->trying;
}
static void try_begins(void)                           /* right before the filters are joined */
{
  int straight = graph30_own_drawing && own.proven && !direct.off;      /* one at a time, or it would not be known which of them it was */
  if (graph30_own_drawing && !try_one(&own)) { graph30_own_drawing = 0; carplay_rate(); }
  direct_want(straight && try_one(&direct));
}
static void end_one(trial *t) { if (t->trying) { keep_mark(t->try, 0); t->trying = 0; } }
static void try_ends(void) { end_one(&own); end_one(&direct); }
static void write_one(trial *t)
{
  if (t->given_up) { t->given_up = 0; keep_mark(t->old, 1); keep_mark(t->ok, 0); end_one(t); }
  if (t->went_well) { t->went_well = 0; keep_mark(t->ok, 1); keep_mark(t->try_2, 0); end_one(t); }
  if (t->over) { t->over = 0; end_one(t); }
}
static void write_down(void) { write_one(&own); write_one(&direct); }

static lock lk;
static HANDLE work, shut_event;
static struct { int w, h, x, cw; } want;
static volatile int asked, wanted, shut_for;           /* asked: counts start and stop. shut_for: up to which of them the filters have been let go */
static volatile int joining, joined;
static unsigned seen;

static void not_direct(const char *why, int for_good)
{
  LOGE("[plane] %s: %s the pictures do not go straight into the display", why, for_good ? "from now on" : "in this run");
  direct_want(0);
  direct.off = 1;
  if (for_good) { direct.proven = 0; direct.given_up = 1; } else direct.over = 1;
  SetEvent(work);
}
static void as_before(const char *why)                 /* for good. An iPhone that is there goes on with what it was told */
{
  LOGE("[plane] %s: from its next connection on the iPhone is asked for %d pictures a second, and the decoder draws them itself", why, FPS_SAFE);
  direct_want(0);
  graph30_own_drawing = 0; own.off = 1; own.proven = 0; own.given_up = 1;
  ways_change(WAY_NEWEST);
  SetEvent(work);
  carplay_rate();
}
static void judge_direct(u32 now)
{
  int s = direct_state;
  if (direct.off || s == DIRECT_NOT) return;
  if (s == DIRECT_REFUSED) { not_direct("it has not gone as it should", 0); return; }      /* the renderer goes on by itself then, so the next start may look again */
  if (s == DIRECT_SOON || direct.proven) return;
  if (!direct_since) { direct_since = now | 1; direct_from = graph30_shown(); return; }
  if (piled || (int)(now - direct_since) < PROVEN_MS || graph30_shown() - direct_from < PROVEN) return;
  LOG("[plane] the pictures have gone straight into the display for %d s, and all is well", PROVEN_MS / 1000);
  direct.proven = direct.went_well = 1;
  SetEvent(work);
}
static void judge(u32 now, int state)                  /* carplay.c's thread, some times in a second, while the filters are joined; lk is held */
{
  if (!graph30_own_drawing) return;
  if ((state == G30_FAILED || state == G30_HUNG) && graph30_apart()) {
    if (!own.proven) { as_before("the picture has not come up, or has failed soon"); return; }
    if (direct_since && !direct.proven && !direct.off) not_direct("the picture has failed soon", 1);
  }
  if (state != G30_PICTURE) { up_since = piled = direct_since = 0; return; }
  if (graph30_in_turn()) { as_before("the decoder has to wait for each picture"); return; }
  if (!up_since) { up_since = now | 1; up_from = graph30_shown(); }
  judge_direct(now);
  /* In a car the movement was three times as even with each second one as with the newest, at the same 30 a second. Straight into the display there is time for each one */
  ways_change(all_shown ? WAY_NEWEST : direct_state == DIRECT_ON ? WAY_ORDER : WAY_SECOND);
  if ((int)(now - up_since) < PROVEN_MS) return;
  if (graph30_waiting() < PILE) piled = 0;
  else if (!piled) piled = now | 1;
  else if ((int)(now - piled) >= PILE_MS) {            /* one thing after the other, and each has its time */
    if (direct_state >= DIRECT_ON) not_direct("the pictures pile up", !direct.proven);
    else if (!all_shown) { LOGE("[plane] the pictures pile up: from now on the newest one is shown"); all_shown = 1; }
    else { as_before("the pictures pile up"); return; }
    piled = 0;
  }
  if (!own.proven && !piled && graph30_apart() && graph30_shown() - up_from >= PROVEN) {
    LOG("[plane] the pictures have been drawn on a thread of their own for %d s, and all is well", PROVEN_MS / 1000);
    own.proven = own.went_well = 1;
    SetEvent(work);
  }
}

static void round_(int looked)                         /* counts the pictures, and sees whether the filters still work */
{
  if (looked) graph30_tidy();
  if (!joined) return;
  lock_in(&lk);
  if (joined) {
    unsigned shown = graph30_shown();
    int state = graph30_state();
    video_pictures += shown - seen; seen = shown;
    if (looked || state == G30_FAILED || state == G30_HUNG) judge(GetTickCount(), state);      /* a failure at once: carplay.c ends the picture right after this */
    if ((state == G30_FAILED || state == G30_HUNG) && !video_failed) { video_failed = 1; LOGE("[plane] there will be no picture: %s", graph30_error()); }
  }
  lock_out(&lk);
}

static void let_go(void)
{
  if (!joined) { try_ends(); return; }
  round_(0);                                           /* the last ones count too */
  lock_in(&lk); joined = 0; lock_out(&lk);
  if (!graph30_close()) { LOGE("[plane] the unit's filters do not let go: %s", graph30_error()); video_failed = 1; }
  ways_end();
  try_ends();
}

static int join(void)                                  /* 0: not now, as the car has a picture of its own up, the camera's for one */
{
  u32 t = GetTickCount();
  lock_in(&lk); int w = want.w, h = want.h, x = want.x, cw = want.cw; lock_out(&lk);
  joining = 1;
  try_begins();
  int r = graph30_open(w, h, x, cw, FULL_W, FULL_H);
  lock_in(&lk); seen = 0; up_since = piled = direct_since = 0; joined = r > 0; lock_out(&lk);
  joining = 0;
  if (r > 0) LOG("[plane] joining the unit's filters took %u ms; %d pictures wait", GetTickCount() - t, graph30_waiting());
  if (!r) { LOGE("[plane] the unit's filters do not join: %s", graph30_error()); graph30_close(); video_failed = 1; }      /* what was made of them goes */
  return r >= 0;
}

static DWORD plane(void *unused)
{
  int done = 0, later = 0;
  (void)unused;
  touch_stack(8);
  for (;;) {
    WaitForSingleObject(work, later ? 1000 : 0xFFFFFFFFu);
    later = 0;
    write_down();
    if (done != asked) {
      done = asked;
      let_go();
      shut_for = done; SetEvent(shut_event);
    }
    if (wanted && done == asked && !joined && !video_failed && graph30_waiting()) later = !join();
    if (done != asked) SetEvent(work);
  }
  return 0;
}

static void start(int w, int h, int x, int y, int cw, int ch)
{
  (void)y; (void)ch;
  if (!work) {
    lock_init(&lk);
    shut_event = CreateEventW(0, 0, 0, 0); work = CreateEventW(0, 0, 0, 0);
    thread_start("plane", plane, 0, 256 * 1024, 246);
  }
  lock_in(&lk);
  want.w = w; want.h = h; want.x = x; want.cw = cw;
  graph30_expect(w, h);
  video_failed = 0; wanted = 1; asked++;
  lock_out(&lk);
  SetEvent(work);
}
static void push(const u8 *p, u32 n, u32 ts, int config) { (void)config; if (wanted) { graph30_times(ts, ts + picture_left); graph30_give(p, n); if (!joined) SetEvent(work); } }
static void stop(void)
{
  if (!work) return;
  lock_in(&lk); wanted = 0; asked++; graph30_expect(0, 0); lock_out(&lk);
  SetEvent(work);
}
static void closed(void)
{
  enum { MOST_MS = 11000 };                            /* joining is not broken off, and has ten seconds itself */
  u32 t = GetTickCount();
  if (work) {
    stop();
    while (shut_for != asked && GetTickCount() - t < MOST_MS) WaitForSingleObject(shut_event, 50);
    if (shut_for != asked) LOGE("[plane] the filters are not let go");
  }
  if (!graph30_end()) LOGE("[plane] the display may not be as it was: %s", graph30_error());
  LOG("[plane] closed, waited for %u ms", GetTickCount() - t);
}
static int is_joining(void) { return joining; }
static unsigned shown(void) { return video_pictures; }

const picture_way plane_way = { 1, 0, 8000, 100, 550, start, push, graph30_room, stop, closed, shown, found, fps, round_, graph30_anew, graph30_place, is_joining, graph30_covered, graph30_wants_key, graph30_alone };
