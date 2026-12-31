/* tests/ways_test.c - core/ways.c on the PC, with a clock that the test moves: what it says of movement that is known.
 * By mazzarin, from Mjolnir 0.1.26 (https://github.com/mazzarin/sensus-apps). Built and run by tests/test_trace.py. */
#include "../core/internal.h"
#include <stdio.h>
#include <stdarg.h>
static u32 clock_ms;
#include "../core/ways.c"
static int fails, traced, uneven;
static char said[1 << 14];
static void check(const char *what, int ok) { printf("%s %s\n", ok ? "ok   " : "FAIL ", what); if (!ok) fails++; }
void log_line(int level, const char *f, ...)
{
  va_list a; size_t at = strlen(said); (void)level;
  va_start(a, f); vsnprintf(said + at, sizeof said - at - 2, f, a); va_end(a); strcat(said, "\n"); printf("%s", said + at);
}
void trace(int what) { traced += what == PATH_WAY; uneven += what == PATH_UNEVEN; }

/* Pictures come each 17, 17, 16 ms, `each` / 1000 of that apart, and go through a decoder that needs 8 ms. on[]: the next one that is shown is so many further, and it is seen so many refreshes after the last one.
 * late: every second one comes so many ms late, and the iPhone says so with the 8 bytes. */
static u32 first_ms;
static u32 at_ms(u32 no, u32 each) { return first_ms + no * each / 60; }
static void run(int pictures, u32 each, const int *on, const int *refreshes, int n, u32 late, int says)
{
  u32 shown = 0, seen = 0; int k = 0; uneven = 0;
  ways_anew(); first_ms = clock_ms = clock_ms + 5000;
  for (u32 i = 0; i < (u32)pictures; i++) {
    u32 due = at_ms(i, each) + 30, came = due - 30 + (i & 1 ? late : 0);
    ways_in(came, says ? due : came); if (ways_out(came + 8) != i) { check("numbers go up by one", 0); return; }
    if (i == shown) { seen = i ? seen + (u32)refreshes[k % n] * 50 / 3 + (k % 3 == 1) : came + 24; ways_seen(i, seen); shown += (u32)on[k % n]; k++; }
  }
}
#define RUN(pictures, each, late, says, ...) do { static const int p[][2] = { __VA_ARGS__ }; int o[8], r[8], m = (int)(sizeof p / sizeof *p); for (int j = 0; j < m; j++) o[j] = p[j][0], r[j] = p[j][1]; run(pictures, each, o, r, m, late, says); } while (0)
static tally *many(void) { return &now_is[way][1]; }
static tally *few(void) { return &now_is[way][0]; }
static int share(const error *e) { return e->n ? (int)(e->off * 100 / e->n) : -1; }

