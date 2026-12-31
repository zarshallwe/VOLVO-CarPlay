/* car.h - what carplay.c and the file of each other kind of unit (car30.c) share: DiPO.exe's memory, the menu's call, and what is different between
 * the kinds. Where a kind differs in what has to be done, that is a function in `car`; where it differs in a number or a place, that is in `places`.
 * So carplay.c never asks which unit it is on. What is at the end is only for having a connected iPhone connect once more (rejoin30.c). */
#pragma once
#include "internal.h"

typedef struct car car;
typedef struct {
  u32 sum;                                             /* of the code */
  u32 status;                                          /* what the menu last said is on the screen, see SAID_ */
  u32 client;                                          /* -> +settings -> the settings, +0x60: width, height, both in mm, features, pictures a second.
                                                        * -> +told -> what each iPhone is told, +0x10: pictures a second, ?, width, height, both in mm */
  u32 session;                                         /* 3, 4: an iPhone is connected with CarPlay */
  u32 ask_kind;                                        /* what to open on the phone; 0: what was open last */
  u32 screen;                                          /* -> +0x1C: whose the screen is, see OWNER_ */
  u32 input;                                           /* -> +8: the touch thread; +0xC: x, y, w, h of the picture; +0x38: touches are wanted */
  u32 ask, ask_not, stream;                            /* bytes: ask the phone for its screen; but do not; a picture stream runs */
  u32 ui;                                              /* where it has the address of DipoClient.dll's dipo_command_request_ui, for map.c. 0: not known, then there is no map for the driver display */
  u32 settings, told;                                  /* see client */
  u32 other;                                           /* how the menu says that something else is on the screen, see SAID_OTHER */
  u32 phone;                                           /* the screen is the phone's from this owner on */
  u32 fps;                                             /* what the iPhone is asked for, if its way does not say it: picture_way.fps */
  const car *kind;
} places;

/* having a connected iPhone connect once more, without the cable. Asked for only where way->under, so that a round costs nothing elsewhere */
enum { DUE_NOT, DUE_NOW, DUE_LOST };
enum { ANSWER_NONE, ANSWER_NO, ANSWER_NEVER };
typedef struct {
  void (*found)(void);                                 /* DiPO.exe is there, and known */
  int (*due)(void);                                    /* after each look(), and right before the phone is asked: DUE_... LOST: the iPhone has no session any more, and has to be unplugged */
  int (*go)(void);                                     /* does it, which takes about ten seconds. Gives carplay_live after it */
  int (*answer)(u32 waited, int comes);                /* OURS and no picture yet: ANSWER_NO: the iPhone has refused, NEVER: it has to be unplugged. comes: a stream has begun */
  void (*closing)(void);                               /* the app ends, before the sizes are put back */
} rejoin_way;

enum { TAKE_FAILED, TAKE_DONE, TAKE_AGAIN, TAKE_HAS };       /* AGAIN: nothing was done, as the menu has said something else since look(). HAS: from allow() only: the phone has taken the screen by itself */
struct car {
  const char *name;
  const picture_way *way;                              /* how its pictures are decoded and shown */
  int words;                                           /* 1: it has been read what is at input + 0x40: see await_word() */
  int guides;                                          /* 1: where it keeps who guides is known, see look() */
  int told_late;                                       /* 1: what iPhones are told may be anything until the first one has connected */
  u32 (*told)(u32 client);                             /* where it has what the next iPhone is told; 0: nowhere yet */
  int (*allow)(u32 no_after);                          /* before the phone is asked: TAKE_... no_after: it has just said no, so many ms after it was asked; 0: it has not. 0: nothing has to be done */
  int (*taken)(u32 in);                                /* after that: TAKE_... in: what wait_status() gave */
  void (*left_over)(void);                             /* at each look: the screen may still be noted as lent when the loan is over. 0: that does not happen */
  void (*wiped)(u32 ours, u32 menu);                   /* our word has come right after the menu's, and will wipe that out. 0: who has the screen tells it all the same */
  const rejoin_way *again;                             /* 0: not known */
};
extern const car car_30;
extern const rejoin_way rejoin_30;
enum { LIBRARY_30 = 0xB810C };                         /* a 3.0's DiPO.exe: its pointer into DipoClient.dll */

enum { SAID_CAMERA, SAID_CALL, SAID_MEDIA, SAID_CARPLAY, SAID_OFF, SAID_POPUP };      /* a 3.0 knows only 0 to 4, and 4 is SAID_OTHER there */
#define SAID_OTHER (build->other)
enum { OWNER_CAR = 0, OWNER_LENT, OWNER_PHONE = 3 };   /* from OWNER_LENT up to places.phone: lent to the car (1 and 2; a 3.0 has 2 for the phone too); 4: the phone's for a while */
enum { IDLE, CONNECTING, WAITING, OURS, LENT };        /* see turn_to() in carplay.c */

/* short names in these files only; for the linker they are longer, as an app may have the same */
#define build car_build
#define is car_now
#define said car_said
#define ending car_ending
#define peek car_peek
#define word car_word
#define poke car_poke
#define poke_word car_poke_word
#define say car_say
#define menu_was_last car_menu_was_last
#define wait_status car_wait_status
#define turn_to car_turn_to
#define look car_look
#define call car_call
#define unheard car_unheard
#define checksum car_checksum
#define set_settings car_set_settings
#define between_sessions car_between_sessions
#define wanted_full car_wanted_full
#define rejoining car_rejoining
extern const places *build;                            /* the one that runs */
extern struct car_state { u32 client, settings, told, screen, input, session, status, owner, stream; } is;      /* as look() has seen it */
extern u32 said;                                       /* what the menu itself said last */
extern volatile int ending;                            /* 1: the app is being closed, 2: all is put back */
int peek(u32 at, void *to, u32 n);
u32 word(u32 at);
int poke(u32 at, const void *from, u32 n);
int poke_word(u32 at, u32 v);
enum { SAY_FAILED, SAY_DONE, SAY_NOT };
enum { NOTED_MS = 500 };                               /* after SAY_NOT: until then DiPO.exe has noted what the menu has just said */
int say(u32 what, int (*before)(void));
int menu_was_last(void);                               /* 1: the last word that was said to DiPO.exe is the menu's and not ours, so it stays */
#define NOT_TAKEN_IN 0xFFFFFFFFu
u32 wait_status(u32 v, u32 from);
int car_takes(void);
void turn_to(int next);
int look(void);                                        /* 0: DiPO.exe is not there any more */
int call(const u32 *words, int n, int (*before)(void), const char *what);      /* the function's number and what it is given; see say() */
int unheard(u32 noted);
int checksum(u32 at, u32 bytes, u32 *sum);
int set_settings(int ours);
void between_sessions(void);                           /* the settings get what the next session is told */
int wanted_full(void);                                 /* the page wants CarPlay in full view */
u32 dipo_number(void);
extern volatile int rejoining;
