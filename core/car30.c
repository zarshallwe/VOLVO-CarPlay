/* car30.c - how DiPO.exe of an IHU 3.0 differs from that of a 3.2, where it is more than a place or a number (those are in BUILDS, carplay.c).
 * What is told to iPhones, and that the car has to let go of the screen once, was found by kaamo5 (Lysview, https://github.com/kaamo5/lysviewv2.0). */
#include "car.h"

enum { TERMS = 8 };                                    /* offset in what `screen` leads to: how the car has the screen now, see let_go() */
enum { TAKEN = 1, GIVEN_UP };                          /* the first word there: what the car did last. GIVEN_UP: at the word "CarPlay", if the screen was its own or lent */
enum { PHONE_SAYS = 0xC9134, IT_HAS = 1 };             /* what the phone last said of who has the screen */
enum { LIST = 0x1E8E8 };                               /* how far behind what LIBRARY_30 leads to the list in told_first() is */

/* A 3.0's DipoClient.dll makes a new object for each connection and adds it to a list, but tells every iPhone what is in the first one. The client
 * only has the newest, and none while no iPhone is there. The list: 0x56, 1, ...; +0x1C: how many; +0x20 -> they. */
static u32 told_first(u32 client)
{
  enum { KIND = 0x156, COUNT = 7, ITEMS = 8, WORDS };
  static int said_so;
  u32 list, head[WORDS], code = word(LIBRARY_30);
  if (code && peek(code + LIST, &list, 4)) {
    if (!list) return 0;
    if (peek(list, head, sizeof head) && (head[0] & 0xFFFF) == KIND) return head[COUNT] ? word(head[ITEMS]) : 0;
  }
  if (!said_so) { said_so = 1; LOGE("[car] the list of what iPhones are told cannot be read (%x, error %u): the size may be wrong after the iPhone was unplugged", code, GetLastError()); }
  return client ? word(client + build->told) : 0;
}

/* What the menu says right before we do is noted down first, and ours then wipes it out. If it was the camera, nobody would know any more that it is on:
 * so the menu's word is put back once ours has been taken in. Ours also took the screen from the camera. That is put back too: while the screen is noted as
 * lent, the phone's answer does not bring up the unit's own CarPlay page. */
static void menu_was_first(u32 ours, u32 menu)
{
  enum { LATE_MS = 1000 };
  if (menu_was_last()) return;                         /* it came after ours: nothing is wiped out */
  for (u32 t = GetTickCount(); GetTickCount() - t < LATE_MS; Sleep(5)) {
    if (word(build->status) != ours) continue;
    LOG("[car] the menu's %u is put back", menu);
    if (menu <= SAID_CALL && word(is.screen + 0x1C) == OWNER_CAR) poke_word(is.screen + 0x1C, OWNER_LENT);
    poke_word(build->status, menu);
    return;
  }
}

/* A 3.0 tells each new iPhone that the car has the screen and that it may never take it. Only when the car takes the screen back from the unit's
 * own CarPlay does it say "you may, if the user wants it". Until then the phone answers our question with "the car has the screen". So the car is
 * made to take the screen back once before we ask. DiPO.exe says "never" again for each session, and an iPhone that connects once more (rejoin30.c) begins several
 * within some seconds. So it is looked at afterwards, and done again if need be. */
enum { LET_NOT, LET_ASK, LET_TAKEN };                  /* it failed, and the phone would refuse; it may be asked; it has taken the screen by itself */

/* From the moment in which the phone may take the screen, it can do so by itself, before it is asked. If the car is noted as the owner then, DiPO.exe has the menu switch to the car's
 * own CarPlay page, and that ends this app. It is the same after the phone has said no: that makes the car the owner, and a yes can be right behind it. Both were seen in a car by mazzarin (Mjolnir 0.1.26,
 * https://github.com/mazzarin/sensus-apps): 0.3 s after the permission, and 40 ms after the no. But DiPO.exe passes over all that the phone says of the screen while it is noted as lent to the car. So
 * that is noted until the phone has had its time. The camera or a call then finds it noted already, which is right for them; any other word of the menu's makes the car the owner, as ever.
 * 1: the phone has taken it. After this the screen is noted as the phone's, unless the menu has said something. */
