/* rejoin30.c - an iPhone that was connected before the app was opened gets the full size without being unplugged. Only for an IHU 3.0, and only if the app
 * asks for it: carplay_rejoin().
 *
 * It is told the size only when it connects, so it has to do that once more. DipoClient.dll has a stop and a start for a session, but they have to run in
 * DiPO.exe. When a key of the car is let go, DiPO.exe calls DipoClient.dll through a pointer, with the session in front. For a moment that pointer leads to
 * the stop, later to the start, and each time a key that means nothing to the phone is let go. Both only look at the session, and do nothing if there is
 * nothing for them to do: so a real key just then does no harm. This is what happens when the cable goes and comes, only without the cable.
 *
 * Between the two there has to be a pause, see PAUSE_MS. All runs on carplay.c's thread. */
#include "car.h"

/* DiPO.exe's pointer to dipo_notify_ui_button_state; and -> -> +0x120, +0x124: where the list of the phone's calls begins and ends */
enum { KEY = 0xB8120, INFO = 0xC9280, CALLS = 0x120 };
/* The places in DipoClient.dll count from where that is loaded. LIBRARY_30 leads to UI, KEY to BUTTON. STOP and START are what DiPO.exe has it use when the cable
 * goes and comes, with the size and the checksum of their code; no address is in there that changes when it is loaded. BUSY: whose session runs, 0: none */
enum { UI = 0x3B644, BUTTON = 0x3B480, STOP = 0x3E950, STOP_BYTES = 0x32C, START = 0x40254, START_BYTES = 0x2EC, BUSY = 0x5A0D4 };
#define STOP_SUM 0xE0D2F859u
#define START_SUM 0x72482408u
enum { SESSION_STATE = 0x5C };                         /* in the client */
enum { NO_SESSION, STARTING, RUNS, STOPPING, UNREADABLE = 99 };
enum { NO_PHONE = 1, AWAITED = 2, STARTED = 4, FAILED };      /* DiPO.exe's note, is.session. AWAITED: it waits for the phone's network connection */

/* Seen in a car: with 0.04 s and with 2.5 s between the two sessions the iPhone was back, took part in everything, and never sent a picture until it was
 * unplugged. 3, 3.5, 4 and 6 s were enough. */
enum { PAUSE_MS = 3500 };

static volatile int may;                               /* from the page: carplay_rejoin() */
static int times = 1;                                  /* how often it may still be done */
static int unproven;                                   /* 1: the iPhone is back, and has not sent anything yet */
static int lost;                                       /* 1: its session was ended, and there is no next one */
volatile int rejoining;                                /* the program must not end now, see carplay_end() */
void carplay_rejoin(int on) { may = on; }

static u32 session_state(void) { u32 v; return is.client && peek(is.client + SESSION_STATE, &v, 4) ? v : UNREADABLE; }
static u32 library(void) { u32 ui = word(LIBRARY_30); return ui ? ui - UI : 0; }

static int in_a_call(void)                             /* what cannot be read counts as a call */
{
  u32 v[2], info = word(INFO), lists = info ? word(info) : 0;
  return is.status == SAID_CALL || !lists || !peek(lists + CALLS, v, sizeof v) || v[0] != v[1];
}

static int known(void)                                 /* everything is where it was in the programs that were read */
{
  u32 dll = library(), stop, start;
  if (dll && word(KEY) == dll + BUTTON && checksum(dll + STOP, STOP_BYTES, &stop) && checksum(dll + START, START_BYTES, &start) && stop == STOP_SUM && start == START_SUM) return 1;
  LOG("[car] this DipoClient.dll is another one: the iPhone has to be unplugged for the full size");
  return 0;
}

/* The app puts the unit's size back when it is closed, but an iPhone that has ours keeps it. Which one that was is kept in a file: DiPO.exe's number, and the
 * object that DipoClient.dll has made for this connection. */
static const wchar_t *full_phone(wchar_t *w) { wsprintfW(w, L"%sfull-phone", core->data); return w; }
static int phone_now(u32 *v) { v[0] = dipo_number(); v[1] = is.client ? word(is.client + build->told) : 0; return v[1] != 0; }
static void closing(void)
{
  wchar_t w[300];
  u32 v[2];
  DWORD put = 0;
  if (unproven || carplay_link != LINK_PHONE || carplay_size < 2 || !phone_now(v)) return;
  HANDLE h = CreateFileW(full_phone(w), GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE || !WriteFile(h, v, sizeof v, &put, 0) || put != sizeof v) LOGE("[car] full-phone cannot be written, error %u", GetLastError());
  if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
}
static int still_full(void)                            /* 1: an earlier start of the app has given this iPhone our size. Asked once: its picture shows if it is wrong */
{
  wchar_t w[300];
  u32 v[2];
  DWORD n = 0;
  u32 *old = has_mark(L"full-phone") ? ihu_read_file(full_phone(w), &n) : 0;
  int same = old && n == sizeof v && phone_now(v) && !memcmp(v, old, sizeof v);
  if (old) ihu_free(old);
  keep_mark(L"full-phone", 0);
  return same;
}

