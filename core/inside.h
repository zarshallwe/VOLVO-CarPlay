/* inside.h - what inside.c, which runs in the unit's DiPO.exe, and into.c, map.c and pinch.c, which run in the app, have in common */
#pragma once
#include "util.h"

enum { INSIDE_MAGIC = 0x50414D41, INSIDE_ROOM = 512 << 10, INSIDE_RING = 1 << 20, INSIDE_SETTINGS = 512 };      /* the magic is raised with every change of this file or of inside.c */
enum { HOOK_INFO, HOOK_SESSION, HOOK_SETUP, HOOK_REPORT, HOOKS };
enum { DO_THREAD, DO_WAIT, DO_CLOSE, DO_ACCEPT, DO_RECV, DO_CLOSESOCKET, DO_IOCTL, DO_SELECT, DO_TICKS, DO_SLEEP, DOES };
/* Two fingers. A report has for each its number, whether it is down, and x and y from 0 to 32767, the lower byte first. The unit's own has one finger, without a number */
enum { ONE_BYTES = 5, FINGER_BYTES = 6, TWO_BYTES = 2 * FINGER_BYTES, SCREEN_BYTES = 119, OWN_MOST = 72 };
enum { MISSED_NOTHING, MISSED_SESSION, MISSED_CALLER, MISSED_OTHER, MISSED_SCREEN, MISSED_TIE };      /* no session was seen; another caller; another session's; the library has no touch screen; that belongs to no or another session */
enum { TOLD_NOTHING, TOLD_OWN, TOLD_ONE, TOLD_TWO };   /* what the iPhone that is connected has heard: nothing yet; of one finger, as no more was wanted; of one, though two were; of two */

/* Where things are, which differs between the units: in DipoClient.dll, counted from where that is loaded, and in its objects (into.c has the numbers) */
typedef struct {
  u32 client;                                          /* -> the library's client, which leads to its server */
  u32 copy, made, ui, event;                           /* its own functions, to which the pointers led: copyProperty, sessionCreated, requestUI, deviceEvent */
  u32 asked, asks, stack, from;                        /* the word that it asks copyProperty for near the end of /info, and from where; how many words of the function between lie on the stack, and at which word behind them is where that goes back to */
  u32 conn, answers, back;                             /* whose /info it is. conn 0: the session is in the r8 that was kept. Else conn is the word with the connection, which has the session at +8, in what the function that answers has kept of its caller, and `back` the word that says where in the library that caller is: answers */
  u32 hid, screen, own, own_bytes;                     /* the words hidDevices and hidDescriptor; the description of its touch screen */
  u32 data_new, data_at, data_bytes, dict_get, dict_set, dict_typed, dict_type, list_type, list_typed, list_count, release;
  u32 touch, report, context;                          /* in the client: its touch screen; in that: who gets its reports, and for which session */
  u32 s_ui;                                            /* in a session: the function for the icon that leads back to the car */
  u32 settings;                                        /* in the client: -> +0x60: how wide and how high the picture is */
} lib_places;