static int phone_took_it(u32 no_after)                 /* its answer to the permission must not come after our question either; nothing is known that tells when all has come */
{
  enum { ANSWER_MS = 500 };
  u32 owner = is.screen + 0x1C, from = GetTickCount();
  int had = word(PHONE_SAYS) == IT_HAS, took = 0;
  int kept_off = word(owner) == OWNER_CAR && word(build->status) == said && poke_word(owner, OWNER_LENT);
  if (no_after) LOG("[car] the iPhone says no, %u ms after it was asked: it is asked again", no_after);      /* only now, as each ms counts */
  while (!took && !ending && word(build->status) == said && GetTickCount() - from < ANSWER_MS) {
    Sleep(5);
    took = !had && word(PHONE_SAYS) == IT_HAS;
  }
  if (!kept_off || word(owner) != OWNER_LENT || word(build->status) <= SAID_CALL) return took && word(owner) == OWNER_PHONE;      /* the menu has said something: it is right as it is */
  poke_word(owner, ending || word(build->status) != said ? OWNER_CAR : OWNER_PHONE);
  if (word(build->status) <= SAID_CALL) { poke_word(owner, OWNER_LENT); return 0; }      /* just then */
  return took;
}
static int let_go(u32 no_after)
{
  enum { NEVER = 1000, TIMES = 6 };
  u32 t[5];                                            /* what the car did last, how urgent, and who may do when: take, borrow, end a loan */
  if (is.owner != OWNER_CAR) return LET_ASK;
  int took = no_after ? phone_took_it(no_after) : 0;
  for (int n = 0;; n++) {
    if (ending || word(build->status) != said) return LET_ASK;      /* allow() looks at that */
    if (took) { LOG("[car] the iPhone has taken the screen by itself"); return LET_TAKEN; }
    if (!peek(is.screen + TERMS, t, sizeof t)) return LET_NOT;
    LOG("[car] the car has the screen: %u, %u, taking %u, borrowing %u, ending %u", t[0], t[1], t[2], t[3], t[4]);
    if (t[0] == TAKEN && t[2] != NEVER) return LET_ASK;      /* after a refusal it is not TAKEN */
    if (n == TIMES) { LOG("[car] the phone still may not take it, after %d times: asked all the same", n); return LET_ASK; }
    if (!poke_word(is.screen + 0x1C, OWNER_PHONE)) return LET_NOT;
    if (!car_takes()) {                                /* all as it was, so that nothing happens when it is taken in late */
      if (word(is.screen + 0x1C) == OWNER_PHONE) poke_word(is.screen + 0x1C, OWNER_CAR);
      if (word(build->status) == SAID_CARPLAY) poke_word(build->status, said);
      return LET_NOT;
    }
    took = phone_took_it(0);
  }
}

/* DiPO.exe leaves the screen noted as lent if it had given it up before the camera came, as it does at the word "CarPlay". It notes who has the screen before it
 * notes the word, so another word than the camera's or a call's says that the loan is over. let_go() then has it noted there too. */
static void left_over(void)
{
  if (is.owner == OWNER_LENT && is.status > SAID_CALL && is.status != SAID_CARPLAY) is.owner = OWNER_CAR;
}

static int allow(u32 no_after)
{
  if (word(build->status) != said) return TAKE_AGAIN;  /* what look() saw is older. let_go() writes there, and the camera's word must not be lost */
  int may = let_go(no_after);
  if (ending || word(build->status) != said) {
    if (may != LET_TAKEN && is.owner == OWNER_CAR && word(is.screen + 0x1C) == OWNER_PHONE) poke_word(is.screen + 0x1C, OWNER_CAR);      /* the menu's word is still to come, and is to find it as it was */
    return TAKE_AGAIN;
  }
  if (may != LET_NOT) is.owner = word(is.screen + 0x1C);      /* phone_took_it() has noted it */
  return may == LET_TAKEN ? TAKE_HAS : may ? TAKE_DONE : TAKE_FAILED;
}

static int taken(u32 in)
{
  /* It was noted as the phone's, and our word leaves that. If it is not any more, the camera's came right before ours; or a call's, which is waited for in
   * the same way. The car has it too if the iPhone has just gone or has said no already, and then there may be no camera: nobody would say that it is over. */
  u32 has = word(is.screen + 0x1C);
  if (in == SAID_CARPLAY && (has == OWNER_LENT || (has == OWNER_CAR && word(build->session) >= 3 && word(is.screen + TERMS) == GIVEN_UP))) in = SAID_CAMERA;
  if (in == NOT_TAKEN_IN) return TAKE_FAILED;
  if (in != SAID_CARPLAY) { menu_was_first(SAID_CARPLAY, in); turn_to(WAITING); return TAKE_AGAIN; }      /* the car has the screen */
  poke_word(build->status, said);
  is.status = said;
  return TAKE_DONE;
}

const car car_30 = { "IHU 3.0", &plane_way, 0, 0, 1, told_first, allow, taken, left_over, menu_was_first, &rejoin_30 };