/* Where the key is to lead, and from which state of the session. Done by call() when the queue is ours, as the car's own keys take the same way: until then all is
 * as it was. `begins`: DiPO.exe takes keys only while an iPhone is there, so its note says "started" meanwhile. */
static struct { u32 to, before; int begins, led, given, ever; } aim;      /* led: the pointer was changed for this key. given: this key was handed over; ever: any was, since rejoin() began */
static int aim_key(void)
{
  u32 note = word(build->session), on_screen = word(build->status);
  if (unheard(on_screen)) return SAY_NOT;              /* the key would take the place of the menu's word */
  if (!aim.begins && (on_screen <= SAID_CALL || build->kind->way->covered())) { LOG("[car] the camera or a call has just come: not now"); return SAY_NOT; }      /* once a session has ended, the next one has to begin all the same */
  if (word(build->client) != is.client || note < AWAITED || note > STARTED || session_state() != aim.before) { LOG("[car] not any more: iPhone %u, session %u", note, session_state()); return SAY_NOT; }
  aim.led = 1;
  return poke_word(KEY, aim.to) && (!aim.begins || poke_word(build->session, STARTED)) ? SAY_DONE : SAY_FAILED;
}
static int through_key(u32 to, u32 before, int begins)      /* has DiPO.exe call `to`. 1: the session is not in the state `before` any more */
{
  enum { F_KEY = 2, WHICH = 2, LET_GO = 2, TAKEN_MS = 3000 };
  static const u32 words[] = { F_KEY, WHICH, LET_GO };
  u32 dll = library(), state, t;
  if (!dll) return 0;
  aim.to = dll + to; aim.before = before; aim.begins = begins; aim.led = 0;
  aim.given = call(words, 3, aim_key, "said that a key is let go") != SAY_NOT && aim.led; aim.ever |= aim.given;
  for (t = GetTickCount(); (state = session_state()) == before && aim.given && GetTickCount() - t < TAKEN_MS; Sleep(2)) ;
  if (begins && aim.led && word(build->session) == STARTED) poke_word(build->session, AWAITED);      /* the iPhone is only accepted while DiPO.exe waits for it. Before the pointer: see found() */
  if (aim.led) for (int i = 0; !poke_word(KEY, dll + BUTTON) && i < 5; i++) Sleep(20);
  LOG("[car] the iPhone's session went from %u to %u in %u ms", before, state, GetTickCount() - t);
  return state != before && state != UNREADABLE;
}

static int gone(void)
{
  if (look() && is.session > NO_PHONE) return 0;
  LOG("[car] DiPO.exe or the iPhone has gone meanwhile");
  return 1;
}

/* Without a next session the cable has to go and come. So a queue that the menu has does not count as a try for a while. */
static int begin_next(void)
{
  enum { TRIES = 3, JAM_MS = 10000 };
  u32 t = GetTickCount();
  LOG("[car] the iPhone's next session is to begin"); log_sync();
  for (int i = 0; i < TRIES; ) {
    if (gone()) return 0;
    if (session_state() != NO_SESSION) return 1;       /* the last try was only late */
    if (through_key(START, NO_SESSION, 1)) return 1;
    if (aim.given || GetTickCount() - t > JAM_MS) i++;
  }
  LOGE("[car] the next session does not begin");
  return 0;
}

