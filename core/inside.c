/* inside.c - what the unit's own CarPlay library lacks: a second screen, for the iPhone's map on the driver display, and a second finger. This file's
 * code does not run in the app: into.c copies it into the unit's DiPO.exe.
 *
 * TWO FINGERS (every unit whose DipoClient.dll is known; the places are in inside->at)
 * The library tells the iPhone of a touch screen for one finger, and sends each report of it through a pointer in that screen's object. DiPO.exe itself
 * sees all fingers: it passes one on and keeps the others in a list.
 *
 *   inside_info:     the description in the answer to /info is replaced by one with two fingers, and the screen's pointer leads to us, both or neither
 *   inside_report:   the second finger is taken from DiPO.exe's list and added to the report, on the library's own thread: nothing is asked again and
 *                    again, and nothing waits. Two that slide to the side together are not for the iPhone: they lead back to the car's own screen
 *
 * That it can be done at this pointer was found by mazzarin (Stormbreaker, GPL 2), and so were the places in the library of an IHU 3.0.
 *
 * THE MAP (an IHU 3.2)
 * An iPhone draws a map of its own for a car's instrument cluster, whatever is open on the middle screen, if the car names a second screen in
 * its answer to /info. It then asks (SETUP) for a stream of type 111 beside the main one, 110. The unit's DipoClient.dll knows 110 only, and
 * leaves 111 unanswered. It keeps two pointers to functions in its server, and one in each session, which it calls on the way:
 *
 *   inside_info:     while it puts the answer to /info together, for its last entry: the second screen is added
 *   inside_session:  a phone has connected: the session's pointer is set
 *   inside_setup:    just before it answers a SETUP: the answer for 111 is added, with a port, at which reader() waits for the stream
 *
 * No code of the unit is changed. The stream's key and its decryption are the library's own functions. What was read goes into a ring in this
 * memory, from where map.c takes it. Offsets that are not in inside->at are those of the DipoClient.dll of an IHU 3.2, which into.c checks.
 *
 * Rules here: no variable, no text and no function from outside this file, as nothing of the app is there: also no division, for which the compiler
 * calls a function. All that is needed is in `inside`. */
#include "inside.h"

#define HERE __attribute__((section(".text$in_m"), used))
#define LIB(at) (p->lib + (at))
#define FN(type, at) ((type)(at))
#define MEM(at) (*(volatile u32 *)(at))
typedef u32 (*f1)(u32); typedef u32 (*f2)(u32, u32); typedef u32 (*f3)(u32, u32, u32); typedef u32 (*f4)(u32, u32, u32, u32);
typedef u64 (*g3)(u32, u32, u32); typedef u32 (*f5)(u32, u32, u32, u32, u32); typedef u32 (*f6)(u32, u32, u32, u32, u32, u32); typedef u32 (*f7)(u32, u32, u32, u32, u32, u32, u32);

/* the library's words, as it keeps them, and its functions */
enum { K_DISPLAYS = 0x7E460, K_TYPE = 0x7E14C, K_UUID = 0x7E39C, K_FPS = 0x82050, K_WIDE = 0x82038, K_HIGH = 0x82020, K_WIDTH = 0x8200C, K_HEIGHT = 0x81FF4,
  K_FEATURES = 0x7EC34, K_STREAMS = 0x7E8F8, K_ID = 0x7FC48, K_PORT = 0x81A98, K_EXTENDED = 0x7F5CC, K_VEHICLE = 0x7F410, K_FORCE_KEY = 0x811AC, K_PARAMS = 0x7F38C, K_URL = 0x80BFC };
enum { DICT_NEW = 0x1CA60, DICT_KEYS = 0x82E90, DICT_VALUES = 0x82EA8, DICT_GET = 0x1CAD4, DICT_SET = 0x1CAF8, DICT_TYPE = 0x1CA5C, DICT_TYPED = 0x26160, DICT_NUMBER = 0x26118, DICT_SET_NUMBER = 0x2762C,
  LIST_NEW = 0x1C6D0, LIST_VALUES = 0x82E68, LIST_ADD = 0x1C768, LIST_COUNT = 0x1C720, LIST_TYPE = 0x1C614, LIST_TYPED = 0x25D54, TEXT_NEW = 0x1CCA4, RELEASE = 0x1C5E4,
  ADD_STREAM = 0xBEF0, LISTEN = 0x543E4, KEY_OLD = 0x18580, KEY_NEW = 0xC248, AES_BEGIN = 0x2ADD0, AES_RUN = 0x2A864, AES_END = 0x2AA70,
  CHACHA_BEGIN = 0x2C264, CHACHA_ALSO = 0x2C878, CHACHA_RUN = 0x2C920, CHACHA_END = 0x2CAF0, SEND_COMMAND = 0xE470 };
enum { S_SETUP = 0x48, S_FAMILY = 0x94, S_KEY = 0x11C, S_PAIRED = 0x310 };      /* of a session: the function called before the answer; the network's kind; its keys */
enum { NO_SOCKET = -1, MAP_STREAM = 111, OP_PICTURE = 0, OP_SETTINGS = 1, UTF8 = 0x08000100 };
#define FIONBIO 0x8004667Eu