int main(void)
{
  RUN(600, 1000, 0, 0, { 2, 2 }); check("each second picture after two refreshes: the movement is even", many()->steps > 270 && !many()->came.off && many()->on[1] == many()->steps && many()->refreshes[1] == many()->steps); check("and the recorder is told of no step", !uneven);
  check("the iPhone's times are not told: nothing is said of them", !many()->due.n && many()->came.n == many()->steps);
  check("the first ones are too few to say what it is, and count as a map", few()->steps && few()->steps <= MANY); ways_end(); check("the log tells", strstr(said, "in all, newest, many come: 30.0 shown a second") && strstr(said, "off by more than 8 ms in 0 of 100")); *said = 0;
  RUN(600, 1000, 0, 0, { 1, 2 }, { 3, 2 }); check("the newest one each time, one or three further, in the same time: each step is off by 17 ms", share(&many()->came) == 100 && many()->on[0] && many()->on[2] && !many()->on[1] && many()->refreshes[1] == many()->steps && many()->came.sum / many()->came.n >= 16); check("the recorder is told of each", uneven == (int)(many()->steps + few()->steps)); ways_end(); *said = 0;
  RUN(600, 1000, 12, 1, { 1, 1 }); check("they come unevenly, and the iPhone says when each is due: by that it is even", share(&many()->due) == 0 && share(&many()->came) > 90 && many()->due.n == many()->steps); check("the iPhone's time is what counts for the recorder", !uneven); ways_end(); *said = 0;
  RUN(600, 1000, 0, 0, { 1, 1 }); check("each one for one refresh, as with direct drawing: even", many()->steps > 550 && !uneven && !share(&many()->came)); ways_end(); *said = 0;
  RUN(600, 1000, 0, 0, { 1, 1 }, { 1, 2 }); check("now and then one stays for two: those are off", uneven > 250 && uneven <= 300); ways_end(); *said = 0;
  RUN(400, 2000, 0, 0, { 1, 2 }); check("30 a second, as with a map: counted apart", few()->steps > 390 && !many()->steps && !few()->came.off); ways_end(); check("and told so", strstr(said, "few come, as with a map") && !strstr(said, "many come")); *said = 0;
  RUN(300, 1000, 0, 0, { 2, 2 }); { u32 was = last.seen; uneven = 0; for (int i = 300; i < 312; i++) { ways_in(was + 10, was + 10); ways_out(was + 190); } ways_seen(311, was + 200); check("nothing is seen for 200 ms while many come: a stop, and no movement", many()->stops == 1 && many()->longest == 200 && many()->steps < 160 && uneven == 1); }
  { tally t = *many(); u32 f = few()->steps; uneven = 0; ways_in(last.seen + 700, last.seen + 700); ways_out(last.seen + 708); ways_seen(312, last.seen + 720); check("nothing moves for a while: neither", many()->stops == t.stops && many()->steps == t.steps && few()->steps == f && many()->longest == t.longest && !uneven); } ways_end(); *said = 0;
  RUN(300, 1000, 0, 0, { 2, 2 }); { u32 was = last.no, seen = last.seen, off = many()->came.off, n = was + 1; uneven = 0; while (taken < 306) { u32 c = at_ms(taken, 1000); ways_in(c, c); ways_out(c + 8); } ways_seen(305, seen + at_ms(305, 1000) - at_ms(was, 1000));
    check("a stop of 0.1 s, and then it is where it is to be: that is no smooth movement either, and counts once", n == 299 && many()->came.off == off && many()->stops == 1 && uneven == 1); } ways_end(); *said = 0;
  RUN(100, 1000, 0, 0, { 2, 2 }); ways_in(1, 1); ways_refused(); ways_in(last.seen - 10, last.seen - 10); check("one that the decoder refuses is not counted", ways_out(last.seen) == 100 && in[100].came == last.seen - 10);
  RUN(300, 1000, 0, 0, { 2, 2 }); { u32 no = last.no, was = last.seen, n = many()->steps + few()->steps; ways_seen(no, was + 60); check("the same one is drawn once more: that is no movement, and it stays seen since then", last.seen == was && last.no == no && many()->steps + few()->steps == n); }
  RUN(100, 1000, 0, 0, { 2, 2 });
  traced = 0; ways_change(WAY_NEWEST); check("the same way again is no change", !traced && !*said); ways_change(WAY_SECOND); check("another way: what the last one was like is told, and noted for the recorder", traced == 1 && strstr(said, "now, newest") && !now_is[WAY_NEWEST][1].steps);
  { u32 n = many()->steps + few()->steps; ways_seen(101, last.seen + 33); check("the step from the one to the other belongs to none", many()->steps + few()->steps == n); }
  RUN(300, 1000, 0, 0, { 2, 2 }); ways_change(WAY_ORDER); *said = 0; RUN(300, 1000, 0, 0, { 1, 1 }); ways_change(WAY_NEWEST); RUN(300, 1000, 0, 0, { 2, 2 }); *said = 0; ways_end();
  { const char *a = strstr(said, "newest, many"), *b = strstr(said, "each second, many"), *c = strstr(said, "each one, directly, many"); check("at the end all three stand side by side", a && b && c && a < b && b < c && strstr(c, ": 61.2 shown a second") && ways_now() == WAY_NEWEST); }
  *said = 0; ways_end(); check("and it begins anew", !*said);
  clock_ms = 0xFFFFFFFFu - 7000; RUN(600, 1000, 0, 0, { 2, 2 }); check("the clock may begin anew", many()->steps > 270 && !many()->came.off);
  check("roots", root(0) == 0 && root(1) == 1 && root(99) == 9 && root(100) == 10 && root(0x7FFFFFFF) == 46340);
  printf("%s\n", fails ? "FAILED" : "all well"); return fails;
}
