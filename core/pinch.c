/* pinch.c - two fingers on the iPhone's picture: zoom, and a slide to the side that leaves full view. Off until the page asks for it.
 *
 * inside.c does all of it in the unit's DiPO.exe, on the way of each touch; here is only what turns it on and tells how it stands. Nothing of this
 * file costs anything while it is off. */
#include "internal.h"
#include "inside.h"

volatile int pinch_state, carplay_slides, pinch_wakes;
static volatile int on, by_car, changed;               /* from the page */
static volatile u32 where;                             /* our memory in DiPO.exe once it has our wishes; 0: not yet */
#define AT(what) (where + (u32)__builtin_offsetof(inside, what))
enum { SAID_BY = 5000 };                               /* an iPhone that is connected for so long has asked for all that it wants to know */

static int tell(void)
{
  u32 wish[2] = { (u32)on, (u32)by_car };              /* pinch, by_car */
  return dipo_poke(AT(pinch), wish, sizeof wish);
}
void pinch_beat(u32 now, int session)                  /* on carplay.c's thread. session: 4: an iPhone is connected with CarPlay */
{
  static u32 looked, since, told, missed;
  if (!on && !changed) { pinch_wakes = 0; if (on || changed) pinch_wakes = 1; return; }      /* the page may have asked for it just then */
  int is = into_ready(now), news = changed;
  if (is < 0) { if (changed) LOGE("[pinch] not on this unit: %d", is); changed = 0; pinch_state = on ? PINCH_OTHER : PINCH_OFF; return; }
  if (!is) { if (on) pinch_state = PINCH_WAITS; else { changed = 0; pinch_state = PINCH_OFF; } return; }
  if (where != into_at || news) {
    changed = 0; where = into_at; told = ~0u;
    if (!tell()) { where = 0; return; }
    LOG("[pinch] %s", on ? "on: from the iPhone's next connection on" : "off, from the iPhone's next connection on");
  }
  if (!on) { pinch_state = PINCH_OFF; return; }
  if (now - looked < 200) return;
  looked = now;
  if (session != 4) since = 0; else if (!since) since = now | 1;
  u32 v, m;
  if (!dipo_peek(AT(fingers), &v, 4)) return;
  if (v != told) { told = v; LOG("[pinch] what this iPhone knows of: %s", v == TOLD_TWO ? "two fingers" : v == TOLD_ONE ? "one, as the library was not as expected" : v == TOLD_OWN ? "one, as it had connected before" : "nothing yet"); }
  if (v == TOLD_NOTHING && dipo_peek(AT(missed), &m, 4) && m != missed) {
    static const char *const WHY[] = { "nothing", "its connection was not seen", "another caller", "another connection's question", "the library has no touch screen", "the touch screen is not tied to this connection" };
    missed = m; if (m) LOG("[pinch] it asked what the car has, and could not be told of two: %s", m < sizeof WHY / sizeof *WHY ? WHY[m] : "?");
  }
  pinch_state = v == TOLD_TWO ? PINCH_TWO : v == TOLD_ONE && since ? PINCH_ONE : since && now - since > SAID_BY ? PINCH_REPLUG : PINCH_WAITS;
}
void pinch_gone(void) { where = 0; if (on) pinch_state = PINCH_WAITS; }

/* on the thread for the fingers, 125 times a second while one is down */
void pinch_look(void)
{
  static u32 known, before;
  u32 n;
  if (!where || !dipo_peek(AT(slides), &n, 4)) return;
  if (known != where) { known = where; before = n; }
  if (n == before) return;
  before = n; carplay_slides++;
  LOG("[pinch] two fingers slid to the side: %s", by_car ? "the car was asked for its own screen" : "the page is told");
}

void carplay_fingers(int fingers)
{
  on = fingers > 1; keep_mark(L"two-fingers", on);
  pinch_state = on ? PINCH_WAITS : PINCH_OFF;
  changed = 1; pinch_wakes = 1;
}
void carplay_slide_by_car(int yes) { by_car = yes != 0; if (on) changed = 1; }
void pinch_remembered(void) { if (has_mark(L"two-fingers")) { on = 1; pinch_state = PINCH_WAITS; changed = 1; pinch_wakes = 1; } }