/* Where the library calls: r0 to r11 and lr are kept, the C function gets them and says where to go on. 0: back, with r0 as it has set it. */
#define HOOK(name, does) \
  __attribute__((naked, section(".text$in_m"), used)) void name(void) { \
    __asm__("push {r0-r11, lr}\n mov r4, sp\n bic r5, r4, #7\n mov sp, r5\n mov r1, r4\n mov r0, r12\n bl " #does "\n mov sp, r4\n mov r12, r0\n cbz r0, 1f\n pop {r0-r11, lr}\n bx r12\n 1: pop {r0-r11, pc}\n"); }

__attribute__((naked, section(".text$in_a"), used)) void inside_begin(void) { __asm__("bx lr\n"); }      /* the linker sorts by what is behind the $ */
__attribute__((naked, section(".text$in_z"), used)) void inside_end(void) { __asm__("bx lr\n"); }

HERE static u32 dictionary(inside *p) { return FN(f4, LIB(DICT_NEW))(0, 0, LIB(DICT_KEYS), LIB(DICT_VALUES)); }
HERE static u32 text(inside *p, const char *s) { return FN(f3, LIB(TEXT_NEW))(0, (u32)s, UTF8); }
HERE static void drop(inside *p, u32 thing) { if (thing) FN(f1, LIB(RELEASE))(thing); }
HERE static void number(inside *p, u32 dict, u32 key, u32 v) { FN(f4, LIB(DICT_SET_NUMBER))(dict, LIB(key), v, 0); }
HERE static void word(inside *p, u32 dict, u32 key, const char *s)
{
  u32 t = text(p, s);
  if (t) FN(f3, LIB(DICT_SET))(dict, key, t);
  drop(p, t);
}
HERE static void number_as(inside *p, u32 dict, const char *name, u32 v)      /* under a word that the library does not have */
{
  u32 key = text(p, name);
  if (key) FN(f4, LIB(DICT_SET_NUMBER))(dict, key, v, 0);
  drop(p, key);
}
HERE static void word_as(inside *p, u32 dict, const char *key_name, const char *val)  /* string value under a text key from inside */
{
  u32 key = text(p, key_name);
  if (key) word(p, dict, key, val);
  drop(p, key);
}
HERE static void bool_true_as(inside *p, u32 dict, const char *name)      /* CFBooleanTrue via DipoClient.dll's own slot 0xA1630 (verified in 0x10148: ldr r3,[0xA1630]; ldr r2,[r3]; bl DICT_SET) */
{
  u32 key = text(p, name);
  if (key) FN(f3, LIB(DICT_SET))(dict, key, MEM(LIB(0xA1630)));
  drop(p, key);
}
HERE static u32 area(inside *p, u32 x, u32 y, u32 w, u32 h)
{
  u32 d = dictionary(p);
  if (d) { number_as(p, d, p->key_x, x); number_as(p, d, p->key_y, y); number(p, d, K_WIDTH, w); number(p, d, K_HEIGHT, h); }
  return d;
}
/* The iPhone puts the turn card and the middle of the map into the safe area; the map itself fills the whole picture. One that is as wide as the
 * picture has room for a column at the side, and the map's middle moves away from it. */
HERE static int areas(inside *p, u32 screen)
{
  u32 whole = area(p, 0, 0, p->width, p->height), safe = area(p, p->safe[0], p->safe[1], p->safe[2], p->safe[3]);
  u32 list = FN(f3, LIB(LIST_NEW))(0, 0, LIB(LIST_VALUES)), key = text(p, p->areas), key_safe = text(p, p->key_safe);
  int ok = whole && safe && list && key && key_safe;
  if (ok) {                                            /* all or nothing: with half of it an iPhone does not stay */
    FN(f3, LIB(DICT_SET))(whole, key_safe, safe); FN(f2, LIB(LIST_ADD))(list, whole); FN(f3, LIB(DICT_SET))(screen, key, list);
    number_as(p, screen, p->key_first, 0);
  }
  drop(p, key_safe); drop(p, key); drop(p, list); drop(p, safe); drop(p, whole);
  return ok;
}
HERE static void features(inside *p, u32 dict, u32 key)      /* the list ["altScreen", "viewAreas"] under that key, unless there is something already */
{
  if (!key || FN(f2, LIB(DICT_GET))(dict, key)) return;
  u32 list = FN(f3, LIB(LIST_NEW))(0, 0, LIB(LIST_VALUES)), t = text(p, p->alt), t2 = text(p, p->areas);
  if (list && t && t2) { FN(f2, LIB(LIST_ADD))(list, t); FN(f2, LIB(LIST_ADD))(list, t2); FN(f3, LIB(DICT_SET))(dict, key, list); }
  drop(p, t2); drop(p, t); drop(p, list);
}
HERE static u32 a_list(inside *p, u32 dict, u32 key)
{
  int e = 0;
  u32 list = dict ? FN(f4, LIB(DICT_TYPED))(dict, LIB(key), FN(u32 (*)(void), LIB(LIST_TYPE))(), (u32)&e) : 0;
  return e ? 0 : list;
}

/* ---- two fingers ---- */
#define SYNC() __asm__ volatile("dmb ish" ::: "memory")
HERE static u32 own_screen(inside *p, u32 data)          /* 1: this is the library's own description */
{
  if (!data || FN(f1, LIB(p->at.data_bytes))(data) != p->at.own_bytes) return 0;
  const volatile u8 *is = (const volatile u8 *)FN(f1, LIB(p->at.data_at))(data), *own = (const volatile u8 *)LIB(p->at.own);
  for (u32 i = 0; i < p->at.own_bytes; i++) if (is[i] != own[i]) return 0;
  return 1;
}
HERE static u32 describe(inside *p, u32 answer)          /* 1: the answer has our description now */
{
  int e = 0;
  u32 list = FN(f4, LIB(p->at.dict_typed))(answer, LIB(p->at.hid), FN(u32 (*)(void), LIB(p->at.list_type))(), (u32)&e);
  u32 n = e || !list ? 0 : FN(f1, LIB(p->at.list_count))(list);
  for (u32 i = 0; i < n; i++) {
    u32 d = FN(f4, LIB(p->at.list_typed))(list, i, FN(u32 (*)(void), LIB(p->at.dict_type))(), (u32)&e);
    if (e || !d || !own_screen(p, FN(f2, LIB(p->at.dict_get))(d, LIB(p->at.screen)))) { e = 0; continue; }
    u32 ours = FN(f3, LIB(p->at.data_new))(0, (u32)p->screen, SCREEN_BYTES), is = 0;
    if (!ours) return 0;
    FN(f3, LIB(p->at.dict_set))(d, LIB(p->at.screen), ours);
    is = FN(f2, LIB(p->at.dict_get))(d, LIB(p->at.screen)) == ours;      /* it says nothing when it has no memory */
    FN(f1, LIB(p->at.release))(ours);
    return is;
  }
  return 0;
}
/* The description and the reports have to fit each other, or no touch works at all. The library ties its touch screen to the session before it answers /info: only if
 * it is as expected, for a session that we have seen from its beginning, anything is changed. The list in the answer is made anew for each. */
HERE static void two_fingers(inside *p, const u32 *r)
{
  const u32 *kept = r + 13 + p->at.stack;              /* what the function between has kept of the one that puts the answer together: r4 and on. That has the answer in r5 */
  if (r[1] != LIB(p->at.asked) || kept[p->at.from] != LIB(p->at.asks)) return;
  if (!p->client_session) { p->missed = MISSED_SESSION; return; }
  if (p->at.conn && kept[p->at.back] != LIB(p->at.answers)) { p->missed = MISSED_CALLER; return; }
  if ((p->at.conn ? MEM(kept[p->at.conn] + 8) : kept[4]) != p->client_session) { p->missed = MISSED_OTHER; return; }
  u32 client = MEM(LIB(p->at.client)), screen = client ? MEM(client + p->at.touch) : 0, ours = (u32)p->thunk[HOOK_REPORT];
  if (!screen) { p->missed = MISSED_SCREEN; return; }
  if (MEM(screen + p->at.context) != p->client_session) { p->missed = MISSED_TIE; return; }      /* this answer has no touch screen yet */
  if (p->fingers == TOLD_OWN || p->fingers == TOLD_ONE) return;      /* what an iPhone has heard stays so until it connects anew */
  if (!p->pinch && p->fingers != TOLD_TWO) { p->fingers = TOLD_OWN; return; }
  p->fingers = (MEM(screen + p->at.report) == LIB(p->at.event) || MEM(screen + p->at.report) == ours) && describe(p, kept[1]) ? TOLD_TWO : TOLD_ONE;
  SYNC();
  if (MEM(screen + p->at.report) == LIB(p->at.event)) MEM(screen + p->at.report) = ours;      /* also for one finger: then only the slide is looked for */
}

typedef struct { u32 finger, time, down, x, y; } touch;
enum { T_PASSED = 0x100, T_FIRST = 0x108, T_END = 0x10C, KEPT_BYTES = 64 * sizeof(touch), LOOKED_AT = 4, OLD_MS = 150 };
/* The newest that DiPO.exe keeps of the second finger. It is at work on the list on another thread: it puts a touch behind the last, and moves the end after that. Once there are 60 it moves all of
 * them by one first, so what we copy may be the one before; never anything else. */
HERE static int second_now(inside *p, touch *is)
{
  u32 input = MEM(p->input), thread = input ? MEM(input + 8) : 0;
  if (!thread) return 0;
  u32 first = MEM(thread + T_FIRST), end = MEM(thread + T_END), n = end - first, passed = MEM(thread + T_PASSED);
  if (!first || n < sizeof(touch) || n > KEPT_BYTES) return 0;
  for (u32 i = 0; i < LOOKED_AT && n >= sizeof(touch); i++, n -= sizeof(touch)) {
    end -= sizeof(touch);
    is->finger = MEM(end); is->time = MEM(end + 4); is->down = MEM(end + 8) & 0xFF; is->x = MEM(end + 12); is->y = MEM(end + 16);
    if (is->finger == passed || (p->second && is->finger != p->second)) continue;      /* a third one is not for the iPhone */
    return is->down && (u16)(FN(u32 (*)(void), p->does[DO_TICKS])() - is->time) < OLD_MS;      /* while the first one is there, both are kept with every step of the clock: an old one is not there any more */
  }
  return 0;
}
HERE static u32 scale_of(u32 size)                     /* 32767 / size, times 65536 */
{
  u32 left = 32767u << 16, q = 0;
  for (int i = 31; size && i >= 0; i--) if (left >> i >= size) { left -= size << i; q |= 1u << i; }
  return q;
}
HERE static int far(int d) { return d < 0 ? -d : d; }
enum { SLIDE = 110, SLIDE_MS = 1200 };                 /* 110 dots are 2 cm */
HERE static int slid(inside *p, int x, int y, const touch *t)      /* both came to the same side, about as far, and not much up or down */
{
  int ax = x - (int)p->began_at[0], ay = y - (int)p->began_at[1], bx = (int)(t->x - p->began_at[2]), by = (int)(t->y - p->began_at[3]), both = far(ax) + far(bx);
  return far(ax) >= SLIDE && far(bx) >= SLIDE && (ax ^ bx) >= 0 && 2 * (far(ay) + far(by)) <= both && 4 * far(ax - bx) <= both;
}
HERE static void put(u8 *to, u32 number, u32 down, u32 x, u32 y) { to[0] = (u8)number; to[1] = (u8)down; to[2] = (u8)x; to[3] = (u8)(x >> 8); to[4] = (u8)y; to[5] = (u8)(y >> 8); }

/* deviceEvent(screen, 2: a report, how it went, report, bytes, session), on the library's thread for its touch screen */
HERE u32 inside_on_report(inside *p, u32 *r)
{
  enum { REPORT = 2 };
  const u8 *from = (const u8 *)r[3];
  if (r[1] != REPORT || r[2] || r[13] != ONE_BYTES || r[14] != p->client_session) return LIB(p->at.event);
  u32 down = from[0] & 1, x = from[1] | (u32)from[2] << 8, y = from[3] | (u32)from[4] << 8, there = 0;
  if (!down) p->second = p->over = 0;                  /* the second one ends with the first: DiPO.exe passes nothing on after that */
  else if (!p->over) {
    touch t;
    there = (u32)second_now(p, &t);
    if (!there) p->second = 0;
    else {
      u32 input = MEM(p->input), size = MEM(MEM(LIB(p->at.client)) + p->at.settings) + 0x60;
      for (int i = 0; i < 2; i++) if (MEM(size + 4 * i) != p->size[i]) { p->size[i] = MEM(size + 4 * i); p->scale[i] = scale_of(p->size[i]); }
      t.x -= MEM(input + 0xC); t.y -= MEM(input + 0x10);
      if (t.x > p->size[0] || t.y > p->size[1] || p->size[0] > 4096 || p->size[1] > 4096) there = 0;
      else {
        int at_x = (int)(x * p->size[0] >> 15), at_y = (int)(y * p->size[1] >> 15);
        u32 now = FN(u32 (*)(void), p->does[DO_TICKS])();
        if (!p->second) { p->second = t.finger; p->since = now; p->began_at[0] = (u32)at_x; p->began_at[1] = (u32)at_y; p->began_at[2] = t.x; p->began_at[3] = t.y; }
        p->last[0] = t.x * p->scale[0] >> 16; p->last[1] = t.y * p->scale[1] >> 16;
        if (now - p->since < SLIDE_MS && slid(p, at_x, at_y, &t)) {
          p->over = 1; p->slides++;
          if (p->by_car && MEM(p->client_session + p->at.s_ui) == LIB(p->at.ui)) FN(f3, LIB(p->at.ui))(p->client_session, 0, MEM(LIB(p->at.client)));
        }
      }
    }
  }
  if (p->over) down = there = 0;
  if (p->fingers == TOLD_TWO) {
    put(p->report, 0, down, x, y); put(p->report + FINGER_BYTES, 1, there, p->last[0], p->last[1]);      /* one that is up is where it was last */
    r[13] = TWO_BYTES;
  } else { p->report[0] = (u8)down; for (int i = 1; i < ONE_BYTES; i++) p->report[i] = from[i]; }
  r[3] = (u32)p->report;
  return LIB(p->at.event);
}

/* copyProperty(server, name, qualifier, error, ours): asked for "vehicleInformation", the last thing for /info. The answer so far is in the
 * caller's caller's r5, which the function between has kept at its stack's start. */
HERE static void ensure_key_worker(inside *p);

HERE u32 inside_on_info(inside *p, u32 *r)
{
  u32 go_on = LIB(p->at.copy), *kept = r + 13 + 0x58 / 4;
  ensure_key_worker(p);
  two_fingers(p, r);
  if (!p->on || r[1] != LIB(K_VEHICLE) || kept[8] != LIB(0x7594)) return go_on;
  u32 answer = kept[1], screens = a_list(p, answer, K_DISPLAYS), d = screens ? dictionary(p) : 0;
  if (!d) { p->error = 1; return go_on; }
  number(p, d, K_FEATURES, 0); number(p, d, K_FPS, p->fps);
  number(p, d, K_WIDTH, p->width); number(p, d, K_HEIGHT, p->height); number(p, d, K_WIDE, p->wide_mm); number(p, d, K_HIGH, p->high_mm);
  word(p, d, LIB(K_UUID), p->id);
  number_as(p, d, p->k_type, MAP_STREAM); word_as(p, d, p->k_uid, p->id); word_as(p, d, p->k_name, p->v_name);
  {                                                                        /* properties = ["Instrument Cluster"] (no showsInstruments) */
    u32 pk = text(p, p->k_props), pl = FN(f3, LIB(LIST_NEW))(0, 0, LIB(LIST_VALUES)), pt = text(p, p->v_name);
    if (pk && pl && pt) { FN(f2, LIB(LIST_ADD))(pl, pt); FN(f3, LIB(DICT_SET))(d, pk, pl); }
    drop(p, pt); drop(p, pl); drop(p, pk);
  }
  if (areas(p, d)) {                                                       /* viewAreas + initialViewArea=0, plus matching cluster keys */
    u32 ka = text(p, p->k_adj), adj = FN(f3, LIB(LIST_NEW))(0, 0, LIB(LIST_VALUES));
    if (ka && adj) FN(f3, LIB(DICT_SET))(d, ka, adj);
    drop(p, adj); drop(p, ka);
    number_as(p, d, p->k_corner, 0); number_as(p, d, p->k_limui, 0);
    u32 kl = text(p, p->k_limels), le = FN(f3, LIB(LIST_NEW))(0, 0, LIB(LIST_VALUES));
    if (kl && le) FN(f3, LIB(DICT_SET))(d, kl, le);
    drop(p, le); drop(p, kl);
    number_as(p, d, p->k_uiam, 0); number_as(p, d, p->k_uias, 0); number_as(p, d, p->k_mapam, 0); number_as(p, d, p->k_mapas, 0);
    word_as(p, d, p->key_url, p->url);      /* WQ: /info initialURL = same URL showUI sends, so pre-stream scene has showETA=yes instead of bare altScreenURLs (key_url="initialURL" from map.c) */
    if (p->at.own_bytes == 71) bool_true_as(p, d, p->k_night);      /* IHU 3.2 (SUM_32) DipoClient.dll: native dark cluster card, map stays auto day/night */
    FN(f2, LIB(LIST_ADD))(screens, d);
  } else p->error = 1;
  drop(p, d);
  features(p, answer, LIB(K_EXTENDED));
  p->infos++;
  return go_on;
}

/* Play/Pause (type == 2) on DiPO's own UserInput::notifyKeyEvent (VA 0x37828); Next (0), Previous (1), Siri (5) and all other
 * keys run stock UserInput untouched via key_orig. WU drops WT's 600ms Tap / zero-gap synthetic pair and uses U10's event-driven
 * Presses rule mapped to DiPO's 0=down, 1=held, 2=up (U10 media_keys.h accept: ignore repeat; act once when !wasHeld):
 * a real down passes to stock (real state=1) and arms key_held; its matching real up passes to stock (real state=0) after the
 * finger's real press duration, so down and up are never queued back-to-back with 0 ms gap into DipoClient's async HID queue
 * (0x72F44 enqueues via 0x44b80/0x29648 and returns before the worker sends). A lone up with no down (U10: Sensus sometimes
 * delivers only the release) emits one complete native button-4 pair with an explicit 40 ms gap and swallows the bare release;
 * if DipoClient's own gates (+0x68==2, +4, +0x34) are not met it falls back to stock instead of swallowing. key_held also resets
 * on session creation and if a down went unreleased for over 10 s. */
enum { KP_TYPE_EV = 0x10, KP_PRESS_EV = 0x14, KP_TYPE_PP = 2, KP_HOLD_MAX_MS = 10000, KP_GAP_MS = 40, KP_SEND_RVA = 0x72F44, KP_BUTTON = 4 };

HERE static int key_can_send(u32 client)
{
  return client && MEM(client + 0x68) == 2 && MEM(client + 4) && MEM(client + 0x34);
}

HERE static int key_send_once(inside *p, u32 client, u32 state)
{
  u32 tries = state ? 5u : 20u;                        /* retry up hard so a synthesized down is never left without an up */
  for (u32 i = 0; i < tries; i++) {
    if (FN(u32 (*)(u32, u32, u32), LIB(KP_SEND_RVA))(client, KP_BUTTON, state) == 0) return 1;
    if (i + 1 < tries) FN(f1, p->does[DO_SLEEP])(10);
  }
  return 0;
}

/* WV: FDB media keys on UserInput::notifyKeyEvent (0x37828) always run stock key_orig (Next/Prev/Siri untouched, and
 * Play/Pause on FDB is 100% stock too, like WH/V75). We only observe FDB Play/Pause downs for cross-path de-dup and make
 * sure the DiPO-resident worker thread is running. That worker handles the Qt KeyEvent route (0x01000080/85/86), which
 * Sensus uses after HMI hands sound to the app (qwindows.dll QVICIFUserInterfaceEventCallback -> ViewShell::eventFilter). */
HERE static void ensure_key_worker(inside *p)
{
  if (p->key_worker_thread || !p->key_worker_addr) return;
  u32 h = FN(f6, p->does[DO_THREAD])(0, 16384, p->key_worker_addr, (u32)p, 0, 0);
  if (h) p->key_worker_thread = h;
}

HERE static void send_qt_play_pause(inside *p)
{
  u32 this_obj = MEM(0xD03AC);                      /* DiPO.exe global UserInput* (0x1ef38 LDR pool at 0x1ef60 = 0xd03ac, 0x1ef3c ldr r0,[r3]) */
  if (!this_obj) this_obj = p->key_ui_this;
  u32 client = this_obj ? MEM(this_obj + 4) : 0;    /* UserInput+4 is client (stock 0x379c8..0x379d0 loads [this+4] into r0 for 0x72F44) */
  if (!key_can_send(client)) { p->key_qt_dropped++; return; }
  u32 now = FN(u32 (*)(void), p->does[DO_TICKS])();
  if (p->key_fdb_ms && now - p->key_fdb_ms < 300u) { p->key_qt_dropped++; return; }          /* same press already went out via FDB */
  if (p->key_qt_last_ms && now - p->key_qt_last_ms < 120u) { p->key_qt_dropped++; return; }  /* never double-toggle on close repeats */
  if (key_send_once(p, client, 1)) {                /* button=4 in DiPO's own descriptor is 0xCD Play/Pause (0x7c974 verified) */
    FN(f1, p->does[DO_SLEEP])(KP_GAP_MS);           /* 40 ms real spacing between down and up in DipoClient's async queue */
    if (key_send_once(p, client, 0)) {
      p->key_qt_fires++;
      p->key_qt_last_ms = FN(u32 (*)(void), p->does[DO_TICKS])();
      return;
    }
    p->key_last_ret = 0xEE;
  }
  p->key_qt_dropped++;
}

HERE u32 inside_key_worker(inside *p)
{
  u32 seen = p->key_qt_seq;
  for (;;) {
    FN(f1, p->does[DO_SLEEP])(5);                   /* 5 ms poll, independent of 111 map stream lifetime */
    u32 req = p->key_qt_seq;
    if (req == seen) continue;
    seen = req;
    p->key_qt_done = req;
    send_qt_play_pause(p);
  }
  return 0;
}

HERE u32 inside_on_key(inside *p, u32 *r)
{
  ensure_key_worker(p);
  u32 ev = r[1];
  if (ev && r[0] && MEM(ev + KP_TYPE_EV) == KP_TYPE_PP) {
    u32 press = MEM(ev + KP_PRESS_EV);
    if (press == 0) {
      p->key_fdb_ms = FN(u32 (*)(void), p->does[DO_TICKS])();
      p->key_seen++;
    }
    p->key_ui_this = r[0];
  }
  p->key_passed++;
  return (u32)p->key_orig;                          /* 100% stock key_orig for every FDB key */
}
HOOK(inside_key, inside_on_key)

HERE u32 inside_on_session(inside *p, u32 *r)           /* sessionCreated(server, session, ours): the library's client fills in the session's functions */
{
  FN(f4, LIB(p->at.made))(r[0], r[1], r[2], r[3]);
  p->client_session = r[1]; p->fingers = TOLD_NOTHING; p->missed = MISSED_NOTHING; p->second = p->over = 0;
  p->key_held = 0;
  ensure_key_worker(p);                                 /* start DiPO-side Qt Play/Pause worker once per DiPO process */
  if (!p->room) return 0;                              /* there has been no map since DiPO.exe was started */
  if (MEM(r[1] + S_SETUP) == LIB(0x74E2C)) MEM(r[1] + S_SETUP) = (u32)p->thunk[HOOK_SETUP]; else p->error = 2;
  p->sessions++;
  return 0;
}

HERE static int all(inside *p, u8 *to, u32 n)
{
  while (n) {
    int k = (int)FN(f4, p->does[DO_RECV])(p->conn, (u32)to, n, 0);
    if (k <= 0) return 0;
    to += k; n -= (u32)k;
  }
  return 1;
}
HERE static void into_ring(inside *p, u32 at, const u8 *from, u32 n)      /* n: a multiple of 4 */
{
  for (u32 i = 0; i < n; i += 4) *(volatile u32 *)(p->ring + ((at + i) & (INSIDE_RING - 1))) = *(const u32 *)(const void *)(from + i);
}

HERE static int more(inside *p)                         /* waits for the next one, and asks for a whole picture meanwhile when that is wanted, as dipo_command_force_keyframe does */
{
  for (;;) {
    u32 set[2] = { 1, p->conn }, time[2] = { 0, 200000 };
    if (p->key_wanted) {
      u32 d = dictionary(p), params = dictionary(p);   /* which screen is meant is said in "params": beside the type it is not read, and the iPhone sends one of the middle screen */
      p->key_wanted = 0;
      if (d && params) {
        FN(f3, LIB(DICT_SET))(d, LIB(K_TYPE), LIB(K_FORCE_KEY)); word(p, params, LIB(K_UUID), p->id);
        FN(f3, LIB(DICT_SET))(d, LIB(K_PARAMS), params);
        FN(f4, LIB(SEND_COMMAND))(p->session, d, 0, 0);
      }
      drop(p, params); drop(p, d);
    }
    if (FN(f5, p->does[DO_SELECT])(0, (u32)set, 0, 0, (u32)time)) return all(p, p->head, 128);
  }
}

/* what the map is to look like, once more now that it is there: an iPhone may leave out the layout in the first address (mib2q-carplay-rgi does the same) */
HERE static void show(inside *p)
{
  u32 d = dictionary(p), params = dictionary(p);
  if (d && params) {
    word(p, d, LIB(K_TYPE), p->show); word(p, params, LIB(K_UUID), p->id); word(p, params, LIB(K_URL), p->url);
    FN(f3, LIB(DICT_SET))(d, LIB(K_PARAMS), params);
    FN(f4, LIB(SEND_COMMAND))(p->session, d, 0, 0);
  }
  drop(p, params); drop(p, d);
  if (p->at.own_bytes == 71) {                                         /* WH: keep native turn card dark (deep navy/black-blue), addressed to cluster uuid only; main screen untouched */
    u32 dn = dictionary(p), pn = dictionary(p);
    if (dn && pn) {
      word(p, dn, LIB(K_TYPE), p->u_night); word(p, pn, LIB(K_UUID), p->id);
      u32 kn = text(p, p->k_night);
      if (kn) FN(f3, LIB(DICT_SET))(pn, kn, MEM(LIB(0xA1630)));
      drop(p, kn);
      FN(f3, LIB(DICT_SET))(dn, LIB(K_PARAMS), pn);
      FN(f4, LIB(SEND_COMMAND))(p->session, dn, 0, 0);
    }
    drop(p, pn); drop(p, dn);
  }
}
/* Switch the view area of this instrument screen as well (the way the cluster plugin does next to showUI). */
HERE static void update_area(inside *p)
{
  u32 d = dictionary(p), params = dictionary(p), adj = FN(f3, LIB(LIST_NEW))(0, 0, LIB(LIST_VALUES));
  if (d && params) {
    u32 ka = text(p, p->k_adj);
    word(p, d, LIB(K_TYPE), p->u_update); word(p, params, LIB(K_UUID), p->id);
    number_as(p, params, p->k_vidx, 0); number_as(p, params, p->k_anim, 0);
    if (ka && adj) FN(f3, LIB(DICT_SET))(params, ka, adj);
    drop(p, ka);
    FN(f3, LIB(DICT_SET))(d, LIB(K_PARAMS), params);
    FN(f4, LIB(SEND_COMMAND))(p->session, d, 0, 0);
  }
  drop(p, adj); drop(p, params); drop(p, d);
}

/* the stream: 128 bytes with the length, the kind at 4, then the data. Only pictures are encrypted. */
HERE u32 inside_reader(inside *p)
{
  u32 no = 0, ui_sent_cnt = 0, last_ui_ms = 0;
  FN(f3, p->does[DO_IOCTL])(p->listener, FIONBIO, (u32)&no);      /* the library makes it one that does not wait */
  p->conn = FN(f3, p->does[DO_ACCEPT])(p->listener, 0, 0);
  FN(f1, p->does[DO_CLOSESOCKET])(p->listener);
  p->listener = (u32)NO_SOCKET;
  if (p->conn == (u32)NO_SOCKET) return 0;             /* it never came, so it has not ended either */
  FN(f3, p->does[DO_IOCTL])(p->conn, FIONBIO, (u32)&no);
  p->start = p->put;
  p->came++;
  while (more(p)) {
    u32 n = *(u32 *)(void *)p->head, kind = p->head[4], head[2];
    if (n > INSIDE_ROOM - 4 || !all(p, p->room, n)) break;
    if (kind == OP_PICTURE && p->sealed == 2) {        /* ChaCha20-Poly1305: a number for each picture, the 128 bytes are signed too, 16 bytes of signature behind */
      int e = 0;
      if (n < 16) break;
      n -= 16;
      FN(f3, LIB(CHACHA_BEGIN))((u32)p->chacha, (u32)p->key, (u32)p->nonce);
      FN(f3, LIB(CHACHA_ALSO))((u32)p->chacha, (u32)p->head, 128);
      u32 done = FN(f4, LIB(CHACHA_RUN))((u32)p->chacha, (u32)p->room, n, (u32)p->room);
      done += FN(f4, LIB(CHACHA_END))((u32)p->chacha, (u32)p->room + done, (u32)p->room + n, (u32)&e);
      if (e || done != n) { p->bad++; p->error = 0x100; break; }
      for (int i = 0; i < 8 && !++p->nonce[i]; i++) ;
    } else if (kind == OP_PICTURE && p->sealed == 1 && FN(f4, LIB(AES_RUN))((u32)p->aes, (u32)p->room, n, (u32)p->room)) { p->bad++; break; }
    if (kind == OP_SETTINGS && n <= INSIDE_SETTINGS) {
      p->settings_bytes = 0;
      for (u32 i = 0; i < n; i++) p->settings[i] = p->room[i];
      __sync_synchronize();
      p->settings_bytes = n;
    }
    if (kind == OP_PICTURE) {
      u32 now_ms = FN(u32 (*)(void), p->does[DO_TICKS])();
      /* First map frame on stream 111: ask for the /map scene and its safe area, then at most two gentle
       * re-asserts (1.2 s apart) so an initial AMap card or empty suggestUI cannot leave the cluster in card mode.
       * After 3 sends we stop completely so overview/zoom taps from the car or phone are never overridden. */
      if (!ui_sent_cnt || (ui_sent_cnt < 3 && now_ms - last_ui_ms >= 1200)) {
        show(p); update_area(p); last_ui_ms = now_ms; ui_sent_cnt++;
      }
    }
    if (kind == OP_PICTURE || kind == OP_SETTINGS) {
      u32 at = p->put, whole = (n + 3) & ~3u;
      head[0] = n; head[1] = kind;
      into_ring(p, at, (const u8 *)head, 8); into_ring(p, at + 8, p->room, whole);
      __sync_synchronize();
      p->put = at + 8 + whole;
    }
  }
  FN(f1, p->does[DO_CLOSESOCKET])(p->conn);
  p->conn = (u32)NO_SOCKET;
  p->ended++;
  return 0;
}

HERE static int still_reading(inside *p)               /* the reader before this one: its sockets are closed, so it ends */
{
  if (!p->thread) return 0;
  if (p->listener != (u32)NO_SOCKET) FN(f1, p->does[DO_CLOSESOCKET])(p->listener);
  if (p->conn != (u32)NO_SOCKET) FN(f1, p->does[DO_CLOSESOCKET])(p->conn);
  if (FN(f2, p->does[DO_WAIT])(p->thread, 2000)) return 1;
  FN(f1, p->does[DO_CLOSE])(p->thread);
  p->thread = 0;
  return 0;
}

HERE static u32 open_stream(inside *p, u32 session, u32 stream)      /* gives 0, or where it failed */
{
  int e = 0;
  u32 port = 0;
  u64 id = FN(g3, LIB(DICT_NUMBER))(stream, LIB(K_ID), (u32)&e);
  if (e || !id) return 3;
  if (still_reading(p)) return 4;
  if (p->sealed == 1) FN(f1, LIB(AES_END))((u32)p->aes);
  p->sealed = 0;
  if (MEM(session + S_PAIRED)) {
    for (int i = 0; i < 8; i++) p->nonce[i] = 0;
    if (FN(f7, LIB(KEY_NEW))(session, (u32)id, (u32)(id >> 32), 0, 0, 32, (u32)p->key)) return 5;
    p->sealed = 2;
  } else {
    FN(f6, LIB(KEY_OLD))(session + S_KEY, 16, (u32)id, (u32)(id >> 32), (u32)p->key, (u32)p->iv);
    if (FN(f3, LIB(AES_BEGIN))((u32)p->aes, (u32)p->key, (u32)p->iv)) return 6;
    p->sealed = 1;
  }
  p->conn = p->listener = (u32)NO_SOCKET;
  p->session = session;
  if (FN(f7, LIB(LISTEN))(*(volatile u16 *)(session + S_FAMILY), 1, 6, 0, (u32)&port, (u32)(-176 * 1024), (u32)&p->listener)) return 7;
  p->thread = FN(f6, p->does[DO_THREAD])(0, 32768, p->reader, (u32)p, 0, 0);
  if (!p->thread) { FN(f1, p->does[DO_CLOSESOCKET])(p->listener); p->listener = (u32)NO_SOCKET; return 8; }
  p->port = port;
  return 0;
}

/* The function called before a SETUP is answered: the request is in the caller's r9. The answer is where its own caller wants it: a pointer to
 * that place was its third argument, sp + 0x10 there. */
HERE u32 inside_on_setup(inside *p, u32 *r)
{
  u32 go_on = LIB(0x74E2C), *kept = r + 13 + 0x8C / 4, *above = kept + 9;
  if (r[12] != LIB(0x1622C) || kept[8] != LIB(0x8080)) { p->error = 9; return go_on; }
  u32 request = r[9], answer = above[0x10 / 4], streams = a_list(p, request, K_STREAMS);
  p->setups++;
  if (!p->on || !answer) return go_on;
  if (!streams) {
    u32 key = text(p, p->key_features);
    features(p, answer, key);
    drop(p, key);
    return go_on;
  }
  u32 n = FN(f1, LIB(LIST_COUNT))(streams);
  for (u32 i = 0; i < n; i++) {
    int e = 0;
    u32 stream = FN(f4, LIB(LIST_TYPED))(streams, i, FN(u32 (*)(void), LIB(DICT_TYPE))(), (u32)&e);
    if (e || !stream || (u32)FN(g3, LIB(DICT_NUMBER))(stream, LIB(K_TYPE), (u32)&e) != MAP_STREAM) continue;
    p->asked++;
    u32 bad = open_stream(p, r[0], stream);
    if (bad) { p->error = bad; continue; }
    u32 d = dictionary(p);
    if (!d) continue;
    number(p, d, K_TYPE, MAP_STREAM); number(p, d, K_PORT, p->port);
    FN(f2, LIB(ADD_STREAM))(answer, d);
    drop(p, d);
  }
  return go_on;
}

HOOK(inside_info, inside_on_info)
HOOK(inside_session, inside_on_session)
HOOK(inside_setup, inside_on_setup)
HOOK(inside_report, inside_on_report)