static int steps(void)                                 /* 1: the iPhone is back; 0: it has to be unplugged and connected */
{
  enum { STOP_MS = 25000, BACK_MS = 20000 };           /* the stop gives a phone that does not answer 20 seconds. Also when the app is being closed: without a next session the unit's own CarPlay would stay dead */
  u32 t = GetTickCount(), busy = 0, state;
  LOG("[car] the iPhone's session is to end, so that it connects once more"); log_sync();
  if (!through_key(STOP, RUNS, 0)) { if (aim.given) LOGE("[car] the iPhone's session does not end"); return 0; }
  for (;; Sleep(20)) {
    if (gone()) return 0;
    state = session_state();
    if (state == NO_SESSION && peek(library() + BUSY, &busy, 4) && !busy) break;
    if (state == STARTING || state == RUNS) break;     /* the car has begun the next one by itself */
    if (GetTickCount() - t > STOP_MS) { LOGE("[car] the iPhone's session has not ended: state %u, busy %x, iPhone %u", state, busy, is.session); return 0; }
  }
  LOG("[car] the iPhone's session has ended after %u ms; state %u, iPhone %u", GetTickCount() - t, state, is.session);
  for (t = GetTickCount(); session_state() == NO_SESSION && GetTickCount() - t < PAUSE_MS; Sleep(20)) if (gone()) return 0;
  between_sessions();
  if (session_state() == NO_SESSION && !begin_next()) return 0;
  for (t = GetTickCount(); GetTickCount() - t < BACK_MS; Sleep(50)) {
    if (!wanted_full()) return 1;                      /* nobody waits for it any more */
    if (gone()) return 0;
    if (is.session == FAILED) break;                   /* DiPO.exe gives the iPhone ten seconds. A cable that goes and comes mends that */
    if (carplay_link == LINK_PHONE) { LOG("[car] the iPhone is back after %u ms", GetTickCount() - t); return 1; }
  }
  LOGE("[car] the iPhone has not come back: iPhone %u after %u ms", is.session, GetTickCount() - t);
  return 0;
}

/* data\rejoin-try is there meanwhile: if a start finds it, the app has ended in the middle, and this one leaves the iPhone as it is */
static int rejoin(void)
{
  enum { VAIN_MOST = 4 };
  static int vain;
  if (still_full()) { LOG("[car] this iPhone still has the full size"); set_settings(1); return LIVE_ASKED; }
  times--;
  if (!known()) return LIVE_ASKED;
  keep_mark(L"rejoin-try", 1);
  if (!has_mark(L"rejoin-try")) return LIVE_ASKED;
  rejoining = 1; aim.ever = 0; carplay_live = LIVE_REJOIN;
  unproven = steps();
  rejoining = 0;
  keep_mark(L"rejoin-try", 0);
  if (unproven) return LIVE_ASKED;
  if (aim.ever) { lost = 1; return LIVE_NOT_BACK; }
  LOG("[car] nothing has been changed: that try does not count");
  if (++vain < VAIN_MOST) times++;
  Sleep(NOTED_MS);                                     /* the menu has said something, perhaps "camera": DiPO.exe notes it first */
  return LIVE_ASKED;
}

static int due(void)                                   /* NOW: the iPhone has the unit's size, the next one would get ours, and nothing important is going on */
{
  int runs = session_state() == RUNS;
  if (is.session <= NO_PHONE) unproven = 0;            /* unplugged: the next connection is a real one */
  if (is.session <= NO_PHONE || runs) lost = 0;
  if (lost) return DUE_LOST;
  return may && times > 0 && carplay_size == 1 && wanted_full() && is.status != SAID_CAMERA && is.owner != OWNER_LENT && !build->kind->way->covered() && runs && !in_a_call() ? DUE_NOW : DUE_NOT;
}

static void found(void)                                /* DiPO.exe is there, and is the one that was read */
{
  u32 dll = library(), to = dll ? word(KEY) : 0;
  if (to && (to == dll + STOP || to == dll + START)) {
    LOGE("[car] an app has ended while DiPO.exe's pointer for keys led to %x: put right", to);
    if (to == dll + START && word(build->session) == STARTED) poke_word(build->session, AWAITED);      /* that was our note, see aim_key() */
    poke_word(KEY, dll + BUTTON);
  }
  unproven = lost = 0;
  if (!has_mark(L"rejoin-try")) return;
  LOG("[car] the app has ended while the iPhone was to connect once more, so that is not done this time");
  keep_mark(L"rejoin-try", 0);
  times = 0;
}

/* It begins several sessions within some seconds then, and says no if it is asked right before the next one (seen in a car). So it is asked again, at once: see phone_took_it() in car30.c, which writes that into the log. */
static int answer(u32 waited, int comes)
{
  enum { REFUSALS = 6, QUIET_MS = 6000 };              /* an iPhone that answers begins its stream within half a second */
  static int refusals;
  if (is.stream) { unproven = refusals = 0; return ANSWER_NONE; }
  if (is.owner == OWNER_CAR && !comes && refusals < REFUSALS) {
    refusals++;
    return ANSWER_NO;
  }
  if (!unproven || waited <= QUIET_MS) return ANSWER_NONE;
  LOGE("[car] the iPhone is back, but does not answer");
  return ANSWER_NEVER;
}

const rejoin_way rejoin_30 = { found, due, rejoin, answer, closing };
