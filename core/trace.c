/* trace.c - the way of each picture through this app, to the millisecond, for the log.
 *
 * Whether scrolling looks smooth changes from one minute to the next, and [speed] only has sums. So the last seconds are always kept in memory. Once a second
 * those in which a finger was on the screen are judged by how evenly the movement went on (ways.c says that), and the roughest and the smoothest of them go into the log, side by side.
 *
 * A line is "[path] =4512345 c i1 o8 d s5": the first number is the time of the first event, each other one the milliseconds since the event before it, none if that is 0.
 * The letters are LETTERS, in the order of the PATH_ names in internal.h. tests/path.py reads the lines.
 * Only for an IHU 3.0. By mazzarin, for Mjolnir (https://github.com/mazzarin/sensus-apps), whose lines look the same: so the two can be compared. */
#include "internal.h"

enum { KEPT = 4096, STAMPS = 512 };                    /* events: some 13 s with 60 pictures a second */
enum { SPAN_MS = 4000, LOOK_MS = 1000 };
enum { MOST = 2000, MOST_STAMPS = 300 };               /* in SPAN_MS: 6 events for each of 60 pictures a second, and some more */
enum { LEAST_FINGERS = 2, LEAST_CAME = 180, LEAST_STEPS = 60 };      /* else nothing was scrolled (a finger is noted once, however long it moves, but then 50 a second come), or hardly anything moved */
enum { PAUSE = 6 };                                    /* refreshes of the screen: a longer step is a rest, unless ways.c says that it was not */
enum { QUIET_MS = 2000, WAIT_MS = 60000, APART_MS = 20000 };      /* the log is written when nothing moves, or after so long; and not more often than that */
enum { WRITTEN_MOST = 20 };                            /* pairs in one run, some 10 kB each */
#define LETTERS "cioxdsfwlLbyDu"

static volatile u32 event[KEPT], put;                  /* the time in the upper 28 bits, what it was in the lower 4 */
static u32 stamp[STAMPS][2], stamps, size[STAMPS], sizes;      /* from here on: the car's thread only */
typedef struct { const char *name; u32 n, until, share; int seen, uneven, early, late, came, stamps, sizes, way; u32 e[MOST], stamp[MOST_STAMPS][2], size[MOST_STAMPS]; } moment;
static moment rough = { .name = "roughest" }, smooth = { .name = "smoothest" };
static moment *writing;
static u32 next, first_at, looked_at, written_at, written;

void trace(int what)
{
  u32 i = __atomic_fetch_add(&put, 1, __ATOMIC_SEQ_CST);
  event[i % KEPT] = GetTickCount() << 4 | (u32)what;
}
void trace_stamp(const void *eight)                    /* the iPhone's or DiPO.exe's own time of the picture that comes next. What it counts in is NOT known */
{
  memcpy(stamp[stamps++ % STAMPS], eight, 8);
}
void trace_size(unsigned bytes) { size[sizes++ % STAMPS] = bytes; }
static int before(u32 now, u32 e) { return (int)((now << 4) - (e & ~15u)) / 16; }      /* ms; a little below 0 if it was noted just now */

static void keep(moment *m, u32 now, u32 end, u32 n, const moment *is)
{
  const char *name = m->name;
  m->n = n; m->until = now; m->share = is->share; m->seen = is->seen; m->early = is->early; m->late = is->late; m->came = is->came;
  m->name = name;
  for (u32 i = 0; i < n; i++) m->e[i] = event[(end - n + i) % KEPT];
  m->stamps = is->came < MOST_STAMPS ? is->came : MOST_STAMPS;
  if ((u32)m->stamps > stamps) m->stamps = (int)stamps;
  for (int i = 0; i < m->stamps; i++) memcpy(m->stamp[i], stamp[(stamps - (u32)m->stamps + (u32)i) % STAMPS], 8);
  m->sizes = is->came < MOST_STAMPS ? is->came : MOST_STAMPS;
  if ((u32)m->sizes > sizes) m->sizes = (int)sizes;
  for (int i = 0; i < m->sizes; i++) m->size[i] = size[(sizes - (u32)m->sizes + (u32)i) % STAMPS];
  m->way = ways_now();
}

