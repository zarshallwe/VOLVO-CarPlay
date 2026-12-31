/* tests/trace_test.c - core/trace.c on the PC, with a clock that the test moves. Its lines are printed as well: tests/path.py reads them and has to find what was put in here (tests/test_trace.py).
 * By mazzarin, for Mjolnir (https://github.com/mazzarin/sensus-apps). */
#include "../core/internal.h"
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
static u32 clock_ms = 5000000;
#define GetTickCount() clock_ms
#include "../core/trace.c"
int ways_now(void) { return 2; }
static int fails, silent;
static char said[1 << 18];
static void check(const char *what, int ok) { printf("%s %s\n", ok ? "ok   " : "FAIL ", what); if (!ok) fails++; }
void log_line(int level, const char *f, ...)
{
  char t[1100]; va_list a; (void)level;
  va_start(a, f); int n = vsnprintf(t, sizeof t, f, a); va_end(a);
  if (n >= 1070) { printf("FAIL  a line of %d\n", n); fails++; }
  size_t at = strlen(said);
  if (at + (size_t)n + 2 >= sizeof said) { printf("FAIL  too much for the test\n"); fails++; return; }
  memcpy(said + at, t, (size_t)n); memcpy(said + at + n, "\n", 2);
  if (!silent) printf("%s\n", t);
}
int fmt(char *t, int n, const char *f, ...) { va_list a; va_start(a, f); int k = vsnprintf(t, (size_t)n, f, a); va_end(a); return k < n ? k : n - 1; }
static int count(const char *what) { int n = 0; for (const char *p = said; (p = strstr(p, what)); p++) n++; return n; }

/* what was told, so that what is written can be compared with it */
static struct { u32 ms, stamp; } told[1 << 14];
static int tolds;
/* the moment of that name: each picture that came is in its lines, at its time, with its stamp */
static int is_whole(const char *name)
{
  const char *p = strstr(said, name), *end, *s;
  unsigned came = 0, ms = 0, high, low;
  int got = 0, first = -1;
  if (!p || sscanf(strstr(p, "1000 steps; ") + 12, "%u pictures came", &came) != 1) return 0;
  end = strstr(p, "[path] stamps ");
  for (p = strstr(p, "[path] ="); p && p < end; p = strstr(p + 1, "[path] =")) {
    char *q; ms = (unsigned)strtoul(p + 8, &q, 10);
    for (; *q == ' '; ) { char what = *++q; q++; int by = 0; if (*q != ' ' && *q != '\n') by = (int)strtol(q, &q, 10); ms += (unsigned)by;
      if (what == 'c') { int i = 0; while (i < tolds && told[i].ms != ms) i++; if (i == tolds || (first >= 0 && i != first + got)) return 0; if (first < 0) first = i; got++; } }
  }
  if (got != (int)came || sscanf(end, "[path] stamps %x %x", &high, &low) != 2 || high != 7 || low != told[first].stamp) return 0;
  s = strstr(end, "[path] the"); int all = 0; for (p = end; (p = strstr(p, " 5dc")) && (!s || p < s); p++) all++;
  return all == got - 1;
}

static struct { u32 off, came, seen, early; } told_is; /* what the line of that name says */
static int told_of(const char *name)
{
  const char *p = strstr(said, name);
  return p && (p = strstr(p, "off in")) && sscanf(p, "off in %u of 1000 steps; %u pictures came, %u appeared, %u", &told_is.off, &told_is.came, &told_is.seen, &told_is.early) == 4;
}

/* Pictures come each 17, 17, 16 ms. Every second one is shown, after two refreshes. early: each so-many-th step takes only one; late: three, and the decoder took long for it. Either is off, as ways.c would say,
 * unless `well`: then the movement went on as far as it was to. */
static int well;
static u32 seen_at;
static int hangs;                                      /* so many pictures in a row come and are not shown, once a second */
static void scroll(int seconds, int early, int late, int fingers)
{
  int shown = 0, wait = 0;
  for (int i = 0; i < seconds * 60; i++) {
    u32 begun = clock_ms; u32 eight[2] = { (u32)i * 1500, 7 };
    if (tolds < (int)(sizeof told / sizeof *told)) { told[tolds].ms = clock_ms & 0xFFFFFFF; told[tolds++].stamp = eight[0]; }
    trace_stamp(eight); trace_size(900 + (u32)i % 50 * 100); trace(PATH_CAME); trace(PATH_IN);
    if (fingers && i % 30 == 0) trace(PATH_FINGER);
    int slow = late && shown % late == late - 1 && !wait;
    clock_ms += slow ? 14 : 6; trace(PATH_OUT);
    if (hangs && i % 60 < hangs) trace(PATH_SKIPPED);
    else if (wait-- > 0) trace(PATH_SKIPPED);
    else { trace(PATH_DRAW); clock_ms += 1; trace(PATH_SEEN); if (shown && !well && screen_steps(clock_ms - seen_at) != 2) trace(PATH_UNEVEN); seen_at = clock_ms; shown++; wait = slow ? 2 : early && shown % early == 0 ? 0 : 1; }
    clock_ms = begun + (i % 3 == 2 ? 16 : 17);
    trace_watch(clock_ms, 0);
  }
}
static void map(int seconds, int each)                 /* moves by itself, each picture is shown; and stands still for a while each second */
{
  for (int i = 0; i < seconds * 1000 / each; i++) { trace(PATH_CAME); trace(PATH_OUT); trace(PATH_DRAW); trace(PATH_SEEN); clock_ms += each; trace_watch(clock_ms, 0); }
}
static void quiet(int seconds) { for (int i = 0; i < seconds * 10; i++) { clock_ms += 100; trace_watch(clock_ms, 0); } }

