/* ways.c - how evenly the movement goes on, for each way of choosing and drawing the pictures (WAY_ in internal.h), for the log.
 *
 * What the eye follows is how far things move from one picture to the next, against the time between the two. How long a picture stays says little: in the car log of 0.1.20 nearly each one
 * stayed for two refreshes, and in half of the steps the movement was too short or too long by more than 8 ms all the same, as the newest picture had been taken each time.
 * So each picture has two times: when it came, and when the iPhone wants it shown. Those are the 8 bytes in front of it: most likely the nanoseconds that are left until then
 * (565 of 804 gaps were within 4 ms of a refresh with them, 439 without), 0 if it is late already or if nothing is said.
 *
 * Maps are counted apart: the iPhone sends some 32 a second of them, and 55 to 60 of anything else that moves.
 * Three threads write here and one reads. A number that is lost now and then does not matter.
 * By mazzarin, from Mjolnir 0.1.26 (https://github.com/mazzarin/sensus-apps), whose lines look the same. */
#include "internal.h"

enum { RING = 128, STEPS = 4 };
enum { OFF_MS = 8, STILL_MS = 150, GAP_MS = 100 };    /* off by more than that counts; a longer step is a rest and no movement; longer than that is a stop */
enum { MANY = 22, MANY_MS = 500 };                     /* so many within so long: more than a map */
typedef struct { u32 off, sum, square, n; } error;     /* how often by more than OFF_MS, the sum of all in ms, of their squares */
typedef struct { u32 ms, steps, refreshes[STEPS], on[STEPS], stops, longest; error came, due; } tally;

static struct { u32 came, due; } in[RING];             /* in the order in which they go into the decoder; they come out in the same one */
static volatile u32 given, taken;                      /* so many have gone in, and have come out */
static volatile u32 out_at[RING];
static struct { u32 no, seen; int there; } last;       /* the picture that is on the screen */
static tally now_is[WAY_COUNT][2], all[WAY_COUNT][2];
static volatile int way;

void ways_in(u32 came, u32 due) { u32 i = given % RING; in[i].came = came; in[i].due = due; __sync_synchronize(); given++; }
void ways_refused(void) { given--; }                   /* the last one will not come out */
unsigned ways_out(u32 now) { u32 no = taken; out_at[no % RING] = now; taken = no + 1; return no; }      /* its number */
void ways_anew(void) { given = taken = 0; last.there = 0; }      /* the decoder is opened */

static int add(error *e, int ms)                       /* 1: off by too much */
{
  u32 a = (u32)(ms < 0 ? -ms : ms);
  e->n++; e->sum += a; e->square += a * a; e->off += a > OFF_MS;
  return a > OFF_MS;
}
void ways_seen(u32 no, u32 now)                        /* it is on the screen. By one thread at a time */
{
  u32 before = last.no, ms = now - last.seen, on = no - before;
  if (last.there && !on) return;                       /* the same one once more: no step */
  int is_step = last.there && ms <= STILL_MS && on && on < RING / 2;
  int stop = last.there && !is_step && on > 2 && ms < 1000;      /* more than one had come in that time */
  last.no = no; last.seen = now; last.there = 1;
  if (!is_step && !stop) return;
  tally *t = &now_is[way][no >= MANY && now - out_at[(no - MANY) % RING] <= MANY_MS];
  int halt = ms > GAP_MS && on > 2;
  if (halt) { t->stops++; trace(PATH_UNEVEN); }        /* however far it goes on after that */
  if (ms > t->longest) t->longest = ms;
  if (!is_step) return;
  u32 n = screen_steps(ms), a = no % RING, b = before % RING;
  t->steps++; t->ms += ms;
  t->refreshes[n < 1 ? 0 : n < STEPS ? n - 1 : STEPS - 1]++;
  t->on[on < STEPS ? on - 1 : STEPS - 1]++;
  int off = add(&t->came, (int)(ms - (in[a].came - in[b].came)));
  if (in[a].due != in[a].came && in[b].due != in[b].came) off = add(&t->due, (int)(ms - (in[a].due - in[b].due)));      /* that is what counts, if the iPhone has said it */
  if (off && !halt) trace(PATH_UNEVEN);
}

static u32 root(u32 x) { u32 r = 0; for (u32 b = 1u << 15; b; b >>= 1) if ((r + b) * (r + b) <= x) r += b; return r; }
static const char *const names[WAY_COUNT] = { "newest", "each second", "each one, directly" };
static void tell(const char *when, int w, int many, const tally *t)
{
  enum { LEAST = 20 };                                 /* steps: fewer say nothing */
  if (t->steps < LEAST || !t->ms) return;
  u32 c = t->came.n ? t->came.n : 1, d = t->due.n ? t->due.n : 1;
  LOG("[ways] %s, %s, %s: %u.%u shown a second in %u s that moved; movement off by more than %u ms in %u of 100 steps by the iPhone's time (%u), %u by the coming (%u); off by %u and %u ms in the mean, %u and %u squared; "
      "one refresh %u, two %u, three %u, more %u; pictures on: one %u, two %u, three %u, more %u; stops %u, the longest step %u ms",
      when, names[w], many ? "many come" : "few come, as with a map", t->steps * 1000 / t->ms, t->steps * 10000 / t->ms % 10, t->ms / 1000, OFF_MS,
      t->due.off * 100 / d, t->due.n, t->came.off * 100 / c, t->came.n, t->due.sum / d, t->came.sum / c, root(t->due.square / d), root(t->came.square / c),
      t->refreshes[0], t->refreshes[1], t->refreshes[2], t->refreshes[3], t->on[0], t->on[1], t->on[2], t->on[3], t->stops, t->longest);
}
static void sum(tally *to, const tally *from)
{
  u32 *a = (u32 *)to;
  const u32 *b = (const u32 *)from;
  u32 most = to->longest > from->longest ? to->longest : from->longest;
  for (u32 i = 0; i < sizeof *to / 4; i++) a[i] += b[i];
  to->longest = most;
}
static void put_by(int w)                              /* what has been counted in this way so far goes to the sums, and it begins anew */
{
  for (int many = 0; many < 2; many++) { sum(&all[w][many], &now_is[w][many]); memset(&now_is[w][many], 0, sizeof now_is[w][many]); }
}
int ways_now(void) { return way; }
int ways_many(u32 now) { u32 n = taken; return n >= MANY && now - out_at[(n - MANY) % RING] <= MANY_MS; }
void ways_change(int to)                               /* plane.c, by carplay.c's thread. The next pictures are chosen in this way; what the last one was like goes into the log */
{
  int w = way;
  if (w == to) return;
  way = to;
  last.there = 0;                                      /* the step from the one to the other belongs to none */
  trace(PATH_WAY);
  for (int many = 0; many < 2; many++) tell("now", w, many, &now_is[w][many]);
  put_by(w);
}
void ways_end(void)                                    /* the picture goes: all of it, side by side */
{
  put_by(way);
  way = WAY_NEWEST;
  for (int many = 1; many >= 0; many--) for (int w = 0; w < WAY_COUNT; w++) tell("in all", w, many, &all[w][many]);
  memset(all, 0, sizeof all);
}