typedef struct {
  /* written by Lysview before anything runs */
  u32 magic, bytes;                                    /* bytes: of all, the buffers too */
  u32 lib;                                             /* where DipoClient.dll is */
  lib_places at;
  u32 input;                                           /* DiPO.exe's places.input: -> +8: the touch thread, +0xC: where the picture is */
  u8 screen[SCREEN_BYTES + 1];                         /* the description with two fingers */
  u32 thunk[HOOKS][4];                                 /* ARM: ldr ip, [pc]; ldr pc, [pc]; this structure; the function */
  u32 does[DOES];                                      /* functions of coredll.dll and ws2.dll, which are at the same place in every program */
  u32 reader;                                          /* where inside_reader is there: a function's address in the code itself would be Lysview's */
  u32 width, height, wide_mm, high_mm, fps;
  u32 safe[4];                                         /* x, y, width, height of what can be seen between the gauges */
  u8 *room, *ring;
  char key_url[12], key_features[20], alt[12], id[40];
  char areas[12], key_first[16], key_x[16], key_y[16], key_safe[12], show[8];
  char k_type[8], k_uid[8], k_name[8], v_name[24];                    /* VN: type=111, uid, name = "Instrument Cluster" */
  char k_props[12], k_adj[24], k_corner[12], k_limui[12], k_limels[20];  /* VN: properties, adjacentViewAreas, cornerMasks, limitedUI, limitedUIElements */
  char u_update[20], k_vidx[16], k_anim[28];                         /* VN: updateViewArea, viewAreaIndex, animationDurationMillis */
  char k_night[12], u_night[16], k_uiam[20], k_uias[24], k_mapam[20], k_mapas[24]; /* WH: UQ/VA proven native dark turn card appearance keys (all strings before on) */
  /* written by Lysview at any time */
  volatile u32 on, key_wanted;                         /* on: the map; not before it has room and ring */
  volatile u32 pinch, by_car;                          /* pinch: from the next connection on; by_car: a slide with two fingers does what the car's icon in CarPlay does */
  char url[96];
  /* written inside */
  volatile u32 infos, sessions, setups, asked, came, ended, bad, port, error, sealed;
  volatile u32 missed;                                 /* MISSED_...: what was not as expected as this iPhone asked what the car has */
  volatile u32 fingers, slides;                        /* TOLD_...; how often two fingers slid to the side together */
  u32 client_session, second, over, since, began_at[4], size[2], scale[2], last[2];      /* second: the number of the second finger, 0: none; over: it was a slide, nothing more is passed on until the first one lets go */
  u8 report[TWO_BYTES];
  u32 session, thread, listener, conn;
  u32 aes[16], chacha[72];                             /* the library's: 0x2C and 0xEC bytes */
  u8 key[32], iv[16], nonce[8], head[128];
  volatile u32 settings_bytes;
  u8 settings[INSIDE_SETTINGS];                        /* the stream's last ones, for a Lysview that starts later */
  volatile u32 put;                                    /* counts all bytes ever put into the ring: { bytes, kind }, then the data, filled up to 4 */
  volatile u32 start;                                  /* what it was when this stream came */
  /* Play/Pause in DiPO: inline hook on UserInput::notifyKeyEvent (VA 0x37828), U10 Presses down/up completion policy (WU) */
  u32 key_thunk[4];                                    /* ARM: ldr ip, [pc]; ldr pc, [pc]; this inside*; inside_key (Thumb) */
  u32 key_orig[4];                                     /* ARM: stock UserInput's first 2 words + ldr pc to stock KEY_UI_AT+8 (0x37830) */
  volatile u32 key_held, key_held_at;                  /* native down sent, release not yet sent; and GetTickCount tick of that down (10 s stale guard only) */
  volatile u32 key_seen, key_fires, key_passed, key_last_ret, key_dropped;   /* counters in DiPO memory only */
  /* WV: Play/Pause dual-path delivery. FDB route (0x37828) stays 100% stock; Qt media-key route (0x01000080/85/86)
   * is caught in ViewShell::eventFilter in the app and signals this mailbox to a thread running inside DiPO.exe. */
  u32 key_worker_addr, key_worker_thread;              /* worker entry in DiPO memory (Thumb addr), its thread handle (0 until started) */
  u32 key_ui_this;                                    /* UserInput* seen on 0x37828, fallback for MEM(0xD03AC) */
  volatile u32 key_qt_seq, key_qt_done;                /* written by carplay_pp_tap() in app / consumed by worker in DiPO */
  volatile u32 key_fdb_ms, key_qt_last_ms, key_qt_fires, key_qt_dropped;  /* cross-path de-dup ticks and counters in DiPO memory */
} inside;

#ifdef __cplusplus
extern "C" {
#endif
void inside_begin(void), inside_end(void);
void inside_info(void), inside_session(void), inside_setup(void), inside_report(void), inside_key(void);
u32 inside_reader(inside *p);
u32 inside_key_worker(inside *p);
#ifdef __cplusplus
}
#endif