int main(void)
{
  map(10, 33); quiet(4); check("a map that moves by itself is not looked at", !*said);
  scroll(6, 8, 0, 0); quiet(4); check("a finger that moves for long is noted once only: the many pictures tell", count("roughest") == 1); *said = 0; quiet(20);
  scroll(1, 0, 0, 1); quiet(4); check("nor a short touch", !*said);
  scroll(8, 0, 0, 1); check("nothing is written while something moves", !*said); scroll(8, 8, 0, 1); check("nor now", !*said);
  quiet(4); check("then the roughest and the smoothest are, once each", count("roughest") == 1 && count("smoothest") == 1);
  check("each picture is there, with its own time and stamp", is_whole("the roughest") && is_whole("the smoothest"));
  check("the smoothest has no uneven step", strstr(said, "smoothest 4 s while something was scrolled") && strstr(strstr(said, "smoothest"), "off in 0 of 1000 steps"));
  check("the roughest has them", told_of("roughest") && told_is.off > 100 && told_is.off == told_is.early * 1000 / (told_is.seen - 1) && strstr(said, "0 after three or more"));
  check("with the times that came with the pictures", count("[path] stamps 00000007 ") == 2 && strstr(said, " 5dc 5dc 5dc"));
  *said = 0; quiet(20); check("nothing is written twice", !*said);
  well = 1; scroll(8, 1, 0, 1); well = 0; quiet(4); check("each one stays for one refresh, as with direct drawing: that is even", told_of("roughest") && !told_is.off && told_is.seen == told_is.came && told_is.early == told_is.seen - 1); *said = 0; quiet(20);
  scroll(8, 2, 0, 1); quiet(4); check("and of steps that are off each one counts once", told_of("roughest") && told_is.off > 400 && told_is.off == told_is.early * 1000 / (told_is.seen - 1)); *said = 0; quiet(20);
  printf("== late\n"); scroll(6, 0, 9, 1); quiet(4); check("one that comes late out of the decoder is there as well", count("roughest") == 1 && !strstr(said, " 0 after three or more"));
  *said = 0; scroll(5, 8, 0, 1); quiet(4); check("not so soon after the last one", !*said); quiet(20); check("but later", count("roughest") == 1);
  *said = 0; quiet(20); hangs = 12; scroll(5, 0, 0, 1); hangs = 0; quiet(4); check("many come and none is shown: that is the worst there is", count("roughest") == 1 && !strstr(said, " 0 after three or more"));
  *said = 0; quiet(20); map(6, 33); for (int i = 0; i < 4; i++) { trace(PATH_FINGER); map(1, 33); clock_ms += 200; } quiet(4); check("nothing comes for a moment: no fault", count("roughest") == 1 && strstr(said, " 0 after three or more"));
  *said = 0; quiet(20); for (int i = 0; i < 7; i++) scroll(9, 8, 0, 1); check("after a minute it is written though something still moves", count("roughest") == 1);
  quiet(24); *said = 0; scroll(5, 8, 0, 1); trace_watch(clock_ms, 1); check("the app ends: all of it at once", count("roughest") == 1 && !writing);
  silent = 1; for (int i = 0; i < 24; i++) { *said = 0; scroll(5, 8, 0, 1); quiet(20); } silent = 0; *said = 0; scroll(5, 8, 0, 1); quiet(4); check("there is an end to it", !*said);
  *said = 0; written = 0; clock_ms = 0xFFFFFFFFu - 2500; put = 0; written_at = 0; rough.n = smooth.n = 0; looked_at = clock_ms; scroll(6, 8, 0, 1); quiet(4); check("the clock may begin anew", count("roughest") == 1 && strstr(said, "116 pictures came") == 0);
  printf("%s\n", fails ? "FAILED" : "all well"); return fails;
}