/* the last SPAN_MS. 1: something has appeared within QUIET_MS */
static int look(u32 now)
{
  static moment is;                                    /* only its sums */
  u32 end = put, n = 0, later = 0;
  int fingers = 0, steps = 0, moves = 0, any = 0, off = 0, later_off = 0;      /* off: such a mark, and the picture that it belongs to is not reached yet; later_off: the one after this one had it */
  is.seen = is.uneven = is.early = is.late = is.came = 0;
  for (; n < MOST && n < end; n++) {
    u32 e = event[(end - 1 - n) % KEPT];
    int ms = before(now, e);
    if (ms > SPAN_MS) break;
    switch (e & 15) {
      case PATH_CAME: is.came++; break;
      case PATH_FINGER: fingers++; break;
      case PATH_UNEVEN: off = 1; break;
      case PATH_SEEN:
        is.seen++;
        if (ms < QUIET_MS) moves = 1;
        if (any) {
          unsigned s = screen_steps((later - (e & ~15u)) >> 4);
          if (s <= PAUSE || later_off) { steps++; is.uneven += later_off; is.early += s < 2; is.late += s > 2; }
        }
        any = 1; later = e & ~15u; later_off = off; off = 0;
        break;
      default: break;
    }
  }
  if ((fingers < LEAST_FINGERS && is.came < LEAST_CAME) || steps < LEAST_STEPS) return moves;
  is.share = (u32)is.uneven * 1000 / (u32)steps;
  if (!rough.n && !smooth.n) first_at = now;
  if (!rough.n || is.share > rough.share) keep(&rough, now, end, n, &is);
  if (!smooth.n || is.share < smooth.share) keep(&smooth, now, end, n, &is);
  return moves;
}

static void begin(moment *m)
{
  writing = m; next = 0;
  LOG("[path] the %s %u s while something was scrolled, until %u.%03u: the movement was off in %u of 1000 steps; %d pictures came, %d appeared, %d of them after one refresh, %d after three or more; way %d",
      m->name, SPAN_MS / 1000, m->until / 1000, m->until % 1000, m->share, m->came, m->seen, m->early, m->late, m->way);
}
static void write_stamps(const moment *m)              /* the first one whole, then how much each is more than the one before */
{
  char t[900];
  int n = 0;
  if (!m->stamps) return;
  n = fmt(t, sizeof t, "%08x %08x", m->stamp[0][1], m->stamp[0][0]);
  for (int i = 1; i < m->stamps; i++) {
    if (n > (int)sizeof t - 24) { LOG("[path] stamps %s", t); n = 0; }
    n += fmt(t + n, (int)sizeof t - n, m->stamp[i][1] == m->stamp[i - 1][1] ? " %x" : " %x+", m->stamp[i][0] - m->stamp[i - 1][0]);
  }
  LOG("[path] stamps %s", t);
}
static void write_sizes(const moment *m)               /* of the pictures that came, in units of 100 bytes */
{
  char t[900];
  int n = 0;
  if (!m->sizes) return;
  for (int i = 0; i < m->sizes; i++) {
    if (n > (int)sizeof t - 24) { LOG("[path] sizes%s", t); n = 0; }
    n += fmt(t + n, (int)sizeof t - n, " %u", (m->size[i] + 50) / 100);
  }
  LOG("[path] sizes%s", t);
}
static void write_on(void)                             /* one line */
{
  moment *m = writing;
  char t[900];
  int n = fmt(t, sizeof t, "=%u", m->e[next] >> 4);
  for (u32 last = m->e[next]; next < m->n && n < (int)sizeof t - 24; next++) {
    int ms = (int)((m->e[next] & ~15u) - (last & ~15u)) / 16;
    u32 what = m->e[next] & 15;
    n += fmt(t + n, (int)sizeof t - n, ms ? " %c%d" : " %c", what < sizeof LETTERS - 1 ? LETTERS[what] : '?', ms);
    last = m->e[next];
  }
  LOG("[path] %s", t);
  if (next < m->n) return;
  write_stamps(m); write_sizes(m);
  m->n = 0;
  if (m == &rough && smooth.n && smooth.until != m->until) { begin(&smooth); return; }
  smooth.n = 0; writing = 0; written++;
}

void trace_watch(u32 now, int last)                    /* the car's thread, each time round. last: the app ends, so all of it now */
{
  if (written >= WRITTEN_MOST) return;
  if (!writing) {
    if (!last && now - looked_at < LOOK_MS) return;
    looked_at = now;
    int moves = look(now);
    if (!rough.n || (!last && ((moves && now - first_at < WAIT_MS) || (written && now - written_at < APART_MS)))) return;
    written_at = now;
    begin(&rough);
  }
  do write_on(); while (last && writing);
}
