/* tests/fake_graph30.c - stands in for core/graph30.c in test_unit.py's stories of an IHU 3.0 (python build.py --fake30). Each call goes to the class
 * Plane there: the test sees the write to `what`, reads the rest, and has the answer ready before the next line runs. The real file has a test of its
 * own, test_graph30.py. */
#include "internal.h"
#include "graph30.h"

enum { BOX_AT = 0x71000000 };
enum { OPEN = 1, GIVE, CLOSE, STATE, SHOWN, ALONE, WAITING, ROOM, WANTS_KEY, PLACE, TIDY, COVERED, CHECK, END, EXPECT, ANEW, APART, IN_TURN };      /* as in Plane.CALLS */
typedef struct { int answer, a[6], what; } box;

static int ask(int what, int a, int b, int c, int d, int e, int f)
{
  volatile box *x = (volatile box *)BOX_AT;
  x->a[0] = a; x->a[1] = b; x->a[2] = c; x->a[3] = d; x->a[4] = e; x->a[5] = f;
  x->what = what;
  return x->answer;
}
int graph30_open(int w, int h, int from, int wide, int pw, int ph) { return ask(OPEN, w, h, from, wide, pw, ph); }
void graph30_times(unsigned came, unsigned due) { (void)came; (void)due; }
void graph30_give(const unsigned char *p, unsigned n) { ask(GIVE, (int)p, (int)n, 0, 0, 0, 0); }
int graph30_close(void) { return ask(CLOSE, 0, 0, 0, 0, 0, 0); }
int graph30_state(void) { return ask(STATE, 0, 0, 0, 0, 0, 0); }
const char *graph30_error(void) { return "the test says so"; }
unsigned graph30_shown(void) { return (unsigned)ask(SHOWN, 0, 0, 0, 0, 0, 0); }
int graph30_alone(void) { return ask(ALONE, 0, 0, 0, 0, 0, 0); }
int graph30_waiting(void) { return ask(WAITING, 0, 0, 0, 0, 0, 0); }
int graph30_room(void) { return ask(ROOM, 0, 0, 0, 0, 0, 0); }
int graph30_wants_key(void) { return ask(WANTS_KEY, 0, 0, 0, 0, 0, 0); }
void graph30_place(int x, int y, int w, int h) { ask(PLACE, x, y, w, h, 0, 0); }
void graph30_tidy(void) { ask(TIDY, 0, 0, 0, 0, 0, 0); }
int graph30_covered(void) { return ask(COVERED, 0, 0, 0, 0, 0, 0); }
void graph30_check(void) { if (ask(CHECK, 0, 0, 0, 0, 0, 0)) carplay_rejoin(0); }      /* 1: a story of an app that does not ask for it */
int graph30_end(void) { return ask(END, 0, 0, 0, 0, 0, 0); }
void graph30_expect(int w, int h) { ask(EXPECT, w, h, 0, 0, 0, 0); }
volatile int graph30_own_drawing = 1;
int graph30_apart(void) { return graph30_own_drawing && ask(APART, 0, 0, 0, 0, 0, 0); }
int graph30_in_turn(void) { return ask(IN_TURN, 0, 0, 0, 0, 0, 0); }
void graph30_anew(void) { ask(ANEW, 0, 0, 0, 0, 0, 0); }
